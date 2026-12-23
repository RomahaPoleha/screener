content = open(r'C:\Python\screener\screener\screener\static\screener\js\state_core.js', encoding='utf-8').read()
old = "    alertBeepVolume = parseFloat(localStorage.getItem('alertBeepVolume') || '0.5');"
new = "    const _abv3 = localStorage.getItem('alertBeepVolume'); alertBeepVolume = (_abv3 !== null) ? parseFloat(_abv3) : 0.5;"
if old in content:
    content = content.replace(old, new)
    open(r'C:\Python\screener\screener\screener\static\screener\js\state_core.js', 'w', encoding='utf-8').write(content)
    print('Fixed')
else:
    print('Not found')
PYEOF