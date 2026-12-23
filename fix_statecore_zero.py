content = open(r'C:\Python\screener\screener\screener\static\screener\js\state_core.js', encoding='utf-8').read()

# Fix window.appSettings branch
old1 = "        alertBeepVolume = parseFloat(window.appSettings.alerts.impulse.volume) || 0.5;"
new1 = "        alertBeepVolume = (window.appSettings.alerts.impulse.volume !== undefined) ? parseFloat(window.appSettings.alerts.impulse.volume) : 0.5;"
if old1 in content:
    content = content.replace(old1, new1)
    print('Fixed window.appSettings branch')

# Fix localStorage branches
old2 = "        alertBeepVolume = parseFloat(localStorage.getItem('alertBeepVolume') || '0.5');"
new2 = "        const _abv = localStorage.getItem('alertBeepVolume'); alertBeepVolume = (_abv !== null) ? parseFloat(_abv) : 0.5;"
count = content.count(old2)
content = content.replace(old2, new2)
print(f'Fixed {count} localStorage branch(es)')

open(r'C:\Python\screener\screener\screener\static\screener\js\state_core.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF