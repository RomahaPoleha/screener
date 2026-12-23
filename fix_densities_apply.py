content = open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', encoding='utf-8').read()

# 1. handleMinVolChange: remove save + reload, just update state + render
old_minvol = """    state.exchangeMinVolumes[exchangeId][market] = numValue;
    const input = document.getElementById(`exMinVol-${exchangeId}-${market}`);
    if (input) input.value = numValue;
    saveExchangeFilters();
    loadDensitiesTable();
}"""
new_minvol = """    state.exchangeMinVolumes[exchangeId][market] = numValue;
    const input = document.getElementById(`exMinVol-${exchangeId}-${market}`);
    if (input) input.value = numValue;
    renderContent();
}"""
if old_minvol in content:
    content = content.replace(old_minvol, new_minvol)
    print('Fixed handleMinVolChange')

# 2. handleExchangeFilter: remove save, just update state + render
old_filter = """    state.exchangeFilters[exchangeId][market] = enabled;
    saveExchangeFilters();
    renderContent(); // Re-render with new filters
}"""
new_filter = """    state.exchangeFilters[exchangeId][market] = enabled;
    renderContent(); // Re-render with new filters
}"""
if old_filter in content:
    content = content.replace(old_filter, new_filter)
    print('Fixed handleExchangeFilter')

# 3. handleNatrSort: remove save, just update state + render
old_natr = """function handleNatrSort(enabled) {
    state.sortByNatr1m = enabled;
    saveExchangeFilters();
    renderContent();
}"""
new_natr = """function handleNatrSort(enabled) {
    state.sortByNatr1m = enabled;
    renderContent();
}"""
if old_natr in content:
    content = content.replace(old_natr, new_natr)
    print('Fixed handleNatrSort')

# 4. handleHideWhitelist: remove save, just update state + render
old_hide = """function handleHideWhitelist(enabled) {
    state.hideWhitelist = !!enabled;
    saveExchangeFilters();
    renderContent();"""
new_hide = """function handleHideWhitelist(enabled) {
    state.hideWhitelist = !!enabled;
    renderContent();"""
if old_hide in content:
    content = content.replace(old_hide, new_hide)
    print('Fixed handleHideWhitelist')

# 5. handleMaxPctFilter: remove save, just update state + render
old_pct = """    state.maxPctFilter = v;
    saveExchangeFilters();
    renderContent();"""
new_pct = """    state.maxPctFilter = v;
    renderContent();"""
if old_pct in content:
    content = content.replace(old_pct, new_pct)
    print('Fixed handleMaxPctFilter')

# 6. Add Apply button next to refresh button
old_btn = '                <button class="densities-refresh-btn" onclick="loadDensitiesTable()">Обновить</button>'
new_btn = '                <button class="densities-refresh-btn" onclick="loadDensitiesTable()">Обновить</button>\n                <button class="densities-refresh-btn" onclick="applyDensitiesSettings()" style="background:linear-gradient(135deg,#ff8c00,#ff6600);color:#000;font-weight:700;">Применить</button>'
if old_btn in content:
    content = content.replace(old_btn, new_btn)
    print('Added Apply button')

# 7. Add applyDensitiesSettings function before initApp
old_init = "// ==========================================\n// INITIALIZATION\n// =========================================="
new_init = """// ==========================================
// APPLY DENSITIES SETTINGS (save to DB + reload table)
// ==========================================
function applyDensitiesSettings() {
    saveExchangeFilters();
    loadDensitiesTable();
}

// ==========================================
// INITIALIZATION
// =========================================="""
if old_init in content:
    content = content.replace(old_init, new_init)
    print('Added applyDensitiesSettings function')

open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF