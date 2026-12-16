// ==========================================
// chart-settings.js — персональные настройки отображения
// Загрузка/сохранение через /api/chart-settings/, применение к графику
// ==========================================
const CHART_DEFAULT_SETTINGS = {
    showVolumeHistogram: true,
    showGrid: true,
    colorCandleUp: '#00c087',
    colorCandleDown: '#ff4d4f',
    colorChartBg: '#0b0d12',
    colorVolumeUp: '#00c087',
    colorVolumeDown: '#ff4d4f',
    colorGrid: '#2a2f3a',
    tools: {
        trend:  { color: '#ffa800', lineStyle: 'solid',  thickness: 2, opacity: 100 },
        hline:  { color: '#3b82f6', lineStyle: 'dashed', thickness: 1, opacity: 70 },
        pencil: { color: '#00c087', lineStyle: 'dotted', thickness: 3, opacity: 80 },
        alert:  { color: '#ff4d4f', lineStyle: 'dashed', thickness: 2, opacity: 60 }
    }
};

const PRESET_COLORS = {
    default: { colorCandleUp: '#00c087', colorCandleDown: '#ff4d4f', colorChartBg: '#0b0d12', colorVolumeUp: '#00c087', colorVolumeDown: '#ff4d4f', colorGrid: '#2a2f3a' },
    blue:    { colorCandleUp: '#3b82f6', colorCandleDown: '#ffa800', colorChartBg: '#0b0d12', colorVolumeUp: '#3b82f6', colorVolumeDown: '#ffa800', colorGrid: '#1e3a5f' },
    purple:  { colorCandleUp: '#a855f7', colorCandleDown: '#ec4899', colorChartBg: '#0b0d12', colorVolumeUp: '#a855f7', colorVolumeDown: '#ec4899', colorGrid: '#4c1d95' },
    mono:    { colorCandleUp: '#ffffff', colorCandleDown: '#555555', colorChartBg: '#0b0d12', colorVolumeUp: '#ffffff', colorVolumeDown: '#555555', colorGrid: '#444444' }
};

const TOOLS = ['trend', 'hline', 'pencil', 'alert'];
const toolKey = (t) => t.charAt(0).toUpperCase() + t.slice(1);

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

function getLineStyle(tool) {
    const group = document.querySelector('.line-types[data-tool="' + tool + '"]');
    if (group) {
        const active = group.querySelector('.line-type.active');
        return active ? active.dataset.style : 'solid';
    }
    return CHART_DEFAULT_SETTINGS.tools[tool].lineStyle;
}

function setLineStyle(tool, style) {
    const group = document.querySelector('.line-types[data-tool="' + tool + '"]');
    if (!group) return;
    group.querySelectorAll('.line-type').forEach(b => {
        b.classList.toggle('active', b.dataset.style === style);
    });
}

function collectChartSettings() {
    const s = {
        showVolumeHistogram: getCheckbox('showVolumeHistogram'),
        showGrid: getCheckbox('showGrid'),
        colorCandleUp: getColor('colorCandleUp'),
        colorCandleDown: getColor('colorCandleDown'),
        colorChartBg: getColor('colorChartBg'),
        colorVolumeUp: getColor('colorVolumeUp'),
        colorVolumeDown: getColor('colorVolumeDown'),
        colorGrid: getColor('colorGrid'),
        tools: {}
    };
    for (const tool of TOOLS) {
        s.tools[tool] = {
            color: getColor('color' + toolKey(tool)),
            lineStyle: getLineStyle(tool),
            thickness: getSelectNum('thickness' + toolKey(tool)),
            opacity: getRange('opacity' + toolKey(tool))
        };
    }
    return s;
}

function applySettingsToUI(s) {
    if (!s) return;
    const setChk = (id, v) => { const el = _el(id); if (el) el.checked = !!v; };
    setChk('showVolumeHistogram', s.showVolumeHistogram !== false);
    setChk('showGrid', s.showGrid !== false);

    const setColor = (id, v) => { const el = _el(id); if (el && v) el.value = v; };
    setColor('colorCandleUp', s.colorCandleUp);
    setColor('colorCandleDown', s.colorCandleDown);
    setColor('colorChartBg', s.colorChartBg);
    setColor('colorVolumeUp', s.colorVolumeUp);
    setColor('colorVolumeDown', s.colorVolumeDown);
    setColor('colorGrid', s.colorGrid);

    if (s.tools) {
        for (const tool of TOOLS) {
            const cfg = s.tools[tool] || {};
            const k = toolKey(tool);
            setColor('color' + k, cfg.color);
            const th = _el('thickness' + k); if (th && cfg.thickness) th.value = String(cfg.thickness);
            const op = _el('opacity' + k); if (op && cfg.opacity !== undefined) op.value = cfg.opacity;
            const opVal = _el('opacityVal' + k); if (opVal) opVal.textContent = (cfg.opacity !== undefined ? cfg.opacity : 100) + ' %';
            setLineStyle(tool, cfg.lineStyle);
        }
    }
    syncHexInputs();
    _chartSettingsCache = s;
    if (typeof applyChartSettingsToChart === 'function') applyChartSettingsToChart(s);
}

function syncHexInputs() {
    document.querySelectorAll('input[type="color"]').forEach(colorEl => {
        const hexId = 'hex' + colorEl.id.charAt(0).toUpperCase() + colorEl.id.slice(1);
        const hexEl = _el(hexId);
        if (hexEl) hexEl.value = colorEl.value.toUpperCase();
    });
}

function applyPreset(name) {
    const p = PRESET_COLORS[name];
    if (!p) return;
    for (const key in p) {
        const colorEl = _el(key);
        if (colorEl) colorEl.value = p[key];
        const hexEl = _el('hex' + key.charAt(0).toUpperCase() + key.slice(1));
        if (hexEl) hexEl.value = p[key].toUpperCase();
    }
    document.querySelectorAll('.preset').forEach(b => b.classList.toggle('active', b.dataset.preset === name));
}

function getCookie(name) {
    const m = document.cookie.match(new RegExp('(^|; )' + name + '=([^;]*)'));
    return m ? decodeURIComponent(m[2]) : null;
}

async function saveChartSettings() {
    const s = collectChartSettings();
    // Apply locally to the open chart immediately (independent of network),
    // then persist in the background.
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
        } else {
            console.warn('saveChartSettings: server responded', res.status);
        }
    } catch (e) {
        console.error('saveChartSettings error:', e);
    }
}

function scheduleSave() {
    clearTimeout(_chartSettingsSaveTimer);
    _chartSettingsSaveTimer = setTimeout(saveChartSettings, 500);
}

function initHexSync() {
    document.querySelectorAll('input[type="color"]').forEach(colorEl => {
        const hexId = 'hex' + colorEl.id.charAt(0).toUpperCase() + colorEl.id.slice(1);
        const hexEl = _el(hexId);
        if (hexEl) {
            colorEl.addEventListener('input', () => { hexEl.value = colorEl.value.toUpperCase(); });
            hexEl.addEventListener('change', () => {
                if (/^#[0-9a-fA-F]{6}$/.test(hexEl.value)) colorEl.value = hexEl.value;
            });
        }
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
            if (valEl) valEl.textContent = el.value + ' %';
            scheduleSave();
        });
    });

    tab.querySelectorAll('.line-type').forEach(btn => {
        btn.addEventListener('click', () => {
            const group = btn.closest('.line-types');
            if (group) {
                group.querySelectorAll('.line-type').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
            }
            scheduleSave();
        });
    });

    tab.querySelectorAll('.preset').forEach(btn => {
        btn.addEventListener('click', () => {
            applyPreset(btn.dataset.preset);
            scheduleSave();
        });
    });

    const resetBtn = _el('resetColorsBtn');
    if (resetBtn) {
        resetBtn.addEventListener('click', () => {
            applyPreset('default');
            scheduleSave();
        });
    }
}

async function loadChartSettings() {
    try {
        const res = await fetch('/api/chart-settings/');
        if (!res.ok) throw new Error('Failed');
        const data = await res.json();
        _chartSettingsCache = deepMerge(CHART_DEFAULT_SETTINGS, data.settings || {});
        applySettingsToUI(_chartSettingsCache);
    } catch (e) {
        console.error('loadChartSettings error:', e);
        applySettingsToUI(CHART_DEFAULT_SETTINGS);
    }
}

function initChartSettings() {
    // wire showVolumeHistogram/showGrid toggles if present
    const vol = _el('showVolumeHistogram');
    if (vol) vol.addEventListener('change', scheduleSave);
    const grid = _el('showGrid');
    if (grid) grid.addEventListener('change', scheduleSave);
    initHexSync();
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
window.getChartSettings = () => _chartSettingsCache || CHART_DEFAULT_SETTINGS;
