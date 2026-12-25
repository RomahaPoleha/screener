// ==========================================
// settings.js — НАСТРОЙКИ
// Открытие/применение модалки, вкладки, карточки скальпа
// ==========================================
// ==========================================
// ВКЛАДКИ НАСТРОЕК
// ==========================================

// Флаг: настройки скальпа изменены в модалке, но ещё не применены кнопкой "Применить"
let scalpSettingsPending = false;
// Debounce для сохранения настроек скальпа (защита от частых кликов переключателей)
let scalpSaveTimer = null;
function initSettingsTabs() {
    var nav = document.querySelector('.settings-nav');
    if (!nav) return;
    // удаляем старый обработчик, если был
    if (nav._settingsTabHandler) {
        nav.removeEventListener('click', nav._settingsTabHandler);
    }
    nav._settingsTabHandler = function(e) {
        var tab = e.target.closest('.settings-nav-item');
        if (!tab) return;
        document.querySelectorAll('.settings-nav-item').forEach(function(t) { t.classList.remove('active'); });
        document.querySelectorAll('.settings-tab-content').forEach(function(c) { c.classList.remove('active'); });
        tab.classList.add('active');
        var target = document.getElementById('tab-' + tab.dataset.tab);
        if (target) target.classList.add('active');
    };
    nav.addEventListener('click', nav._settingsTabHandler);
}
// ==========================================
// ОТКРЫТИЕ МОДАЛКИ НАСТРОЕК
// ==========================================
function openSettingsModal() {
initSettingsTabs();
document.querySelectorAll('.settings-tab-content').forEach(c => c.classList.remove('active'));
const firstTab = document.querySelector('.settings-nav-item[data-tab="display"]');
const firstContent = document.getElementById('tab-display');
if (firstTab) firstTab.classList.add('active');
if (firstContent) firstContent.classList.add('active');
const volHist = document.getElementById('showVolumeHistogram');
if (volHist) volHist.checked = volumeHistogramEnabled;
const drawTools = document.getElementById('showDrawingTools');
if (drawTools) drawTools.checked = showDrawingTools;
const gridToggle = document.getElementById('showGrid');
if (gridToggle) gridToggle.checked = (typeof gridEnabled !== 'undefined' ? gridEnabled : true);
const reconToggle = document.getElementById('reconPanelToggle');
if (reconToggle) {
    reconToggle.checked = reconEnabled;
    renderReconSettings();
}
renderScalpCards();
const priceImpulseThr = document.getElementById('priceImpulseThreshold');
const priceImpulseWin = document.getElementById('priceImpulseWindow');
if (priceImpulseThr) {
    const minThr = (priceImpulseWindow >= 300) ? 5 : 3;
    priceImpulseThr.min = minThr;
    priceImpulseThr.value = Math.max(minThr, Math.min(20, priceImpulseThreshold));
}
if (priceImpulseWin) priceImpulseWin.value = priceImpulseWindow;
const soundCheckbox = document.getElementById('soundToggleModal');
if (soundCheckbox) soundCheckbox.checked = soundEnabled;
const volAlertToggle = document.getElementById('volumeAlertToggle');
if (volAlertToggle) volAlertToggle.checked = volumeAlertEnabled;
const beepSlider = document.getElementById('alertBeepVolume');
if (beepSlider) beepSlider.value = alertBeepVolume;
const hourSlider = document.getElementById('hourSoundVolume');
if (hourSlider) hourSlider.value = hourSoundVolume;
const tigerCb = document.getElementById('tigerLinkEnabled');
if (tigerCb) tigerCb.checked = (typeof tigerIsEnabled === 'function') ? tigerIsEnabled() : false;
const tigerAutoCb = document.getElementById('tigerAutoLinkEnabled');
  if (tigerAutoCb) tigerAutoCb.checked = (typeof tigerIsAutoLinkEnabled === 'function') ? tigerIsAutoLinkEnabled() : false;
  // Рендер слотов групп
  if (typeof renderTigerAutoLinkGroups === 'function') renderTigerAutoLinkGroups();
  // Tiger group cooldown
  const tigerCooldown = document.getElementById('tigerGroupCooldown');
  if (tigerCooldown && typeof tigerGetGroupCooldownMs === 'function') {
    tigerCooldown.value = Math.round(tigerGetGroupCooldownMs() / 1000);
  }
  const tradesCb = document.getElementById('showTradesBtnToggle');
if (tradesCb) tradesCb.checked = (window.appSettings && window.appSettings.menu && window.appSettings.menu.tradesBtn !== false);
const densCb = document.getElementById('showDensitiesBtnToggle');
if (densCb) densCb.checked = (window.appSettings && window.appSettings.menu && window.appSettings.menu.densitiesBtn !== false);
const modal = new bootstrap.Modal(document.getElementById('settingsModal'));
modal.show();
    const medianCb = document.getElementById('showMedianChannel');
    if (medianCb) medianCb.checked = (window.appSettings && window.appSettings.tools && window.appSettings.tools.channel) ? (window.appSettings.tools.channel.showMedian === true) : false;
}
// ==========================================
// ПРИМЕНЕНИЕ НАСТРОЕК
// ==========================================
function openSupportModal() {
    openSettingsModal();
    const tab = document.querySelector('.settings-nav-item[data-tab="about"]');
    if (tab) tab.click();
}
function applySettings() {
    const s = window.appSettings || {};
    const tradesCb = document.getElementById('showTradesBtnToggle');
    if (tradesCb) s.menu = s.menu || {}; s.menu.tradesBtn = tradesCb.checked;
    const densCb = document.getElementById('showDensitiesBtnToggle');
    if (densCb) s.menu = s.menu || {}; s.menu.densitiesBtn = densCb.checked;
    var tradesBtnEl = document.getElementById('tradesBtn');
    var densBtnEl = document.getElementById('densitiesBtn');
    if (tradesBtnEl) tradesBtnEl.style.display = (s.menu && s.menu.tradesBtn !== false) ? '' : 'none';
    if (densBtnEl) densBtnEl.style.display = (s.menu && s.menu.densitiesBtn !== false) ? '' : 'none';
    volumeHistogramEnabled = s.display && s.display.volumeHistogram !== false;
    if (volumeSeries) volumeSeries.applyOptions({ visible: volumeHistogramEnabled });
    const deltaHist = document.getElementById('showDeltaHistogram');
    if (deltaHist) {
        deltaEnabled = deltaHist.checked;
        if (deltaSeries) deltaSeries.applyOptions({ visible: deltaEnabled });
    }
    showDrawingTools = s.display && s.display.drawingTools !== false;
    if (els && els.drawingToolsPanel) {
        els.drawingToolsPanel.style.display = showDrawingTools ? 'flex' : 'none';
    }
    const gridToggle = document.getElementById('showGrid');
    if (gridToggle) {
        gridEnabled = s.display && s.display.showGrid !== false;
        if (chart) {
            chart.applyOptions({ grid: { vertLines: { color: '#1f1f1f', visible: gridEnabled }, horzLines: { color: '#1f1f1f', visible: gridEnabled } } });
        }
    }
    const reconToggle = document.getElementById('reconPanelToggle');
    if (reconToggle) {
        reconEnabled = s.recon && s.recon.enabled !== false;
        for (const ex of RECON_EXCHANGES) {
            const f = document.getElementById(`reconMinF_${ex.id}`);
            const s2 = document.getElementById(`reconMinS_${ex.id}`);
            const isAlpha = ex.id === 'binance_alpha';
            const minAllowed = isAlpha ? 1000 : 10000;
            if (isAlpha) {
                if (f) reconMinVolumes[ex.id].spot = Math.max(minAllowed, parseInt(f.value) || minAllowed);
                reconMinVolumes[ex.id].futures = 0;
            } else {
                if (f) reconMinVolumes[ex.id].futures = Math.max(minAllowed, parseInt(f.value) || minAllowed);
                if (s2) reconMinVolumes[ex.id].spot = Math.max(minAllowed, parseInt(s2.value) || minAllowed);
            }
        }
        s.recon = s.recon || {}; s.recon.minVolumes = reconMinVolumes;
    }
    // Применяем настройки скальпа (едино для всех бирж, включая Alpha)
    EXCHANGES_CONFIG.forEach(ex => {
        const enabledCheckbox = document.getElementById(`scalp-${ex.id}-toggle`);
        const isAlpha = ex.id === 'binance_alpha';
        if (!scalpExchanges[ex.id]) {
            scalpExchanges[ex.id] = { enabled: false, markets: { futures: false, spot: false }, minVolumeFutures: SCALP_THRESHOLDS.futures, minVolumeSpot: isAlpha ? SCALP_THRESHOLDS.alpha : SCALP_THRESHOLDS.spot };
        }
        scalpExchanges[ex.id].enabled = enabledCheckbox ? enabledCheckbox.checked : false;
        const fCheckbox = document.getElementById(`scalp-${ex.id}-f`);
        const sCheckbox = document.getElementById(`scalp-${ex.id}-s`);
        const fInput = document.getElementById(`scalp-${ex.id}-fv`);
        const sInput = document.getElementById(`scalp-${ex.id}-sv`);
        scalpExchanges[ex.id].markets.futures = fCheckbox ? fCheckbox.checked : false;
        scalpExchanges[ex.id].markets.spot = sCheckbox ? sCheckbox.checked : false;
        const minF = SCALP_THRESHOLDS.futures;
        const minS = isAlpha ? SCALP_THRESHOLDS.alpha : SCALP_THRESHOLDS.spot;
        scalpExchanges[ex.id].minVolumeFutures = fInput ? Math.max(minF, parseInt(fInput.value) || minF) : minF;
        scalpExchanges[ex.id].minVolumeSpot = sInput ? Math.max(minS, parseInt(sInput.value) || minS) : minS;
    });
    s.scalp = s.scalp || {}; s.scalp.minVolumes = scalpExchanges;
    scalpEnabled = Object.values(scalpExchanges).some(cfg => cfg.enabled && (cfg.markets.futures || cfg.markets.spot));
    if (currentSymbol && candleSeries) {
        clearScalpLines();
        previousScalpData = {};
    }
    if (currentSymbol) {
        if (scalpEnabled) startScalpUpdates(currentSymbol);
        else {
            if (scalpUpdateTimer) { clearInterval(scalpUpdateTimer); scalpUpdateTimer = null; }
        }
    }
    scalpSettingsPending = false;
    const volAlertToggle = document.getElementById('volumeAlertToggle');
    if (volAlertToggle) {
        volumeAlertEnabled = volAlertToggle.checked;
        s.alerts = s.alerts || {}; s.alerts.impulse = s.alerts.impulse || {}; s.alerts.impulse.enabled = volumeAlertEnabled;
    }
    const beepSlider = document.getElementById('alertBeepVolume');
    if (beepSlider) {
        alertBeepVolume = parseFloat(beepSlider.value);
        s.alerts = s.alerts || {}; s.alerts.impulse = s.alerts.impulse || {}; s.alerts.impulse.volume = alertBeepVolume;
    }
    const hourSlider = document.getElementById('hourSoundVolume');
    if (hourSlider) {
        hourSoundVolume = parseFloat(hourSlider.value);
        s.alerts = s.alerts || {}; s.alerts.hourly = s.alerts.hourly || {}; s.alerts.hourly.volume = hourSoundVolume;
    }
    const soundToggle = document.getElementById('soundToggleModal');
    if (soundToggle) {
        s.alerts = s.alerts || {}; s.alerts.hourly = s.alerts.hourly || {}; s.alerts.hourly.enabled = soundToggle.checked;
    }
    // Median line for channel
    const medianCbApply = document.getElementById('showMedianChannel');
    if (medianCbApply) {
        if (!s.tools) s.tools = {};
        if (!s.tools.channel) s.tools.channel = {};
        s.tools.channel.showMedian = medianCbApply.checked;
    }
    // Сохраняем в БД
    if (typeof window.saveChartSettings === 'function') {
        window.saveChartSettings(true);
    }
    // Сохраняем настройки авто-линковки Tiger
    const tigerAutoCb = document.getElementById('tigerAutoLinkEnabled');
    if (tigerAutoCb && typeof tigerSetAutoLinkEnabled === 'function') tigerSetAutoLinkEnabled(tigerAutoCb.checked);
    if (typeof saveTigerAutoLinkGroups === 'function') saveTigerAutoLinkGroups();
    const tigerCooldown = document.getElementById('tigerGroupCooldown');
    if (tigerCooldown && typeof tigerSetGroupCooldownMs === 'function') {
        const secs = parseInt(tigerCooldown.value, 10);
        if (!isNaN(secs) && secs >= 1 && secs <= 180) tigerSetGroupCooldownMs(secs * 1000);
    }
    const modalInstance = bootstrap.Modal.getInstance(document.getElementById('settingsModal'));
    if (modalInstance) {
        modalInstance.hide();
    }
    updateAlertHistoryVisibility();
}

if (currentSymbol) {
    if (reconEnabled) startReconUpdates(currentSymbol);
    else stopReconUpdates();
}
// Управление импульсом (ИСПРАВЛЕНО: добавлен window.)
if (volumeAlertEnabled) {
    if (!window.impulsePollingEnabled) {
        startImpulseWebSocket();
    }
} else {
    if (window.impulsePollingEnabled) {
        stopImpulseWebSocket();
    }
}
// ==========================================
// КАРТОЧКИ SCALP В НАСТРОЙКАХ
// ==========================================
function renderScalpCards() {
const container = document.getElementById('scalpExchangesContainer');
if (!container) return;
container.innerHTML = EXCHANGES_CONFIG.map(ex => {
const isAlpha = ex.id === 'binance_alpha';
const cfg = scalpExchanges[ex.id] || { enabled: false, markets: { futures: false, spot: false }, minVolumeFutures: SCALP_THRESHOLDS.futures, minVolumeSpot: isAlpha ? SCALP_THRESHOLDS.alpha : SCALP_THRESHOLDS.spot };
const isEnabled = cfg.enabled !== false;
const fEnabled = cfg.markets && cfg.markets.futures;
const sEnabled = cfg.markets && cfg.markets.spot;
const fVol = cfg.minVolumeFutures || SCALP_THRESHOLDS.futures;
const sVol = cfg.minVolumeSpot || (isAlpha ? SCALP_THRESHOLDS.alpha : SCALP_THRESHOLDS.spot);

// Alpha — только один рынок (Spot), остальные — S + F (как в Recon)
const controlsHtml = isAlpha
  ? `<span style="font-size:11px;color:#94a3b8;min-width:10px;">S:</span>
      <input type="number" id="scalp-${ex.id}-sv" value="${sVol}" min="${SCALP_THRESHOLDS.alpha}" step="1000"
        oninput="this.value=Math.max(parseInt(this.min)||0, parseInt(this.value)||parseInt(this.min)||0)"
        style="width:70px;background:#1e293b;border:1px solid #475569;color:#fff;padding:4px 6px;border-radius:3px;font-size:12px;"
        ${!sEnabled ? 'disabled' : ''}>
      <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:12px;color:#e2e8f0;">
        <input type="checkbox" id="scalp-${ex.id}-s" ${sEnabled ? 'checked' : ''}
          style="accent-color:#f59e0b;width:14px;height:14px;"
          onchange="document.getElementById('scalp-${ex.id}-sv').disabled = !this.checked">
        <span>S</span>
      </label>
      <span style="width:121px;display:inline-block;"></span>`
  : `<span style="font-size:11px;color:#94a3b8;min-width:10px;">S:</span>
      <input type="number" id="scalp-${ex.id}-sv" value="${sVol}" min="${SCALP_THRESHOLDS.spot}" step="10000"
        oninput="this.value=Math.max(parseInt(this.min)||0, parseInt(this.value)||parseInt(this.min)||0)"
        style="width:70px;background:#1e293b;border:1px solid #475569;color:#fff;padding:4px 6px;border-radius:3px;font-size:12px;"
        ${!sEnabled ? 'disabled' : ''}>
      <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:12px;color:#e2e8f0;">
        <input type="checkbox" id="scalp-${ex.id}-s" ${sEnabled ? 'checked' : ''}
          style="accent-color:#f59e0b;width:14px;height:14px;"
          onchange="document.getElementById('scalp-${ex.id}-sv').disabled = !this.checked">
        <span>S</span>
      </label>
      <span style="font-size:11px;color:#94a3b8;min-width:10px;">F:</span>
      <input type="number" id="scalp-${ex.id}-fv" value="${fVol}" min="${SCALP_THRESHOLDS.futures}" step="10000"
        oninput="this.value=Math.max(parseInt(this.min)||0, parseInt(this.value)||parseInt(this.min)||0)"
        style="width:70px;background:#1e293b;border:1px solid #475569;color:#fff;padding:4px 6px;border-radius:3px;font-size:12px;"
        ${!fEnabled ? 'disabled' : ''}>
      <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:12px;color:#e2e8f0;">
        <input type="checkbox" id="scalp-${ex.id}-f" ${fEnabled ? 'checked' : ''}
          style="accent-color:#f59e0b;width:14px;height:14px;"
          onchange="document.getElementById('scalp-${ex.id}-fv').disabled = !this.checked">
        <span>F</span>
      </label>`;

return `<div style="display:flex;align-items:center;gap:6px;">
  <img src="https://www.google.com/s2/favicons?domain=${ex.domain}&sz=32" onerror="this.style.display='none'" style="width:16px;height:16px;border-radius:2px;flex-shrink:0;">
  <span style="font-weight:600;font-size:12px;color:${ex.color};width:35px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:inline-block;">${ex.label}</span>
  <div style="display:flex;align-items:center;gap:6px;">${controlsHtml}</div>
  <label style="position:relative;display:inline-block;width:36px;height:20px;cursor:pointer;" title="Enable/Disable ${ex.name}">
    <input type="checkbox" id="scalp-${ex.id}-toggle" ${isEnabled ? 'checked' : ''}
      style="opacity:0;width:0;height:0;"
      onchange="toggleScalpExchange('${ex.id}', this.checked)">
    <span style="position:absolute;top:0;left:0;right:0;bottom:0;background:${isEnabled ? '#f59e0b' : '#475569'};border-radius:20px;transition:.3s;">
      <span style="position:absolute;height:14px;width:14px;left:3px;bottom:3px;background:#ffffff;border-radius:50%;transition:.3s;transform:${isEnabled ? 'translateX(16px)' : 'translateX(0)'};"></span>
    </span>
  </label>
</div>`;
}).join('');
}

