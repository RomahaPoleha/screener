"""
MEXC Monitor ASYNC — WORKER NODE
Читает список монет из Redis (мастер-список от Binance)
Сохранены все критические исправления MEXC (v3 Protobuf, publicAggreDepths, PING).
"""
import asyncio
import json
import time
import aiohttp
import websockets
from django.core.cache import cache
from .density_config import DENSITY_MIN_VOLUME_FUTURES, DENSITY_MIN_VOLUME_SPOT, DENSITY_IMMATURE_FACTOR
from .memory_config import (
    MAX_MONITORED_SYMBOLS,
    MAX_ORDER_BOOK_LEVELS,
    MAX_STATS_PER_SYMBOL,
    MAX_TS_AGE_SEC,
    MAX_REMOVED_PER_SYMBOL,
    MAX_MID_HISTORY,
)
from . import scalp_exclude

try:
    import psutil
    _PSUTIL_AVAILABLE = True
except ImportError:
    _PSUTIL_AVAILABLE = False

# ==========================================
# ГЛОБАЛЬНОЕ СОСТОЯНИЕ — FUTURES
# ==========================================
mexc_futures_order_books = {}
mexc_futures_density_timestamps = {}
mexc_futures_symbols = []
mexc_futures_message_queue = asyncio.Queue(maxsize=10000)
mexc_futures_lock = asyncio.Lock()
mexc_futures_reconnect_event = asyncio.Event()
mexc_futures_volume_stats = {}
mexc_futures_mid_history = {}   # symbol -> [(timestamp, mid)]
mexc_futures_removed = {}       # symbol -> [(price, removal_time, rel)]
# ==========================================
# ГЛОБАЛЬНОЕ СОСТОЯНИЕ — SPOT
# ==========================================
mexc_spot_order_books = {}
mexc_spot_density_timestamps = {}
mexc_spot_symbols = []
mexc_spot_message_queue = asyncio.Queue(maxsize=10000)
mexc_spot_lock = asyncio.Lock()
mexc_spot_reconnect_event = asyncio.Event()
mexc_spot_volume_stats = {}
mexc_spot_mid_history = {}   # symbol -> [(timestamp, mid)]
mexc_spot_removed = {}       # symbol -> [(price, removal_time, rel)]

# Защита от мгновенного созревания при очистке стакана спуфером
mexc_futures_first_load_done = set()
mexc_spot_first_load_done = set()

# URLs
MEXC_FUTURES_WS_URL = "wss://contract.mexc.com/edge"
MEXC_SPOT_WS_URL = "wss://wbs-api.mexc.com/ws"
MEXC_FUTURES_REST_URL = "https://contract.mexc.com/api/v1/contract/depth/{}_USDT?limit=100"
MEXC_SPOT_REST_URL = "https://api.mexc.com/api/v3/depth?symbol={}USDT&limit=100"

# Rate limiting
last_sync_time = {}

MIN_AGE_SECONDS = 180
CACHE_TTL = 30
SYNC_INTERVAL = 3

_http_client = None

# ==========================================
# MEMORY LEAK PREVENTION CONSTANTS (из memory_config)
# ==========================================
# MAX_STATS_PER_SYMBOL, MAX_TS_AGE_SEC, MAX_REMOVED_PER_SYMBOL, MAX_MID_HISTORY — из memory_config
# Детекция "гуляющей" плотности, следующей за ценой
MOVING_REL_EPSILON = 0.001
MOVING_MID_THRESHOLD = 0.002
MOVING_WINDOW_SEC = 60
# Уровень, снятый близко к mid (touch-and-pull), не показываем 120 сек
TOUCH_PULL_DISTANCE = 0.005

# ==========================================


async def get_http_client():
    """Ленивая инициализация aiohttp клиента"""
    global _http_client
    if _http_client is None or _http_client.closed:
        _http_client = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(connect=5, sock_read=10, total=30),
            headers={'User-Agent': 'Mozilla/5.0'}
        )
    return _http_client


async def close_http_client():
    """Явное закрытие сессии (для graceful shutdown)"""
    global _http_client
    if _http_client and not _http_client.closed:
        await _http_client.close()
        _http_client = None


# ==========================================
# 🔥 ЧТЕНИЕ МАСТЕР-СПИСКА ОТ BINANCE
# ==========================================
def _fetch_master_symbols_sync(market='futures'):
    """Синхронное чтение мастер-списка из Redis."""
    try:
        key = f'scalp:master:{market}'
        symbols = cache.get(key)
        if isinstance(symbols, list) and len(symbols) > 0:
            return symbols
        return []
    except Exception as e:
        print(f"❌ Ошибка чтения master-списка mexc {market}: {e}")
        return []


async def get_master_symbols_async(market='futures'):
    """Асинхронная обёртка для чтения мастер-списка"""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _fetch_master_symbols_sync, market)


# ==========================================
# ИНИЦИАЛИЗАЦИЯ СТАКАНОВ (async HTTP)
# ==========================================
async def init_order_book_async(symbol, market='futures', log_func=print):
    """Инициализация стакана через async HTTP. Возвращает количество плотностей (0 при ошибке)."""
    try:
        url = (MEXC_FUTURES_REST_URL if market == 'futures' else MEXC_SPOT_REST_URL).format(symbol)

        client = await get_http_client()
        async with client.get(url) as resp:
            if resp.status >= 500:
                log_func(f"⚠️ mexc {market} {symbol}: HTTP ошибка {resp.status}")
                return 0
            if resp.status != 200:
                return 0
            data = await resp.json()

        if market == 'futures':
            if not isinstance(data, dict) or data.get('success') is False:
                return 0
            inner = data.get('data') or {}
            raw_bids = inner.get('bids') or []
            raw_asks = inner.get('asks') or []
        else:
            if isinstance(data, list) or not isinstance(data, dict):
                return 0
            if 'code' in data and data.get('code') != 0:
                return 0
            raw_bids = data.get('bids') or []
            raw_asks = data.get('asks') or []

        bids = {}
        asks = {}

        for row in raw_bids:
            try:
                if isinstance(row, (list, tuple)) and len(row) >= 2:
                    price = float(row[0])
                    qty = abs(float(row[1]))
                    if price > 0 and qty > 0:
                        bids[price] = qty
            except Exception:
                continue

        for row in raw_asks:
            try:
                if isinstance(row, (list, tuple)) and len(row) >= 2:
                    price = float(row[0])
                    qty = abs(float(row[1]))
                    if price > 0 and qty > 0:
                        asks[price] = qty
            except Exception:
                continue

        # Ограничение уровнями по объёму (топ-N по price*qty)
        def _top_levels(levels, limit):
            items = sorted(levels.items(), key=lambda kv: kv[0] * kv[1], reverse=True)
            return dict(items[:limit])

        bids = _top_levels(bids, MAX_ORDER_BOOK_LEVELS)
        asks = _top_levels(asks, MAX_ORDER_BOOK_LEVELS)

        if not bids and not asks:
            return 0

        if market == 'futures':
            async with mexc_futures_lock:
                mexc_futures_order_books[symbol] = {'bids': bids, 'asks': asks}
                mexc_futures_density_timestamps[symbol] = {}
        else:
            async with mexc_spot_lock:
                mexc_spot_order_books[symbol] = {'bids': bids, 'asks': asks}
                mexc_spot_density_timestamps[symbol] = {}

        saved_count = await sync_to_cache_async(symbol, market, log_func)
        
        return saved_count

    except Exception as e:
        log_func(f"❌ init_order_book_async(mexc {market} {symbol}): {e}")
        return 0


# ==========================================
# СИНХРОНИЗАЦИЯ В REDIS — ИСПРАВЛЕНО
# ==========================================
# ==========================================
# СИНХРОНИЗАЦИЯ В REDIS — ИСПРАВЛЕНО (пороги + зачистка призраков + стабильность)
# ==========================================
# Пороги для детекции симметричных (двусторонних) спуф-плотностей
SYMMETRY_EPSILON = 0.01          # 1% — допустимая разница расстояний от mid
MAX_SYMMETRY_DISTANCE = 0.02     # 2% — максимальное расстояние уровня от mid

def _filter_symmetric_spoofs(densities, mid, log_func=print, symbol=None):
    """Отсекает пары buy/sell плотностей, симметричных относительно mid (спуф)."""
    if not densities or not mid:
        return densities
    tagged = [(i, d, (d['price'] - mid) / mid) for i, d in enumerate(densities)]
    buys = [t for t in tagged if t[1]['side'] == 'buy']
    sells = [t for t in tagged if t[1]['side'] == 'sell']
    drop = set()
    for bi, bd, brel in buys:
        if bi in drop:
            continue
        if abs(brel) > MAX_SYMMETRY_DISTANCE:
            continue
        cand = [(si, sd, srel) for si, sd, srel in sells
                if si not in drop and abs(srel) <= MAX_SYMMETRY_DISTANCE]
        if not cand:
            continue
        best = min(cand, key=lambda x: abs(abs(x[2]) - abs(brel)))
        si, sd, srel = best
        if abs(abs(srel) - abs(brel)) <= SYMMETRY_EPSILON:
            drop.add(bi)
            drop.add(si)
    return [d for i, d in enumerate(densities) if i not in drop]


CLUSTER_MIN_LEVELS = 4
CLUSTER_MIN_STEP = 0.005
CLUSTER_MAX_STEP = 0.02
CLUSTER_STEP_TOL = 0.003
CLUSTER_MIN_VOLUME = 1000


def _detect_volume_clustering(densities, mid, log_func=print, symbol=None):
    if not densities or not mid or len(densities) < CLUSTER_MIN_LEVELS:
        return densities
    from collections import defaultdict
    groups = defaultdict(list)
    for idx, d in enumerate(densities):
        if d.get('volume', 0) < CLUSTER_MIN_VOLUME:
            continue
        key = (round(d['volume'], -3), d.get('side'))
        groups[key].append((idx, d))
    drop = set()
    for key, items in groups.items():
        if len(items) < CLUSTER_MIN_LEVELS:
            continue
        ordered = sorted(items, key=lambda x: x[1]['price'])
        run = [ordered[0]]
        steps = []
        for k in range(1, len(ordered)):
            prev_price = ordered[k - 1][1]['price']
            curr_price = ordered[k][1]['price']
            if not prev_price:
                if len(run) >= CLUSTER_MIN_LEVELS:
                    for idx, _ in run:
                        drop.add(idx)
                run = [ordered[k]]
                steps = []
                continue
            step = abs((curr_price - prev_price) / prev_price)
            if CLUSTER_MIN_STEP <= step <= CLUSTER_MAX_STEP and (not steps or abs(step - steps[-1]) <= max(CLUSTER_STEP_TOL, steps[-1] * 0.25)):
                run.append(ordered[k])
                steps.append(step)
            else:
                if len(run) >= CLUSTER_MIN_LEVELS:
                    for idx, _ in run:
                        drop.add(idx)
                run = [ordered[k]]
                steps = []
        if len(run) >= CLUSTER_MIN_LEVELS:
            for idx, _ in run:
                drop.add(idx)
    return [d for i, d in enumerate(densities) if i not in drop]


LAYERING_MIN_LEVELS = 5
LAYERING_CV_THRESHOLD = 0.15
LAYERING_MAX_DISTANCE = 0.02


def _detect_layering(book, mid, log_func=print, symbol=None, market='futures'):
    suspicious = set()
    if not book or not mid:
        return suspicious
    min_volume = DENSITY_MIN_VOLUME_FUTURES if market == 'futures' else DENSITY_MIN_VOLUME_SPOT
    for side_key in ('bids', 'asks'):
        levels = sorted(book.get(side_key, {}).items(), key=lambda x: x[0])
        if len(levels) < LAYERING_MIN_LEVELS:
            continue
        prices = [p for p, _ in levels]
        volumes = [p * q for p, q in levels]
        n = len(levels)
        for i in range(n - LAYERING_MIN_LEVELS + 1):
            window_prices = prices[i:i + LAYERING_MIN_LEVELS]
            window_volumes = volumes[i:i + LAYERING_MIN_LEVELS]
            if any(v < min_volume for v in window_volumes):
                continue
            if any(abs((p - mid) / mid) > LAYERING_MAX_DISTANCE for p in window_prices):
                continue
            mean = sum(window_volumes) / len(window_volumes)
            if mean == 0:
                continue
            variance = sum((v - mean) ** 2 for v in window_volumes) / len(window_volumes)
            std = variance ** 0.5
            cv = std / mean
            if cv < LAYERING_CV_THRESHOLD:
                for p in window_prices:
                    suspicious.add(p)
    return suspicious


