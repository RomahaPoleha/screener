import ccxt
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.core.cache import cache
from django.shortcuts import render, redirect
from django.http import FileResponse, Http404
from django.contrib.auth import login
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django import forms
from django.core import signing
from django.core.mail import send_mail
from .verification_mail import send_verification, DeliveryError
from django.template.loader import render_to_string
from django.conf import settings
from pathlib import Path
import time
from . import coin_selection
from .models import UserProfile
from .density_config import (
    DENSITY_MIN_VOLUME_FUTURES,
    DENSITY_MIN_VOLUME_SPOT,
    DENSITY_MIN_VOLUME_ALPHA,
    DENSITY_IMMATURE_FACTOR,
)

try:
    import psutil
    _PSUTIL_AVAILABLE = True
except ImportError:
    _PSUTIL_AVAILABLE = False


import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


class RegisterForm(UserCreationForm):
    """Р¤РѕСЂРјР° СЂРµРіРёСЃС‚СЂР°С†РёРё СЃ email"""
    email = forms.EmailField(
        required=True,
        label='Email',
        widget=forms.EmailInput(attrs={'class': 'form-input', 'placeholder': 'email@example.com'})
    )
    agree_terms = forms.BooleanField(
        required=True,
        label='Согласен с пользовательским соглашением',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        error_messages={'required': 'Необходимо принять пользовательское соглашение'},
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-input')

        self.fields['username'].label = 'Логин'
        self.fields['username'].help_text = 'Только буквы, цифры и символы @/./+/-/_'
        self.fields['username'].error_messages.update({
            'required': 'Введите логин',
            'invalid': 'Недопустимые символы в логине',
            'unique': 'Пользователь с таким логином уже существует',
        })

        self.fields['email'].label = 'Email'
        self.fields['email'].help_text = 'На этот адрес придёт ссылка для подтверждения'
        self.fields['email'].error_messages.update({
            'required': 'Введите email',
            'invalid': 'Введите корректный email',
        })

        self.fields['password1'].label = 'Пароль'
        self.fields['password1'].help_text = 'Не менее 8 символов, не слишком простой и не похожий на логин'
        self.fields['password1'].error_messages.update({
            'required': 'Введите пароль',
        })

        self.fields['password2'].label = 'Подтверждение пароля'
        self.fields['password2'].help_text = 'Повторите пароль'
        self.fields['password2'].error_messages.update({
            'required': 'Повторите пароль',
        })

        self.fields['password1'].widget.render_value = True
        self.fields['password2'].widget.render_value = True

    def validate_password_for_user(self, user, password_field_name='password2'):
        password = self.cleaned_data.get(password_field_name)
        if password:
            try:
                password_validation.validate_password(password, user)
            except forms.ValidationError as error:
                translated = []
                for message in error.messages:
                    low = str(message).lower()
                    if 'too short' in low:
                        translated.append('Пароль слишком короткий.')
                    elif 'too common' in low:
                        translated.append('Пароль слишком простой.')
                    elif 'too similar' in low or 'too close' in low:
                        translated.append('Пароль слишком похож на логин или email.')
                    elif 'entirely numeric' in low or 'only numeric' in low:
                        translated.append('Пароль не может состоять только из цифр.')
                    else:
                        translated.append(str(message))
                self.add_error(password_field_name, forms.ValidationError(translated))

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
        return user

# Глобальная сессия для переиспользования TCP-соединений (Keep-Alive)
# Это главный секрет ускорения повторных запросов к одним и тем же биржам
_http_session = None


def register(request):
    """Регистрация нового пользователя с подтверждением email"""
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = False  # Не активируем до подтверждения email
            user.save()

            # Создаём профиль и генерируем токен
            profile = UserProfile.objects.create(user=user)
            token = profile.generate_verification_token()

            # Формируем ссылку для подтверждения
            verify_url = request.build_absolute_uri(f'/accounts/verify/{token}/')

            try:
                send_verification(user, verify_url)
            except DeliveryError as error:
                return render(request, 'screener/check_email.html', {
                    'email': user.email, 'send_failed': True,
                    'error_id': error.reference,
                }, status=503)
            return render(request, 'screener/check_email.html', {'email': user.email})
    else:
        form = RegisterForm()
    return render(request, 'screener/register.html', {'form': form})


def verify_email(request, token):
    """РџРѕРґС‚РІРµСЂР¶РґРµРЅРёРµ email РїРѕ С‚РѕРєРµРЅСѓ"""
    user = UserProfile.verify_token(token)
    if user:
        user.is_active = True
        user.save(update_fields=['is_active'])
        UserProfile.objects.filter(user=user).update(email_verified=True, verification_token='', token_created=None)
        login(request, user)
        return render(request, 'screener/verify_success.html')
    return render(request, 'screener/verify_failed.html')


@require_http_methods(["POST"])
def resend_verification(request):
    email = request.POST.get('email', '').strip()
    # Same neutral response for unknown and already active addresses.
    user = User.objects.filter(email__iexact=email, is_active=False).first()
    if user:
        # Limit outbound mail without exposing whether an account exists.
        import hashlib
        key = 'verification-resend:' + hashlib.sha256(email.lower().encode()).hexdigest()
        if cache.add(key, True, 60):
            profile, _ = UserProfile.objects.get_or_create(user=user)
            # Reuse a valid token: a failed resend must not invalidate an earlier email.
            token = profile.verification_token
            if not token or UserProfile.verify_token(token) is None:
                token = profile.generate_verification_token()
            verify_url = request.build_absolute_uri(f'/accounts/verify/{token}/')
            try:
                send_verification(user, verify_url)
            except DeliveryError as error:
                return render(request, 'screener/check_email.html', {
                    'email': email, 'send_failed': True, 'error_id': error.reference,
                }, status=503)
    return render(request, 'screener/check_email.html', {'email': email, 'resend_requested': True})


def privacy_policy(request):
    return render(request, 'screener/privacy.html')

def terms_of_service(request):
    return render(request, 'screener/terms.html')
    """Повторная отправка письма подтверждения"""
    email = request.POST.get('email')
    try:
        users = User.objects.filter(email=email)
        if not users.exists():
            pass  # Не сообщаем, существует ли email (безопасность)
        else:
            user = users.first()
            if user.is_active:
                return render(request, 'screener/check_email.html', {
                    'email': email,
                    'already_active': True,
                })

            profile, _ = UserProfile.objects.get_or_create(user=user)
            token = profile.generate_verification_token()
            verify_url = request.build_absolute_uri(f'/accounts/verify/{token}/')

            html_message = render_to_string('screener/email/verify_email.html', {
                'username': user.username,
                'verify_url': verify_url,
            })
            send_mail(
                subject='Подтверждение email — ReconAve',
                message=f'Привет, {user.username}!\n\nПодтверди email: {verify_url}\n\nСсылка действительна 24 часа.',
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                html_message=html_message,
                fail_silently=False,
            )
    except Exception as e:
        print(f"Resend email error: {e}")

    return render(request, 'screener/check_email.html', {'email': email, 'resent': True})


def get_http_session():
    global _http_session
    if _http_session is None:
        _http_session = requests.Session()
        # Настройка пула соединений и быстрых повторных попыток при сбоях
        retry = Retry(total=1, backoff_factor=0.1, status_forcelist=[500, 502, 503, 504])
        adapter = HTTPAdapter(pool_connections=20, pool_maxsize=40, max_retries=retry)
        _http_session.mount('http://', adapter)
        _http_session.mount('https://', adapter)
    return _http_session




# Глобальный exchange объект — создаётся один раз
_binance_exchange_future = None
_volume_poller_started = False



def get_binance_exchange():
    """Ленивая инициализация exchange (экономит 50-100мс на запрос)"""
    global _binance_exchange_future
    if _binance_exchange_future is None:
        _binance_exchange_future = ccxt.binance({
            'enableRateLimit': True,
            'options': {'defaultType': 'future'},
            'timeout': 30000
        })
    return _binance_exchange_future


# Максимальный возраст кэша по таймфреймам (в секундах)
MAX_CACHE_AGE = {
    '1m':  120,     # 2 минуты
    '3m':  180,     # 3 минуты
    '5m':  360,     # 6 минут
    '15m': 1080,    # 18 минут
    '30m': 2160,    # 36 минут
    '1h':  4320,    # 72 минуты
    '2h':  8640,    # 2.4 часа
    '4h':  17280,   # 4.8 часа
    '6h':  25920,   # 7.2 часа
    '8h':  34560,   # 9.6 часа
    '12h': 51840,   # 14.4 часа
    '1d':  86400,   # 24 часа
    '3d':  259200,  # 3 дня
    '1w':  604800,  # 1 неделя
    '1M':  2592000, # 1 месяц
}


BASE_DIR = Path(__file__).resolve().parent.parent

# Минимальный объём для фильтрации
MIN_VOLUME = 100_000


def get_symbols_from_tickers():
    """Получает список монет с Binance Futures + RVOL и цена для алертов"""
    try:
        exchange = get_binance_exchange()

        # ✅ ЯВНО запрашиваем только фьючерсы (USDT-M).
        # Это предотвращает возврат спотовых тикеров в некоторых версиях CCXT.
        tickers = exchange.fetch_tickers(params={'type': 'future'})

        symbols_with_volume = []
        for symbol, data in tickers.items():
            # ✅ Жесткая фильтрация: оставляем только строки, заканчивающиеся на ':USDT'
            if not symbol.endswith(':USDT'):
                continue

            volume = data.get('quoteVolume') or 0
            if volume < MIN_VOLUME:
                continue

            # ✅ Более надежная очистка: "BTC/USDT:USDT" -> "BTC/USDT" -> "BTC"
            clean_symbol = symbol.split(':')[0].replace('/USDT', '')

            # Ваши существующие фильтры
            if '-' in clean_symbol:
                continue
            if len(clean_symbol) < 1 or len(clean_symbol) > 15:
                continue
            if not clean_symbol.replace('_', '').isalnum():
                continue

            try:
                rvol = coin_selection.get_rvol(clean_symbol, volume)
            except Exception:
                rvol = 0.0

            price = float(data.get('last') or data.get('close') or 0)
            # ✅ НОВОЕ: Оценка количества сделок за 24ч
            # Приблизительно: deals ≈ volume / (price * 10)
            # Предполагаем средний размер сделки ~10 USDT
            estimated_deals = int(volume / max(price, 1) / 10) if price > 0 else 0

            symbols_with_volume.append({
                'symbol': clean_symbol,
                'volume': volume,
                'change': round(data.get('percentage') or 0, 2),
                'rvol': round(rvol, 2),
                'price': price,
                'deals': estimated_deals  # 💡 Количество сделок за 24ч (оценка)
            })

        symbols_with_volume.sort(key=lambda x: x['volume'], reverse=True)
        return symbols_with_volume

    except Exception as e:
        print(f"Error get_symbols_from_tickers: {e}")
        return []


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_data(request):
    """API: список монет (только Futures) + ленивый старт RVOL поллера"""
    global _volume_poller_started

    # Ленивый старт поллера при первом запросе
    if not _volume_poller_started:
        _volume_poller_started = True

        def fetch_fn():
            exchange = get_binance_exchange()
            # ✅ Явно указываем тип рынка и здесь
            return exchange.fetch_tickers(params={'type': 'future'})

        coin_selection.start_volume_poller('binance_future', fetch_fn, coin_selection.clean_swap)

    cache_key = "coins_future"
    cached = cache.get(cache_key)
    if cached:
        return JsonResponse(cached, safe=False)

    coins = get_symbols_from_tickers()
    cache.set(cache_key, coins, 60)

    return JsonResponse(coins, safe=False)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_trades_count(request):
    """API: точный count сделок за 24ч для топ монет"""
    global _volume_poller_started
    
    # Ленивый старт - запускаем один раз
    if not _volume_poller_started:
        _volume_poller_started = True
    
    exchange = get_binance_exchange()
    
    # Берем только топ монет для экономии запросов
    # Получаем тикеры
    tickers = exchange.fetch_tickers(params={'type': 'future'})
    
    trades_data = {}
    for symbol, data in tickers.items():
        if not symbol.endswith(':USDT'):
            continue
        
        # Получаем count сделок из ticker info
        # у Binance есть поле 'count' в дополнительных данных (количество сделок за 24ч)
        info = data.get('info', {})
        trade_count = info.get('count', 0) if info else 0
        
        # Также можно использовать len(ticker['trades']) но это дорого
        # trade_count = len(data.get('trades', []))  # Too expensive
        
        if trade_count > 0:
            #_clean symbol
            clean_symbol = symbol.split(':')[0].replace('/USDT', '')
            if '-' not in clean_symbol and len(clean_symbol) <= 15:
                trades_data[clean_symbol] = trade_count
    
    return JsonResponse(trades_data)


# ==========================================
# API ФУНКЦИЯ
# ==========================================
@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_candles(request, symbol):
    """API: история свечей с умным кэшированием по таймфрейму"""
    tf = request.GET.get('tf', '1m')
    cache_key = f"candles_{symbol}_{tf}_future"
    cached = cache.get(cache_key)

    # УМНЫЙ КЭШ: проверяем не только наличие, но и свежесть последней свечи
    if cached:
        try:
            now_ts = int(time.time())
            last_candle_ts = cached[-1]['time']
            age = now_ts - last_candle_ts
            max_age = MAX_CACHE_AGE.get(tf, 120)

            # age < 0 = свеча из будущего (рассинхронизация часов) — считаем свежей
            if age < max_age:
                return JsonResponse(cached, safe=False)
            # Иначе кэш устарел — идём за новыми данными
        except (KeyError, IndexError, TypeError):
            pass  # Кэш повреждён — идём за новыми данными

    # FETCH С БИРЖИ
    try:
        exchange = get_binance_exchange()
        pair = f"{symbol}/USDT:USDT"
        ohlcv = exchange.fetch_ohlcv(pair, timeframe=tf, limit=300)

        candles = [
            {
                'time': int(ts / 1000),
                'open': float(o),
                'high': float(h),
                'low': float(l),
                'close': float(c),
                'volume': float(v)
            }
            for ts, o, h, l, c, v in ohlcv
        ]

        cache.set(cache_key, candles, 600)
        return JsonResponse(candles, safe=False)

    except ccxt.BadSymbol as e:
        print(f"Warning {symbol} not found: {e}")
        return JsonResponse({'error': f'{symbol} недоступен'}, status=404)
    except Exception as e:
        print(f"Error api_candles {symbol}: {e}")
        # Если есть старый кэш — отдаём его даже устаревший (лучше чем 500)
        if cached:
            return JsonResponse(cached, safe=False)
        return JsonResponse({'error': str(e)}, status=500)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_natr(request):
    """API: NATR данные (только Futures)"""
    # Кэш последнего успешного ответа (защита от временных пустых результатов)
    api_cache_key = 'natr:api:response'
    cached_api = cache.get(api_cache_key)
    if cached_api is not None:
        return JsonResponse(cached_api)

    natr_data = {}
    last_update_times = cache.get("natr_last_update_times_future", {})

    # Получаем все ключи NATR из кэша (batch read)
    # Паттерн: natr_{symbol}_future
    # Используем get_many если доступно, иначе fallback
    try:
        # Пытаемся получить список символов из volume_history кэша poller'а
        # Если нет — читаем ключи NATR
        from django.core.cache import caches
        cache_backend = caches['default']
        
        # Быстрый путь: если есть доступ к клиенту Redis, сканируем ключи
        symbols = set()
        if hasattr(cache_backend, 'client'):
            client = cache_backend.client
            if hasattr(client, 'scan_iter'):
                for key in client.scan_iter(match="natr_*_future", count=1000):
                    # key format: natr_BTC_future
                    parts = key.decode().split('_')
                    if len(parts) >= 2:
                        symbols.add(parts[1])
        
        # Fallback: если scan не доступен, читаем из известного кэша
        if not symbols:
            coins = cache.get("coins_future")
            if coins:
                symbols = {c['symbol'] for c in coins}
    except Exception:
        # На крайний случай — читаем coins_future
        coins = cache.get("coins_future")
        if coins:
            symbols = {c['symbol'] for c in coins}
        else:
            symbols = set()

    # Batch read NATR data для найденных символов
    if symbols:
        natr_keys = [f"natr_{sym}_future" for sym in symbols]
        try:
            natr_batch = cache.get_many(natr_keys)
            for key, data in natr_batch.items():
                if data:
                    # key: natr_BTC_future -> symbol: BTC
                    symbol = key.split('_')[1]
                    natr_data[symbol] = data
        except Exception:
            # Fallback: по одному
            for sym in symbols:
                data = cache.get(f"natr_{sym}_future")
                if data:
                    natr_data[sym] = data

    response_data = {
        'natr': natr_data,
        'last_update_times': last_update_times
    }
    if natr_data:
        cache.set(api_cache_key, response_data, 20)
    elif cached_api is not None:
        return JsonResponse(cached_api)
    return JsonResponse(response_data)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_scalp(request, symbol):
    """API: плотности из Redis (Binance + Bybit + OKX)"""
    import time

    try:
        min_volume = int(request.GET.get('min_volume', DENSITY_MIN_VOLUME_SPOT))
    except ValueError:
        min_volume = DENSITY_MIN_VOLUME_SPOT

    try:
        limit_per_exchange = int(request.GET.get('limit', 30))
    except ValueError:
        limit_per_exchange = 30

    limit_per_exchange = max(1, min(limit_per_exchange, 30))

    market = request.GET.get('market', 'futures')
    if market not in ['futures', 'spot']:
        market = 'futures'

    now = time.time()
    symbol_upper = symbol.upper()

    # Кэш ответа на 2 сек — схлопывает дубли запросов от множества клиентов
    resp_key = f"scalp:api:{symbol_upper}:{market}:{min_volume}:{limit_per_exchange}"
    cached = cache.get(resp_key)
    if cached is not None:
        return JsonResponse(cached)

    # Нормализуем символ: убираем суффикс USDT для единообразия
    # (внутри хранится как BTCUSDT для Alpha, BTC для остальных)
    symbol_base = symbol_upper.replace('USDT', '') if symbol_upper.endswith('USDT') else symbol_upper

    EXCHANGES = ['binance', 'bybit', 'okx', 'gate', 'mexc', 'bitget', 'binance_alpha']

    # Собираем ключи всех бирж и читаем одним get_many вместо N cache.get
    keys_by_exchange = {}
    for exchange in EXCHANGES:
        # Binance Alpha хранит ключи С USDT (BTCUSDT), остальные БЕЗ USDT (BTC)
        if exchange == 'binance_alpha' and market == 'spot':
            cache_key_symbol = symbol_base + 'USDT'
        else:
            cache_key_symbol = symbol_base
        # Единый формат ключей для ВСЕХ бирж: scalp:{market}:{exchange}:{symbol}
        keys_by_exchange[exchange] = f"scalp:{market}:{exchange}:{cache_key_symbol}"

    data_map = cache.get_many(list(keys_by_exchange.values()))

    result_by_exchange = {ex: [] for ex in EXCHANGES}

    for exchange in EXCHANGES:
        data = data_map.get(keys_by_exchange[exchange])
        if not data:
            continue

        exchange_densities = []
        for item in data:
            try:
                price = item['price']
                volume = item['volume']
                timestamp = item['timestamp']
                side = item['side']
            except (KeyError, TypeError):
                continue

            if volume < min_volume:
                continue

            if (now - timestamp) < 180:
                continue

            exchange_densities.append({
                'price': price,
                'volume': volume,
                'side': side,
                'age_seconds': round(now - timestamp, 1),
                'market': market,
                'exchange': item.get('exchange', exchange)
            })

        exchange_densities.sort(key=lambda x: x['volume'], reverse=True)
        result_by_exchange[exchange] = exchange_densities[:limit_per_exchange]

    densities = []
    for ex in EXCHANGES:
        densities += result_by_exchange[ex]
    densities.sort(key=lambda x: x['volume'], reverse=True)

    payload = {
        'version': 'api_scalp_v3',
        'symbol': symbol_upper,
        'densities': densities,
        'market': market,
        'server_time': now,
        'counts': {ex: len(result_by_exchange[ex]) for ex in EXCHANGES} | {'total': len(densities)},
        'by_exchange': {ex: result_by_exchange[ex] for ex in EXCHANGES},
    }

    cache.set(resp_key, payload, 2)
    return JsonResponse(payload)



# Пороги плотностей скальпа — единый источник правды для фронтенда
@require_http_methods(["GET"])
def api_scalp_config(request):
    return JsonResponse({
        'futures': DENSITY_MIN_VOLUME_FUTURES,
        'spot': DENSITY_MIN_VOLUME_SPOT,
        'alpha': DENSITY_MIN_VOLUME_ALPHA,
        'immature_factor': DENSITY_IMMATURE_FACTOR,
    })


# Путь к папке со звуками (рядом с manage.py)
SOUNDS_DIR = BASE_DIR / 'sounds'


@csrf_exempt
@require_http_methods(["GET"])
def api_sound(request, filename):
    """Отдаёт аудиофайл из папки sounds"""
    # Защита от path traversal
    if '..' in filename or '/' in filename or '\\' in filename:
        raise Http404

    filepath = SOUNDS_DIR / filename

    if not filepath.exists():
        raise Http404(f'Звук не найден: {filename}')

    return FileResponse(
        open(filepath, 'rb'),
        content_type='audio/mpeg',
        as_attachment=False
    )

@csrf_exempt
@require_http_methods(["GET"])
def api_logo(request):
    """Отдаёт логотип (PNG)"""
    filepath = BASE_DIR / 'logo.png'
    if not filepath.exists():
        raise Http404('Логотип не найден')
    return FileResponse(open(filepath, 'rb'), content_type='image/png')


@csrf_exempt
@require_http_methods(["GET"])
def api_health_memory(request):
    """Эндпоинт проверки потребления памяти"""
    if _PSUTIL_AVAILABLE:
        import os
        process = psutil.Process(os.getpid())
        mem = process.memory_info()
        return JsonResponse({
            'rss_mb': round(mem.rss / 1024 / 1024, 2),
            'vms_mb': round(mem.vms / 1024 / 1024, 2),
            'percent': round(process.memory_percent(), 2),
        })
    return JsonResponse({'error': 'psutil not available'}, status=500)


@csrf_exempt
def index(request):
    """Главная страница"""
    if not request.user.is_authenticated:
        return redirect('/landing/?error=auth_required')
    return render(request, 'screener/index.html')


def landing(request):
    """Лендинг ReconAve"""
    error_code = request.GET.get('error')
    error_messages = {
        'auth_required': 'Для доступа к приложению необходимо войти в аккаунт.',
    }
    error_message = error_messages.get(error_code) if error_code else None
    if request.method == 'POST':
        # Регистрация
        if 'password1' in request.POST or 'agree_terms' in request.POST:
            form = RegisterForm(request.POST)
            if form.is_valid():
                user = form.save(commit=False)
                user.is_active = False
                user.save()
                profile = UserProfile.objects.create(user=user)
                token = profile.generate_verification_token()
                verify_url = request.build_absolute_uri(f'/accounts/verify/{token}/')
                try:
                    send_verification(user, verify_url)
                except DeliveryError as error:
                    return render(request, 'screener/check_email.html', {
                        'email': user.email, 'send_failed': True,
                        'error_id': error.reference,
                    }, status=503)
                return render(request, 'screener/check_email.html', {'email': user.email})
            return render(request, 'screener/landing.html', {
                'register_errors': form.errors,
                'register_data': request.POST,
                'show_register': True,
                'error_message': error_message,
            })
        # Вход
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            return redirect('index')
        return render(request, 'screener/landing.html', {
            'login_errors': form.errors,
            'login_data': request.POST,
            'show_register': False,
            'error_message': error_message,
        })
    return render(request, 'screener/landing.html', {'error_message': error_message})

@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_candles_history(request, symbol):
    """API: глубокая история свечей (до 1500 свечей)"""
    tf = request.GET.get('tf', '1m')
    
    # Определяем лимит в зависимости от таймфрейма (TradingView.подобные интервалы)
    limits = {
        '1m':  4320,   # 3 дня (1440 × 3)
        '3m':  14400,  # 1 месяц
        '5m':  2016,   # 1 неделя
        '15m': 2880,  # 1 месяц
        '30m': 1440,  # 1 месяц  
        '1h':  2160,   # 3 месяца
        '2h':  4320,   # 6 месяцев
        '4h':  1080,   # 6 месяцев
        '6h':  2880,   # 6 месяцев
        '8h':  2160,   # 6 месяцев
        '12h': 1440,   # 6 месяцев
        '1d':  365,    # 1 год
        '3d':  730,    # 2 года
        '1w':  260,    # 5 лет
        '1M':  60,     # 5 лет
    }
    limit = limits.get(tf, 1000)
    
    cache_key = f"candles_hist_v2_{symbol}_{tf}_future"  # v2: для 1m теперь 3 дня (4320 свечей)
    cached = cache.get(cache_key)
    
    # Используем кэш, если он свежий (30 минут для истории)
    if cached:
        try:
            # Проверяем свежесть последней свечи
            now_ts = int(time.time())
            last_candle_ts = cached[-1]['time']
            if now_ts - last_candle_ts < 1800:  # 30 минут
                return JsonResponse(cached, safe=False)
        except (KeyError, IndexError, TypeError):
            pass  # Кэш повреждён
    
    try:
        exchange = get_binance_exchange()
        pair = f"{symbol}/USDT:USDT"
        
        # Binance имеет ограничение на количество свечей за один запрос
        # Для futures, максимальный лимит обычно 1000 свечей
        # Если запросили больше, делаем несколько запросов
        ohlcv = []
        
        if tf == '1m' and limit > 1000:
            # Для 1m делаем несколько запросов чтобы получить 3 дня (4320 свечей)
            # Binance Futures ограничивает 1000 свечей за запрос
            # Рассчитываем timestamp для 3 дней назад (в миллисекундах)
            now_ms = int(time.time() * 1000)
            three_days_ago_ms = now_ms - (3 * 24 * 60 * 60 * 1000)  # 3 дня назад
            
            # Получаем свечи порциями по 1000
            since = three_days_ago_ms
            batch_size = 1000
            
            while len(ohlcv) < limit:
                try:
                    batch = exchange.fetch_ohlcv(pair, timeframe=tf, since=since, limit=batch_size)
                    if not batch:
                        break
                    
                    ohlcv.extend(batch)
                    
                    # Если получили меньше чем запросили, значит данные закончились
                    if len(batch) < batch_size:
                        break
                    
                    # Устанавливаем since для следующего батча как время последней свечи + 1 минута
                    since = batch[-1][0] + 60 * 1000
                    
                    # Не зацикливаться
                    if len(ohlcv) >= limit or since > now_ms:
                        break
                        
                except Exception as e:
                    print(f"Ошибка при получении батча для {symbol} {tf}: {e}")
                    break
            
            # Ограничиваем лимитом и сортируем по времени (от старых к новым)
            ohlcv = ohlcv[:limit]
            ohlcv.sort(key=lambda x: x[0])  # Сортировка по timestamp
        else:
            # Для других таймфреймов один запрос
            ohlcv = exchange.fetch_ohlcv(pair, timeframe=tf, limit=limit)
        
        candles = [
            {
                'time': int(ts / 1000),
                'open': float(o),
                'high': float(h),
                'low': float(l),
                'close': float(c),
                'volume': float(v)
            }
            for ts, o, h, l, c, v in ohlcv
        ]
        
        # Кэшируем на 1 час для истории
        cache.set(cache_key, candles, 3600)
        return JsonResponse(candles, safe=False)
    except Exception as e:
        # В случае ошибки попробуем отдать старый кэш, если он есть
        if cached:
            return JsonResponse(cached, safe=False)
        return JsonResponse({'error': str(e)}, status=500)
            
            
@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_scalp_active(request):
    """Возвращает монеты, у которых сейчас есть плотности"""
    from . import binance_monitor_async as binance_monitor
    from . import bybit_monitor_async as bybit_monitor

    active = {}

    # Собираем все мониторимые символы
    all_symbols = set()
    all_symbols.update(binance_monitor.futures_symbols or [])
    all_symbols.update(binance_monitor.spot_symbols or [])
    all_symbols.update(bybit_monitor.bybit_futures_symbols or [])
    all_symbols.update(bybit_monitor.bybit_spot_symbols or [])
    # Alpha symbols из alpha_monitor
    try:
        from . import binance_alpha_monitor_async as alpha_monitor
        all_symbols.update(alpha_monitor.alpha_symbols or [])
    except Exception:
        pass

    for symbol in all_symbols:
        keys = [
            f"scalp:futures:binance:{symbol}",
            f"scalp:futures:bybit:{symbol}",
            f"scalp:futures:okx:{symbol}",
            f"scalp:spot:binance:{symbol}",
            f"scalp:spot:bybit:{symbol}",
            f"scalp:spot:okx:{symbol}",
        ]
        # Binance Alpha: ключ С USDT
        if symbol.endswith('USDT'):
            keys.append(f"scalp:spot:binance_alpha:{symbol}")
        else:
            keys.append(f"scalp:spot:binance_alpha:{symbol}USDT")

        total_count = 0
        for key in keys:
            data = cache.get(key)
            if data:
                total_count += len(data)

        if total_count > 0:
            active[symbol] = total_count

    return JsonResponse({'active': active})


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_mexc_depth(request):
    """Прокси для MEXC стаканов (обход CORS) - ОПТИМИЗИРОВАНО"""
    market = request.GET.get('market', 'futures')
    symbol = request.GET.get('symbol', '').upper()

    if not symbol or market not in ['futures', 'spot']:
        return JsonResponse({'error': 'bad params'}, status=400)

    cache_key = f"mexc:depth:{market}:{symbol}"

    # ✅ УМЕНЬШЕННЫЙ КЭШ: 1 секунда вместо 2.
    # Если данные есть и они свежее 1 сек, отдаем мгновенно.
    cached = cache.get(cache_key)
    if cached is not None:
        return JsonResponse(cached)

    # ✅ УМЕНЬШЕННЫЙ LIMIT: 50 вместо 100. Меньше данных по сети = быстрее парсинг.
    # Если вам нужно только ближайшее окружение, поставьте limit=20
    limit = 50

    if market == 'futures':
        url = f"https://contract.mexc.com/api/v1/contract/depth/{symbol}_USDT?limit={limit}"
    else:
        url = f"https://api.mexc.com/api/v3/depth?symbol={symbol}USDT&limit={limit}"

    try:
        # ✅ ИСПОЛЬЗУЕМ СЕССИЮ И ЖЕСТКИЙ ТАЙМАУТ (3 сек вместо 8)
        res = get_http_session().get(url, timeout=3, headers={'User-Agent': 'Mozilla/5.0'})
        if not res.ok:
            return JsonResponse({'bids': [], 'asks': []})
        data = res.json()
    except Exception as e:
        print(f"Warning api_mexc_depth({market} {symbol}): {e}")
        # При ошибке можно вернуть старый кэш, если он есть (даже протухший), чтобы не ломать фронт
        if cached:
            return JsonResponse(cached)
        return JsonResponse({'bids': [], 'asks': []})

    inner = data.get('data') or data or {}
    raw_bids = inner.get('bids') or []
    raw_asks = inner.get('asks') or []

    def norm(levels):
        out = []
        for row in levels:
            try:
                if isinstance(row, dict):
                    p = float(row.get('p') or row.get('price') or 0)
                    q = abs(float(row.get('v') or row.get('vol') or 0))
                else:
                    p = float(row[0])
                    q = abs(float(row[1]))
                if p > 0 and q > 0:
                    out.append([p, q])
            except:
                continue
        return out

    result = {'bids': norm(raw_bids), 'asks': norm(raw_asks)}

    # ✅ Кэшируем на 1 секунду. Для скальпинга это оптимальный баланс.
    cache.set(cache_key, result, 1)
    return JsonResponse(result)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_gate_depth(request):
    """Прокси для Gate.io стаканов (обход CORS) - ОПТИМИЗИРОВАНО"""
    market = request.GET.get('market', 'futures')
    symbol = request.GET.get('symbol', '').upper()

    if not symbol or market not in ['futures', 'spot']:
        return JsonResponse({'error': 'bad params'}, status=400)

    cache_key = f"gate:depth:{market}:{symbol}"
    cached = cache.get(cache_key)
    if cached is not None:
        return JsonResponse(cached)

    limit = 50  # ✅ Уменьшено с 100 для ускорения

    if market == 'futures':
        url = f"https://api.gateio.ws/api/v4/futures/usdt/order_book?contract={symbol}_USDT&limit={limit}"
    else:
        url = f"https://api.gateio.ws/api/v4/spot/order_book?currency_pair={symbol}_USDT&limit={limit}"

    try:
        # ✅ ИСПОЛЬЗУЕМ СЕССИЮ И ТАЙМАУТ 3 сек
        res = get_http_session().get(url, timeout=3, headers={'User-Agent': 'Mozilla/5.0'})
        if not res.ok:
            print(f"Warning api_gate_depth({market} {symbol}): HTTP {res.status_code}")
            if cached:
                return JsonResponse(cached)
            return JsonResponse({'bids': [], 'asks': []})
        data = res.json()
    except Exception as e:
        print(f"Warning api_gate_depth({market} {symbol}): {e}")
        if cached:
            return JsonResponse(cached)
        return JsonResponse({'bids': [], 'asks': []})

    raw_bids = data.get('bids') or []
    raw_asks = data.get('asks') or []

    def norm(levels):
        out = []
        for row in levels:
            try:
                if isinstance(row, dict):
                    p = float(row.get('p') or row.get('price') or 0)
                    q = abs(float(row.get('s') or row.get('size') or 0))
                elif isinstance(row, (list, tuple)):
                    p = float(row[0])
                    q = abs(float(row[1]))
                else:
                    continue
                if p > 0 and q > 0:
                    out.append([p, q])
            except Exception:
                continue
        return out

    result = {'bids': norm(raw_bids), 'asks': norm(raw_asks)}

    # ✅ Кэшируем на 1 секунду
    cache.set(cache_key, result, 1)
    return JsonResponse(result)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_impulse_alerts(request):
    """API: последние импульсы из Redis"""
    import time

    try:
        since = float(request.GET.get('since', 0))
    except (ValueError, TypeError):
        since = 0

    alerts = []
    import os
    redis_url = os.getenv('REDIS_URL')
    if redis_url:
        try:
            import redis, json
            r = redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=1)
            raw = r.get('impulse:recent')
            if raw:
                try:
                    alerts = json.loads(raw)
                except Exception:
                    alerts = cache.get('impulse:recent') or []
            else:
                alerts = cache.get('impulse:recent') or []
        except Exception:
            alerts = cache.get('impulse:recent') or []
    else:
        alerts = cache.get('impulse:recent') or []

    # Фильтруем только новые (после since)
    if since > 0:
        alerts = [a for a in alerts if a.get('timestamp', 0) > since]

    return JsonResponse({
        'alerts': alerts,
        'server_time': time.time(),
        'count': len(alerts),
    })


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_exchanges(request, symbol):
    """API: проверка доступности символа на биржах"""
    symbol = symbol.upper().strip()
    
    # Импортируем списки символов из всех мониторов
    from . import binance_monitor_async as binance_monitor
    from . import bybit_monitor_async as bybit_monitor
    from . import okx_monitor_async as okx_monitor
    from . import gate_monitor_async as gate_monitor
    from . import mexc_monitor_async as mexc_monitor
    from . import bitget_monitor_async as bitget_monitor
    
    # Нормализуем списки мониторов к верхнему регистру для сравнения
    def normalize_list(lst):
        return set(s.upper().strip() for s in (lst or []))
    
    binance_fut = normalize_list(binance_monitor.futures_symbols)
    binance_spot = normalize_list(binance_monitor.spot_symbols)
    bybit_fut = normalize_list(bybit_monitor.bybit_futures_symbols)
    bybit_spot = normalize_list(bybit_monitor.bybit_spot_symbols)
    okx_fut = normalize_list(okx_monitor.okx_futures_symbols)
    okx_spot = normalize_list(okx_monitor.okx_spot_symbols)
    gate_fut = normalize_list(gate_monitor.gate_futures_symbols)
    gate_spot = normalize_list(gate_monitor.gate_spot_symbols)
    mexc_fut = normalize_list(mexc_monitor.mexc_futures_symbols)
    mexc_spot = normalize_list(mexc_monitor.mexc_spot_symbols)
    bitget_fut = normalize_list(bitget_monitor.bitget_futures_symbols)
    bitget_spot = normalize_list(bitget_monitor.bitget_spot_symbols)
    
    result = {
        'binance': {
            'futures': symbol in binance_fut,
            'spot': symbol in binance_spot,
        },
        'bybit': {
            'futures': symbol in bybit_fut,
            'spot': symbol in bybit_spot,
        },
        'okx': {
            'futures': symbol in okx_fut,
            'spot': symbol in okx_spot,
        },
        'gate': {
            'futures': symbol in gate_fut,
            'spot': symbol in gate_spot,
        },
        'mexc': {
            'futures': symbol in mexc_fut,
            'spot': symbol in mexc_spot,
        },
        'bitget': {
            'futures': symbol in bitget_fut,
            'spot': symbol in bitget_spot,
        },
    }
    
    return JsonResponse(result)


