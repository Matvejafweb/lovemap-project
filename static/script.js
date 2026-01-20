// Проверка отладки
console.log("✅ script.js загружен");
console.log("✅ Leaflet доступен:", typeof L !== 'undefined');

// === Глобальные переменные ===
let markers = [];
let map;
let mapId = null;
let markerClusterGroup = null;

// === ПЕРЕМЕННЫЕ ДЛЯ ПАНЕЛИ ===
let isSidebarOpen = false;
let currentActiveMarker = null;

// === КОНСТАНТЫ ===
const MAX_PHOTO_SIZE = 5 * 1024 * 1024; // 5 MB

// === ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ ДЛЯ ПРЕВЬЮ ===
let pendingPhotoFiles = []; // массив файлов для галереи
let pendingPhotoPreviewUrls = []; // массив URL для превью
let pendingMarkerCoords = null; // координаты для будущей метки

// === ВСПОМОГАТЕЛЬНАЯ ФУНКЦИЯ: нормализация фото ===
// Поддержка старого формата (photo) и нового (photos)
function normalizeMarkerPhotos(marker) {
    if (marker.photos && Array.isArray(marker.photos)) {
        return marker.photos; // новый формат
    } else if (marker.photo) {
        return [marker.photo]; // старый формат → массив
    }
    return []; // нет фото
}

// Получить первое фото для превью
function getFirstPhoto(marker) {
    const photos = normalizeMarkerPhotos(marker);
    return photos.length > 0 ? photos[0] : '/static/placeholder.jpg';
}

const heartIcon = L.divIcon({
    className: 'love-marker',
    html: '❤️',
    iconSize: [30, 30],
    iconAnchor: [15, 30]
});

// Для модальных окон
let pendingAction = null;
let editCallback = null;

// === Загрузка шрифта DejaVuSans из /static/fonts ===
// === Функция: конвертация ArrayBuffer → Base64 (без переполнения стека) ===
function arrayBufferToBase64(buffer) {
    let binary = '';
    const bytes = new Uint8Array(buffer);
    const len = bytes.byteLength;
    for (let i = 0; i < len; i++) {
        binary += String.fromCharCode(bytes[i]);
    }
    return btoa(binary);
}

// === Загрузка шрифта DejaVuSans из /static/fonts ===
let fontLoaded = false;


async function loadDejaVuFont(doc) {
    if (fontLoaded) {
        doc.setFont('DejaVuSans');
        return;
    }

    try {
        // === Загрузка обычного шрифта ===
        let response = await fetch('/static/fonts/DejaVuSans.ttf');
        let arrayBuffer = await response.arrayBuffer();
        let fontData = arrayBufferToBase64(arrayBuffer);
        doc.addFileToVFS('DejaVuSans.ttf', fontData);
        doc.addFont('DejaVuSans.ttf', 'DejaVuSans', 'normal');

        // === Загрузка жирного шрифта ===
        response = await fetch('/static/fonts/DejaVuSans-Bold.ttf');
        arrayBuffer = await response.arrayBuffer();
        fontData = arrayBufferToBase64(arrayBuffer);
        doc.addFileToVFS('DejaVuSans-Bold.ttf', fontData);
        doc.addFont('DejaVuSans-Bold.ttf', 'DejaVuSans', 'bold');

        // Установим обычный по умолчанию
        doc.setFont('DejaVuSans');
        fontLoaded = true;

        console.log("✅ Шрифт DejaVuSans (normal + bold) загружен");
    } catch (err) {
        console.warn('❌ Ошибка загрузки шрифта:', err);
        doc.setFont('helvetica'); // fallback
    }
}

// === ИНИЦИАЛИЗАЦИЯ СПИСКА МЕТОК ===
function initSidebar() {
    const sidebar = document.getElementById('sidebar');
    const markersList = document.getElementById('markersList');
    const searchInput = document.getElementById('searchInput');
    const filterWithPhoto = document.getElementById('filterWithPhoto');
    const filterNoPhoto = document.getElementById('filterNoPhoto');
    const filterTime = document.getElementById('filterTime');
    const sortOrder = document.getElementById('sortOrder');
    const resetFilters = document.getElementById('resetFilters');
    const sidebarToggle = document.getElementById('sidebarToggle');

    // Открыть/закрыть
    sidebarToggle.onclick = () => toggleSidebar();

    resetFilters.onclick = () => {
        searchInput.value = '';
        filterWithPhoto.checked = true;
        filterNoPhoto.checked = false;
        filterTime.value = 'month';
        sortOrder.value = 'newest';
        renderMarkersList();
    };

    // Обновление при изменениях
    [searchInput, filterWithPhoto, filterNoPhoto, filterTime, sortOrder].forEach(el => {
        el.addEventListener('change', renderMarkersList);
    });

    // Рендерим при старте
    renderMarkersList();
}