async def sync_to_cache_async(symbol, market='futures', log_func=print):
    try:
        if market == 'futures':
            async with mexc_futures_lock:
                book = mexc_futures_order_books.get(symbol, {})
                ts = mexc_futures_density_timestamps.get(symbol, {})
                stats = mexc_futures_volume_stats.get(symbol, {})
                mid_history = mexc_futures_mid_history
                if not book:
                    return 0
        else:
            async with mexc_spot_lock:
                book = mexc_spot_order_books.get(symbol, {})
                ts = mexc_spot_density_timestamps.get(symbol, {})
                stats = mexc_spot_volume_stats.get(symbol, {})
                mid_history = mexc_spot_mid_history
                if not book:
                    return 0

        key = f"scalp:{market}:mexc:{symbol}"
        now = time.time()

        densities = []

        first_load_set = mexc_futures_first_load_done if market == 'futures' else mexc_spot_first_load_done
        is_first_load = symbol not in first_load_set

        if is_first_load:
            first_load_set.add(symbol)

        new_stats = {}

        # 🔥 ШАГ 1: Собираем все цены, которые реально есть в стакане ПРЯМО СЕЙЧАС
        current_prices = set(book.get('bids', {}).keys()) | set(book.get('asks', {}).keys())

        # Текущая mid-цена для детекции гуляющих плотностей
        bids_keys = list(book.get('bids', {}).keys())
        asks_keys = list(book.get('asks', {}).keys())
        mid = None
        if bids_keys and asks_keys:
            mid = (max(bids_keys) + min(asks_keys)) / 2

        mh = mid_history.setdefault(symbol, [])
        mh.append((now, mid))
        if len(mh) > MAX_MID_HISTORY:
            mh.pop(0)

        # Сдвинулась ли mid-цена заметно за окно наблюдения
        old_mid = None
        for t, m in reversed(mh):
            if now - t >= MOVING_WINDOW_SEC and m is not None:
                old_mid = m
                break
        mid_changed = (old_mid is not None and old_mid != 0 and mid is not None and mid != 0
                       and abs((mid - old_mid) / old_mid) >= MOVING_MID_THRESHOLD)

        MOVING_EPSILON = 0.002
        RECENT_WINDOW = 60

        removed_store = mexc_futures_removed if market == 'futures' else mexc_spot_removed
        removed_list = [x for x in removed_store.get(symbol, []) if (now - x[1]) < (RECENT_WINDOW * 2)]
        removed_store[symbol] = removed_list
        recently_removed = list(removed_list)

        for side, side_name in [('bids', 'buy'), ('asks', 'sell')]:
            for price, qty in book.get(side, {}).items():
                # Touch-and-pull: уровень, снятый близко к mid, пропускаем
                if any(rp == price and abs(rrel) <= TOUCH_PULL_DISTANCE for rp, rt, rrel in recently_removed):
                    if price in ts:
                        ts.pop(price, None)
                    continue

                volume = price * qty

                # Детекция гуляющей плотности: новый уровень появляется на том же
                # относительном расстоянии от mid, на котором недавно исчез старый,
                # при этом mid-цена заметно сдвинулась.
                is_moving = False
                rel = None
                if price not in stats and mid is not None and mid != 0 and mid_changed:
                    rel = (price - mid) / mid
                    for rp, rt, rrel in recently_removed:
                        if rrel is not None and abs(rrel - rel) < MOVING_EPSILON:
                            is_moving = True
                            break
                    if is_moving:
                        if price in ts:
                            ts.pop(price, None)
                        continue

                if rel is None and mid is not None and mid != 0:
                    rel = (price - mid) / mid

                # 🔥 ШАГ 2: Выравниваем пороги с recon.js (Futures: 50k, Spot: 10k)
                is_mature = (price in ts) and ((now - ts[price]) >= MIN_AGE_SECONDS)

                target_min = DENSITY_MIN_VOLUME_FUTURES if market == 'futures' else DENSITY_MIN_VOLUME_SPOT
                min_volume = target_min if is_mature else int(target_min * DENSITY_IMMATURE_FACTOR)

                if volume < min_volume:
                    if price in ts:
                        ts.pop(price, None)
                    continue

                # 🔥 ШАГ 3: Проверка стабильности (защита от флэппинга)
                prev_stat = stats.get(price, {'min': volume, 'max': volume, 'sum': 0, 'count': 0})
                new_stat = {
                    'min': min(prev_stat['min'], volume),
                    'max': max(prev_stat['max'], volume),
                    'sum': prev_stat['sum'] + volume,
                    'count': prev_stat['count'] + 1,
                    'rel_dist': ((price - mid) / mid) if mid else 0,
                    'last_rel': rel if rel is not None else ((price - mid) / mid) if mid else 0
                }
                new_stats[price] = new_stat

                if price in ts:
                    age = now - ts[price]
                    if age < MIN_AGE_SECONDS:
                        continue

                    if new_stat['count'] >= 3:
                        avg = new_stat['sum'] / new_stat['count']
                        spread = new_stat['max'] - new_stat['min']
                        stability_ratio = spread / avg if avg > 0 else 0

                        if stability_ratio > 0.5:
                            ts[price] = now
                            new_stats[price] = {'min': volume, 'max': volume, 'sum': volume, 'count': 1}
                            continue
                else:
                    ts[price] = now
                    continue

                age_seconds = int(now - ts[price])

                densities.append({
                    'price': price,
                    'volume': volume,
                    'side': side_name,
                    'timestamp': ts[price],
                    'age_seconds': age_seconds,
                    'exchange': 'mexc'
                })

        # Детекция повторяющихся объемов (volume clustering)
        densities = _detect_volume_clustering(densities, mid, log_func, symbol)

        # Детекция layering (анализ стакана): отсеиваем кандидатов
        layering_prices = _detect_layering(book, mid, log_func, symbol, market)
        if layering_prices:
            before = len(densities)
            densities = [d for d in densities if d['price'] not in layering_prices]

        # Бот-скор для динамического exclude (mexc/gate)
        scalp_exclude.store_bot_score('mexc', market, symbol,
                                      scalp_exclude.compute_bot_score(densities, layering_prices, mid))

        # Анти-спуф: отсекаем симметричные пары плотностей сверху/снизу цены
        densities = _filter_symmetric_spoofs(densities, mid, log_func, symbol)

        # 🔥 ШАГ 4: ЖЕСТКАЯ ЗАЧИСТКА ПРИЗРАКОВ
        prices_to_remove = [p for p in list(ts.keys()) if p not in current_prices]
        for p in prices_to_remove:
            ts.pop(p, None)
            new_stats.pop(p, None)

        # 🔥 MEMORY LEAK PREVENTION: Очистка старых записей volume_stats и density_timestamps
        # Ограничение volume_stats по количеству записей на символ
        if len(new_stats) > MAX_STATS_PER_SYMBOL:
            # Удаляем самые старые (по timestamp в ts)
            sorted_prices = sorted(new_stats.keys(), key=lambda p: ts.get(p, 0))
            for p in sorted_prices[:len(new_stats) - MAX_STATS_PER_SYMBOL]:
                new_stats.pop(p, None)

        # Ограничение volume_stats и density_timestamps по возрасту
        now = time.time()
        old_prices = [p for p, t in ts.items() if now - t > MAX_TS_AGE_SEC]
        for p in old_prices:
            ts.pop(p, None)
            new_stats.pop(p, None)

        # Exclude: если монета исключена (бот) — не пишем плотности (монета не появится в скальпе)
        if scalp_exclude.is_excluded('mexc', symbol):
            densities = []

        try:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, cache.set, key, densities, CACHE_TTL)
        except RuntimeError:
            pass

        if market == 'futures':
            async with mexc_futures_lock:
                mexc_futures_density_timestamps[symbol] = ts
                mexc_futures_volume_stats[symbol] = new_stats
        else:
            async with mexc_spot_lock:
                mexc_spot_density_timestamps[symbol] = ts
                mexc_spot_volume_stats[symbol] = new_stats

        return len(densities)

    except Exception as e:
        log_func(f"❌ sync_to_cache_async(mexc {market} {symbol}): {e}")
        return 0


# ==========================================
# HEARTBEAT
# ==========================================
async def ws_heartbeat(ws, market='futures', log_func=print):
    try:
        while True:
            await asyncio.sleep(15)
            try:
                ping_msg = {"method": "PING"} if market == 'spot' else {"method": "ping"}
                await ws.send(json.dumps(ping_msg))
            except (websockets.exceptions.ConnectionClosed, Exception) as e:
                return
    except asyncio.CancelledError:
        return


# ==========================================
# WEBSOCKET LISTENER
# ==========================================
async def ws_listener(market='futures', log_func=print):
    global mexc_futures_symbols, mexc_spot_symbols

    reconnect_event = mexc_futures_reconnect_event if market == 'futures' else mexc_spot_reconnect_event
    ws_url = MEXC_FUTURES_WS_URL if market == 'futures' else MEXC_SPOT_WS_URL

    while True:
        try:
            symbols = mexc_futures_symbols if market == 'futures' else mexc_spot_symbols

            if market == 'spot' and len(symbols) > 30:
                symbols = symbols[:30]
                mexc_spot_symbols = symbols

            if not symbols:
                await asyncio.sleep(5)
                continue

            async with websockets.connect(ws_url, ping_interval=20, ping_timeout=10) as ws:
                heartbeat_task = asyncio.create_task(ws_heartbeat(ws, market, log_func))

                try:
                    if market == 'futures':
                        for symbol in symbols:
                            msg = {
                                "method": "sub.depth",
                                "param": {"symbol": f"{symbol}_USDT"}
                            }
                            await ws.send(json.dumps(msg))
                    else:
                        # ИСПРАВЛЕНИЕ: Официальный формат канала MEXC Spot v3 с 100ms обновлением
                        params = [f"spot@public.aggre.depth.v3.api.pb@100ms@{s.upper()}USDT" for s in symbols]
                        msg = {"method": "SUBSCRIPTION", "params": params}
                        await ws.send(json.dumps(msg))

                    

                    while True:
                        if reconnect_event.is_set():
                            reconnect_event.clear()
                            
                            break

                        try:
                            message = await asyncio.wait_for(ws.recv(), timeout=1.0)
                        except asyncio.TimeoutError:
                            continue

                        queue = mexc_futures_message_queue if market == 'futures' else mexc_spot_message_queue
                        try:
                            queue.put_nowait(message)
                        except asyncio.QueueFull:
                            pass

                finally:
                    heartbeat_task.cancel()
                    try:
                        await heartbeat_task
                    except asyncio.CancelledError:
                        pass

        except websockets.exceptions.ConnectionClosed:
            await asyncio.sleep(3)
        except Exception as e:
            log_func(f"❌ mexc {market} WS ошибка: {e}, переподключение через 5 сек")
            await asyncio.sleep(5)


