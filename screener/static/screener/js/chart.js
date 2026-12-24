// ==========================================
// chart.js — ГРАФИК
// Открытие/закрытие, загрузка данных, кэш, статистика
// ==========================================

// --- Кэш свечей ---
const candlesCache = new Map();
const CACHE_TTL = 60000;

// --- Автоподгрузка истории при прокрутке влево ---
let historyAutoLoading = false;
let historyLoaded = false;

// ==========================================
// ВОДЯНОЙ ЗНАК
// ==========================================
function updateWatermark() {
    if (currentSymbol && els.chartWatermark) {
        els.watermarkSymbol.textContent = currentSymbol;
        els.watermarkTF.textContent = currentTF;
        els.chartWatermark.style.display = 'block';
    }
}

// ==========================================
// КОПИРОВАНИЕ СИМВОЛА
// ==========================================
function copySymbolToClipboard() {
    if (!currentSymbol) return;
    navigator.clipboard.writeText(`${currentSymbol}USDT`).then(() => {
        els.chartTitle.classList.add('copied');
        setTimeout(() => { els.chartTitle.classList.remove('copied'); }, 600);
    }).catch(err => console.error('Ошибка копирования:', err));
}

// ==========================================
// СТАТИСТИКА НАД ГРАФИКОМ (объём + NATR)
// ==========================================
function updateChartStats() {
    const el = document.getElementById('chartStats');
    if (!el || !currentSymbol) return;
    const coin = allCoins.find(c => c.symbol === currentSymbol);
    const natr = natrData[currentSymbol] || {};
    const vol = coin ? `$${fmt(coin.volume)}` : '—';
    const n1 = (natr.natr_1m30 !== undefined && natr.natr_1m30 !== null) ? natr.natr_1m30 : null;
    const n5 = (natr.natr_5m14 !== undefined && natr.natr_5m14 !== null) ? natr.natr_5m14 : null;
    const natrColor = (v) => v > 1.0 ? '#ef4444' : v > 0.3 ? '#f59e0b' : '#22c55e';
    const n1Html = n1 !== null ? `<span style="color:${natrColor(n1)}; font-weight:600;">${n1.toFixed(1)}</span>` : '<span style="color:#6b7280;">-</span>';
    const n5Html = n5 !== null ? `<span style="color:${natrColor(n5)}; font-weight:600;">${n5.toFixed(1)}</span>` : '<span style="color:#6b7280;">-</span>';
    const change24h = coin && coin.change !== undefined && coin.change !== null ? coin.change : null;
    const changeColor = change24h !== null ? (change24h >= 0 ? '#22c55e' : '#ef4444') : '#6b7280';
    const changePrefix = change24h !== null ? (change24h >= 0 ? '+' : '') : '';
    const changeHtml = change24h !== null
        ? `<span style="color:${changeColor}; font-weight:700;">${changePrefix}${change24h.toFixed(2)}%</span>`
        : '<span style="color:#6b7280;">—</span>';
    el.innerHTML = `24ч: ${changeHtml}` +
                   `&nbsp;&nbsp;|&nbsp;&nbsp;` +
                   `Vol: <span style="color:#e5e5e5; font-weight:600;">${vol}</span>` +
                   `&nbsp;&nbsp;|&nbsp;&nbsp;NATR 1m: ${n1Html}` +
                   `&nbsp;&nbsp;|&nbsp;&nbsp;NATR 5m: ${n5Html}`;
}

// ==========================================
// ЗАКРЫТИЕ ГРАФИКА
// ==========================================
function closeChart() {
    if (window.collageOverlayMode) { closeChartOverlay(); return; }
    // Сохранить рисунки текущего символа перед закрытием
    if (currentSymbol) {
        if (typeof saveCurrentDrawings === 'function') {
            saveCurrentDrawings(currentSymbol);
        }
    }
    
    clearSpecificDrawings('trendlines');
    clearSpecificDrawings('horizontalLines');
    clearSpecificDrawings('pencil');
    clearSpecificDrawings('ruler');
    for (const id of Object.keys(chartAlertLines)) AlertManager.removeLine(id);
    clearDensityLines();
    if (densityUpdateTimer) { clearInterval(densityUpdateTimer); densityUpdateTimer = null; }
    previousDensities = { future: [], spot: [] };
    clearScalpLines();
    previousScalpData = {};
    if (scalpUpdateTimer) { clearInterval(scalpUpdateTimer); scalpUpdateTimer = null; }
    stopReconUpdates();
    if (wsCandles) { wsCandles.onclose = null; wsCandles.close(); wsCandles = null; }
    if (wsTrades) { wsTrades.onclose = null; wsTrades.onmessage = null; wsTrades.onerror = null; wsTrades.close(); wsTrades = null; }
    if (els.chartWrapper) els.chartWrapper.style.display = '';
    if (chart) { try { chart.remove(); } catch(e) {} chart = null; candleSeries = null; volumeSeries = null; }
    chartAlertLines = {};
    tradeBuffer = []; lastCandlePrice = null;
    els.chartTitle.textContent = '';
    const statsEl = document.getElementById('chartStats');
    if (statsEl) statsEl.textContent = '';
    els.chartWrapper.classList.remove('active');
    els.chartHint.style.display = 'block'; els.chartWatermark.style.display = 'none';
    closeTradesOverlay(); currentSymbol = '';
    const tooltip = document.getElementById('volumeTooltip');
    if (tooltip) tooltip.classList.remove('visible');
}