// === ОТОБРАЗИТЬ СПИСОК МЕТОК ===
function renderMarkersList() {
    const list = document.getElementById('markersList');
    list.innerHTML = '';

    let filtered = markers.filter(m => m.lat && m.lng);

    const query = document.getElementById('searchInput').value.toLowerCase();
    const withPhoto = document.getElementById('filterWithPhoto').checked;
    const noPhoto = document.getElementById('filterNoPhoto').checked;
    const timeFilter = document.getElementById('filterTime').value;
    const sort = document.getElementById('sortOrder').value;

    // Поиск
    if (query) {
        filtered = filtered.filter(m => 
            m.caption.toLowerCase().includes(query) ||
            (m.photo && m.photo.includes(query))
        );
    }

    // Фильтр по фото
    if (withPhoto && !noPhoto) {
        filtered = filtered.filter(m => {
            const photos = normalizeMarkerPhotos(m);
            return photos.length > 0 && photos[0] !== '/static/placeholder.jpg';
        });
    } else if (noPhoto && !withPhoto) {
        filtered = filtered.filter(m => {
            const photos = normalizeMarkerPhotos(m);
            return photos.length === 0 || photos[0] === '/static/placeholder.jpg';
        });
    }

    // Время (пример — упрощённо)
    const now = new Date();
    if (timeFilter === 'today') {
        filtered = filtered.filter(m => new Date(m.createdAt).toDateString() === now.toDateString());
    } else if (timeFilter === 'week') {
        const weekAgo = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
        filtered = filtered.filter(m => new Date(m.createdAt) >= weekAgo);
    } else if (timeFilter === 'month') {
        const monthAgo = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);
        filtered = filtered.filter(m => new Date(m.createdAt) >= monthAgo);
    }

    // Сортировка
    filtered.sort((a, b) => {
        switch (sort) {
            case 'oldest': return new Date(a.createdAt) - new Date(b.createdAt);
            case 'az': return a.caption.localeCompare(b.caption);
            case 'za': return b.caption.localeCompare(a.caption);
            case 'photos': return (b.photo ? 1 : 0) - (a.photo ? 1 : 0);
            case 'newest':
            default: return new Date(b.createdAt) - new Date(a.createdAt);
        }
    });

    // Рендер
    filtered.forEach((m, i) => {
        const item = document.createElement('div');
        item.className = 'marker-item';
        item.dataset.id = m.id;
        item.innerHTML = `
            <h4>${i + 1}. ${m.caption || 'Без названия'}</h4>
            <p>${m.caption.length > 50 ? m.caption.slice(0, 50) + '...' : m.caption}</p>
            <div class="meta">
                📅 ${new Date(m.createdAt).toLocaleDateString('ru')}
                ${m.photo ? '📸 Фото' : ''}
            </div>
            <div class="actions">
                <button class="fly" onclick="flyToMarker('${m.id}')">🎯</button>
                ${window.editMode ? `
                    <button class="edit" onclick="openEditMarker(${m.lat}, ${m.lng})">✏️</button>
                    <button class="delete" onclick="removeMarker(${m.lat}, ${m.lng})">🗑️</button>
                ` : ''}
            </div>
        `;
        item.onclick = () => flyToMarker(m.id);
        item.onmouseenter = () => highlightMarkerOnMap(m.id, true);
        item.onmouseleave = () => highlightMarkerOnMap(m.id, false);
        list.appendChild(item);
    });

    // Статистика
    updateSidebarStats(filtered);
    
    // Обновляем отображение фото в списке
    filtered.forEach((m, i) => {
        const photos = normalizeMarkerPhotos(m);
        const item = document.querySelector(`.marker-item[data-id="${m.id}"]`);
        if (item) {
            const meta = item.querySelector('.meta');
            if (meta && photos.length > 0) {
                const photoCount = photos.length;
                const photoText = photoCount > 1 ? `📸 ${photoCount} фото` : '📸 Фото';
                if (!meta.textContent.includes('📸')) {
                    meta.innerHTML += ` ${photoText}`;
                }
            }
        }
    });
}

// === ПОДСВЕТКА МЕТКИ НА КАРТЕ ===
function highlightMarkerOnMap(id, highlight = true) {
    const marker = markers.find(m => m.id === id);
    if (!marker) return;

    const leafletMarker = map.eachLayer(l => {
        if (l instanceof L.Marker && l.getLatLng().lat === marker.lat && l.getLatLng().lng === marker.lng) {
            if (highlight) {
                l.getElement().style.transform = 'scale(1.3)';
                l.getElement().style.zIndex = 1000;
            } else {
                l.getElement().style.transform = '';
                l.getElement().style.zIndex = '';
            }
        }
    });
}

// === ЛЕТАТЬ К МЕТКЕ ===
function flyToMarker(id) {
    const marker = markers.find(m => m.id === id);
    if (!marker) return;

    map.flyTo([marker.lat, marker.lng], 14, { duration: 1.5 });

    // Активируем в списке
    document.querySelectorAll('.marker-item').forEach(el => el.classList.remove('active'));
    document.querySelector(`.marker-item[data-id="${id}"]`)?.classList.add('active');

    // Открываем попап
    const leafletMarker = map.eachLayer(l => {
        if (l instanceof L.Marker && l.getLatLng().lat === marker.lat && l.getLatLng().lng === marker.lng) {
            l.openPopup();
        }
    });
}

// === ПРЕВЬЮ ФОТО В MODAL ===
function previewMarkerPhoto(e, photoUrl) {
    e.stopPropagation();
    showModalConfirm(`<img src="${photoUrl}" style="max-width: 100%; border-radius: 8px;">`, null, {
        confirmText: "Закрыть"
    });
}

// === ОБНОВИТЬ СТАТИСТИКУ ===
function updateSidebarStats(filtered) {
    const total = filtered.length;
    const totalPhotos = filtered.reduce((sum, m) => {
        const photos = normalizeMarkerPhotos(m);
        return sum + photos.filter(p => p && p !== '/static/placeholder.jpg').length;
    }, 0);
    const days = new Set(filtered.map(m => new Date(m.createdAt).toDateString())).size;

    document.getElementById('totalMarkers').textContent = total;
    document.getElementById('statTotal').textContent = total;
    document.getElementById('statPhotos').textContent = totalPhotos;
    document.getElementById('statDays').textContent = days;
}

// === ПЕРЕКЛЮЧЕНИЕ ПАНЕЛИ ===
function toggleSidebar(open = !isSidebarOpen) {
    const sidebar = document.getElementById('sidebar');
    if (open) {
        sidebar.classList.remove('closed');
        sidebar.classList.add('open');
    } else {
        sidebar.classList.add('closed');
        sidebar.classList.remove('open');
    }
    isSidebarOpen = open;
}

// === ГОРЯЧИЕ КЛАВИШИ ===
document.addEventListener('keydown', (e) => {
    if (e.key === 'b' && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        toggleSidebar();
    }
    if (e.key === 'Escape') {
        if (isSidebarOpen) toggleSidebar(false);
    }
});

// === Вспомогательная функция: добавить изображение в PDF с ожиданием загрузки ===
function addImageToPdf(doc, imgSrc, x, y, width, height) {
    return new Promise((resolve) => {
        const img = new Image();
        img.onload = () => {
            try {
                doc.addImage(img, 'JPEG', x, y, width, height);
            } catch (e) {
                console.warn("Не удалось добавить изображение в PDF", e);
            }
            resolve();
        };
        img.onerror = () => {
            console.warn("Фото не загрузилось:", imgSrc);
            resolve(); // пропускаем, если фото недоступно
        };
        img.src = imgSrc;
    });
}

// === ЛОКАЛЬНОЕ СОХРАНЕЕНИЕ ===

const LOCAL_STORAGE_KEY = 'lovemap-draft';

// Сохранить прогресс
function saveToLocalStorage() {
    const data = {
        markers: markers,
        mapName: document.getElementById('mapName')?.value.trim() || '',
        timestamp: Date.now()
    };
    try {
        localStorage.setItem(LOCAL_STORAGE_KEY, JSON.stringify(data));
        console.log('✅ Сохранено в localStorage:', data);
    } catch (e) {
        console.error('❌ Ошибка сохранения:', e);
    }
}

    // Загрузить прогресс
// Загрузить прогресс
function loadFromLocalStorage() {
    try {
        const data = localStorage.getItem(LOCAL_STORAGE_KEY);
        if (data) {
            const saved = JSON.parse(data);

            // Восстановить название
            if (saved.mapName) {
                document.getElementById('mapName').value = saved.mapName;
            }

            // Восстановить метки
            if (Array.isArray(saved.markers) && saved.markers.length > 0) {
                showModalConfirm(
                    `Найдены несохранённые метки (${saved.markers.length}). Восстановить?`,
                    () => {
                        markers = saved.markers;
                        reloadAllMarkers();
                        showMessage(`Восстановлено ${saved.markers.length} меток`);
                        console.log('✅ Прогресс загружен из localStorage');
                    },
                    { 
                        confirmText: "Восстановить" 
                        // cancelText остаётся "Отмена" по умолчанию
                    }
                );
            }
            // После загрузки markers (в DOMContentLoaded)
            if (Array.isArray(markers)) {
                markers = markers.map(m => ({
                    ...m,
                    id: m.id || Date.now() + Math.random().toString(36).substr(2, 9)
                }));
            }
        }
    } catch (e) {
        console.warn('⚠️ Не удалось загрузить из localStorage', e);
        showMessage('Не удалось восстановить черновик');
    }
}

// Удалить сохранённый прогресс (после успешного сохранения на сервер)
function clearLocalStorage() {
    localStorage.removeItem(LOCAL_STORAGE_KEY);
    console.log('🗑 localStorage очищен');
}


function fileToBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(new Error("Ошибка чтения файла"));
        reader.readAsDataURL(file);
    });
}

// Конвертируем base64 в File
function base64ToFile(base64, filename = 'photo.jpg') {
    const arr = base64.split(',');
    const mime = arr[0].match(/:(.*?);/)[1];
    const bstr = atob(arr[1]);
    let n = bstr.length;
    const u8arr = new Uint8Array(n);
    while (n--) {
        u8arr[n] = bstr.charCodeAt(n);
    }
    return new File([u8arr], filename, { type: mime });
}

// === Универсальная функция показа сообщений ===
function showMessage(text, type = "info") {
    let messageBox = document.getElementById("message");
    if (!messageBox) {
        messageBox = document.createElement("div");
        messageBox.id = "message";
        messageBox.style.cssText = `
            position: fixed; top: 20px; left: 50%; transform: translateX(-50%);
            background: rgba(0,0,0,0.7); color: white; padding: 10px 20px;
            border-radius: 8px; font-size: 16px; z-index: 10000; display: none;
        `;
        document.body.appendChild(messageBox);
    }
    messageBox.textContent = text;
    messageBox.className = "message " + type;
    messageBox.style.display = "block";

    setTimeout(() => {
        messageBox.style.display = "none";
    }, 3000);
}

// === Инициализация при загрузке страницы ===
document.addEventListener('DOMContentLoaded', () => {
    console.log("✅ DOM загружен, инициализация...");
    initSidebar();

        // === ГЛОБАЛЬНАЯ КНОПКА ОТКРЫТИЯ САЙДБАРА ===
    document.getElementById('globalSidebarToggle')?.addEventListener('click', () => {
        toggleSidebar(true);
    });

    // Также добавь обработчик для кнопки внутри
    document.getElementById('sidebarToggle')?.addEventListener('click', (e) => {
        e.stopPropagation();
        toggleSidebar(false);
    });

    document.getElementById('closeSidebar')?.addEventListener('click', () => {
        toggleSidebar(false);
    });

    // Получаем данные из HTML
    const dataElement = document.getElementById('map-edit-data');
    if (!dataElement) {
        console.error("❌ Элемент #map-edit-data не найден!");
        return;
    }

    const { editMode, mapId: idFromData, mapData } = JSON.parse(dataElement.textContent);
    mapId = idFromData;

    // Инициализируем карту
    map = L.map('map', {
        zoomSnap: 0.1,
        zoomDelta: 0.5,
        trackResize: true,
        wheelDebounceTime: 35,
        bounceAtZoomLimits: false,
    }).setView([55.75, 37.62], 13);
    const lightTiles = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    });
    const satelliteTiles = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
        attribution: 'Imagery &copy; <a href="https://www.arcgis.com">Esri</a>'
    });
    const labelsLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', {
        pane: 'overlayPane', // чтобы был поверх
        opacity: 0.9,
        attribution: 'Labels &copy; <a href="https://www.arcgis.com">Esri</a>'
    });
        // Добавляем оба, но только один активен
    // === ПЕРЕКЛЮЧЕНИЕ КАРТА / СПУТНИК ===

    const viewToggle = document.getElementById('viewToggle');
    // При загрузке — восстанавливаем выбор

    // Состояние: активный слой
 
    lightTiles.addTo(map);

    let currentView = 'light'; // 'light', 'satellite'

    viewToggle.addEventListener('click', function () {
        map.eachLayer(layer => {
            if (layer === lightTiles || layer === satelliteTiles|| layer === labelsLayer) {
                map.removeLayer(layer);
            }
        });

        if (currentView === 'light') {
            // Переключаемся на спутник + подписи
            map.addLayer(satelliteTiles);
            map.addLayer(labelsLayer);
            viewToggle.textContent = '🗺️ Карта';
            currentView = 'satellite';
            localStorage.setItem('mapView', 'satellite');
        } else {
            // Переключаемся на обычную карту
            map.addLayer(lightTiles);
            viewToggle.textContent = '🌍 Спутник';
            currentView = 'light';
            localStorage.setItem('mapView', 'light');
        }
    });

    const savedView = localStorage.getItem('mapView');

    if (savedView === 'satellite') {
        map.addLayer(satelliteTiles);
        map.addLayer(labelsLayer);
        viewToggle.textContent = '🗺️ Карта';
        currentView = 'satellite';
    } else {
        map.addLayer(lightTiles);
        viewToggle.textContent = '🌍 Спутник';
        currentView = 'light';
    }
    

    // Загружаем существующие метки, если в режиме редактирования
    if (editMode && Array.isArray(mapData)) {
        markers = mapData;
        reloadAllMarkers();
        console.log(`✅ Загружено ${markers.length} меток`);
    }

    // Обработчик клика по карте
    map.on('click', (e) => {
        const { lat, lng } = e.latlng;
        openAddMarkerModal(lat, lng);
    });

    console.log("✅ Карта инициализирована");

        // Обновление текста кнопки при выборе фото
    document.getElementById('editPhotoInput').addEventListener('change', function() {
        const fileNameText = document.getElementById('fileNameText');
        if (this.files && this.files.length > 0) {
            fileNameText.textContent = '✅ Фото выбрано';
        } else {
            fileNameText.textContent = '📷 Выбрать новое фото';
        }
    });
    
    // Убедись, что карта уже создана
    if (typeof map === 'undefined') {
        console.error("❌ Карта не найдена — проверь порядок скриптов");
        return;
    }

    const searchInput = document.getElementById('locationSearch');
    const suggestions = document.getElementById('suggestions');

    if (!searchInput) {
        console.warn("❌ Элемент #locationSearch не найден");
        return;
    }

    // Кэш для поиска: query → { lat, lon, displayName }
    const searchCache = new Map();

    // Таймер для debounce
    let searchTimeout;

    // === ПОДСКАЗКИ (ввод) ===
    searchInput.addEventListener('input', function () {
        const query = this.value.trim();
        if (query.length < 2) {
            hideSuggestions();
            return;
        }

        // Откладываем запрос — ждём, пока пользователь остановится
        clearTimeout(searchTimeout);
        searchTimeout = setTimeout(() => {
            fetchSuggestions(query);
        }, 500); // 500 мс задержка
    });

    // === ВЫПОЛНЕНИЕ ПОИСКА (Enter) ===
    searchInput.addEventListener('keypress', async function (e) {
        if (e.key === 'Enter') {
            e.preventDefault();
            await searchLocation(this.value.trim());
        }
    });

    // Скрытие подсказок при клике мимо
    document.addEventListener('click', (e) => {
        if (!searchInput.contains(e.target) && !suggestions.contains(e.target)) {
            hideSuggestions();
        }
    });

    // === ФУНКЦИЯ: получить подсказки ===
    async function fetchSuggestions(query) {
        try {
            const response = await fetch(`/geocode?q=${encodeURIComponent(query)}`);

            const data = await response.json();

            showSuggestions(data);
        } catch (err) {
            console.error("Ошибка подсказок:", err);
        }
    }

    // === ФУНКЦИЯ: показать подсказки ===
    function showSuggestions(data) {
        console.log("📊 Подсказки получены:", data); // ← добавь

        // Проверяем, массив ли это и есть ли данные
        if (!Array.isArray(data) || data.length === 0) {
            suggestions.innerHTML = '';
            const li = document.createElement('li');
            li.textContent = 'Ничего не найдено';
            li.style.padding = '10px 15px';
            li.style.color = '#888';
            suggestions.appendChild(li);
            suggestions.style.display = 'block';
            return;
        }

        suggestions.innerHTML = '';
        data.forEach(place => {
            const li = document.createElement('li');
            li.textContent = place.display_name;
            li.style.padding = '10px 15px';
            li.style.cursor = 'pointer';
            li.style.borderBottom = '1px solid #eee';
            li.style.color = '#333';
            li.style.whiteSpace = 'nowrap';
            li.style.overflow = 'hidden';
            li.style.textOverflow = 'ellipsis';

            li.addEventListener('click', () => {
                searchLocation(place.display_name);
                searchInput.value = place.display_name;
                hideSuggestions();
            });

            suggestions.appendChild(li);
        });
        suggestions.style.display = 'block';
    }


    function hideSuggestions() {
        suggestions.style.display = 'none';
    }

    // === ФУНКЦИЯ: основной поиск (с кэшированием) ===
    async function searchLocation(query) {
        if (!query) {
            showMessage("Введите адрес");
            return;
        }

        // 1. Проверяем кэш
        if (searchCache.has(query)) {
            const { lat, lon, displayName } = searchCache.get(query);
            map.flyTo([lat, lon], 14, { duration: 1.5 });
            showMessage("✅ Из кэша: " + displayName);
            return;
        }

        showMessage("🔍 Ищем...");

        try {
            const response = await fetch(
                `https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}&limit=1`, {
                    headers: {
                        'User-Agent': 'LoveMap/1.0 (youremail@example.com)' // ← замени
                    }
                }
            );
            const data = await response.json();

            if (data.length === 0) {
                showMessage("📍 Не найдено");
                return;
            }

            const { lat, lon, display_name } = data[0];
            const result = { lat, lon, displayName: display_name };

            // 2. Сохраняем в кэш
            searchCache.set(query, result);

            // 3. Летим к месту
            map.flyTo([lat, lon], 10, { duration: 1.5 });

            showMessage("✅ Найдено!");

        } catch (err) {
            console.error("Ошибка поиска:", err);
            showMessage("🚫 Ошибка сети");
        }
    }
    loadFromLocalStorage();

    const wrapper = document.getElementById('photoPreviewWrapper');
    if (wrapper) {
        wrapper.addEventListener('click', function () {
            // Проверяем, что превью есть
            if (document.getElementById('photoPreviewContainer').style.display === 'none') return;

            // Создаём input
            const fileInput = document.createElement('input');
            fileInput.type = 'file';
            fileInput.accept = 'image/*';
            fileInput.style.display = 'none';
            document.body.appendChild(fileInput);

            fileInput.onchange = function(e) {
                const file = e.target.files[0];
                if (!file) {
                    fileInput.remove();
                    return;
                }

                if (file.size > MAX_PHOTO_SIZE) {
                    showMessage(`Фото слишком большое`, 'error');
                    fileInput.remove();
                    return;
                }

                showPhotoPreview(file); // обновит превью
                fileInput.remove();
            };

            fileInput.click();
        });
    }


});

// === Перерисовка всех маркеров ===
function reloadAllMarkers() {
    // Удаляем предыдущую группу кластеров
    if (markerClusterGroup) {
        map.removeLayer(markerClusterGroup);
    }

    // Создаём новую группу
    markerClusterGroup = L.markerClusterGroup({
        iconCreateFunction: function(cluster) {
            return L.divIcon({
                html: `<div style="background: #ff5c8d; color: white; border-radius: 50%; width: 30px; height: 30px; display: flex; align-items: center; justify-content: center; font-weight: bold;">${cluster.getChildCount()}</div>`,
                className: 'marker-cluster',
                iconSize: [30, 30]
            });
        },
        disableClusteringAtZoom: 16, // не кластеризуем на зуме 16+
        spiderfyOnMaxZoom: true
    });

    // Добавляем все метки в группу
    markers.forEach(m => {
        const marker = L.marker([m.lat, m.lng], { icon: heartIcon });
        updatePopup(marker, m);
        markerClusterGroup.addLayer(marker);
    });

    // Добавляем группу на карту
    map.addLayer(markerClusterGroup);
}

// === Глобальные функции для навигации по галерее ===
window.changeGalleryPhoto = function(btn, direction) {
    const container = btn.closest('.photo-gallery');
    if (!container) return;
    
    const mainImg = container.querySelector('.gallery-main-img');
    const indicator = container.querySelector('.gallery-indicator');
    const thumbs = container.querySelectorAll('.gallery-thumb');
    
    if (!mainImg) return;
    
    // Получаем массив фото из data-атрибута контейнера
    const photosJson = container.dataset.photos;
    if (!photosJson) return;
    
    let photos;
    try {
        photos = JSON.parse(photosJson);
    } catch (e) {
        console.error('Ошибка парсинга фото:', e);
        return;
    }
    
    if (photos.length <= 1) return;
    
    let currentIndex = parseInt(mainImg.dataset.photoIndex) || 0;
    currentIndex = (currentIndex + direction + photos.length) % photos.length;
    
    mainImg.src = photos[currentIndex];
    mainImg.dataset.photoIndex = currentIndex;
    if (indicator) {
        indicator.textContent = `${currentIndex + 1} / ${photos.length}`;
    }
    
    thumbs.forEach((thumb, idx) => {
        thumb.style.borderColor = idx === currentIndex ? '#ff5c8d' : 'transparent';
        thumb.style.opacity = idx === currentIndex ? '1' : '0.7';
    });
};

window.setGalleryPhoto = function(thumb, index) {
    const container = thumb.closest('.photo-gallery');
    if (!container) return;
    
    const mainImg = container.querySelector('.gallery-main-img');
    const indicator = container.querySelector('.gallery-indicator');
    const thumbs = container.querySelectorAll('.gallery-thumb');
    
    if (!mainImg) return;
    
    // Получаем массив фото из data-атрибута контейнера
    const photosJson = container.dataset.photos;
    if (!photosJson) return;
    
    let photos;
    try {
        photos = JSON.parse(photosJson);
    } catch (e) {
        console.error('Ошибка парсинга фото:', e);
        return;
    }
    
    if (index < 0 || index >= photos.length) return;
    
    mainImg.src = photos[index];
    mainImg.dataset.photoIndex = index;
    if (indicator) {
        indicator.textContent = `${index + 1} / ${photos.length}`;
    }
    
    thumbs.forEach((t, idx) => {
        t.style.borderColor = idx === index ? '#ff5c8d' : 'transparent';
        t.style.opacity = idx === index ? '1' : '0.7';
    });
};

// === Обновление попапа метки ===
function updatePopup(marker, data) {
    const photos = normalizeMarkerPhotos(data);
    const hasMultiplePhotos = photos.length > 1;
    
    // Создаем уникальный ID для метки
    const markerId = data.id || `${data.lat}_${data.lng}`;
    
    // Создаем галерею фото
    let photoGalleryHTML = '';
    if (photos.length > 0) {
        if (hasMultiplePhotos) {
            // Галерея с навигацией
            // Экранируем JSON для безопасной вставки в HTML
            const photosJson = JSON.stringify(photos).replace(/"/g, '&quot;');
            photoGalleryHTML = `
                <div class="photo-gallery" data-marker-id="${markerId}" data-photos="${photosJson}">
                    <div class="gallery-container">
                        <img src="${photos[0]}" class="gallery-main-img" data-photo-index="0" data-marker-id="${markerId}">
                        <button class="gallery-prev" onclick="changeGalleryPhoto(this, -1)" aria-label="Предыдущее фото">‹</button>
                        <button class="gallery-next" onclick="changeGalleryPhoto(this, 1)" aria-label="Следующее фото">›</button>
                        <div class="gallery-indicator">1 / ${photos.length}</div>
                    </div>
                    <div class="gallery-thumbnails">
                        ${photos.map((photo, idx) => `
                            <img src="${photo}" onclick="setGalleryPhoto(this, ${idx})" class="gallery-thumb" data-photo-index="${idx}" data-marker-id="${markerId}" style="border: 2px solid ${idx === 0 ? '#ff5c8d' : 'transparent'}; opacity: ${idx === 0 ? '1' : '0.7'};" alt="Фото ${idx + 1}">
                        `).join('')}
                    </div>
                </div>
            `;
        } else {
            // Одно фото (старый формат)
            photoGalleryHTML = `<img src="${photos[0]}" class="popup-img" style="width: 100%; max-width: 280px; height: auto; border-radius: 12px; margin-bottom: 10px;">`;
        }
    }
    
    const popupContent = `
        <div class="love-popup">
            ${photoGalleryHTML}
            <p><strong>${data.caption || 'Без названия'}</strong></p>
            <div class="popup-buttons">
                <button onclick="openEditMarker(${data.lat}, ${data.lng})" class="popup-btn edit">✏️</button>
                <button onclick="removeMarker(${data.lat}, ${data.lng})" class="popup-btn delete">🗑</button>
            </div>
        </div>
    `;
    marker.bindPopup(popupContent, {
        minWidth: 250,
        maxWidth: 300,
        autoClose: true,
        closeOnClick: true
    });
    
    // Сохраняем данные метки для доступа из глобальных функций
    marker.markerData = data;
    
    // Добавляем поддержку свайпов после открытия попапа
    marker.on('popupopen', function() {
        setTimeout(() => {
            addSwipeToGallery(this.getPopup().getElement());
        }, 100);
    });
}

// === ПОДДЕРЖКА СВАЙПОВ ДЛЯ ГАЛЕРЕИ ===
function addSwipeToGallery(popupElement) {
    if (!popupElement) return;
    
    const galleryContainer = popupElement.querySelector('.gallery-container');
    if (!galleryContainer) return;
    
    // Проверяем, не добавлены ли уже обработчики
    if (galleryContainer.dataset.swipeAdded === 'true') return;
    galleryContainer.dataset.swipeAdded = 'true';
    
    let startX = 0;
    let startY = 0;
    let isSwiping = false;
    const swipeThreshold = 50; // Минимальное расстояние для свайпа
    
    galleryContainer.addEventListener('touchstart', function(e) {
        if (e.touches.length === 1) {
            startX = e.touches[0].clientX;
            startY = e.touches[0].clientY;
            isSwiping = true;
        }
    }, { passive: true });
    
    galleryContainer.addEventListener('touchmove', function(e) {
        if (!isSwiping || e.touches.length !== 1) return;
        
        const currentX = e.touches[0].clientX;
        const currentY = e.touches[0].clientY;
        const diffX = Math.abs(currentX - startX);
        const diffY = Math.abs(currentY - startY);
        
        // Если горизонтальный свайп больше вертикального, предотвращаем скролл
        if (diffX > diffY && diffX > 10) {
            e.preventDefault();
        }
    }, { passive: false });
    
    galleryContainer.addEventListener('touchend', function(e) {
        if (!isSwiping) return;
        
        const endX = e.changedTouches[0].clientX;
        const endY = e.changedTouches[0].clientY;
        const diffX = endX - startX;
        const diffY = endY - startY;
        
        // Проверяем, что это горизонтальный свайп
        if (Math.abs(diffX) > Math.abs(diffY) && Math.abs(diffX) > swipeThreshold) {
            const prevBtn = galleryContainer.querySelector('.gallery-prev');
            const nextBtn = galleryContainer.querySelector('.gallery-next');
            
            if (diffX > 0 && prevBtn) {
                // Свайп вправо = предыдущее фото
                changeGalleryPhoto(prevBtn, -1);
            } else if (diffX < 0 && nextBtn) {
                // Свайп влево = следующее фото
                changeGalleryPhoto(nextBtn, 1);
            }
        }
        
        isSwiping = false;
    }, { passive: true });
}

// === Конвертация файла в base64 ===
function fileToBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(new Error("Ошибка чтения файла"));
        reader.readAsDataURL(file);
    });
}

// === Модальные окна ===

// Показать confirm (вместо alert/confirm)
// Показать confirm с настраиваемыми кнопками
function showModalConfirm(message, onConfirm, options = {}) {
    const modal = document.getElementById('confirmModal');
    const title = modal.querySelector('h3');
    const confirmBtn = modal.querySelector('#confirmModalConfirmBtn');

    // Устанавливаем текст
    title.textContent = message;

    // Настраиваем кнопку подтверждения
    const {
        confirmText = "Да",
        cancelText = "Отмена"
    } = options;

    confirmBtn.textContent = confirmText;

    // Обработчик подтверждения
    confirmBtn.onclick = () => {
        if (typeof onConfirm === 'function') {
            onConfirm();
        }
        modal.classList.remove('active');
        // Сбрасываем pendingAction, если использовался
        pendingAction = null;
    };

    // Показываем модалку
    modal.classList.add('active');
}

function confirmAction(confirmed) {
    if (confirmed && typeof pendingAction === 'function') {
        pendingAction();
    }
    pendingAction = null;
    document.getElementById('confirmModal').classList.remove('active');
}


// Окно редактирования метки
function openEditModal(initialCaption, onSave) {
    const modal = document.getElementById('editModal');
    const input = modal.querySelector('#editCaptionInput');
    input.value = initialCaption || '';
    modal.querySelector('#editPhotoInput').value = '';
    modal.classList.add('active');
    editCallback = onSave;
}

function closeEditModal() {
    document.getElementById('editModal').classList.remove('active');
    editCallback = null;
}

function saveEditModal() {
    const caption = document.getElementById('editCaptionInput').value.trim() || 'Без названия';
    const fileInput = document.getElementById('editPhotoInput');
    const file = fileInput.files[0] || null;  // ← явно null

    if (typeof editCallback === 'function') {
        editCallback(file, caption);  // теперь safe
    }
    closeEditModal();
}

// === Работа с метками ===

// Открыть окно добавления метки


// Удаление метки
window.removeMarker = function(lat, lng) {
    showModalConfirm(
        "Удалить это воспоминание?",
        () => {
            const index = markers.findIndex(m => m.lat === lat && m.lng === lng);
            if (index !== -1) {
                markers.splice(index, 1);
                reloadAllMarkers();
                saveToLocalStorage();
                showMessage("Метка удалена");
            }
        },
        { confirmText: "Удалить" }
    );
};

// Редактирование метки
window.openEditMarker = function(lat, lng) {
    const index = markers.findIndex(m => m.lat === lat && m.lng === lng);
    if (index === -1) return;

    const originalData = markers[index];
    const currentPhotos = normalizeMarkerPhotos(originalData);

    openEditModal(originalData.caption, async (file, newCaption) => {
        let newPhotos = [...currentPhotos];  // ✅ по умолчанию — старые фото

        if (file) {  // ← только если новое фото
            try {
                const newPhoto = await fileToBase64(file);
                newPhotos.push(newPhoto); // Добавляем новое фото в галерею
            } catch (err) {
                showMessage("Ошибка загрузки фото");
                return;
            }
        }

        // ✅ Обновляем в массиве
        markers[index] = {
            ...originalData,
            caption: newCaption.trim() || "Без названия",
            photos: newPhotos,
            photo: newPhotos[0] || '/static/placeholder.jpg' // обратная совместимость
        };

        reloadAllMarkers();
        saveToLocalStorage();
        showMessage("Изменено!");
    });
};

// === Сохранение ===

async function saveMap() {
    const nameInput = document.getElementById('mapName');
    const name = nameInput.value.trim() || 'Моя любовная карта';

    // Подготавливаем данные
    const processedMarkers = await Promise.all(markers.map(async (m) => {
        const photos = normalizeMarkerPhotos(m);
        
        if (photos.length === 0) {
            return { ...m, photos: [], photo: '/static/placeholder.jpg' };
        }
        
        // Обрабатываем все фото
        const processedPhotos = await Promise.all(photos.map(async (photo) => {
            if (photo.startsWith('data:image/')) {
                // Это base64 — нужно загрузить
                const file = base64ToFile(photo, 'photo.jpg');
                const formData = new FormData();
                formData.append('photo', file);

                try {
                    const response = await fetch('/upload-photo', {
                        method: 'POST',
                        body: formData
                    });
                    const result = await response.json();
                    if (result.success) {
                        return result.url;
                    }
                } catch (err) {
                    console.error('Ошибка загрузки фото:', err);
                }
                return '/static/placeholder.jpg';
            }
            return photo; // уже URL
        }));
        
        return { 
            ...m, 
            photos: processedPhotos,
            photo: processedPhotos[0] || '/static/placeholder.jpg' // обратная совместимость
        };
    }));

    // Отправляем
    fetch('/create', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, markers: processedMarkers })
    })
    .then(res => res.json())
    .then(data => {
        clearLocalStorage();
        showMessage('Карта создана!');
        navigator.clipboard.writeText(window.location.origin + '/edit/' + data.id);
    })
    .catch(err => {
        console.error('Ошибка:', err);
        showMessage('Не удалось создать карту');
    });
}

// Обновление существующей карты
// Обновление существующей карты
async function saveMapChanges() {
    const nameInput = document.getElementById('mapName');
    const name = nameInput.value.trim() || 'Моя любовная карта';

    if (!mapId) {
        showMessage('Ошибка: ID карты не найден');
        return;
    }

    // Подготавливаем данные
    const processedMarkers = await Promise.all(markers.map(async (m) => {
        const photos = normalizeMarkerPhotos(m);
        
        if (photos.length === 0) {
            return { ...m, photos: [], photo: '/static/placeholder.jpg' };
        }
        
        // Обрабатываем все фото
        const processedPhotos = await Promise.all(photos.map(async (photo) => {
            if (photo.startsWith('data:image/')) {
                const file = base64ToFile(photo, 'photo.jpg');
                const formData = new FormData();
                formData.append('photo', file);

                try {
                    const response = await fetch('/upload-photo', {
                        method: 'POST',
                        body: formData
                    });
                    const result = await response.json();
                    if (result.success) {
                        return result.url;
                    }
                } catch (err) {
                    console.error('Ошибка загрузки фото:', err);
                }
                return '/static/placeholder.jpg';
            }
            return photo; // уже URL
        }));
        
        return { 
            ...m, 
            photos: processedPhotos,
            photo: processedPhotos[0] || '/static/placeholder.jpg' // обратная совместимость
        };
    }));

    // ✅ Отправляем на /update/:id
    fetch(`/update/${mapId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, markers: processedMarkers })
    })
    .then(res => res.json())
    .then(data => {
        clearLocalStorage(); // ✅ Убираем черновик
        showMessage('Изменения сохранены!');
        setTimeout(() => {
            window.location.href = `/map/${data.id}`;
        }, 1500);
    })
    .catch(err => {
        console.error('Ошибка:', err);
        showMessage('Не удалось сохранить изменения');
    });
}

// === ПРЕВЬЮ ФОТО ПЕРЕД ЗАГРУЗКОЙ (ГАЛЕРЕЯ) ===

function showPhotoPreviewGallery(files) {
    if (!files || files.length === 0) {
        console.warn('Нет файлов для превью');
        return;
    }
    
    // Очищаем старые URL
    pendingPhotoPreviewUrls.forEach(url => URL.revokeObjectURL(url));
    pendingPhotoPreviewUrls = [];
    
    // Создаем URL для всех файлов
    files.forEach(file => {
        if (file && file.type.startsWith('image/')) {
            const previewUrl = URL.createObjectURL(file);
            pendingPhotoPreviewUrls.push(previewUrl);
        }
    });
    
    const previewContainer = document.getElementById('photoPreviewContainer');
    const photoInfo = document.getElementById('photoInfo');
    
    // Обновляем информацию
    const totalSizeMB = files.reduce((sum, f) => sum + f.size, 0) / 1024 / 1024;
    photoInfo.textContent = `${files.length} фото (${totalSizeMB.toFixed(2)} MB)`;
    
    // Создаем галерею превью
    const wrapper = document.getElementById('photoPreviewWrapper');
    wrapper.innerHTML = ''; // Очищаем
    
    // Создаем контейнер для галереи с адаптивными стилями
    const galleryContainer = document.createElement('div');
    galleryContainer.style.cssText = `
        display: flex;
        gap: 8px;
        overflow-x: auto;
        padding: 8px;
        max-width: 100%;
        scroll-snap-type: x mandatory;
        -webkit-overflow-scrolling: touch;
        scrollbar-width: thin;
    `;
    
    // Добавляем стили для скроллбара
    if (!document.getElementById('gallery-scrollbar-style')) {
        const style = document.createElement('style');
        style.id = 'gallery-scrollbar-style';
        style.textContent = `
            #photoPreviewWrapper div::-webkit-scrollbar {
                height: 4px;
            }
            #photoPreviewWrapper div::-webkit-scrollbar-thumb {
                background: rgba(255, 92, 141, 0.3);
                border-radius: 2px;
            }
        `;
        document.head.appendChild(style);
    }
    
    pendingPhotoPreviewUrls.forEach((url, index) => {
        const photoItem = document.createElement('div');
        photoItem.style.cssText = `
            position: relative;
            flex-shrink: 0;
            width: clamp(80px, 20vw, 120px);
            height: clamp(80px, 20vw, 120px);
            border-radius: 8px;
            overflow: hidden;
            border: 2px solid #ffb6c1;
            scroll-snap-align: start;
            background: #f0f0f0;
        `;
        
        const img = document.createElement('img');
        img.src = url;
        img.style.cssText = 'width: 100%; height: 100%; object-fit: cover; display: block;';
        img.alt = `Фото ${index + 1}`;
        
        // Кнопка удаления фото (увеличиваем для тач-интерфейса)
        const removeBtn = document.createElement('button');
        removeBtn.innerHTML = '×';
        removeBtn.style.cssText = `
            position: absolute;
            top: 4px;
            right: 4px;
            background: rgba(255,255,255,0.95);
            border: none;
            border-radius: 50%;
            width: clamp(28px, 7vw, 32px);
            height: clamp(28px, 7vw, 32px);
            min-width: 28px;
            min-height: 28px;
            cursor: pointer;
            font-size: clamp(16px, 4vw, 18px);
            color: #ff5c8d;
            box-shadow: 0 2px 6px rgba(0,0,0,0.2);
            display: flex;
            align-items: center;
            justify-content: center;
            line-height: 1;
            touch-action: manipulation;
            -webkit-tap-highlight-color: transparent;
            transition: all 0.2s;
        `;
        removeBtn.onclick = (e) => {
            e.stopPropagation();
            removePhotoFromGallery(index);
        };
        removeBtn.onmouseover = function() {
            this.style.transform = 'scale(1.1)';
            this.style.background = 'white';
        };
        removeBtn.onmouseout = function() {
            this.style.transform = 'scale(1)';
            this.style.background = 'rgba(255,255,255,0.95)';
        };
        
        photoItem.appendChild(img);
        photoItem.appendChild(removeBtn);
        galleryContainer.appendChild(photoItem);
    });
    
    wrapper.appendChild(galleryContainer);
    previewContainer.style.display = 'block';
}

function removePhotoFromGallery(index) {
    // Удаляем из массивов
    if (pendingPhotoPreviewUrls[index]) {
        URL.revokeObjectURL(pendingPhotoPreviewUrls[index]);
    }
    pendingPhotoPreviewUrls.splice(index, 1);
    pendingPhotoFiles.splice(index, 1);
    
    // Обновляем превью
    if (pendingPhotoFiles.length > 0) {
        showPhotoPreviewGallery(pendingPhotoFiles);
    } else {
        removePhotoPreview();
    }
}

// Старая функция для обратной совместимости
function showPhotoPreview(file) {
    showPhotoPreviewGallery([file]);
}

function removePhotoPreview() {
    // Очищаем все URL
    pendingPhotoPreviewUrls.forEach(url => URL.revokeObjectURL(url));
    pendingPhotoPreviewUrls = [];
    pendingPhotoFiles = [];
    
    const container = document.getElementById('photoPreviewContainer');
    container.style.display = 'none';
    const wrapper = document.getElementById('photoPreviewWrapper');
    wrapper.innerHTML = '<img id="photoPreview" alt="Превью фото" style="width: 100%; height: 100%; object-fit: cover; display: block;">';
    document.getElementById('photoInfo').textContent = 'Фото выбрано';
}



// === ОТКРЫТЬ ДОБАВЛЕНИЕ МЕТКИ ===
function openAddMarkerModal(lat, lng) {
    const fileInput = document.createElement('input');
    fileInput.type = 'file';
    fileInput.accept = 'image/*';
    fileInput.multiple = true; // ✅ Разрешаем выбор нескольких фото
    fileInput.capture = 'environment';
    fileInput.style.display = 'none';
    document.body.appendChild(fileInput);
    
    fileInput.onchange = async function(e) {
        const files = Array.from(e.target.files);
        if (files.length === 0) {
            fileInput.remove();
            return;
        }
        
        // Проверяем все файлы
        for (const file of files) {
            if (file.size > MAX_PHOTO_SIZE) {
                showMessage(`Фото "${file.name}" слишком большое (${(file.size / 1024 / 1024).toFixed(1)}MB). Макс. 5MB.`, 'error');
                fileInput.remove();
                return;
            }
            
            if (!file.type.startsWith('image/')) {
                showMessage(`"${file.name}" не является изображением`, 'error');
                fileInput.remove();
                return;
            }
        }
        
        // Сохраняем все файлы
        pendingPhotoFiles = files;
        showPhotoPreviewGallery(files);
        document.getElementById('captionModal').classList.add('active');
        document.getElementById('captionInput').focus();
        window.pendingMarkerCoords = { lat, lng };
        
        fileInput.remove();
    };
    
    fileInput.click();
}

// === ЗАКРЫТЬ МОДАЛКУ ===
function closeCaptionModal() {
    document.getElementById('captionModal').classList.remove('active');
    document.getElementById('captionInput').value = '';
    removePhotoPreview();
    pendingPhotoFiles = [];
    pendingPhotoPreviewUrls = [];
    window.pendingMarkerCoords = null;
}

// === СОХРАНИТЬ ПОДПИСЬ ===
function saveCaption() {
    const input = document.getElementById('captionInput');
    const caption = input.value.trim();
    
    if (pendingPhotoFiles.length === 0 || !window.pendingMarkerCoords) {
        showMessage("Сначала выберите фото", 'error');
        return;
    }
    
    if (caption === '') {
        showModalConfirm(
            "Оставить подпись пустой?",
            () => processPhotoAndAddMarker("Без названия"),
            { confirmText: "Оставить" }
        );
        return;
    }
    
    processPhotoAndAddMarker(caption);
}

// === ОБРАБОТКА ФОТО И ДОБАВЛЕНИЕ ===
async function processPhotoAndAddMarker(caption) {
    const { lat, lng } = window.pendingMarkerCoords;
    
    showMessage(`Обрабатываем ${pendingPhotoFiles.length} фото...`, 'info');
    
    try {
        // Обрабатываем все фото
        const photos = await Promise.all(
            pendingPhotoFiles.map(file => fileToBase64Optimized(file))
        );
        
        const newMarker = {
            lat,
            lng,
            photos: photos, // ✅ Массив фото
            photo: photos[0], // Обратная совместимость: первое фото
            caption: caption,
            createdAt: new Date().toISOString(),
            id: Date.now() + Math.random().toString(36).substr(2, 9)
        };
        
        markers.push(newMarker);
        reloadAllMarkers(); // перерисовываем
        saveToLocalStorage();
        showMessage(`❤️ Метка добавлена с ${photos.length} фото!`, 'success');
        closeCaptionModal();
        
    } catch (err) {
        console.error("Ошибка обработки фото:", err);
        showMessage("Не удалось обработать фото", 'error');
    }
}

// === ОПТИМИЗИРОВАННОЕ КОНВЕРТИРОВАНИЕ В base64 ===
async function fileToBase64Optimized(file) {
    if (file.size < 1 * 1024 * 1024) {
        return await fileToBase64(file);
    }

    return new Promise((resolve) => {
        const img = new Image();
        img.onload = function () {
            const canvas = document.createElement('canvas');
            const ctx = canvas.getContext('2d');
            const scale = 0.8;
            canvas.width = this.width * scale;
            canvas.height = this.height * scale;
            ctx.drawImage(this, 0, 0, canvas.width, canvas.height);

            canvas.toBlob((blob) => {
                const reader = new FileReader();
                reader.onload = () => resolve(reader.result);
                reader.readAsDataURL(blob);
            }, 'image/jpeg', 0.8);
        };
        img.src = URL.createObjectURL(file);
    });
}

// Вспомогательная функция
function finalizeAddMarker(finalCaption) {
    const photoData = window.pendingPhoto;

    const newMarker = {
        lat: photoData.lat,
        lng: photoData.lng,
        photo: photoData.photoUrl,
        caption: finalCaption,
        createdAt: new Date().toISOString()
    };

    markers.push(newMarker);
    saveToLocalStorage();
    reloadAllMarkers();
    photoData.resolve(finalCaption);
    showMessage("Метка добавлена!");
    closeCaptionModal();
    document.getElementById('captionInput').value = '';
}

function triggerAddMarker() {
    // Просто симулируем клик по карте
    showMessage("Кликни на карте — чтобы поставить сердечко");
}

window.addEventListener('beforeunload', (e) => {
    if (markers.length > 0 || document.getElementById('mapName').value.trim()) {
        e.preventDefault();
        e.returnValue = '';
    }
});

// === КНОПКА "СБРОСИТЬ ВСЁ" ===
document.getElementById('clearAllBtn')?.addEventListener('click', () => {
    showModalConfirm(
        "Ты точно хочешь удалить ВСЁ? Все метки и название будут потеряны.",
        () => {
            markers = [];
            document.getElementById('mapName').value = '';
            reloadAllMarkers();
            clearLocalStorage();
            showMessage("Всё очищено");
        },
        { confirmText: "Да, сбросить", cancelText: "Отмена" }
    );
});


function openShareModal(button) {
    const mapId = button.getAttribute('data-id');
    const mapName = button.getAttribute('data-name');
    const markers = JSON.parse(button.getAttribute('data-markers') || '[]');

    window.currentShareData = { mapId, mapName, markers };

    document.getElementById('shareLink').value = window.location.origin + '/map/' + mapId;

    // Показываем модалку
    document.getElementById('shareModal').classList.add('active');
}

// Регистрация PWA
if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
        navigator.serviceWorker.register('/static/service-worker.js')
            .then(reg => console.log('✅ SW зарегистрирован'))
            .catch(err => console.log('❌ Ошибка:', err));
    });
}