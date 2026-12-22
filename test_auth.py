import urllib.request, http.cookiejar, urllib.parse, re
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
resp = opener.open('http://127.0.0.1:8000/accounts/login/', timeout=5)
html = resp.read().decode()
csrf_match = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)
csrf = csrf_match.group(1) if csrf_match else ''
print('CSRF token:', csrf[:20])
data = urllib.parse.urlencode({'username': 'admin', 'password': 'admin123', 'csrfmiddlewaretoken': csrf}).encode()
req = urllib.request.Request('http://127.0.0.1:8000/accounts/login/', data=data, headers={'Referer': 'http://127.0.0.1:8000/accounts/login/'})
try:
    resp2 = opener.open(req, timeout=5)
    print('Login:', resp2.status, resp2.geturl())
except Exception as e:
    print('Login error:', e)
try:
    resp3 = opener.open('http://127.0.0.1:8000/api/chart-settings/', timeout=5)
    body = resp3.read().decode()
    print('Chart settings:', resp3.status, body[:100])
except Exception as e:
    print('Chart settings error:', e)
    if hasattr(e, 'read'):
        print('Error body:', e.read().decode()[:500])
PYEOF