function toggleScalpExchange(exchangeId, enabled) {
    if (!scalpExchanges[exchangeId]) {
        scalpExchanges[exchangeId] = { enabled: false, markets: { futures: false, spot: false }, minVolumeFutures: 50000, minVolumeSpot: 10000 };
    }
    scalpExchanges[exchangeId].enabled = enabled;
    window.appSettings = window.appSettings || {};
    window.appSettings.scalp = window.appSettings.scalp || {};
    window.appSettings.scalp.minVolumes = scalpExchanges;
    clearTimeout(scalpSaveTimer);
    scalpSaveTimer = setTimeout(() => {
        if (typeof window.saveChartSettings === 'function') {
            window.saveChartSettings();
        }
    }, 300);

    const isAlpha = exchangeId === 'binance_alpha';
    const fCheckbox = document.getElementById(`scalp-${exchangeId}-f`);
    const fInput = document.getElementById(`scalp-${exchangeId}-fv`);
    const sCheckbox = document.getElementById(`scalp-${exchangeId}-s`);
    const sInput = document.getElementById(`scalp-${exchangeId}-sv`);

    if (fCheckbox) fCheckbox.disabled = !enabled;
    if (sCheckbox) sCheckbox.disabled = !enabled;
    if (!enabled) {
        if (fInput) fInput.disabled = true;
        if (sInput) sInput.disabled = true;
    } else {
        if (fInput) fInput.disabled = isAlpha ? true : !fCheckbox.checked;
        if (sInput) sInput.disabled = false;
    }

    renderScalpCards();
    scalpSettingsPending = true;
    // applyScalpSettingsSilent() убран — настройки скальпа применяются только по кнопке "Применить" в applySettings()
}

function applyScalpSettingsSilent() {
    scalpEnabled = Object.values(scalpExchanges).some(cfg => cfg.enabled && (cfg.markets.futures || cfg.markets.spot));

    if (currentSymbol && candleSeries) {
        clearScalpLines();
        previousScalpData = {};
    }
    if (currentSymbol) {
        if (scalpEnabled) startScalpUpdates(currentSymbol);
        else {
            if (scalpUpdateTimer) { clearInterval(scalpUpdateTimer); scalpUpdateTimer = null; }
        }
    }
}
// ==========================================
// TIGER AUTO-LINK GROUPS (round-robin слоты)
// ==========================================
const TIGER_GROUP_OPTIONS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('').concat(Array.from({length:19}, (_,i) => String(i)));

function renderTigerAutoLinkGroups() {
    const container = document.getElementById('tigerAutoLinkGroups');
    if (!container) return;
    const groups = (typeof tigerGetAutoLinkGroups === 'function') ? tigerGetAutoLinkGroups() : ['A'];
    container.innerHTML = '';
    groups.forEach((g, idx) => {
        const row = document.createElement('div');
        row.style.display = 'flex';
        row.style.gap = '6px';
        row.style.alignItems = 'center';
        const sel = document.createElement('select');
        sel.className = 'tiger-auto-group';
        sel.dataset.index = idx;
        sel.style.background = '#0f0f0f';
        sel.style.border = '1px solid #444';
        sel.style.color = '#fff';
        sel.style.padding = '4px 8px';
        sel.style.fontSize = '12px';
        // опции, исключая уже выбранные в других слотах
        const used = groups.filter((_, i) => i !== idx);
        TIGER_GROUP_OPTIONS.forEach(opt => {
            if (used.indexOf(opt) !== -1) return;
            const o = document.createElement('option');
            o.value = opt;
            o.textContent = opt;
            if (opt === g) o.selected = true;
            sel.appendChild(o);
        });
        sel.addEventListener('change', saveTigerAutoLinkGroups);
        const rm = document.createElement('button');
        rm.type = 'button';
        rm.textContent = '×';
        rm.style.background = '#2a2a2a';
        rm.style.border = '1px solid #444';
        rm.style.color = '#fff';
        rm.style.cursor = 'pointer';
        rm.style.padding = '2px 8px';
        rm.addEventListener('click', () => {
            const cur = (typeof tigerGetAutoLinkGroups === 'function') ? tigerGetAutoLinkGroups() : [];
            cur.splice(idx, 1);
            if (typeof tigerSetAutoLinkGroups === 'function') tigerSetAutoLinkGroups(cur.length ? cur : ['A']);
            renderTigerAutoLinkGroups();
        });
        row.appendChild(sel);
        row.appendChild(rm);
        container.appendChild(row);
    });
    // кнопка "+" видимость
    const addBtn = document.getElementById('tigerAutoLinkAdd');
    if (addBtn) addBtn.style.display = groups.length >= 5 ? 'none' : '';
}

function saveTigerAutoLinkGroups() {
    const sels = document.querySelectorAll('.tiger-auto-group');
    const arr = [];
    sels.forEach(s => arr.push(s.value));
    if (typeof tigerSetAutoLinkGroups === 'function') tigerSetAutoLinkGroups(arr.length ? arr : ['A']);
}

// wiring
document.addEventListener('DOMContentLoaded', () => {
    const addBtn = document.getElementById('tigerAutoLinkAdd');
    if (addBtn) {
        addBtn.addEventListener('click', () => {
            const cur = (typeof tigerGetAutoLinkGroups === 'function') ? tigerGetAutoLinkGroups() : [];
            if (cur.length >= 5) return;
            const used = new Set(cur);
            let next = TIGER_GROUP_OPTIONS.find(o => !used.has(o)) || 'A';
            cur.push(next);
            if (typeof tigerSetAutoLinkGroups === 'function') tigerSetAutoLinkGroups(cur);
            renderTigerAutoLinkGroups();
        });
    }
    const autoCb = document.getElementById('tigerAutoLinkEnabled');
    if (autoCb) {
        autoCb.addEventListener('change', () => {
            if (typeof tigerSetAutoLinkEnabled === 'function') tigerSetAutoLinkEnabled(autoCb.checked);
        });
    }
});
