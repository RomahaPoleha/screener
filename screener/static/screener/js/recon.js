// ==========================================
// recon.js — RECON (ПЛОТНОСТИ ОРДЕРОВ)
// Загрузка стаканов с бирж, отрисовка линий, панель
// ==========================================

// --- Переменные состояния ---
let densityLines = [], densityEnabled = false;
let densityMarkets = { future: false, spot: false };
let densityMinVolumeFuture = 50000, densityMinVolumeSpot = 10000;
let densityUpdateTimer = null, previousDensities = { future: [], spot: [] };

let reconAllEnabled = true;
let reconEnabled = true;
try {
    if (window.appSettings && window.appSettings.recon) {
        reconEnabled = window.appSettings.recon.enabled !== false;
        reconAllEnabled = reconEnabled;
    } else {
        if (localStorage.getItem('reconAllEnabled') !== null) {
            reconAllEnabled = localStorage.getItem('reconAllEnabled') === 'true';
        }
        if (localStorage.getItem('reconEnabled') !== null) {
            reconEnabled = localStorage.getItem('reconEnabled') === 'true';
        } else {
            reconEnabled = reconAllEnabled;
        }
    }
} catch (e) {
    if (localStorage.getItem('reconAllEnabled') !== null) {
        reconAllEnabled = localStorage.getItem('reconAllEnabled') === 'true';
    }
    if (localStorage.getItem('reconEnabled') !== null) {
        reconEnabled = localStorage.getItem('reconEnabled') === 'true';
    } else {
        reconEnabled = reconAllEnabled;
    }
}
let reconAbortController = null;
let reconReloadPending = false;
let reconSavedMarkets = null;
let reconPanelEl = null;
let reconLines = [];
let reconMarkets = {
    binance: { spot: false, futures: true },
    bybit:   { spot: false, futures: false },
    okx:     { spot: false, futures: false },
    gate:    { spot: false, futures: false },
    mexc:    { spot: false, futures: false },
    bitget:  { spot: false, futures: false },
    binance_alpha: { spot: true, futures: false },
};
let reconMinVolumes = {
    binance: { spot: 10000, futures: 50000 },
    bybit:   { spot: 10000, futures: 50000 },
    okx:     { spot: 10000, futures: 50000 },
    gate:    { spot: 10000, futures: 50000 },
    mexc:    { spot: 10000, futures: 50000 },
    bitget:  { spot: 10000, futures: 50000 },
    binance_alpha: { spot: 1000, futures: 50000 }
};

// --- НОВОЕ: Кэш для мультипликаторов контрактов Gate.io Futures ---
let gateFuturesMultipliers = {};
let isGateMultipliersLoading = false;

if (localStorage.getItem('densityMinVolumeFuture')) densityMinVolumeFuture = parseInt(localStorage.getItem('densityMinVolumeFuture'));
if (localStorage.getItem('densityMinVolumeSpot')) densityMinVolumeSpot = parseInt(localStorage.getItem('densityMinVolumeSpot'));

// localStorage fallback removed - settings loaded from DB via init.js


// Master toggle state is loaded from localStorage (reconAllEnabled/reconEnabled)

const RECON_EXCHANGES = [
    { id: 'binance', label: 'BI', color: '#f59e0b', domain: 'binance.com' },
    { id: 'bybit',   label: 'BY', color: '#f59e0b', domain: 'bybit.com' },
    { id: 'okx',     label: 'OKX', color: '#f59e0b', domain: 'okx.com' },
    { id: 'gate',    label: 'GT',  color: '#f59e0b', domain: 'gate.io' },
    { id: 'mexc',    label: 'MEX', color: '#f59e0b', domain: 'mexc.com' },
    { id: 'bitget',  label: 'BGB', color: '#f59e0b', domain: 'bitget.com' },
    { id: 'binance_alpha', label: 'BI-A', color: '#8b5cf6', domain: 'binance.com' },
];

// Ensure reconMinVolumes has defaults for all exchanges
RECON_EXCHANGES.forEach(ex => {
    if (!reconMinVolumes[ex.id]) {
        const isAlpha = ex.id === 'binance_alpha';
        reconMinVolumes[ex.id] = { spot: isAlpha ? 1000 : 10000, futures: isAlpha ? 0 : 50000 };
    }
});

// ==========================================
// СТАРЫЙ DENSITY (legacy, оставлен для совместимости)
// ==========================================
async function loadDensities(symbol) {
const requestSymbol = symbol;
if (!densityEnabled || !candleSeries) return;
if (reconAbortController) {
reconAbortController.abort();
}
reconAbortController = new AbortController();
const signal = reconAbortController.signal;
const marketsToLoad = [];
if (densityMarkets.future) marketsToLoad.push('future');
if (densityMarkets.spot) marketsToLoad.push('spot');
const allNewData = {};
// Параллельная загрузка всех рынков
const marketPromises = marketsToLoad.map(market => (async () => {
if (currentSymbol !== requestSymbol) return;
try {
const url = market === 'future'
? 'https://fapi.binance.com/fapi/v1/depth?symbol=' + symbol + 'USDT&limit=1000'
: 'https://api.binance.com/api/v3/depth?symbol=' + symbol + 'USDT&limit=1000';
const res = await fetch(url, { signal });
if (currentSymbol !== requestSymbol) return;
if (!res.ok) return;
const data = await res.json();
if (currentSymbol !== requestSymbol) return;
const densities = [];
const minVolume = market === 'future' ? densityMinVolumeFuture : densityMinVolumeSpot;
const processSide = (sideArr, sideType) => {
for (const [priceStr, qtyStr] of sideArr) {
const price = parseFloat(priceStr);
const qty = parseFloat(qtyStr);
const val = price * qty;
if (val >= minVolume) densities.push({ price, volume: val, side: sideType });
}
};
if (data.bids) processSide(data.bids, 'buy');
if (data.asks) processSide(data.asks, 'sell');
densities.sort((a, b) => b.volume - a.volume);
allNewData[market] = densities.slice(0, 30);
} catch (e) {
if (e.name === 'AbortError') return;
console.error('Densities error (' + market + '):', e);
allNewData[market] = previousDensities[market] || [];
}
})());
await Promise.all(marketPromises);
if (currentSymbol !== requestSymbol) return;
if (currentSymbol !== requestSymbol) return;
let hasChanges = false;
for (const market of marketsToLoad) {
const newData = allNewData[market] || [];
const currentData = JSON.stringify(newData.map(d => ({price: d.price, volume: d.volume, side: d.side})));
const prevData = JSON.stringify((previousDensities[market] || []).map(d => ({price: d.price, volume: d.volume, side: d.side})));
if (currentData !== prevData) { hasChanges = true; previousDensities[market] = newData; }
}
if (!hasChanges) return;
if (currentSymbol !== requestSymbol) return;
clearDensityLines();
for (const market of marketsToLoad) {
const data = previousDensities[market] || [];
data.forEach(d => {
const line = candleSeries.createPriceLine({
price: d.price, color: 'rgba(255, 255, 255, 1)', lineWidth: 1,
lineStyle: LightweightCharts.LineStyle.Solid, axisLabelVisible: false,
axisLabelColor: '#ffffff', axisLabelBackgroundColor: 'rgba(100, 100, 100, 0.7)',
            title: (market === 'future' ? 'BI-F' : 'BI-S') + ' ' + (d.volume >= 1000 ? (d.volume/1000).toFixed(1)+'K' : d.volume),
            lineVisible: false
        });
        densityLines.push({ line, price: d.price });
});
}
}

function clearDensityLines() {
    if (!candleSeries) return;
    densityLines.forEach(item => { try { candleSeries.removePriceLine(item.line); } catch(e){} });
    densityLines = [];
}

function startDensityUpdates(symbol) {
    if (densityUpdateTimer) clearInterval(densityUpdateTimer);
    loadDensities(symbol);
    densityUpdateTimer = setInterval(() => {
        if (currentSymbol === symbol && densityEnabled) loadDensities(symbol);
    }, 3000);
}

// Кэш маппинга Alpha: baseSymbol -> ALPHA_{tokenId}USDT
let alphaSymbolMap = null;

async function fetchAlphaSymbolMap() {
    if (alphaSymbolMap) return alphaSymbolMap;
    try {
        const res = await fetch('/api/exchange-alpha-map/');
        if (res.ok) {
            const data = await res.json();
            alphaSymbolMap = data.map || {};
        }
    } catch (e) {
        console.error('Alpha map fetch error:', e);
        alphaSymbolMap = {};
    }
    return alphaSymbolMap;
}

