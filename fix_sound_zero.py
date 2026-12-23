content = open(r'C:\Python\screener\screener\screener\static\screener\js\sound.js', encoding='utf-8').read()

# Fix hourSoundVolume in window.appSettings branch
old1 = "        hourSoundVolume = window.appSettings.alerts.hourly.volume || 1;"
new1 = "        hourSoundVolume = (window.appSettings.alerts.hourly.volume !== undefined) ? window.appSettings.alerts.hourly.volume : 1;"
if old1 in content:
    content = content.replace(old1, new1)
    print('Fixed window.appSettings branch')

# Fix hourSoundVolume in localStorage branch
old2 = "        hourSoundVolume = parseFloat(localStorage.getItem('hourSoundVolume') || '1');"
new2 = "        const _hsv = localStorage.getItem('hourSoundVolume'); hourSoundVolume = (_hsv !== null) ? parseFloat(_hsv) : 1;"
# Replace both occurrences
count = content.count(old2)
content = content.replace(old2, new2)
print(f'Fixed {count} localStorage branch(es)')

open(r'C:\Python\screener\screener\screener\static\screener\js\sound.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF