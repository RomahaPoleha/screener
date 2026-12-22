content = open(r'C:\Python\screener\screener\screener\static\screener\js\recon.js', encoding='utf-8').read()
lines = content.split('\n')
insert = [
    '',
    '// Ensure reconMinVolumes has defaults for all exchanges',
    'if (typeof RECON_EXCHANGES !== "undefined") {',
    '    RECON_EXCHANGES.forEach(ex => {',
    '        if (!reconMinVolumes[ex.id]) {',
    '            const isAlpha = ex.id === "binance_alpha";',
    '            reconMinVolumes[ex.id] = { spot: isAlpha ? 1000 : 10000, futures: isAlpha ? 0 : 50000 };',
    '        }',
    '    });',
    '}',
]
for i, line in enumerate(insert):
    lines.insert(84 + i, line)
new_content = '\n'.join(lines)
open(r'C:\Python\screener\screener\screener\static\screener\js\recon.js', 'w', encoding='utf-8').write(new_content)
print('Done. Total lines:', len(lines))
PYEOF