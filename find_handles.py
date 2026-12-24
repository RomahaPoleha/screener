content = open(r'C:\Python\screener\screener\screener\static\screener\js\drawings.js', encoding='utf-8').read()
lines = content.split('\n')
for i, l in enumerate(lines):
    if 'selectedDrawing' in l and 'type' in l and '===' in l:
        print(f'{i+1}: {l.strip()[:80]}')
PYEOF