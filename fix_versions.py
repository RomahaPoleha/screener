import re
content = open(r'C:\Python\screener\screener\screener\templates\screener\base.html', encoding='utf-8').read()

# Find script tags without version number and add ?v=2
pattern = r"<script src=\"\{% static 'screener/js/([^']+\.js)' %\}\"></script>"
def replacer(m):
    filename = m.group(1)
    return f"<script src=\"{{% static 'screener/js/{filename}' %}}?v=2\"></script>"

new_content = re.sub(pattern, replacer, content)
open(r'C:\Python\screener\screener\screener\templates\screener\base.html', 'w', encoding='utf-8').write(new_content)
print('Done')
PYEOF