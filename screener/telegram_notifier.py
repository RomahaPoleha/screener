"""
Telegram notifier — отправка импульсов в Telegram бота с поддержкой прокси.
Работает через Bot API (sendMessage). Для обхода блокировки в РФ можно задать
TELEGRAM_PROXY_URL (SOCKS5 или HTTP).

Env / Django settings:
  TELEGRAM_BOT_TOKEN   — токен бота (от @BotFather)
  TELEGRAM_CHAT_ID     — ID чата/канала для уведомлений
  TELEGRAM_PROXY_URL   — опционально: socks5://user:pass@host:port  или  http://host:port
  TELEGRAM_ENABLED     — 1/0 (по умолчанию 1 если заданы токен и чат)
  TELEGRAM_MIN_INTERVAL — минимальный интервал между повторными сообщениями (сек, default 60)
"""
import os
import time
import threading
import requests
from django.conf import settings


def _get_env(name, default=None):
    try:
        val = getattr(settings, name, None)
        if val is not None:
            return val
    except Exception:
        pass
    return os.getenv(name, default)


class TelegramNotifier:
    def __init__(self):
        self.token = _get_env('TELEGRAM_BOT_TOKEN')
        self.chat_id = _get_env('TELEGRAM_CHAT_ID')
        self.proxy_url = _get_env('TELEGRAM_PROXY_URL')
        enabled_raw = _get_env('TELEGRAM_ENABLED', '1')
        self.enabled = enabled_raw is True or (isinstance(enabled_raw, str) and enabled_raw == '1')
        self.min_interval = float(_get_env('TELEGRAM_MIN_INTERVAL', '60'))
        self.base_url = f'https://api.telegram.org/bot{self.token}/sendMessage' if self.token else None
        self._last_send = 0.0
        self._lock = threading.Lock()
        
        # Debug
        import logging
        log = logging.getLogger('impulse_monitor_v5')
        log.info(f"Notifier debug: enabled={self.enabled}, token_len={len(self.token) if self.token else 0}, chat_id={self.chat_id}, base_url={'set' if self.base_url else 'None'}")

    def is_configured(self):
        result = bool(self.enabled and self.token and self.chat_id and self.base_url)
        import logging
        log = logging.getLogger('impulse_monitor_v5')
        log.info(f"is_configured: {result} (enabled={self.enabled}, token={bool(self.token)}, chat_id={bool(self.chat_id)}, base_url={bool(self.base_url)})")
        return result

    def _get_proxies(self):
        if not self.proxy_url:
            return None
        return {'http': self.proxy_url, 'https': self.proxy_url}

    def send_message(self, text, parse_mode='HTML', force=False, reply_markup=None):
        if not self.is_configured():
            return False, 'not configured'

        with self._lock:
            now = time.time()
            if not force and (now - self._last_send) < self.min_interval:
                return False, 'rate limited'
            self._last_send = now

        try:
            payload = {
                'chat_id': self.chat_id,
                'text': text,
                'parse_mode': parse_mode,
                'disable_web_page_preview': True,
            }
            if reply_markup is not None:
                payload['reply_markup'] = reply_markup
            proxies = self._get_proxies()
            response = requests.post(
                self.base_url,
                json=payload,
                proxies=proxies,
                timeout=30,
            )
            if response.status_code == 200:
                return True, response.json()
            return False, f'HTTP {response.status_code}: {response.text[:200]}'
        except requests.RequestException as e:
            return False, str(e)


notifier = TelegramNotifier()
