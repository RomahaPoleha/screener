import asyncio
import json
import time
import logging
import os
import websockets
from collections import deque
from typing import Dict, Set

import redis.asyncio as redis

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

BINANCE_FUTURES_WS = os.getenv('BINANCE_FUTURES_WS', 'wss://fstream.binance.com/stream')
MIN_AMPLITUDE_PCT = float(os.getenv('IMPULSE_MIN_AMPLITUDE_PCT', '1.5'))
REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
TOP_LIMIT = int(os.getenv('IMPULSE_TOP_LIMIT', '150'))

TOP_SYMBOLS: Set[str] = set()

candle_state: Dict[str, Dict] = {}
recent_impulses = deque(maxlen=100)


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
            TOP_SYMBOLS = {item['symbol'] for item in usdt_pairs[:TOP_LIMIT]}
            _logger.info(f"Updated top-{TOP_LIMIT} symbols: {len(TOP_SYMBOLS)}")
        except Exception as e:
            _logger.error(f"Top symbols update error: {e}")

        await asyncio.sleep(300)


async def kline_ws_listener():
    global TOP_SYMBOLS
    subscribed: Set[str] = set()

    while True:
        if not TOP_SYMBOLS:
            await asyncio.sleep(1)
            continue

        streams = []
        for symbol in TOP_SYMBOLS:
            streams.append(f"{symbol.lower()}@kline_1m")
            streams.append(f"{symbol.lower()}@kline_5m")

        if set(streams) == subscribed:
            await asyncio.sleep(1)
            continue

        subscribed = set(streams)
        _logger.info(f"Connecting to {len(streams)} kline streams...")

        try:
            async with websockets.connect(
                BINANCE_FUTURES_WS,
                ping_interval=20,
                ping_timeout=20,
                close_timeout=10,
            ) as ws:
                await ws.send(json.dumps({
                    'method': 'SUBSCRIBE',
                    'params': streams,
                    'id': 1,
                }))

                while True:
                    if TOP_SYMBOLS and set(
                        f"{s.lower()}@kline_1m" for s in TOP_SYMBOLS
                    ) | set(
                        f"{s.lower()}@kline_5m" for s in TOP_SYMBOLS
                    ) != subscribed:
                        _logger.info('Top symbols changed, reconnecting...')
                        break

                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=30)
                    except asyncio.TimeoutError:
                        await ws.ping()
                        continue

                    data = json.loads(msg)
                    if 'result' in data or 'id' in data:
                        continue
                    if 'stream' in data and 'data' in data:
                        await process_kline(data['data'])
        except Exception as e:
            _logger.error(f"Kline WS error: {e}, reconnect in 5s")
            subscribed = set()
            await asyncio.sleep(5)


async def process_kline(kline_data):
    try:
        k = kline_data.get('k', {})
        symbol = k.get('s', '')
        if not symbol.endswith('USDT'):
            return

        clean_symbol = symbol[:-4]
        interval = k.get('i', '')
        if interval == '1m':
            window = 60
        elif interval == '5m':
            window = 300
        else:
            return

        is_closed = k.get('x', False)
        open_price = float(k.get('o', 0))
        high_price = float(k.get('h', 0))
        low_price = float(k.get('l', 0))
        close_price = float(k.get('c', 0))
        volume = float(k.get('q', 0))
        start_time = k.get('t', 0) / 1000.0

        state_key = f"{clean_symbol}_{window}"
        if state_key not in candle_state:
            candle_state[state_key] = {
                'symbol': clean_symbol,
                'window': window,
                'prev_candle': None,
                'current_candle': None,
                'alerted': False,
            }

        state = candle_state[state_key]

        if is_closed:
            state['prev_candle'] = {
                'open': open_price,
                'high': high_price,
                'low': low_price,
                'close': close_price,
                'volume': volume,
                'timestamp': start_time,
            }
            state['alerted'] = False

        state['current_candle'] = {
            'open': open_price,
            'high': high_price,
            'low': low_price,
            'close': close_price,
            'volume': volume,
            'timestamp': start_time,
        }
    except Exception as e:
        _logger.error(f"Kline process error: {e}")


async def detect_impulses():
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)

    while True:
        try:
            await asyncio.sleep(1)
            impulses = []

            for state_key, state in list(candle_state.items()):
                prev = state.get('prev_candle')
                current = state.get('current_candle')
                if not prev or not current or state.get('alerted'):
                    continue

                prev_close = prev['close']
                cur_close = current['close']
                if prev_close == 0 or current['low'] == 0:
                    continue

                change_pct = ((cur_close - prev_close) / prev_close) * 100
                amplitude_pct = ((current['high'] - current['low']) / current['low']) * 100

                if abs(change_pct) < MIN_AMPLITUDE_PCT and amplitude_pct < MIN_AMPLITUDE_PCT:
                    continue

                if abs(change_pct) >= MIN_AMPLITUDE_PCT:
                    direction = 'up' if change_pct >= 0 else 'down'
                    pct = abs(change_pct)
                else:
                    direction = 'up' if cur_close >= current['open'] else 'down'
                    pct = amplitude_pct

                impulse = {
                    'symbol': state['symbol'],
                    'price_change': round(pct, 2),
                    'direction': direction,
                    'current_price': cur_close,
                    'window': state['window'],
                    'timestamp': current['timestamp'],
                    'volume': round(current['volume'], 2),
                }
                impulses.append(impulse)
                state['alerted'] = True

            if impulses:
                for imp in impulses:
                    recent_impulses.appendleft(imp)
                    _logger.info(f"IMPULSE: {imp['symbol']} {imp['direction'].upper()} {imp['price_change']}% (window: {imp['window']}s)")

                await redis_client.set(
                    'impulse:recent',
                    json.dumps(list(recent_impulses)[:50]),
                    ex=300,
                )

        except Exception as e:
            _logger.error(f"Impulse detector error: {e}")


async def main():
    _logger.info("Starting Impulse Monitor v5 (Kline-based)...")
    await asyncio.gather(
        update_top_symbols(),
        kline_ws_listener(),
        detect_impulses(),
    )


def start_impulse_monitor():
    try:
        asyncio.run(main())
    except Exception as e:
        _logger.error(f"Impulse Monitor failed: {e}")


if __name__ == "__main__":
    start_impulse_monitor()
