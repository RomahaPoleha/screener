content = open(r'C:\Python\screener\screener\screener\static\screener\js\scalp.js', encoding='utf-8').read()
# Find and remove the localStorage reading block
import re
# The block starts at "try {" after scalpExchanges definition and ends at the matching "}"
old_start = content.find('try {\nconst saved = JSON.parse(localStorage.getItem(\'scalpExchanges\')')
if old_start >= 0:
    # Find the end of this try-catch block
    end_marker = content.find('} catch', old_start)
    if end_marker >= 0:
        # Find the end of catch block
        catch_end = content.find('}', end_marker + 7)
        if catch_end >= 0:
            new_content = content[:old_start] + '// localStorage fallback removed - settings loaded from DB via init.js\n' + content[catch_end+1:]
            open(r'C:\Python\screener\screener\screener\static\screener\js\scalp.js', 'w', encoding='utf-8').write(new_content)
            print('Done. Removed localStorage reading from scalp.js')
        else:
            print('Could not find catch end')
    else:
        print('Could not find catch marker')
else:
    print('Could not find try block')
PYEOF