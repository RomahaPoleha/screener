content = open(r'C:\Python\screener\screener\screener\static\screener\js\recon.js', encoding='utf-8').read()
old = "    if (reconUpdateTimer) { clearInterval(reconUpdateTimer); reconUpdateTimer = null; }"
new = "    if (typeof reconUpdateTimer !== 'undefined' && reconUpdateTimer) { clearInterval(reconUpdateTimer); reconUpdateTimer = null; }"
if old in content:
    content = content.replace(old, new)
    open(r'C:\Python\screener\screener\screener\static\screener\js\recon.js', 'w', encoding='utf-8').write(content)
    print('Done')
else:
    print('Pattern not found')
PYEOF