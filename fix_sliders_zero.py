content = open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', encoding='utf-8').read()

# Fix collectChartSettings impulse volume fallback
old1 = """            volume: (() => {
                if (window.appSettings && window.appSettings.alerts && window.appSettings.alerts.impulse && window.appSettings.alerts.impulse.volume !== undefined) {
                    return window.appSettings.alerts.impulse.volume;
                }
                const el = _el('alertBeepVolume'); return el ? parseFloat(el.value) || 0.5 : 0.5;
            })(),"""
new1 = """            volume: (() => {
                if (window.appSettings && window.appSettings.alerts && window.appSettings.alerts.impulse && window.appSettings.alerts.impulse.volume !== undefined) {
                    return window.appSettings.alerts.impulse.volume;
                }
                const el = _el('alertBeepVolume'); return el ? (parseFloat(el.value) || 0) : 0.5;
            })(),"""
if old1 in content:
    content = content.replace(old1, new1)
    print('Fixed impulse volume')

# Fix collectChartSettings hourly volume fallback
old2 = """            volume: (() => {
                if (window.appSettings && window.appSettings.alerts && window.appSettings.alerts.hourly && window.appSettings.alerts.hourly.volume !== undefined) {
                    return window.appSettings.alerts.hourly.volume;
                }
                const el = _el('hourSoundVolume'); return el ? parseFloat(el.value) || 0.5 : 0.5;
            })(),"""
new2 = """            volume: (() => {
                if (window.appSettings && window.appSettings.alerts && window.appSettings.alerts.hourly && window.appSettings.alerts.hourly.volume !== undefined) {
                    return window.appSettings.alerts.hourly.volume;
                }
                const el = _el('hourSoundVolume'); return el ? (parseFloat(el.value) || 0) : 0.5;
            })(),"""
if old2 in content:
    content = content.replace(old2, new2)
    print('Fixed hourly volume')

# Fix applySettingsToUI impulse volume display
old3 = "    const abv = _el('alertBeepVolume'); if (abv && s.alerts) abv.value = s.alerts.impulse.volume || 0.5;"
new3 = "    const abv = _el('alertBeepVolume'); if (abv && s.alerts && s.alerts.impulse && s.alerts.impulse.volume !== undefined) abv.value = s.alerts.impulse.volume;"
if old3 in content:
    content = content.replace(old3, new3)
    print('Fixed applySettingsToUI impulse')

# Fix applySettingsToUI hourly volume display
old4 = "    const hsv = _el('hourSoundVolume'); if (hsv && s.alerts) hsv.value = s.alerts.hourly.volume || 0.5;"
new4 = "    const hsv = _el('hourSoundVolume'); if (hsv && s.alerts && s.alerts.hourly && s.alerts.hourly.volume !== undefined) hsv.value = s.alerts.hourly.volume;"
if old4 in content:
    content = content.replace(old4, new4)
    print('Fixed applySettingsToUI hourly')

open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF