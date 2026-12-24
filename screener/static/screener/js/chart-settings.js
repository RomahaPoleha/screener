// ==========================================
// chart-settings.js — персональные настройки отображения
// Загрузка/сохранение через /api/chart-settings/, применение к графику.
// Пресеты хранятся в localStorage (настраиваемые).
// Разметка модалки: .color-field/.color-swatch/.color-hex,
// .line-type-btns[data-tool] .line-type-btn[data-type],
// .thickness-select, .opacity-slider/.opacity-value,
// .preset-btn[data-up][data-down][data-name], #resetColorsBtn.
// ==========================================
// Обёртка в IIFE: защита от повторного выполнения (Identifier already declared)
(function () {
const CHART_DEFAULT_SETTINGS = {
    display: {
        volumeHistogram: true,
        showGrid: true,
        colorGrid: '#2a2f3a',
        drawingTools: true,
    },
    colors: {
        candleUp: '#00c087',
        candleDown: '#ff4d4f',
        chartBg: '#0b0d12',
        volumeUp: '#00c087',
        volumeDown: '#ff4d4f',
    },
    tools: {
        trend:  { color: '#ffa800', lineStyle: 'solid',  thickness: 2, opacity: 100 },
        hline:  { color: '#3b82f6', lineStyle: 'dashed', thickness: 1, opacity: 70 },
        vline:  { color: '#3b82f6', lineStyle: 'dashed', thickness: 4, opacity: 70 },
        pencil: { color: '#00c087', lineStyle: 'dotted', thickness: 3, opacity: 80 },
        alert:  { color: '#ff4d4f', lineStyle: 'dashed', thickness: 2, opacity: 60 },
        rect:   { color: '#ff8c00', fillColor: '#ff8c00', lineStyle: 'solid', thickness: 2, opacity: 100, fillOpacity: 15 },
        channel: { color: '#22c55e', lineStyle: 'solid', thickness: 2, opacity: 100, showMedian: false }
    },
    tiger: {
        enabled: true,
        autoLink: false,
        autoLinkGroups: [],
        manualLinkGroup: 'A',
        groupCooldown: 60,
    },
    colorGroups: {
        red: 'Красный',
        green: 'Зелёный',
        blue: 'Синий',
        yellow: 'Жёлтый',
    },
    menu: {
        tradesBtn: true,
        densitiesBtn: true,
    },
    recon: {
        enabled: true,
        minVolumes: {},
    },
    scalp: {
        minVolumes: {},
    },
    alerts: {
        impulse: {
            enabled: false,
            window: 60,
            threshold: 3,
            volume: 0.5,
        },
        hourly: {
            enabled: false,
            volume: 0.5,
        },
    },
    presets: null,  // null = use DEFAULT_PRESETS
    densities: null,  // null = use defaults from densities.js
};

const TOOLS = ['trend', 'hline', 'vline', 'pencil', 'alert', 'rect', 'channel'];
const toolKey = (t) => t.charAt(0).toUpperCase() + t.slice(1);

const PRESETS_KEY = 'chartPresets';
const DEFAULT_PRESETS = [
    { name: 'default', up: '#00C087', down: '#FF4D4F' },
    { name: 'blue', up: '#2196F3', down: '#FF9800' },
    { name: 'purple', up: '#9C27B0', down: '#E91E63' },
    { name: 'mono', up: '#FFFFFF', down: '#666666' }
];

let _chartSettingsCache = null;
let _chartSettingsSaveTimer = null;

function _el(id) { return document.getElementById(id); }

function deepMerge(target, source) {
    const result = { ...target };
    for (const key of Object.keys(source || {})) {
        const val = source[key];
        if (val && typeof val === 'object' && !Array.isArray(val)) {
            result[key] = deepMerge(target[key] || {}, val);
        } else {
            result[key] = val;
        }
    }
    return result;
}

function getColor(id) { const el = _el(id); return el ? el.value : ''; }
function getSelectNum(id) { const el = _el(id); return el ? parseInt(el.value, 10) : 1; }
function getRange(id) { const el = _el(id); return el ? parseInt(el.value, 10) : 100; }
function getCheckbox(id) { const el = _el(id); return el ? el.checked : false; }

function setColor(id, val) {
    const el = _el(id); if (el && val) el.value = val;
    const hexId = 'hex' + id.charAt(0).toUpperCase() + id.slice(1);
    const hexEl = _el(hexId); if (hexEl && val) hexEl.value = val.toUpperCase();
}

function getLineStyle(tool) {
    const group = document.querySelector('.line-type-btns[data-tool="' + tool + '"]');
    if (group) {
        const active = group.querySelector('.line-type-btn.active');
        return active ? active.dataset.type : 'solid';
    }
    return CHART_DEFAULT_SETTINGS.tools[tool].lineStyle;
}

function setLineStyle(tool, style) {
    const group = document.querySelector('.line-type-btns[data-tool="' + tool + '"]');
    if (!group) return;
    group.querySelectorAll('.line-type-btn').forEach(b => {
        b.classList.toggle('active', b.dataset.type === style);
    });
}

function collectChartSettings() {
    const s = {
        display: {
            volumeHistogram: getCheckbox('showVolumeHistogram'),
            showGrid: getCheckbox('showGrid'),
            colorGrid: getColor('colorGrid'),
            drawingTools: getCheckbox('showDrawingTools'),
        },
        colors: {
            candleUp: getColor('colorCandleUp'),
            candleDown: getColor('colorCandleDown'),
            chartBg: getColor('colorChartBg'),
            volumeUp: getColor('colorVolumeUp'),
            volumeDown: getColor('colorVolumeDown'),
        },
        tools: {}
    };
    for (const tool of TOOLS) {
        s.tools[tool] = {
            color: getColor('color' + toolKey(tool)),
            lineStyle: getLineStyle(tool),
            thickness: getSelectNum('thickness' + toolKey(tool)),
            opacity: getRange('opacity' + toolKey(tool))
        };
        if (tool === 'channel') {
            const cb = _el('showMedianChannel');
            if (cb) s.tools[tool].showMedian = cb.checked;
        }
    }
    s.tiger = {
        enabled: getCheckbox('tigerLinkEnabled'),
        autoLink: getCheckbox('tigerAutoLinkEnabled'),
        autoLinkGroups: (typeof tigerGetAutoLinkGroups === 'function') ? tigerGetAutoLinkGroups() : [],
        manualLinkGroup: (() => { const el = _el('tigerManualLinkGroup'); return el ? el.value : 'A'; })(),
        groupCooldown: (() => { const el = _el('tigerGroupCooldown'); return el ? parseInt(el.value, 10) || 60 : 60; })(),
    };
    s.colorGroups = {};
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
    } catch (e) { /* ignore */ }
    s.menu = {
        tradesBtn: getCheckbox('showTradesBtnToggle'),
        densitiesBtn: getCheckbox('showDensitiesBtnToggle'),
    };
    // Recon — читаем значения напрямую из DOM (не из глобальных переменных)
    const reconVolumes = {};
    if (typeof RECON_EXCHANGES !== 'undefined') {
        RECON_EXCHANGES.forEach(ex => {
            const isAlpha = ex.id === 'binance_alpha';
            const fEl = document.getElementById(`reconMinF_${ex.id}`);
            const sEl = document.getElementById(`reconMinS_${ex.id}`);
            if (isAlpha) {
                reconVolumes[ex.id] = { spot: fEl ? Math.max(1000, parseInt(fEl.value) || (reconMinVolumes[ex.id] && reconMinVolumes[ex.id].spot) || 1000) : ((reconMinVolumes[ex.id] && reconMinVolumes[ex.id].spot) || 1000), futures: 0 };
            } else {
                reconVolumes[ex.id] = {
                    futures: fEl ? Math.max(50000, parseInt(fEl.value) || (reconMinVolumes[ex.id] && reconMinVolumes[ex.id].futures) || 50000) : ((reconMinVolumes[ex.id] && reconMinVolumes[ex.id].futures) || 50000),
                    spot: sEl ? Math.max(10000, parseInt(sEl.value) || (reconMinVolumes[ex.id] && reconMinVolumes[ex.id].spot) || 10000) : ((reconMinVolumes[ex.id] && reconMinVolumes[ex.id].spot) || 10000)
                };
            }
        });
    }
    s.recon = {
        enabled: getCheckbox('reconPanelToggle'),
        minVolumes: reconVolumes,
    };
    // Scalp — читаем значения напрямую из DOM
    const scalpVolumes = {};
    if (typeof EXCHANGES_CONFIG !== 'undefined') {
        EXCHANGES_CONFIG.forEach(ex => {
            const isAlpha = ex.id === 'binance_alpha';
            const toggleEl = document.getElementById(`scalp-${ex.id}-toggle`);
            const fCb = document.getElementById(`scalp-${ex.id}-f`);
            const sCb = document.getElementById(`scalp-${ex.id}-s`);
            const fIn = document.getElementById(`scalp-${ex.id}-fv`);
            const sIn = document.getElementById(`scalp-${ex.id}-sv`);
            const minF = SCALP_THRESHOLDS.futures;
            const minS = isAlpha ? SCALP_THRESHOLDS.alpha : SCALP_THRESHOLDS.spot;
            scalpVolumes[ex.id] = {
                enabled: toggleEl ? toggleEl.checked : false,
                markets: {
                    futures: fCb ? fCb.checked : false,
                    spot: sCb ? sCb.checked : false
                },
                minVolumeFutures: fIn ? Math.max(minF, parseInt(fIn.value) || (scalpExchanges[ex.id] && scalpExchanges[ex.id].minVolumeFutures) || minF) : ((scalpExchanges[ex.id] && scalpExchanges[ex.id].minVolumeFutures) || minF),
                minVolumeSpot: sIn ? Math.max(minS, parseInt(sIn.value) || (scalpExchanges[ex.id] && scalpExchanges[ex.id].minVolumeSpot) || minS) : ((scalpExchanges[ex.id] && scalpExchanges[ex.id].minVolumeSpot) || minS)
            };
        });
    }
    s.scalp = {
        minVolumes: scalpVolumes,
    };
    s.alerts = {
        impulse: {
            enabled: getCheckbox('volumeAlertToggle'),
            window: (() => { const el = _el('priceImpulseWindow'); return el ? parseInt(el.value, 10) || 60 : 60; })(),
            threshold: (() => { const el = _el('priceImpulseThreshold'); return el ? parseFloat(el.value) || 3 : 3; })(),
            volume: (() => {
                if (window.appSettings && window.appSettings.alerts && window.appSettings.alerts.impulse && window.appSettings.alerts.impulse.volume !== undefined) {
                    return window.appSettings.alerts.impulse.volume;
                }
                const el = _el('alertBeepVolume'); return el ? (parseFloat(el.value) || 0) : 0.5;
            })(),
        },
        hourly: {
            enabled: getCheckbox('soundToggleModal'),
            volume: (() => {
                if (window.appSettings && window.appSettings.alerts && window.appSettings.alerts.hourly && window.appSettings.alerts.hourly.volume !== undefined) {
                    return window.appSettings.alerts.hourly.volume;
                }
                const el = _el('hourSoundVolume'); return el ? (parseFloat(el.value) || 0) : 0.5;
            })(),
        },
    };
    // Presets
    try {
        const presets = getPresets();
        if (presets && presets.length > 0) s.presets = presets;
    } catch (e) { /* ignore */ }
    // Densities
    try {
        if (window.appSettings && window.appSettings.densities) {
            s.densities = window.appSettings.densities;
        }
    } catch (e) { /* ignore */ }
    return s;
}

function applySettingsToUI(s) {
    if (!s) return;
    const setChk = (id, v) => { const el = _el(id); if (el) el.checked = !!v; };
    setChk('showVolumeHistogram', s.display && s.display.volumeHistogram !== false);
    setChk('showGrid', s.display && s.display.showGrid !== false);
    setChk('showDrawingTools', s.display && s.display.drawingTools !== false);

    const setColorSafe = (id, v) => { const el = _el(id); if (el && v) el.value = v; const hexEl = _el('hex' + id.charAt(0).toUpperCase() + id.slice(1)); if (hexEl && v) hexEl.value = v.toUpperCase(); };
    setColorSafe('colorCandleUp', s.colors && s.colors.candleUp);
    setColorSafe('colorCandleDown', s.colors && s.colors.candleDown);
    setColorSafe('colorChartBg', s.colors && s.colors.chartBg);
    setColorSafe('colorVolumeUp', s.colors && s.colors.volumeUp);
    setColorSafe('colorVolumeDown', s.colors && s.colors.volumeDown);
    setColorSafe('colorGrid', s.display && s.display.colorGrid);

    if (s.tools) {
        for (const tool of TOOLS) {
            const cfg = s.tools[tool] || {};
            const k = toolKey(tool);
            setColorSafe('color' + k, cfg.color);
            const th = _el('thickness' + k); if (th && cfg.thickness) th.value = String(cfg.thickness);
            const op = _el('opacity' + k); if (op && cfg.opacity !== undefined) op.value = cfg.opacity;
            const opVal = _el('opacityVal' + k); if (opVal) opVal.value = (cfg.opacity !== undefined ? cfg.opacity : 100) + ' %';
            setLineStyle(tool, cfg.lineStyle);
        }
    }
    // Median line toggle for channel
    const medianCb = _el('showMedianChannel');
    if (medianCb && s.tools && s.tools.channel) {
        medianCb.checked = s.tools.channel.showMedian === true;
    }

    // Tiger
    setChk('tigerLinkEnabled', s.tiger && s.tiger.enabled !== false);
    setChk('tigerAutoLinkEnabled', s.tiger && s.tiger.autoLink !== false);
    const tg = _el('tigerManualLinkGroup'); if (tg && s.tiger) tg.value = s.tiger.manualLinkGroup || 'A';
    const tgc = _el('tigerGroupCooldown'); if (tgc && s.tiger) tgc.value = s.tiger.groupCooldown || 60;

    // Color groups
    if (s.colorGroups) {
        try { 
            if (window.appSettings) window.appSettings.colorGroups = s.colorGroups;
            localStorage.setItem('colorGroupNames', JSON.stringify(s.colorGroups)); 
        } catch(e) {}
        if (typeof renderCaps === 'function') renderCaps();
    }

    // Menu buttons
    setChk('showTradesBtnToggle', s.menu && s.menu.tradesBtn !== false);
    setChk('showDensitiesBtnToggle', s.menu && s.menu.densitiesBtn !== false);

    // Recon
    setChk('reconPanelToggle', s.recon && s.recon.enabled !== false);
    if (s.recon && s.recon.minVolumes) {
        try { reconMinVolumes = s.recon.minVolumes; } catch(e) {}
    }

    // Scalp
    if (s.scalp && s.scalp.minVolumes) {
        try { scalpExchanges = s.scalp.minVolumes; } catch(e) {}
    }

    // Alerts
    setChk('volumeAlertToggle', s.alerts && s.alerts.impulse && s.alerts.impulse.enabled !== false);
    const piw = _el('priceImpulseWindow'); if (piw && s.alerts) piw.value = s.alerts.impulse.window || 60;
    const pit = _el('priceImpulseThreshold'); if (pit && s.alerts) pit.value = s.alerts.impulse.threshold || 3;
    const abv = _el('alertBeepVolume'); if (abv && s.alerts && s.alerts.impulse && s.alerts.impulse.volume !== undefined) abv.value = s.alerts.impulse.volume;
    setChk('soundToggleModal', s.alerts && s.alerts.hourly && s.alerts.hourly.enabled !== false);
    const hsv = _el('hourSoundVolume'); if (hsv && s.alerts && s.alerts.hourly && s.alerts.hourly.volume !== undefined) hsv.value = s.alerts.hourly.volume;
    // Presets
    if (s.presets) {
        try {
            savePresets(s.presets);
            if (typeof renderPresetButtons === 'function') renderPresetButtons();
            if (typeof renderPresetEditor === 'function') renderPresetEditor();
        } catch (e) { /* ignore */ }
    }
    // Densities
    if (s.densities) {
        try {
            if (window.appSettings) window.appSettings.densities = s.densities;
            if (typeof loadExchangeFilters === 'function') loadExchangeFilters();
        } catch (e) { /* ignore */ }
    }

    _chartSettingsCache = s;
    window.appSettings = s;
    if (typeof applyChartSettingsToChart === 'function') applyChartSettingsToChart(s);
}

function applyPresetByName(name) {
    const p = getPresets().find(x => x.name === name);
    if (!p) return;
    const set = (id, val) => {
        const el = _el(id); if (el && val) el.value = val;
        const hexEl = _el('hex' + id.charAt(0).toUpperCase() + id.slice(1));
        if (hexEl && val) hexEl.value = val.toUpperCase();
    };
    set('colorCandleUp', p.up); set('colorVolumeUp', p.up);
    set('colorCandleDown', p.down); set('colorVolumeDown', p.down);
    if (typeof applyChartSettingsToChart === 'function') applyChartSettingsToChart(collectChartSettings());
}

function getPresets() {
    try {
        if (window.appSettings && window.appSettings.presets && Array.isArray(window.appSettings.presets) && window.appSettings.presets.length >= 4) {
            return window.appSettings.presets.slice(0, 4);
        }
        const raw = localStorage.getItem(PRESETS_KEY);
        if (raw) {
            const arr = JSON.parse(raw);
            if (Array.isArray(arr) && arr.length >= 4) return arr.slice(0, 4);
        }
    } catch (e) { /* ignore */ }
    return DEFAULT_PRESETS.slice();
}

function savePresets(list) {
    try {
        localStorage.setItem(PRESETS_KEY, JSON.stringify(list));
        if (window.appSettings) window.appSettings.presets = list;
    } catch (e) { /* ignore */ }
}

function renderPresetButtons() {
    const row = _el('presetsRow');
    if (!row) return;
    row.innerHTML = '';
    getPresets().forEach(p => {
        const b = document.createElement('div');
        b.className = 'preset-btn';
        b.dataset.up = p.up;
        b.dataset.down = p.down;
        b.dataset.name = p.name;
        b.title = p.name;
        b.innerHTML = '<div class="preset-color" style="background:' + p.up + '"></div><div class="preset-color" style="background:' + p.down + '"></div>';
        b.addEventListener('click', () => {
            document.querySelectorAll('.preset-btn').forEach(x => x.classList.remove('active'));
            b.classList.add('active');
            applyPresetByName(p.name);
            scheduleSave();
        });
        row.appendChild(b);
    });
}

function renderPresetEditor() {
    const list = _el('presetsEditorList');
    if (!list) return;
    const presets = getPresets();
    list.innerHTML = '';
    presets.forEach((p, idx) => {
        const row = document.createElement('div');
        row.className = 'preset-editor-row';

        const nameInput = document.createElement('input');
        nameInput.type = 'text';
        nameInput.className = 'preset-editor-name';
        nameInput.value = p.name;
        nameInput.title = 'Имя пресета';
        nameInput.addEventListener('input', () => {
            p.name = nameInput.value.trim() || ('Пресет ' + (idx + 1));
            savePresets(presets);
            renderPresetButtons();
        });

        const upColor = document.createElement('input');
        upColor.type = 'color';
        upColor.className = 'preset-editor-color';
        upColor.value = p.up;
        upColor.addEventListener('input', () => { p.up = upColor.value; savePresets(presets); renderPresetButtons(); });

        const upHex = document.createElement('input');
        upHex.type = 'text';
        upHex.className = 'preset-editor-hex';
        upHex.value = p.up.toUpperCase();
        upHex.addEventListener('change', () => {
            if (/^#[0-9a-fA-F]{6}$/.test(upHex.value)) { p.up = upHex.value; savePresets(presets); renderPresetButtons(); }
        });

        const downColor = document.createElement('input');
        downColor.type = 'color';
        downColor.className = 'preset-editor-color';
        downColor.value = p.down;
        downColor.addEventListener('input', () => { p.down = downColor.value; savePresets(presets); renderPresetButtons(); });

        const downHex = document.createElement('input');
        downHex.type = 'text';
        downHex.className = 'preset-editor-hex';
        downHex.value = p.down.toUpperCase();
        downHex.addEventListener('change', () => {
            if (/^#[0-9a-fA-F]{6}$/.test(downHex.value)) { p.down = downHex.value; savePresets(presets); renderPresetButtons(); }
        });

        row.appendChild(nameInput);
        row.appendChild(upColor);
        row.appendChild(upHex);
        row.appendChild(downColor);
        row.appendChild(downHex);
        list.appendChild(row);
    });
}

function initPresetEditor() {
    renderPresetButtons();
    renderPresetEditor();
  }

function getCookie(name) {
    const m = document.cookie.match(new RegExp('(^|; )' + name + '=([^;]*)'));
    return m ? decodeURIComponent(m[2]) : null;
}

let _saveTimer = null;
let _lastSaveData = null;
let _saveInProgress = false;

async function saveChartSettings(immediate) {
    // Anti-spam: debounce rapid calls (300ms)
    if (!immediate) {
        clearTimeout(_saveTimer);
        _saveTimer = setTimeout(() => {
            _doSaveChartSettings();
        }, 300);
        return;
    }
    await _doSaveChartSettings();
}

async function _doSaveChartSettings() {
    if (_saveInProgress) return;
    const s = collectChartSettings();

    // Dirty check: skip if nothing changed
    const dataStr = JSON.stringify(s);
    if (dataStr === _lastSaveData) return;

    _saveInProgress = true;
    if (typeof applyChartSettingsToChart === 'function') applyChartSettingsToChart(s);

    try {
        const headers = { 'Content-Type': 'application/json' };
        const csrftoken = getCookie('csrftoken');
        if (csrftoken) headers['X-CSRFToken'] = csrftoken;
        const res = await fetch('/api/chart-settings/', {
            method: 'POST',
            headers: headers,
            body: JSON.stringify(s),
        });
        if (res.ok) {
            _chartSettingsCache = s;
            window.appSettings = s;
            if (s.recon && s.recon.minVolumes) reconMinVolumes = s.recon.minVolumes;
            if (s.scalp && s.scalp.minVolumes) scalpExchanges = s.scalp.minVolumes;
            _lastSaveData = dataStr;
        } else {
            console.warn('saveChartSettings: server responded', res.status);
        }
    } catch (e) {
        console.error('saveChartSettings error:', e);
    } finally {
        _saveInProgress = false;
    }
}

function scheduleSave() {
    clearTimeout(_chartSettingsSaveTimer);
    _chartSettingsSaveTimer = setTimeout(saveChartSettings, 500);
}

function initHexSync() {
    document.querySelectorAll('#tab-display input[type="color"]').forEach(colorEl => {
        const hexId = 'hex' + colorEl.id.charAt(0).toUpperCase() + colorEl.id.slice(1);
        const hexEl = _el(hexId);
        if (!hexEl) return;
        const sync = () => { hexEl.value = colorEl.value.toUpperCase(); };
        colorEl.addEventListener('input', sync);
        colorEl.addEventListener('change', sync);
        hexEl.addEventListener('change', () => {
            if (/^#[0-9a-fA-F]{6}$/.test(hexEl.value)) colorEl.value = hexEl.value;
        });
        sync();
    });
}

function initOpacitySync() {
    ['trend', 'hline', 'vline', 'pencil', 'alert'].forEach(tool => {
        const k = toolKey(tool);
        const slider = _el('opacity' + k);
        const valEl = _el('opacityVal' + k);
        if (!slider || !valEl) return;
        const sync = () => { valEl.value = slider.value + ' %'; };
        slider.addEventListener('input', sync);
        valEl.addEventListener('input', () => {
            let v = parseInt(valEl.value, 10);
            if (isNaN(v)) return;
            v = Math.max(0, Math.min(100, v));
            slider.value = v;
            sync();
        });
        sync();
    });
}

function initChartSettingsListeners() {
    const tab = _el('tab-display');
    if (!tab) return;

    tab.querySelectorAll('input[type="checkbox"]').forEach(el => el.addEventListener('change', scheduleSave));
    tab.querySelectorAll('input[type="color"]').forEach(el => el.addEventListener('input', scheduleSave));
    tab.querySelectorAll('select').forEach(el => el.addEventListener('change', scheduleSave));
    tab.querySelectorAll('input[type="range"]').forEach(el => {
        el.addEventListener('input', () => {
            const valEl = _el('opacityVal' + el.id.replace('opacity', ''));
            if (valEl) valEl.value = el.value + ' %';
            scheduleSave();
        });
    });

    tab.querySelectorAll('.line-type-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const group = btn.closest('.line-type-btns');
            if (group) {
                group.querySelectorAll('.line-type-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
            }
            scheduleSave();
        });
    });

    const resetBtn = _el('resetColorsBtn');
    if (resetBtn) {
        resetBtn.addEventListener('click', () => {
            applyPresetByName('default');
            document.querySelectorAll('.preset-btn').forEach(b => b.classList.remove('active'));
            const def = document.querySelector('.preset-btn');
            if (def) def.classList.add('active');
            scheduleSave();
        });
    }
}

async function loadChartSettings() {
    try {
        const res = await fetch('/api/chart-settings/', { credentials: 'include' });
        if (!res.ok) throw new Error('Failed: ' + res.status);
        const data = await res.json();
        _chartSettingsCache = deepMerge(CHART_DEFAULT_SETTINGS, data.settings || {});
        window.appSettings = _chartSettingsCache;
        applySettingsToUI(_chartSettingsCache);
    } catch (e) {
        console.error('loadChartSettings error:', e);
        window.appSettings = deepClone(CHART_DEFAULT_SETTINGS);
        applySettingsToUI(window.appSettings);
    }
}

function deepClone(obj) {
    return JSON.parse(JSON.stringify(obj));
}

function initChartSettings() {
    const vol = _el('showVolumeHistogram');
    if (vol) vol.addEventListener('change', scheduleSave);
    const grid = _el('showGrid');
    if (grid) grid.addEventListener('change', scheduleSave);
    initHexSync();
    initOpacitySync();
    initPresetEditor();
    initChartSettingsListeners();
}

document.addEventListener('DOMContentLoaded', () => {
    const modal = _el('settingsModal');
    if (modal) {
        modal.addEventListener('shown.bs.modal', () => {
            loadChartSettings();
            initChartSettings();
        });
    }
});

window.loadChartSettings = loadChartSettings;
window.saveChartSettings = saveChartSettings;
window.getChartSettings = () => window.appSettings || _chartSettingsCache || deepClone(CHART_DEFAULT_SETTINGS);
window.appSettingsLoad = loadChartSettings;
})();
