content = open(r'C:\Python\screener\screener\screener\static\screener\js\init.js', encoding='utf-8').read()

# Fix alertBeepVolume to handle zero
old1 = "            alertBeepVolume = s.alerts && s.alerts.impulse && s.alerts.impulse.volume || 0.5;"
new1 = "            alertBeepVolume = (s.alerts && s.alerts.impulse && s.alerts.impulse.volume !== undefined) ? s.alerts.impulse.volume : 0.5;"
if old1 in content:
    content = content.replace(old1, new1)
    print('Fixed alertBeepVolume')

# Fix hourSoundVolume to handle zero
old2 = "            hourSoundVolume = s.alerts && s.alerts.hourly && s.alerts.hourly.volume || 1;"
new2 = "            hourSoundVolume = (s.alerts && s.alerts.hourly && s.alerts.hourly.volume !== undefined) ? s.alerts.hourly.volume : 1;"
if old2 in content:
    content = content.replace(old2, new2)
    print('Fixed hourSoundVolume')

open(r'C:\Python\screener\screener\screener\static\screener\js\init.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF