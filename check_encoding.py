import pathlib
for p in [
    'screener/templates/screener/partials/_top_bar.html',
    'screener/views.py',
    'screener/templates/screener/login.html',
]:
    b = pathlib.Path(p).read_bytes()
    try:
        t = b.decode('utf-8')
        print(p, 'OK UTF-8', len(t))
    except Exception as e:
        print(p, 'BAD', e)
