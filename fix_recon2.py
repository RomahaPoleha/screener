content = open(r'C:\Python\screener\screener\screener\static\screener\js\recon.js', encoding='utf-8').read()
# Remove the localStorage reading block (lines 67-84)
old_block = """try {
    const savedRecon = JSON.parse(localStorage.getItem('reconMarkets') || 'null');
    if (savedRecon) for (const id of Object.keys(reconMarkets)) {
        if (savedRecon[id]) {
            reconMarkets[id].spot = !!savedRecon[id].spot;
            reconMarkets[id].futures = !!savedRecon[id].futures;
        }
    }
    const savedVol = JSON.parse(localStorage.getItem('reconMinVolumes') || 'null');
    if (savedVol) for (const id of Object.keys(reconMinVolumes)) {
        if (savedVol[id]) {
            if (Number(savedVol[id].spot) > 0) reconMinVolumes[id].spot = Number(savedVol[id].spot);
            if (Number(savedVol[id].futures) > 0) reconMinVolumes[id].futures = Number(savedVol[id].futures);
        }
    }
 } catch (e) {}"""
new_block = """// localStorage fallback removed - settings loaded from DB via init.js"""
content = content.replace(old_block, new_block)
open(r'C:\Python\screener\screener\screener\static\screener\js\recon.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF