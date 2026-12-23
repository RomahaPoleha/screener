// ==========================================
// densities.js — КАРТА ПЛОТНОСТЕЙ (полноэкранное окно, без мерцания)
// Загрузка и отображение плотностей из мастер-листа
// ==========================================

// Конфигурация бирж (совпадает с scalp.js)
const EXCHANGES_CONFIG = [
    { id: 'binance', name: 'Binance', label: 'BI', domain: 'binance.com', color: '#f59e0b', minVolFutures: 200000, minVolSpot: 100000 },
    { id: 'bybit', name: 'Bybit', label: 'BY', domain: 'bybit.com', color: '#f59e0b', minVolFutures: 200000, minVolSpot: 100000 },
    { id: 'okx', name: 'OKX', label: 'OKX', domain: 'okx.com', color: '#ffffff', minVolFutures: 200000, minVolSpot: 100000 },
    { id: 'gate', name: 'Gate.io', label: 'GT', domain: 'gate.io', color: '#f59e0b', minVolFutures: 200000, minVolSpot: 100000 },
    { id: 'mexc', name: 'MEXC', label: 'MEX', domain: 'mexc.com', color: '#f59e0b', minVolFutures: 200000, minVolSpot: 100000 },
    { id: 'bitget', name: 'Bitget', label: 'BGB', domain: 'bitget.com', color: '#f59e0b', minVolFutures: 200000, minVolSpot: 100000 },
    { id: 'binance_alpha', name: 'Binance Alpha', label: 'BI-A', domain: 'binance.com', color: '#ff8c00', minVolFutures: 200000, minVolSpot: 42000 },
];

let densitiesOverlay = null;
let densitiesOverlayBody = null;
let densitiesBtn = null;
let densitiesLimit = null;

const state = {
    densities: [],
    sortField: 'volume',
    sortDirection: 'desc',
    sideFilter: 'all',
    searchQuery: '',
    isLive: true,
    serverTime: Date.now(),
    intervals: [],
    rowMap: new Map(),
    currentPrices: {},
    // Exchange filters: { exchangeId: { futures: bool, spot: bool } }
    exchangeFilters: {},
    // Exchange min volumes: { exchangeId: { futures: number, spot: number } }
    exchangeMinVolumes: {},
    // Sort by NATR 1m
    sortByNatr1m: false,
    // Min age filter (seconds)
    minAgeFilter: 0,
    // Max price deviation filter (%)
    maxPctFilter: 30,
    // Hidden symbols
    hiddenSymbols: new Set(),
    // Скрыть тяжеловесы (белый список Binance)
    hideWhitelist: false,
    settingsCollapsed: false,
};

function initDensitiesElements() {
    densitiesBtn = document.getElementById('densitiesBtn');
}

// Load exchange filters from localStorage
function loadExchangeFilters() {
    try {
        let parsed = null;
        if (window.appSettings && window.appSettings.densities) {
            parsed = window.appSettings.densities;
        } else {
            const saved = localStorage.getItem('densitiesExchangeFilters');
            if (saved) parsed = JSON.parse(saved);
        }
        if (parsed) {
            state.exchangeFilters = parsed.filters || {};
            state.exchangeMinVolumes = parsed.minVolumes || {};
            state.sortByNatr1m = parsed.sortByNatr1m || false;
            state.maxPctFilter = (parsed.maxPctFilter !== undefined) ? parsed.maxPctFilter : 30;
            state.hideWhitelist = !!parsed.hideWhitelist;
            state.minAgeFilter = (parsed.minAgeFilter !== undefined) ? parsed.minAgeFilter : 0;
            state.sideFilter = parsed.sideFilter || 'all';
    try { state.settingsCollapsed = localStorage.getItem('densitiesSettingsCollapsed') === '1'; } catch (e) {}
            if (state.maxPctFilter < 0) state.maxPctFilter = 0;
            if (state.maxPctFilter > 30) state.maxPctFilter = 30;
        }
    } catch (e) {
        console.warn('Failed to load exchange filters:', e);
    }
    // Default: all enabled with configured min volumes
    EXCHANGES_CONFIG.forEach(ex => {
        if (!state.exchangeFilters[ex.id]) {
            state.exchangeFilters[ex.id] = { futures: true, spot: true };
        }
        if (!state.exchangeMinVolumes[ex.id]) {
            state.exchangeMinVolumes[ex.id] = { futures: ex.minVolFutures, spot: ex.minVolSpot };
        } else {
            // Поднимаем сохранённые значения до актуальных минимумов (единый источник — backend)
            const mv = state.exchangeMinVolumes[ex.id];
            mv.futures = Math.max(ex.minVolFutures, Number(mv.futures) || ex.minVolFutures);
            mv.spot = Math.max(ex.minVolSpot, Number(mv.spot) || ex.minVolSpot);
        }
    });
}

// Save exchange filters to localStorage
function saveExchangeFilters(immediate) {
    try {
        const data = {
            filters: state.exchangeFilters,
            minVolumes: state.exchangeMinVolumes,
            sortByNatr1m: state.sortByNatr1m,
            maxPctFilter: state.maxPctFilter,
            hideWhitelist: state.hideWhitelist,
            minAgeFilter: state.minAgeFilter,
            sideFilter: state.sideFilter
        };
        localStorage.setItem('densitiesExchangeFilters', JSON.stringify(data));
        if (window.appSettings) {
            window.appSettings.densities = data;
            if (typeof window.saveChartSettings === 'function') {
                window.saveChartSettings(immediate);
            }
        }
    } catch (e) {
        console.warn('Failed to save exchange filters:', e);
    }
}

// Render exchange toggles HTML
function renderExchangeToggles() {
    return EXCHANGES_CONFIG.map(ex => {
        const cfg = state.exchangeFilters[ex.id] || { futures: true, spot: true };
        const volCfg = state.exchangeMinVolumes[ex.id] || { futures: ex.minVolFutures, spot: ex.minVolSpot };
        const isAlpha = ex.id === 'binance_alpha';
        const futuresChecked = cfg.futures ? 'checked' : '';
        const spotChecked = cfg.spot ? 'checked' : '';
        const futuresDisabled = isAlpha ? 'disabled' : '';
        const futuresMinVol = volCfg.futures || ex.minVolFutures;
        const spotMinVol = volCfg.spot || ex.minVolSpot;
        
        return `
            <label class="exchange-toggle" title="${ex.name}">
                <img src="https://www.google.com/s2/favicons?domain=${ex.domain}&sz=16" onerror="this.style.display='none'" class="exchange-icon">
                <span class="exchange-label">${ex.label}</span>
                ${!isAlpha ? `
                <input type="checkbox" id="exFilter-${ex.id}-futures" ${futuresChecked} ${futuresDisabled} onchange="handleExchangeFilter('${ex.id}', 'futures', this.checked)">
                <span class="market-label futures">F</span>
                <input type="number" id="exMinVol-${ex.id}-futures" value="${futuresMinVol}" min="${ex.minVolFutures}" step="1000" onchange="handleMinVolChange('${ex.id}', 'futures', this.value)" ${futuresDisabled}>
                ` : ''}
                <input type="checkbox" id="exFilter-${ex.id}-spot" ${spotChecked} onchange="handleExchangeFilter('${ex.id}', 'spot', this.checked)">
                <span class="market-label spot">S</span>
                <input type="number" id="exMinVol-${ex.id}-spot" value="${spotMinVol}" min="${ex.minVolSpot}" step="1000" onchange="handleMinVolChange('${ex.id}', 'spot', this.value)">
            </label>
        `;
    }).join('');
}

// Handle min volume change
function handleMinVolChange(exchangeId, market, value) {
    const ex = EXCHANGES_CONFIG.find(e => e.id === exchangeId);
    const backendMin = ex ? (market === 'futures' ? ex.minVolFutures : ex.minVolSpot) : 1000;
    const numValue = Math.max(backendMin, parseInt(value) || backendMin);
    if (!state.exchangeMinVolumes[exchangeId]) {
        state.exchangeMinVolumes[exchangeId] = { futures: 0, spot: 0 };
    }
    state.exchangeMinVolumes[exchangeId][market] = numValue;
    const input = document.getElementById(`exMinVol-${exchangeId}-${market}`);
    if (input) input.value = numValue;
}

// Handle exchange filter change
function handleExchangeFilter(exchangeId, market, enabled) {
    if (!state.exchangeFilters[exchangeId]) {
        state.exchangeFilters[exchangeId] = { futures: true, spot: true };
    }
    state.exchangeFilters[exchangeId][market] = enabled;
}

// Get exchange domain for favicon
function getExchangeDomain(exchangeId) {
    const ex = EXCHANGES_CONFIG.find(e => e.id === exchangeId);
    return ex ? ex.domain : '';
}

function copySymbol(symbol) {
    // Добавляем суффикс USDT для полного торгового пары
    const fullSymbol = symbol + 'USDT';
    navigator.clipboard.writeText(fullSymbol).then(() => {
        // Visual feedback
        const toast = document.createElement('div');
        toast.textContent = `Скопировано: ${fullSymbol}`;
        toast.style.cssText = `
            position: fixed;
            bottom: 24px;
            left: 50%;
            transform: translateX(-50%);
            background: var(--accent);
            color: var(--bg);
            padding: 10px 20px;
            border-radius: 8px;
            font-family: 'JetBrains Mono', monospace;
            font-size: 13px;
            font-weight: 600;
            z-index: 2000;
            box-shadow: 0 4px 20px rgba(0,0,0,0.4);
            animation: fadeInUp 0.3s ease-out;
        `;
        document.body.appendChild(toast);
        setTimeout(() => {
            toast.style.animation = 'fadeInUp 0.3s ease-out reverse';
            setTimeout(() => toast.remove(), 300);
        }, 1500);
    }).catch(err => {
        console.error('Failed to copy:', err);
    });
}

function createFullscreenOverlay() {
    const existing = document.getElementById('densitiesFullscreenOverlay');
    if (existing) {
        densitiesOverlay = existing;
        densitiesOverlayBody = document.getElementById('densitiesFullscreenBody');
        return;
    }

    const overlay = document.createElement('div');
    overlay.id = 'densitiesFullscreenOverlay';
    overlay.className = 'densities-fullscreen-overlay';
    overlay.innerHTML = `
        <div class="densities-fullscreen-header">
            <button class="densities-close-btn" onclick="closeDensitiesOverlay()">✕ Закрыть</button>
        </div>
        <div class="densities-fullscreen-body" id="densitiesFullscreenBody"></div>
    `;
    document.body.appendChild(overlay);
    densitiesOverlay = overlay;
    densitiesOverlayBody = document.getElementById('densitiesFullscreenBody');

    // Delegated search input listener — added once, lives for overlay lifetime
    densitiesOverlayBody.addEventListener('input', (e) => {
        if (e.target && e.target.id === 'search-input') {
            handleSearch(e.target.value);
        }
    });
}

function toggleDensitiesOverlay() {
    if (!densitiesOverlay || !densitiesOverlay.classList.contains('active')) {
        openDensitiesOverlay();
    } else {
        closeDensitiesOverlay();
    }
    if (densitiesBtn) {
        densitiesBtn.classList.toggle('active', densitiesOverlay.classList.contains('active'));
    }
}

function openDensitiesOverlay() {
    createFullscreenOverlay();
    densitiesOverlay.classList.add('active');
    document.body.style.overflow = 'hidden';
    loadExchangeFilters(); // Load saved filters
    renderShell();
    loadDensitiesTable();
}

function closeDensitiesOverlay() {
    if (densitiesOverlay) {
        densitiesOverlay.classList.remove('active');
        document.body.style.overflow = '';
    }
    if (densitiesBtn) {
        densitiesBtn.classList.remove('active');
    }
}

// ==========================================
// UTILITY FUNCTIONS
// ==========================================
function fmtVolume(vol) {
    if (vol >= 1e9) return (vol / 1e9).toFixed(2) + 'B';
    if (vol >= 1e6) return (vol / 1e6).toFixed(2) + 'M';
    if (vol >= 1e3) return (vol / 1e3).toFixed(1) + 'K';
    return vol.toFixed(0);
}

function fmtAge(seconds) {
    if (seconds < 60) return `${Math.floor(seconds)}s`;
    if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
    return `${Math.floor(seconds / 3600)}h`;
}