// ==========================================
// ПРИМЕНЕНИЕ НАСТРОЕК К ГРАФИКУ
// ==========================================
function applyChartSettingsToChart(settings) {
    if (!chart || !settings) return;
    window.__lastChartSettings = settings;
    try {
        // Поддержка новой вложенной структуры и обратная совместимость со старой плоской
        const colors = settings.colors || {};
        const display = settings.display || {};
        const chartBg = colors.chartBg || settings.colorChartBg;
        const colorGrid = colors.grid || display.colorGrid || settings.colorGrid || '#1f1f1f';
        const candleUp = colors.candleUp || settings.colorCandleUp;
        const candleDown = colors.candleDown || settings.colorCandleDown;
        const volumeUp = colors.volumeUp || settings.colorVolumeUp || 'rgba(200, 200, 200, 0.6)';
        const volumeDown = colors.volumeDown || settings.colorVolumeDown || 'rgba(80, 80, 80, 0.7)';
        const showGrid = typeof display.showGrid === 'boolean' ? display.showGrid : typeof settings.showGrid === 'boolean' ? settings.showGrid : true;
        const volumeHistogram = typeof display.volumeHistogram === 'boolean' ? display.volumeHistogram : typeof settings.showVolumeHistogram === 'boolean' ? settings.showVolumeHistogram : true;

        if (chartBg) {
            chart.applyOptions({ layout: { background: { color: chartBg } } });
        }
        if (typeof showGrid === 'boolean') {
            chart.applyOptions({
                grid: {
                    vertLines: { color: colorGrid, visible: showGrid },
                    horzLines: { color: colorGrid, visible: showGrid }
                }
            });
        }
        if (candleSeries) {
            if (candleUp) candleSeries.applyOptions({ upColor: candleUp });
            if (candleDown) candleSeries.applyOptions({ downColor: candleDown });
            if (candleUp) candleSeries.applyOptions({ wickUpColor: candleUp });
            if (candleDown) candleSeries.applyOptions({ wickDownColor: candleDown });
        }
        if (volumeSeries) {
            if (typeof volumeHistogram === 'boolean') {
                volumeSeries.applyOptions({ visible: volumeHistogram });
            }
            if (window.candleData && volumeSeries) {
                volumeSeries.setData(window.candleData.filter(c => c.volume !== undefined).map(c => ({
                    time: safeTime(c.time),
                    value: c.volume,
                    color: c.close >= c.open ? volumeUp : volumeDown
                })));
            }
        }
        // Make drawing-tool settings available to drawings.js (colors/styles/thickness/opacity)
        if (settings.tools) {
            window.drawingToolSettings = settings.tools;
        }
        if (typeof redrawAllPersistentDrawings === 'function') {
            redrawAllPersistentDrawings();
        }
        // перерисовать линии алертов с новыми настройками цвета/толщины/прозрачности
        try {
            if (typeof AlertManager !== 'undefined' && typeof currentSymbol !== 'undefined' && currentSymbol && typeof AlertManager.restoreLines === 'function') {
                AlertManager.restoreLines(currentSymbol);
            }
        } catch (e) { /* ignore */ }
    } catch (e) {
        console.error('applyChartSettingsToChart error:', e);
    }
}
window.applyChartSettingsToChart = applyChartSettingsToChart;
window.getChartSettings = () => (typeof window.getChartSettingsData === 'function' ? window.getChartSettingsData() : null);

