content = open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', encoding='utf-8').read()

old_block = """        <div class="filter-bar">
            <div style="display:flex; align-items:center; gap:8px; flex:1; min-width:200px;">
                <label style="font-size:10px; color:#94a3b8; font-family:'JetBrains Mono',monospace; margin-left:8px; margin-right:6px;">Поиск:</label>
                <input type="text" id="search-input" class="search-input" placeholder="BTC, ETH..." value="${state.searchQuery}">
                <label style="font-size:10px; color:#94a3b8; font-family:'JetBrains Mono',monospace; margin-left:8px; margin-right:6px;">Мин. возраст:</label>
                <input type="number" id="min-age-input" value="${state.minAgeFilter}" min="0" max="3600" step="1" onchange="handleMinAgeFilter(this.value)" style="width:70px; font-size:11px; font-family:'JetBrains Mono',monospace; background:rgba(30,41,59,0.3); border:1px solid var(--border-primary); color:var(--text-primary); padding:4px 8px; border-radius:4px;" placeholder="мин">
                <label style="font-size:10px; color:#94a3b8; font-family:'JetBrains Mono',monospace; margin-left:8px; margin-right:6px;">Макс. %:</label>
                <input type="number" id="max-pct-input" value="${state.maxPctFilter}" min="0" max="30" step="1" onchange="handleMaxPctFilter(this.value)" style="width:60px; font-size:11px; font-family:'JetBrains Mono',monospace; background:rgba(30,41,59,0.3); border:1px solid var(--border-primary); color:var(--text-primary); padding:4px 8px; border-radius:4px;" placeholder="%">
            </div>
            <div style="display:flex; align-items:center; gap:6px;">
                <label style="display:flex; align-items:center; gap:6px; cursor:pointer; font-size:10px; color:#94a3b8; font-family:'JetBrains Mono',monospace;">
                    <span>Фильтрация по Natr 1m</span>
                    <input type="checkbox" id="sortNatr1m" ${state.sortByNatr1m ? 'checked' : ''} onchange="handleNatrSort(this.checked)" style="accent-color:#8b5cf6;width:14px;height:14px;cursor:pointer;">
                </label>
                <label style="display:flex; align-items:center; gap:6px; cursor:pointer; font-size:10px; color:#94a3b8; font-family:'JetBrains Mono',monospace;">
                    <span>Скрыть тяжеловесов</span>
                    <input type="checkbox" id="hideWhitelist" ${state.hideWhitelist ? 'checked' : ''} onchange="handleHideWhitelist(this.checked)" style="accent-color:#ef4444;width:14px;height:14px;cursor:pointer;">
                </label>
                <button class="filter-btn ${state.sideFilter === 'all' ? 'active' : ''}" data-filter="all" onclick="handleSideFilter('all')">Все</button>
                <button class="filter-btn ${state.sideFilter === 'buy' ? 'active-buy' : ''}" data-filter="buy" onclick="handleSideFilter('buy')">BUY</button>
                <button class="filter-btn ${state.sideFilter === 'sell' ? 'active-sell' : ''}" data-filter="sell" onclick="handleSideFilter('sell')">SELL</button>
                <button class="densities-refresh-btn" onclick="loadDensitiesTable()">Обновить</button>
                <button class="densities-refresh-btn" onclick="applyDensitiesSettings()" style="background:linear-gradient(135deg,#ff8c00,#ff6600);color:#000;font-weight:700;">Применить</button>
            </div>
        </div>"""

new_block = """        <div class="filter-bar" style="display:flex; flex-direction:column; gap:10px; padding:12px 16px; background:rgba(13,17,23,0.6);">
            <!-- Группа 1: Фильтры -->
            <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap; padding-bottom:8px; border-bottom:1px solid rgba(71,85,105,0.3);">
                <span style="font-size:10px; color:#94a3b8; font-weight:700; text-transform:uppercase; letter-spacing:0.5px; min-width:70px;">Фильтры:</span>
                <label style="font-size:10px; color:#94a3b8; font-family:'JetBrains Mono',monospace;">Поиск:</label>
                <input type="text" id="search-input" class="search-input" placeholder="BTC, ETH..." value="${state.searchQuery}" style="width:120px;">
                <label style="font-size:10px; color:#94a3b8; font-family:'JetBrains Mono',monospace;" title="Минимальный возраст плотности в секундах">Мин. возраст:</label>
                <input type="number" id="min-age-input" value="${state.minAgeFilter}" min="0" max="3600" step="1" onchange="handleMinAgeFilter(this.value)" style="width:70px; font-size:11px; font-family:'JetBrains Mono',monospace; background:rgba(30,41,59,0.3); border:1px solid var(--border-primary); color:var(--text-primary); padding:4px 8px; border-radius:4px;" placeholder="сек">
                <label style="font-size:10px; color:#94a3b8; font-family:'JetBrains Mono',monospace;" title="Максимальное отклонение цены от плотности в %">Макс. %:</label>
                <input type="number" id="max-pct-input" value="${state.maxPctFilter}" min="0" max="30" step="1" onchange="handleMaxPctFilter(this.value)" style="width:60px; font-size:11px; font-family:'JetBrains Mono',monospace; background:rgba(30,41,59,0.3); border:1px solid var(--border-primary); color:var(--text-primary); padding:4px 8px; border-radius:4px;" placeholder="%">
                <label style="display:flex; align-items:center; gap:6px; cursor:pointer; font-size:10px; color:#94a3b8; font-family:'JetBrains Mono',monospace;" title="Сортировать по NATR 1m">
                    <input type="checkbox" id="sortNatr1m" ${state.sortByNatr1m ? 'checked' : ''} onchange="handleNatrSort(this.checked)" style="accent-color:#8b5cf6;width:14px;height:14px;cursor:pointer;">
                    <span>NATR sort</span>
                </label>
                <label style="display:flex; align-items:center; gap:6px; cursor:pointer; font-size:10px; color:#94a3b8; font-family:'JetBrains Mono',monospace;" title="Скрыть тяжеловесы (белый список Binance)">
                    <input type="checkbox" id="hideWhitelist" ${state.hideWhitelist ? 'checked' : ''} onchange="handleHideWhitelist(this.checked)" style="accent-color:#ef4444;width:14px;height:14px;cursor:pointer;">
                    <span>Скрыть тяжеловесов</span>
                </label>
            </div>
            <!-- Группа 2: Сторона + Действия -->
            <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
                <span style="font-size:10px; color:#94a3b8; font-weight:700; text-transform:uppercase; letter-spacing:0.5px; min-width:70px;">Сторона:</span>
                <button class="filter-btn ${state.sideFilter === 'all' ? 'active' : ''}" data-filter="all" onclick="handleSideFilter('all')">Все</button>
                <button class="filter-btn ${state.sideFilter === 'buy' ? 'active-buy' : ''}" data-filter="buy" onclick="handleSideFilter('buy')">BUY</button>
                <button class="filter-btn ${state.sideFilter === 'sell' ? 'active-sell' : ''}" data-filter="sell" onclick="handleSideFilter('sell')">SELL</button>
                <div style="margin-left:auto; display:flex; gap:6px;">
                    <button class="densities-refresh-btn" onclick="loadDensitiesTable()">Обновить</button>
                    <button class="densities-refresh-btn" onclick="applyDensitiesSettings()" style="background:linear-gradient(135deg,#ff8c00,#ff6600);color:#000;font-weight:700;padding:6px 16px;">Применить изменения</button>
                </div>
            </div>
        </div>"""

if old_block in content:
    content = content.replace(old_block, new_block)
    open(r'C:\Python\screener\screener\screener\static\screener\js\densities.js', 'w', encoding='utf-8').write(content)
    print('Done')
else:
    print('Block not found')
PYEOF