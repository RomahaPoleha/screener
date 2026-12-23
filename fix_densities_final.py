content = open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', encoding='utf-8').read()

# 1. Replace colored dot with favicon icon in exchange cards
old_dot = '''                            <div style="display:flex; align-items:center; gap:8px; font-size:13px; font-weight:700; color:#e2e8f0;">
                                <span style="color:${ex.color}; font-size:10px;">●</span> ${ex.label}
                            </div>'''
new_icon = '''                            <div style="display:flex; align-items:center; gap:8px; font-size:13px; font-weight:700; color:#e2e8f0;">
                                <img src="https://www.google.com/s2/favicons?domain=${ex.domain}&sz=32" onerror="this.style.display='none'" style="width:16px;height:16px;border-radius:2px;flex-shrink:0;">
                                ${ex.label}
                            </div>'''
if old_dot in content:
    content = content.replace(old_dot, new_icon)
    print('Replaced dot with favicon icon')

# 2. Simplify Apply button text and reduce neon
old_btn = '''                <button class="action-btn btn-apply-all" onclick="applyDensitiesSettings()" title="Сохраняет фильтры, настройки бирж и минимальные объёмы в БД, затем перезагружает таблицу" style="padding:10px 24px; border-radius:10px; font-size:13px; font-weight:700; cursor:pointer; border:none; background:linear-gradient(135deg,#10b981 0%,#059669 100%); color:white; box-shadow:0 4px 15px rgba(16,185,129,0.25); transition:all 0.2s; font-family:'Inter',sans-serif; display:flex; flex-direction:column; align-items:center; line-height:1.3;">
                    💾 Применить изменения
                    <span style="font-size:10px; font-weight:500; opacity:0.85; margin-top:2px;">Сохраняет все настройки выше</span>
                </button>'''
new_btn = '''                <button class="action-btn btn-apply-all" onclick="applyDensitiesSettings()" title="Сохраняет фильтры, настройки бирж и минимальные объёмы в БД, затем перезагружает таблицу" style="padding:8px 20px; border-radius:8px; font-size:13px; font-weight:700; cursor:pointer; border:none; background:linear-gradient(135deg,#ff8c00,#cc7000); color:#000; box-shadow:0 2px 8px rgba(255,140,0,0.2); transition:all 0.2s; font-family:'Inter',sans-serif;">
                    💾 Применить настройки
                </button>'''
if old_btn in content:
    content = content.replace(old_btn, new_btn)
    print('Simplified Apply button')

open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', 'w', encoding='utf-8').write(content)
print('Done')
PYEOF