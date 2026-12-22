content = open(r'C:\Python\screener\screener\screener\templates\screener\partials\_settings_modal.html', encoding='utf-8').read()

# Fix getNames to read from window.appSettings first
old_getnames = """    function getNames() {
        let n = {};
        try { n = JSON.parse(localStorage.getItem('colorGroupNames') || '{}'); } catch(e) { n = {}; }
        return n;
    }"""
new_getnames = """    function getNames() {
        let n = {};
        try {
            if (window.appSettings && window.appSettings.colorGroups) {
                n = window.appSettings.colorGroups;
            } else {
                n = JSON.parse(localStorage.getItem('colorGroupNames') || '{}');
            }
        } catch(e) { n = {}; }
        return n;
    }"""
content = content.replace(old_getnames, new_getnames)

# Fix renameColorGroup to also update window.appSettings
old_rename = """        localStorage.setItem('colorGroupNames', JSON.stringify(n));
        if (typeof colorGroupNames !== 'undefined') { colorGroupNames = n; }"""
new_rename = """        localStorage.setItem('colorGroupNames', JSON.stringify(n));
        if (window.appSettings) window.appSettings.colorGroups = n;
        if (typeof colorGroupNames !== 'undefined') { colorGroupNames = n; }"""
content = content.replace(old_rename, new_rename)

open(r'C:\Python\screener\screener\screener\templates\screener\partials\_settings_modal.html', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF