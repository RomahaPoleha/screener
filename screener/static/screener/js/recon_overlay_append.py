// ==========================================
// CANVAS OVERLAY — короткие линии плотностей с градиентом
// ==========================================
let reconCanvas = null;
let reconCtx = null;

function ensureReconCanvas() {
    const wrap = (typeof els !== 'undefined' && els.chartWrapper) ? els.chartWrapper : document.getElementById('chart-container');
    if (!wrap) return;
    if (reconCanvas && reconCanvas.parentNode === wrap) return;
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

function drawReconOverlay() {
    if (!reconCtx || !chart || !candleSeries || (typeof els === 'undefined') || !els.chartWrapper) return;
    ensureReconCanvas();
    resizeReconCanvas();
    const ctx = reconCtx;
    const w = els.chartWrapper.clientWidth;
    const h = els.chartWrapper.clientHeight;
    ctx.clearRect(0, 0, w, h);

    const ts = chart.timeScale();
    const data = candleSeries.data();
    if (!data || data.length < 2) return;
    const last = data[data.length - 1];
    const prev = data[data.length - 2];
    const bar = Math.max(1, last.time - prev.time);
    const xStart = ts.timeToCoordinate(last.time - 2 * bar);
    const xEnd = w;
    if (xStart === null || xStart >= xEnd) return;

    reconLines.forEach(item => {
        const price = item.price;
        if (price === undefined) return;
        const y = candleSeries.priceToCoordinate(price);
        if (y === null) return;
        const grad = ctx.createLinearGradient(xStart, y, xEnd, y);
        grad.addColorStop(0, 'rgba(255, 255, 255, 0)');
        grad.addColorStop(0.3, 'rgba(255, 255, 255, 0.5)');
        grad.addColorStop(1, 'rgba(255, 255, 255, 0.5)');
        ctx.strokeStyle = grad;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(xStart, y);
        ctx.lineTo(xEnd, y);
        ctx.stroke();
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
            requestAnimationFrame(drawReconOverlay);
        });
    } catch (e) {}
}
PY