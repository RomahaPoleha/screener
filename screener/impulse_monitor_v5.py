import asyncio
import json
import time
import logging
import os
import websockets
from collections import deque
from typing import Set

from django.core.cache import cache

from screener.telegram_notifier import notifier as telegram_notifier

LOG_DIR = os.getenv('LOG_DIR', '/app/data')
LOG_FILE = os.path.join(LOG_DIR, 'impulse_monitor_v5.log')
os.makedirs(LOG_DIR, exist_ok=True)

_logger = logging.getLogger('impulse_monitor_v5')
_logger.setLevel(logging.INFO)

import logging.handlers
_handler = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=10*1024*1024, backupCount=5)
_handler.setFormatter(logging.Formatter('%(asctime)s - %(message)s'))
_logger.addHandler(_handler)
_console = logging.StreamHandler()
_console.setFormatter(logging.Formatter('%(message)s'))
_logger.addHandler(_console)

BINANCE_TICKER_WS = os.getenv('BINANCE_TICKER_WS', 'wss://fstream.binance.com/market/ws/!miniTicker@arr')
def min_amplitude(window):
    return 3.0 if window == 60 else 5.0

def _window_start(ts, window):
    return int(ts // window) * window
WINDOWS = [60, 300]
TOP_LIMIT = int(os.getenv('IMPULSE_TOP_LIMIT', '150'))

TOP_SYMBOLS: Set[str] = set()
ticker_queue = None
candle_state = {}
cooldowns = {}


def _window_start(ts, window):
    return int(ts // window) * window


async def update_top_symbols():
    global TOP_SYMBOLS
    import aiohttp

    while True:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get('https://fapi.binance.com/fapi/v1/ticker/24hr') as resp:
                    data = await resp.json()

            usdt_pairs = [item for item in data if item['symbol'].endswith('USDT')]
            usdt_pairs.sort(key=lambda x: float(x['quoteVolume']), reverse=True)
            TOP_SYMBOLS = {item['symbol'][:-4] for item in usdt_pairs[:TOP_LIMIT]}
            _logger.info(f"Updated top-{TOP_LIMIT} symbols: {len(TOP_SYMBOLS)}")
        except Exception as e:
            _logger.error(f"Top symbols update error: {e}")

        await asyncio.sleep(300)


def process_ticker_batch(tickers, now_sec):
    for ticker in tickers:
        if not isinstance(ticker, dict):
            continue
        symbol = ticker.get('s', '')
        if not symbol.endswith('USDT'):
            continue

        clean = symbol[:-4]

        try:
            price = float(ticker.get('c', 0))
            volume = float(ticker.get('q', 0))
        except (TypeError, ValueError):
            continue
        if not price:
            continue

        for window in WINDOWS:
            state_key = f"{clean}_{window}"
            minute = _window_start(now_sec, window)
            state = candle_state.get(state_key)

            if state is None:
                state = {
                    'symbol': clean,
                    'window': window,
                    'current_minute': minute,
                    'open': price,
                    'high': price,
                    'low': price,
                    'close': price,
                    'volume': volume,
                    'prev_candle': None,
                    'last_ts': now_sec,
                    'alerted_minute': None,
                }
                candle_state[state_key] = state

            if minute != state['current_minute']:
                closed = {
                    'open': state['open'],
                    'high': state['high'],
                    'low': state['low'],
                    'close': state['close'],
                    'timestamp': state['current_minute'],
                }
                state['prev_candle'] = closed
                state['current_minute'] = minute
                state['open'] = price
                state['high'] = price
                state['low'] = price
                state['close'] = price
                state['volume'] = volume
                state['alerted_minute'] = None

            state['high'] = max(state['high'], price)
            state['low'] = min(state['low'], price)
            state['close'] = price
            state['volume'] = volume
            state['last_ts'] = now_sec


def detect_impulses(now_sec):
    impulses = []

    # Принудительное закрытие устаревших свечей по таймауту
    for state in list(candle_state.values()):
        window = state.get('window', 60)
        last_ts = state.get('last_ts', now_sec)
        if now_sec - last_ts >= window and state.get('close') is not None:
            closed = {
                'open': state['open'],
                'high': state['high'],
                'low': state['low'],
                'close': state['close'],
                'timestamp': state['current_minute'],
            }
            state['prev_candle'] = closed
            price = state['close']
            state['current_minute'] = _window_start(now_sec, window)
            state['open'] = price
            state['high'] = price
            state['low'] = price
            state['close'] = price
            state['alerted_minute'] = None
            state['last_ts'] = now_sec

    old_keys = [k for k, v in candle_state.items() if now_sec - v.get('last_ts', 0) > 300]
    for k in old_keys:
        candle_state.pop(k, None)

    for state_key, state in list(candle_state.items()):
        window = state.get('window', 60)
        prev = state.get('prev_candle')
        if not prev:
            continue

        if state.get('alerted_minute') == state.get('current_minute'):
            continue

        prev_close = prev.get('close', 0)
        if not prev_close:
            continue
        cur_close = state['close']
        change_pct = ((cur_close - prev_close) / prev_close) * 100

        cur_high = state['high']
        cur_low = state['low']
        if cur_low == 0:
            continue
        cur_amp = ((cur_high - cur_low) / cur_low) * 100

        min_pct = min_amplitude(window)

        if abs(change_pct) < min_pct and cur_amp < min_pct:
            continue

        state['alerted_minute'] = state['current_minute']

        if abs(change_pct) >= min_pct:
            direction = 'up' if change_pct >= 0 else 'down'
            pct = abs(change_pct)
        else:
            direction = 'up' if cur_close >= state['open'] else 'down'
            pct = cur_amp

        impulses.append({
            'symbol': state['symbol'],
            'price_change': round(pct, 2),
            'direction': direction,
            'current_price': cur_close,
            'window': window,
            'timestamp': now_sec,
            'volume': round(state.get('volume', 0), 2),
        })

    return impulses


async def impulse_ws_listener():
    global ticker_queue
    if ticker_queue is None:
        ticker_queue = asyncio.Queue(maxsize=50000)

    while True:
        try:
            _logger.info("Impulse WS: connecting to Binance...")
            async with websockets.connect(
                BINANCE_TICKER_WS,
                ping_interval=30,
                ping_timeout=30,
                close_timeout=10,
            ) as ws:
                while True:
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=20)
                        data = json.loads(msg)
                        tickers = data if isinstance(data, list) else [data]
                        now_sec = time.time()
                        if tickers and isinstance(tickers[0], dict) and 'E' in tickers[0]:
                            now_sec = tickers[0].get('E', now_sec * 1000) / 1000.0

                        try:
                            ticker_queue.put_nowait((tickers, now_sec))
                        except asyncio.QueueFull:
                            _logger.warning("Impulse queue full, tick batch dropped")
                    except asyncio.TimeoutError:
                        continue
                    except websockets.exceptions.ConnectionClosed as e:
                        _logger.warning(f"WS connection closed: {e}")
                        break
                    except Exception as e:
                        _logger.warning(f"Impulse WS parse: {e}")
        except Exception as e:
            _logger.error(f"Impulse WS error: {e}, reconnect 5s")
            await asyncio.sleep(5)


async def ticker_processor():
    global ticker_queue
    while True:
        try:
            if ticker_queue is None:
                await asyncio.sleep(0.1)
                continue
            tickers, now_sec = await ticker_queue.get()
            process_ticker_batch(tickers, now_sec)
        except Exception as e:
            _logger.error(f"Ticker processor error: {e}")


async def impulse_checker():
    while True:
        try:
            await asyncio.sleep(1)
            impulses = detect_impulses(time.time())
            if impulses:
                existing = cache.get('impulse:recent') or []
                existing = impulses + existing
                cache.set('impulse:recent', existing[:50], 300)
                for imp in impulses:
                    _logger.info(
                        f"IMPULSE: {imp['symbol']} {imp['direction'].upper()} "
                        f"{imp['price_change']}% (window: {imp['window']}s)"
                    )
                    if telegram_notifier.is_configured():
                        arrow = '🟩' if imp['direction'] == 'up' else '🟥'
                        sign = '+' if imp['direction'] == 'up' else '−'
                        tf_map = {1:'1s',60:'1m',180:'3m',300:'5m',900:'15m',1800:'30m',
                                  3600:'1h',7200:'2h',14400:'4h',21600:'6h',28800:'8h',
                                  43200:'12h',86400:'1d',259200:'3d',604800:'1w',2592000:'1M'}
                        tf = tf_map.get(imp['window'], '1m')
                        tf_disp = (tf[:-1] + 'м') if (tf.endswith('m') and not tf.endswith('M')) else tf
                        vol = imp['volume']
                        if vol >= 1e6:
                            vol_str = f"${vol/1e6:.1f}M"
                        elif vol >= 1e3:
                            vol_str = f"${vol/1e3:.1f}K"
                        else:
                            vol_str = f"${vol:.0f}"
                        msg = (
                            f"{arrow} {sign}{imp['price_change']:.2f}% ┃ "
                            f"{imp['symbol']}USDT ┃ {vol_str} ┃ {tf_disp}"
                        )
                        telegram_notifier.send_message(msg)
        except Exception as e:
            _logger.error(f"Impulse checker error: {e}")


async def main():
    _logger.info("Starting Impulse Monitor v5 (miniTicker)...")
    await asyncio.gather(
        impulse_ws_listener(),
        ticker_processor(),
        impulse_checker(),
    )


def start_impulse_monitor():
    # Тест Telegram при старте + дебаг env
    import os
    _logger.info(f"Env debug: TELEGRAM_BOT_TOKEN={'set' if os.getenv('TELEGRAM_BOT_TOKEN') else 'MISSING'}")
    _logger.info(f"Env debug: TELEGRAM_CHAT_ID={'set' if os.getenv('TELEGRAM_CHAT_ID') else 'MISSING'}")
    _logger.info(f"Env debug: TELEGRAM_ENABLED={'set' if os.getenv('TELEGRAM_ENABLED') else 'MISSING'}")
    _logger.info(f"Env debug: TELEGRAM_PROXY_URL={'set' if os.getenv('TELEGRAM_PROXY_URL') else 'MISSING'}")

    try:
        if telegram_notifier.is_configured():
            ok, resp = telegram_notifier.send_message("🧪 Impulse monitor started (test)", force=True)
            _logger.info(f"Telegram test: ok={ok}, resp={resp}")
        else:
            _logger.warning("Telegram not configured — check env vars")
    except Exception as e:
        _logger.error(f"Telegram test failed: {e}")

    try:
        asyncio.run(main())
    except Exception as e:
        _logger.error(f"Impulse Monitor failed: {e}")


if __name__ == "__main__":
    start_impulse_monitor()