function getAlphaSymbol(symbol) {
    if (!alphaSymbolMap) return null;
    return alphaSymbolMap[symbol.toUpperCase()] || null;
}

// ==========================================
// RECON — НОВАЯ МУЛЬТИ-БИРЖЕВАЯ ЛОГИКА
// ==========================================
function getReconUrl(exId, symbol, market) {
    if (exId === 'binance') return market === 'futures'
        ? `https://fapi.binance.com/fapi/v1/depth?symbol=${symbol}USDT&limit=1000`
        : `https://api.binance.com/api/v3/depth?symbol=${symbol}USDT&limit=1000`;
    if (exId === 'bybit') return market === 'futures'
        ? `https://api.bybit.com/v5/market/orderbook?category=linear&symbol=${symbol}USDT&limit=200`
        : `https://api.bybit.com/v5/market/orderbook?category=spot&symbol=${symbol}USDT&limit=200`;
    if (exId === 'okx') return market === 'futures'
        ? `https://www.okx.com/api/v5/market/books?instId=${symbol}-USDT-SWAP&sz=200`
        : `https://www.okx.com/api/v5/market/books?instId=${symbol}-USDT&sz=200`;
    if (exId === 'bitget') return market === 'futures'
        ? `https://api.bitget.com/api/v2/mix/market/merge-depth?symbol=${symbol}USDT&productType=USDT-FUTURES&limit=100`
        : `https://api.bitget.com/api/v2/spot/market/merge-depth?symbol=${symbol}USDT&limit=100`;
    if (exId === 'gate') return `/api/gate-depth/?market=${market}&symbol=${symbol}`;
    if (exId === 'mexc') return `/api/mexc-depth/?market=${market}&symbol=${symbol}`;
    if (exId === 'binance_alpha') {
        // Alpha — спотовая торговля на BSC/Base/Robinhood, символ ALPHA_{tokenId}USDT
        if (market !== 'spot') return null;
        const alphaSym = getAlphaSymbol(symbol);
        if (!alphaSym) return null;
        return `https://www.binance.com/bapi/defi/v1/public/alpha-trade/fullDepth?symbol=${alphaSym}&limit=500`;
    }
    return null;
}

function parseReconLevels(exId, data) {
    let rawBids = [], rawAsks = [];
    if (exId === 'binance') {
        rawBids = data.bids || []; rawAsks = data.asks || [];
    } else if (exId === 'bybit') {
        rawBids = (data.result && data.result.b) || [];
        rawAsks = (data.result && data.result.a) || [];
    } else if (exId === 'okx') {
        const d = (data.data || [])[0] || {};
        rawBids = d.bids || []; rawAsks = d.asks || [];
    } else if (exId === 'gate') {
        rawBids = data.bids || []; rawAsks = data.asks || [];
    } else if (exId === 'mexc') {
        rawBids = data.bids || []; rawAsks = data.asks || [];
    } else if (exId === 'bitget') {
        const inner = data.data || {};
        rawBids = inner.bids || []; rawAsks = inner.asks || [];
    } else if (exId === 'binance_alpha') {
        // Alpha response: {code: "000000", data: {bids: [[price, qty],...], asks: [...]}}
        const d = data.data || {};
        rawBids = d.bids || [];
        rawAsks = d.asks || [];
    }
    const toLevel = (row) => {
        if (Array.isArray(row)) return [parseFloat(row[0]), Math.abs(parseFloat(row[1]))];
        if (row && typeof row === 'object') return [parseFloat(row.p || row.price), Math.abs(parseFloat(row.v || row.vol))];
        return [NaN, NaN];
    };
    return { rawBids, rawAsks, toLevel };
}

// --- НОВОЕ: Функция для загрузки мультипликаторов контрактов Gate.io ---
async function loadGateFuturesMultipliers() {
    // Если уже загружено или идет загрузка, ничего не делаем
    if (Object.keys(gateFuturesMultipliers).length > 0 || isGateMultipliersLoading) return;

    isGateMultipliersLoading = true;
    try {
        // Прямой запрос к публичному API Gate.io (обычно не имеет CORS-ограничений для GET)
        const res = await fetch('https://api.gateio.ws/api/v4/futures/usdt/contracts');
        if (res.ok) {
            const contracts = await res.json();
            contracts.forEach(c => {
                // Сохраняем мультипликатор (quanto_multiplier) для каждой пары
                gateFuturesMultipliers[c.name] = parseFloat(c.quanto_multiplier);
            });
        }
    } catch (e) {
        console.warn('Не удалось загрузить мультипликаторы Gate.io futures. Будет использован запасной вариант (x1).', e);
    } finally {
        isGateMultipliersLoading = false;
    }
}

async function fetchReconMarket(exId, symbol, market) {
    // --- НОВОЕ: Гарантируем загрузку мультипликаторов перед обработкой фьючерсов Gate ---
    if (exId === 'gate' && market === 'futures') {
        await loadGateFuturesMultipliers();
    }

    let data;
    try {
        if (exId === 'mexc') {
            const res = await fetch(`/api/mexc-depth/?market=${market}&symbol=${symbol}`);
            if (!res.ok) return [];
            data = await res.json();
        } else if (exId === 'gate') {
            const res = await fetch(`/api/gate-depth/?market=${market}&symbol=${symbol}`);
            if (!res.ok) return [];
            data = await res.json();
        } else {
            const url = getReconUrl(exId, symbol, market);
            if (!url) return [];
            const res = await fetch(url);
            if (!res.ok) {
                return [];
            }
            data = await res.json();
        }
    } catch (e) { return []; }

    if (data) {
        if (exId === 'okx') {
            if (data.code !== undefined && data.code !== '0' && data.code !== 0) return [];
        } else if (exId === 'bitget') {
            if (data.code !== undefined && data.code !== '00000' && data.code !== 0) return [];
        } else if (exId === 'bybit') {
            if (data.retCode !== undefined && data.retCode !== 0) return [];
        } else if (exId === 'binance_alpha') {
            // Alpha возвращает code: "000000"
            if (data.code !== undefined && data.code !== '000000') return [];
        } else {
            if (data.code !== undefined && data.code !== 0 && data.code !== '0') return [];
            if (data.retCode !== undefined && data.retCode !== 0) return [];
        }
        if (data.msg && typeof data.msg === 'string' && data.msg.includes('not found')) return [];
    }

    const { rawBids, rawAsks, toLevel } = parseReconLevels(exId, data);
    const minVolume = reconMinVolumes[exId][market];
    const out = [];

    const push = (arr) => {
        for (const row of arr) {
            const [p, q] = toLevel(row);
            if (!isFinite(p) || !isFinite(q) || p <= 0) continue;

            // --- НОВОЕ: Исправление расчета объема для Gate.io Futures ---
            let vol = p * q;
            if (exId === 'gate' && market === 'futures') {
                // Берем мультипликатор из кэша, если его нет (ошибка загрузки), используем 1 как безопасный fallback
                const multiplier = gateFuturesMultipliers[symbol + '_USDT'] || gateFuturesMultipliers[symbol] || 1;
                vol = p * q * multiplier;
            }

            if (vol >= minVolume) {
                out.push({ price: p, volume: vol });
            }
        }
    };

    push(rawBids);
    push(rawAsks);
    return out;
}

async function loadSingleRecon(exId, market, symbol) {
    if (!reconEnabled || !reconAllEnabled || !candleSeries) return;
    const ex = RECON_EXCHANGES.find(e => e.id === exId);
    if (!ex) return;
    await fetchAlphaSymbolMap();
    if (currentSymbol !== symbol) return;
    const data = await fetchReconMarket(exId, symbol, market);
    if (!data || currentSymbol !== symbol) return;
    removeReconLinesFor(exId, market);
    const suffix = (exId === 'binance_alpha') ? 'A' : (market === 'futures' ? 'F' : 'S');
    const top = data.slice().sort((a, b) => b.volume - a.volume).slice(0, 20);
    top.forEach(d => {
        const line = candleSeries.createPriceLine({
            price: d.price, color: 'rgba(255, 255, 255, 1)', lineWidth: 1,
            lineStyle: LightweightCharts.LineStyle.Solid, axisLabelVisible: false,
            axisLabelColor: '#ffffff', axisLabelBackgroundColor: 'rgba(100, 100, 100, 0.7)',
            title: `${ex.label}-${suffix} ${formatVolumeText(d.volume)}`,
            lineVisible: false
        });
        reconLines.push({ line, ex: exId, market, price: d.price, volume: d.volume });
    });
}

async function loadReconDensities(symbol) {
    if (!reconEnabled || !reconAllEnabled || !candleSeries || isReconLoading) return;
    isReconLoading = true;
    try {
        const tasks = [];
        for (const ex of RECON_EXCHANGES) {
            for (const market of ['spot', 'futures']) {
                if (!reconMarkets[ex.id][market]) continue;
                tasks.push(fetchReconMarket(ex.id, symbol, market)
                    .then(d => ({ ex: ex.id, market, data: d }))
                    .catch(() => ({ ex: ex.id, market, data: null })));
            }
        }
        if (tasks.length === 0) { clearReconLines(); return; }
        const results = await Promise.all(tasks);
        const newLines = [];
        for (const r of results) {
            if (!r.data) continue;
            const ex = RECON_EXCHANGES.find(e => e.id === r.ex);
            const isAlpha = r.ex === 'binance_alpha';
            const suffix = isAlpha ? 'A' : (r.market === 'futures' ? 'F' : 'S');
            const top = r.data.slice().sort((a, b) => b.volume - a.volume).slice(0, 20);
            top.forEach(d => {
                const line = candleSeries.createPriceLine({
                    price: d.price, color: 'rgba(255, 255, 255, 1)', lineWidth: 1,
                    lineStyle: LightweightCharts.LineStyle.Solid, axisLabelVisible: false,
                    axisLabelColor: '#ffffff', axisLabelBackgroundColor: 'rgba(100, 100, 100, 0.7)',
                title: `${ex.label}-${suffix} ${formatVolumeText(d.volume)}`,
                lineVisible: false
            });
            newLines.push({ line, ex: r.ex, market: r.market, price: d.price, volume: d.volume });
            });
        }
        clearReconLines();
        reconLines = newLines;
    } finally { isReconLoading = false; if (reconReloadPending) { reconReloadPending = false; if (currentSymbol && reconEnabled && reconAllEnabled) loadReconDensities(currentSymbol); } }
}

function clearReconLines() {
    if (!candleSeries) return;
    reconLines.forEach(item => { try { candleSeries.removePriceLine(item.line); } catch(e){} });
    reconLines = [];
}

function removeReconLinesFor(exId, market) {
    if (!candleSeries) return;
    const toRemove = reconLines.filter(x => x.ex === exId && x.market === market);
    toRemove.forEach(item => { try { candleSeries.removePriceLine(item.line); } catch(e){} });
    reconLines = reconLines.filter(x => !(x.ex === exId && x.market === market));
}

function ensureReconPanel() {
    const container = document.getElementById('reconPanelContainer');
    if (!container) return;
    container.style.display = 'flex';
    container.style.visibility = 'visible';
    container.style.opacity = '1';
    if (!container.dataset.hasClickListener) {
        container.addEventListener('click', (e) => {
            const allToggle = e.target.closest('.recon-toggle-all');
            if (allToggle) { toggleReconAll(); return; }
            const t = e.target.closest('.recon-toggle');
            if (!t) return;
            toggleReconMarket(t.dataset.ex, t.dataset.market);
        });
        container.dataset.hasClickListener = 'true';
    }
    reconPanelEl = container;
    renderReconPanel();
}

function removeReconPanel() {
    const container = document.getElementById('reconPanelContainer');
    if (container) {
        container.style.visibility = 'hidden';
        container.style.opacity = '0';
        container.innerHTML = '';
    }
    reconPanelEl = null;
}

function renderReconPanel() {
    if (!reconPanelEl) return;
    const allEnabled = reconAllEnabled;
const masterHtml = `<div style="display:flex;align-items:center;gap:6px;padding-right:8px;border-right:1px solid var(--border-soft);">
        <span style="font-weight:700;font-size:11px;color:var(--accent);">Мастер выключатель</span>
        <div class="recon-toggle recon-toggle-all" data-all="1" title="Включить/выключить все биржи" style="position:relative;width:40px;height:20px;border-radius:10px;background:${allEnabled ? 'var(--accent)' : 'var(--bg-glass)'};border:1px solid var(--accent);cursor:pointer;user-select:none;transition:background .2s;box-shadow:0 0 6px rgba(255,140,0,0.2);">
            <span style="position:absolute;top:2px;left:${allEnabled ? '22px' : '2px'};width:16px;height:16px;border-radius:50%;background:#ffffff;transition:left .2s;box-shadow:0 1px 3px rgba(0,0,0,0.4);"></span>
        </div>
    </div>`;
    reconPanelEl.innerHTML = masterHtml + RECON_EXCHANGES.map(ex => {
        const mkToggle = (market, letter) => {
            const on = reconMarkets[ex.id][market];
            const bg = on ? 'rgba(255, 140, 0, 0.25)' : 'transparent';
            const border = on ? `2px solid ${ex.color}` : '1px solid var(--accent)';
            const checkmark = on ? `<span style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:${ex.color};font-size:12px;font-weight:800;">✓</span>` : '';
            return `<span style="font-size:11px;font-weight:700;color:var(--accent);">${letter}</span>
                <div class="recon-toggle" data-ex="${ex.id}" data-market="${market}" title="Click: toggle ${letter} ${ex.label}" style="position:relative;width:20px;height:20px;border-radius:3px;background:${bg};border:${border};cursor:pointer;user-select:none;${on ? '' : 'opacity:0.45;'}">
                    ${checkmark}
                </div>`;
        };
        
        // Alpha: спотовая торговля, показываем галочку "A"
        const isAlpha = ex.id === 'binance_alpha';
        const togglesHtml = isAlpha
            ? mkToggle('spot', 'S')
            : mkToggle('spot', 'S') + mkToggle('futures', 'F');
        
        return `<div style="display:flex;align-items:center;gap:5px;">
            <div style="display:flex;flex-direction:column;align-items:center;gap:2px;min-width:22px;">
                <span style="font-weight:600;font-size:11px;color:${ex.color};line-height:1;">${ex.label}</span>
                <img src="https://www.google.com/s2/favicons?domain=${ex.domain}&sz=32" onerror="this.style.display='none'" style="width:12px;height:12px;border-radius:2px;display:block;">
            </div>
            ${togglesHtml}
        </div>`;
    }).join('');
}

function toggleReconMarket(exId, market) {
    reconMarkets[exId][market] = !reconMarkets[exId][market];
    localStorage.setItem('reconMarkets', JSON.stringify(reconMarkets));
    renderReconPanel();
    if (typeof syncCollageReconState === 'function' && window.collageState) syncCollageReconState();
    const hasEnabled = RECON_EXCHANGES.some(ex =>
        reconMarkets[ex.id].spot || reconMarkets[ex.id].futures
    );
    if (currentSymbol && reconEnabled) {
        if (reconMarkets[exId][market]) {
            fetchAlphaSymbolMap().then(() => {
                if (currentSymbol === currentSymbol) loadSingleRecon(exId, market, currentSymbol);
            });
        } else {
            removeReconLinesFor(exId, market);
        }
    } else if (!hasEnabled) {
        clearReconLines();
    }
}

function toggleReconAll() {
    reconAllEnabled = !reconAllEnabled;
    localStorage.setItem('reconAllEnabled', reconAllEnabled);
    renderReconPanel();
    if (reconAllEnabled) {
        if (currentSymbol) {
            ensureReconPanel();
            fetchAlphaSymbolMap();
            loadReconDensities(currentSymbol);
        }
    } else {
        clearReconLines();
    }
    // Синхронизировать коллаж
    if (typeof syncCollageReconState === 'function') syncCollageReconState();
}

function startReconUpdates(symbol) {
    if (typeof reconUpdateTimer !== 'undefined' && reconUpdateTimer) clearInterval(reconUpdateTimer);
    if (!reconEnabled) return;
    ensureReconPanel();
    renderReconPanel();
    // Загружаем маппинг Alpha для Recon, затем плотности
    fetchAlphaSymbolMap().then(() => {
        if (currentSymbol === symbol) loadReconDensities(symbol);
    });
    reconUpdateTimer = setInterval(() => {
        if (currentSymbol === symbol && reconEnabled && reconAllEnabled) loadReconDensities(symbol);
    }, 3000);
}

function stopReconUpdates() {
    if (typeof reconUpdateTimer !== 'undefined' && reconUpdateTimer) { clearInterval(reconUpdateTimer); reconUpdateTimer = null; }
    removeReconPanel();
    clearReconLines();
}

function renderReconSettings() {
    const container = document.getElementById('reconSettingsContainer');
    if (!container) return;
    container.innerHTML = RECON_EXCHANGES.map(ex => {
        const isAlpha = ex.id === 'binance_alpha';
        const minVal = isAlpha ? 1000 : 10000;
        return `<div style="display:flex;align-items:center;gap:6px;">
            <img src="https://www.google.com/s2/favicons?domain=${ex.domain}&sz=32" onerror="this.style.display='none'" style="width:16px;height:16px;border-radius:2px;flex-shrink:0;">
            <span style="font-weight:600;font-size:12px;color:${ex.color};width:35px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:inline-block;">${ex.label}</span>
            <span style="font-size:11px;color:#94a3b8;min-width:10px;">S:</span>
            <input type="number" id="${isAlpha ? 'reconMinF_' + ex.id : 'reconMinS_' + ex.id}" value="${reconMinVolumes[ex.id].spot}" min="${isAlpha ? 1000 : 10000}" step="1000" oninput="this.value=Math.max(parseInt(this.min)||0, parseInt(this.value)||parseInt(this.min)||0)" style="width:70px;background:#1e293b;border:1px solid #475569;color:#fff;padding:4px 6px;border-radius:3px;font-size:12px;">
            ${isAlpha ? '<span style="width:86px;display:inline-block;"></span>' : `<span style="font-size:11px;color:#94a3b8;min-width:10px;">F:</span>
            <input type="number" id="reconMinF_${ex.id}" value="${reconMinVolumes[ex.id].futures}" min="50000" step="1000" oninput="this.value=Math.max(parseInt(this.min)||0, parseInt(this.value)||parseInt(this.min)||0)" style="width:70px;background:#1e293b;border:1px solid #475569;color:#fff;padding:4px 6px;border-radius:3px;font-size:12px;">`}
        </div>`;
    }).join('');
}

function toggleReconSettings() {
    const toggle = document.getElementById('reconPanelToggle');
    const section = document.getElementById('reconSettingsSection');
    if (toggle && section) {
        section.style.display = toggle.checked ? 'block' : 'none';
    }
}
// ==========================================
// CANVAS OVERLAY — короткие линии плотностей с градиентом
// ==========================================
let reconCanvas = null;
let reconCtx = null;

function ensureReconCanvas() {
    const wrap = (typeof els !== 'undefined' && els.chartWrapper) ? els.chartWrapper : document.getElementById('chart-container');
    if (!wrap) return;
    if (reconCanvas && reconCanvas.parentNode === wrap) {
        if (!wrap._reconMouseBound) {
            wrap._reconMouseBound = true;
            wrap.addEventListener('mousemove', () => { requestAnimationFrame(drawReconOverlay); });
            wrap.addEventListener('mouseup', () => { requestAnimationFrame(drawReconOverlay); });
        }
        return;
    }
    if (reconCanvas && reconCanvas.parentNode) reconCanvas.parentNode.removeChild(reconCanvas);
    const c = document.createElement('canvas');
    c.style.position = 'absolute';
    c.style.top = '0';
    c.style.left = '0';
    c.style.width = '100%';
    c.style.height = '100%';
    c.style.pointerEvents = 'none';
    c.style.zIndex = '5';
    wrap.style.position = 'relative';
    wrap.appendChild(c);
    reconCanvas = c;
    reconCtx = c.getContext('2d');
    resizeReconCanvas();
}

