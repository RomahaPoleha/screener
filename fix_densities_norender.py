content = open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', encoding='utf-8').read()

# Remove renderContent() from handleMinVolChange
old_minvol = """    state.exchangeMinVolumes[exchangeId][market] = numValue;
    const input = document.getElementById(`exMinVol-${exchangeId}-${market}`);
    if (input) input.value = numValue;
    renderContent();
}"""
new_minvol = """    state.exchangeMinVolumes[exchangeId][market] = numValue;
    const input = document.getElementById(`exMinVol-${exchangeId}-${market}`);
    if (input) input.value = numValue;
}"""
if old_minvol in content:
    content = content.replace(old_minvol, new_minvol)
    print('Fixed handleMinVolChange')

# Remove renderContent() from handleExchangeFilter
old_filter = """    state.exchangeFilters[exchangeId][market] = enabled;
    renderContent(); // Re-render with new filters
}"""
new_filter = """    state.exchangeFilters[exchangeId][market] = enabled;
}"""
if old_filter in content:
    content = content.replace(old_filter, new_filter)
    print('Fixed handleExchangeFilter')

# Remove renderContent() from handleNatrSort
old_natr = """function handleNatrSort(enabled) {
    state.sortByNatr1m = enabled;
    renderContent();
}"""
new_natr = """function handleNatrSort(enabled) {
    state.sortByNatr1m = enabled;
}"""
if old_natr in content:
    content = content.replace(old_natr, new_natr)
    print('Fixed handleNatrSort')

# Remove renderContent() from handleHideWhitelist
old_hide = """function handleHideWhitelist(enabled) {
    state.hideWhitelist = !!enabled;
    renderContent();"""
new_hide = """function handleHideWhitelist(enabled) {
    state.hideWhitelist = !!enabled;"""
if old_hide in content:
    content = content.replace(old_hide, new_hide)
    print('Fixed handleHideWhitelist')

# Remove renderContent() from handleMaxPctFilter
old_pct = """    state.maxPctFilter = v;
    renderContent();"""
new_pct = """    state.maxPctFilter = v;"""
if old_pct in content:
    content = content.replace(old_pct, new_pct)
    print('Fixed handleMaxPctFilter')

open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF