"""
Gate Monitor ASYNC — WORKER NODE
Читает список монет из Redis (мастер-список от Binance)
"""
import asyncio
import json
import time
import aiohttp
import websockets
from django.core.cache import cache
import ccxt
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

# Поддержка старых и новых версий ccxt
GateExchange = getattr(ccxt, 'gateio', None) or getattr(ccxt, 'gate', None)
if GateExchange is None:
    raise ImportError("ccxt не поддерживает Gate.io (нет ни 'gateio' ни 'gate')")

# ==========================================
# ГЛОБАЛЬНЫЕ ЭКЗЕМПЛЯРЫ CCXT (Безопасная оптимизация)
# ==========================================
ccxt_futures_exchange = GateExchange({
    'enableRateLimit': True,
    'timeout': 15000,
    'options': {'defaultType': 'swap'}
})
ccxt_spot_exchange = GateExchange({
    'enableRateLimit': True,
    'timeout': 15000,
    'options': {'defaultType': 'spot'}
})

# ==========================================
# ГЛОБАЛЬНОЕ СОСТОЯНИЕ — FUTURES
# ==========================================
gate_futures_order_books = {}
gate_futures_density_timestamps = {}
gate_futures_symbols = []
gate_futures_message_queue = asyncio.Queue(maxsize=10000)
gate_futures_lock = asyncio.Lock()
gate_futures_reconnect_event = asyncio.Event()
gate_futures_volume_stats = {}  # symbol -> {price: {min, max, sum, count}}
gate_futures_mid_history = {}   # symbol -> [(timestamp, mid)]
gate_futures_removed = {}       # symbol -> [(price, removal_time, rel)]
gate_contract_sizes = {}
# ==========================================
# ГЛОБАЛЬНОЕ СОСТОЯНИЕ — SPOT
# ==========================================
gate_spot_order_books = {}
gate_spot_density_timestamps = {}
gate_spot_symbols = []
gate_spot_message_queue = asyncio.Queue(maxsize=10000)
gate_spot_lock = asyncio.Lock()
gate_spot_reconnect_event = asyncio.Event()
gate_spot_volume_stats = {}  # symbol -> {price: {min, max, sum, count}}
gate_spot_mid_history = {}   # symbol -> [(timestamp, mid)]
gate_spot_removed = {}       # symbol -> [(price, removal_time, rel)]

# Защита от мгновенного созревания при очистке стакана спуфером
gate_futures_first_load_done = set()
gate_spot_first_load_done = set()

# URLs — У Gate РАЗНЫЕ WS URL для futures и spot
GATE_FUTURES_WS_URL = "wss://fx-ws.gateio.ws/v4/ws/usdt"
GATE_SPOT_WS_URL = "wss://api.gateio.ws/ws/v4/"
GATE_FUTURES_REST_URL = "https://api.gateio.ws/api/v4/futures/usdt/order_book?contract={}_USDT&limit=50"
GATE_SPOT_REST_URL = "https://api.gateio.ws/api/v4/spot/order_book?currency_pair={}_USDT&limit=50"

# Rate limiting — у Gate интервал 10 сек
last_sync_time = {}
gate_spot_last_sync_time = {}

MIN_AGE_SECONDS = 180
CACHE_TTL = 30
SYNC_INTERVAL = 10

_http_client = None

# ==========================================
# MEMORY LEAK PREVENTION CONSTANTS (из memory_config)
# ==========================================
# MAX_STATS_PER_SYMBOL, MAX_TS_AGE_SEC, MAX_REMOVED_PER_SYMBOL, MAX_MID_HISTORY — из memory_config
# Детекция "гуляющей" плотности, следующей за ценой
MOVING_REL_EPSILON = 0.001      # порог изменения относительного расстояния уровня
MOVING_MID_THRESHOLD = 0.002    # порог сдвига mid-цены
MOVING_WINDOW_SEC = 60          # окно наблюдения
# Уровень, снятый близко к mid (touch-and-pull), не показываем 120 сек
TOUCH_PULL_DISTANCE = 0.005
REL_HISTORY_SIZE = 5            # размер истории относительных расстояний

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
        print(f"❌ Ошибка чтения master-списка gate {market}: {e}")
        return []


async def get_master_symbols_async(market='futures'):
    """Асинхронная обёртка для чтения мастер-списка"""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _fetch_master_symbols_sync, market)


# ==========================================
# ПАРСИНГ УРОВНЕЙ (два формата: dict и list)
# ==========================================
def parse_levels(levels):
    """Парсит уровни Gate: futures = {p, s}, spot = [price, size]"""
    result = {}
    for row in levels:
        try:
            if isinstance(row, dict):
                p = float(row.get('p', 0))
                q = abs(float(row.get('s', 0)))
            elif isinstance(row, (list, tuple)):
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
# ИНИЦИАЛИЗАЦИЯ СТАКАНОВ (async HTTP)
# ==========================================
async def init_order_book_async(symbol, market='futures', log_func=print):
    """Инициализация стакана через async HTTP"""
    try:
        # 🔥 Нормализуем символ: 'BTCUSDT' или 'BTC_USDT' превращаем в 'BTC'
        clean_symbol = symbol.upper().replace('USDT', '').replace('_', '')

        url = (GATE_FUTURES_REST_URL if market == 'futures' else GATE_SPOT_REST_URL).format(clean_symbol)

        client = await get_http_client()
        async with client.get(url) as resp:
            if resp.status >= 500:
                log_func(f"⚠️ gate {market} {symbol}: HTTP {resp.status}")
                return 0
            if resp.status != 200:
                return 0
            data = await resp.json()

        # Gate специфика: может вернуть список вместо объекта
        if isinstance(data, list):
            log_func(f"⚠️ gate {market} {symbol}: API вернул список")
            return 0
        if not isinstance(data, dict):
            log_func(f"⚠️ gate {market} {symbol}: неожиданный тип {type(data)}")
            return 0

        # Gate ошибка в формате {label, message} (например, если монета не поддерживается)
        if 'label' in data or 'message' in data:
            return 0

        if 'asks' not in data and 'bids' not in data:
            log_func(f"⚠️ gate {market} {symbol}: нет asks/bids в ответе")
            return 0

        raw_bids = data.get('bids') or []
        raw_asks = data.get('asks') or []

        bids = parse_levels(raw_bids)
        asks = parse_levels(raw_asks)

        # Ограничение уровнями по объёму (топ-N по price*qty)
        def _top_levels(levels, limit):
            items = sorted(levels.items(), key=lambda kv: kv[0] * kv[1], reverse=True)
            return dict(items[:limit])

        bids = _top_levels(bids, MAX_ORDER_BOOK_LEVELS)
        asks = _top_levels(asks, MAX_ORDER_BOOK_LEVELS)

        if not bids and not asks:
            return 0

        if market == 'futures':
            async with gate_futures_lock:
                gate_futures_order_books[symbol] = {'bids': bids, 'asks': asks}
                gate_futures_density_timestamps[symbol] = {}
        else:
            async with gate_spot_lock:
                gate_spot_order_books[symbol] = {'bids': bids, 'asks': asks}
                gate_spot_density_timestamps[symbol] = {}

        saved_count = await sync_to_cache_async(symbol, market, log_func)
        
        return saved_count

    except Exception as e:
        log_func(f"❌ init_order_book_async(gate {market} {symbol}): {e}")
        return 0


# ==========================================
# СИНХРОНИЗАЦИЯ В REDIS (async) — ИСПРАВЛЕНО
# ==========================================
# ==========================================
# СИНХРОНИЗАЦИЯ В REDIS (async) — как в recon.js + анти-спуфинг
# ==========================================
# Пороги для детекции симметричных (двусторонних) спуф-плотностей
SYMMETRY_EPSILON = 0.01          # 1% — допустимая разница расстояний от mid
MAX_SYMMETRY_DISTANCE = 0.02     # 2% — максимальное расстояние уровня от mid

# Детекция повторяющихся объёмов (volume clustering)
CLUSTER_MIN_LEVELS = 4
CLUSTER_MIN_STEP = 0.005
CLUSTER_MAX_STEP = 0.02
CLUSTER_STEP_TOL = 0.003
CLUSTER_MIN_VOLUME = 1000

# Детекция layering (ступенчатых плотностей)
LAYERING_MIN_LEVELS = 5
LAYERING_CV_THRESHOLD = 0.15
LAYERING_MAX_DISTANCE = 0.02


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
            async with gate_futures_lock:
                book = gate_futures_order_books.get(symbol, {})
                ts = gate_futures_density_timestamps.get(symbol, {})
                stats = gate_futures_volume_stats.get(symbol, {})
                mid_history = gate_futures_mid_history
                if not book:
                    return 0
        else:
            async with gate_spot_lock:
                book = gate_spot_order_books.get(symbol, {})
                ts = gate_spot_density_timestamps.get(symbol, {})
                stats = gate_spot_volume_stats.get(symbol, {})
                mid_history = gate_spot_mid_history
                if not book:
                    return 0

        key = f"scalp:{market}:gate:{symbol}"
        now = time.time()

        densities = []
        first_load_set = gate_futures_first_load_done if market == 'futures' else gate_spot_first_load_done
        is_first_load = symbol not in first_load_set

        if is_first_load:
            first_load_set.add(symbol)

        new_stats = {}

        # 🔥 СОБИРАЕМ ВСЕ ТЕКУЩИЕ ЦЕНЫ ИЗ СТАКАНА
        current_prices = set(book.get('bids', {}).keys()) | set(book.get('asks', {}).keys())

        # Текущая mid-цена для детекции гуляющих плотностей
        bids_keys = list(book.get('bids', {}).keys())
        asks_keys = list(book.get('asks', {}).keys())
        mid = None
        if bids_keys and asks_keys:
            mid = (max(bids_keys) + min(asks_keys)) / 2

        # Обновляем историю mid-цены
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

        MOVING_EPSILON = 0.002   # 0.2% — коридор относительного расстояния
        RECENT_WINDOW = 60       # сек — окно для сопоставления сдвига

        removed_store = gate_futures_removed if market == 'futures' else gate_spot_removed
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

                volume = qty * price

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

                # 1. ГИСТЕРЕЗИС
                is_mature = (price in ts) and ((now - ts[price]) >= MIN_AGE_SECONDS)
                # Целевой порог для "созревшей" плотности
                target_min = DENSITY_MIN_VOLUME_FUTURES if market == 'futures' else DENSITY_MIN_VOLUME_SPOT
                # Для "несозревшей" делаем порог чуть выше (на 20%), чтобы отсечь мгновенный шум
                min_volume = target_min if is_mature else int(target_min * DENSITY_IMMATURE_FACTOR)

                if volume < min_volume:
                    if price in ts:
                        ts.pop(price, None)
                    continue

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
                    'exchange': 'gate'
                })

# Детекция повторяющихся объёмов (volume clustering)
        densities = _detect_volume_clustering(densities, mid, log_func, symbol)

# Детекция layering (анализ стакана): отсеиваем кандидатов
        layering_prices = _detect_layering(book, mid, log_func, symbol, market)
        if layering_prices:
            before = len(densities)
            densities = [d for d in densities if d['price'] not in layering_prices]

# Бот-скор для динамического exclude (mexc/gate)
        scalp_exclude.store_bot_score('gate', market, symbol,
                                      scalp_exclude.compute_bot_score(densities, layering_prices, mid))

