content = open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', encoding='utf-8').read()

# 1. Add densities to CHART_DEFAULT_SETTINGS (after presets)
old_defaults = "    presets: null,  // null = use DEFAULT_PRESETS\n};"
new_defaults = "    presets: null,  // null = use DEFAULT_PRESETS\n    densities: null,  // null = use defaults from densities.js\n};"
if old_defaults in content:
    content = content.replace(old_defaults, new_defaults)
    print('Added densities to CHART_DEFAULT_SETTINGS')

# 2. Add densities to collectChartSettings (before return s)
old_collect = "    // Presets\n    try {\n        const presets = getPresets();\n        if (presets && presets.length > 0) s.presets = presets;\n    } catch (e) { /* ignore */ }\n    return s;"
new_collect = """    // Presets
    try {
        const presets = getPresets();
        if (presets && presets.length > 0) s.presets = presets;
    } catch (e) { /* ignore */ }
    // Densities
    try {
        if (window.appSettings && window.appSettings.densities) {
            s.densities = window.appSettings.densities;
        }
    } catch (e) { /* ignore */ }
    return s;"""
if old_collect in content:
    content = content.replace(old_collect, new_collect)
    print('Added densities to collectChartSettings')

# 3. Add densities to applySettingsToUI (after presets block)
old_apply = """    // Presets
    if (s.presets) {
        try {
            savePresets(s.presets);
            if (typeof renderPresetButtons === 'function') renderPresetButtons();
            if (typeof renderPresetEditor === 'function') renderPresetEditor();
        } catch (e) { /* ignore */ }
    }"""
new_apply = """    // Presets
    if (s.presets) {
        try {
            savePresets(s.presets);
            if (typeof renderPresetButtons === 'function') renderPresetButtons();
            if (typeof renderPresetEditor === 'function') renderPresetEditor();
        } catch (e) { /* ignore */ }
    }
    // Densities
    if (s.densities) {
        try {
            if (window.appSettings) window.appSettings.densities = s.densities;
            if (typeof loadExchangeFilters === 'function') loadExchangeFilters();
        } catch (e) { /* ignore */ }
    }"""
if old_apply in content:
    content = content.replace(old_apply, new_apply)
    print('Added densities to applySettingsToUI')

open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF