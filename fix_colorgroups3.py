content = open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', encoding='utf-8').read()
old = """    s.colorGroups = {};
    try {
        if (window.appSettings && window.appSettings.colorGroups) {
            s.colorGroups = window.appSettings.colorGroups;
        } else {
            const raw = localStorage.getItem('colorGroupNames');
            if (raw) s.colorGroups = JSON.parse(raw);
        }
    } catch (e) { /* ignore */ }"""
new = """    s.colorGroups = {};
    try {
        // Read from DOM inputs first (user may not have blurred)
        const caps = document.querySelectorAll('#colorGroupCapsContainer input[data-color]');
        if (caps.length > 0) {
            caps.forEach(inp => {
                const id = inp.getAttribute('data-color');
                const val = (inp.value || '').trim();
                if (val) s.colorGroups[id] = val;
            });
        }
        // Fallback to window.appSettings or localStorage
        if (Object.keys(s.colorGroups).length === 0) {
            if (window.appSettings && window.appSettings.colorGroups) {
                s.colorGroups = window.appSettings.colorGroups;
            } else {
                const raw = localStorage.getItem('colorGroupNames');
                if (raw) s.colorGroups = JSON.parse(raw);
            }
        }
        // Sync to localStorage and window.appSettings
        localStorage.setItem('colorGroupNames', JSON.stringify(s.colorGroups));
        if (window.appSettings) window.appSettings.colorGroups = s.colorGroups;
    } catch (e) { /* ignore */ }"""
if old in content:
    content = content.replace(old, new)
    open(r'C:\Python\screener\screener\screener\static\screener\js\chart-settings.js', 'w', encoding='utf-8').write(content)
    print('Fixed color groups in collectChartSettings')
else:
    print('Pattern not found')
PYEOF