// ==========================================
// ОТКРЫТИЕ ГРАФИКА
// ==========================================
async function openChart(symbol) {
    if (collageState && !window.collageOverlayMode) {
        try { exitCollage(); } catch(e) { console.error('exitCollage error:', e); }
        window.collageState = null;
        const _wrap = document.getElementById('collageWrap');
        if (_wrap) { _wrap.style.display = 'none'; }
        const _controls = document.getElementById('collageControls');
        if (_controls) _controls.style.display = 'none';
        if (els.chartWrapper) els.chartWrapper.style.display = '';
    }
    if (wsCandles) { wsCandles.onclose = null; wsCandles.close(); wsCandles = null; }
    if (wsTrades) { wsTrades.onclose = null; wsTrades.onmessage = null; wsTrades.onerror = null; wsTrades.close(); wsTrades = null; }
    if (typeof clearDensityLines === 'function') clearDensityLines(); if (densityUpdateTimer) { clearInterval(densityUpdateTimer); densityUpdateTimer = null; }
    if (typeof clearScalpLines === 'function') clearScalpLines(); previousScalpData = {}; if (scalpUpdateTimer) { clearInterval(scalpUpdateTimer); scalpUpdateTimer = null; }
    stopReconUpdates();
    currentSymbol = symbol;
    updateActiveCoinHighlight();
    els.chartHint.style.display = 'none'; els.chartWrapper.classList.add('active');
    const resetBtn = document.querySelector('.chart-reset-btn');
    if (resetBtn && !window.collageOverlayMode) { resetBtn.style.display = ''; resetBtn.textContent = '✕ Сброс'; resetBtn.onclick = function() { closeChart(); }; }
    tradeBuffer = []; lastCandlePrice = null;
    historyLoaded = false;
    historyAutoLoading = false;
    // Сбрасываем текст кнопки истории при открытии новой монеты
    const historyBtn = document.getElementById('loadHistoryBtn');
    if (historyBtn) {
        historyBtn.style.display = '';
        historyBtn.textContent = 'Загрузить историю';
        historyBtn.title = 'Загрузить глубокую историю свечей';
    }
    const tigerLinkBtn = document.getElementById('tigerLinkBtn');
    if (tigerLinkBtn) {
        tigerLinkBtn.style.display = '';
    }
    if (els.chartWrapper) els.chartWrapper.style.display = '';
    if (chart) { try { chart.remove(); } catch(e) {} chart = null; candleSeries = null; volumeSeries = null; }
    try {
        chart = LightweightCharts.createChart(els.chartWrapper, {
            width: els.chartWrapper.clientWidth,
            height: els.chartWrapper.clientHeight,
            layout: { background: { color: '#0f0f0f' }, textColor: '#999999' },
            grid: { vertLines: { color: '#1f1f1f', visible: gridEnabled }, horzLines: { color: '#1f1f1f', visible: gridEnabled } },
            timeScale: { timeVisible: true, secondsVisible: false, borderColor: '#333333', rightOffset: 50, barSpacing: 10 },
            rightPriceScale: { borderColor: '#333333', scaleMargins: { top: 0.1, bottom: 0.25 }, autoScale: true },
            crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
        });
         candleSeries = chart.addCandlestickSeries({ upColor: '#22c55e', downColor: '#ef4444', borderVisible: false, wickUpColor: '#22c55e', wickDownColor: '#ef4444', lastValueVisible: false });
         if (typeof hookReconOverlayToChart === 'function') hookReconOverlayToChart();
         if (typeof hookScalpOverlayToChart === 'function') hookScalpOverlayToChart();
        volumeSeries = chart.addHistogramSeries({ priceFormat: { type: 'volume' }, priceScaleId: 'volume', scaleMargins: { top: 0.85, bottom: 0 } });
        chart.priceScale('volume').applyOptions({ visible: false, scaleMargins: { top: 0.85, bottom: 0 } });
        if (volumeSeries) volumeSeries.applyOptions({ visible: volumeHistogramEnabled });

        // Применить сохранённые/дефолтные настройки отображения к новому графику
        try {
            if (typeof window.getChartSettings === 'function' && typeof applyChartSettingsToChart === 'function') {
                applyChartSettingsToChart(window.getChartSettings());
            }
        } catch (e) { /* no settings yet */ }

        chart.subscribeCrosshairMove((param) => {
            if (isMagnetEnabled) updateMagnetIndicator(param);
            if (isPencilEnabled && isDrawing) handlePencilDraw(param);
            if (isTrendLineEnabled && isDrawingTrendLine && trendLinePreview && param.point) {
                const price = candleSeries.coordinateToPrice(param.point.y);
                const time = param.time || getTimeByX(param.point.x);
                const logicalIndex = getLogicalIndexByX(param.point.x);
                if (price && time) {
                    trendLinePreview.time2 = time;
                    trendLinePreview.price2 = price;
                    trendLinePreview.logicalIndex2 = logicalIndex;
                    redrawAllPersistentDrawings();
                }
            }
            if (isRectEnabled && isDrawingRect && rectPreview && param.point) {
                const price = candleSeries.coordinateToPrice(param.point.y);
                const time = param.time || getTimeByX(param.point.x);
                const logicalIndex = getLogicalIndexByX(param.point.x);
                if (price && time) {
                    rectPreview.time2 = time;
                    rectPreview.price2 = price;
                    rectPreview.logicalIndex2 = logicalIndex;
                    redrawAllPersistentDrawings();
                }
            }
            if (isChannelEnabled && isDrawingChannel && channelPreview && param.point) {
                const price = candleSeries.coordinateToPrice(param.point.y);
                const time = param.time || getTimeByX(param.point.x);
                const logicalIndex = getLogicalIndexByX(param.point.x);
                if (price && time) {
                    if (channelPreview.stage === 1) {
                        // Update point B
                        channelPreview.timeB = time;
                        channelPreview.priceB = price;
                        channelPreview.logicalIndexB = logicalIndex;
                    } else if (channelPreview.stage === 2) {
                        // Update point C
                        channelPreview.timeC = time;
                        channelPreview.priceC = price;
                        channelPreview.logicalIndexC = logicalIndex;
                    }
                    redrawAllPersistentDrawings();
                }
            }
            // ТУЛТИП ОБЪЁМА
            if (param.time && volumeSeries && param.point) {
                const chartHeight = els.chartWrapper.clientHeight;
                const volumeAreaTop = chartHeight * 0.85;
                if (param.point.y >= volumeAreaTop) {
                    const volumeData = param.seriesData.get(volumeSeries);
                    const candleData = param.seriesData.get(candleSeries);
                    if (volumeData && candleData) {
                        const tooltip = document.getElementById('volumeTooltip');
                        const isUp = candleData.close >= candleData.open;
                        const colorClass = isUp ? 'vol-up' : 'vol-down';
                        tooltip.innerHTML = `
                            <div class="vol-label">Объём</div>
                            <div class="vol-value ${colorClass}">${fmt(volumeData.value)}</div>
                            <div style="font-size:10px; color:#666666; margin-top:2px;">
                                ${candleData.open.toFixed(currentPrecision)} → ${candleData.close.toFixed(currentPrecision)}
                            </div>
                        `;
                        tooltip.classList.add('visible');
                        const rect = els.chartWrapper.getBoundingClientRect();
                        const x = param.point.x + rect.left + 15;
                        const y = param.point.y + rect.top - 40;
                        tooltip.style.left = x + 'px';
                        tooltip.style.top = y + 'px';
                    } else {
                        const tooltip = document.getElementById('volumeTooltip');
                        if (tooltip) tooltip.classList.remove('visible');
                    }
                } else {
                    const tooltip = document.getElementById('volumeTooltip');
                    if (tooltip) tooltip.classList.remove('visible');
                }
            } else {
                const tooltip = document.getElementById('volumeTooltip');
                if (tooltip) tooltip.classList.remove('visible');
            }
        });

        chart.subscribeClick(handleChartClick);
        chart.timeScale().subscribeVisibleLogicalRangeChange(redrawAllPersistentDrawings);
        chart.timeScale().subscribeVisibleTimeRangeChange(() => {
            requestAnimationFrame(() => {
                if (typeof updateAllDensityLines === 'function') updateAllDensityLines();
            });
        });
        chart.timeScale().subscribeVisibleLogicalRangeChange(redrawAllPersistentDrawings);
        chart.timeScale().subscribeVisibleLogicalRangeChange(() => {
            if (!chart || historyAutoLoading || historyLoaded) return;
            const range = chart.timeScale().getVisibleLogicalRange();
            if (range && range.from < -2) {
                loadChartHistory(true);
            }
        });
        chart.timeScale().subscribeSizeChange(() => { setTimeout(() => { initPencilCanvas(); }, 150); });

        let isRedrawScheduled = false;
        els.chartWrapper.addEventListener('mousemove', () => {
            if (activeTrendlines.length > 0 || pencilStrokes.length > 0 || rulerFixedMeasurement) {
                if (!isRedrawScheduled) {
                    isRedrawScheduled = true;
                    requestAnimationFrame(() => { redrawAllPersistentDrawings(); isRedrawScheduled = false; });
                }
            }
        }, { passive: true });

        els.chartWrapper.addEventListener('mousedown', (e) => {
            if (!isAnyDrawingToolEnabled()) {
                const rect = els.chartWrapper.getBoundingClientRect();
                const x = e.clientX - rect.left;
                const y = e.clientY - rect.top;
                const found = (typeof findDrawingAt === 'function') ? findDrawingAt(x, y) : null;
                if (found && e.button === 0) {
                    selectedDrawing = found;
                    isDraggingDrawing = true;
                    const price = candleSeries.coordinateToPrice(y);
                    const time = chart.timeScale().coordinateToTime(x) || getTimeByX(x);
                    if (found.type === 'trendline') {
                        const tl = activeTrendlines[found.index];
                        dragStart = { price: price, time: time, orig: { price1: tl.price1, price2: tl.price2, time1: tl.time1, time2: tl.time2 } };
                    } else if (found.type === 'horizontal') {
                        const hl = activeHorizontalLines[found.index];
                        dragStart = { price: price, time: time, orig: { price: hl.price, time: hl.time, time2: hl.time2 } };
                    } else if (found.type === 'rect') {
                        const rect = activeRectangles[found.index];
                        dragStart = { price: price, time: time, orig: { price1: rect.price1, price2: rect.price2, time1: rect.time1, time2: rect.time2 } };
                    } else if (found.type === 'channel') {
                        const ch = activeChannels[found.index];
                        dragStart = { price: price, time: time, orig: { priceA: ch.priceA, priceB: ch.priceB, priceC: ch.priceC, timeA: ch.timeA, timeB: ch.timeB, timeC: ch.timeC } };
                    } else {
                        dragStart = { price: price, time: time };
                    }
                    if (typeof redrawAllPersistentDrawings === 'function') redrawAllPersistentDrawings();
                    if (chart) chart.applyOptions({ handleScroll: { mouseWheel: true, pressedMouseMove: false } });
                    e.preventDefault(); e.stopPropagation();
                    return;
                } else if (e.button === 0) {
                    if (selectedDrawing) { selectedDrawing = null; if (typeof redrawAllPersistentDrawings === 'function') redrawAllPersistentDrawings(); }
                }
            }
            if (isRulerEnabled && e.button === 0) {
                e.preventDefault(); e.stopPropagation();
                rulerFixedMeasurement = null;
                els.rulerMeasurement.style.display = 'none';
                const rect = els.chartWrapper.getBoundingClientRect();
                const x = e.clientX - rect.left;
                const y = e.clientY - rect.top;
                const price = candleSeries.coordinateToPrice(y);
                const time = chart.timeScale().coordinateToTime(x) || getTimeByX(x);
                const logicalIndex = getLogicalIndexByX(x);
                if (price && (time || logicalIndex !== null)) {
                    rulerStartPoint = { time: time || 0, price, x, y, logicalIndex };
                    rulerCurrentPoint = { time: time || 0, price, x, y, logicalIndex };
                    isRulerDragging = true;
                    isRulerMiddleClickDrag = false;
                    initPencilCanvas();
                    redrawAllPersistentDrawings();
                }
            }
            else if (e.button === 1) {
                e.preventDefault(); e.stopPropagation();
                rulerFixedMeasurement = null;
                els.rulerMeasurement.style.display = 'none';
                const rect = els.chartWrapper.getBoundingClientRect();
                const x = e.clientX - rect.left;
                const y = e.clientY - rect.top;
                const price = candleSeries.coordinateToPrice(y);
                const time = chart.timeScale().coordinateToTime(x) || getTimeByX(x);
                const logicalIndex = getLogicalIndexByX(x);
                if (price && (time || logicalIndex !== null)) {
                    rulerStartPoint = { time: time || 0, price, x, y, logicalIndex };
                    rulerCurrentPoint = { time: time || 0, price, x, y, logicalIndex };
                    isRulerDragging = true;
                    isRulerMiddleClickDrag = true;
                    initPencilCanvas();
                    redrawAllPersistentDrawings();
                }
            }
            else if (isPencilEnabled && e.button === 0) {
                isDrawing = true;
                initPencilCanvas();
            }
        });

        els.chartWrapper.addEventListener('auxclick', (e) => {
            if (e.button === 1) { e.preventDefault(); e.stopPropagation(); }
        });

        els.chartWrapper.addEventListener('mousemove', (e) => {
            if (isDraggingDrawing && selectedDrawing) {
                const rect = els.chartWrapper.getBoundingClientRect();
                const x = e.clientX - rect.left;
                const y = e.clientY - rect.top;
                const price = candleSeries.coordinateToPrice(y);
                const time = chart.timeScale().coordinateToTime(x) || getTimeByX(x);
                if (price !== null && time !== null) {
                    updateDrawing(selectedDrawing, price, time);
                    if (typeof redrawAllPersistentDrawings === 'function') redrawAllPersistentDrawings();
                }
                return;
            }
            if (isRulerDragging && rulerStartPoint) {
                const rect = els.chartWrapper.getBoundingClientRect();
                const x = e.clientX - rect.left;
                const y = e.clientY - rect.top;
                const price = candleSeries.coordinateToPrice(y);
                const time = chart.timeScale().coordinateToTime(x) || getTimeByX(x);
                const logicalIndex = getLogicalIndexByX(x);
                if (price && (time || logicalIndex !== null)) {
                    rulerCurrentPoint = {
                        time: time || 0, price, x, y,
                        logicalIndex: logicalIndex !== null ? logicalIndex : rulerCurrentPoint.logicalIndex
                    };
                    redrawAllPersistentDrawings();
                    showRulerMeasurement(rulerStartPoint, rulerCurrentPoint);
                }
            }
        });

        els.chartWrapper.addEventListener('mouseup', (e) => {
            if (isDraggingDrawing) {
                isDraggingDrawing = false;
                if (typeof saveDrawingChanges === 'function') saveDrawingChanges();
                dragStart = null;
                if (chart) chart.applyOptions({ handleScroll: { mouseWheel: true, pressedMouseMove: true } });
                if (typeof redrawAllPersistentDrawings === 'function') redrawAllPersistentDrawings();
            }
            if (isPencilEnabled && e.button === 0) {
                finishPencilStroke();
                if (isPencilEnabled) {
                    isPencilEnabled = false;
                    updateToolUI('pencilBtn', false);
                    if (chart) chart.applyOptions({ handleScroll: { mouseWheel: true, pressedMouseMove: true } });
                    redrawAllPersistentDrawings();
                }
            }
            if (isRulerEnabled && e.button === 0 && isRulerDragging) {
                isRulerDragging = false;
                rulerStartPoint = null;
                rulerCurrentPoint = null;
                els.rulerMeasurement.style.display = 'none';
                redrawAllPersistentDrawings();
                if (isRulerEnabled) {
                    isRulerEnabled = false;
                    updateToolUI('rulerBtn', false);
                    if (chart) chart.applyOptions({ handleScroll: { mouseWheel: true, pressedMouseMove: true } });
                }
            }
            if (!isRulerEnabled && e.button === 1 && isRulerDragging) {
                e.preventDefault(); e.stopPropagation();
                isRulerDragging = false;
                rulerStartPoint = null;
                rulerCurrentPoint = null;
                els.rulerMeasurement.style.display = 'none';
                redrawAllPersistentDrawings();
            }
        });

        els.chartWrapper.addEventListener('mouseleave', () => {
            if (isDraggingDrawing) {
                isDraggingDrawing = false;
                if (typeof saveDrawingChanges === 'function') saveDrawingChanges();
                dragStart = null;
                if (chart) chart.applyOptions({ handleScroll: { mouseWheel: true, pressedMouseMove: true } });
                if (typeof redrawAllPersistentDrawings === 'function') redrawAllPersistentDrawings();
            }
            if (isPencilEnabled) {
                finishPencilStroke();
                if (isPencilEnabled) {
                    isPencilEnabled = false;
                    updateToolUI('pencilBtn', false);
                    if (chart) chart.applyOptions({ handleScroll: { mouseWheel: true, pressedMouseMove: true } });
                    redrawAllPersistentDrawings();
                }
            }
            if (isRulerDragging) {
                isRulerDragging = false;
                rulerStartPoint = null;
                rulerCurrentPoint = null;
                els.rulerMeasurement.style.display = 'none';
                redrawAllPersistentDrawings();
                isRulerMiddleClickDrag = false;
                if (isRulerEnabled) {
                    isRulerEnabled = false;
                    updateToolUI('rulerBtn', false);
                    if (chart) chart.applyOptions({ handleScroll: { mouseWheel: true, pressedMouseMove: true } });
                }
            }
        });
    } catch (e) { console.error('Chart init error:', e); return; }

    // Восстановить рисунки для текущего символа
    if (typeof restoreDrawingsForSymbol === 'function') {
        restoreDrawingsForSymbol(symbol);
    }
    if (densityEnabled) startDensityUpdates(symbol);
    if (scalpEnabled && !scalpSettingsPending) startScalpUpdates(symbol);
    await loadChartData(symbol, currentTF);
    startCandleWebSocket(symbol, currentTF);
    AlertManager.restoreLines(symbol);
    updateWatermark();
    updateChartStats();
    if (els.tradesOverlay.classList.contains('active')) startTradesStream(symbol);
    if (reconEnabled) startReconUpdates(symbol);
    // Фоновая загрузка глубокой истории без блокировки UI (с сохранением вида)
    setTimeout(() => {
        if (currentSymbol === symbol && !historyLoaded) loadChartHistory(true);
    }, 400);
}

// ==========================================
// ЗАГРУЗКА ДАННЫХ ГРАФИКА
// ==========================================
async function loadChartData(symbol, tf) {
    if (!chart || !candleSeries) return;
    els.chartTitle.textContent = `${symbol}/USDT`;
    const cacheKey = `${symbol}_${tf}`;
    const cached = candlesCache.get(cacheKey);
    if (cached && (Date.now() - cached.timestamp < CACHE_TTL)) {
        applyCandlesToChart(cached.data);
        return;
    }
    try {
        const res = await fetch(`/api/candles/${symbol}/?tf=${tf}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const history = await res.json();
        if (!history || history.length === 0) throw new Error('Пустая история');
        const limitedHistory = history.slice(-300);
        candlesCache.set(cacheKey, {
            data: limitedHistory,
            timestamp: Date.now()
        });
        applyCandlesToChart(limitedHistory);
    } catch (err) {
        els.chartTitle.textContent = `Ошибка: ${err.message}`;
        console.error('loadChartData error:', err);
    }
}

// ==========================================
// ПРИМЕНЕНИЕ СВЕЧЕЙ К ГРАФИКУ
// ==========================================
function applyCandlesToChart(history, fitContentFlag = true) {
    const firstPrice = history[0].close;
    currentPrecision = firstPrice < 1 ? (firstPrice < 0.01 ? 8 : 5) : 2;
    const minMove = firstPrice < 1 ? (firstPrice < 0.01 ? 0.00000001 : 0.00001) : 0.01;
    candleSeries.applyOptions({
        priceFormat: { type: 'price', precision: currentPrecision, minMove: minMove }
    });
    candleSeries.setData(history.map(c => ({ ...c, time: safeTime(c.time) })));
    window.candleData = history.map(c => ({ ...c, time: safeTime(c.time) }));
    if (history.some(c => c.volume !== undefined)) {
        const ls = window.__lastChartSettings || {};
        const vUp = ls.colorVolumeUp || 'rgba(200, 200, 200, 0.6)';
        const vDown = ls.colorVolumeDown || 'rgba(80, 80, 80, 0.7)';
        volumeSeries.setData(history.map(c => ({
            time: safeTime(c.time),
            value: c.volume,
            color: c.close >= c.open ? vUp : vDown
        })));
    }
    requestAnimationFrame(() => {
        if (chart && fitContentFlag) chart.timeScale().fitContent();
    });
}
// ==========================================
// ЗАГРУЗКА ГЛУБОКОЙ ИСТОРИИ
// ==========================================

async function loadChartHistory(preserveView = false) {
    if (!currentSymbol || !currentTF) {
        console.warn('Нет активного символа или таймфрейма для загрузки истории');
        return;
    }
    if (historyAutoLoading) return;
    // Ручная перезагрузка разрешена даже после загрузки; автоподгрузка — только один раз
    if (preserveView && historyLoaded) return;
    
    const btn = document.getElementById('loadHistoryBtn');
    if (btn) {
        btn.disabled = true;
        btn.classList.add('loading');
        btn.textContent = 'Загрузка...';
        btn.title = 'Загрузка истории...';
    }
    
    const prevVisibleRange = preserveView && chart ? chart.timeScale().getVisibleRange() : null;
    historyAutoLoading = true;
    try {
        const url = `/api/candles-history/${currentSymbol}/?tf=${currentTF}`;
        const response = await fetch(url);
        
        if (!response.ok) {
            let body = '';
            try { body = await response.text(); } catch (e) {}
            throw new Error(`HTTP ${response.status}: ${(body || response.statusText || '').slice(0, 300)}`);
        }
        
        const history = await response.json();
        
        if (Array.isArray(history) && history.length > 0) {
            // Объединяем текущие свечи с историей (удаляем дубликаты)
            const currentData = candleSeries.data() || [];
            const historyMap = new Map();
            
            // Сначала добавляем всю историю
            history.forEach(candle => {
                const time = safeTime(candle.time);
                historyMap.set(time, candle);
            });
            
            // Затем добавляем текущие свечи (более новые)
            currentData.forEach(candle => {
                const existing = historyMap.get(candle.time);
                historyMap.set(candle.time, existing ? { ...existing, ...candle, volume: candle.volume ?? existing.volume } : candle);
            });
            
            // Сортируем по времени
            const mergedData = Array.from(historyMap.values())
                .sort((a, b) => a.time - b.time);
            
            // Применяем к графику
            applyCandlesToChart(mergedData, !preserveView);
            
            // Обновляем кэш
            const cacheKey = `${currentSymbol}_${currentTF}`;
            candlesCache.set(cacheKey, {
                data: mergedData,
                timestamp: Date.now()
            });
            
            historyLoaded = true;
            
            // Уведомление
            const oldCount = currentData.length;
            const newCount = mergedData.length;
            console.log(`✓ История загружена: ${oldCount} → ${newCount} свечей (+${history.length} исторических)`);
            
            if (btn) {
                // Обновляем текст кнопки на "История за [таймфрейм]"
                updateHistoryButtonTextAfterLoad();
                // Кратковременная подсветка успеха
                btn.style.color = '#3b82f6';
                btn.style.borderColor = '#3b82f6';
                setTimeout(() => {
                    if (btn) {
                        btn.style.color = '';
                        btn.style.borderColor = '';
                    }
                }, 2000);
            }
        } else {
            console.warn('История пуста или неверный формат данных');
            if (btn) {
                btn.title = 'Нет исторических данных';
                // Если данных нет, возвращаем исходный текст
                btn.textContent = 'Загрузить историю';
                btn.title = 'Загрузить глубокую историю свечей';
            }
        }
    } catch (error) {
        console.error('Ошибка загрузки истории:', error);
        // Не блокируем alert, пока оставим console.error
        if (btn) {
            btn.title = `Ошибка: ${error.message.substring(0, 50)}...`;
            // При ошибке возвращаем исходный текст
            btn.textContent = 'Загрузить историю';
            btn.title = 'Загрузить глубокую историю свечей';
        }
    } finally {
        historyAutoLoading = false;
        if (btn) {
            btn.disabled = false;
            btn.classList.remove('loading');
            // Текст остается "История за [таймфрейм]" если загрузка успешна, 
            // или восстанавливается к "Загрузить историю" если ошибка
            // (это решает updateHistoryButtonTextAfterLoad())
        }
    }
}

// ==========================================
// ФУНКЦИЯ ДЛЯ ОБНОВЛЕНИЯ ТЕКСТА КНОПКИ ИСТОРИИ ПОСЛЕ ЗАГРУЗКИ
// ==========================================

function updateHistoryButtonTextAfterLoad() {
    const btn = document.getElementById('loadHistoryBtn');
    if (!btn || !currentTF) return;
    
    const tfMap = {
        '1m':  '3 дня',
        '3m':  '1 месяц',
        '5m':  'неделю',
        '15m': 'месяц',
        '30m': 'месяц',
        '1h':  '3 месяца',
        '2h':  '6 месяцев',
        '4h':  '6 месяцев',
        '6h':  '6 месяцев',
        '8h':  '6 месяцев',
        '12h': '6 месяцев',
        '1d':  'год',
        '3d':  '2 года',
        '1w':  '5 лет',
        '1M':  '5 лет'
    };
    
    const period = tfMap[currentTF] || 'историю';
    btn.textContent = `История за ${period}`;
    btn.title = `Загружена история за ${period}. Нажмите для обновления`;
}

// ==========================================
// ИНИЦИАЛИЗАЦИЯ КНОПКИ ЗАГРУЗКИ ИСТОРИИ
// ==========================================

// Кнопка уже есть в HTML шаблоне, просто добавляем слушатели если нужно
document.addEventListener('DOMContentLoaded', () => {
    // Убедимся, что кнопка существует
    const historyBtn = document.getElementById('loadHistoryBtn');
    if (historyBtn) {
        // Добавляем класс для визуального обозначения
        historyBtn.classList.add('chart-history-btn');
        
        // Устанавливаем изначальный текст
        historyBtn.textContent = 'Загрузить историю';
        historyBtn.title = 'Загрузить глубокую историю свечей';
    }
});