function getExchangeShort(exchange) {
    const map = {
        'BINANCE': 'BIN', 'BYBIT': 'BYB', 'OKX': 'OKX',
        'BITFINEX': 'BIT', 'HTX': 'HTX', 'KUCOIN': 'KCN',
        'binance': 'BIN', 'bybit': 'BYB', 'okx': 'OKX',
        'gate': 'GT', 'mexc': 'MEX', 'bitget': 'BGB',
        'binance_alpha': 'BI-A'
    };
    return map[exchange] || exchange.substring(0, 3).toUpperCase();
}

function getVolumeTier(volume) {
    if (volume >= 2000000) return 'high';
    if (volume >= 500000) return 'medium';
    return 'low';
}

// ==========================================
// SHELL (статическая оболочка — заголовок + фильтры)
// ==========================================
function renderShell() {
    if (!densitiesOverlayBody) return;

    const uniqueSymbols = new Set(state.densities.map(d => d.symbol)).size;

    densitiesOverlayBody.innerHTML = `
        <div class="dashboard-header" style="display:flex; justify-content:space-between; align-items:center; padding:16px 20px; border-bottom:1px solid rgba(51,65,85,0.5);">
            <div class="header-title" style="display:flex; align-items:center; gap:10px; font-size:16px; font-weight:700; letter-spacing:-0.02em;">
                <span style="font-size:18px;">🗺️</span>
                <span>Карта плотностей</span>
            </div>
            <div class="header-actions" style="display:flex; gap:8px;">
                <button class="header-btn" onclick="openHiddenCoinsModal()" style="padding:6px 12px; border-radius:8px; border:1px solid rgba(255,140,0,0.15); background:transparent; color:#888; cursor:pointer; font-size:12px; font-weight:600; transition:all 0.2s; font-family:'Inter',sans-serif;">👁 Скрытые (${state.hiddenSymbols.size})</button>
                <button class="header-btn" onclick="toggleSettingsPanel()" style="padding:6px 12px; border-radius:8px; border:1px solid rgba(255,140,0,0.15); background:transparent; color:#888; cursor:pointer; font-size:12px; font-weight:600; transition:all 0.2s; font-family:'Inter',sans-serif;">${state.settingsCollapsed ? '⚙️ Показать' : '⚙️ Скрыть'}</button>
            </div>
        </div>

        <div id="densitiesSettingsPanel" style="display:${state.settingsCollapsed ? 'none' : 'block'};">
        <div class="settings-panel" style="padding:16px 20px; display:flex; flex-direction:column; gap:16px; background:rgba(7,7,10,0.9);">
            <!-- Секция 1: Быстрые фильтры -->
            <div class="settings-section" style="display:flex; flex-direction:column; gap:10px;">
                <div class="section-title" style="font-size:11px; font-weight:700; color:#888; text-transform:uppercase; letter-spacing:0.08em; border-bottom:1px solid rgba(71,85,105,0.4); padding-bottom:6px;">🔍 Быстрые фильтры</div>
                <div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:12px;">
                    <div class="input-group" style="display:flex; flex-direction:column; gap:4px;">
                        <label style="font-size:11px; color:#cbd5e1; font-family:'JetBrains Mono',monospace; font-weight:500;">Поиск тикера</label>
                        <input type="text" id="search-input" class="search-input styled-input" placeholder="BTC, ETH..." value="${state.searchQuery}" style="background:rgba(20,20,25,0.75); border:1px solid rgba(255,140,0,0.15); color:#fff; padding:8px 10px; border-radius:8px; font-size:12px; font-family:'JetBrains Mono',monospace;">
                    </div>
                    <div class="input-group" style="display:flex; flex-direction:column; gap:4px;">
                        <label style="font-size:11px; color:#cbd5e1; font-family:'JetBrains Mono',monospace; font-weight:500;" title="Минимальный возраст плотности в секундах">Мин. возраст (сек)</label>
                        <input type="number" id="min-age-input" value="${state.minAgeFilter}" min="0" max="3600" step="1" onchange="handleMinAgeFilter(this.value)" class="styled-input" style="background:rgba(20,20,25,0.75); border:1px solid rgba(255,140,0,0.15); color:#fff; padding:8px 10px; border-radius:8px; font-size:12px; font-family:'JetBrains Mono',monospace;" placeholder="сек">
                    </div>
                    <div class="input-group" style="display:flex; flex-direction:column; gap:4px;">
                        <label style="font-size:11px; color:#cbd5e1; font-family:'JetBrains Mono',monospace; font-weight:500;" title="Максимальное отклонение цены от плотности в %">Макс. отклонение (%)</label>
                        <input type="number" id="max-pct-input" value="${state.maxPctFilter}" min="0" max="30" step="1" onchange="handleMaxPctFilter(this.value)" class="styled-input" style="background:rgba(20,20,25,0.75); border:1px solid rgba(255,140,0,0.15); color:#fff; padding:8px 10px; border-radius:8px; font-size:12px; font-family:'JetBrains Mono',monospace;" placeholder="%">
                    </div>
                    <div class="input-group" style="display:flex; flex-direction:column; gap:4px;">
                        <label style="font-size:11px; color:#cbd5e1; font-family:'JetBrains Mono',monospace; font-weight:500;">Сторона сделки</label>
                        <div class="toggle-group" style="display:flex; gap:4px; background:rgba(20,20,25,0.75); padding:4px; border-radius:8px; border:1px solid rgba(255,140,0,0.15);">
                            <button class="filter-btn ${state.sideFilter === 'all' ? 'active' : ''}" data-filter="all" onclick="handleSideFilter('all')" style="flex:1; font-size:11px; font-weight:700; padding:7px 0; border-radius:6px; cursor:pointer; transition:all 0.2s; font-family:'JetBrains Mono',monospace;">Все</button>
                            <button class="filter-btn ${state.sideFilter === 'buy' ? 'active-buy' : ''}" data-filter="buy" onclick="handleSideFilter('buy')" style="flex:1; font-size:11px; font-weight:700; padding:7px 0; border-radius:6px; cursor:pointer; transition:all 0.2s; font-family:'JetBrains Mono',monospace;">BUY</button>
                            <button class="filter-btn ${state.sideFilter === 'sell' ? 'active-sell' : ''}" data-filter="sell" onclick="handleSideFilter('sell')" style="flex:1; font-size:11px; font-weight:700; padding:7px 0; border-radius:6px; cursor:pointer; transition:all 0.2s; font-family:'JetBrains Mono',monospace;">SELL</button>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Секция 2: Продвинутые -->
            <div class="settings-section" style="display:flex; flex-direction:column; gap:10px;">
                <div class="section-title" style="font-size:11px; font-weight:700; color:#888; text-transform:uppercase; letter-spacing:0.08em; border-bottom:1px solid rgba(71,85,105,0.4); padding-bottom:6px;">⚙️ Продвинутые</div>
                <div style="display:flex; gap:20px; flex-wrap:wrap;">
                    <label style="display:flex; align-items:center; gap:8px; font-size:12px; color:#cbd5e1; cursor:pointer; font-family:'JetBrains Mono',monospace;">
                        <input type="checkbox" ${state.sortByNatr1m ? 'checked' : ''} onchange="handleNatrSort(this.checked)" style="accent-color:var(--accent); width:15px; height:15px; cursor:pointer;">
                        <span>📊 Сортировка по NATR 1m</span>
                    </label>
                    <label style="display:flex; align-items:center; gap:8px; font-size:12px; color:#cbd5e1; cursor:pointer; font-family:'JetBrains Mono',monospace;">
                        <input type="checkbox" ${state.hideWhitelist ? 'checked' : ''} onchange="handleHideWhitelist(this.checked)" style="accent-color:#ef4444; width:15px; height:15px; cursor:pointer;">
                        <span>🐋 Скрыть тяжеловесов</span>
                    </label>
                </div>
            </div>

            <!-- Секция 3: Биржи -->
            <div class="settings-section" style="display:flex; flex-direction:column; gap:10px;">
                <div class="section-title" style="font-size:11px; font-weight:700; color:#888; text-transform:uppercase; letter-spacing:0.08em; border-bottom:1px solid rgba(71,85,105,0.4); padding-bottom:6px;">🏢 Биржи (мин. объём)</div>
                <div style="display:grid; grid-template-columns:repeat(auto-fill,minmax(160px,1fr)); gap:10px;">
                    ${EXCHANGES_CONFIG.map(ex => {
                        const volCfg = state.exchangeMinVolumes[ex.id] || { futures: ex.minVolFutures, spot: ex.minVolSpot };
                        const futuresChecked = state.exchangeFilters[ex.id]?.futures !== false;
                        const spotChecked = state.exchangeFilters[ex.id]?.spot !== false;
                        const futuresDisabled = ex.id === 'binance_alpha';
                        return `
                        <div style="background:rgba(20,20,25,0.75); border:1px solid rgba(255,140,0,0.15); border-radius:10px; padding:10px; display:flex; flex-direction:column; gap:8px; transition:border-color 0.2s;">
                            <div style="display:flex; align-items:center; gap:8px; font-size:13px; font-weight:700; color:#e2e8f0;">
                                <img src="https://www.google.com/s2/favicons?domain=${ex.domain}&sz=32" onerror="this.style.display='none'" style="width:16px;height:16px;border-radius:2px;flex-shrink:0;">
                                ${ex.label}
                            </div>
                            <div style="display:flex; align-items:center; justify-content:space-between; gap:6px;">
                                <label style="font-size:11px; color:#94a3b8; display:flex; align-items:center; gap:5px; cursor:pointer; font-family:'JetBrains Mono',monospace; font-weight:600;">
                                    <input type="checkbox" ${futuresChecked ? 'checked' : ''} ${futuresDisabled ? 'disabled' : ''} onchange="handleExchangeFilter('${ex.id}', 'futures', this.checked)" style="accent-color:#ff8c00; cursor:pointer; ${futuresDisabled ? 'opacity:0.3;' : ''}">
                                    F
                                </label>
                                ${futuresDisabled ? '<span style="font-size:10px; color:#64748b; font-style:italic;">откл.</span>' : `<input type="number" value="${volCfg.futures || ex.minVolFutures}" min="${ex.minVolFutures}" step="1000" onchange="handleMinVolChange('${ex.id}', 'futures', this.value)" style="width:75px; background:rgba(7,7,10,0.8); border:1px solid #475569; color:#e2e8f0; font-size:11px; padding:5px 6px; border-radius:6px; font-family:'JetBrains Mono',monospace; text-align:right;">`}
                            </div>
                            <div style="display:flex; align-items:center; justify-content:space-between; gap:6px;">
                                <label style="font-size:11px; color:#94a3b8; display:flex; align-items:center; gap:5px; cursor:pointer; font-family:'JetBrains Mono',monospace; font-weight:600;">
                                    <input type="checkbox" ${spotChecked ? 'checked' : ''} onchange="handleExchangeFilter('${ex.id}', 'spot', this.checked)" style="accent-color:#ff8c00; cursor:pointer;">
                                    S
                                </label>
                                <input type="number" value="${volCfg.spot || ex.minVolSpot}" min="${ex.minVolSpot}" step="1000" onchange="handleMinVolChange('${ex.id}', 'spot', this.value)" style="width:75px; background:rgba(7,7,10,0.8); border:1px solid #475569; color:#e2e8f0; font-size:11px; padding:5px 6px; border-radius:6px; font-family:'JetBrains Mono',monospace; text-align:right;">
                            </div>
                        </div>`;
                    }).join('')}
                </div>
            </div>

            <!-- Секция 4: Действия -->
            <div class="settings-actions" style="display:flex; justify-content:flex-end; align-items:center; gap:16px; padding-top:16px; border-top:1px solid rgba(71,85,105,0.4); margin-top:4px;">
                <button class="action-btn btn-refresh" onclick="loadDensitiesTable()" title="Обновляет данные с сервера" style="padding:10px 20px; border-radius:10px; font-size:12px; font-weight:600; cursor:pointer; border:1px solid #475569; background:rgba(255,140,0,0.1); color:#cbd5e1; transition:all 0.2s; font-family:'Inter',sans-serif;">🔄 Обновить данные</button>
                <button class="action-btn btn-apply-all" onclick="applyDensitiesSettings()" title="Сохраняет фильтры, настройки бирж и минимальные объёмы в БД, затем перезагружает таблицу" style="padding:8px 20px; border-radius:8px; font-size:13px; font-weight:700; cursor:pointer; border:none; background:linear-gradient(135deg,#ff8c00,#cc7000); color:#000; box-shadow:0 2px 8px rgba(255,140,0,0.2); transition:all 0.2s; font-family:'Inter',sans-serif;">
                    💾 Применить настройки
                </button>
                </button>
            </div>
        </div>
        </div>
        <div id="densities-grid" class="densities-grid"></div>
        <div id="stats-container"></div>
    `;

    // Bind controls from overlay body (scoped, not document-wide)
    densitiesLimit = densitiesOverlayBody.querySelector('#densitiesLimit');
}