# ==========================================
# ВСПОМОГАТЕЛЬНЫЙ ПАРСЕР
# ==========================================
def parse_depth_levels(levels):
    result = {}
    for row in levels:
        try:
            if isinstance(row, dict):
                p = float(row.get('price', 0))
                q = abs(float(row.get('quantity', 0)))
            elif isinstance(row, (list, tuple)) and len(row) >= 2:
                p = float(row[0])
                q = abs(float(row[1]))
            else:
                continue

            if p > 0 and q > 0:
                result[p] = q
        except Exception:
            continue
    return result


# ==========================================
# ОБРАБОТКА ОЧЕРЕДИ
# ==========================================
async def process_queue(market='futures', log_func=print):
    queue = mexc_futures_message_queue if market == 'futures' else mexc_spot_message_queue

    while True:
        try:
            message = await queue.get()

            if isinstance(message, bytes):
                continue

            try:
                data = json.loads(message)
            except json.JSONDecodeError:
                continue

            if market == 'futures':
                channel = data.get('channel', '')
                if channel != 'push.depth':
                    continue

                sym = data.get('symbol', '')
                symbol = sym[:-5] if sym.endswith('_USDT') else sym

                inner = data.get('data') or {}
                raw_bids = inner.get('bids') or []
                raw_asks = inner.get('asks') or []

                if not (raw_bids or raw_asks):
                    continue

                await handle_update_async(symbol, raw_bids, raw_asks, market, log_func)

            else:
                # Spot: ИСПРАВЛЕНИЕ парсинга ответа MEXC Protobuf
                channel = data.get('c') or data.get('channel', '')
                if 'depth' not in channel.lower() or '.pb' not in channel.lower():
                    continue

                sym = (data.get('s') or data.get('symbol', '')).upper()
                symbol = sym[:-4] if sym.endswith('USDT') else sym

                # ИСПРАВЛЕНИЕ: данные в MEXC Spot v3 лежат в publicAggreDepths или publicLimitDepths
                inner = data.get('publicAggreDepths') or data.get('publicLimitDepths') or data.get('d') or data.get('data') or {}
                raw_bids = inner.get('bids') or []
                raw_asks = inner.get('asks') or []

                if not (raw_bids or raw_asks):
                    continue

                await handle_update_async(symbol, raw_bids, raw_asks, market, log_func)

        except Exception as e:
            log_func(f"❌ mexc {market} process_queue ошибка: {e}")


async def handle_update_async(symbol, bids_delta, asks_delta, market, log_func):
    new_bids = parse_depth_levels(bids_delta)
    new_asks = parse_depth_levels(asks_delta)

    if not new_bids and not new_asks:
        return

    if market == 'futures':
        async with mexc_futures_lock:
            if symbol not in mexc_futures_order_books:
                return
            book = mexc_futures_order_books[symbol]
            ts = mexc_futures_density_timestamps.get(symbol, {})
            changed = False

            for price, qty in new_bids.items():
                if qty == 0:
                    if price in book['bids']:
                        _bids = list(book['bids'].keys())
                        _asks = list(book['asks'].keys())
                        _mid = (max(_bids) + min(_asks)) / 2 if _bids and _asks else None
                        _removed = mexc_futures_removed if market == 'futures' else mexc_spot_removed
                        if _mid is not None:
                            _removed.setdefault(symbol, []).append((price, time.time(), (price - _mid) / _mid))
                            if len(_removed[symbol]) > MAX_REMOVED_PER_SYMBOL:
                                _removed[symbol] = _removed[symbol][-MAX_REMOVED_PER_SYMBOL:]
                        del book['bids'][price]
                        ts.pop(price, None)
                        changed = True
                else:
                    book['bids'][price] = qty
                    if price not in ts:
                        ts[price] = time.time()
                    changed = True

            for price, qty in new_asks.items():
                if qty == 0:
                    if price in book['asks']:
                        _bids = list(book['bids'].keys())
                        _asks = list(book['asks'].keys())
                        _mid = (max(_bids) + min(_asks)) / 2 if _bids and _asks else None
                        _removed = mexc_futures_removed if market == 'futures' else mexc_spot_removed
                        if _mid is not None:
                            _removed.setdefault(symbol, []).append((price, time.time(), (price - _mid) / _mid))
                            if len(_removed[symbol]) > MAX_REMOVED_PER_SYMBOL:
                                _removed[symbol] = _removed[symbol][-MAX_REMOVED_PER_SYMBOL:]
                        del book['asks'][price]
                        ts.pop(price, None)
                        changed = True
                else:
                    book['asks'][price] = qty
                    if price not in ts:
                        ts[price] = time.time()
                    changed = True

            if changed:
                mexc_futures_density_timestamps[symbol] = ts
    else:
        async with mexc_spot_lock:
            if symbol not in mexc_spot_order_books:
                return
            book = mexc_spot_order_books[symbol]
            ts = mexc_spot_density_timestamps.get(symbol, {})
            changed = False

            for price, qty in new_bids.items():
                if qty == 0:
                    if price in book['bids']:
                        _bids = list(book['bids'].keys())
                        _asks = list(book['asks'].keys())
                        _mid = (max(_bids) + min(_asks)) / 2 if _bids and _asks else None
                        _removed = mexc_futures_removed if market == 'futures' else mexc_spot_removed
                        if _mid is not None:
                            _removed.setdefault(symbol, []).append((price, time.time(), (price - _mid) / _mid))
                            if len(_removed[symbol]) > MAX_REMOVED_PER_SYMBOL:
                                _removed[symbol] = _removed[symbol][-MAX_REMOVED_PER_SYMBOL:]
                        del book['bids'][price]
                        ts.pop(price, None)
                        changed = True
                else:
                    book['bids'][price] = qty
                    if price not in ts:
                        ts[price] = time.time()
                    changed = True

            for price, qty in new_asks.items():
                if qty == 0:
                    if price in book['asks']:
                        _bids = list(book['bids'].keys())
                        _asks = list(book['asks'].keys())
                        _mid = (max(_bids) + min(_asks)) / 2 if _bids and _asks else None
                        _removed = mexc_futures_removed if market == 'futures' else mexc_spot_removed
                        if _mid is not None:
                            _removed.setdefault(symbol, []).append((price, time.time(), (price - _mid) / _mid))
                            if len(_removed[symbol]) > MAX_REMOVED_PER_SYMBOL:
                                _removed[symbol] = _removed[symbol][-MAX_REMOVED_PER_SYMBOL:]
                        del book['asks'][price]
                        ts.pop(price, None)
                        changed = True
                else:
                    book['asks'][price] = qty
                    if price not in ts:
                        ts[price] = time.time()
                    changed = True

            if changed:
                mexc_spot_density_timestamps[symbol] = ts

    key = f"mexc:{market}:{symbol}"
    now = time.time()
    if key not in last_sync_time or (now - last_sync_time[key]) >= SYNC_INTERVAL:
        await sync_to_cache_async(symbol, market, log_func)
        last_sync_time[key] = now


# ==========================================
# 🔥 ПЕРИОДИЧЕСКОЕ ОБНОВЛЕНИЕ (Синхронизация с Binance)
# ==========================================
async def periodic_refresh(market='futures', log_func=print):
    global mexc_futures_symbols, mexc_spot_symbols

    while True:
        await asyncio.sleep(300)  # Проверка каждые 5 минут

        try:
            # 📊 Лог потребления памяти
            if _PSUTIL_AVAILABLE:
                import os as _os
                _rss_mb = psutil.Process(_os.getpid()).memory_info().rss / 1024 / 1024
                log_func(f"📊 RSS memory: {_rss_mb:.1f} MB")

            master_symbols = await get_master_symbols_async(market)

            if not master_symbols:
                continue
            old_symbols = set(mexc_futures_symbols if market == 'futures' else mexc_spot_symbols)
            new_active = []
            added = []
            removed = old_symbols - set(master_symbols)

            for symbol in master_symbols:
                if len(new_active) >= MAX_MONITORED_SYMBOLS:
                    break
                if symbol not in old_symbols:
                    saved_count = await init_order_book_async(symbol, market, log_func)
                    new_active.append(symbol)
                    added.append(symbol)
                    
                else:
                    new_active.append(symbol)

            if market == 'futures':
                mexc_futures_symbols = new_active
                if removed:
                    async with mexc_futures_lock:
                        for sym in removed:
                            remove_symbol_state('mexc', sym, 'futures')
                            last_sync_time.pop(f"mexc:futures:{sym}", None)
                import gc
                gc.collect()
                    


                if added or removed:
                    mexc_futures_reconnect_event.set()
                    
            else:
                mexc_spot_symbols = new_active
                if removed:
                    async with mexc_spot_lock:
                        for sym in removed:
                            remove_symbol_state('mexc', sym, 'spot')
                            last_sync_time.pop(f"mexc:spot:{sym}", None)
                import gc
                gc.collect()
                    


                if added or removed:
                    mexc_spot_reconnect_event.set()

        except Exception as e:
            log_func(f"❌ Ошибка в periodic_refresh(mexc {market}): {e}")


# ==========================================
# 🔥 ПРИНУДИТЕЛЬНЫЙ SYNC (каждые 30 сек)
# ==========================================
async def periodic_force_sync(log_func=print):
    """Принудительная синхронизация всех монет в Redis каждые 30 секунд."""
    while True:
        await asyncio.sleep(30)
        try:
            for symbol in list(mexc_futures_symbols):
                try:
                    await sync_to_cache_async(symbol, 'futures', log_func)
                except Exception:
                    pass

            for symbol in list(mexc_spot_symbols):
                try:
                    await sync_to_cache_async(symbol, 'spot', log_func)
                except Exception:
                    pass
        except Exception as e:
            log_func(f"❌ Ошибка periodic_force_sync: {e}")


# ==========================================
# 🔥 ГЛАВНАЯ ФУНКЦИЯ (С ожиданием мастер-списка)
# ==========================================
async def main_async(log_func=print):
    global mexc_futures_symbols, mexc_spot_symbols

    log_func("🚀 Запуск MEXC Async Monitor (WORKER NODE)...")

    # 🔥 Ждём, пока Binance опубликует мастер-список (максимум 60 секунд)
    master_f = await get_master_symbols_async('futures')
    master_s = await get_master_symbols_async('spot')

    attempts = 0
    while (not master_f and not master_s) and attempts < 12:
        await asyncio.sleep(5)
        attempts += 1
        master_f = await get_master_symbols_async('futures')
        master_s = await get_master_symbols_async('spot')

    if not master_f and not master_s:
        log_func("⚠️ Мастер-списки пусты после ожидания. MEXC будет ждать обновления.")

    # Инициализируем стаканы. Добавляем в активный список ТОЛЬКО если стакан загрузился успешно.
    active_futures = []
    for symbol in master_f[:MAX_MONITORED_SYMBOLS]:
        saved_count = await init_order_book_async(symbol, 'futures', log_func)
        active_futures.append(symbol)
        

    active_spot = []
    for symbol in master_s[:MAX_MONITORED_SYMBOLS]:
        saved_count = await init_order_book_async(symbol, 'spot', log_func)
        active_spot.append(symbol)
        

    mexc_futures_symbols = active_futures
    mexc_spot_symbols = active_spot

    

    tasks = [
        ws_listener('futures', log_func),
        ws_listener('spot', log_func),
        process_queue('futures', log_func),
        process_queue('spot', log_func),
        periodic_refresh('futures', log_func),
        periodic_refresh('spot', log_func),
        periodic_force_sync(log_func),  # 🔥 НОВАЯ ЗАДАЧА
    ]

    await asyncio.gather(*tasks)


def remove_symbol_state(exchange_name, symbol, market='futures'):
    """Полная очистка всего состояния символа из памяти монитора."""
    prefix = f"{exchange_name}_{market}"
    order_books = globals().get(f'{prefix}_order_books')
    density_ts = globals().get(f'{prefix}_density_timestamps')
    volume_stats = globals().get(f'{prefix}_volume_stats')
    mid_history = globals().get(f'{prefix}_mid_history')
    removed = globals().get(f'{prefix}_removed')
    first_load_done = globals().get(f'{prefix}_first_load_done')

    if order_books is not None:
        order_books.pop(symbol, None)
    if density_ts is not None:
        density_ts.pop(symbol, None)
    if volume_stats is not None:
        volume_stats.pop(symbol, None)
    if mid_history is not None:
        mid_history.pop(symbol, None)
    if removed is not None:
        removed.pop(symbol, None)
    if first_load_done is not None:
        first_load_done.discard(symbol)


def start_mexc_async_monitor(log_func=print):
    """Синхронная обёртка для запуска из Django"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    try:
        loop.run_until_complete(main_async(log_func))
    except Exception as e:
        log_func(f"❌ MEXC Async Monitor упал: {e}")
        import traceback
        log_func(traceback.format_exc())
    finally:
        try:
            loop.run_until_complete(close_http_client())
        except Exception:
            pass
        loop.close()