// ==========================================
// collage.js — КОЛЛАЖ ГРУПП МОНЕТ
// ==========================================

window.collageState = null;
window.collageOverlayMode = false;
let collageCharts = [];

// Layout: rows x cols
let collageLayout = localStorage.getItem('collageLayout') || '2x2';

function getCollageRowsCols() {
    const parts = collageLayout.split('x');
    return { rows: parseInt(parts[0]) || 2, cols: parseInt(parts[1]) || 2 };
}

function changeCollageLayout(value) {
    collageLayout = value;
    localStorage.setItem('collageLayout', value);
    const sel = document.getElementById('collageLayoutSelect');
    if (sel) sel.value = value;
    if (window.collageState) renderCollagePage();
}

// Переменные для умного обновления скальпа в коллаже
let collageScalpTimer = null;
let collageRefreshTimer = null;
let collageScalpCache = {};

function openCollage(colorId) {
    const symbols = Object.keys(coinColors).filter(s => coinColors[s] === colorId).sort();
    if (symbols.length < 2) return;
    enterCollage(symbols, colorId);
}

function enterCollage(symbols, colorId) {
    if (!symbols || symbols.length < 1) return;
    window.collageState = { colorId: colorId || null, symbols, page: 0 };
    els.chartWrapper.style.display = 'none';

    // Показать Recon-панель в коллаже
    try {
        const reconContainer = document.getElementById('reconPanelContainer');
        if (reconContainer) { reconContainer.style.display = 'flex'; reconContainer.style.visibility = 'visible'; }
        if (typeof ensureReconPanel === 'function') ensureReconPanel();
        if (typeof renderReconPanel === 'function') renderReconPanel();
    } catch (e) {
        console.error('Recon panel error in collage:', e);
    }

    const historyBtn = document.getElementById('loadHistoryBtn');
    if (historyBtn) historyBtn.style.display = 'none';
    const tigerLinkBtn = document.getElementById('tigerLinkBtn');
    if (tigerLinkBtn) tigerLinkBtn.style.display = 'none';

    els.chartHint.style.display = 'none';
    const titleWrap = document.getElementById('chart-title') ? document.getElementById('chart-title').parentElement : null;
    if (titleWrap) titleWrap.style.display = 'none';
    const resetBtn = document.querySelector('.chart-reset-btn');
    if (resetBtn) resetBtn.style.display = 'none';
    els.drawingToolsPanel.style.display = 'none';
    els.chartWatermark.style.display = 'none';
    els.pencilCanvas.style.display = 'none';
    els.rulerMeasurement.style.display = 'none';

    const wrap = document.getElementById('collageWrap');
    if (wrap) wrap.style.display = 'grid';

    const sel = document.getElementById('collageLayoutSelect');
    if (sel) sel.value = collageLayout;

    renderCollagePage();

    // Периодическое обновление списка монет коллажа по частоте из настроек
    if (collageRefreshTimer) clearInterval(collageRefreshTimer);
    const freqMs = ((typeof getCollageSettings === 'function' ? (getCollageSettings().frequency || 30) : 30)) * 1000;
    collageRefreshTimer = setInterval(() => {
        if (!window.collageState) { clearInterval(collageRefreshTimer); collageRefreshTimer = null; return; }
        if (typeof getCollageSymbols !== 'function') return;
        const s = (typeof getCollageSettings === 'function') ? getCollageSettings() : null;
        const newSymbols = getCollageSymbols(s);
        if (newSymbols.length > 0 && JSON.stringify(newSymbols) !== JSON.stringify(window.collageState.symbols)) {
            window.collageState.symbols = newSymbols;
            window.collageState.page = 0;
            renderCollagePage();
        }
    }, freqMs);
}

function exitCollage() {
    if (!window.collageState) return;

    // 🔹 Останавливаем умное обновление скальпа
    stopCollageScalpUpdates();
    stopCollageReconUpdates();

    destroyCollageCharts();
    window.collageState = null;

    const wrap = document.getElementById('collageWrap');
    if (wrap) { wrap.style.display = 'none'; wrap.innerHTML = ''; }
    const reconContainer = document.getElementById('reconPanelContainer');
    if (reconContainer) reconContainer.style.display = 'none';
    const controls = document.getElementById('collageControls');
    if (controls) controls.style.display = 'none';

    els.chartWrapper.style.display = '';
    const titleWrap = document.getElementById('chart-title') ? document.getElementById('chart-title').parentElement : null;
    if (titleWrap) titleWrap.style.display = 'flex';
    const resetBtn = document.querySelector('.chart-reset-btn');
    if (resetBtn) resetBtn.style.display = ''; resetBtn.style.zIndex = '20'; resetBtn.style.position = 'absolute'; resetBtn.style.top = '8px'; resetBtn.style.right = '12px';;
    els.drawingToolsPanel.style.display = showDrawingTools ? 'flex' : 'none';
    els.pencilCanvas.style.display = '';

    const historyBtn = document.getElementById('loadHistoryBtn');
    if (historyBtn) historyBtn.style.display = '';

    if (chart) {
        chart.applyOptions({ width: els.chartWrapper.clientWidth, height: els.chartWrapper.clientHeight });

        // 🔹 ИСПРАВЛЕНИЕ: восстанавливаем рисунки основного графика после выхода из коллажа
        requestAnimationFrame(() => {
            if (typeof initPencilCanvas === 'function') initPencilCanvas();
            if (typeof redrawAllPersistentDrawings === 'function') redrawAllPersistentDrawings();
        });
    }
}


