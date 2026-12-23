content = open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', encoding='utf-8').read()

# Update loadExchangeFilters to read from window.appSettings.densities first
old_load = """function loadExchangeFilters() {
    try {
        const saved = localStorage.getItem('densitiesExchangeFilters');
        if (saved) {
            const parsed = JSON.parse(saved);
            state.exchangeFilters = parsed.filters || {};
            state.exchangeMinVolumes = parsed.minVolumes || {};
            state.sortByNatr1m = parsed.sortByNatr1m || false;
            state.maxPctFilter = (parsed.maxPctFilter !== undefined) ? parsed.maxPctFilter : 30;
            state.hideWhitelist = !!parsed.hideWhitelist;
            if (state.maxPctFilter < 0) state.maxPctFilter = 0;
            if (state.maxPctFilter > 30) state.maxPctFilter = 30;
        }
    } catch (e) {
        console.warn('Failed to load exchange filters:', e);
    }"""
new_load = """function loadExchangeFilters() {
    try {
        let parsed = null;
        if (window.appSettings && window.appSettings.densities) {
            parsed = window.appSettings.densities;
        } else {
            const saved = localStorage.getItem('densitiesExchangeFilters');
            if (saved) parsed = JSON.parse(saved);
        }
        if (parsed) {
            state.exchangeFilters = parsed.filters || {};
            state.exchangeMinVolumes = parsed.minVolumes || {};
            state.sortByNatr1m = parsed.sortByNatr1m || false;
            state.maxPctFilter = (parsed.maxPctFilter !== undefined) ? parsed.maxPctFilter : 30;
            state.hideWhitelist = !!parsed.hideWhitelist;
            if (state.maxPctFilter < 0) state.maxPctFilter = 0;
            if (state.maxPctFilter > 30) state.maxPctFilter = 30;
        }
    } catch (e) {
        console.warn('Failed to load exchange filters:', e);
    }"""
if old_load in content:
    content = content.replace(old_load, new_load)
    print('Updated loadExchangeFilters')

# Update saveExchangeFilters to also update window.appSettings and save to DB
old_save = """function saveExchangeFilters() {
    try {
        localStorage.setItem('densitiesExchangeFilters', JSON.stringify({
            filters: state.exchangeFilters,
            minVolumes: state.exchangeMinVolumes,
            sortByNatr1m: state.sortByNatr1m,
            maxPctFilter: state.maxPctFilter,
            hideWhitelist: state.hideWhitelist
        }));
    } catch (e) {
        console.warn('Failed to save exchange filters:', e);
    }
}"""
new_save = """function saveExchangeFilters() {
    try {
        const data = {
            filters: state.exchangeFilters,
            minVolumes: state.exchangeMinVolumes,
            sortByNatr1m: state.sortByNatr1m,
            maxPctFilter: state.maxPctFilter,
            hideWhitelist: state.hideWhitelist
        };
        localStorage.setItem('densitiesExchangeFilters', JSON.stringify(data));
        if (window.appSettings) {
            window.appSettings.densities = data;
            if (typeof window.saveChartSettings === 'function') {
                window.saveChartSettings();
            }
        }
    } catch (e) {
        console.warn('Failed to save exchange filters:', e);
    }
}"""
if old_save in content:
    content = content.replace(old_save, new_save)
    print('Updated saveExchangeFilters')

open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF