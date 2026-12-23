content = open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', encoding='utf-8').read()

# Fix scalp minVolumeFutures to fallback to global scalpExchanges value
old_fv = "                minVolumeFutures: fIn ? Math.max(minF, parseInt(fIn.value) || minF) : minF,"
new_fv = "                minVolumeFutures: fIn ? Math.max(minF, parseInt(fIn.value) || (scalpExchanges[ex.id] && scalpExchanges[ex.id].minVolumeFutures) || minF) : ((scalpExchanges[ex.id] && scalpExchanges[ex.id].minVolumeFutures) || minF),"
if old_fv in content:
    content = content.replace(old_fv, new_fv)
    print('Fixed minVolumeFutures')
else:
    print('minVolumeFutures pattern not found')

# Fix scalp minVolumeSpot
old_sv = "                minVolumeSpot: sIn ? Math.max(minS, parseInt(sIn.value) || minS) : minS,"
new_sv = "                minVolumeSpot: sIn ? Math.max(minS, parseInt(sIn.value) || (scalpExchanges[ex.id] && scalpExchanges[ex.id].minVolumeSpot) || minS) : ((scalpExchanges[ex.id] && scalpExchanges[ex.id].minVolumeSpot) || minS),"
if old_sv in content:
    content = content.replace(old_sv, new_sv)
    print('Fixed minVolumeSpot')
else:
    print('minVolumeSpot pattern not found')

open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', 'w', encoding='utf-8').write(content)
PYEOF