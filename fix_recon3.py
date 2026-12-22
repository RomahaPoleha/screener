content = open(r'C:\Python\screener\screener\screener\static\screener\js\recon.js', encoding='utf-8').read()

# Remove the misplaced block
old_block = """// Ensure reconMinVolumes has defaults for all exchanges
if (typeof RECON_EXCHANGES !== "undefined") {
    RECON_EXCHANGES.forEach(ex => {
        if (!reconMinVolumes[ex.id]) {
            const isAlpha = ex.id === "binance_alpha";
            reconMinVolumes[ex.id] = { spot: isAlpha ? 1000 : 10000, futures: isAlpha ? 0 : 50000 };
        }
    });
}
"""
content = content.replace(old_block, '')

# Find the end of RECON_EXCHANGES array declaration
marker = "    { id: 'binance_alpha', label: 'BI-A', color: '#8b5cf6', domain: 'binance.com' },\n];\n"
block_to_add = marker + """
// Ensure reconMinVolumes has defaults for all exchanges
RECON_EXCHANGES.forEach(ex => {
    if (!reconMinVolumes[ex.id]) {
        const isAlpha = ex.id === 'binance_alpha';
        reconMinVolumes[ex.id] = { spot: isAlpha ? 1000 : 10000, futures: isAlpha ? 0 : 50000 };
    }
});
"""
content = content.replace(marker, block_to_add, 1)

open(r'C:\Python\screener\screener\screener\static\screener\js\recon.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF