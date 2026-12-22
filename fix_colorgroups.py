content = open(r'C:\Python\screener\screener\screener\static\screener\js\settings.js', encoding='utf-8').read()
old = """    // Color groups from localStorage (still using localStorage for now)
    try {
        const raw = localStorage.getItem('colorGroupNames');
        if (raw) s.colorGroups = JSON.parse(raw);
    } catch (e) {}"""
new = """    // Color groups from window.appSettings (with localStorage fallback)
    try {
        if (window.appSettings && window.appSettings.colorGroups) {
            s.colorGroups = window.appSettings.colorGroups;
        } else {
            const raw = localStorage.getItem('colorGroupNames');
            if (raw) s.colorGroups = JSON.parse(raw);
        }
    } catch (e) {}"""
if old in content:
    content = content.replace(old, new)
    open(r'C:\Python\screener\screener\screener\static\screener\js\settings.js', 'w', encoding='utf-8').write(content)
    print('Fixed color groups')
else:
    print('Pattern not found')
PYEOF