# ==========================================
# КЭШИРОВАННЫЕ ПРОВЕРКИ СИМВОЛОВ НА ВСЕХ БИРЖАХ
# ==========================================
CACHE_TTL = 86400  # 24 часа (списки символов меняются редко)

def _get_cached(key, fetch_func, ttl=CACHE_TTL):
    """Универсальный хелпер: читает из кэша или вызывает fetch_func"""
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = fetch_func()
    cache.set(key, data, ttl)
    return data

# --- Binance ---
def _fetch_binance_all():
    exchange = get_binance_exchange()
    fut_tickers = exchange.fetch_tickers(params={'type': 'future'})
    fut = set()
    for s, d in fut_tickers.items():
        if s.endswith(':USDT'):
            c = s.split(':')[0].replace('/USDT', '')
            if c and '-' not in c:
                fut.add(c)
    spot_tickers = exchange.fetch_tickers(params={'type': 'spot'})
    spot = set()
    for s, d in spot_tickers.items():
        if s.endswith('/USDT'):
            c = s.replace('/USDT', '')
            if c and '-' not in c:
                spot.add(c)
    return fut, spot

def get_binance_symbols():
    try:
        return _get_cached('exchange:binance:all', _fetch_binance_all)
    except Exception:
        return set(), set()

# --- Bybit ---
def _fetch_bybit_all():
    ex = ccxt.bybit({'enableRateLimit': True, 'timeout': 10000})
    fut_tickers = ex.fetch_tickers(params={'type': 'linear'})
    fut = set()
    for s, d in fut_tickers.items():
        if ':USDT' in s:
            c = s.split(':')[0].replace('/USDT', '')
            if c and '-' not in c:
                fut.add(c)
    spot_tickers = ex.fetch_tickers(params={'type': 'spot'})
    spot = set()
    for s, d in spot_tickers.items():
        if '/USDT' in s:
            c = s.replace('/USDT', '')
            if c and '-' not in c:
                spot.add(c)
    return fut, spot

def get_bybit_symbols():
    try:
        return _get_cached('exchange:bybit:all', _fetch_bybit_all)
    except Exception:
        return set(), set()

# --- OKX ---
def _fetch_okx_all():
    ex = ccxt.okx({'enableRateLimit': True, 'timeout': 10000})
    fut_tickers = ex.fetch_tickers(params={'instType': 'SWAP'})
    fut = set()
    for s, d in fut_tickers.items():
        if '/USDT:USDT' in s:
            c = s.replace('/USDT:USDT', '')
            if c and '-' not in c:
                fut.add(c)
    spot_tickers = ex.fetch_tickers(params={'instType': 'SPOT'})
    spot = set()
    for s, d in spot_tickers.items():
        if '/USDT' in s and ':USDT' not in s:
            c = s.replace('/USDT', '')
            if c and '-' not in c:
                spot.add(c)
    return fut, spot

def get_okx_symbols():
    try:
        return _get_cached('exchange:okx:all', _fetch_okx_all)
    except Exception:
        return set(), set()

# --- Gate.io ---
def _fetch_gate_all():
    ex = ccxt.gate({'enableRateLimit': True, 'timeout': 10000})
    fut_tickers = ex.fetch_tickers(params={'settle': 'usdt'})
    fut = set()
    for s, d in fut_tickers.items():
        if '/USDT' in s and not s.startswith('_'):
            c = s.replace('/USDT', '')
            if c and '-' not in c:
                fut.add(c)
    spot_tickers = ex.fetch_tickers()
    spot = set()
    for s, d in spot_tickers.items():
        if '/USDT' in s:
            c = s.replace('/USDT', '')
            if c and '-' not in c:
                spot.add(c)
    return fut, spot

