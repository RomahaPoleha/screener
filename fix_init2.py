content = open(r'C:\Python\screener\screener\screener\static\screener\js\init.js', encoding='utf-8').read()
old = "            if (typeof window.applySettingsToUI === 'function') {\n                window.applySettingsToUI(window.appSettings || {});\n            }"
new = "            if (typeof window.applySettingsToUI === 'function') {\n                window.applySettingsToUI(window.appSettings || {});\n            }"
# No change needed - applySettingsToUI already handles presets
# Just verify the file is valid
print('init.js OK, lines:', len(content.split(chr(10))))
PYEOF