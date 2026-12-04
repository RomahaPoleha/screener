"""
Scalp Exclude — динамический точечный exclude монет mexc/gate, где сидят боты.

Логика:
- монитор биржи считает "бот-скор" (0..1) по уже собранным сигналам и кладёт его в кэш;
- exclude-тик (лёгкий, без реконнекта и merged) читает скоры, применяет гистерезис
  (K грязных подряд -> exclude, M чистых подряд -> возврат) и хранит состояние;
- монитор перед записью плотностей проверяет is_excluded(): если монета исключена —
  плотности не пишутся (монета не появляется в скальпе).

Fail-open: если фича выключена или состояние пусто — мониторим всё.
Фиче-флаг: ENABLE_SCALP_EXCLUDE=1.
Shadow-режим (по умолчанию включён при активной фиче): считаем и логируем, но не исключаем.
"""
import os
import time
import threading
from collections import defaultdict

from django.core.cache import cache
from django.conf import settings

# --- Конфиг: Django settings с fallback на env ---
def _env_or_setting(name, default):
    try:
        return getattr(settings, name, None)
    except Exception:
        return None


def _get_env(name, default):
    val = _env_or_setting(name, None)
    if val is not None:
        return val
    return os.getenv(name, default)

ENABLED = _get_env('ENABLE_SCALP_EXCLUDE', '0') == '1'
SHADOW = _get_env('SCALP_EXCLUDE_SHADOW', '1') != '0'
EXCHANGES = ('mexc', 'gate')
MARKETS = ('futures', 'spot')

DIRTY_THRESHOLD = float(_get_env('SCALP_EXCLUDE_DIRTY', '0.5'))
CLEAN_THRESHOLD = float(_get_env('SCALP_EXCLUDE_CLEAN', '0.4'))
K = max(1, int(_get_env('SCALP_EXCLUDE_K', '3')))
M = max(1, int(_get_env('SCALP_EXCLUDE_M', '3')))
TICK_INTERVAL = max(15, int(_get_env('SCALP_EXCLUDE_INTERVAL', '120')))
BOTSCORE_TTL = int(_get_env('SCALP_EXCLUDE_SCORE_TTL', '600'))

# Симметрия (те же константы, что в мониторах)
MAX_SYMMETRY_DISTANCE = 0.02
SYMMETRY_EPSILON = 0.01

# Односторонние стены (бот-стены с одинаковым объёмом на одной стороне)
WALL_MIN_LEVELS = 4
WALL_VOL_TOL = 0.10

_lock = threading.Lock()
# exchange -> symbol -> {'dirty': int, 'clean': int, 'excluded': bool, 'score': float, 'ts': float}
_state = {}


def _log(log_func, msg):
    try:
        log_func(msg)
    except Exception:
        pass


def _detect_one_sided_walls(densities, min_levels=WALL_MIN_LEVELS, vol_tol=WALL_VOL_TOL):
    """Обнаруживает односторонние стены: N+ уровней с одинаковым объёмом на одной стороне."""
    sides = defaultdict(list)
    for d in densities:
        sides[d.get('side')].append(d)

    wall_count = 0
    for side, levels in sides.items():
        if len(levels) < min_levels:
            continue
        volumes = sorted([d.get('volume', 0) for d in levels])
        i = 0
        while i < len(volumes):
            base_vol = volumes[i]
            group_size = 1
            j = i + 1
            while j < len(volumes) and abs(volumes[j] - base_vol) / max(base_vol, 1) <= vol_tol:
                group_size += 1
                j += 1
            if group_size >= min_levels:
                wall_count += group_size
            i = j

    return wall_count


def compute_bot_score(densities, layering_prices, mid):
    """Оценка "ботности" 0..1 по зеркальным парам, layering и односторонним стенам."""
    if not densities or not mid:
        return 0.0
    n = len(densities)
    if n == 0:
        return 0.0

    buys = [d for d in densities if d.get('side') == 'buy']
    sells = [d for d in densities if d.get('side') == 'sell']

    mirror_pairs = 0
    used = set()
    for b in buys:
        rb = (b['price'] - mid) / mid
        if abs(rb) > MAX_SYMMETRY_DISTANCE:
            continue
        best = None
        best_d = 1e9
        for s in sells:
            if id(s) in used:
                continue
            rs = (s['price'] - mid) / mid
            if abs(rs) > MAX_SYMMETRY_DISTANCE:
                continue
            d = abs(abs(rs) - abs(rb))
            if d < best_d:
                best_d = d
                best = s
        if best is not None and best_d <= SYMMETRY_EPSILON:
            used.add(id(b))
            used.add(id(best))
            mirror_pairs += 1

    mirror_ratio = (mirror_pairs * 2) / n
    layer_ratio = (len(layering_prices) / n) if layering_prices else 0.0

    wall_count = _detect_one_sided_walls(densities)
    wall_ratio = wall_count / n if n > 0 else 0.0

    score = 0.2 * mirror_ratio + 0.2 * layer_ratio + 0.6 * wall_ratio
    return max(0.0, min(1.0, score))


def store_bot_score(exchange, market, symbol, score):
    """Сохранить скор для последующей оценки тиком."""
    if not ENABLED:
        return
    try:
        cache.set(
            f"scalp:botscore:{exchange}:{market}:{symbol}",
            {'score': round(score, 4), 'ts': time.time()},
            BOTSCORE_TTL,
        )
    except Exception:
        pass


def is_excluded(exchange, symbol):
    """Горячий путь: проверка in-memory состояния (fail-open)."""
    if not ENABLED:
        return False
    with _lock:
        st = _state.get(exchange, {}).get(symbol)
        return bool(st and st.get('excluded'))


def _apply(exchange, symbol, score, log_func):
    """Обновить состояние с гистерезисом. Возвращает (changed, excluded)."""
    now = time.time()
    with _lock:
        ex = _state.setdefault(exchange, {})
        st = ex.get(symbol)
        if st is None:
            st = {'dirty': 0, 'clean': 0, 'excluded': False, 'score': 0.0, 'ts': now}
            ex[symbol] = st

        st['score'] = score
        st['ts'] = now

        if score >= DIRTY_THRESHOLD:
            st['dirty'] += 1
            st['clean'] = 0
        elif score <= CLEAN_THRESHOLD:
            st['clean'] += 1
            st['dirty'] = 0
        else:
            # серая зона — не меняем счётчики
            pass

        changed = False
        if not st['excluded'] and st['dirty'] >= K:
            st['excluded'] = True
            changed = True
        elif st['excluded'] and st['clean'] >= M:
            st['excluded'] = False
            changed = True

        excluded = st['excluded']
        dirty = st['dirty']
        clean = st['clean']

    if changed:
        _log(log_func, f"[scalp-exclude] {exchange}:{symbol} -> excluded={excluded} (score={score:.2f}, dirty={dirty}, clean={clean})")
    return changed, excluded


def _delete_density_keys(exchange, symbol):
    for market in MARKETS:
        try:
            cache.delete(f"scalp:{market}:{exchange}:{symbol}")
        except Exception:
            pass


def _publish(exchange, log_func):
    """Сохранить exclude-сет биржи в кэш (для наблюдаемости/персиста)."""
    with _lock:
        items = [
            {'symbol': sym, 'score': round(v.get('score', 0.0), 4),
             'excluded': bool(v.get('excluded')), 'ts': v.get('ts', 0)}
            for sym, v in _state.get(exchange, {}).items()
        ]
    try:
        cache.set(f"scalp:exclude:{exchange}", items, BOTSCORE_TTL * 4)
    except Exception:
        pass


def _evaluate_exchange(exchange, master_by_market, log_func):
    for market in MARKETS:
        symbols = master_by_market.get(market) or []
        for symbol in symbols:
            key = f"scalp:botscore:{exchange}:{market}:{symbol}"
            try:
                data = cache.get(key)
            except Exception:
                data = None
            if not data:
                continue
            score = float(data.get('score', 0.0))
            changed, excluded = _apply(exchange, symbol, score, log_func)
            if changed and excluded and not SHADOW:
                _delete_density_keys(exchange, symbol)
    _publish(exchange, log_func)


def _get_masters():
    out = {}
    for market in MARKETS:
        try:
            out[market] = cache.get(f"scalp:master:{market}") or []
        except Exception:
            out[market] = []
    return out


def run_tick_once(log_func=print):
    """Один проход оценки (для тестов/ручного вызова)."""
    masters = _get_masters()
    for exchange in EXCHANGES:
        _evaluate_exchange(exchange, masters, log_func)


def start_exclude_thread(log_func=print):
    """Запустить exclude-тик в отдельном потоке (daemon)."""
    if not ENABLED:
        _log(log_func, "[scalp-exclude] выключен (ENABLE_SCALP_EXCLUDE!=1)")
        return None

    def _loop():
        _log(log_func, f"[scalp-exclude] запущен (shadow={SHADOW}, K={K}, M={M}, interval={TICK_INTERVAL}s)")
        while True:
            try:
                run_tick_once(log_func)
            except Exception as e:
                _log(log_func, f"[scalp-exclude] ошибка тика: {e}")
            time.sleep(TICK_INTERVAL)

    t = threading.Thread(target=_loop, name='Scalp-Exclude-Tick', daemon=True)
    t.start()
    return t