def get_gate_symbols():
    try:
        return _get_cached('exchange:gate:all', _fetch_gate_all)
    except Exception:
        return set(), set()

# --- MEXC ---
def _fetch_mexc_all():
    import requests
    fut = set()
    spot = set()
    try:
        r = requests.get('https://contract.mexc.com/api/v1/contract/detail', timeout=10)
        for item in r.json().get('data', []):
            if item.get('quoteCoin') == 'USDT':
                c = item.get('baseCoin', '').upper()
                if c and '-' not in c:
                    fut.add(c)
    except: pass
    try:
        r = requests.get('https://api.mexc.com/api/v3/exchangeInfo', timeout=10)
        for item in r.json().get('symbols', []):
            if item.get('quoteAsset') == 'USDT' and item.get('status') == 'TRADING':
                c = item.get('baseAsset', '').upper()
                if c and '-' not in c:
                    spot.add(c)
    except: pass
    return fut, spot

def get_mexc_symbols():
    try:
        return _get_cached('exchange:mexc:all', _fetch_mexc_all)
    except Exception:
        return set(), set()

# --- Bitget ---
def _fetch_bitget_all():
    ex = ccxt.bitget({'enableRateLimit': True, 'timeout': 10000})
    fut_tickers = ex.fetch_tickers(params={'productType': 'USDT-FUTURES'})
    fut = set()
    for s, d in fut_tickers.items():
        if 'USDT' in s:
            c = s.replace('USDT', '').replace('_', '').replace('/', '')
            if c and '-' not in c:
                fut.add(c)
    spot_tickers = ex.fetch_tickers(params={'productType': 'SPOT'})
    spot = set()
    for s, d in spot_tickers.items():
        if 'USDT' in s:
            c = s.replace('USDT', '').replace('_', '').replace('/', '')
            if c and '-' not in c:
                spot.add(c)
    return fut, spot

def get_bitget_symbols():
    try:
        return _get_cached('exchange:bitget:all', _fetch_bitget_all)
    except Exception:
        return set(), set()


# --- Binance Alpha ---
ALPHA_TOKEN_LIST_URL = "https://www.binance.com/bapi/defi/v1/public/wallet-direct/buw/wallet/cex/alpha/all/token/list"

# Глобальный кэш маппинга: base_symbol -> ALPHA_{tokenId}USDT
_alpha_symbol_map = None

def _fetch_alpha_token_list():
    """Получает список Alpha токенов: [{symbol: 'CT', alphaId: 'ALPHA_1228', ...}]"""
    try:
        r = requests.get(ALPHA_TOKEN_LIST_URL, timeout=10)
        if r.status_code != 200:
            return []
        data = r.json()
        if data.get('code') != "000000":
            return []
        tokens = data.get('data', [])
        # DEBUG: print first token structure
        if tokens:
            print(f"Alpha token sample: {tokens[0]}")
        return tokens
    except Exception as e:
        print(f"Error Alpha token list error: {e}")
        return []


def _build_alpha_map():
    """Строит маппинг base_symbol -> ALPHA_{id}USDT"""
    global _alpha_symbol_map
    tokens = _fetch_alpha_token_list()
    mapping = {}
    for token in tokens:
        alpha_id = token.get('alphaId')  # e.g., "ALPHA_1228"
        symbol = token.get('symbol', '').upper()
        if alpha_id and symbol:
            # alpha_id уже в формате ALPHA_1228, добавляем USDT для fullDepth API
            mapping[symbol] = f"{alpha_id}USDT"
    _alpha_symbol_map = mapping
    return mapping

