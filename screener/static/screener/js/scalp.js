// ==========================================
// scalp.js — SCALP (ПЛОТНОСТИ С БИРЖ)
// Загрузка через /api/scalp/, отрисовка линий, настройки бирж
// ==========================================
// --- Переменные состояния ---
let scalpLines = [];
let scalpEnabled = false;
let scalpUpdateTimer = null;
let previousScalpData = {};
let scalpAbortController = null;
// Конфигурация бирж — берётся из densities.js (загружается раньше, доступна глобально)
// Единые пороги (должны совпадать с backend density_config.py).
// При загрузке переопределяются значениями из /api/scalp-config/.
var SCALP_THRESHOLDS = { futures: 200000, spot: 100000, alpha: 100000, immatureFactor: 1.2 };
// Текущие настройки каждой биржи
let scalpExchanges = {
 binance: { enabled: true, markets: { futures: true, spot: false }, minVolumeFutures: SCALP_THRESHOLDS.futures, minVolumeSpot: SCALP_THRESHOLDS.spot },
 bybit:   { enabled: true, markets: { futures: true, spot: false }, minVolumeFutures: SCALP_THRESHOLDS.futures, minVolumeSpot: SCALP_THRESHOLDS.spot },
 okx:     { enabled: true, markets: { futures: true, spot: false }, minVolumeFutures: SCALP_THRESHOLDS.futures, minVolumeSpot: SCALP_THRESHOLDS.spot },
 gate:    { enabled: true, markets: { futures: true, spot: true },  minVolumeFutures: SCALP_THRESHOLDS.futures, minVolumeSpot: SCALP_THRESHOLDS.spot },
 mexc:    { enabled: true, markets: { futures: true, spot: true },  minVolumeFutures: SCALP_THRESHOLDS.futures, minVolumeSpot: SCALP_THRESHOLDS.spot },
 bitget:  { enabled: true, markets: { futures: true, spot: true },  minVolumeFutures: SCALP_THRESHOLDS.futures, minVolumeSpot: SCALP_THRESHOLDS.spot },
 binance_alpha: { enabled: true, markets: { futures: false, spot: true }, minVolumeFutures: SCALP_THRESHOLDS.futures, minVolumeSpot: SCALP_THRESHOLDS.alpha },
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
// Сохранённые значения поднимаем до актуальных порогов (единый источник — backend)
const minF = SCALP_THRESHOLDS.futures;
const minS = id === 'binance_alpha' ? SCALP_THRESHOLDS.alpha : SCALP_THRESHOLDS.spot;
if (Number(s.minVolumeFutures) > 0) scalpExchanges[id].minVolumeFutures = Math.max(minF, Number(s.minVolumeFutures));
if (Number(s.minVolumeSpot)    > 0) scalpExchanges[id].minVolumeSpot    = Math.max(minS, Number(s.minVolumeSpot));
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
    drawScalpOverlay();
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
const res = await fetch(`/api/scalp/${symbol}/?min_volume=${item.minVol}&market=${item.market}&limit=30`, { signal });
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
                const lineColor = volumeNum < 600000 ? 'rgba(251, 191, 36, 0.9)' : 'rgba(186, 85, 211, 0.9)';
const line = candleSeries.createPriceLine({
    price: d.price, color: lineColor, lineWidth: 1, lineStyle: LightweightCharts.LineStyle.Solid,
    axisLabelVisible: false, axisLabelColor: '#000000', axisLabelBackgroundColor: lineColor,
    title: '',
    lineVisible: false
});
scalpLines.push({ line, price: d.price, color: lineColor, volume: d.volume, side: d.side, exchange, market, age: d.age_seconds });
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
    scalpLines.forEach(item => { try { candleSeries.removePriceLine(item.line); } catch (e) {} });
    scalpLines = [];
}
function startScalpUpdates(symbol) {
if (scalpUpdateTimer) clearInterval(scalpUpdateTimer);
loadScalpDensities(symbol);
scalpUpdateTimer = setInterval(() => {
if (currentSymbol === symbol && scalpEnabled) loadScalpDensities(symbol);
}, 5000);
}
// ==========================================
// НАСТРОЙКИ SCALP (отдельная модалка)
// ==========================================
function openScalpSettingsModal() {
const container = document.getElementById('scalpExchangesContainer');
container.innerHTML = EXCHANGES_CONFIG.map(ex => {
const cfg = scalpExchanges[ex.id] || { enabled: false, markets: { futures: false, spot: false }, minVolumeFutures: SCALP_THRESHOLDS.futures, minVolumeSpot: ex.id === 'binance_alpha' ? SCALP_THRESHOLDS.alpha : SCALP_THRESHOLDS.spot };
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
          min="${SCALP_THRESHOLDS.alpha}" step="1000"
          onchange="this.value=Math.max(parseInt(this.min)||0, parseInt(this.value)||parseInt(this.min)||0)"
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
             min="${SCALP_THRESHOLDS.futures}" step="10000"
             onchange="this.value=Math.max(parseInt(this.min)||0, parseInt(this.value)||parseInt(this.min)||0)"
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
             min="${SCALP_THRESHOLDS.spot}" step="10000"
             onchange="this.value=Math.max(parseInt(this.min)||0, parseInt(this.value)||parseInt(this.min)||0)"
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
scalpExchanges[ex.id] = { enabled: false, markets: { futures: false, spot: false }, minVolumeFutures: SCALP_THRESHOLDS.futures, minVolumeSpot: isAlpha ? SCALP_THRESHOLDS.alpha : SCALP_THRESHOLDS.spot };
}
// Единая обработка для всех бирж (включая Alpha)
scalpExchanges[ex.id].enabled = toggle ? toggle.checked : false;
const fCheckbox = document.getElementById( `scalpFutures_${ex.id}` );
const sCheckbox = document.getElementById( `scalpSpot_${ex.id}` );
const fInput = document.getElementById( `scalpMinFutures_${ex.id}` );
const sInput = document.getElementById( `scalpMinSpot_${ex.id}` );
scalpExchanges[ex.id].markets.futures = fCheckbox ? fCheckbox.checked : false;
scalpExchanges[ex.id].markets.spot = sCheckbox ? sCheckbox.checked : false;
    const minF = SCALP_THRESHOLDS.futures;
    const minS = isAlpha ? SCALP_THRESHOLDS.alpha : SCALP_THRESHOLDS.spot;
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
// ==========================================
// CANVAS OVERLAY — короткие линии скальпа с градиентом
// ==========================================
let scalpCanvas = null;
let scalpCtx = null;

function ensureScalpCanvas() {
    const wrap = (typeof els !== 'undefined' && els.chartWrapper) ? els.chartWrapper : document.getElementById('chart-container');
    if (!wrap) return;
    if (scalpCanvas && scalpCanvas.parentNode === wrap) {
        if (!wrap._scalpMouseBound) {
            wrap._scalpMouseBound = true;
            wrap.addEventListener('mousemove', () => { requestAnimationFrame(drawScalpOverlay); });
            wrap.addEventListener('mouseup', () => { requestAnimationFrame(drawScalpOverlay); });
        }
        return;
    }
    if (scalpCanvas && scalpCanvas.parentNode) scalpCanvas.parentNode.removeChild(scalpCanvas);
    const c = document.createElement('canvas');
    c.style.position = 'absolute';
    c.style.top = '0';
    c.style.left = '0';
    c.style.width = '100%';
    c.style.height = '100%';
    c.style.pointerEvents = 'none';
    c.style.zIndex = '6';
    wrap.style.position = 'relative';
    wrap.appendChild(c);
    scalpCanvas = c;
    scalpCtx = c.getContext('2d');
    resizeScalpCanvas();
}

function resizeScalpCanvas() {
    if (!scalpCanvas || (typeof els === 'undefined') || !els.chartWrapper) return;
    const w = els.chartWrapper.clientWidth;
    const h = els.chartWrapper.clientHeight;
    const dpr = window.devicePixelRatio || 1;
    scalpCanvas.width = Math.max(1, w * dpr);
    scalpCanvas.height = Math.max(1, h * dpr);
    scalpCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

const scalpExIcons = {};
function getScalpExIcon(exchangeId) {
    if (scalpExIcons[exchangeId] !== undefined) return scalpExIcons[exchangeId];
    const ex = EXCHANGES_CONFIG.find(e => e.id === exchangeId);
    if (!ex || !ex.domain) { scalpExIcons[exchangeId] = null; return null; }
    const img = new Image();
    img.onload = () => { requestAnimationFrame(drawScalpOverlay); };
    img.src = `https://www.google.com/s2/favicons?domain=${ex.domain}&sz=64`;
    scalpExIcons[exchangeId] = img;
    return img;
}

function drawScalpOverlay() {
    if (!scalpCtx || !chart || !candleSeries || (typeof els === 'undefined') || !els.chartWrapper) return;
    ensureScalpCanvas();
    resizeScalpCanvas();
    const ctx = scalpCtx;
    const w = els.chartWrapper.clientWidth;
    const h = els.chartWrapper.clientHeight;
    ctx.clearRect(0, 0, w, h);

    if (!scalpLines.length) return;

    // max volume for width scaling
    let maxVol = 0;
    scalpLines.forEach(it => { if (it.volume > maxVol) maxVol = it.volume; });
    if (maxVol <= 0) maxVol = 1;

    const axisW = 80;
    const xEnd = w - axisW - 4;
    const minW = (xEnd) * 0.15;
    const maxW = (xEnd) * 0.75;

    scalpLines.forEach(item => {
        const price = item.price;
        if (price === undefined) return;
        const y = candleSeries.priceToCoordinate(price);
        if (y === null) return;

        const isSupport = item.side === 'buy';
        const color = isSupport ? '#00ff66' : '#ff4444';
        const rgb = isSupport ? '0, 255, 102' : '255, 68, 68';

        const vol = item.volume || 0;
        // fixed length (half of available width), independent of volume
        const lineW = xEnd * 0.5;

        // line color by volume: soft gold up to 600k, muted violet after
        const gradColor = vol < 600000 ? '#c9a24b' : '#9a7bb0';
        const gradRgb = vol < 600000 ? '201, 162, 75' : '154, 123, 176';

        // line ends at the axis, length scales with volume
        const xStart = Math.max(0, xEnd - lineW);
        if (xStart >= xEnd) return;

        ctx.save();
        ctx.shadowColor = gradColor;
        ctx.shadowBlur = 4;
        const grad = ctx.createLinearGradient(xStart, y, xEnd, y);
        grad.addColorStop(0, `rgba(${gradRgb}, 0)`);
        grad.addColorStop(0.1, `rgba(${gradRgb}, 0)`);
        grad.addColorStop(0.6, gradColor);
        grad.addColorStop(1, gradColor);
        ctx.strokeStyle = grad;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(xStart, y);
        ctx.lineTo(xEnd, y);
        ctx.stroke();
        ctx.restore();

        // label above the line: [icon] NAME F/S VOLUME AGE
        const exCfg = EXCHANGES_CONFIG.find(e => e.id === item.exchange);
        const exLabel = exCfg ? (exCfg.label || exCfg.name) : (item.exchange || '').slice(0, 2).toUpperCase();
        const mSuffix = item.market === 'futures' ? 'F' : 'S';
        const ageText = formatAge(item.age || 0);
        const label = `${exLabel} ${mSuffix} ${formatVolumeText(vol)} ${ageText}`;

        ctx.font = '12px Segoe UI, Arial';
        const tw = ctx.measureText(label).width;
        const iconSize = 14;
        const gap = 4;
        const totalW = iconSize + gap + tw;
        const bx = xEnd - totalW - 6;
        const by = y - 22;

        const icon = getScalpExIcon(item.exchange);
        if (icon && icon.complete && icon.naturalWidth > 0) {
            ctx.drawImage(icon, bx, by, iconSize, iconSize);
        }
        ctx.fillStyle = gradColor;
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(label, bx + iconSize + gap, by + iconSize / 2);
    });
}

function roundRect(ctx, x, y, w, h, r) {
    if (w < 2 * r) r = w / 2;
    if (h < 2 * r) r = h / 2;
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
}

window.addEventListener('resize', () => { resizeScalpCanvas(); drawScalpOverlay(); });

const _origStartScalpUpdates = startScalpUpdates;
startScalpUpdates = function(symbol) {
    _origStartScalpUpdates(symbol);
    setTimeout(() => { ensureScalpCanvas(); drawScalpOverlay(); }, 100);
};

const _origLoadScalpDensities = loadScalpDensities;
loadScalpDensities = async function(symbol) {
    await _origLoadScalpDensities(symbol);
    setTimeout(() => { drawScalpOverlay(); }, 50);
};

function hookScalpOverlayToChart() {
    if (!chart || !chart.timeScale) return;
    try {
        chart.timeScale().subscribeVisibleTimeRangeChange(() => { drawScalpOverlay(); });
        chart.timeScale().subscribeVisibleLogicalRangeChange(() => { drawScalpOverlay(); });
    } catch (e) {}
}

setInterval(() => {
    if (!scalpEnabled || !scalpLines.length || !chart || !candleSeries) return;
    scalpLines.forEach(it => { it.age = (it.age || 0) + 5; });
    drawScalpOverlay();
}, 5000);

// Подтягиваем актуальные пороги с backend — единый источник правды.
// Если сервер недоступен, остаются дефолтные значения SCALP_THRESHOLDS.
(async function fetchScalpConfig() {
    try {
        const res = await fetch('/api/scalp-config/');
        if (!res.ok) return;
        const cfg = await res.json();
        const nf = Number(cfg.futures), ns = Number(cfg.spot), na = Number(cfg.alpha);
        if (nf > 0) SCALP_THRESHOLDS.futures = nf;
        if (ns > 0) SCALP_THRESHOLDS.spot = ns;
        if (na > 0) SCALP_THRESHOLDS.alpha = na;
        if (Number(cfg.immature_factor) > 0) SCALP_THRESHOLDS.immatureFactor = Number(cfg.immature_factor);
        // Поднимаем сохранённые пороги до актуальных (снизу вверх)
        let changed = false;
        for (const id of Object.keys(scalpExchanges)) {
            const minF = SCALP_THRESHOLDS.futures;
            const minS = id === 'binance_alpha' ? SCALP_THRESHOLDS.alpha : SCALP_THRESHOLDS.spot;
            if (scalpExchanges[id].minVolumeFutures < minF) { scalpExchanges[id].minVolumeFutures = minF; changed = true; }
            if (scalpExchanges[id].minVolumeSpot < minS) { scalpExchanges[id].minVolumeSpot = minS; changed = true; }
        }
        if (changed) {
            localStorage.setItem('scalpExchanges', JSON.stringify(scalpExchanges));
            if (currentSymbol && candleSeries) {
                clearScalpLines();
                previousScalpData = {};
                if (scalpEnabled) startScalpUpdates(currentSymbol);
            }
        }
    } catch (e) { /* backend недоступен — используем дефолты */ }
})();

window.getScalpExIcon = getScalpExIcon;