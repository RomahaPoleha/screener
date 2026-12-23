content = open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', encoding='utf-8').read()

# Fix alpha
old_alpha = "            reconVolumes[ex.id] = { spot: fEl ? Math.max(1000, parseInt(fEl.value) || 1000) : 1000, futures: 0 };"
new_alpha = "            reconVolumes[ex.id] = { spot: fEl ? Math.max(1000, parseInt(fEl.value) || (reconMinVolumes[ex.id] && reconMinVolumes[ex.id].spot) || 1000) : ((reconMinVolumes[ex.id] && reconMinVolumes[ex.id].spot) || 1000), futures: 0 };"
if old_alpha in content:
    content = content.replace(old_alpha, new_alpha)
    print('Fixed alpha')
else:
    print('Alpha not found')

# Fix non-alpha
old_nonalpha = "                futures: fEl ? Math.max(50000, parseInt(fEl.value) || 50000) : 50000,\n                spot: sEl ? Math.max(10000, parseInt(sEl.value) || 10000) : 10000"
new_nonalpha = "                futures: fEl ? Math.max(50000, parseInt(fEl.value) || (reconMinVolumes[ex.id] && reconMinVolumes[ex.id].futures) || 50000) : ((reconMinVolumes[ex.id] && reconMinVolumes[ex.id].futures) || 50000),\n                spot: sEl ? Math.max(10000, parseInt(sEl.value) || (reconMinVolumes[ex.id] && reconMinVolumes[ex.id].spot) || 10000) : ((reconMinVolumes[ex.id] && reconMinVolumes[ex.id].spot) || 10000)"
if old_nonalpha in content:
    content = content.replace(old_nonalpha, new_nonalpha)
    print('Fixed non-alpha')
else:
    print('Non-alpha not found')

open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF