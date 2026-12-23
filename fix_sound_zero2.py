content = open(r'C:\Python\screener\screener\screener\static\screener\js\sound.js', encoding='utf-8').read()
old = "        hourSoundVolume = parseFloat(localStorage.getItem('hourSoundVolume') || '1');"
new = "        const _hsv2 = localStorage.getItem('hourSoundVolume'); hourSoundVolume = (_hsv2 !== null) ? parseFloat(_hsv2) : 1;"
if old in content:
    content = content.replace(old, new)
    open(r'C:\Python\screener\screener\screener\static\screener\js\sound.js', 'w', encoding='utf-8').write(content)
    print('Fixed')
else:
    print('Not found')
PYEOF