function resizeReconCanvas() {
    if (!reconCanvas || (typeof els === 'undefined') || !els.chartWrapper) return;
    const w = els.chartWrapper.clientWidth;
    const h = els.chartWrapper.clientHeight;
    const dpr = window.devicePixelRatio || 1;
    reconCanvas.width = Math.max(1, w * dpr);
    reconCanvas.height = Math.max(1, h * dpr);
    reconCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

const reconExIcons = {};
function getReconExIcon(exId) {
    if (reconExIcons[exId] !== undefined) return reconExIcons[exId];
    const ex = RECON_EXCHANGES.find(e => e.id === exId);
    if (!ex || !ex.domain) { reconExIcons[exId] = null; return null; }
    const img = new Image();
    img.onload = () => { requestAnimationFrame(drawReconOverlay); };
    img.src = `https://www.google.com/s2/favicons?domain=${ex.domain}&sz=64`;
    reconExIcons[exId] = img;
    return img;
}

// Рисует плотности поверх произвольного контекста (обычный график или ячейка коллажа).
function drawReconLinesOnCanvas(ctx, opts) {
    if (!ctx || !opts || !opts.chart || !opts.series || !opts.lines) return;
    const chart = opts.chart;
    const series = opts.series;
    const w = opts.width;
    const h = opts.height;
    ctx.clearRect(0, 0, w, h);

    const ts = chart.timeScale();
    const data = series.data();
    if (!data || data.length < 2) return;
    const last = data[data.length - 1];
    const prev = data[data.length - 2];
    const bar = Math.max(1, last.time - prev.time);
    const xStart = ts.timeToCoordinate(last.time - 2 * bar);
    const xEnd = w;
    if (xStart === null || xStart >= xEnd) return;

    opts.lines.forEach(item => {
        const price = item.price;
        if (price === undefined) return;
        const y = series.priceToCoordinate(price);
        if (y === null) return;
        const grad = ctx.createLinearGradient(xStart, y, xEnd, y);
        grad.addColorStop(0, 'rgba(255, 255, 255, 0)');
        grad.addColorStop(0.3, 'rgba(255, 255, 255, 1)');
        grad.addColorStop(1, 'rgba(255, 255, 255, 1)');
        ctx.strokeStyle = grad;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(xStart, y);
        ctx.lineTo(xEnd, y);
        ctx.stroke();

        // label above the line (white): [icon] NAME F/S VOLUME
        // Для Binance Alpha суффикс — 'A' (как в обычном режиме)
        const exCfg = (typeof RECON_EXCHANGES !== 'undefined') ? RECON_EXCHANGES.find(e => e.id === item.ex) : null;
        const exLabel = exCfg ? (exCfg.label || exCfg.id) : (item.ex || '').slice(0, 2).toUpperCase();
        const mSuffix = (item.ex === 'binance_alpha') ? 'A' : (item.market === 'futures' ? 'F' : 'S');
        const label = `${exLabel} ${mSuffix} ${typeof formatVolumeText === 'function' ? formatVolumeText(item.volume || 0) : item.volume}`;

        ctx.font = '12px Segoe UI, Arial';
        const tw = ctx.measureText(label).width;
        const iconSize = 14;
        const gap = 4;
        const totalW = iconSize + gap + tw;
        const bx = (w - 84) - totalW;
        const by = y - 22;

        const icon = (typeof getReconExIcon === 'function') ? getReconExIcon(item.ex) : null;
        if (icon && icon.complete && icon.naturalWidth > 0) {
            ctx.drawImage(icon, bx, by, iconSize, iconSize);
        }
        ctx.fillStyle = 'rgba(255, 255, 255, 0.9)';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(label, bx + iconSize + gap, by + iconSize / 2);
    });
}

function drawReconOverlay() {
    if (!reconCtx || !chart || !candleSeries || (typeof els === 'undefined') || !els.chartWrapper) return;
    ensureReconCanvas();
    resizeReconCanvas();
    drawReconLinesOnCanvas(reconCtx, {
        chart, series: candleSeries,
        width: els.chartWrapper.clientWidth,
        height: els.chartWrapper.clientHeight,
        lines: reconLines
    });
}

window.addEventListener('resize', () => { resizeReconCanvas(); drawReconOverlay(); });

// Hook into recon updates
const _origStartReconUpdates2 = startReconUpdates;
startReconUpdates = function(symbol) {
    _origStartReconUpdates2(symbol);
    setTimeout(() => { ensureReconCanvas(); drawReconOverlay(); }, 100);
};

const _origLoadReconDensities2 = loadReconDensities;
loadReconDensities = async function(symbol) {
    await _origLoadReconDensities2(symbol);
    setTimeout(() => { drawReconOverlay(); }, 50);
};

// Subscribe to chart time scale changes
function hookReconOverlayToChart() {
    if (!chart || !chart.timeScale) return;
    try {
        chart.timeScale().subscribeVisibleTimeRangeChange(() => {
            drawReconOverlay();
        });
        chart.timeScale().subscribeVisibleLogicalRangeChange(() => {
            drawReconOverlay();
        });
    } catch (e) {}
}