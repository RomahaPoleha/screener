// ==========================================
// init.js — ИНИЦИАЛИЗАЦИЯ
// Event listeners, DOMContentLoaded, горячие клавиши
// ==========================================

// Вспомогательная функция для debounce (защита от частых вызовов resize)
function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}

// ==========================================
// DOMContentLoaded — ОСНОВНАЯ ИНИЦИАЛИЗАЦИЯ
// ==========================================
document.addEventListener('DOMContentLoaded', () => {
    // 1. Безопасная проверка: если els не определен или элементов нет, останавливаемся
    if (typeof els === 'undefined' || !els.tradesThresholdSlider) {
        console.error('⚠️ Критическая ошибка: DOM-элементы или объект els не найдены. Проверьте HTML и порядок загрузки скриптов.');
        return;
    }

    // Загрузка настроек из БД один раз при входе
    if (typeof window.appSettingsLoad === 'function') {
        window.appSettingsLoad().then(() => {
            const s = window.appSettings || {};
            // Применяем видимость кнопок меню после загрузки настроек
            const tradesBtnEl = document.getElementById('tradesBtn');
            const densBtnEl = document.getElementById('densitiesBtn');
            if (tradesBtnEl) tradesBtnEl.style.display = (s.menu && s.menu.tradesBtn !== false) ? '' : 'none';
            if (densBtnEl) densBtnEl.style.display = (s.menu && s.menu.densitiesBtn !== false) ? '' : 'none';
            // Устанавливаем глобальные переменные, которые читаются другими модулями
            volumeHistogramEnabled = s.display && s.display.volumeHistogram !== false;
            showDrawingTools = s.display && s.display.drawingTools !== false;
            gridEnabled = s.display && s.display.showGrid !== false;
            reconAllEnabled = s.recon && s.recon.enabled !== false;
            reconEnabled = reconAllEnabled;
            reconMinVolumes = s.recon && s.recon.minVolumes || {};
            scalpExchanges = s.scalp && s.scalp.minVolumes || {};
            priceImpulseThreshold = s.alerts && s.alerts.impulse && s.alerts.impulse.threshold || 3;
            priceImpulseWindow = s.alerts && s.alerts.impulse && s.alerts.impulse.window || 60;
            volumeAlertEnabled = s.alerts && s.alerts.impulse && s.alerts.impulse.enabled === true;
            alertBeepVolume = (s.alerts && s.alerts.impulse && s.alerts.impulse.volume !== undefined) ? s.alerts.impulse.volume : 0.5;
            soundEnabled = s.alerts && s.alerts.hourly && s.alerts.hourly.enabled !== false;
            hourSoundVolume = (s.alerts && s.alerts.hourly && s.alerts.hourly.volume !== undefined) ? s.alerts.hourly.volume : 1;
            // Применяем настройки к UI (обновляет глобальные переменные и поля модалки)
            if (typeof window.applySettingsToUI === 'function') {
                window.applySettingsToUI(window.appSettings || {});
            }
            // Обновляем видимость истории алертов после загрузки настроек
            if (typeof updateAlertHistoryVisibility === 'function') updateAlertHistoryVisibility();
            // Принудительно скрываем/показываем wrap на основе volumeAlertEnabled
            const alertWrap = document.getElementById('alertHistoryWrap');
            if (alertWrap) alertWrap.style.display = volumeAlertEnabled ? 'inline-block' : 'none';
            if (drawingToolsPanel) {
                drawingToolsPanel.style.display = showDrawingTools ? 'flex' : 'none';
            }
            if (chart) {
                chart.applyOptions({ grid: { vertLines: { color: '#1f1f1f', visible: gridEnabled }, horzLines: { color: '#1f1f1f', visible: gridEnabled } } });
            }
            if (volumeSeries) {
                volumeSeries.applyOptions({ visible: volumeHistogramEnabled });
            }
        });
    }

    // 2. Слайдер порога крупных сделок
    els.tradesThresholdSlider.addEventListener('input', (e) => {
        currentThreshold = parseInt(e.target.value);
        els.tradesThresholdValue.textContent = fmtThreshold(currentThreshold);
    });

    // 3. Копирование символа по клику
    const chartTitle = document.getElementById('chart-title');
    if (chartTitle) chartTitle.addEventListener('click', copySymbolToClipboard);

    // 4. Выбор таймфрейма на графике (меню)
    const tfMenuWrap = document.getElementById('tfMenuWrap');
    const tfBadge = document.getElementById('tfBadge');
    const tfMenu = document.getElementById('tfMenu');
    if (tfBadge && tfMenu) {
        tfBadge.textContent = currentTF;
        tfBadge.addEventListener('click', (e) => {
            e.stopPropagation();
            tfMenuWrap.classList.toggle('open');
        });
        tfMenu.querySelectorAll('.tf-menu-item').forEach(item => {
            if (item.dataset.tf === currentTF) item.classList.add('active');
            item.addEventListener('click', (e) => {
                e.stopPropagation();
                const newTF = item.dataset.tf;
                if (!newTF || newTF === currentTF) { tfMenuWrap.classList.remove('open'); return; }
                currentTF = newTF;
                tfBadge.textContent = currentTF;
                tfMenu.querySelectorAll('.tf-menu-item').forEach(i => i.classList.toggle('active', i.dataset.tf === currentTF));
                tfMenuWrap.classList.remove('open');

                if (collageState) {
                    renderCollagePage();
                    return;
                }
                if (currentSymbol && chart) {
                    loadChartData(currentSymbol, currentTF);
                    startCandleWebSocket(currentSymbol, currentTF);
                    updateWatermark();
                }
            });
        });
        document.addEventListener('click', (e) => {
            if (tfMenuWrap && !tfMenuWrap.contains(e.target)) tfMenuWrap.classList.remove('open');
        });
    }


    // 5. Слайдеры фильтров
    els.vol.addEventListener('input', (e) => {
    updateSliderFill(e.target);
    applyLocalFilters();
});
els.change.addEventListener('input', (e) => {
    updateSliderFill(e.target);
    applyLocalFilters();
});

    // 7. Ресайз с DEBOUNCE (оптимизация производительности)
    window.addEventListener('resize', debounce(() => {
        if (collageState) {
            collageCharts.forEach(entry => {
                if (entry.container && entry.chart) {
                    entry.chart.applyOptions({
                        width: entry.container.clientWidth,
                        height: entry.container.clientHeight
                    });
                }
            });
            return;
        }
        if (chart && els.chartWrapper && els.chartWrapper.classList.contains('active')) {
             chart.applyOptions({
                 width: els.chartWrapper.clientWidth,
                 height: els.chartWrapper.clientHeight
             });
             if (typeof drawReconOverlay === 'function') drawReconOverlay();
             setTimeout(() => {
                 if (typeof initPencilCanvas === 'function') initPencilCanvas();
                 if (typeof drawReconOverlay === 'function') drawReconOverlay();
             }, 200);
        }
    }, 150)); // Задержка 150мс

    // 7b. Реакция на изменение ширины правой панели (скрытие/показ столбцов)
    window.addEventListener('panelWidthChanged', () => {
        if (chart && els.chartWrapper && els.chartWrapper.classList.contains('active')) {
             chart.applyOptions({
                 width: els.chartWrapper.clientWidth,
                 height: els.chartWrapper.clientHeight
             });
             if (typeof drawReconOverlay === 'function') drawReconOverlay();
             setTimeout(() => {
                 if (typeof initPencilCanvas === 'function') initPencilCanvas();
                 if (typeof drawReconOverlay === 'function') drawReconOverlay();
             }, 220);
        }
    });

    // 8. Горячие клавиши
    document.addEventListener('keydown', (e) => {
        // Проверка, что переменные существуют, чтобы избежать ReferenceError
        const isEraser = typeof isEraserEnabled !== 'undefined' ? isEraserEnabled : false;
        const isTrend = typeof isTrendLineEnabled !== 'undefined' ? isTrendLineEnabled : false;
        const isHoriz = typeof isHorizontalLineEnabled !== 'undefined' ? isHorizontalLineEnabled : false;
        const isPencil = typeof isPencilEnabled !== 'undefined' ? isPencilEnabled : false;

        if (e.key === 'Escape') {
            if (typeof selectedDrawing !== 'undefined' && selectedDrawing) {
                selectedDrawing = null;
                if (typeof redrawAllPersistentDrawings === 'function') redrawAllPersistentDrawings();
            }
        }
        if (e.key === 'Delete' && typeof selectedDrawing !== 'undefined' && selectedDrawing) {
            if (selectedDrawing.type === 'horizontal') {
                activeHorizontalLines.splice(selectedDrawing.index, 1);
                if (currentSymbol) saveCurrentDrawings(currentSymbol);
            } else if (selectedDrawing.type === 'trendline') {
                activeTrendlines.splice(selectedDrawing.index, 1);
                if (currentSymbol) saveCurrentDrawings(currentSymbol);
            } else if (selectedDrawing.type === 'alert') {
                if (typeof AlertManager !== 'undefined') AlertManager.remove(currentSymbol, selectedDrawing.id);
            }
            selectedDrawing = null;
            if (typeof redrawAllPersistentDrawings === 'function') redrawAllPersistentDrawings();
        }
        if (e.altKey && e.key === 'ArrowLeft') { e.preventDefault(); if (typeof togglePencil === 'function') togglePencil(); }
        if (e.key === 'b' || e.key === 'B') { if (typeof toggleAlertMode === 'function') toggleAlertMode(); }
        if (e.key === 'h' || e.key === 'H') { if (typeof toggleHorizontalLine === 'function') toggleHorizontalLine(); }
        if (e.shiftKey && e.key === 'E' && !isEraser) { e.preventDefault(); if (typeof toggleEraser === 'function') toggleEraser(); }
        if (e.shiftKey && e.key === 'S' && !isTrend) { e.preventDefault(); if (typeof toggleTrendLine === 'function') { toggleTrendLine(); window.trendLineHotkeyActive = true; } }
        if (e.shiftKey && e.key === 'D' && !isHoriz) { e.preventDefault(); if (typeof toggleHorizontalLine === 'function') { toggleHorizontalLine(); window.horizontalLineHotkeyActive = true; } }
        if (e.shiftKey && e.key === 'P' && !isPencil) { e.preventDefault(); if (typeof togglePencil === 'function') { togglePencil(); window.pencilHotkeyActive = true; } }
    });

    document.addEventListener('keyup', (e) => {
        if (e.key === 'Shift') {
            if (typeof isEraserEnabled !== 'undefined' && isEraserEnabled) {
                isEraserEnabled = false;
                if (typeof updateToolUI === 'function') updateToolUI('eraserBtn', false);
                if (chart) chart.applyOptions({ handleScroll: { mouseWheel: true, pressedMouseMove: true } });
            }
            if (window.trendLineHotkeyActive && typeof toggleTrendLine === 'function') { toggleTrendLine(); window.trendLineHotkeyActive = false; }
            if (window.horizontalLineHotkeyActive && typeof toggleHorizontalLine === 'function') { toggleHorizontalLine(); window.horizontalLineHotkeyActive = false; }
            if (window.pencilHotkeyActive && typeof togglePencil === 'function') { togglePencil(); window.pencilHotkeyActive = false; }
        }
    });

    // 9. Инициализация SpeechSynthesis по первому клику (хак для разблокировки аудио в Safari/iOS)
    document.addEventListener('click', function initSpeech() {
        if ('speechSynthesis' in window) {
            speechSynthesis.cancel(); // Отмена вместо пустого speak надежнее в некоторых браузерах
            // или speechSynthesis.speak(new SpeechSynthesisUtterance(' '));
        }
        document.removeEventListener('click', initSpeech);
    }, { once: true });

    // 10. Панель инструментов рисования
    if (els.drawingToolsPanel) {
        els.drawingToolsPanel.style.display = (typeof showDrawingTools !== 'undefined' && showDrawingTools) ? 'flex' : 'none';
    }

    // 11. Кнопки скальпа (модалки)
    const openScalpBtn = document.getElementById('openScalpSettingsBtn');
    if (openScalpBtn) openScalpBtn.addEventListener('click', () => { if (typeof openScalpSettingsModal === 'function') openScalpSettingsModal(); });

    const applyScalpBtn = document.getElementById('applyScalpSettingsBtn');
    if (applyScalpBtn) applyScalpBtn.addEventListener('click', () => { if (typeof applyScalpSettings === 'function') applyScalpSettings(); });

    // 12. Видимость истории алертов
    if (typeof updateAlertHistoryVisibility === 'function') updateAlertHistoryVisibility();

    // 13. Инициализация заполнения ползунков (если они уже имеют значения из localStorage)
    if (els.vol) updateSliderFill(els.vol);
    if (els.change) updateSliderFill(els.change);

    // ==========================================
    // ЗАПУСК ПРОЦЕССОВ (в самом конце, когда всё готово)
    // ==========================================

    // Загрузка данных
    if (typeof loadAllData === 'function') loadAllData();

    // NATR автообновление
    if (typeof startNatrAutoUpdate === 'function') startNatrAutoUpdate();

    // Запуск мониторинга алертов
    if (typeof AlertManager !== 'undefined' && AlertManager.startAll) AlertManager.startAll();

    // Если импульс включён — запускаем WS
    if (typeof volumeAlertEnabled !== 'undefined' && volumeAlertEnabled) {
        if (typeof startImpulseWebSocket === 'function') startImpulseWebSocket();
    }
});