// ==========================================
// CONTENT (динамическое содержимое — сетка + статистика)
// ==========================================
function renderGroupCard(group, index) {
    // Local max volume within this group for proportional bars
    const localMaxVolume = Math.max(...group.densities.map(d => d.volume), 1);

    const rows = group.densities.map((d, rowIdx) => {
        const volumePercent = localMaxVolume > 0
            ? Math.max(12, Math.min(100, (d.volume / localMaxVolume) * 100))
            : 12;
        const sideColor = d.side === 'buy' ? '#ff8c00' : '#f59e0b';
        const tier = getVolumeTier(d.volume);
        const isWhale = tier === 'high';

        // % отклонение цены плотности от текущей рыночной цены
        const currentPrice = state.currentPrices[d.symbol] || 0;
        let pctHtml = '';
        if (currentPrice > 0) {
            const pct = ((d.price - currentPrice) / currentPrice) * 100;
            const absPct = Math.abs(pct).toFixed(2);
            const sign = pct >= 0 ? '+' : '−';
            pctHtml = `<span class="row-pct" style="color:${sideColor};" title="От текущей цены $${currentPrice.toLocaleString()}">${sign}${absPct}%</span>`;
        }

        const exDomain = getExchangeDomain(d.exchange);

        return `
            <div class="group-density-row ${d.side}-row ${isWhale ? 'whale-row' : ''}"
                 data-id="${d.id}"
                 data-age="${d.age_seconds}"
                 data-volume="${d.volume}"
                 data-local-max="${localMaxVolume}"
                 style="animation-delay: ${index * 40 + rowIdx * 20}ms">
                ${exDomain ? `<img src="https://www.google.com/s2/favicons?domain=${exDomain}&sz=16" onerror="this.style.display='none'" style="width:14px;height:14px;border-radius:3px;margin-right:6px;flex-shrink:0;">` : ''}
                <div class="row-volume">$${fmtVolume(d.volume)}</div>
                <div class="row-bar-container">
                    <div class="row-bar-fill" style="width: ${volumePercent}%; background: linear-gradient(90deg, ${sideColor} 0%, ${sideColor}bb 60%, ${sideColor}33 100%);"></div>
                </div>
                <div class="row-meta">
                     <span class="row-price">$${d.price.toLocaleString()}</span>
                    ${pctHtml}
                    <span class="row-age">${fmtAge(d.age_seconds)}</span>
                </div>
            </div>
        `;
    }).join('');

    return `
        <div class="group-card animate-fade-in" style="animation-delay: ${index * 50}ms">
            <div class="group-card-header">
                <div class="group-symbol-row">
                    <span class="group-symbol" onclick="copySymbol('${group.symbol}')" title="Клик для копирования">${group.symbol}</span>
                    <span class="group-market-badge">${group.market === 'futures' ? 'F' : 'S'}</span>
                    <button class="group-hide-btn" onclick="hideSymbol('${group.symbol}')" title="Скрыть монету" style="background:none;border:none;cursor:pointer;font-size:16px;padding:2px 6px;line-height:1;color:#888;transition:color 0.2s;" onmouseover="this.style.color='#ff4444'" onmouseout="this.style.color='#888'">👁</button>
                </div>
                <div class="group-total-volume">$${fmtVolume(group.totalVolume)}</div>
            </div>
            <div class="group-densities">
                ${rows}
            </div>
        </div>
    `;
}

function renderStatsFooter(densities, serverTime) {
    const totalVolume = densities.reduce((sum, d) => sum + d.volume, 0);
    const buyVolume = densities.filter(d => d.side === 'buy').reduce((sum, d) => sum + d.volume, 0);
    const uniqueSymbols = new Set(densities.map(d => d.symbol)).size;
    const buyRatio = totalVolume > 0 ? ((buyVolume / totalVolume) * 100).toFixed(1) : '0';

    return `
        <div class="stats-footer">
            <div style="display:flex; align-items:center; gap:16px; flex-wrap:wrap;">
                <div>
                    <span class="stat-value">${densities.length}</span>
                    <span class="stat-label">уровней</span>
                </div>
                <div>
                    <span class="stat-value">${uniqueSymbols}</span>
                    <span class="stat-label">монет</span>
                </div>
                <div>
                    <span class="stat-value">$${fmtVolume(totalVolume)}</span>
                    <span class="stat-label">объём</span>
                </div>
                <div style="display:flex; align-items:center; gap:6px;">
                    <div style="width:60px; height:4px; border-radius:2px; background:rgba(20,20,25,0.5); overflow:hidden;">
                        <div id="buy-ratio-bar" style="width:${buyRatio}%; height:100%; background:linear-gradient(90deg, #ff8c00, #22d3ee); border-radius:2px; transition:width 0.5s;"></div>
                    </div>
                    <span id="buy-ratio-text" style="font-size:10px; color:#ff8c00; font-family:'JetBrains Mono',monospace;">${buyRatio}%</span>
                    <span style="font-size:9px; color:#64748b;">BUY</span>
                </div>
            </div>
        </div>
    `;
}