def get_alpha_symbol_map():
    """Возвращает маппинг base_symbol -> ALPHA_{tokenId}USDT (кэшированный 24ч)"""
    global _alpha_symbol_map
    if _alpha_symbol_map is None:
        cached = cache.get('exchange:alpha:map')
        if cached:
            _alpha_symbol_map = cached
        else:
            _alpha_symbol_map = _build_alpha_map()
            cache.set('exchange:alpha:map', _alpha_symbol_map, 86400)
    return _alpha_symbol_map

def _fetch_alpha_all():
    """Получает сет символов Alpha в формате ALPHA_{tokenId}USDT"""
    try:
        mapping = get_alpha_symbol_map()
        alpha_fut = set(mapping.values())
        return alpha_fut, set()
    except Exception as e:
        print(f"Error Alpha token list error: {e}")
        return set(), set()

def get_alpha_symbols():
    try:
        return _get_cached('exchange:alpha:all', _fetch_alpha_all)
    except Exception:
        return set(), set()


# --- Объединённый чек ---
def check_symbol_all_exchanges(symbol):
    """Возвращает dict {exchange: {futures: bool, spot: bool}} для символа"""
    symbol = symbol.upper().strip()
    
    binance_fut, binance_spot = get_binance_symbols()
    bybit_fut, bybit_spot = get_bybit_symbols()
    okx_fut, okx_spot = get_okx_symbols()
    gate_fut, gate_spot = get_gate_symbols()
    mexc_fut, mexc_spot = get_mexc_symbols()
    bitget_fut, bitget_spot = get_bitget_symbols()
    alpha_fut, alpha_spot = get_alpha_symbols()
    
    # Alpha check через маппинг: base_symbol (например BX) -> ALPHA_{tokenId}USDT
    alpha_map = get_alpha_symbol_map()
    alpha_has = symbol in alpha_map
    
    return {
        'binance': {'futures': symbol in binance_fut, 'spot': symbol in binance_spot},
        'bybit': {'futures': symbol in bybit_fut, 'spot': symbol in bybit_spot},
        'okx': {'futures': symbol in okx_fut, 'spot': symbol in okx_spot},
        'gate': {'futures': symbol in gate_fut, 'spot': symbol in gate_spot},
        'mexc': {'futures': symbol in mexc_fut, 'spot': symbol in mexc_spot},
        'bitget': {'futures': symbol in bitget_fut, 'spot': symbol in bitget_spot},
        'binance_alpha': {'futures': alpha_has, 'spot': True},
    }


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_binance_check_symbol(request, symbol):
    """API: проверка символа на Binance (кэшированная)"""
    symbol = symbol.upper().strip()
    binance_fut, binance_spot = get_binance_symbols()
    return JsonResponse({
        'symbol': symbol,
        'binance': {
            'futures': symbol in binance_fut,
            'spot': symbol in binance_spot,
            'futures_total': len(binance_fut),
            'spot_total': len(binance_spot),
        }
    })


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_exchanges(request, symbol):
    """API: проверка символа на всех биржах (кэшированная)"""
    symbol = symbol.upper().strip()
    result = check_symbol_all_exchanges(symbol)
    return JsonResponse(result)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_exchange_alpha_map(request):
    """API: маппинг base_symbol -> ALPHA_{tokenId}USDT для Recon/Scalp"""
    return JsonResponse({'map': get_alpha_symbol_map()})


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_densities_table(request):
    """API: таблица плотностей для всех активных символов (мастер-лист)"""
    import time
    from django.conf import settings
    from django.core.cache import cache

    # ==========================================
    # MERGED CACHE CONFIG (read from settings)
    # ==========================================
    ENABLE_MERGED_CACHE = getattr(settings, 'ENABLE_MERGED_CACHE', True)
    MERGED_CACHE_TTL = getattr(settings, 'MERGED_CACHE_TTL', 30)
    MERGED_MIN_VOLUME = getattr(settings, 'MERGED_MIN_VOLUME', 1000)

    try:
        min_volume = int(request.GET.get('min_volume', 10000))
    except ValueError:
        min_volume = 10000

    try:
        min_volume = int(request.GET.get('min_volume', 10000))
    except ValueError:
        min_volume = 10000

    limit_raw = request.GET.get('limit')
    if limit_raw is None:
        limit_per_symbol = None
    else:
        try:
            limit_per_symbol = int(limit_raw)
        except ValueError:
            limit_per_symbol = None
        if limit_per_symbol is not None and limit_per_symbol <= 0:
            limit_per_symbol = None
        if limit_per_symbol is not None:
            limit_per_symbol = min(limit_per_symbol, 10000)

    market = request.GET.get('market', 'futures')
    if market not in ['futures', 'spot']:
        market = 'futures'

    # Кэш итогового ответа (TTL 5 сек)
    cache_key = f"densities:table:{market}:{min_volume}:{limit_per_symbol}"
    cached = cache.get(cache_key)
    if cached is not None:
        return JsonResponse(cached)

    # ==========================================
    # MERGED CACHE: читаем pre-aggregated данные
    # ==========================================
    if ENABLE_MERGED_CACHE:
        merged_key = f'scalp:densities:merged:{market}'
        merged = cache.get(merged_key)
        if merged and isinstance(merged, dict):
            # Проверяем свежесть (merged не старше MERGED_CACHE_TTL - 5 сек)
            merged_age = time.time() - merged.get('server_time', 0)
            if merged_age < (MERGED_CACHE_TTL - 5):
                # Фильтруем по запрошенному min_volume
                merged_min_vol = merged.get('min_volume', MERGED_MIN_VOLUME)
                if min_volume >= merged_min_vol:
                    # merged содержит все densities отсортированные по volume DESC
                    filtered = [d for d in merged['densities'] if d['volume'] >= min_volume]
                    
                    if limit_per_symbol is None:
                        result = list(filtered)
                        result.sort(key=lambda x: x['volume'], reverse=True)
                    else:
                        # Применяем ту же логику распределения по биржам
                        # Берём с запасом (limit_per_symbol * 5) для корректного распределения
                        limited = filtered[:limit_per_symbol * 5]
                        
                        # Группируем по биржам и распределяем лимит
                        by_exchange = {}
                        for d in limited:
                            by_exchange.setdefault(d['exchange'], []).append(d)
                        
                        exchange_order = sorted(
                            by_exchange.keys(),
                            key=lambda ex: max((x['volume'] for x in by_exchange[ex]), default=0),
                            reverse=True,
                        )
                        n = len(exchange_order)
                        result = []
                        if n:
                            base = limit_per_symbol // n
                            remainder = limit_per_symbol % n
                            for i, ex in enumerate(exchange_order):
                                items = by_exchange[ex]
                                items.sort(key=lambda x: x['volume'], reverse=True)
                                take = max(1, base + (1 if i < remainder else 0)) if limit_per_symbol >= n else 1
                                for d in items[:take]:
                                    d['symbol'] = d.get('symbol', '')
                                result.extend(items[:take])
                        
                        # Итоговая сортировка
                        result.sort(key=lambda x: x['volume'], reverse=True)
                    
                    response_data = {
                        'market': market,
                        'server_time': time.time(),
                        'count': len(result),
                        'symbols_count': merged.get('symbols_count', 0),
                        'densities': result,
                    }
                    cache.set(cache_key, response_data, 2)
                    return JsonResponse(response_data)
                # Если запрошенный min_volume ниже чем в merged — фоллбек на полную логику

    # Берём мастер-лист из Redis (публикуется binance_monitor_async)
    master_key = f'scalp:master:{market}'
    symbols = cache.get(master_key) or []

    # Fallback: если мастер-лист пуст, пробуем собрать из активных ключей scalp:*:market:*
    if not symbols:
        # Это запасной вариант, нормально не должен срабатывать
        from . import binance_monitor_async as binance_monitor
        symbols = (binance_monitor.futures_symbols or []) if market == 'futures' else (binance_monitor.spot_symbols or [])

    # 🔥 Добавляем Alpha-символы из alpha_map (источник истины для Binance Alpha)
    # alpha_map: base_symbol (BTC) -> ALPHA_{tokenId}USDT
    # Для таблицы плотностей используем полные символы с USDT (BTCUSDT)
    if market == 'spot':
        alpha_map = cache.get('exchange:alpha:map') or {}
        if alpha_map:
            alpha_symbols = [base.upper() + 'USDT' for base in alpha_map.keys()]
            symbols = list(set(symbols) | set(alpha_symbols))

    now = time.time()
    EXCHANGES = ['binance', 'bybit', 'okx', 'gate', 'mexc', 'bitget', 'binance_alpha']

    # Белый список (тяжеловесы) — стабильные монеты Binance
    try:
        from . import binance_monitor_async as _bm
        _stable = _bm.stable_futures_symbols if market == 'futures' else _bm.stable_spot_symbols
        stable_set = set(_stable or [])
    except Exception:
        stable_set = set()

    # 🔥 BATCH READ: собираем все ключи для одного cache.get_many() вызова
    # вместо 350+ отдельных cache.get()
    all_keys = []
    key_to_exchange = {}  # key -> (symbol_upper, exchange)
    key_to_symbol_base = {}  # key -> cache_key_symbol (для нормализации)

    for symbol in symbols:
        symbol_upper = symbol.upper()
        symbol_base = symbol_upper.replace('USDT', '') if symbol_upper.endswith('USDT') else symbol_upper
        
        for exchange in EXCHANGES:
            if exchange == 'binance_alpha' and market == 'spot':
                cache_key_symbol = symbol_base + 'USDT'
            else:
                cache_key_symbol = symbol_base
            key = f"scalp:{market}:{exchange}:{cache_key_symbol}"
            all_keys.append(key)
            key_to_exchange[key] = (symbol_upper, exchange)
            key_to_symbol_base[key] = cache_key_symbol

    # Один batch-запрос к Redis вместо сотен отдельных
    all_cached_data = cache.get_many(all_keys)

    result = []

    # Группируем данные по символам
    symbol_data_map = {}  # symbol_upper -> {exchange: [densities]}
    for key, data in all_cached_data.items():
        if not data:
            continue
        symbol_upper, exchange = key_to_exchange[key]
        if symbol_upper not in symbol_data_map:
            symbol_data_map[symbol_upper] = {}
        if exchange not in symbol_data_map[symbol_upper]:
            symbol_data_map[symbol_upper][exchange] = []
        
        for item in data:
            try:
                price = item['price']
                volume = item['volume']
                timestamp = item['timestamp']
                side = item['side']
            except (KeyError, TypeError):
                continue

            if volume < min_volume:
                continue

            symbol_data_map[symbol_upper][exchange].append({
                'price': price,
                'volume': volume,
                'side': side,
                'age_seconds': round(now - timestamp, 1),
                'exchange': item.get('exchange', exchange),
                'is_whitelist': symbol_upper in stable_set,
            })

    # Обрабатываем каждый символ
    for symbol_upper, exchange_densities in symbol_data_map.items():
        symbol_densities = []
        for exchange, densities in exchange_densities.items():
            symbol_densities.extend(densities)

        if limit_per_symbol is None:
            for d in symbol_densities:
                d['symbol'] = symbol_upper
            result.extend(symbol_densities)
            continue

        # Лимит делим поровну между биржами
        by_exchange = {}
        for d in symbol_densities:
            by_exchange.setdefault(d['exchange'], []).append(d)

        exchange_order = sorted(
            by_exchange.keys(),
            key=lambda ex: max((x['volume'] for x in by_exchange[ex]), default=0),
            reverse=True,
        )
        n = len(exchange_order)
        if n:
            base = limit_per_symbol // n
            remainder = limit_per_symbol % n
            for i, ex in enumerate(exchange_order):
                items = by_exchange[ex]
                items.sort(key=lambda x: x['volume'], reverse=True)
                take = max(1, base + (1 if i < remainder else 0)) if limit_per_symbol >= n else 1
                for d in items[:take]:
                    d['symbol'] = symbol_upper
                result.extend(items[:take])

    # Итоговая сортировка: объём DESC
    result.sort(key=lambda x: x['volume'], reverse=True)

    response_data = {
        'market': market,
        'server_time': now,
        'count': len(result),
        'symbols_count': len(symbols),
        'densities': result,
    }
    # Сохраняем в кэш на 2 секунды
    cache.set(cache_key, response_data, 2)

    return JsonResponse(response_data)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_binance_master(request):
    """API: мастер-лист Binance — монеты, которые сейчас мониторятся (только для персонала)"""
    profile = getattr(request.user, 'profile', None)
    if not (request.user.is_staff or (profile and profile.can_view_stats)):
        return JsonResponse({'error': 'forbidden'}, status=403)

    import time
    from django.core.cache import cache

    market = request.GET.get('market', 'all')
    if market not in ['futures', 'spot', 'all']:
        market = 'all'

    now = time.time()
    markets = ['futures', 'spot'] if market == 'all' else [market]
    result = {}
    total = 0

    for m in markets:
        master_key = f'scalp:master:{m}'
        symbols = cache.get(master_key) or []
        if not isinstance(symbols, list):
            symbols = []

        # Сколько плотностей у каждого символа в Redis прямо сейчас
        check_keys = [f"scalp:{m}:binance:{s}" for s in symbols]
        cached_data = cache.get_many(check_keys) if check_keys else {}
        density_counts = {}
        with_data = []
        for s in symbols:
            key = f"scalp:{m}:binance:{s}"
            data = cached_data.get(key)
            if data and isinstance(data, list):
                density_counts[s] = len(data)
                with_data.append(s)
            else:
                density_counts[s] = 0

        result[m] = {
            'symbols': symbols,
            'count': len(symbols),
            'with_data': len(with_data),
            'symbols_with_data': with_data,
            'density_counts': density_counts,
        }
        total += len(symbols)

    return JsonResponse({
        'market': market,
        'server_time': now,
        'total': total,
        'markets': result,
    })


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_admin_stats(request):
    """Статистика для админа: всего пользователей и онлайн (из кэша, без БД)"""
    profile = getattr(request.user, 'profile', None)
    if not (request.user.is_staff or (profile and profile.can_view_stats)):
        return JsonResponse({'error': 'forbidden'}, status=403)

    # Все значения из кэша — без обращений к PostgreSQL
    try:
        total = cache.get('admin_stats:total_users')
        if total is None:
            total = User.objects.count()
            cache.set('admin_stats:total_users', total, 300)

        now = time.time()
        online_dict = cache.get('online_users', {})
        # Фильтруем устаревшие (старше 5 минут)
        online_dict = {uid: ts for uid, ts in online_dict.items() if now - ts < 300}
        online = len(online_dict)
    except Exception:
        total = 0
        online = 0

    return JsonResponse({
        'total_users': total,
        'online_users': online,
    })


def _auth_button_visible():
    val = cache.get('site:auth_button_visible')
    if val is None:
        return True
    return bool(val)


@csrf_exempt
@login_required
@require_http_methods(["GET", "POST"])
def api_auth_button(request):
    profile = getattr(request.user, 'profile', None)
    if not (request.user.is_staff or (profile and profile.can_view_stats)):
        return JsonResponse({'error': 'forbidden'}, status=403)

    if request.method == 'GET':
        return JsonResponse({'visible': _auth_button_visible()})

    if not request.user.is_staff:
        profile = getattr(request.user, 'profile', None)
        if not (profile and profile.can_view_stats):
            return JsonResponse({'error': 'forbidden'}, status=403)
    try:
        import json
        body = json.loads(request.body or b'{}')
    except Exception:
        body = {}
    visible = bool(body.get('visible', True))
    cache.set('site:auth_button_visible', visible, None)
    return JsonResponse({'visible': visible})


from django.contrib.auth.views import LoginView as DjangoLoginView

class CustomLoginView(DjangoLoginView):
    template_name = 'screener/login.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['auth_button_visible'] = _auth_button_visible() or self.request.GET.get('staff') == '1'
        return context

    def form_valid(self, form):
        user = form.get_user()
        profile = getattr(user, 'profile', None)
        is_privileged = user.is_staff or (profile and getattr(profile, 'can_view_stats', False))
        if (not _auth_button_visible()) and (not is_privileged):
            form.add_error(None, 'Login temporarily disabled')
            return self.form_invalid(form)
        return super().form_valid(form)


@csrf_exempt
@login_required
@require_http_methods(["GET", "POST"])
def api_chart_settings(request):
    from .models import UserChartSettings
    import json
    obj, _ = UserChartSettings.objects.get_or_create(user=request.user)
    if request.method == "GET":
        return JsonResponse({"settings": obj.settings or {}})
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "invalid json"}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({"error": "invalid payload"}, status=400)
    obj.settings = data
    obj.save(update_fields=["settings", "updated_at"])
    return JsonResponse({"ok": True})
