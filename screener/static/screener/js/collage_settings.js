// ==========================================
// collage_settings.js — НАСТРОЙКИ КОЛЛАЖА
// ==========================================

let collageSettings = {};
try { collageSettings = JSON.parse(localStorage.getItem('collageSettings') || '{}'); } catch(e) { collageSettings = {}; }

function getCollageSettings() {
    return {
        loadBy: collageSettings.loadBy || 'price',
        toggleValue: collageSettings.toggleValue || 'up',
        group: collageSettings.group || 'all',
        frequency: collageSettings.frequency || 60,
        collage: collageSettings.collage || '4x4',
    };
}

function saveCollageSettings(s) {
    collageSettings = s;
    localStorage.setItem('collageSettings', JSON.stringify(s));
}

function toggleCollageSettings() {
    const panel = document.getElementById('collageSettingsPanel');
    const backdrop = document.getElementById('collageSettingsBackdrop');
    if (!panel) return;
    const open = panel.style.display === 'none' || panel.style.display === '';
    if (open) {
        const s = getCollageSettings();
        const rb = document.querySelector(`input[name="collageLoadBy"][value="${s.loadBy}"]`);
        if (rb) rb.checked = true;
        document.querySelectorAll('.collage-toggle-group').forEach(g => {
            g.querySelectorAll('.collage-toggle-btn').forEach(b => b.classList.remove('active'));
        });
        const groupMap = { price: 'cl_priceToggles', deals: 'cl_dealsToggles', volume: 'cl_volumeToggles' };
        if (groupMap[s.loadBy]) {
            const g = document.getElementById(groupMap[s.loadBy]);
            if (g) {
                const btn = g.querySelector(`[data-value="${s.toggleValue}"]`);
                if (btn) btn.classList.add('active');
            }
        }
        const grp = document.querySelector(`input[name="collageGroup"][value="${s.group}"]`);
        if (grp) grp.checked = true;
        const sl = document.getElementById('cl_freqSlider');
        if (sl) { sl.value = Math.max(40, Math.min(180, s.frequency || 60)); updateCollageSlider(); }
        const lay = document.querySelector(`input[name="collageLayout"][value="${s.collage}"]`);
        if (lay) lay.checked = true;
        if (backdrop) backdrop.style.display = 'block';
        panel.style.display = 'block';
    } else {
        panel.style.display = 'none';
        if (backdrop) backdrop.style.display = 'none';
    }
}

function closeCollageSettings() {
    const panel = document.getElementById('collageSettingsPanel');
    const backdrop = document.getElementById('collageSettingsBackdrop');
    if (panel) panel.style.display = 'none';
    if (backdrop) backdrop.style.display = 'none';
}

function updateCollageSlider() {
    const slider = document.getElementById('cl_freqSlider');
    const freqValue = document.getElementById('cl_freqValue');
    if (!slider || !freqValue) return;
    const val = parseInt(slider.value);
    const min = parseInt(slider.min);
    const max = parseInt(slider.max);
    const percent = ((val - min) / (max - min)) * 100;
    slider.style.background = `linear-gradient(to right, #f09020 0%, #f09020 ${percent}%, #333 ${percent}%, #333 100%)`;
    freqValue.textContent = val >= 60 ? (val % 60 === 0 ? (val/60) + ' мин' : val + ' сек') : val + ' сек';
}

function applyCollageSettings() {
    const loadBy = document.querySelector('input[name="collageLoadBy"]:checked')?.value || 'price';
    let toggleValue = null;
    const groupMap = { price: 'cl_priceToggles', deals: 'cl_dealsToggles', volume: 'cl_volumeToggles' };
    if (groupMap[loadBy]) {
        const g = document.getElementById(groupMap[loadBy]);
        const active = g?.querySelector('.collage-toggle-btn.active');
        if (active) toggleValue = active.dataset.value;
    }
    const group = document.querySelector('input[name="collageGroup"]:checked')?.value || 'all';
    const collage = document.querySelector('input[name="collageLayout"]:checked')?.value || '4x4';
    const frequency = parseInt(document.getElementById('cl_freqSlider')?.value || 30);
    const s = { loadBy, toggleValue, group, collage, frequency };
    saveCollageSettings(s);
    closeCollageSettings();
    // apply layout
    if (typeof changeCollageLayout === 'function') changeCollageLayout(collage);
    // start collage
    startCollageFromSettings();
}

function startCollageFromSettings() {
    const s = getCollageSettings();
    if (s.collage) { collageLayout = s.collage; try { localStorage.setItem('collageLayout', s.collage); } catch(e) {} }
    const symbols = getCollageSymbols(s);
    if (symbols.length < 1) return;
    if (typeof enterCollage === 'function') {
        enterCollage(symbols, s.group === 'all' ? null : s.group);
    }
}

function getCollageSymbols(s) {
    s = s || getCollageSettings();
    let list = (typeof allCoins !== 'undefined') ? [...allCoins] : [];
    // filter by group
    if (s.group && s.group !== 'all') {
        const filtered = list.filter(c => (typeof coinColors !== 'undefined') && coinColors[c.symbol] === s.group);
        if (filtered.length > 0) list = filtered;
    }
    // sort
    const dir = (s.toggleValue === 'down' || s.toggleValue === 'less') ? 'asc' : 'desc';
    let keyFn = (c) => c.change ?? 0;
    if (s.loadBy === 'deals') keyFn = (c) => c.deals ?? 0;
    else if (s.loadBy === 'volume') keyFn = (c) => c.volume ?? 0;
    else if (s.loadBy === 'natru1') keyFn = (c) => (typeof natrData !== 'undefined' ? (natrData[c.symbol]?.natr_1m30 ?? -1) : -1);
    else if (s.loadBy === 'natru5') keyFn = (c) => (typeof natrData !== 'undefined' ? (natrData[c.symbol]?.natr_5m14 ?? -1) : -1);
    else keyFn = (c) => c.change ?? 0;

    list.sort((a, b) => {
        const va = keyFn(a), vb = keyFn(b);
        return dir === 'desc' ? vb - va : va - vb;
    });

    const layout = s.collage || '4x4';
    const parts = layout.split('x');
    const n = (parseInt(parts[0]) || 2) * (parseInt(parts[1]) || 2);
    return list.slice(0, n).map(c => c.symbol);
}

document.addEventListener('click', (e) => {
    const panel = document.getElementById('collageSettingsPanel');
    const backdrop = document.getElementById('collageSettingsBackdrop');
    const btn = document.getElementById('collageSettingsBtn');
    if (!panel || panel.style.display === 'none') return;
    if (panel.contains(e.target)) return;
    if (btn && btn.contains(e.target)) return;
    if (backdrop && backdrop.contains(e.target)) return;
    panel.style.display = 'none';
    if (backdrop) backdrop.style.display = 'none';
});
document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.collage-toggle-group').forEach(group => {
        group.querySelectorAll('.collage-toggle-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                group.querySelectorAll('.collage-toggle-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
            });
        });
    });
    const sl = document.getElementById('cl_freqSlider');
    if (sl) { sl.addEventListener('input', updateCollageSlider); updateCollageSlider(); }
});

// openCollageSettings entry (called from button)
function openCollageSettings() {
    toggleCollageSettings();
}

// keep openCollage working? redirect to settings
const _origOpenCollage = (typeof openCollage === 'function') ? openCollage : null;