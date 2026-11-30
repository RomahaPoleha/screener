import ccxt
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.core.cache import cache
from django.shortcuts import render, redirect
from django.http import FileResponse, Http404
from django.contrib.auth import login
from django.contrib.auth import password_validation
from django.contrib.auth.forms import UserCreationForm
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

try:
    import psutil
    _PSUTIL_AVAILABLE = True
except ImportError:
    _PSUTIL_AVAILABLE = False


import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


class RegisterForm(UserCreationForm):
    """Р В¤Р С•РЎР‚Р СР В° РЎР‚Р ВµР С–Р С‘РЎРѓРЎвЂљРЎР‚Р В°РЎвЂ Р С‘Р С‘ РЎРѓ email"""
    email = forms.EmailField(
        required=True,
        label='Email',
        widget=forms.EmailInput(attrs={'class': 'form-input', 'placeholder': 'email@example.com'})
    )
    agree_terms = forms.BooleanField(
        required=True,
        label='РЎРѕРіР»Р°СЃРµРЅ СЃ РїРѕР»СЊР·РѕРІР°С‚РµР»СЊСЃРєРёРј СЃРѕРіР»Р°С€РµРЅРёРµРј',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        error_messages={'required': 'РќРµРѕР±С…РѕРґРёРјРѕ РїСЂРёРЅСЏС‚СЊ РїРѕР»СЊР·РѕРІР°С‚РµР»СЊСЃРєРѕРµ СЃРѕРіР»Р°С€РµРЅРёРµ'},
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-input')

        self.fields['username'].label = 'Р›РѕРіРёРЅ'
        self.fields['username'].help_text = 'РўРѕР»СЊРєРѕ Р±СѓРєРІС‹, С†РёС„СЂС‹ Рё СЃРёРјРІРѕР»С‹ @/./+/-/_'
        self.fields['username'].error_messages.update({
            'required': 'Р’РІРµРґРёС‚Рµ Р»РѕРіРёРЅ',
            'invalid': 'РќРµРґРѕРїСѓСЃС‚РёРјС‹Рµ СЃРёРјРІРѕР»С‹ РІ Р»РѕРіРёРЅРµ',
            'unique': 'РџРѕР»СЊР·РѕРІР°С‚РµР»СЊ СЃ С‚Р°РєРёРј Р»РѕРіРёРЅРѕРј СѓР¶Рµ СЃСѓС‰РµСЃС‚РІСѓРµС‚',
        })

        self.fields['email'].label = 'Email'
        self.fields['email'].help_text = 'РќР° СЌС‚РѕС‚ Р°РґСЂРµСЃ РїСЂРёРґС‘С‚ СЃСЃС‹Р»РєР° РґР»СЏ РїРѕРґС‚РІРµСЂР¶РґРµРЅРёСЏ'
        self.fields['email'].error_messages.update({
            'required': 'Р’РІРµРґРёС‚Рµ email',
            'invalid': 'Р’РІРµРґРёС‚Рµ РєРѕСЂСЂРµРєС‚РЅС‹Р№ email',
        })

        self.fields['password1'].label = 'РџР°СЂРѕР»СЊ'
        self.fields['password1'].help_text = 'РќРµ РјРµРЅРµРµ 8 СЃРёРјРІРѕР»РѕРІ, РЅРµ СЃР»РёС€РєРѕРј РїСЂРѕСЃС‚РѕР№ Рё РЅРµ РїРѕС…РѕР¶РёР№ РЅР° Р»РѕРіРёРЅ'
        self.fields['password1'].error_messages.update({
            'required': 'Р’РІРµРґРёС‚Рµ РїР°СЂРѕР»СЊ',
        })

        self.fields['password2'].label = 'РџРѕРґС‚РІРµСЂР¶РґРµРЅРёРµ РїР°СЂРѕР»СЏ'
        self.fields['password2'].help_text = 'РџРѕРІС‚РѕСЂРёС‚Рµ РїР°СЂРѕР»СЊ'
        self.fields['password2'].error_messages.update({
            'required': 'РџРѕРІС‚РѕСЂРёС‚Рµ РїР°СЂРѕР»СЊ',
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
                        translated.append('РџР°СЂРѕР»СЊ СЃР»РёС€РєРѕРј РєРѕСЂРѕС‚РєРёР№.')
                    elif 'too common' in low:
                        translated.append('РџР°СЂРѕР»СЊ СЃР»РёС€РєРѕРј РїСЂРѕСЃС‚РѕР№.')
                    elif 'too similar' in low or 'too close' in low:
                        translated.append('РџР°СЂРѕР»СЊ СЃР»РёС€РєРѕРј РїРѕС…РѕР¶ РЅР° Р»РѕРіРёРЅ РёР»Рё email.')
                    elif 'entirely numeric' in low or 'only numeric' in low:
                        translated.append('РџР°СЂРѕР»СЊ РЅРµ РјРѕР¶РµС‚ СЃРѕСЃС‚РѕСЏС‚СЊ С‚РѕР»СЊРєРѕ РёР· С†РёС„СЂ.')
                    else:
                        translated.append(str(message))
                self.add_error(password_field_name, forms.ValidationError(translated))

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
        return user

# Р“Р»РѕР±Р°Р»СЊРЅР°СЏ СЃРµСЃСЃРёСЏ РґР»СЏ РїРµСЂРµРёСЃРїРѕР»СЊР·РѕРІР°РЅРёСЏ TCP-СЃРѕРµРґРёРЅРµРЅРёР№ (Keep-Alive)
# Р­С‚Рѕ РіР»Р°РІРЅС‹Р№ СЃРµРєСЂРµС‚ СѓСЃРєРѕСЂРµРЅРёСЏ РїРѕРІС‚РѕСЂРЅС‹С… Р·Р°РїСЂРѕСЃРѕРІ Рє РѕРґРЅРёРј Рё С‚РµРј Р¶Рµ Р±РёСЂР¶Р°Рј
_http_session = None


def register(request):
    """Р РµРіРёСЃС‚СЂР°С†РёСЏ РЅРѕРІРѕРіРѕ РїРѕР»СЊР·РѕРІР°С‚РµР»СЏ СЃ РїРѕРґС‚РІРµСЂР¶РґРµРЅРёРµРј email"""
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = False  # РќРµ Р°РєС‚РёРІРёСЂСѓРµРј РґРѕ РїРѕРґС‚РІРµСЂР¶РґРµРЅРёСЏ email
            user.save()

            # РЎРѕР·РґР°С‘Рј РїСЂРѕС„РёР»СЊ Рё РіРµРЅРµСЂРёСЂСѓРµРј С‚РѕРєРµРЅ
            profile = UserProfile.objects.create(user=user)
            token = profile.generate_verification_token()

            # Р¤РѕСЂРјРёСЂСѓРµРј СЃСЃС‹Р»РєСѓ РґР»СЏ РїРѕРґС‚РІРµСЂР¶РґРµРЅРёСЏ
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
    """Р СџР С•Р Т‘РЎвЂљР Р†Р ВµРЎР‚Р В¶Р Т‘Р ВµР Р…Р С‘Р Вµ email Р С—Р С• РЎвЂљР С•Р С”Р ВµР Р…РЎС“"""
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
    """РџРѕРІС‚РѕСЂРЅР°СЏ РѕС‚РїСЂР°РІРєР° РїРёСЃСЊРјР° РїРѕРґС‚РІРµСЂР¶РґРµРЅРёСЏ"""
    email = request.POST.get('email')
    try:
        users = User.objects.filter(email=email)
        if not users.exists():
            pass  # РќРµ СЃРѕРѕР±С‰Р°РµРј, СЃСѓС‰РµСЃС‚РІСѓРµС‚ Р»Рё email (Р±РµР·РѕРїР°СЃРЅРѕСЃС‚СЊ)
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
                subject='РџРѕРґС‚РІРµСЂР¶РґРµРЅРёРµ email вЂ” ReconAve',
                message=f'РџСЂРёРІРµС‚, {user.username}!\n\nРџРѕРґС‚РІРµСЂРґРё email: {verify_url}\n\nРЎСЃС‹Р»РєР° РґРµР№СЃС‚РІРёС‚РµР»СЊРЅР° 24 С‡Р°СЃР°.',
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
        # РќР°СЃС‚СЂРѕР№РєР° РїСѓР»Р° СЃРѕРµРґРёРЅРµРЅРёР№ Рё Р±С‹СЃС‚СЂС‹С… РїРѕРІС‚РѕСЂРЅС‹С… РїРѕРїС‹С‚РѕРє РїСЂРё СЃР±РѕСЏС…
        retry = Retry(total=1, backoff_factor=0.1, status_forcelist=[500, 502, 503, 504])
        adapter = HTTPAdapter(pool_connections=20, pool_maxsize=40, max_retries=retry)
        _http_session.mount('http://', adapter)
        _http_session.mount('https://', adapter)
    return _http_session




# Р“Р»РѕР±Р°Р»СЊРЅС‹Р№ exchange РѕР±СЉРµРєС‚ вЂ” СЃРѕР·РґР°С‘С‚СЃСЏ РѕРґРёРЅ СЂР°Р·
_binance_exchange_future = None
_volume_poller_started = False



def get_binance_exchange():
    """Р›РµРЅРёРІР°СЏ РёРЅРёС†РёР°Р»РёР·Р°С†РёСЏ exchange (СЌРєРѕРЅРѕРјРёС‚ 50-100РјСЃ РЅР° Р·Р°РїСЂРѕСЃ)"""
    global _binance_exchange_future
    if _binance_exchange_future is None:
        _binance_exchange_future = ccxt.binance({
            'enableRateLimit': True,
            'options': {'defaultType': 'future'},
            'timeout': 30000
        })
    return _binance_exchange_future


# РњР°РєСЃРёРјР°Р»СЊРЅС‹Р№ РІРѕР·СЂР°СЃС‚ РєСЌС€Р° РїРѕ С‚Р°Р№РјС„СЂРµР№РјР°Рј (РІ СЃРµРєСѓРЅРґР°С…)
MAX_CACHE_AGE = {
    '1m':  120,     # 2 РјРёРЅСѓС‚С‹
    '5m':  360,     # 6 РјРёРЅСѓС‚
    '15m': 1080,    # 18 РјРёРЅСѓС‚
    '30m': 2160,    # 36 РјРёРЅСѓС‚
    '1h':  4320,    # 72 РјРёРЅСѓС‚С‹
    '4h':  17280,   # 4.8 С‡Р°СЃР°
    '1d':  86400,   # 24 С‡Р°СЃР°
}


BASE_DIR = Path(__file__).resolve().parent.parent

# РњРёРЅРёРјР°Р»СЊРЅС‹Р№ РѕР±СЉС‘Рј РґР»СЏ С„РёР»СЊС‚СЂР°С†РёРё
MIN_VOLUME = 100_000


def get_symbols_from_tickers():
    """РџРѕР»СѓС‡Р°РµС‚ СЃРїРёСЃРѕРє РјРѕРЅРµС‚ СЃ Binance Futures + RVOL Рё С†РµРЅР° РґР»СЏ Р°Р»РµСЂС‚РѕРІ"""
    try:
        exchange = get_binance_exchange()

        # вњ… РЇР’РќРћ Р·Р°РїСЂР°С€РёРІР°РµРј С‚РѕР»СЊРєРѕ С„СЊСЋС‡РµСЂСЃС‹ (USDT-M).
        # Р­С‚Рѕ РїСЂРµРґРѕС‚РІСЂР°С‰Р°РµС‚ РІРѕР·РІСЂР°С‚ СЃРїРѕС‚РѕРІС‹С… С‚РёРєРµСЂРѕРІ РІ РЅРµРєРѕС‚РѕСЂС‹С… РІРµСЂСЃРёСЏС… CCXT.
        tickers = exchange.fetch_tickers(params={'type': 'future'})

        symbols_with_volume = []
        for symbol, data in tickers.items():
            # вњ… Р–РµСЃС‚РєР°СЏ С„РёР»СЊС‚СЂР°С†РёСЏ: РѕСЃС‚Р°РІР»СЏРµРј С‚РѕР»СЊРєРѕ СЃС‚СЂРѕРєРё, Р·Р°РєР°РЅС‡РёРІР°СЋС‰РёРµСЃСЏ РЅР° ':USDT'
            if not symbol.endswith(':USDT'):
                continue

            volume = data.get('quoteVolume') or 0
            if volume < MIN_VOLUME:
                continue

            # вњ… Р‘РѕР»РµРµ РЅР°РґРµР¶РЅР°СЏ РѕС‡РёСЃС‚РєР°: "BTC/USDT:USDT" -> "BTC/USDT" -> "BTC"
            clean_symbol = symbol.split(':')[0].replace('/USDT', '')

            # Р’Р°С€Рё СЃСѓС‰РµСЃС‚РІСѓСЋС‰РёРµ С„РёР»СЊС‚СЂС‹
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
            # вњ… РќРћР’РћР•: РћС†РµРЅРєР° РєРѕР»РёС‡РµСЃС‚РІР° СЃРґРµР»РѕРє Р·Р° 24С‡
            # РџСЂРёР±Р»РёР·РёС‚РµР»СЊРЅРѕ: deals в‰€ volume / (price * 10)
            # РџСЂРµРґРїРѕР»Р°РіР°РµРј СЃСЂРµРґРЅРёР№ СЂР°Р·РјРµСЂ СЃРґРµР»РєРё ~10 USDT
            estimated_deals = int(volume / max(price, 1) / 10) if price > 0 else 0

            symbols_with_volume.append({
                'symbol': clean_symbol,
                'volume': volume,
                'change': round(data.get('percentage') or 0, 2),
                'rvol': round(rvol, 2),
                'price': price,
                'deals': estimated_deals  # рџ’Ў РљРѕР»РёС‡РµСЃС‚РІРѕ СЃРґРµР»РѕРє Р·Р° 24С‡ (РѕС†РµРЅРєР°)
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
    """API: СЃРїРёСЃРѕРє РјРѕРЅРµС‚ (С‚РѕР»СЊРєРѕ Futures) + Р»РµРЅРёРІС‹Р№ СЃС‚Р°СЂС‚ RVOL РїРѕР»Р»РµСЂР°"""
    global _volume_poller_started

    # Р›РµРЅРёРІС‹Р№ СЃС‚Р°СЂС‚ РїРѕР»Р»РµСЂР° РїСЂРё РїРµСЂРІРѕРј Р·Р°РїСЂРѕСЃРµ
    if not _volume_poller_started:
        _volume_poller_started = True

        def fetch_fn():
            exchange = get_binance_exchange()
            # вњ… РЇРІРЅРѕ СѓРєР°Р·С‹РІР°РµРј С‚РёРї СЂС‹РЅРєР° Рё Р·РґРµСЃСЊ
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
    """API: С‚РѕС‡РЅС‹Р№ count СЃРґРµР»РѕРє Р·Р° 24С‡ РґР»СЏ С‚РѕРї РјРѕРЅРµС‚"""
    global _volume_poller_started
    
    # Р›РµРЅРёРІС‹Р№ СЃС‚Р°СЂС‚ - Р·Р°РїСѓСЃРєР°РµРј РѕРґРёРЅ СЂР°Р·
    if not _volume_poller_started:
        _volume_poller_started = True
    
    exchange = get_binance_exchange()
    
    # Р‘РµСЂРµРј С‚РѕР»СЊРєРѕ С‚РѕРї РјРѕРЅРµС‚ РґР»СЏ СЌРєРѕРЅРѕРјРёРё Р·Р°РїСЂРѕСЃРѕРІ
    # РџРѕР»СѓС‡Р°РµРј С‚РёРєРµСЂС‹
    tickers = exchange.fetch_tickers(params={'type': 'future'})
    
    trades_data = {}
    for symbol, data in tickers.items():
        if not symbol.endswith(':USDT'):
            continue
        
        # РџРѕР»СѓС‡Р°РµРј count СЃРґРµР»РѕРє РёР· ticker info
        # Сѓ Binance РµСЃС‚СЊ РїРѕР»Рµ 'count' РІ РґРѕРїРѕР»РЅРёС‚РµР»СЊРЅС‹С… РґР°РЅРЅС‹С… (РєРѕР»РёС‡РµСЃС‚РІРѕ СЃРґРµР»РѕРє Р·Р° 24С‡)
        info = data.get('info', {})
        trade_count = info.get('count', 0) if info else 0
        
        # РўР°РєР¶Рµ РјРѕР¶РЅРѕ РёСЃРїРѕР»СЊР·РѕРІР°С‚СЊ len(ticker['trades']) РЅРѕ СЌС‚Рѕ РґРѕСЂРѕРіРѕ
        # trade_count = len(data.get('trades', []))  # Too expensive
        
        if trade_count > 0:
            #_clean symbol
            clean_symbol = symbol.split(':')[0].replace('/USDT', '')
            if '-' not in clean_symbol and len(clean_symbol) <= 15:
                trades_data[clean_symbol] = trade_count
    
    return JsonResponse(trades_data)


# ==========================================
# API Р¤РЈРќРљР¦РРЇ
# ==========================================
@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_candles(request, symbol):
    """API: РёСЃС‚РѕСЂРёСЏ СЃРІРµС‡РµР№ СЃ СѓРјРЅС‹Рј РєСЌС€РёСЂРѕРІР°РЅРёРµРј РїРѕ С‚Р°Р№РјС„СЂРµР№РјСѓ"""
    tf = request.GET.get('tf', '1m')
    cache_key = f"candles_{symbol}_{tf}_future"
    cached = cache.get(cache_key)

    # РЈРњРќР«Р™ РљР­РЁ: РїСЂРѕРІРµСЂСЏРµРј РЅРµ С‚РѕР»СЊРєРѕ РЅР°Р»РёС‡РёРµ, РЅРѕ Рё СЃРІРµР¶РµСЃС‚СЊ РїРѕСЃР»РµРґРЅРµР№ СЃРІРµС‡Рё
    if cached:
        try:
            now_ts = int(time.time())
            last_candle_ts = cached[-1]['time']
            age = now_ts - last_candle_ts
            max_age = MAX_CACHE_AGE.get(tf, 120)

            # age < 0 = СЃРІРµС‡Р° РёР· Р±СѓРґСѓС‰РµРіРѕ (СЂР°СЃСЃРёРЅС…СЂРѕРЅРёР·Р°С†РёСЏ С‡Р°СЃРѕРІ) вЂ” СЃС‡РёС‚Р°РµРј СЃРІРµР¶РµР№
            if age < max_age:
                return JsonResponse(cached, safe=False)
            # РРЅР°С‡Рµ РєСЌС€ СѓСЃС‚Р°СЂРµР» вЂ” РёРґС‘Рј Р·Р° РЅРѕРІС‹РјРё РґР°РЅРЅС‹РјРё
        except (KeyError, IndexError, TypeError):
            pass  # РљСЌС€ РїРѕРІСЂРµР¶РґС‘РЅ вЂ” РёРґС‘Рј Р·Р° РЅРѕРІС‹РјРё РґР°РЅРЅС‹РјРё

    # FETCH РЎ Р‘РР Р–Р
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
        return JsonResponse({'error': f'{symbol} РЅРµРґРѕСЃС‚СѓРїРµРЅ'}, status=404)
    except Exception as e:
        print(f"Error api_candles {symbol}: {e}")
        # Р•СЃР»Рё РµСЃС‚СЊ СЃС‚Р°СЂС‹Р№ РєСЌС€ вЂ” РѕС‚РґР°С‘Рј РµРіРѕ РґР°Р¶Рµ СѓСЃС‚Р°СЂРµРІС€РёР№ (Р»СѓС‡С€Рµ С‡РµРј 500)
        if cached:
            return JsonResponse(cached, safe=False)
        return JsonResponse({'error': str(e)}, status=500)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_natr(request):
    """API: NATR РґР°РЅРЅС‹Рµ (С‚РѕР»СЊРєРѕ Futures)"""
    # РљСЌС€ РїРѕСЃР»РµРґРЅРµРіРѕ СѓСЃРїРµС€РЅРѕРіРѕ РѕС‚РІРµС‚Р° (Р·Р°С‰РёС‚Р° РѕС‚ РІСЂРµРјРµРЅРЅС‹С… РїСѓСЃС‚С‹С… СЂРµР·СѓР»СЊС‚Р°С‚РѕРІ)
    api_cache_key = 'natr:api:response'
    cached_api = cache.get(api_cache_key)
    if cached_api is not None:
        return JsonResponse(cached_api)

    natr_data = {}
    last_update_times = cache.get("natr_last_update_times_future", {})

    # РџРѕР»СѓС‡Р°РµРј РІСЃРµ РєР»СЋС‡Рё NATR РёР· РєСЌС€Р° (batch read)
    # РџР°С‚С‚РµСЂРЅ: natr_{symbol}_future
    # РСЃРїРѕР»СЊР·СѓРµРј get_many РµСЃР»Рё РґРѕСЃС‚СѓРїРЅРѕ, РёРЅР°С‡Рµ fallback
    try:
        # РџС‹С‚Р°РµРјСЃСЏ РїРѕР»СѓС‡РёС‚СЊ СЃРїРёСЃРѕРє СЃРёРјРІРѕР»РѕРІ РёР· volume_history РєСЌС€Р° poller'Р°
        # Р•СЃР»Рё РЅРµС‚ вЂ” С‡РёС‚Р°РµРј РєР»СЋС‡Рё NATR
        from django.core.cache import caches
        cache_backend = caches['default']
        
        # Р‘С‹СЃС‚СЂС‹Р№ РїСѓС‚СЊ: РµСЃР»Рё РµСЃС‚СЊ РґРѕСЃС‚СѓРї Рє РєР»РёРµРЅС‚Сѓ Redis, СЃРєР°РЅРёСЂСѓРµРј РєР»СЋС‡Рё
        symbols = set()
        if hasattr(cache_backend, 'client'):
            client = cache_backend.client
            if hasattr(client, 'scan_iter'):
                for key in client.scan_iter(match="natr_*_future", count=1000):
                    # key format: natr_BTC_future
                    parts = key.decode().split('_')
                    if len(parts) >= 2:
                        symbols.add(parts[1])
        
        # Fallback: РµСЃР»Рё scan РЅРµ РґРѕСЃС‚СѓРїРµРЅ, С‡РёС‚Р°РµРј РёР· РёР·РІРµСЃС‚РЅРѕРіРѕ РєСЌС€Р°
        if not symbols:
            coins = cache.get("coins_future")
            if coins:
                symbols = {c['symbol'] for c in coins}
    except Exception:
        # РќР° РєСЂР°Р№РЅРёР№ СЃР»СѓС‡Р°Р№ вЂ” С‡РёС‚Р°РµРј coins_future
        coins = cache.get("coins_future")
        if coins:
            symbols = {c['symbol'] for c in coins}
        else:
            symbols = set()

    # Batch read NATR data РґР»СЏ РЅР°Р№РґРµРЅРЅС‹С… СЃРёРјРІРѕР»РѕРІ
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
            # Fallback: РїРѕ РѕРґРЅРѕРјСѓ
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
    """API: РїР»РѕС‚РЅРѕСЃС‚Рё РёР· Redis (Binance + Bybit + OKX)"""
    import time

    try:
        min_volume = int(request.GET.get('min_volume', 10000))
    except ValueError:
        min_volume = 10000

    try:
        limit_per_exchange = int(request.GET.get('limit', 50))
    except ValueError:
        limit_per_exchange = 50

    limit_per_exchange = max(1, min(limit_per_exchange, 50))

    market = request.GET.get('market', 'futures')
    if market not in ['futures', 'spot']:
        market = 'futures'

    now = time.time()
    symbol_upper = symbol.upper()

    # РќРѕСЂРјР°Р»РёР·СѓРµРј СЃРёРјРІРѕР»: СѓР±РёСЂР°РµРј СЃСѓС„С„РёРєСЃ USDT РґР»СЏ РµРґРёРЅРѕРѕР±СЂР°Р·РёСЏ
    # (РІРЅСѓС‚СЂРё С…СЂР°РЅРёС‚СЃСЏ РєР°Рє BTCUSDT РґР»СЏ Alpha, BTC РґР»СЏ РѕСЃС‚Р°Р»СЊРЅС‹С…)
    symbol_base = symbol_upper.replace('USDT', '') if symbol_upper.endswith('USDT') else symbol_upper

    EXCHANGES = ['binance', 'bybit', 'okx', 'gate', 'mexc', 'bitget', 'binance_alpha']
    result_by_exchange = {ex: [] for ex in EXCHANGES}

    for exchange in EXCHANGES:
        # Binance Alpha С…СЂР°РЅРёС‚ РєР»СЋС‡Рё РЎ USDT (BTCUSDT), РѕСЃС‚Р°Р»СЊРЅС‹Рµ Р‘Р•Р— USDT (BTC)
        if exchange == 'binance_alpha' and market == 'spot':
            cache_key_symbol = symbol_base + 'USDT'
        else:
            cache_key_symbol = symbol_base
        # Р•РґРёРЅС‹Р№ С„РѕСЂРјР°С‚ РєР»СЋС‡РµР№ РґР»СЏ Р’РЎР•РҐ Р±РёСЂР¶: scalp:{market}:{exchange}:{symbol}
        key = f"scalp:{market}:{exchange}:{cache_key_symbol}"

        data = cache.get(key)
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

    return JsonResponse({
        'version': 'api_scalp_v3',
        'symbol': symbol_upper,
        'densities': densities,
        'market': market,
        'server_time': now,
        'counts': {ex: len(result_by_exchange[ex]) for ex in EXCHANGES} | {'total': len(densities)},
        'by_exchange': {ex: result_by_exchange[ex] for ex in EXCHANGES},
    })



# РџСѓС‚СЊ Рє РїР°РїРєРµ СЃРѕ Р·РІСѓРєР°РјРё (СЂСЏРґРѕРј СЃ manage.py)
SOUNDS_DIR = BASE_DIR / 'sounds'


@csrf_exempt
@require_http_methods(["GET"])
def api_sound(request, filename):
    """РћС‚РґР°С‘С‚ Р°СѓРґРёРѕС„Р°Р№Р» РёР· РїР°РїРєРё sounds"""
    # Р—Р°С‰РёС‚Р° РѕС‚ path traversal
    if '..' in filename or '/' in filename or '\\' in filename:
        raise Http404

    filepath = SOUNDS_DIR / filename

    if not filepath.exists():
        raise Http404(f'Р—РІСѓРє РЅРµ РЅР°Р№РґРµРЅ: {filename}')

    return FileResponse(
        open(filepath, 'rb'),
        content_type='audio/mpeg',
        as_attachment=False
    )

@csrf_exempt
@require_http_methods(["GET"])
def api_logo(request):
    """РћС‚РґР°С‘С‚ Р»РѕРіРѕС‚РёРї (PNG)"""
    filepath = BASE_DIR / 'logo.png'
    if not filepath.exists():
        raise Http404('Р›РѕРіРѕС‚РёРї РЅРµ РЅР°Р№РґРµРЅ')
    return FileResponse(open(filepath, 'rb'), content_type='image/png')


@csrf_exempt
@require_http_methods(["GET"])
def api_health_memory(request):
    """Р­РЅРґРїРѕРёРЅС‚ РїСЂРѕРІРµСЂРєРё РїРѕС‚СЂРµР±Р»РµРЅРёСЏ РїР°РјСЏС‚Рё"""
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
@login_required
def index(request):
    """Р“Р»Р°РІРЅР°СЏ СЃС‚СЂР°РЅРёС†Р°"""
    return render(request, 'screener/index.html')

@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_candles_history(request, symbol):
    """API: РіР»СѓР±РѕРєР°СЏ РёСЃС‚РѕСЂРёСЏ СЃРІРµС‡РµР№ (РґРѕ 1500 СЃРІРµС‡РµР№)"""
    tf = request.GET.get('tf', '1m')
    
    # РћРїСЂРµРґРµР»СЏРµРј Р»РёРјРёС‚ РІ Р·Р°РІРёСЃРёРјРѕСЃС‚Рё РѕС‚ С‚Р°Р№РјС„СЂРµР№РјР° (TradingView.РїРѕРґРѕР±РЅС‹Рµ РёРЅС‚РµСЂРІР°Р»С‹)
    limits = {
        '1m': 4320,   # 3 РґРЅСЏ (1440 Г— 3)
        '5m': 2016,   # 1 РЅРµРґРµР»СЏ
        '15m': 2880,  # 1 РјРµСЃСЏС†
        '30m': 1440,  # 1 РјРµСЃСЏС†  
        '1h': 2160,   # 3 РјРµСЃСЏС†Р°
        '4h': 1080,   # 6 РјРµСЃСЏС†РµРІ
        '1d': 365,    # 1 РіРѕРґ
        '1w': 260,    # 5 Р»РµС‚
    }
    limit = limits.get(tf, 1000)
    
    cache_key = f"candles_hist_v2_{symbol}_{tf}_future"  # v2: РґР»СЏ 1m С‚РµРїРµСЂСЊ 3 РґРЅСЏ (4320 СЃРІРµС‡РµР№)
    cached = cache.get(cache_key)
    
    # РСЃРїРѕР»СЊР·СѓРµРј РєСЌС€, РµСЃР»Рё РѕРЅ СЃРІРµР¶РёР№ (30 РјРёРЅСѓС‚ РґР»СЏ РёСЃС‚РѕСЂРёРё)
    if cached:
        try:
            # РџСЂРѕРІРµСЂСЏРµРј СЃРІРµР¶РµСЃС‚СЊ РїРѕСЃР»РµРґРЅРµР№ СЃРІРµС‡Рё
            now_ts = int(time.time())
            last_candle_ts = cached[-1]['time']
            if now_ts - last_candle_ts < 1800:  # 30 РјРёРЅСѓС‚
                return JsonResponse(cached, safe=False)
        except (KeyError, IndexError, TypeError):
            pass  # РљСЌС€ РїРѕРІСЂРµР¶РґС‘РЅ
    
    try:
        exchange = get_binance_exchange()
        pair = f"{symbol}/USDT:USDT"
        
        # Binance РёРјРµРµС‚ РѕРіСЂР°РЅРёС‡РµРЅРёРµ РЅР° РєРѕР»РёС‡РµСЃС‚РІРѕ СЃРІРµС‡РµР№ Р·Р° РѕРґРёРЅ Р·Р°РїСЂРѕСЃ
        # Р”Р»СЏ futures, РјР°РєСЃРёРјР°Р»СЊРЅС‹Р№ Р»РёРјРёС‚ РѕР±С‹С‡РЅРѕ 1000 СЃРІРµС‡РµР№
        # Р•СЃР»Рё Р·Р°РїСЂРѕСЃРёР»Рё Р±РѕР»СЊС€Рµ, РґРµР»Р°РµРј РЅРµСЃРєРѕР»СЊРєРѕ Р·Р°РїСЂРѕСЃРѕРІ
        ohlcv = []
        
        if tf == '1m' and limit > 1000:
            # Р”Р»СЏ 1m РґРµР»Р°РµРј РЅРµСЃРєРѕР»СЊРєРѕ Р·Р°РїСЂРѕСЃРѕРІ С‡С‚РѕР±С‹ РїРѕР»СѓС‡РёС‚СЊ 3 РґРЅСЏ (4320 СЃРІРµС‡РµР№)
            # Binance Futures РѕРіСЂР°РЅРёС‡РёРІР°РµС‚ 1000 СЃРІРµС‡РµР№ Р·Р° Р·Р°РїСЂРѕСЃ
            # Р Р°СЃСЃС‡РёС‚С‹РІР°РµРј timestamp РґР»СЏ 3 РґРЅРµР№ РЅР°Р·Р°Рґ (РІ РјРёР»Р»РёСЃРµРєСѓРЅРґР°С…)
            import time
            now_ms = int(time.time() * 1000)
            three_days_ago_ms = now_ms - (3 * 24 * 60 * 60 * 1000)  # 3 РґРЅСЏ РЅР°Р·Р°Рґ
            
            # РџРѕР»СѓС‡Р°РµРј СЃРІРµС‡Рё РїРѕСЂС†РёСЏРјРё РїРѕ 1000
            since = three_days_ago_ms
            batch_size = 1000
            
            while len(ohlcv) < limit:
                try:
                    batch = exchange.fetch_ohlcv(pair, timeframe=tf, since=since, limit=batch_size)
                    if not batch:
                        break
                    
                    ohlcv.extend(batch)
                    
                    # Р•СЃР»Рё РїРѕР»СѓС‡РёР»Рё РјРµРЅСЊС€Рµ С‡РµРј Р·Р°РїСЂРѕСЃРёР»Рё, Р·РЅР°С‡РёС‚ РґР°РЅРЅС‹Рµ Р·Р°РєРѕРЅС‡РёР»РёСЃСЊ
                    if len(batch) < batch_size:
                        break
                    
                    # РЈСЃС‚Р°РЅР°РІР»РёРІР°РµРј since РґР»СЏ СЃР»РµРґСѓСЋС‰РµРіРѕ Р±Р°С‚С‡Р° РєР°Рє РІСЂРµРјСЏ РїРѕСЃР»РµРґРЅРµР№ СЃРІРµС‡Рё + 1 РјРёРЅСѓС‚Р°
                    since = batch[-1][0] + 60 * 1000
                    
                    # РќРµ Р·Р°С†РёРєР»РёРІР°С‚СЊСЃСЏ
                    if len(ohlcv) >= limit or since > now_ms:
                        break
                        
                except Exception as e:
                    print(f"РћС€РёР±РєР° РїСЂРё РїРѕР»СѓС‡РµРЅРёРё Р±Р°С‚С‡Р° РґР»СЏ {symbol} {tf}: {e}")
                    break
            
            # РћРіСЂР°РЅРёС‡РёРІР°РµРј Р»РёРјРёС‚РѕРј Рё СЃРѕСЂС‚РёСЂСѓРµРј РїРѕ РІСЂРµРјРµРЅРё (РѕС‚ СЃС‚Р°СЂС‹С… Рє РЅРѕРІС‹Рј)
            ohlcv = ohlcv[:limit]
            ohlcv.sort(key=lambda x: x[0])  # РЎРѕСЂС‚РёСЂРѕРІРєР° РїРѕ timestamp
        else:
            # Р”Р»СЏ РґСЂСѓРіРёС… С‚Р°Р№РјС„СЂРµР№РјРѕРІ РѕРґРёРЅ Р·Р°РїСЂРѕСЃ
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
        
        # РљСЌС€РёСЂСѓРµРј РЅР° 1 С‡Р°СЃ РґР»СЏ РёСЃС‚РѕСЂРёРё
        cache.set(cache_key, candles, 3600)
        return JsonResponse(candles, safe=False)
    except Exception as e:
        # Р’ СЃР»СѓС‡Р°Рµ РѕС€РёР±РєРё РїРѕРїСЂРѕР±СѓРµРј РѕС‚РґР°С‚СЊ СЃС‚Р°СЂС‹Р№ РєСЌС€, РµСЃР»Рё РѕРЅ РµСЃС‚СЊ
        if cached:
            return JsonResponse(cached, safe=False)
        return JsonResponse({'error': str(e)}, status=500)
            
            
@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_scalp_active(request):
    """Р’РѕР·РІСЂР°С‰Р°РµС‚ РјРѕРЅРµС‚С‹, Сѓ РєРѕС‚РѕСЂС‹С… СЃРµР№С‡Р°СЃ РµСЃС‚СЊ РїР»РѕС‚РЅРѕСЃС‚Рё"""
    from . import binance_monitor_async as binance_monitor
    from . import bybit_monitor_async as bybit_monitor

    active = {}

    # РЎРѕР±РёСЂР°РµРј РІСЃРµ РјРѕРЅРёС‚РѕСЂРёРјС‹Рµ СЃРёРјРІРѕР»С‹
    all_symbols = set()
    all_symbols.update(binance_monitor.futures_symbols or [])
    all_symbols.update(binance_monitor.spot_symbols or [])
    all_symbols.update(bybit_monitor.bybit_futures_symbols or [])
    all_symbols.update(bybit_monitor.bybit_spot_symbols or [])
    # Alpha symbols РёР· alpha_monitor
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
        # Binance Alpha: РєР»СЋС‡ РЎ USDT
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
    """РџСЂРѕРєСЃРё РґР»СЏ MEXC СЃС‚Р°РєР°РЅРѕРІ (РѕР±С…РѕРґ CORS) - РћРџРўРРњРР—РР РћР’РђРќРћ"""
    market = request.GET.get('market', 'futures')
    symbol = request.GET.get('symbol', '').upper()

    if not symbol or market not in ['futures', 'spot']:
        return JsonResponse({'error': 'bad params'}, status=400)

    cache_key = f"mexc:depth:{market}:{symbol}"

    # вњ… РЈРњР•РќР¬РЁР•РќРќР«Р™ РљР­РЁ: 1 СЃРµРєСѓРЅРґР° РІРјРµСЃС‚Рѕ 2.
    # Р•СЃР»Рё РґР°РЅРЅС‹Рµ РµСЃС‚СЊ Рё РѕРЅРё СЃРІРµР¶РµРµ 1 СЃРµРє, РѕС‚РґР°РµРј РјРіРЅРѕРІРµРЅРЅРѕ.
    cached = cache.get(cache_key)
    if cached is not None:
        return JsonResponse(cached)

    # вњ… РЈРњР•РќР¬РЁР•РќРќР«Р™ LIMIT: 50 РІРјРµСЃС‚Рѕ 100. РњРµРЅСЊС€Рµ РґР°РЅРЅС‹С… РїРѕ СЃРµС‚Рё = Р±С‹СЃС‚СЂРµРµ РїР°СЂСЃРёРЅРі.
    # Р•СЃР»Рё РІР°Рј РЅСѓР¶РЅРѕ С‚РѕР»СЊРєРѕ Р±Р»РёР¶Р°Р№С€РµРµ РѕРєСЂСѓР¶РµРЅРёРµ, РїРѕСЃС‚Р°РІСЊС‚Рµ limit=20
    limit = 50

    if market == 'futures':
        url = f"https://contract.mexc.com/api/v1/contract/depth/{symbol}_USDT?limit={limit}"
    else:
        url = f"https://api.mexc.com/api/v3/depth?symbol={symbol}USDT&limit={limit}"

    try:
        # вњ… РРЎРџРћР›Р¬Р—РЈР•Рњ РЎР•РЎРЎРР® Р Р–Р•РЎРўРљРР™ РўРђР™РњРђРЈРў (3 СЃРµРє РІРјРµСЃС‚Рѕ 8)
        res = get_http_session().get(url, timeout=3, headers={'User-Agent': 'Mozilla/5.0'})
        if not res.ok:
            return JsonResponse({'bids': [], 'asks': []})
        data = res.json()
    except Exception as e:
        print(f"Warning api_mexc_depth({market} {symbol}): {e}")
        # РџСЂРё РѕС€РёР±РєРµ РјРѕР¶РЅРѕ РІРµСЂРЅСѓС‚СЊ СЃС‚Р°СЂС‹Р№ РєСЌС€, РµСЃР»Рё РѕРЅ РµСЃС‚СЊ (РґР°Р¶Рµ РїСЂРѕС‚СѓС…С€РёР№), С‡С‚РѕР±С‹ РЅРµ Р»РѕРјР°С‚СЊ С„СЂРѕРЅС‚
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

    # вњ… РљСЌС€РёСЂСѓРµРј РЅР° 1 СЃРµРєСѓРЅРґСѓ. Р”Р»СЏ СЃРєР°Р»СЊРїРёРЅРіР° СЌС‚Рѕ РѕРїС‚РёРјР°Р»СЊРЅС‹Р№ Р±Р°Р»Р°РЅСЃ.
    cache.set(cache_key, result, 1)
    return JsonResponse(result)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_gate_depth(request):
    """РџСЂРѕРєСЃРё РґР»СЏ Gate.io СЃС‚Р°РєР°РЅРѕРІ (РѕР±С…РѕРґ CORS) - РћРџРўРРњРР—РР РћР’РђРќРћ"""
    market = request.GET.get('market', 'futures')
    symbol = request.GET.get('symbol', '').upper()

    if not symbol or market not in ['futures', 'spot']:
        return JsonResponse({'error': 'bad params'}, status=400)

    cache_key = f"gate:depth:{market}:{symbol}"
    cached = cache.get(cache_key)
    if cached is not None:
        return JsonResponse(cached)

    limit = 50  # вњ… РЈРјРµРЅСЊС€РµРЅРѕ СЃ 100 РґР»СЏ СѓСЃРєРѕСЂРµРЅРёСЏ

    if market == 'futures':
        url = f"https://api.gateio.ws/api/v4/futures/usdt/order_book?contract={symbol}_USDT&limit={limit}"
    else:
        url = f"https://api.gateio.ws/api/v4/spot/order_book?currency_pair={symbol}_USDT&limit={limit}"

    try:
        # вњ… РРЎРџРћР›Р¬Р—РЈР•Рњ РЎР•РЎРЎРР® Р РўРђР™РњРђРЈРў 3 СЃРµРє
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

    # вњ… РљСЌС€РёСЂСѓРµРј РЅР° 1 СЃРµРєСѓРЅРґСѓ
    cache.set(cache_key, result, 1)
    return JsonResponse(result)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_impulse_alerts(request):
    """API: РїРѕСЃР»РµРґРЅРёРµ РёРјРїСѓР»СЊСЃС‹ РёР· Redis"""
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

    # Р¤РёР»СЊС‚СЂСѓРµРј С‚РѕР»СЊРєРѕ РЅРѕРІС‹Рµ (РїРѕСЃР»Рµ since)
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
    """API: РїСЂРѕРІРµСЂРєР° РґРѕСЃС‚СѓРїРЅРѕСЃС‚Рё СЃРёРјРІРѕР»Р° РЅР° Р±РёСЂР¶Р°С…"""
    symbol = symbol.upper().strip()
    
    # РРјРїРѕСЂС‚РёСЂСѓРµРј СЃРїРёСЃРєРё СЃРёРјРІРѕР»РѕРІ РёР· РІСЃРµС… РјРѕРЅРёС‚РѕСЂРѕРІ
    from . import binance_monitor_async as binance_monitor
    from . import bybit_monitor_async as bybit_monitor
    from . import okx_monitor_async as okx_monitor
    from . import gate_monitor_async as gate_monitor
    from . import mexc_monitor_async as mexc_monitor
    from . import bitget_monitor_async as bitget_monitor
    
    # РќРѕСЂРјР°Р»РёР·СѓРµРј СЃРїРёСЃРєРё РјРѕРЅРёС‚РѕСЂРѕРІ Рє РІРµСЂС…РЅРµРјСѓ СЂРµРіРёСЃС‚СЂСѓ РґР»СЏ СЃСЂР°РІРЅРµРЅРёСЏ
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
# РљР­РЁРР РћР’РђРќРќР«Р• РџР РћР’Р•Р РљР РЎРРњР’РћР›РћР’ РќРђ Р’РЎР•РҐ Р‘РР Р–РђРҐ
# ==========================================
CACHE_TTL = 86400  # 24 С‡Р°СЃР° (СЃРїРёСЃРєРё СЃРёРјРІРѕР»РѕРІ РјРµРЅСЏСЋС‚СЃСЏ СЂРµРґРєРѕ)

def _get_cached(key, fetch_func, ttl=CACHE_TTL):
    """РЈРЅРёРІРµСЂСЃР°Р»СЊРЅС‹Р№ С…РµР»РїРµСЂ: С‡РёС‚Р°РµС‚ РёР· РєСЌС€Р° РёР»Рё РІС‹Р·С‹РІР°РµС‚ fetch_func"""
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

# Р“Р»РѕР±Р°Р»СЊРЅС‹Р№ РєСЌС€ РјР°РїРїРёРЅРіР°: base_symbol -> ALPHA_{tokenId}USDT
_alpha_symbol_map = None

def _fetch_alpha_token_list():
    """РџРѕР»СѓС‡Р°РµС‚ СЃРїРёСЃРѕРє Alpha С‚РѕРєРµРЅРѕРІ: [{symbol: 'CT', alphaId: 'ALPHA_1228', ...}]"""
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
    """РЎС‚СЂРѕРёС‚ РјР°РїРїРёРЅРі base_symbol -> ALPHA_{id}USDT"""
    global _alpha_symbol_map
    tokens = _fetch_alpha_token_list()
    mapping = {}
    for token in tokens:
        alpha_id = token.get('alphaId')  # e.g., "ALPHA_1228"
        symbol = token.get('symbol', '').upper()
        if alpha_id and symbol:
            # alpha_id СѓР¶Рµ РІ С„РѕСЂРјР°С‚Рµ ALPHA_1228, РґРѕР±Р°РІР»СЏРµРј USDT РґР»СЏ fullDepth API
            mapping[symbol] = f"{alpha_id}USDT"
    _alpha_symbol_map = mapping
    return mapping

def get_alpha_symbol_map():
    """Р’РѕР·РІСЂР°С‰Р°РµС‚ РјР°РїРїРёРЅРі base_symbol -> ALPHA_{tokenId}USDT (РєСЌС€РёСЂРѕРІР°РЅРЅС‹Р№ 24С‡)"""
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
    """РџРѕР»СѓС‡Р°РµС‚ СЃРµС‚ СЃРёРјРІРѕР»РѕРІ Alpha РІ С„РѕСЂРјР°С‚Рµ ALPHA_{tokenId}USDT"""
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


# --- РћР±СЉРµРґРёРЅС‘РЅРЅС‹Р№ С‡РµРє ---
def check_symbol_all_exchanges(symbol):
    """Р’РѕР·РІСЂР°С‰Р°РµС‚ dict {exchange: {futures: bool, spot: bool}} РґР»СЏ СЃРёРјРІРѕР»Р°"""
    symbol = symbol.upper().strip()
    
    binance_fut, binance_spot = get_binance_symbols()
    bybit_fut, bybit_spot = get_bybit_symbols()
    okx_fut, okx_spot = get_okx_symbols()
    gate_fut, gate_spot = get_gate_symbols()
    mexc_fut, mexc_spot = get_mexc_symbols()
    bitget_fut, bitget_spot = get_bitget_symbols()
    alpha_fut, alpha_spot = get_alpha_symbols()
    
    # Alpha check С‡РµСЂРµР· РјР°РїРїРёРЅРі: base_symbol (РЅР°РїСЂРёРјРµСЂ BX) -> ALPHA_{tokenId}USDT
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
    """API: РїСЂРѕРІРµСЂРєР° СЃРёРјРІРѕР»Р° РЅР° Binance (РєСЌС€РёСЂРѕРІР°РЅРЅР°СЏ)"""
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
    """API: РїСЂРѕРІРµСЂРєР° СЃРёРјРІРѕР»Р° РЅР° РІСЃРµС… Р±РёСЂР¶Р°С… (РєСЌС€РёСЂРѕРІР°РЅРЅР°СЏ)"""
    symbol = symbol.upper().strip()
    result = check_symbol_all_exchanges(symbol)
    return JsonResponse(result)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_exchange_alpha_map(request):
    """API: РјР°РїРїРёРЅРі base_symbol -> ALPHA_{tokenId}USDT РґР»СЏ Recon/Scalp"""
    return JsonResponse({'map': get_alpha_symbol_map()})


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_densities_table(request):
    """API: С‚Р°Р±Р»РёС†Р° РїР»РѕС‚РЅРѕСЃС‚РµР№ РґР»СЏ РІСЃРµС… Р°РєС‚РёРІРЅС‹С… СЃРёРјРІРѕР»РѕРІ (РјР°СЃС‚РµСЂ-Р»РёСЃС‚)"""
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

    # РљСЌС€ РёС‚РѕРіРѕРІРѕРіРѕ РѕС‚РІРµС‚Р° (TTL 5 СЃРµРє)
    cache_key = f"densities:table:{market}:{min_volume}:{limit_per_symbol}"
    cached = cache.get(cache_key)
    if cached is not None:
        return JsonResponse(cached)

    # ==========================================
    # MERGED CACHE: С‡РёС‚Р°РµРј pre-aggregated РґР°РЅРЅС‹Рµ
    # ==========================================
    if ENABLE_MERGED_CACHE:
        merged_key = f'scalp:densities:merged:{market}'
        merged = cache.get(merged_key)
        if merged and isinstance(merged, dict):
            # РџСЂРѕРІРµСЂСЏРµРј СЃРІРµР¶РµСЃС‚СЊ (merged РЅРµ СЃС‚Р°СЂС€Рµ MERGED_CACHE_TTL - 5 СЃРµРє)
            merged_age = time.time() - merged.get('server_time', 0)
            if merged_age < (MERGED_CACHE_TTL - 5):
                # Р¤РёР»СЊС‚СЂСѓРµРј РїРѕ Р·Р°РїСЂРѕС€РµРЅРЅРѕРјСѓ min_volume
                merged_min_vol = merged.get('min_volume', MERGED_MIN_VOLUME)
                if min_volume >= merged_min_vol:
                    # merged СЃРѕРґРµСЂР¶РёС‚ РІСЃРµ densities РѕС‚СЃРѕСЂС‚РёСЂРѕРІР°РЅРЅС‹Рµ РїРѕ volume DESC
                    filtered = [d for d in merged['densities'] if d['volume'] >= min_volume]
                    
                    if limit_per_symbol is None:
                        result = list(filtered)
                        result.sort(key=lambda x: x['volume'], reverse=True)
                    else:
                        # РџСЂРёРјРµРЅСЏРµРј С‚Сѓ Р¶Рµ Р»РѕРіРёРєСѓ СЂР°СЃРїСЂРµРґРµР»РµРЅРёСЏ РїРѕ Р±РёСЂР¶Р°Рј
                        # Р‘РµСЂС‘Рј СЃ Р·Р°РїР°СЃРѕРј (limit_per_symbol * 5) РґР»СЏ РєРѕСЂСЂРµРєС‚РЅРѕРіРѕ СЂР°СЃРїСЂРµРґРµР»РµРЅРёСЏ
                        limited = filtered[:limit_per_symbol * 5]
                        
                        # Р“СЂСѓРїРїРёСЂСѓРµРј РїРѕ Р±РёСЂР¶Р°Рј Рё СЂР°СЃРїСЂРµРґРµР»СЏРµРј Р»РёРјРёС‚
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
                        
                        # РС‚РѕРіРѕРІР°СЏ СЃРѕСЂС‚РёСЂРѕРІРєР°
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
                # Р•СЃР»Рё Р·Р°РїСЂРѕС€РµРЅРЅС‹Р№ min_volume РЅРёР¶Рµ С‡РµРј РІ merged вЂ” С„РѕР»Р»Р±РµРє РЅР° РїРѕР»РЅСѓСЋ Р»РѕРіРёРєСѓ

    # Р‘РµСЂС‘Рј РјР°СЃС‚РµСЂ-Р»РёСЃС‚ РёР· Redis (РїСѓР±Р»РёРєСѓРµС‚СЃСЏ binance_monitor_async)
    master_key = f'scalp:master:{market}'
    symbols = cache.get(master_key) or []

    # Fallback: РµСЃР»Рё РјР°СЃС‚РµСЂ-Р»РёСЃС‚ РїСѓСЃС‚, РїСЂРѕР±СѓРµРј СЃРѕР±СЂР°С‚СЊ РёР· Р°РєС‚РёРІРЅС‹С… РєР»СЋС‡РµР№ scalp:*:market:*
    if not symbols:
        # Р­С‚Рѕ Р·Р°РїР°СЃРЅРѕР№ РІР°СЂРёР°РЅС‚, РЅРѕСЂРјР°Р»СЊРЅРѕ РЅРµ РґРѕР»Р¶РµРЅ СЃСЂР°Р±Р°С‚С‹РІР°С‚СЊ
        from . import binance_monitor_async as binance_monitor
        symbols = (binance_monitor.futures_symbols or []) if market == 'futures' else (binance_monitor.spot_symbols or [])

    # рџ”Ґ Р”РѕР±Р°РІР»СЏРµРј Alpha-СЃРёРјРІРѕР»С‹ РёР· alpha_map (РёСЃС‚РѕС‡РЅРёРє РёСЃС‚РёРЅС‹ РґР»СЏ Binance Alpha)
    # alpha_map: base_symbol (BTC) -> ALPHA_{tokenId}USDT
    # Р”Р»СЏ С‚Р°Р±Р»РёС†С‹ РїР»РѕС‚РЅРѕСЃС‚РµР№ РёСЃРїРѕР»СЊР·СѓРµРј РїРѕР»РЅС‹Рµ СЃРёРјРІРѕР»С‹ СЃ USDT (BTCUSDT)
    if market == 'spot':
        alpha_map = cache.get('exchange:alpha:map') or {}
        if alpha_map:
            alpha_symbols = [base.upper() + 'USDT' for base in alpha_map.keys()]
            symbols = list(set(symbols) | set(alpha_symbols))

    now = time.time()
    EXCHANGES = ['binance', 'bybit', 'okx', 'gate', 'mexc', 'bitget', 'binance_alpha']

    # Р‘РµР»С‹Р№ СЃРїРёСЃРѕРє (С‚СЏР¶РµР»РѕРІРµСЃС‹) вЂ” СЃС‚Р°Р±РёР»СЊРЅС‹Рµ РјРѕРЅРµС‚С‹ Binance
    try:
        from . import binance_monitor_async as _bm
        _stable = _bm.stable_futures_symbols if market == 'futures' else _bm.stable_spot_symbols
        stable_set = set(_stable or [])
    except Exception:
        stable_set = set()

    # рџ”Ґ BATCH READ: СЃРѕР±РёСЂР°РµРј РІСЃРµ РєР»СЋС‡Рё РґР»СЏ РѕРґРЅРѕРіРѕ cache.get_many() РІС‹Р·РѕРІР°
    # РІРјРµСЃС‚Рѕ 350+ РѕС‚РґРµР»СЊРЅС‹С… cache.get()
    all_keys = []
    key_to_exchange = {}  # key -> (symbol_upper, exchange)
    key_to_symbol_base = {}  # key -> cache_key_symbol (РґР»СЏ РЅРѕСЂРјР°Р»РёР·Р°С†РёРё)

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

    # РћРґРёРЅ batch-Р·Р°РїСЂРѕСЃ Рє Redis РІРјРµСЃС‚Рѕ СЃРѕС‚РµРЅ РѕС‚РґРµР»СЊРЅС‹С…
    all_cached_data = cache.get_many(all_keys)

    result = []

    # Р“СЂСѓРїРїРёСЂСѓРµРј РґР°РЅРЅС‹Рµ РїРѕ СЃРёРјРІРѕР»Р°Рј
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

    # РћР±СЂР°Р±Р°С‚С‹РІР°РµРј РєР°Р¶РґС‹Р№ СЃРёРјРІРѕР»
    for symbol_upper, exchange_densities in symbol_data_map.items():
        symbol_densities = []
        for exchange, densities in exchange_densities.items():
            symbol_densities.extend(densities)

        if limit_per_symbol is None:
            for d in symbol_densities:
                d['symbol'] = symbol_upper
            result.extend(symbol_densities)
            continue

        # Р›РёРјРёС‚ РґРµР»РёРј РїРѕСЂРѕРІРЅСѓ РјРµР¶РґСѓ Р±РёСЂР¶Р°РјРё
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

    # РС‚РѕРіРѕРІР°СЏ СЃРѕСЂС‚РёСЂРѕРІРєР°: РѕР±СЉС‘Рј DESC
    result.sort(key=lambda x: x['volume'], reverse=True)

    response_data = {
        'market': market,
        'server_time': now,
        'count': len(result),
        'symbols_count': len(symbols),
        'densities': result,
    }
    # РЎРѕС…СЂР°РЅСЏРµРј РІ РєСЌС€ РЅР° 2 СЃРµРєСѓРЅРґС‹
    cache.set(cache_key, response_data, 2)

    return JsonResponse(response_data)


@csrf_exempt
@login_required
@require_http_methods(["GET"])
def api_binance_master(request):
    """API: РјР°СЃС‚РµСЂ-Р»РёСЃС‚ Binance вЂ” РјРѕРЅРµС‚С‹, РєРѕС‚РѕСЂС‹Рµ СЃРµР№С‡Р°СЃ РјРѕРЅРёС‚РѕСЂСЏС‚СЃСЏ (С‚РѕР»СЊРєРѕ РґР»СЏ РїРµСЂСЃРѕРЅР°Р»Р°)"""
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

        # РЎРєРѕР»СЊРєРѕ РїР»РѕС‚РЅРѕСЃС‚РµР№ Сѓ РєР°Р¶РґРѕРіРѕ СЃРёРјРІРѕР»Р° РІ Redis РїСЂСЏРјРѕ СЃРµР№С‡Р°СЃ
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
    """РЎС‚Р°С‚РёСЃС‚РёРєР° РґР»СЏ Р°РґРјРёРЅР°: РІСЃРµРіРѕ РїРѕР»СЊР·РѕРІР°С‚РµР»РµР№ Рё РѕРЅР»Р°Р№РЅ (РёР· РєСЌС€Р°, Р±РµР· Р‘Р”)"""
    profile = getattr(request.user, 'profile', None)
    if not (request.user.is_staff or (profile and profile.can_view_stats)):
        return JsonResponse({'error': 'forbidden'}, status=403)

    # Р’СЃРµ Р·РЅР°С‡РµРЅРёСЏ РёР· РєСЌС€Р° вЂ” Р±РµР· РѕР±СЂР°С‰РµРЅРёР№ Рє PostgreSQL
    try:
        total = cache.get('admin_stats:total_users')
        if total is None:
            total = User.objects.count()
            cache.set('admin_stats:total_users', total, 300)

        now = time.time()
        online_dict = cache.get('online_users', {})
        # Р¤РёР»СЊС‚СЂСѓРµРј СѓСЃС‚Р°СЂРµРІС€РёРµ (СЃС‚Р°СЂС€Рµ 5 РјРёРЅСѓС‚)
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

