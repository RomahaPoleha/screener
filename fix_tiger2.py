content = open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', encoding='utf-8').read()
lines = content.split('\n')
# Line 156 (1-indexed) = index 155
if 'autoLinkGroups: []' in lines[155]:
    lines[155] = "        autoLinkGroups: (typeof tigerGetAutoLinkGroups === 'function') ? tigerGetAutoLinkGroups() : [],"
    open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', 'w', encoding='utf-8').write('\n'.join(lines))
    print('Fixed line 156')
else:
    print('Line 156:', repr(lines[155]))
PYEOF