function openChartOverlay(symbol) {
    window.collageOverlayMode = true;
    els.chartWrapper.style.display = '';
    els.chartWrapper.classList.add('active');
    els.chartWrapper.style.position = 'absolute';
    els.chartWrapper.style.inset = '0';
    els.chartWrapper.style.zIndex = '10';

    const titleWrap = document.getElementById('chart-title') ? document.getElementById('chart-title').parentElement : null;
    if (titleWrap) titleWrap.style.display = 'flex';
    const resetBtn = document.querySelector('.chart-reset-btn');
    if (resetBtn) { resetBtn.style.display = ''; resetBtn.style.zIndex = '20'; resetBtn.style.position = 'absolute'; resetBtn.style.top = '8px'; resetBtn.style.right = '12px';; resetBtn.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 14h6v6M20 10h-6V4M4 20l7-7M20 4l-7 7"/></svg>'; resetBtn.onclick = closeChartOverlay; }
    els.drawingToolsPanel.style.display = showDrawingTools ? 'flex' : 'none';
    els.chartWatermark.style.display = '';
    els.pencilCanvas.style.display = '';
    const historyBtn = document.getElementById('loadHistoryBtn');
    if (historyBtn) historyBtn.style.display = '';
    const tigerLinkBtn = document.getElementById('tigerLinkBtn');
    if (tigerLinkBtn) { tigerLinkBtn.style.display = ''; tigerLinkBtn.style.zIndex = '20'; }

    openChart(symbol);
}

function closeChartOverlay() {
    const wasCollage = !!window.collageState;
    window.collageOverlayMode = false;
    // Очистить график
    if (wsCandles) { wsCandles.onclose = null; wsCandles.close(); wsCandles = null; }
    if (wsTrades) { wsTrades.onclose = null; wsTrades.onmessage = null; wsTrades.onerror = null; wsTrades.close(); wsTrades = null; }
    stopReconUpdates();
    if (densityUpdateTimer) { clearInterval(densityUpdateTimer); densityUpdateTimer = null; }
    if (scalpUpdateTimer) { clearInterval(scalpUpdateTimer); scalpUpdateTimer = null; }

    els.chartWrapper.style.display = 'none';
    els.chartWrapper.style.position = '';
    els.chartWrapper.style.inset = '';
    els.chartWrapper.style.zIndex = '';
    els.chartWrapper.classList.remove('active');

    if (wasCollage) {
        // Вернуться в режим коллажа
        const _wrap = document.getElementById('collageWrap');
        if (_wrap) _wrap.style.display = 'grid';
        const _controls = document.getElementById('collageControls');
        if (_controls) _controls.style.display = 'flex';
        const _reconContainer = document.getElementById('reconPanelContainer');
        if (_reconContainer && typeof reconEnabled !== 'undefined' && reconEnabled) {
            _reconContainer.style.display = 'flex';
            _reconContainer.style.visibility = 'visible';
            _reconContainer.style.opacity = '1';
            if (typeof ensureReconPanel === 'function') ensureReconPanel();
            if (typeof renderReconPanel === 'function') renderReconPanel();
        }
        const tigerLinkBtn2 = document.getElementById('tigerLinkBtn');
        if (tigerLinkBtn2) tigerLinkBtn2.style.display = 'none';
        const activeSymbols = collageCharts.map(e => e.symbol);
        if (typeof startCollageScalpUpdates === 'function') startCollageScalpUpdates(activeSymbols);
        if (typeof reconEnabled !== 'undefined' && reconEnabled && typeof startCollageReconUpdates === 'function') startCollageReconUpdates(activeSymbols);
        return;
    }

    // Выход из коллажа при закрытии overlay (если коллажа не было)
    window.collageState = null;
    const _wrap = document.getElementById('collageWrap');
    if (_wrap) { _wrap.style.display = 'none'; _wrap.innerHTML = ''; }
    const _reconContainer = document.getElementById('reconPanelContainer');
    if (_reconContainer) { _reconContainer.style.visibility = 'hidden'; _reconContainer.style.opacity = '0'; }
    const _controls = document.getElementById('collageControls');
    if (_controls) _controls.style.display = 'none';

    // Восстановить обычный пустой вид (как при загрузке страницы)
    els.chartWrapper.style.display = '';
    els.chartHint.style.display = '';
    const titleWrap = document.getElementById('chart-title') ? document.getElementById('chart-title').parentElement : null;
    if (titleWrap) titleWrap.style.display = 'none';
    const resetBtn = document.querySelector('.chart-reset-btn');
    if (resetBtn) { resetBtn.style.display = 'none'; resetBtn.innerHTML = '✕ Сброс'; resetBtn.onclick = function() { closeChart(); }; }
    els.drawingToolsPanel.style.display = 'none';
    els.chartWatermark.style.display = 'none';
    els.pencilCanvas.style.display = 'none';
    const historyBtn = document.getElementById('loadHistoryBtn');
    if (historyBtn) historyBtn.style.display = 'none';
    const tigerLinkBtn = document.getElementById('tigerLinkBtn');
    if (tigerLinkBtn) tigerLinkBtn.style.display = 'none';
}

function openCollageFromModal(colorId) {
    const inst = bootstrap.Modal.getInstance(document.getElementById('coinGroupsModal'));
    if (inst) inst.hide();
    openCollage(colorId);
}

function collagePrevPage() {
    if (!window.collageState || window.collageState.page === 0) return;
    window.collageState.page--;
    renderCollagePage();
}

function collageNextPage() {
    if (!window.collageState) return;
    const { rows, cols } = getCollageRowsCols();
    const perPage = rows * cols;
    const pages = Math.ceil(window.collageState.symbols.length / perPage);
    if (window.collageState.page < pages - 1) {
        window.collageState.page++;
        renderCollagePage();
    }
}

function updateCollageControls(pages) {
    const controls = document.getElementById('collageControls');
    if (!controls) return;
    controls.style.display = 'flex';
    const multi = pages > 1;
    document.getElementById('collagePrev').style.display = multi ? 'inline-block' : 'none';
    document.getElementById('collageNext').style.display = multi ? 'inline-block' : 'none';
    const info = document.getElementById('collagePageInfo');
    info.style.display = multi ? 'inline-block' : 'none';
    info.textContent = `${window.collageState.page + 1}/${pages}`;
}

function destroyCollageCharts() {
    for (const entry of collageCharts) {
        try { if (entry.ws) { entry.ws.onclose = null; entry.ws.close(); } } catch(e) {}
        try { entry.chart.remove(); } catch(e) {}
        try {
            const container = entry.container;
            if (container) {
                container.querySelectorAll('.collage-drawing-canvas').forEach(canvas => canvas.remove());
            }
        } catch(e) {}
    }
    collageCharts = [];
}

function renderCollagePage() {
    destroyCollageCharts();
    const wrap = document.getElementById('collageWrap');
    if (!wrap || !window.collageState) return;
    wrap.innerHTML = '';

    const { rows: gridRows, cols: gridCols } = getCollageRowsCols();
    const perPage = gridRows * gridCols;
    const pages = Math.ceil(window.collageState.symbols.length / perPage);
    const pageSymbols = window.collageState.symbols.slice(window.collageState.page * perPage, window.collageState.page * perPage + perPage);
    const count = pageSymbols.length;

    let cols, rows;
    cols = gridCols;
    rows = gridRows;

    wrap.style.gridTemplateColumns = `repeat(${cols}, 1fr)`;
    wrap.style.gridTemplateRows = `repeat(${rows}, 1fr)`;
    wrap.style.gap = '2px';

    for (let i = 0; i < cols * rows; i++) {
        const cell = document.createElement('div');
        cell.style.cssText = 'position:relative; background:#0f0f0f; overflow:hidden; min-height:0; min-width:0;';
        const sym = pageSymbols[i];

        if (sym) {
            cell.innerHTML = `
                <div class="collage-label" id="collageLabel_${i}"></div>
                <div id="collageChart_${i}" style="width:100%;height:100%;"></div>
            `;
            cell.addEventListener('contextmenu', (e) => {
                e.preventDefault();
                openChartOverlay(sym);
            });
        } else {
            cell.innerHTML = '<div style="position:absolute; inset:0; display:flex; align-items:center; justify-content:center; color:#555555; font-size:12px; text-transform:uppercase; letter-spacing:1px;">Пусто</div>';
        }
        wrap.appendChild(cell);
        if (sym) initCollageChart(i, sym);
    }
    updateCollageControls(pages);

    // 🔹 ЗАПУСК УМНОГО ОБНОВЛЕНИЯ СКАЛЬПА ТОЛЬКО ДЛЯ ТЕКУЩИХ ВИДИМЫХ МОНЕТ
    const activeSymbols = collageCharts.map(e => e.symbol);
    startCollageScalpUpdates(activeSymbols);
    if (typeof reconEnabled !== 'undefined' && reconEnabled) startCollageReconUpdates(activeSymbols);
}

function initCollageChart(index, symbol) {
    const container = document.getElementById('collageChart_' + index);
    if (!container) return;

    const chart = LightweightCharts.createChart(container, {
        width: container.clientWidth,
        height: container.clientHeight,
        layout: { background: { color: '#0f0f0f' }, textColor: '#666666', fontSize: 9 },
        grid: { vertLines: { color: '#141414' }, horzLines: { color: '#141414' } },
        timeScale: { timeVisible: true, secondsVisible: false, borderColor: '#222222', rightOffset: 6, barSpacing: 4 },
        rightPriceScale: { borderColor: '#222222', scaleMargins: { top: 0.1, bottom: 0.2 } },
        crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
        handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
        handleScale: { mouseWheel: true, pinch: true, axisPressedMouseMove: true, axisDoubleClickReset: true },
    });

    const candleSeries = chart.addCandlestickSeries({
        upColor: '#22c55e', downColor: '#ef4444', borderVisible: false,
        wickUpColor: '#22c55e', wickDownColor: '#ef4444'
    });
    const volumeSeries = chart.addHistogramSeries({ priceFormat: { type: 'volume' }, priceScaleId: 'volume' });
    chart.priceScale('volume').applyOptions({ visible: false, scaleMargins: { top: 0.85, bottom: 0 } });

    // 🔹 Добавлен массив scalpLines для отслеживания и очистки линий
    const entry = { chart, candleSeries, volumeSeries, ws: null, symbol, container, data: null, scalpLinesMap: new Map(), reconLinesMap: new Map() };
    collageCharts.push(entry);

    const coin = allCoins.find(c => c.symbol === symbol);
    const change = coin ? coin.change : 0;
    const label = document.getElementById('collageLabel_' + index);
    if (label) {
        label.innerHTML = `<span style="font-weight:700; color:#ffffff;">${symbol}</span> <span style="color:${change >= 0 ? '#22c55e' : '#ef4444'};">${change >= 0 ? '+' : ''}${change}%</span>`;
    }

    fetch(`/api/candles/${symbol}/?tf=${currentTF}`)
        .then(r => r.ok ? r.json() : [])
        .then(history => {
            if (!history || !history.length) return;
            const data = history.slice(-200).map(c => ({ ...c, time: safeTime(c.time) }));
            entry.data = data;

            const first = data[0].close;
            const precision = first < 1 ? (first < 0.01 ? 8 : 5) : 2;
            const minMove = first < 1 ? (first < 0.01 ? 0.00000001 : 0.00001) : 0.01;
            candleSeries.applyOptions({ priceFormat: { type: 'price', precision, minMove } });
            candleSeries.setData(data);
            volumeSeries.setData(data.map(c => ({
                time: c.time, value: c.volume,
                color: c.close >= c.open ? 'rgba(200,200,200,0.5)' : 'rgba(80,80,80,0.6)'
            })));
            chart.timeScale().fitContent();

            // 🔹 1. Загрузка плотностей скальпа
            drawScalpOnCollageChart(symbol, candleSeries, entry);

            // 🔹 1b. Загрузка Recon-плотностей
            if (typeof reconEnabled !== 'undefined' && reconEnabled) drawReconOnCollageChart(symbol, candleSeries, entry);

            // 🔹 2. Горизонтальные линии
            const hLines = (window.savedHorizontalLines && window.savedHorizontalLines[symbol]) || [];
            hLines.forEach(hl => {
                try {
                    candleSeries.createPriceLine({
                        price: hl.price, color: (hl.color && typeof hl.color === 'string') ? hl.color : '#f59e0b80',
                        lineWidth: 1, lineStyle: LightweightCharts.LineStyle.Dashed, axisLabelVisible: false
                    });
                } catch(e) {}
            });

            // 🔹 3. Алерты
            const alerts = (window.savedAlerts && window.savedAlerts[symbol]) || [];
            alerts.forEach(alert => {
                try {
                    candleSeries.createPriceLine({
                        price: alert.price || alert.value, color: '#ef444480',
                        lineWidth: 1, lineStyle: LightweightCharts.LineStyle.Dotted, axisLabelVisible: false
                    });
                } catch(e) {}
            });

            // 🔹 4. Canvas-рисунки (трендовые + карандаш)
            requestAnimationFrame(() => {
                drawCollageDrawings(chart, candleSeries, container, symbol, entry.data);
            });

            chart.timeScale().subscribeVisibleLogicalRangeChange(() => {
                requestAnimationFrame(() => {
                    drawCollageDrawings(chart, candleSeries, container, symbol, entry.data);
                });
            });
        })
        .catch(() => {});

    const ws = new WebSocket(`wss://fstream.binance.com/market/ws/${symbol.toLowerCase()}usdt@kline_${currentTF}`);
    entry.ws = ws;
    ws.onmessage = (e) => {
        try {
            const d = JSON.parse(e.data);
            if (!d.k) return;
            const k = d.k;
            const candle = {
                time: Math.floor(k.t / 1000), open: parseFloat(k.o), high: parseFloat(k.h),
                low: parseFloat(k.l), close: parseFloat(k.c), volume: parseFloat(k.v)
            };
            candleSeries.update(candle);
            volumeSeries.update({
                time: candle.time, value: candle.volume,
                color: candle.close >= candle.open ? 'rgba(200,200,200,0.5)' : 'rgba(80,80,80,0.6)'
            });
        } catch (err) {}
    };
}

// ==========================================
// Принудительная очистка скальпа на всех графиках коллажа
// ==========================================
function clearAllCollageScalpLines() {
    for (const entry of collageCharts) {
        if (entry && entry.scalpLinesMap && entry.scalpLinesMap.size > 0) {
            for (const [key, line] of entry.scalpLinesMap) {
                try { entry.candleSeries.removePriceLine(line); } catch(e) {}
            }
            entry.scalpLinesMap.clear();
        }
    }
    collageScalpCache = {};
}


// ==========================================
// УМНОЕ ОБНОВЛЕНИЕ СКАЛЬПА В КОЛЛАЖЕ
// ==========================================
function startCollageScalpUpdates(symbols) {
    if (collageScalpTimer) clearInterval(collageScalpTimer);
    collageScalpCache = {};

const freq = (typeof getCollageSettings === 'function') ? (getCollageSettings().frequency || 5) * 1000 : 5000;
    collageScalpTimer = setInterval(async () => {
        if (!window.collageState) {
stopCollageScalpUpdates();
    stopCollageReconUpdates();
    if (collageRefreshTimer) { clearInterval(collageRefreshTimer); collageRefreshTimer = null; }
            return;
        }

        // 🔹 Если скальп выключен — очищаем линии и выходим
        if (typeof scalpEnabled !== 'undefined' && !scalpEnabled) {
            clearAllCollageScalpLines();
            return;
        }

        for (const sym of symbols) {
            try {
                // 🔹 ВАЖНО: Используем ТОТ ЖЕ запрос, что и при первой отрисовке
                // (те же настройки бирж из scalpExchanges)
                const loadList = [];
                for (const exId in scalpExchanges) {
                    const ex = scalpExchanges[exId];
                    if (!ex || !ex.enabled) continue;
                    if (ex.markets && ex.markets.futures) {
                        loadList.push({ exchange: exId, minVol: ex.minVolumeFutures });
                    }
                }

                if (loadList.length === 0) continue;

                // Собираем плотности со всех бирж (как в drawScalpOnCollageChart)
                let allDensities = [];
                for (const item of loadList) {
                    try {
                        const res = await fetch(`/api/scalp/${sym}/?min_volume=${item.minVol}&market=futures&limit=20`);
                        if (!res.ok) continue;
                        const data = await res.json();

                        const exchangeData = data.by_exchange?.[item.exchange] || [];
                        const filtered = exchangeData.filter(d => (d.age_seconds || 0) >= 180);
                        allDensities = allDensities.concat(filtered);
                    } catch (e) {}
                }

                // Сортируем и берём топ-15 (как в drawScalpOnCollageChart)
                allDensities.sort((a, b) => parseFloat(b.volume) - parseFloat(a.volume));
                const topDensities = allDensities.slice(0, 15);

                // 🔹 ВАЖНО: Сигнатура теперь по ВСЕМ топ-15, а не только по 10
                const signature = topDensities
                    .map(d => `${d.exchange}-${d.price}-${d.volume}`)
                    .join('|');

                // Если данные не изменились, пропускаем перерисовку
                if (collageScalpCache[sym] === signature) continue;

                // Данные изменились! Обновляем кэш и перерисовываем
                collageScalpCache[sym] = signature;

                const entry = collageCharts.find(e => e.symbol === sym);
                if (entry && entry.candleSeries) {
                    await drawScalpOnCollageChart(sym, entry.candleSeries, entry);
                }
            } catch (e) {
                // Игнорируем ошибки сети для отдельных монет
            }
        }
    }, freq); // Обновление по настройке частоты
}

function stopCollageScalpUpdates() {
    if (collageScalpTimer) {
        clearInterval(collageScalpTimer);
        collageScalpTimer = null;
    }
    collageScalpCache = {};
}

// ==========================================
// ОТРИСОВКА RECON-ПЛОТНОСТЕЙ НА МИНИ-ГРАФИКЕ
// ==========================================
async function drawReconOnCollageChart(symbol, candleSeries, entry) {
    if (typeof reconEnabled === 'undefined' || !reconEnabled || (typeof reconAllEnabled !== 'undefined' && !reconAllEnabled) || !entry || !entry.reconLinesMap) return;
    if (typeof RECON_EXCHANGES === 'undefined') return;

    // Очистить старые recon-линии
    entry.reconLinesMap.forEach((line) => { try { candleSeries.removePriceLine(line); } catch(e) {} });
    entry.reconLinesMap.clear();

    const allDensities = [];
    const tasks = [];
    for (const ex of RECON_EXCHANGES) {
        for (const market of ['spot', 'futures']) {
            if (typeof reconMarkets !== 'undefined' && reconMarkets[ex.id] && !reconMarkets[ex.id][market]) continue;
            tasks.push(
                (typeof fetchReconMarket === 'function' ? fetchReconMarket(ex.id, symbol, market) : Promise.resolve([]))
                    .then(d => ({ ex: ex.id, market, data: d }))
                    .catch(() => ({ ex: ex.id, market, data: null }))
            );
        }
    }
    if (tasks.length === 0) return;

    const results = await Promise.all(tasks);
    for (const r of results) {
        if (!r.data || !Array.isArray(r.data)) continue;
        const ex = RECON_EXCHANGES.find(e => e.id === r.ex);
        if (!ex) continue;
        const isAlpha = r.ex === 'binance_alpha';
        const suffix = isAlpha ? 'A' : (r.market === 'futures' ? 'F' : 'S');
        const top = r.data.slice().sort((a, b) => b.volume - a.volume).slice(0, 20);
        top.forEach(d => {
            try {
                const line = candleSeries.createPriceLine({
                    price: d.price, color: 'rgba(255, 255, 255, 0.5)', lineWidth: 1,
                    lineStyle: LightweightCharts.LineStyle.Solid, axisLabelVisible: true,
                    axisLabelColor: '#ffffff', axisLabelBackgroundColor: 'rgba(100, 100, 100, 0.7)',
                    title: `${ex.label}-${suffix} ${typeof formatVolumeText === 'function' ? formatVolumeText(d.volume) : d.volume}`
                });
                entry.reconLinesMap.set(`${r.ex}-${r.market}-${d.price}`, line);
            } catch (e) {}
        });
    }
}

// ==========================================
// УМНОЕ ОБНОВЛЕНИЕ RECON В КОЛЛАЖЕ
// ==========================================
let collageReconTimer = null;
let collageReconCache = {};

function startCollageReconUpdates(symbols) {
    if (collageReconTimer) clearInterval(collageReconTimer);
    collageReconCache = {};

    collageReconTimer = setInterval(async () => {
        if (!window.collageState) { stopCollageReconUpdates(); return; }
        if (typeof reconEnabled === 'undefined' || !reconEnabled || (typeof reconAllEnabled !== 'undefined' && !reconAllEnabled)) {
            // Recon выключен — очистить все линии
            for (const entry of collageCharts) {
                if (entry.reconLinesMap) {
                    entry.reconLinesMap.forEach((line) => { try { entry.candleSeries.removePriceLine(line); } catch(e) {} });
                    entry.reconLinesMap.clear();
                }
            }
            collageReconCache = {};
            return;
        }

        for (const sym of symbols) {
            try {
                const entry = collageCharts.find(e => e.symbol === sym);
                if (!entry || !entry.candleSeries || !entry.reconLinesMap) continue;

                const allDensities = [];
                const tasks = [];
                for (const ex of (typeof RECON_EXCHANGES !== 'undefined' ? RECON_EXCHANGES : [])) {
                    for (const market of ['spot', 'futures']) {
                        if (typeof reconMarkets !== 'undefined' && reconMarkets[ex.id] && !reconMarkets[ex.id][market]) continue;
                        tasks.push(
                            (typeof fetchReconMarket === 'function' ? fetchReconMarket(ex.id, sym, market) : Promise.resolve([]))
                                .then(d => ({ ex: ex.id, market, data: d }))
                                .catch(() => ({ ex: ex.id, market, data: null }))
                        );
                    }
                }
                if (tasks.length === 0) continue;

                const results = await Promise.all(tasks);
                for (const r of results) {
                    if (!r.data || !Array.isArray(r.data)) continue;
                    const top = r.data.slice().sort((a, b) => b.volume - a.volume).slice(0, 20);
                    top.forEach(d => allDensities.push({ ...d, exchange: r.ex, market: r.market }));
                }

                const signature = allDensities.map(d => `${d.exchange}-${d.price}-${d.volume}`).join('|');
                if (collageReconCache[sym] === signature) continue;
                collageReconCache[sym] = signature;

                // Обновить линии (без мерцания)
                const newKeys = new Set();
                const newDataMap = new Map();
                allDensities.forEach(d => {
                    const key = `${d.exchange}-${d.market}-${d.price}`;
                    newKeys.add(key);
                    newDataMap.set(key, d);
                });

                for (const [key, line] of entry.reconLinesMap) {
                    if (!newKeys.has(key)) {
                        try { entry.candleSeries.removePriceLine(line); } catch(e) {}
                        entry.reconLinesMap.delete(key);
                    }
                }

                for (const [key, d] of newDataMap) {
                    if (entry.reconLinesMap.has(key)) continue;
                    const ex = (typeof RECON_EXCHANGES !== 'undefined' ? RECON_EXCHANGES : []).find(e => e.id === d.exchange);
                    const isAlpha = d.exchange === 'binance_alpha';
                    const suffix = isAlpha ? 'A' : (d.market === 'futures' ? 'F' : 'S');
                    const volumeText = typeof formatVolumeText === 'function' ? formatVolumeText(d.volume) : d.volume;
                    try {
                        const line = entry.candleSeries.createPriceLine({
                            price: d.price, color: 'rgba(255, 255, 255, 0.5)', lineWidth: 1,
                            lineStyle: LightweightCharts.LineStyle.Solid, axisLabelVisible: true,
                            axisLabelColor: '#ffffff', axisLabelBackgroundColor: 'rgba(100, 100, 100, 0.7)',
                            title: `${ex ? ex.label : d.exchange}-${suffix} ${volumeText}`
                        });
                        entry.reconLinesMap.set(key, line);
                    } catch (e) {}
                }
            } catch (e) {}
        }
    }, 5000);
}

function stopCollageReconUpdates() {
    if (collageReconTimer) { clearInterval(collageReconTimer); collageReconTimer = null; }
    collageReconCache = {};
}

// Синхронизация Recon-состояния с коллажем (вызывается при переключении в панели Recon)
function syncCollageReconState() {
    if (!window.collageState) return;
    const enabled = (typeof reconEnabled !== 'undefined' && reconEnabled) && (typeof reconAllEnabled === 'undefined' || reconAllEnabled);
    // Всегда очищаем все линии сначала
    for (const entry of collageCharts) {
        if (entry.reconLinesMap) {
            entry.reconLinesMap.forEach((line) => { try { entry.candleSeries.removePriceLine(line); } catch(e) {} });
            entry.reconLinesMap.clear();
        }
    }
    collageReconCache = {};
    if (!enabled) return;
    // Перерисовать только включённые
    const symbols = collageCharts.map(e => e.symbol);
    for (const sym of symbols) {
        const entry = collageCharts.find(e => e.symbol === sym);
        if (entry) drawReconOnCollageChart(sym, entry.candleSeries, entry);
    }
}

// ==========================================
// ОТРИСОВКА RECON-ПЛОТНОСТЕЙ НА МИНИ-ГРАФИКЕ
// ==========================================
async function drawReconOnCollageChart(symbol, candleSeries, entry) {
    if (typeof reconEnabled === 'undefined' || !reconEnabled || (typeof reconAllEnabled !== 'undefined' && !reconAllEnabled) || !entry || !entry.reconLinesMap) return;
    if (typeof RECON_EXCHANGES === 'undefined') return;

    // Очистить старые recon-линии
    entry.reconLinesMap.forEach((line) => { try { candleSeries.removePriceLine(line); } catch(e) {} });
    entry.reconLinesMap.clear();

    const allDensities = [];
    const tasks = [];
    for (const ex of RECON_EXCHANGES) {
        for (const market of ['spot', 'futures']) {
            if (typeof reconMarkets !== 'undefined' && reconMarkets[ex.id] && !reconMarkets[ex.id][market]) continue;
            tasks.push(
                (typeof fetchReconMarket === 'function' ? fetchReconMarket(ex.id, symbol, market) : Promise.resolve([]))
                    .then(d => ({ ex: ex.id, market, data: d }))
                    .catch(() => ({ ex: ex.id, market, data: null }))
            );
        }
    }
    if (tasks.length === 0) return;

    const results = await Promise.all(tasks);
    for (const r of results) {
        if (!r.data || !Array.isArray(r.data)) continue;
        const ex = RECON_EXCHANGES.find(e => e.id === r.ex);
        if (!ex) continue;
        const isAlpha = r.ex === 'binance_alpha';
        const suffix = isAlpha ? 'A' : (r.market === 'futures' ? 'F' : 'S');
        const top = r.data.slice().sort((a, b) => b.volume - a.volume).slice(0, 20);
        top.forEach(d => {
            try {
                const line = candleSeries.createPriceLine({
                    price: d.price, color: 'rgba(255, 255, 255, 0.5)', lineWidth: 1,
                    lineStyle: LightweightCharts.LineStyle.Solid, axisLabelVisible: true,
                    axisLabelColor: '#ffffff', axisLabelBackgroundColor: 'rgba(100, 100, 100, 0.7)',
                    title: `${ex.label}-${suffix} ${typeof formatVolumeText === 'function' ? formatVolumeText(d.volume) : d.volume}`
                });
                entry.reconLinesMap.set(`${r.ex}-${r.market}-${d.price}`, line);
            } catch (e) {}
        });
    }
}

// ==========================================
// УМНОЕ ОБНОВЛЕНИЕ RECON В КОЛЛАЖЕ
// ==========================================

function startCollageReconUpdates(symbols) {
    if (collageReconTimer) clearInterval(collageReconTimer);
    collageReconCache = {};

    collageReconTimer = setInterval(async () => {
        if (!window.collageState) { stopCollageReconUpdates(); return; }
        if (typeof reconEnabled === 'undefined' || !reconEnabled || (typeof reconAllEnabled !== 'undefined' && !reconAllEnabled)) {
            // Recon выключен — очистить все линии
            for (const entry of collageCharts) {
                if (entry.reconLinesMap) {
                    entry.reconLinesMap.forEach((line) => { try { entry.candleSeries.removePriceLine(line); } catch(e) {} });
                    entry.reconLinesMap.clear();
                }
            }
            collageReconCache = {};
            return;
        }

        for (const sym of symbols) {
            try {
                const entry = collageCharts.find(e => e.symbol === sym);
                if (!entry || !entry.candleSeries || !entry.reconLinesMap) continue;

                const allDensities = [];
                const tasks = [];
                for (const ex of (typeof RECON_EXCHANGES !== 'undefined' ? RECON_EXCHANGES : [])) {
                    for (const market of ['spot', 'futures']) {
                        if (typeof reconMarkets !== 'undefined' && reconMarkets[ex.id] && !reconMarkets[ex.id][market]) continue;
                        tasks.push(
                            (typeof fetchReconMarket === 'function' ? fetchReconMarket(ex.id, sym, market) : Promise.resolve([]))
                                .then(d => ({ ex: ex.id, market, data: d }))
                                .catch(() => ({ ex: ex.id, market, data: null }))
                        );
                    }
                }
                if (tasks.length === 0) continue;

                const results = await Promise.all(tasks);
                for (const r of results) {
                    if (!r.data || !Array.isArray(r.data)) continue;
                    const top = r.data.slice().sort((a, b) => b.volume - a.volume).slice(0, 20);
                    top.forEach(d => allDensities.push({ ...d, exchange: r.ex, market: r.market }));
                }

                const signature = allDensities.map(d => `${d.exchange}-${d.price}-${d.volume}`).join('|');
                if (collageReconCache[sym] === signature) continue;
                collageReconCache[sym] = signature;

                // Обновить линии (без мерцания)
                const newKeys = new Set();
                const newDataMap = new Map();
                allDensities.forEach(d => {
                    const key = `${d.exchange}-${d.market}-${d.price}`;
                    newKeys.add(key);
                    newDataMap.set(key, d);
                });

                for (const [key, line] of entry.reconLinesMap) {
                    if (!newKeys.has(key)) {
                        try { entry.candleSeries.removePriceLine(line); } catch(e) {}
                        entry.reconLinesMap.delete(key);
                    }
                }

                for (const [key, d] of newDataMap) {
                    if (entry.reconLinesMap.has(key)) continue;
                    const ex = (typeof RECON_EXCHANGES !== 'undefined' ? RECON_EXCHANGES : []).find(e => e.id === d.exchange);
                    const isAlpha = d.exchange === 'binance_alpha';
                    const suffix = isAlpha ? 'A' : (d.market === 'futures' ? 'F' : 'S');
                    const volumeText = typeof formatVolumeText === 'function' ? formatVolumeText(d.volume) : d.volume;
                    try {
                        const line = entry.candleSeries.createPriceLine({
                            price: d.price, color: 'rgba(255, 255, 255, 0.5)', lineWidth: 1,
                            lineStyle: LightweightCharts.LineStyle.Solid, axisLabelVisible: true,
                            axisLabelColor: '#ffffff', axisLabelBackgroundColor: 'rgba(100, 100, 100, 0.7)',
                            title: `${ex ? ex.label : d.exchange}-${suffix} ${volumeText}`
                        });
                        entry.reconLinesMap.set(key, line);
                    } catch (e) {}
                }
            } catch (e) {}
        }
    }, 5000);
}

function stopCollageReconUpdates() {
    if (collageReconTimer) { clearInterval(collageReconTimer); collageReconTimer = null; }
    collageReconCache = {};
}

// Синхронизация Recon-состояния с коллажем (вызывается при переключении в панели Recon)
function syncCollageReconState() {
    if (!window.collageState) return;
    const enabled = (typeof reconEnabled !== 'undefined' && reconEnabled) && (typeof reconAllEnabled === 'undefined' || reconAllEnabled);
    // Всегда очищаем все линии сначала
    for (const entry of collageCharts) {
        if (entry.reconLinesMap) {
            entry.reconLinesMap.forEach((line) => { try { entry.candleSeries.removePriceLine(line); } catch(e) {} });
            entry.reconLinesMap.clear();
        }
    }
    collageReconCache = {};
    if (!enabled) return;
    // Перерисовать только включённые
    const symbols = collageCharts.map(e => e.symbol);
    for (const sym of symbols) {
        const entry = collageCharts.find(e => e.symbol === sym);
        if (entry) drawReconOnCollageChart(sym, entry.candleSeries, entry);
}
}

// ==========================================
// ОТРИСОВКА СКАЛЬПА НА МИНИ-ГРАФИКЕ (БЕЗ МЕРЦАНИЯ)
// ==========================================
async function drawScalpOnCollageChart(symbol, candleSeries, entry) {
    if (typeof scalpExchanges === 'undefined' || typeof scalpEnabled === 'undefined' || !scalpEnabled) return;
    if (!entry || !entry.scalpLinesMap) return;

    // 1. СНАЧАЛА загружаем новые данные (старые линии остаются на месте!)
    const loadList = [];
    for (const exId in scalpExchanges) {
        const ex = scalpExchanges[exId];
        if (!ex || !ex.enabled) continue;
        if (ex.markets && ex.markets.futures) {
            loadList.push({ exchange: exId, market: 'futures', minVol: ex.minVolumeFutures });
        }
    }

    if (loadList.length === 0) return;

    let allDensities = [];
    for (const item of loadList) {
        try {
            const res = await fetch(`/api/scalp/${symbol}/?min_volume=${item.minVol}&market=${item.market}&limit=20`);
            if (!res.ok) continue;
            const data = await res.json();

            const exchangeData = data.by_exchange?.[item.exchange] || [];
            const filtered = exchangeData.filter(d => (d.age_seconds || 0) >= 180);
            allDensities = allDensities.concat(filtered);
        } catch (e) {}
    }

    // Сортируем и берём топ-15
    allDensities.sort((a, b) => parseFloat(b.volume) - parseFloat(a.volume));
    const topDensities = allDensities.slice(0, 15);

    const PREFIX = { binance: 'BI', bybit: 'BY', okx: 'OK', gate: 'G', mexc: 'MX', bitget: 'BG' };

    // 2. Строим набор новых ключей
    const newKeys = new Set();
    const newDataMap = new Map();

    topDensities.forEach(d => {
        const priceKey = `${d.exchange}-${d.price}`;
        newKeys.add(priceKey);
        newDataMap.set(priceKey, d);
    });

    // 3. Удаляем ТОЛЬКО те линии, которых больше нет в новых данных
    for (const [key, line] of entry.scalpLinesMap) {
        if (!newKeys.has(key)) {
            try { candleSeries.removePriceLine(line); } catch(e) {}
            entry.scalpLinesMap.delete(key);
        }
    }

    // 4. Для каждой новой плотности: обновляем существующую или создаём новую
    for (const [key, d] of newDataMap) {
        const volumeNum = parseFloat(d.volume) || 0;
        let volumeText = volumeNum >= 1000000
            ? (volumeNum / 1000000).toFixed(1) + 'M'
            : (volumeNum / 1000).toFixed(0) + 'K';
        const lineColor = volumeNum < 500000 ? 'rgba(251, 191, 36, 0.9)' : 'rgba(186, 85, 211, 0.9)';
        const exchangePrefix = PREFIX[d.exchange] || d.exchange.slice(0, 2).toUpperCase();
        const title = `${exchangePrefix} ${volumeText}`;

        if (entry.scalpLinesMap.has(key)) {
            // 🔹 Линия уже существует — просто обновляем цвет и заголовок (БЕЗ пересоздания!)
            try {
                entry.scalpLinesMap.get(key).applyOptions({
                    color: lineColor,
                    title: title
                });
            } catch(e) {}
        } else {
            // 🔹 Новая линия — создаём
            try {
                const line = candleSeries.createPriceLine({
                    price: d.price,
                    color: lineColor,
                    lineWidth: 1,
                    lineStyle: LightweightCharts.LineStyle.Solid,
                    axisLabelVisible: true,
                    title: title
                });
                entry.scalpLinesMap.set(key, line);
            } catch (e) {}
        }
    }
}

// ==========================================
// ОТРИСОВКА КАРАНДАША И ТРЕНДОВЫХ ЛИНИЙ
// ==========================================
function drawCollageDrawings(chart, candleSeries, container, symbol, chartData) {
    if (typeof window.savedTrendLines === 'undefined' || typeof window.savedPencilDrawings === 'undefined') return;

    const trendLines = window.savedTrendLines[symbol] || [];
    const pencilStrokes = window.savedPencilDrawings[symbol] || [];

    if (trendLines.length === 0 && pencilStrokes.length === 0) return;

    let canvas = container.querySelector('.collage-drawing-canvas');
    if (!canvas) {
        canvas = document.createElement('canvas');
        canvas.className = 'collage-drawing-canvas';
        canvas.style.cssText = 'position:absolute; top:0; left:0; width:100%; height:100%; pointer-events:none; z-index:5;';
        container.appendChild(canvas);
    }

    const rect = container.getBoundingClientRect();
    canvas.width = rect.width;
    canvas.height = rect.height;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    // 🔹 Умный хелпер с точным fallback через getVisibleLogicalRange
    const getXY = (time, price) => {
        let x = chart.timeScale().timeToCoordinate(time);
        let y = candleSeries.priceToCoordinate(price);

        if (x !== null && y !== null) return { x, y };

        // Fallback для X через видимый диапазон (если timeToCoordinate вернул null)
        if (x === null && chartData && chartData.length > 1) {
            const visibleRange = chart.timeScale().getVisibleLogicalRange();
            if (visibleRange && visibleRange.to !== visibleRange.from) {
                const lastCandle = chartData[chartData.length - 1];
                const lastX = chart.timeScale().timeToCoordinate(lastCandle.time);
                if (lastX !== null) {
                    const secondsPerBar = {'1m':60,'3m':180,'5m':300,'15m':900,'30m':1800,'1h':3600,'2h':7200,'4h':14400,'6h':21600,'8h':28800,'12h':43200,'1d':86400,'3d':259200,'1w':604800,'1M':2592000}[currentTF] || 60;
                    const barsOffset = (time - lastCandle.time) / secondsPerBar;
                    const chartWidth = container.clientWidth;
                    const barsCount = visibleRange.to - visibleRange.from;
                    const pixelsPerBar = chartWidth / barsCount;
                    x = lastX + (barsOffset * pixelsPerBar);
                }
            }
        }
        return { x, y };
    };

    // Трендовые линии
    ctx.strokeStyle = '#f59e0b80';
    ctx.lineWidth = 1;
    ctx.setLineDash([]);
    trendLines.forEach(tl => {
        try {
            const p1 = getXY(tl.time1, tl.price1);
            const p2 = getXY(tl.time2, tl.price2);
            if (p1.x !== null && p1.y !== null && p2.x !== null && p2.y !== null) {
                ctx.beginPath();
                ctx.moveTo(p1.x, p1.y);
                ctx.lineTo(p2.x, p2.y);
                ctx.stroke();
            }
        } catch(e) {}
    });

    // Карандашные рисунки
    if (pencilStrokes.length > 0) {
        ctx.strokeStyle = '#f59e0b80';
        ctx.lineWidth = 1.5;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        ctx.setLineDash([]);

        pencilStrokes.forEach(stroke => {
            if (!Array.isArray(stroke) || stroke.length < 2) return;
            ctx.beginPath();
            let started = false;
            for (const point of stroke) {
                const p = getXY(point.time, point.price);
                if (p.x === null || p.y === null) { started = false; continue; }
                if (!started) { ctx.moveTo(p.x, p.y); started = true; }
                else { ctx.lineTo(p.x, p.y); }
            }
            ctx.stroke();
        });
    }
}
