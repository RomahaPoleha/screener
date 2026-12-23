content = open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', encoding='utf-8').read()
old1 = "                    futures: fEl ? Math.max(50000, parseInt(fEl.value) || 50000) : 50000,"
new1 = "                    futures: fEl ? Math.max(50000, parseInt(fEl.value) || (reconMinVolumes[ex.id] && reconMinVolumes[ex.id].futures) || 50000) : ((reconMinVolumes[ex.id] && reconMinVolumes[ex.id].futures) || 50000),"
if old1 in content:
    content = content.replace(old1, new1)
    print('Fixed futures')
else:
    print('Futures not found')

old2 = "                    spot: sEl ? Math.max(10000, parseInt(sEl.value) || 10000) : 10000"
new2 = "                    spot: sEl ? Math.max(10000, parseInt(sEl.value) || (reconMinVolumes[ex.id] && reconMinVolumes[ex.id].spot) || 10000) : ((reconMinVolumes[ex.id] && reconMinVolumes[ex.id].spot) || 10000)"
if old2 in content:
    content = content.replace(old2, new2)
    print('Fixed spot')
else:
    print('Spot not found')

open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF