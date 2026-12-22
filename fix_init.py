content = open(r'C:\Python\screener\screener\screener\static\screener\js\init.js', encoding='utf-8').read()
lines = content.split('\n')
insert_lines = [
    "            // Обновляем видимость истории алертов после загрузки настроек",
    "            if (typeof updateAlertHistoryVisibility === 'function') updateAlertHistoryVisibility();",
]
# Insert after line 55 (index 54, 0-based)
for i, line in enumerate(insert_lines):
    lines.insert(55 + i, line)
new_content = '\n'.join(lines)
open(r'C:\Python\screener\screener\screener\static\screener\js\init.js', 'w', encoding='utf-8').write(new_content)
print('Done. Total lines:', len(lines))
PYEOF