# Анти-спуф: отсекаем симметричные пары плотностей сверху/снизу цены
        densities = _filter_symmetric_spoofs(densities, mid, log_func, symbol)

        # 🔥 НОВОЕ: Удаляем "мертвые" плотности, которых нет в текущем стакане
        prices_to_remove = [p for p in ts.keys() if p not in current_prices]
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
        if scalp_exclude.is_excluded('gate', symbol):
            densities = []

        try:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, cache.set, key, densities, CACHE_TTL)
        except RuntimeError:
            pass

        if market == 'futures':
            async with gate_futures_lock:
                gate_futures_density_timestamps[symbol] = ts
                gate_futures_volume_stats[symbol] = new_stats
        else:
            async with gate_spot_lock:
                gate_spot_density_timestamps[symbol] = ts
                gate_spot_volume_stats[symbol] = new_stats

        return len(densities)

    except Exception as e:
        log_func(f"❌ sync_to_cache_async(gate {market} {symbol}): {e}")
        return 0


# ==========================================
# HEARTBEAT — серверный time для Gate
# ==========================================
async def ws_heartbeat(ws, market='futures', log_func=print):
    """Gate требует heartbeat с серверным timestamp каждые 17 секунд"""
    try:
        while True:
            await asyncio.sleep(17)
            try:
                channel = "futures.ping" if market == 'futures' else "spot.ping"
                await ws.send(json.dumps({
                    "time": int(time.time()),
                    "channel": channel
                }))
            except (websockets.exceptions.ConnectionClosed, Exception) as e:
                return
    except asyncio.CancelledError:
        return


# ==========================================
# WEBSOCKET LISTENER (async)
# ==========================================
async def ws_listener(market='futures', log_func=print):
    global gate_futures_symbols, gate_spot_symbols

    reconnect_event = gate_futures_reconnect_event if market == 'futures' else gate_spot_reconnect_event
    ws_url = GATE_FUTURES_WS_URL if market == 'futures' else GATE_SPOT_WS_URL

    while True:
        try:
            symbols = gate_futures_symbols if market == 'futures' else gate_spot_symbols

            if not symbols:
                await asyncio.sleep(5)
                continue

            async with websockets.connect(ws_url, ping_interval=None, ping_timeout=None) as ws:
                heartbeat_task = asyncio.create_task(ws_heartbeat(ws, market, log_func))

                try:
                    # Gate специфика: подписка с payload в виде списка
                    if market == 'futures':
                        for symbol in symbols:
                            clean_symbol = symbol.upper().replace('USDT', '').replace('_', '')  # 🔥 ДОБАВИТЬ ЭТУ СТРОКУ
                            msg = {
                                "time": int(time.time()),
                                "channel": "futures.order_book_update",
                                "event": "subscribe",
                                "payload": [f"{clean_symbol}_USDT", "100ms", "100"]  # 🔥 ИСПОЛЬЗОВАТЬ clean_symbol
                            }
                            await ws.send(json.dumps(msg))
                    else:
                        for symbol in symbols:
                            clean_symbol = symbol.upper().replace('USDT', '').replace('_', '')  # 🔥 ДОБАВИТЬ ЭТУ СТРОКУ
                            msg = {
                                "time": int(time.time()),
                                "channel": "spot.order_book_update",
                                "event": "subscribe",
                                "payload": [f"{clean_symbol}_USDT", "100ms"]  # 🔥 ИСПОЛЬЗОВАТЬ clean_symbol
                            }
                            await ws.send(json.dumps(msg))

                    

                    while True:
                        if reconnect_event.is_set():
                            reconnect_event.clear()
                            
                            break

                        try:
                            message = await asyncio.wait_for(ws.recv(), timeout=1.0)
                        except asyncio.TimeoutError:
                            continue

                        queue = gate_futures_message_queue if market == 'futures' else gate_spot_message_queue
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
            log_func(f"❌ gate {market} WS ошибка: {e}, переподключение через 5 сек")
            await asyncio.sleep(5)


# ==========================================
# ОБРАБОТКА ОЧЕРЕДИ (async)
# ==========================================
async def process_queue(market='futures', log_func=print):
    queue = gate_futures_message_queue if market == 'futures' else gate_spot_message_queue
    expected_channel = 'futures.order_book_update' if market == 'futures' else 'spot.order_book_update'

    while True:
        try:
            message = await queue.get()
            data = json.loads(message)

            # Пропускаем heartbeat и служебные
            if data.get('event') in ('pong', 'connected'):
                continue
            if data.get('channel') in ('futures.ping', 'spot.ping'):
                continue
            if data.get('channel') != expected_channel:
                continue

            result = data.get('result')
            if not result:
                continue

            contract = result.get('s')
            if not contract:
                continue
            symbol = contract.replace('_USDT', '')

            is_full = result.get('full', False)
            raw_bids = result.get('b') or []
            raw_asks = result.get('a') or []

            if is_full:
                await handle_snapshot_async(symbol, raw_bids, raw_asks, market, log_func)
            elif raw_bids or raw_asks:
                await handle_update_async(symbol, raw_bids, raw_asks, market, log_func)

        except Exception as e:
            log_func(f"❌ gate {market} process_queue ошибка: {e}")


async def handle_snapshot_async(symbol, raw_bids, raw_asks, market, log_func):
    new_bids = parse_levels(raw_bids)
    new_asks = parse_levels(raw_asks)

    if market == 'futures':
        async with gate_futures_lock:
            old_ts = gate_futures_density_timestamps.get(symbol, {})
            old_stats = gate_futures_volume_stats.get(symbol, {})
            old_book = gate_futures_order_books.get(symbol, {})
            _ob = list(old_book.get('bids', {}).keys())
            _oa = list(old_book.get('asks', {}).keys())
            _omid = (max(_ob) + min(_oa)) / 2 if _ob and _oa else None
            new_ts = {p: old_ts[p] for p in new_bids if p in old_ts}
            new_ts.update({p: old_ts[p] for p in new_asks if p in old_ts})
            new_stats = {p: old_stats[p] for p in new_bids if p in old_stats}
            new_stats.update({p: old_stats[p] for p in new_asks if p in old_stats})
            if _omid is not None:
                for p in (set(old_ts) - set(new_ts)):
                    gate_futures_removed.setdefault(symbol, []).append((p, time.time(), (p - _omid) / _omid))
                    if len(gate_futures_removed[symbol]) > MAX_REMOVED_PER_SYMBOL:
                        gate_futures_removed[symbol] = gate_futures_removed[symbol][-MAX_REMOVED_PER_SYMBOL:]

            gate_futures_order_books[symbol] = {'bids': new_bids, 'asks': new_asks}
            gate_futures_density_timestamps[symbol] = new_ts
            gate_futures_volume_stats[symbol] = new_stats
    else:
        async with gate_spot_lock:
            old_ts = gate_spot_density_timestamps.get(symbol, {})
            old_stats = gate_spot_volume_stats.get(symbol, {})
            old_book = gate_spot_order_books.get(symbol, {})
            _ob = list(old_book.get('bids', {}).keys())
            _oa = list(old_book.get('asks', {}).keys())
            _omid = (max(_ob) + min(_oa)) / 2 if _ob and _oa else None
            new_ts = {p: old_ts[p] for p in new_bids if p in old_ts}
            new_ts.update({p: old_ts[p] for p in new_asks if p in old_ts})
            new_stats = {p: old_stats[p] for p in new_bids if p in old_stats}
            new_stats.update({p: old_stats[p] for p in new_asks if p in old_stats})
            if _omid is not None:
                for p in (set(old_ts) - set(new_ts)):
                    gate_spot_removed.setdefault(symbol, []).append((p, time.time(), (p - _omid) / _omid))
                    if len(gate_spot_removed[symbol]) > MAX_REMOVED_PER_SYMBOL:
                        gate_spot_removed[symbol] = gate_spot_removed[symbol][-MAX_REMOVED_PER_SYMBOL:]

            gate_spot_order_books[symbol] = {'bids': new_bids, 'asks': new_asks}
            gate_spot_density_timestamps[symbol] = new_ts
            gate_spot_volume_stats[symbol] = new_stats

    await sync_to_cache_async(symbol, market, log_func)


async def handle_update_async(symbol, bids_delta, asks_delta, market, log_func):
    rate_dict = last_sync_time if market == 'futures' else gate_spot_last_sync_time

    if market == 'futures':
        async with gate_futures_lock:
            if symbol not in gate_futures_order_books:
                return
            book = gate_futures_order_books[symbol]
            ts = gate_futures_density_timestamps.get(symbol, {})
            changed = False

            for row in bids_delta:
                try:
                    if isinstance(row, dict):
                        price = float(row.get('p', 0))
                        qty = abs(float(row.get('s', 0)))
                    else:
                        price = float(row[0])
                        qty = abs(float(row[1]))

                    if qty == 0:
                        if price in book['bids']:
                            _bids = list(book['bids'].keys())
                            _asks = list(book['asks'].keys())
                            _mid = (max(_bids) + min(_asks)) / 2 if _bids and _asks else None
                            _removed = gate_futures_removed if market == 'futures' else gate_spot_removed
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
                except Exception:
                    continue

            for row in asks_delta:
                try:
                    if isinstance(row, dict):
                        price = float(row.get('p', 0))
                        qty = abs(float(row.get('s', 0)))
                    else:
                        price = float(row[0])
                        qty = abs(float(row[1]))

                    if qty == 0:
                        if price in book['asks']:
                            _bids = list(book['bids'].keys())
                            _asks = list(book['asks'].keys())
                            _mid = (max(_bids) + min(_asks)) / 2 if _bids and _asks else None
                            _removed = gate_futures_removed if market == 'futures' else gate_spot_removed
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
                except Exception:
                    continue

            if changed:
                gate_futures_density_timestamps[symbol] = ts
    else:
        async with gate_spot_lock:
            if symbol not in gate_spot_order_books:
                return
            book = gate_spot_order_books[symbol]
            ts = gate_spot_density_timestamps.get(symbol, {})
            changed = False

            for row in bids_delta:
                try:
                    if isinstance(row, dict):
                        price = float(row.get('p', 0))
                        qty = abs(float(row.get('s', 0)))
                    else:
                        price = float(row[0])
                        qty = abs(float(row[1]))

                    if qty == 0:
                        if price in book['bids']:
                            _bids = list(book['bids'].keys())
                            _asks = list(book['asks'].keys())
                            _mid = (max(_bids) + min(_asks)) / 2 if _bids and _asks else None
                            _removed = gate_futures_removed if market == 'futures' else gate_spot_removed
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
                except Exception:
                    continue

            for row in asks_delta:
                try:
                    if isinstance(row, dict):
                        price = float(row.get('p', 0))
                        qty = abs(float(row.get('s', 0)))
                    else:
                        price = float(row[0])
                        qty = abs(float(row[1]))

                    if qty == 0:
                        if price in book['asks']:
                            _bids = list(book['bids'].keys())
                            _asks = list(book['asks'].keys())
                            _mid = (max(_bids) + min(_asks)) / 2 if _bids and _asks else None
                            _removed = gate_futures_removed if market == 'futures' else gate_spot_removed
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
                except Exception:
                    continue

            if changed:
                gate_spot_density_timestamps[symbol] = ts

    # Rate limit: Gate требует 10 сек!
    key = f"gate:{market}:{symbol}"
    now = time.time()
    if now - rate_dict.get(key, 0.0) >= SYNC_INTERVAL:
        await sync_to_cache_async(symbol, market, log_func)
        rate_dict[key] = now


# ==========================================
# 🔥 ПЕРИОДИЧЕСКОЕ ОБНОВЛЕНИЕ (Синхронизация с Binance)
# ==========================================
async def periodic_refresh(market='futures', log_func=print):
    global gate_futures_symbols, gate_spot_symbols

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
            old_symbols = set(gate_futures_symbols if market == 'futures' else gate_spot_symbols)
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
                gate_futures_symbols = new_active
                if removed:
                    async with gate_futures_lock:
                        for sym in removed:
                            remove_symbol_state('gate', sym, 'futures')
                            last_sync_time.pop(f"gate:futures:{sym}", None)
                import gc
                gc.collect()
                    


                if added or removed:
                    gate_futures_reconnect_event.set()
                    
            else:
                gate_spot_symbols = new_active
                if removed:
                    async with gate_spot_lock:
                        for sym in removed:
                            remove_symbol_state('gate', sym, 'spot')
                            gate_spot_last_sync_time.pop(f"gate:spot:{sym}", None)
                import gc
                gc.collect()
                    


                if added or removed:
                    gate_spot_reconnect_event.set()

        except Exception as e:
            log_func(f"❌ Ошибка в periodic_refresh(gate {market}): {e}")


# ==========================================
# 🔥 ПРИНУДИТЕЛЬНЫЙ SYNC (каждые 30 сек)
# ==========================================
async def periodic_force_sync(log_func=print):
    """Принудительная синхронизация всех монет в Redis каждые 30 секунд."""
    while True:
        await asyncio.sleep(30)
        try:
            for symbol in list(gate_futures_symbols):
                try:
                    await sync_to_cache_async(symbol, 'futures', log_func)
                except Exception:
                    pass

            for symbol in list(gate_spot_symbols):
                try:
                    await sync_to_cache_async(symbol, 'spot', log_func)
                except Exception:
                    pass
        except Exception as e:
            log_func(f"❌ Ошибка periodic_force_sync: {e}")


async def load_gate_contract_sizes(log_func=print):
    """Загружает актуальные размеры контрактов (contract_size) через CCXT"""
    global gate_contract_sizes
    try:
        

        # ✅ ИСПРАВЛЕНИЕ 1: Убираем await, так как load_markets() синхронный
        markets = ccxt_futures_exchange.load_markets()

        for symbol, market_data in markets.items():
            base_currency = market_data.get('base')
            contract_size = market_data.get('contractSize', 1.0)

            if base_currency and contract_size:
                # ✅ Сохраняем в верхнем регистре для надежного поиска
                gate_contract_sizes[base_currency.upper()] = float(contract_size)

        

        # 🔍 Отладка: проверяем, загрузился ли BTC
        if 'BTC' in gate_contract_sizes:
                pass


    except Exception as e:
        log_func(f"❌ Ошибка загрузки спецификаций Gate.io: {e}")
        import traceback
        log_func(traceback.format_exc())


# ==========================================
# 🔥 ГЛАВНАЯ ФУНКЦИЯ (С ожиданием мастер-списка)
# ==========================================
async def main_async(log_func=print):
    global gate_futures_symbols, gate_spot_symbols

    log_func("🚀 Запуск Gate Async Monitor (WORKER NODE)...")

    # 🔥 ДОБАВИТЬ ЭТУ СТРОКУ ЗДЕСЬ (перед ожиданием мастер-списка):
    await load_gate_contract_sizes(log_func)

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
        log_func("⚠️ Мастер-списки пусты после ожидания. Gate будет ждать обновления.")

    # Инициализируем стаканы. Добавляем в активный список ТОЛЬКО если стакан загрузился успешно.
    active_futures = []
    for symbol in master_f[:MAX_MONITORED_SYMBOLS]:
        saved_count = await init_order_book_async(symbol, 'futures', log_func)
        active_futures.append(symbol)
        

    active_spot = []
    for symbol in master_s[:MAX_MONITORED_SYMBOLS]:
        saved_count = await init_order_book_async(symbol, 'spot', log_func)
        active_spot.append(symbol)
        

    gate_futures_symbols = active_futures
    gate_spot_symbols = active_spot

    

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


def start_gate_async_monitor(log_func=print):
    """Синхронная обёртка для запуска из Django"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    try:
        loop.run_until_complete(main_async(log_func))
    except Exception as e:
        log_func(f"❌ Gate Async Monitor упал: {e}")
        import traceback
        log_func(traceback.format_exc())
    finally:
        try:
            loop.run_until_complete(close_http_client())
        except Exception:
            pass
        loop.close()