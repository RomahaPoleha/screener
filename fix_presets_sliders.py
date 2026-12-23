content = open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', encoding='utf-8').read()

# 1. Add presets to CHART_DEFAULT_SETTINGS
old_defaults = """    alerts: {
        impulse: {
            enabled: false,
            window: 60,
            threshold: 3,
            volume: 0.5,
        },
        hourly: {
            enabled: false,
            volume: 0.5,
        },
    }
};"""
new_defaults = """    alerts: {
        impulse: {
            enabled: false,
            window: 60,
            threshold: 3,
            volume: 0.5,
        },
        hourly: {
            enabled: false,
            volume: 0.5,
        },
    },
    presets: null,  // null = use DEFAULT_PRESETS
};"""
if old_defaults in content:
    content = content.replace(old_defaults, new_defaults)
    print('Added presets to CHART_DEFAULT_SETTINGS')

# 2. Add presets to collectChartSettings (after alerts section)
old_collect = """    s.alerts = {
        impulse: {
            enabled: getCheckbox('volumeAlertToggle'),
            window: (() => { const el = _el('priceImpulseWindow'); return el ? parseInt(el.value, 10) || 60 : 60; })(),
            threshold: (() => { const el = _el('priceImpulseThreshold'); return el ? parseFloat(el.value) || 3 : 3; })(),
            volume: (() => { const el = _el('alertBeepVolume'); return el ? parseFloat(el.value) || 0.5 : 0.5; })(),
        },
        hourly: {
            enabled: getCheckbox('soundToggleModal'),
            volume: (() => { const el = _el('hourSoundVolume'); return el ? parseFloat(el.value) || 0.5 : 0.5; })(),
        },
    };
    return s;"""
new_collect = """    s.alerts = {
        impulse: {
            enabled: getCheckbox('volumeAlertToggle'),
            window: (() => { const el = _el('priceImpulseWindow'); return el ? parseInt(el.value, 10) || 60 : 60; })(),
            threshold: (() => { const el = _el('priceImpulseThreshold'); return el ? parseFloat(el.value) || 3 : 3; })(),
            volume: (() => {
                if (window.appSettings && window.appSettings.alerts && window.appSettings.alerts.impulse && window.appSettings.alerts.impulse.volume !== undefined) {
                    return window.appSettings.alerts.impulse.volume;
                }
                const el = _el('alertBeepVolume'); return el ? parseFloat(el.value) || 0.5 : 0.5;
            })(),
        },
        hourly: {
            enabled: getCheckbox('soundToggleModal'),
            volume: (() => {
                if (window.appSettings && window.appSettings.alerts && window.appSettings.alerts.hourly && window.appSettings.alerts.hourly.volume !== undefined) {
                    return window.appSettings.alerts.hourly.volume;
                }
                const el = _el('hourSoundVolume'); return el ? parseFloat(el.value) || 0.5 : 0.5;
            })(),
        },
    };
    // Presets
    try {
        const presets = getPresets();
        if (presets && presets.length > 0) s.presets = presets;
    } catch (e) { /* ignore */ }
    return s;"""
if old_collect in content:
    content = content.replace(old_collect, new_collect)
    print('Added presets and slider fixes to collectChartSettings')

# 3. Add presets to applySettingsToUI
old_apply = """    // Alerts
    setChk('volumeAlertToggle', s.alerts && s.alerts.impulse && s.alerts.impulse.enabled !== false);
    const piw = _el('priceImpulseWindow'); if (piw && s.alerts) piw.value = s.alerts.impulse.window || 60;
    const pit = _el('priceImpulseThreshold'); if (pit && s.alerts) pit.value = s.alerts.impulse.threshold || 3;
    const abv = _el('alertBeepVolume'); if (abv && s.alerts) abv.value = s.alerts.impulse.volume || 0.5;
    setChk('soundToggleModal', s.alerts && s.alerts.hourly && s.alerts.hourly.enabled !== false);
    const hsv = _el('hourSoundVolume'); if (hsv && s.alerts) hsv.value = s.alerts.hourly.volume || 0.5;"""
new_apply = """    // Alerts
    setChk('volumeAlertToggle', s.alerts && s.alerts.impulse && s.alerts.impulse.enabled !== false);
    const piw = _el('priceImpulseWindow'); if (piw && s.alerts) piw.value = s.alerts.impulse.window || 60;
    const pit = _el('priceImpulseThreshold'); if (pit && s.alerts) pit.value = s.alerts.impulse.threshold || 3;
    const abv = _el('alertBeepVolume'); if (abv && s.alerts) abv.value = s.alerts.impulse.volume || 0.5;
    setChk('soundToggleModal', s.alerts && s.alerts.hourly && s.alerts.hourly.enabled !== false);
    const hsv = _el('hourSoundVolume'); if (hsv && s.alerts) hsv.value = s.alerts.hourly.volume || 0.5;
    // Presets
    if (s.presets) {
        try {
            savePresets(s.presets);
            if (typeof renderPresetButtons === 'function') renderPresetButtons();
            if (typeof renderPresetEditor === 'function') renderPresetEditor();
        } catch (e) { /* ignore */ }
    }"""
if old_apply in content:
    content = content.replace(old_apply, new_apply)
    print('Added presets to applySettingsToUI')

# 4. Update getPresets to read from window.appSettings
old_get = """function getPresets() {
    try {
        const raw = localStorage.getItem(PRESETS_KEY);
        if (raw) {
            const arr = JSON.parse(raw);
            if (Array.isArray(arr) && arr.length >= 4) return arr.slice(0, 4);
        }
    } catch (e) { /* ignore */ }
    return DEFAULT_PRESETS.slice();
}"""
new_get = """function getPresets() {
    try {
        if (window.appSettings && window.appSettings.presets && Array.isArray(window.appSettings.presets) && window.appSettings.presets.length >= 4) {
            return window.appSettings.presets.slice(0, 4);
        }
        const raw = localStorage.getItem(PRESETS_KEY);
        if (raw) {
            const arr = JSON.parse(raw);
            if (Array.isArray(arr) && arr.length >= 4) return arr.slice(0, 4);
        }
    } catch (e) { /* ignore */ }
    return DEFAULT_PRESETS.slice();
}"""
if old_get in content:
    content = content.replace(old_get, new_get)
    print('Updated getPresets to read from window.appSettings')

# 5. Update savePresets to update window.appSettings
old_save = """function savePresets(list) {
    try { localStorage.setItem(PRESETS_KEY, JSON.stringify(list)); } catch (e) { /* ignore */ }
}"""
new_save = """function savePresets(list) {
    try {
        localStorage.setItem(PRESETS_KEY, JSON.stringify(list));
        if (window.appSettings) window.appSettings.presets = list;
    } catch (e) { /* ignore */ }
}"""
if old_save in content:
    content = content.replace(old_save, new_save)
    print('Updated savePresets to update window.appSettings')

open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF