content = open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', encoding='utf-8').read()

# Remove inline background and color from side filter buttons
old1 = 'style="flex:1; background:transparent; border:none; color:#888; font-size:11px; font-weight:700; padding:7px 0; border-radius:6px; cursor:pointer; transition:all 0.2s; font-family:\'JetBrains Mono\',monospace;"'
new1 = 'style="flex:1; font-size:11px; font-weight:700; padding:7px 0; border-radius:6px; cursor:pointer; transition:all 0.2s; font-family:\'JetBrains Mono\',monospace;"'
count = content.count(old1)
content = content.replace(old1, new1)
print(f'Replaced {count} occurrences')

open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF