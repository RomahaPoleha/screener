// ==========================================
// scalp.js — SCALP (ПЛОТНОСТИ С БИРЖ)
// Загрузка через /api/scalp/, отрисовка линий, настройки бирж
// ==========================================
// --- Переменные состояния ---
let scalpLines = [];

function getDensityLineRange() {
    const data = window.candleData || (candleSeries ? candleSeries.data() : []);
    if (!data || data.length < 2) return null;
    const last = data[data.length - 1].time;
    const prev = data[data.length - 2].time;
    const bar = Math.max(1, last - prev);
    return { from: last - 2 * bar, to: last + bar };
}

function getDensityVisibleRange() {
    if (!chart) return null;
    const vr = chart.timeScale().getVisibleRange();
    if (!vr) return null;
    const from = typeof vr.from === 'number' ? vr.from : null;
    const to = typeof vr.to === 'number' ? vr.to : null;
    if (from === null || to === null) return null;
    const bar = Math.max(1, (to - from) / 20);
    return { from: Math.round(to - 2 * bar), to: Math.round(to + bar) };
}

function updateScalpLinePositions() {
    const range = getDensityVisibleRange();
    if (!range) return;
    scalpLines.forEach(item => {
        if (!item.series) return;
        const rgb = item.rgb;
        const baseAlpha = item.baseAlpha;
        const price = item.price;
        const steps = 16;
        const pts = [];
        for (let i = 0; i <= steps; i++) {
            const t = Math.round(range.from + (range.to - range.from) * (i / steps));
            const frac = i / steps;
            const fadeEnd = 0.35;
            let a = 1;
            if (frac < fadeEnd) a = frac / fadeEnd;
            pts.push({ time: t, value: price, color: `rgba(${rgb}, ${baseAlpha * a})` });
        }
        const uniq = [];
        const seen = new Set();
        for (const p of pts) {
            if (seen.has(p.time)) continue;
            seen.add(p.time);
            uniq.push(p);
        }
        item.series.setData(uniq);
    });
}
let scalpEnabled = false;
let scalpUpdateTimer = null;
let previousScalpData = {};
let scalpAbortController = null;
// Конфигурация бирж — берётся из densities.js (загружается раньше, доступна глобально)
// Текущие настройки каждой биржи
let scalpExchanges = {
binance: { enabled: true, markets: { futures: true, spot: false }, minVolumeFutures: 50000, minVolumeSpot: 10000 },
bybit:   { enabled: true, markets: { futures: true, spot: false }, minVolumeFutures: 50000, minVolumeSpot: 10000 },
okx:     { enabled: true, markets: { futures: true, spot: false }, minVolumeFutures: 50000, minVolumeSpot: 10000 },
gate:    { enabled: true, markets: { futures: true, spot: true },  minVolumeFutures: 50000, minVolumeSpot: 10000 },
mexc:    { enabled: true, markets: { futures: true, spot: true },  minVolumeFutures: 50000, minVolumeSpot: 10000 },
bitget:  { enabled: true, markets: { futures: true, spot: true },  minVolumeFutures: 50000, minVolumeSpot: 10000 },
binance_alpha: { enabled: true, markets: { futures: false, spot: true }, minVolumeFutures: 50000, minVolumeSpot: 1000 },
};
// Миграция любого старого формата + подхват сохранённых значений
try {
const saved = JSON.parse(localStorage.getItem('scalpExchanges') || 'null');
if (saved && typeof saved === 'object') {
for (const id of Object.keys(scalpExchanges)) {
const s = saved[id];
if (!s) continue;
if (typeof s === 'boolean') {
scalpExchanges[id].enabled = s;
} else if (typeof s === 'object') {
scalpExchanges[id].enabled = s.enabled !== false;
if (s.markets) {
scalpExchanges[id].markets.futures = !!s.markets.futures;
scalpExchanges[id].markets.spot    = !!s.markets.spot;
}
if (Number(s.minVolumeFutures) > 0) scalpExchanges[id].minVolumeFutures = Number(s.minVolumeFutures);
if (Number(s.minVolumeSpot)    > 0) scalpExchanges[id].minVolumeSpot    = Number(s.minVolumeSpot);
}
}
}
} catch(e) { console.warn('⚠️ scalpExchanges повреждён'); }
// Вычисляем scalpEnabled при загрузке
scalpEnabled = Object.values(scalpExchanges).some(cfg => cfg.enabled && (cfg.markets.futures || cfg.markets.spot));
// ==========================================
// ЗАГРУЗКА ПЛОТНОСТЕЙ
// ==========================================
async function loadScalpDensities(symbol) {
const requestSymbol = symbol;
if (!candleSeries || isScalpLoading) return;
if (!scalpEnabled) {
if (scalpLines.length > 0) clearScalpLines();
previousScalpData = {};
return;
}
// Отменяем предыдущий in-flight запрос
if (scalpAbortController) {
scalpAbortController.abort();
}
scalpAbortController = new AbortController();
const signal = scalpAbortController.signal;
isScalpLoading = true;
try {
if (currentSymbol !== requestSymbol) return;
const loadList = [];
const activeKeys = new Set();
for (const exId in scalpExchanges) {
const ex = scalpExchanges[exId];
if (!ex.enabled) continue;
if (ex.markets.futures) {
loadList.push({ exchange: exId, market: 'futures', minVol: ex.minVolumeFutures });
activeKeys.add(`${exId}|futures`);
}
if (ex.markets.spot) {
loadList.push({ exchange: exId, market: 'spot', minVol: ex.minVolumeSpot });
activeKeys.add(`${exId}|spot`);
}
}
if (loadList.length === 0) {
if (scalpLines.length > 0) clearScalpLines();
previousScalpData = {};
return;
}
if (currentSymbol !== requestSymbol) return;
for (const key in previousScalpData) {
if (!activeKeys.has(key)) delete previousScalpData[key];
}
const allNewData = {};
let hasChanges = false;
// Параллельная загрузка всех бирж/рынков
const fetchPromises = loadList.map(item => {
const key = `${item.exchange}|${item.market}`;
return (async () => {
if (currentSymbol !== requestSymbol) return;
try {
const res = await fetch(`/api/scalp/${symbol}/?min_volume=${item.minVol}&market=${item.market}&limit=50`, { signal });
if (currentSymbol !== requestSymbol) return;
if (!res.ok) return;
const data = await res.json();
if (currentSymbol !== requestSymbol) return;
const exchangeData = data.by_exchange?.[item.exchange] || [];
const filtered = exchangeData.filter(d => (d.age_seconds || 0) >= 180);
allNewData[key] = filtered;
} catch (e) {
if (e.name === 'AbortError') return;
console.error(`Scalp load error (${key}):`, e);
allNewData[key] = previousScalpData[key] || [];
}
})();
});
await Promise.all(fetchPromises);
if (currentSymbol !== requestSymbol) return;
if (currentSymbol !== requestSymbol) return;
for (const key in allNewData) {
const newData = allNewData[key];
const prevData = previousScalpData[key] || [];
const curSig = JSON.stringify(newData.map(d => ({ p: d.price, v: d.volume, s: d.side, e: d.exchange })));
const prevSig = JSON.stringify(prevData.map(d => ({ p: d.price, v: d.volume, s: d.side, e: d.exchange })));
if (curSig !== prevSig) {
hasChanges = true;
previousScalpData[key] = newData;
}
}
if (Object.keys(previousScalpData).length !== activeKeys.size) hasChanges = true;
if (!hasChanges) return;
if (currentSymbol !== requestSymbol) return;
clearScalpLines();
for (const key in allNewData) {
const [exchange, market] = key.split('|');
const densities = allNewData[key];
const PREFIX = { binance: 'BI', bybit: 'BY', okx: 'OK', gate: 'G', mexc: 'MX', bitget: 'BG', binance_alpha: 'S' };
const exchangePrefix = PREFIX[exchange] || exchange.slice(0, 2).toUpperCase();
const marketSuffix = exchange === 'binance_alpha' ? 'A' : (market === 'futures' ? 'F' : 'S');
const prefix = `${exchangePrefix}-${marketSuffix}`;
densities.forEach(d => {
const ageSeconds = d.age_seconds || 0;
const ageText = formatAge(ageSeconds);
const volumeText = formatVolumeText(d.volume);
const volumeNum = parseFloat(d.volume) || 0;
const lineColor = volumeNum < 500000 ? 'rgba(251, 191, 36, 0.9)' : 'rgba(186, 85, 211, 0.9)';
const priceLine = candleSeries.createPriceLine({
    price: d.price, color: lineColor, lineWidth: 1, lineStyle: LightweightCharts.LineStyle.Solid,
    axisLabelVisible: true, axisLabelColor: '#000000', axisLabelBackgroundColor: lineColor,
    title: `${prefix} ${volumeText} ${ageText}`,
    lineVisible: false
});
let series = null;
const range = getDensityLineRange();
if (range && chart) {
    const rgb = volumeNum < 500000 ? '251, 191, 36' : '186, 85, 211';
    const baseAlpha = 0.9;
    const steps = 16;
    const pts = [];
    for (let i = 0; i <= steps; i++) {
        const t = Math.round(range.from + (range.to - range.from) * (i / steps));
        const frac = i / steps;
        const fadeEnd = 0.35;
        let a = 1;
        if (frac < fadeEnd) {
            a = frac / fadeEnd;
        }
        pts.push({ time: t, value: d.price, color: `rgba(${rgb}, ${baseAlpha * a})` });
    }
    const uniq = [];
    const seen = new Set();
    for (const p of pts) {
        if (seen.has(p.time)) continue;
        seen.add(p.time);
        uniq.push(p);
    }
    series = chart.addLineSeries({
        color: lineColor, lineWidth: 1, lineStyle: LightweightCharts.LineStyle.Solid,
        priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false
    });
    series.setData(uniq);
}
scalpLines.push({ priceLine, series, price: d.price, rgb, baseAlpha });
});
}
} catch (err) {
if (err.name === 'AbortError') return;
console.error('Scalp load error:', err);
} finally {
isScalpLoading = false;
}
}

function clearScalpLines() {
    scalpLines.forEach(item => {
        try { if (item.priceLine) candleSeries.removePriceLine(item.priceLine); } catch (e) {}
        try { if (item.series && chart) chart.removeSeries(item.series); } catch (e) {}
    });
    scalpLines = [];
}
function startScalpUpdates(symbol) {
if (scalpUpdateTimer) clearInterval(scalpUpdateTimer);
loadScalpDensities(symbol);
scalpUpdateTimer = setInterval(() => {
if (currentSymbol === symbol && scalpEnabled) loadScalpDensities(symbol);
}, 3000);
}
// ==========================================
// НАСТРОЙКИ SCALP (отдельная модалка)
// ==========================================
function openScalpSettingsModal() {
const container = document.getElementById('scalpExchangesContainer');
container.innerHTML = EXCHANGES_CONFIG.map(ex => {
const cfg = scalpExchanges[ex.id] || { enabled: false, markets: { futures: false, spot: false }, minVolumeFutures: 50000, minVolumeSpot: 10000 };
const isAlpha = ex.id === 'binance_alpha';
// Единый UI для всех бирж — всё активно
const marketsHtml = isAlpha
  ? `<div style="background:#1e293b; border:1px solid #475569; border-radius:4px; padding:10px;">
        <label style="display:flex; align-items:center; gap:6px; cursor:pointer; font-size:12px; color:#e2e8f0; margin-bottom:8px;">
          <input type="checkbox" id="scalpSpot_${ex.id}" ${cfg.markets.spot ? 'checked' : ''}
            style="accent-color:${ex.color}; width:14px; height:14px;">
          <span>Spot</span>
        </label>
        <label style="font-size:10px; color:#94a3b8; display:block; margin-bottom:4px;">Min volume (USDT):</label>
        <input type="number" id="scalpMinSpot_${ex.id}" value="${cfg.minVolumeSpot}"
          min="1000" step="1000"
          style="width:100%; background:#1e293b; border:1px solid #475569; color:#fff; padding:5px 8px; border-radius:3px; font-size:12px;">
      </div>`
  : `<div style="display:grid; grid-template-columns: 1fr 1fr; gap:10px;">
       <div style="background:#1e293b; border:1px solid #475569; border-radius:4px; padding:10px;">
         <label style="display:flex; align-items:center; gap:6px; cursor:pointer; font-size:12px; color:#e2e8f0; margin-bottom:8px;">
           <input type="checkbox" id="scalpFutures_${ex.id}" ${cfg.markets.futures ? 'checked' : ''}
             style="accent-color:${ex.color}; width:14px; height:14px;">
           <span>Futures</span>
         </label>
         <label style="font-size:10px; color:#94a3b8; display:block; margin-bottom:4px;">Min volume (USDT):</label>
         <input type="number" id="scalpMinFutures_${ex.id}" value="${cfg.minVolumeFutures}"
           min="50000" step="10000"
           style="width:100%; background:#1e293b; border:1px solid #475569; color:#fff; padding:5px 8px; border-radius:3px; font-size:12px;">
       </div>
       <div style="background:#1e293b; border:1px solid #475569; border-radius:4px; padding:10px;">
         <label style="display:flex; align-items:center; gap:6px; cursor:pointer; font-size:12px; color:#e2e8f0; margin-bottom:8px;">
           <input type="checkbox" id="scalpSpot_${ex.id}" ${cfg.markets.spot ? 'checked' : ''}
             style="accent-color:${ex.color}; width:14px; height:14px;">
           <span>Spot</span>
         </label>
         <label style="font-size:10px; color:#94a3b8; display:block; margin-bottom:4px;">Min volume (USDT):</label>
         <input type="number" id="scalpMinSpot_${ex.id}" value="${cfg.minVolumeSpot}"
           min="10000" step="10000"
           style="width:100%; background:#1e293b; border:1px solid #475569; color:#fff; padding:5px 8px; border-radius:3px; font-size:12px;">
       </div>
     </div>`;

return `<div class="exchange-card" style="background:#3b4252; border:1px solid #475569; border-radius:6px; padding:14px;">
  <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:12px;">
    <div style="display:flex; align-items:center; gap:8px;">
      <span style="position:relative; width:26px; height:26px; display:inline-block;">
        <span style="position:absolute; inset:0; display:flex; align-items:center; justify-content:center; font-weight:700; color:${ex.color}; font-size:14px;">${ex.name[0]}</span>
        <img src="https://www.google.com/s2/favicons?domain=${ex.domain}&sz=64" onerror="this.style.display='none'" style="position:relative; width:26px; height:26px; border-radius:6px;">
      </span>
      <span style="font-weight:600; color:${ex.color}; font-size:14px; min-width:90px;">${ex.label || ex.name}</span>
    </div>
    <label style="display:flex; align-items:center; gap:6px; cursor:pointer; font-size:12px; color:#e2e8f0;">
      <input type="checkbox" id="scalpEnabled_${ex.id}" ${cfg.enabled ? 'checked' : ''}
        style="accent-color:${ex.color}; width:16px; height:16px;">
      <span>Enable</span>
    </label>
  </div>
  ${marketsHtml}
</div>`;
}).join('');
const modal = new bootstrap.Modal(document.getElementById('scalpSettingsModal'));
modal.show();
}
function applyScalpSettings() {
EXCHANGES_CONFIG.forEach(ex => {
const toggle = document.getElementById( `scalpEnabled_${ex.id}` );
const isAlpha = ex.id === 'binance_alpha';
if (!scalpExchanges[ex.id]) {
scalpExchanges[ex.id] = { enabled: false, markets: { futures: false, spot: false }, minVolumeFutures: 50000, minVolumeSpot: 10000 };
}
// Единая обработка для всех бирж (включая Alpha)
scalpExchanges[ex.id].enabled = toggle ? toggle.checked : false;
const fCheckbox = document.getElementById( `scalpFutures_${ex.id}` );
const sCheckbox = document.getElementById( `scalpSpot_${ex.id}` );
const fInput = document.getElementById( `scalpMinFutures_${ex.id}` );
const sInput = document.getElementById( `scalpMinSpot_${ex.id}` );
scalpExchanges[ex.id].markets.futures = fCheckbox ? fCheckbox.checked : false;
scalpExchanges[ex.id].markets.spot = sCheckbox ? sCheckbox.checked : false;
    const minF = 50000;
    const minS = isAlpha ? 1000 : 10000;
    scalpExchanges[ex.id].minVolumeFutures = fInput ? Math.max(minF, parseInt(fInput.value) || minF) : minF;
    scalpExchanges[ex.id].minVolumeSpot = sInput ? Math.max(minS, parseInt(sInput.value) || minS) : minS;
});
localStorage.setItem('scalpExchanges', JSON.stringify(scalpExchanges));
scalpEnabled = Object.values(scalpExchanges).some(cfg =>
cfg.enabled && (cfg.markets.futures || cfg.markets.spot)
);
// Всегда очищаем линии перед перерисовкой
if (currentSymbol && candleSeries) {
clearScalpLines();
previousScalpData = {};
}
// Перезапускаем обновление
if (currentSymbol) {
if (scalpEnabled) startScalpUpdates(currentSymbol);
else {
if (scalpUpdateTimer) { clearInterval(scalpUpdateTimer); scalpUpdateTimer = null; }
}
    }
    scalpSettingsPending = false;
    const modal = bootstrap.Modal.getInstance(document.getElementById('settingsModal'));
    if (modal) modal.hide();
}