function renderContent() {
    const grid = document.getElementById('densities-grid');
    const statsContainer = document.getElementById('stats-container');
    if (!grid || !statsContainer) return;

    const processed = getProcessedDensities();

    // Fetch current prices for % deviation
    // Primary: /api/data/ (cached 60s, cheap)
    // Fallback: /api/candles/{symbol}/1m (cached 300s) for symbols not in /api/data/
    fetch(`/api/data/`).then(r => r.json()).then(data => {
        const priceMap = {};
        if (Array.isArray(data)) {
            data.forEach(c => { priceMap[c.symbol] = c.price; });
        }

        // Find symbols without price
        const uniqueSymbols = [...new Set(processed.map(d => d.symbol))];
        const missing = uniqueSymbols.filter(s => !priceMap[s] || priceMap[s] <= 0);

        if (missing.length === 0) {
            state.currentPrices = priceMap;
            const filtered = getProcessedDensities();
            sortByPctDeviation(filtered);
            renderWithNatr(grid, filtered);
            return;
        }

        // Fetch prices for missing symbols from candles API in parallel
        const fetches = missing.map(sym =>
            fetch(`/api/candles/${sym}/?tf=1m`)
                .then(r => r.ok ? r.json() : null)
                .then(candles => {
                    if (Array.isArray(candles) && candles.length > 0) {
                        priceMap[sym] = candles[candles.length - 1].close;
                    }
                })
                .catch(() => {})
        );

        Promise.all(fetches).then(() => {
            state.currentPrices = priceMap;
            const filtered = getProcessedDensities();
            sortByPctDeviation(filtered);
            renderWithNatr(grid, filtered);
        });
    }).catch(err => {
        console.warn('Price fetch failed:', err);
        // Fallback: try candles for all unique symbols
        const uniqueSymbols = [...new Set(processed.map(d => d.symbol))];
        const priceMap = {};
        const fetches = uniqueSymbols.map(sym =>
            fetch(`/api/candles/${sym}/?tf=1m`)
                .then(r => r.ok ? r.json() : null)
                .then(candles => {
                    if (Array.isArray(candles) && candles.length > 0) {
                        priceMap[sym] = candles[candles.length - 1].close;
                    }
                })
                .catch(() => {})
        );
        Promise.all(fetches).then(() => {
            state.currentPrices = priceMap;
            const filtered = getProcessedDensities();
            sortByPctDeviation(filtered);
            renderWithNatr(grid, filtered);
        });
    });
}

function renderWithNatr(grid, processed) {
    let natrData = {};
    if (state.sortByNatr1m) {
        fetch(`/api/natr/`).then(r => r.json()).then(data2 => {
            if (data2.natr) {
                natrData = data2.natr;
            }
            const groups = groupBySymbolAndExchange(processed, natrData, false);
            renderGroups(grid, groups);
        }).catch(err => {
            console.warn('NATR fetch failed:', err);
            const groups = groupBySymbolAndExchange(processed, {}, false);
            renderGroups(grid, groups);
        });
        return;
    }
    const groups = groupBySymbolAndExchange(processed, natrData, true);
    renderGroups(grid, groups);
}

function renderGroups(grid, groups) {
    const statsContainer = document.getElementById('stats-container');
    
    if (groups.length === 0) {
        grid.innerHTML = `
            <div style="grid-column: 1/-1; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:60px 20px; color:#6b7280;">
                <div style="font-size:48px; margin-bottom:16px; opacity:0.5;">📊</div>
                <div style="font-size:14px; font-weight:500;">Плотностей не найдено</div>
                <div style="margin-top:8px; font-size:12px; opacity:0.7;">Попробуйте изменить фильтры</div>
            </div>
        `;
        state.rowMap.clear();
    } else {
        grid.innerHTML = groups.map((group, index) =>
            renderGroupCard(group, index)
        ).join('');

        // Собираем ссылки на DOM-элементы строк для быстрого in-place обновления
        state.rowMap.clear();
        const allRows = grid.querySelectorAll('.group-density-row[data-id]');
        allRows.forEach(row => {
            const id = row.dataset.id;
            state.rowMap.set(id, {
                rowEl: row,
                volEl: row.querySelector('.row-volume'),
                ageEl: row.querySelector('.row-age'),
                barEl: row.querySelector('.row-bar-fill')
            });
        });

        applyMasonry(grid);
    }

    if (statsContainer) {
        statsContainer.innerHTML = renderStatsFooter(getProcessedDensities(), state.serverTime);
    }
}

// ==========================================
// MASONRY LAYOUT (без пустот)
// ==========================================
function applyMasonry(container) {
    if (!container) return;
    const items = Array.from(container.querySelectorAll('.group-card'));
    if (!items.length) { container.style.height = ''; return; }
    const gap = 14;
    const minColWidth = 340;
    const containerWidth = container.clientWidth - 32; // padding
    const cols = Math.max(1, Math.floor((containerWidth + gap) / (minColWidth + gap)));
    const colHeights = new Array(cols).fill(0);
    const colWidth = (containerWidth - (cols - 1) * gap) / cols;
    items.forEach(item => {
        let minCol = 0;
        for (let i = 1; i < cols; i++) {
            if (colHeights[i] < colHeights[minCol]) minCol = i;
        }
        const x = 16 + minCol * (colWidth + gap);
        const y = 16 + colHeights[minCol];
        item.style.left = x + 'px';
        item.style.top = y + 'px';
        item.style.width = colWidth + 'px';
        colHeights[minCol] += item.offsetHeight + gap;
    });
    container.style.height = (Math.max(...colHeights) + 16) + 'px';
}

window.addEventListener('resize', () => {
    const grid = document.getElementById('densities-grid');
    if (grid && grid.querySelectorAll('.group-card').length) applyMasonry(grid);
});

// ==========================================
// LIVE DOM UPDATE (in-place, без innerHTML — нет мерцания)
// ==========================================
function updateLiveDOM() {
    if (!densitiesOverlayBody) return;

    // Обновляем возраст и объём в данных
    state.densities.forEach(d => { d.age_seconds += 3; });
    state.serverTime = Date.now();

    // In-place обновление через кэш ссылок — без поиска по DOM
    state.densities.forEach(d => {
        const entry = state.rowMap.get(d.id);
        if (!entry) return;

        let age = d.age_seconds;
        if (entry.ageEl) entry.ageEl.textContent = fmtAge(age);

        let vol = d.volume;
        if (entry.volEl) entry.volEl.textContent = '$' + fmtVolume(vol);

        const barEl = entry.barEl;
        if (barEl) {
            const localMax = parseFloat(entry.rowEl.dataset.localMax) || 1;
            const pct = Math.max(12, Math.min(100, (vol / localMax) * 100));
            barEl.style.width = pct + '%';
        }
    });

    // Update live time in stats footer
    const timeEl = document.getElementById('live-time');
    if (timeEl) {
        timeEl.textContent = new Date(state.serverTime).toLocaleTimeString();
    }
}

// ==========================================
// GROUPING LOGIC (symbol + exchange + market)
// ==========================================
function groupBySymbolAndExchange(densities, natrData = {}, preserveOrder = false) {
    const groups = {};
    for (const d of densities) {
        const key = `${d.symbol}_${d.market}`;
        if (!groups[key]) groups[key] = [];
        groups[key].push(d);
    }

    const result = [];
    for (const key of Object.keys(groups)) {
        const [symbol, market] = key.split('_');
        const items = groups[key];

        // Sort items within group
        if (preserveOrder) {
            // Sort by % deviation from current price
            items.sort((a, b) => {
                const priceA = state.currentPrices[a.symbol] || 0;
                const priceB = state.currentPrices[b.symbol] || 0;
                if (!priceA || !priceB) return 0;
                const pctA = ((a.price - priceA) / priceA) * 100;
                const pctB = ((b.price - priceB) / priceB) * 100;
                return pctB - pctA; // Descending: highest positive % first
            });
        } else {
            // Default: sort by volume
            items.sort((a, b) => b.volume - a.volume);
        }

        const totalVolume = items.reduce((sum, d) => sum + d.volume, 0);
        const buyCount = items.filter(d => d.side === 'buy').length;
        const sellCount = items.filter(d => d.side === 'sell').length;

        result.push({
            symbol,
            market,
            densities: items,
            totalVolume,
            count: items.length,
            buyCount,
            sellCount
        });
    }

    // Sort groups
    if (!preserveOrder) {
        if (state.sortByNatr1m && Object.keys(natrData).length > 0) {
            const symbolOrder = [...new Set(densities.map(d => d.symbol))].sort((a, b) => {
                const natrA = natrData[a]?.natr_1m30;
                const natrB = natrData[b]?.natr_1m30;
                return (natrB ?? -1) - (natrA ?? -1);
            });
            const rank = new Map(symbolOrder.map((s, i) => [s, i]));
            result.sort((a, b) => {
                const ra = rank.has(a.symbol) ? rank.get(a.symbol) : Infinity;
                const rb = rank.has(b.symbol) ? rank.get(b.symbol) : Infinity;
                if (ra !== rb) return ra - rb;
                return b.totalVolume - a.totalVolume;
            });
        } else {
            result.sort((a, b) => b.totalVolume - a.totalVolume);
        }
    }
    // If preserveOrder = true, keep insertion order (from sorted densities)
    return result;
}

function getProcessedDensities() {
    let result = [...state.densities];

    // Filter out hidden symbols
    if (state.hiddenSymbols.size > 0) {
        result = result.filter(d => !state.hiddenSymbols.has(d.symbol));
    }

    // Скрыть тяжеловесы (белый список Binance)
    if (state.hideWhitelist) {
        result = result.filter(d => !d.is_whitelist);
    }

    if (state.sideFilter !== 'all') {
        result = result.filter(d => d.side === state.sideFilter);
    }

    if (state.searchQuery) {
        const q = state.searchQuery.toUpperCase();
        result = result.filter(d => d.symbol.includes(q));
    }

    // Filter by min age (value entered in minutes)
    if (state.minAgeFilter > 0) {
        result = result.filter(d => d.age_seconds >= state.minAgeFilter * 60);
    }

    // Filter by exchange filters
    result = result.filter(d => {
        const cfg = state.exchangeFilters[d.exchange];
        if (!cfg) return true;
        return cfg[d.market] === true;
    });

    // Filter by per-exchange min volumes
    result = result.filter(d => {
        const volCfg = state.exchangeMinVolumes[d.exchange];
        if (!volCfg) return true;
        const minVol = volCfg[d.market];
        if (minVol === undefined || minVol === null) return true;
        return d.volume >= minVol;
    });

    // Auto-filter: hide densities whose price deviates from current price by more than maxPctFilter %
    if (state.maxPctFilter > 0) {
        result = result.filter(d => {
            const currentPrice = state.currentPrices[d.symbol];
            if (!currentPrice || currentPrice <= 0) return true;
            const pct = Math.abs(((d.price - currentPrice) / currentPrice) * 100);
            return pct <= state.maxPctFilter;
        });
    }

    return result;
}

function sortByPctDeviation(densities) {
    return densities.sort((a, b) => {
        const priceA = state.currentPrices[a.symbol] || 0;
        const priceB = state.currentPrices[b.symbol] || 0;
        if (!priceA || !priceB) return 0;
        const pctA = ((a.price - priceA) / priceA) * 100;
        const pctB = ((b.price - priceB) / priceB) * 100;
        return pctB - pctA; // Descending: highest positive % first
    });
}

function getMaxVolume() {
    return Math.max(...state.densities.map(d => d.volume), 1);
}

// ==========================================
// API LOADING
// ==========================================
async function loadDensitiesTable() {
    if (!densitiesOverlayBody) initDensitiesElements();

    const globalMinVolume = 100000;

    const grid = document.getElementById('densities-grid');
    if (grid && !grid.querySelector('.group-card')) {
        grid.innerHTML = '<div style="grid-column: 1/-1; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:20px; color:#6b7280;">Загрузка...</div>';
    }

    try {
        // Fetch both futures and spot in parallel
        const [futuresRes, spotRes] = await Promise.all([
            fetch(`/api/densities/?${new URLSearchParams({market: 'futures', min_volume: globalMinVolume}).toString()}`),
            fetch(`/api/densities/?${new URLSearchParams({market: 'spot', min_volume: globalMinVolume}).toString()}`)
        ]);

        if (!futuresRes.ok) throw new Error(`Futures HTTP ${futuresRes.status}`);
        if (!spotRes.ok) throw new Error(`Spot HTTP ${spotRes.status}`);

        const [futuresData, spotData] = await Promise.all([futuresRes.json(), spotRes.json()]);

        // Merge densities from both markets, adding market field to each density
        const futuresDensities = (futuresData.densities || []).map(d => ({...d, market: 'futures'}));
        const spotDensities = (spotData.densities || []).map(d => ({...d, market: 'spot'}));
        
        state.densities = [...futuresDensities, ...spotDensities];
        state.serverTime = futuresData.server_time || spotData.server_time || Date.now();
        renderContent();
    } catch (err) {
        console.error('loadDensitiesTable error:', err);
        const grid = document.getElementById('densities-grid');
        if (grid) grid.innerHTML = `<div style="grid-column: 1/-1; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:20px; color:#ef4444;">Ошибка: ${err.message}</div>`;
    }
}

// ==========================================
// EVENT HANDLERS
// ==========================================
function handleSort(field) {
    if (state.sortField === field) {
        state.sortDirection = state.sortDirection === 'asc' ? 'desc' : 'asc';
    } else {
        state.sortField = field;
        state.sortDirection = 'desc';
    }
    renderContent();
}

function handleSideFilter(filter) {
    state.sideFilter = filter;
    renderShell(); // update button highlighting
}

function handleSearch(query) {
    state.searchQuery = query;
    renderContent();
}

function handleNatrSort(enabled) {
    state.sortByNatr1m = enabled;
}

function handleHideWhitelist(enabled) {
    state.hideWhitelist = !!enabled;
}

function toggleLive() {
    state.isLive = !state.isLive;
    renderShell(); // live button state changed
}

function handleMinAgeFilter(value) {
    let v = parseInt(value) || 0;
    if (v < 0) v = 0;
    if (v > 3600) v = 3600;
    state.minAgeFilter = v;
}

function handleMaxPctFilter(value) {
    let v = parseInt(value) || 0;
    if (v < 0) v = 0;
    if (v > 30) v = 30;
    state.maxPctFilter = v;
}

function hideSymbol(symbol) {
    state.hiddenSymbols.add(symbol);
    renderShell(); // Update hidden coins count
    renderContent(); // Re-render without hidden symbol
}

function showSymbol(symbol) {
    state.hiddenSymbols.delete(symbol);
    renderShell(); // Update hidden coins count
    renderContent(); // Re-render with shown symbol
}

function openHiddenCoinsModal() {
    if (state.hiddenSymbols.size === 0) {
        alert('Нет скрытых монет');
        return;
    }
    
    const hiddenList = Array.from(state.hiddenSymbols).sort();
    
    const modal = document.createElement('div');
    modal.style.cssText = `
        position: fixed;
        top: 0; left: 0; right: 0; bottom: 0;
        background: rgba(0,0,0,0.7);
        z-index: 2000;
        display: flex;
        align-items: center;
        justify-content: center;
    `;
    
    modal.innerHTML = `
        <div style="background: var(--bg-glass); border: 1px solid rgba(255,140,0,0.15); border-radius: 12px; padding: 24px; min-width: 300px; max-width: 400px; max-height: 80vh; overflow-y: auto;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
                <h3 style="font-size:16px; font-weight:700; color:#fff;">Скрытые монеты (${hiddenList.length})</h3>
                <button onclick="this.closest('.modal-overlay').remove()" style="background:none;border:none;font-size:24px;cursor:pointer;color:#888;line-height:1;">✕</button>
            </div>
            <div style="display:flex; flex-direction:column; gap:8px;">
                ${hiddenList.map(sym => `
                    <div style="display:flex; justify-content:space-between; align-items:center; padding:10px 12px; background:var(--bg-glass); border:1px solid rgba(255,140,0,0.15); border-radius:8px;">
                        <span style="font-family:'JetBrains Mono',monospace; font-size:14px; font-weight:700; color:#fff;">${sym}</span>
                        <button onclick="showSymbol('${sym}'); this.parentElement.remove(); updateHiddenCount();" style="background:var(--accent);border:none;color:var(--bg);padding:6px 12px;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer;">Показать</button>
                    </div>
                `).join('')}
            </div>
            <button onclick="state.hiddenSymbols.clear(); renderShell(); renderContent(); this.closest('.modal-overlay').remove();" style="margin-top:16px;width:100%;background:#ff4444;border:none;color:white;padding:10px;border-radius:6px;font-size:13px;font-weight:600;cursor:pointer;">Очистить всё</button>
        </div>
    `;
    
    modal.classList.add('modal-overlay');
    document.body.appendChild(modal);
    
    // Close on backdrop click
    modal.addEventListener('click', (e) => {
        if (e.target === modal) modal.remove();
    });
}

function updateHiddenCount() {
    const btn = document.querySelector('.densities-hidden-btn');
    if (btn) {
        btn.textContent = `Скрытые монеты (${state.hiddenSymbols.size})`;
    }
}

// ==========================================
// LIVE UPDATE LOOP (только in-place обновления, нет innerHTML)
// ==========================================
function startLiveUpdates() {
    const interval = setInterval(() => {
        if (!state.isLive) return;

        // Обновляем возраст в данных
        state.densities.forEach(d => { d.age_seconds += 3; });
        state.serverTime = Date.now();

        // In-place DOM обновление — без мерцания
        updateLiveDOM();
    }, 5000);

    state.intervals.push(interval);
}

// ==========================================
// APPLY DENSITIES SETTINGS (save to DB + reload table)
// ==========================================
function applyDensitiesSettings() {
    saveExchangeFilters(true);
    loadDensitiesTable();
}

// ==========================================
// TOGGLE SETTINGS PANEL
// ==========================================
function toggleSettingsPanel() {
    state.settingsCollapsed = !state.settingsCollapsed;
    try { localStorage.setItem('densitiesSettingsCollapsed', state.settingsCollapsed ? '1' : '0'); } catch (e) {}
    renderShell();
}

// ==========================================
// INITIALIZATION
// ==========================================
function initApp() {
    state.serverTime = Date.now();
    startLiveUpdates();
    state.intervals.push(setInterval(() => {
        if (state.isLive) loadDensitiesTable();
    }, 60000));
}

document.addEventListener('DOMContentLoaded', () => {
    initDensitiesElements();
    initApp();
});
