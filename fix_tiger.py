content = open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', encoding='utf-8').read()
old = "            autoLinkGroups: [],"
new = "            autoLinkGroups: (typeof tigerGetAutoLinkGroups === 'function') ? tigerGetAutoLinkGroups() : [],"
if old in content:
    content = content.replace(old, new)
    open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', 'w', encoding='utf-8').write(content)
    print('Fixed autoLinkGroups')
else:
    print('Pattern not found')
PYEOF