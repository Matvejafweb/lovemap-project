// Проверка отладки
console.log("✅ view.js загружен");
console.log("✅ Leaflet доступен:", typeof L !== 'undefined');

let map;
let markerCluster = null;
let currentView = 'light'; // 'light', 'satellite'
let lightTiles, satelliteTiles, labelsLayer;

// === ГЛОБАЛЬНЫЕ ФУНКЦИИ ===

// Вспомогательная функция для нормализации фото
function normalizeMarkerPhotos(marker) {
    if (marker.photos && Array.isArray(marker.photos)) {
        return marker.photos;
    } else if (marker.photo) {
        return [marker.photo];
    }
    return [];
}

// Создание содержимого попапа
function createPopupContent(markerData) {
    const photos = normalizeMarkerPhotos(markerData);
    const hasMultiplePhotos = photos.length > 1;
    const markerId = markerData.id || `marker_${markerData.lat}_${markerData.lng}`;
    const isMobile = window.innerWidth < 768;

    // Сохраняем фото для галереи
    if (!window.galleryPhotosData) window.galleryPhotosData = {};
    window.galleryPhotosData[markerId] = photos;

    // Галерея фото (адаптивная)
    let photoGalleryHTML = '';
    if (photos.length > 0) {
        const firstPhoto = photos[0];

        if (hasMultiplePhotos) {
            photoGalleryHTML = `
                <div class="photo-gallery-view">
                    <div class="gallery-container-view">
                        <img src="${firstPhoto}" 
                             class="gallery-main-img-view" 
                             data-photo-index="0" 
                             data-marker-id="${markerId}"
                             alt="${markerData.caption || 'Фото воспоминания'}">
                        <button class="gallery-prev-view" onclick="changeGalleryPhotoView('${markerId}', -1)">‹</button>
                        <button class="gallery-next-view" onclick="changeGalleryPhotoView('${markerId}', 1)">›</button>
                        <div class="gallery-indicator-view">1 / ${photos.length}</div>
                    </div>
                    <div class="gallery-thumbnails-view">
                        ${photos.map((photo, idx) => `
                            <img src="${photo}" 
                                 onclick="setGalleryPhotoView('${markerId}', ${idx})" 
                                 class="gallery-thumb-view" 
                                 data-photo-index="${idx}" 
                                 data-marker-id="${markerId}"
                                 alt="Фото ${idx + 1}">
                        `).join('')}
                    </div>
                </div>
            `;
        } else {
            photoGalleryHTML = `
                <div class="single-photo-view">
                    <img src="${firstPhoto}" 
                         alt="${markerData.caption || 'Фото воспоминания'}"
                         class="single-main-img-view">
                </div>
            `;
        }
    }

    return `
        <div class="love-popup-view ${isMobile ? 'mobile' : ''}">
            <p class="popup-title">${markerData.caption || 'Без названия'}</p>
            
            <div class="popup-location">
                <span>📍</span>
                <span>${markerData.lat.toFixed(5)}, ${markerData.lng.toFixed(5)}</span>
            </div>

            ${photoGalleryHTML}

            <div class="popup-heart-corner">❤️</div>
        </div>
    `;
}

// Функции для навигации по галерее
window.changeGalleryPhotoView = function(markerId, direction) {
    const mainImg = document.querySelector(`.gallery-main-img-view[data-marker-id="${markerId}"]`);
    if (!mainImg) return;
    
    const container = mainImg.closest('.photo-gallery-view');
    if (!container) return;
    
    const indicator = container.querySelector('.gallery-indicator-view');
    const thumbs = container.querySelectorAll(`.gallery-thumb-view[data-marker-id="${markerId}"]`);
    
    let currentIndex = parseInt(mainImg.dataset.photoIndex);
    const photos = window.galleryPhotosData && window.galleryPhotosData[markerId];
    if (!photos) return;
    
    currentIndex = (currentIndex + direction + photos.length) % photos.length;
    mainImg.src = photos[currentIndex];
    mainImg.dataset.photoIndex = currentIndex;
    if (indicator) {
        indicator.textContent = `${currentIndex + 1} / ${photos.length}`;
    }
    
    thumbs.forEach((thumb, idx) => {
        if (idx === currentIndex) {
            thumb.style.borderColor = '#ff5c8d';
            thumb.style.opacity = '1';
        } else {
            thumb.style.borderColor = 'transparent';
            thumb.style.opacity = '0.6';
        }
    });
};

window.setGalleryPhotoView = function(markerId, index) {
    const mainImg = document.querySelector(`.gallery-main-img-view[data-marker-id="${markerId}"]`);
    if (!mainImg) return;
    
    const container = mainImg.closest('.photo-gallery-view');
    if (!container) return;
    
    const indicator = container.querySelector('.gallery-indicator-view');
    const thumbs = container.querySelectorAll(`.gallery-thumb-view[data-marker-id="${markerId}"]`);
    const photos = window.galleryPhotosData && window.galleryPhotosData[markerId];
    if (!photos) return;
    
    mainImg.src = photos[index];
    mainImg.dataset.photoIndex = index;
    if (indicator) {
        indicator.textContent = `${index + 1} / ${photos.length}`;
    }
    
    thumbs.forEach((thumb, idx) => {
        if (idx === index) {
            thumb.style.borderColor = '#ff5c8d';
            thumb.style.opacity = '1';
        } else {
            thumb.style.borderColor = 'transparent';
            thumb.style.opacity = '0.6';
        }
    });
};

// Анимация появления метки
function animateMarkerAppearance(element, delayIndex) {
    if (!element) return;
    
    setTimeout(() => {
        element.style.opacity = '0';
        element.style.transform = 'translateY(20px) scale(0.8)';
        element.style.transition = 'none';
        
        // Принудительный reflow
        void element.offsetWidth;
        
        element.style.transition = 'opacity 0.6s ease, transform 0.6s cubic-bezier(0.34, 1.56, 0.64, 1)';
        element.style.opacity = '1';
        element.style.transform = 'translateY(0) scale(1)';
    }, delayIndex * 80);
}

// Создание отдельной метки
function createMarker(markerData, index) {
    const heartIcon = L.divIcon({
        className: 'love-marker',
        html: '❤️',
        iconSize: [30, 30],
        iconAnchor: [15, 30]
    });

    const marker = L.marker([markerData.lat, markerData.lng], { 
        icon: heartIcon,
        title: markerData.caption || 'Воспоминание'
    });

    // Сохраняем данные фото для галереи
    const markerId = markerData.id || `marker_${markerData.lat}_${markerData.lng}`;
    if (!window.galleryPhotosData) window.galleryPhotosData = {};
    window.galleryPhotosData[markerId] = normalizeMarkerPhotos(markerData);

    const popupContent = createPopupContent(markerData);
    
    marker.bindPopup(popupContent, {
        minWidth: 100,
        maxWidth: window.innerWidth < 768 ? window.innerWidth - 40 : 300,
        autoClose: true,
        closeButton: true,
        className: 'love-popup-enhanced',
        closeOnClick: false
    });

    marker.on('add', function() {
        animateMarkerAppearance(this.getElement(), index);
    });
    
    // Добавляем поддержку свайпов после открытия попапа
    marker.on('popupopen', function() {
        addSwipeToGalleryView(this.getPopup().getElement());
    });


    // Скрытие заголовка при открытии/закрытии попапа
    marker.on('popupopen', function () {
        const header = document.querySelector('.map-header');
        if (header) {
            header.style.opacity = '0';
            header.style.transform = 'translateX(-50%) translateY(-10px)';
            header.style.pointerEvents = 'none';
        }
    });

    // Возвращение заголовка при закрытии попапа
    marker.on('popupclose', function () {
        const header = document.querySelector('.map-header');
        if (header) {
            header.style.opacity = '1';
            header.style.transform = 'translateX(-50%) translateY(0)';
            header.style.pointerEvents = 'auto';
        }
    });

    return marker;
}

// Поддержка свайпов для галереи в режиме просмотра
function addSwipeToGalleryView(popupElement) {
    if (!popupElement) return;
    
    const galleryContainer = popupElement.querySelector('.gallery-container-view');
    if (!galleryContainer) return;
    
    // Проверяем, не добавлены ли уже обработчики
    if (galleryContainer.dataset.swipeAdded === 'true') return;
    galleryContainer.dataset.swipeAdded = 'true';
    
    let startX = 0;
    let startY = 0;
    let isSwiping = false;
    const swipeThreshold = 50;
    const markerId = galleryContainer.querySelector('.gallery-main-img-view')?.dataset.markerId;
    
    if (!markerId) return;
    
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
            if (diffX > 0) {
                // Свайп вправо = предыдущее фото
                changeGalleryPhotoView(markerId, -1);
            } else {
                // Свайп влево = следующее фото
                changeGalleryPhotoView(markerId, 1);
            }
        }
        
        isSwiping = false;
    }, { passive: true });
}

// Функция создания кластерных иконок
function createClusterIcon(cluster) {
    const count = cluster.getChildCount();
    let size = 'medium';
    
    if (count < 10) size = 'small';
    else if (count > 100) size = 'large';
    
    return L.divIcon({
        html: `<div class="cluster-${size}">
                 <span>${count}</span>
                 <div class="heart-bg">❤️</div>
               </div>`,
        className: 'custom-cluster',
        iconSize: size === 'small' ? [40, 40] : 
                 size === 'medium' ? [50, 50] : [60, 60]
    });
}

// Добавление меток с кластеризацией
function addMarkersWithClustering(markersData) {
    // Создаем кластерную группу
    const clusterGroup = L.markerClusterGroup({
        chunkedLoading: true,
        chunkDelay: 100,
        spiderfyOnMaxZoom: true,
        showCoverageOnHover: true,
        zoomToBoundsOnClick: true,
        maxClusterRadius: 80,
        spiderLegPolylineOptions: {
            weight: 1.5,
            color: '#ff5c8d',
            opacity: 0.7
        },
        iconCreateFunction: createClusterIcon
    });

    // Добавляем метки в кластер
    markersData.forEach((m, index) => {
        const marker = createMarker(m, index);
        clusterGroup.addLayer(marker);
    });

    // Добавляем кластер на карту
    map.addLayer(clusterGroup);
    
    return clusterGroup;
}

// Добавление кнопки "Показать все метки"
function addShowAllButton(clusterGroup, markersData) {
    if (markersData.length <= 5) return;
    
    const button = L.control({ position: 'topright' });
    
    button.onAdd = function() {
        const div = L.DomUtil.create('div', 'show-all-button');
        div.innerHTML = `
            <button>
                <span>👁</span>
                Показать все (${markersData.length})
            </button>
        `;
        
        div.onclick = function() {
            if (clusterGroup) {
                clusterGroup.zoomToShowLayer(clusterGroup.getLayers()[0], function() {
                    console.log("✅ Все метки показаны");
                });
            }
        };
        
        return div;
    };
    
    button.addTo(map);
}

// Обновление настроек кластеризации при зуме
function updateClusterSettings(zoom) {
    if (!markerCluster) return;
    
    if (zoom > 14) {
        markerCluster.options.maxClusterRadius = 40;
    } else if (zoom > 10) {
        markerCluster.options.maxClusterRadius = 60;
    } else {
        markerCluster.options.maxClusterRadius = 80;
    }
    
    markerCluster.refreshClusters();
}

// Переключение вида карты
function toggleMapView() {
    const viewToggle = document.getElementById('viewToggle');
    if (!viewToggle) return;
    
    // Удаляем все слои
    map.eachLayer(layer => {
        if (layer === lightTiles || layer === satelliteTiles || layer === labelsLayer) {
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
}

// Ленивая загрузка изображений
function addLazyLoading() {
    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                const img = entry.target;
                const src = img.getAttribute('data-src');
                if (src) {
                    img.src = src;
                    img.removeAttribute('data-src');
                }
                observer.unobserve(img);
            }
        });
    }, {
        rootMargin: '50px',
        threshold: 0.1
    });
    
    // Наблюдаем за изображениями в попапах
    map.on('popupopen', function(e) {
        const popup = e.popup;
        const images = popup.getElement().querySelectorAll('img[data-src]');
        images.forEach(img => observer.observe(img));
    });
}

// === ИНИЦИАЛИЗАЦИЯ САЙДБАРА В РЕЖИМЕ ПРОСМОТРА ===
function initViewSidebar() {
    const sidebar = document.getElementById('sidebar');
    const markersList = document.getElementById('markersList');
    const searchInput = document.getElementById('searchInput');
    const filterWithPhoto = document.getElementById('filterWithPhoto');
    const filterNoPhoto = document.getElementById('filterNoPhoto');
    const filterTime = document.getElementById('filterTime');
    const sortOrder = document.getElementById('sortOrder');
    const resetFilters = document.getElementById('resetFilters');
    const sidebarToggle = document.getElementById('sidebarToggle');

    let allMarkersData = [];

    // Загружаем данные из #map-data
    try {
        const dataElement = document.getElementById('map-data');
        if (dataElement) {
            allMarkersData = JSON.parse(dataElement.textContent);
            if (!Array.isArray(allMarkersData)) allMarkersData = [];
        }
    } catch (e) {
        console.error("❌ Ошибка парсинга данных:", e);
        allMarkersData = [];
    }

    // Открыть/закрыть сайдбар
    const toggleSidebar = (open = !sidebar.classList.contains('open')) => {
        if (open) {
            sidebar.classList.remove('closed');
            sidebar.classList.add('open');
        } else {
            sidebar.classList.add('closed');
            sidebar.classList.remove('open');
        }
    };

    sidebarToggle?.addEventListener('click', (e) => {
        e.stopPropagation();
        toggleSidebar();
    });

    // Лететь к метке
    window.flyToMarker = function(id) {
        const marker = allMarkersData.find(m => m.id === id);
        if (!marker) return;

        map.flyTo([marker.lat, marker.lng], 14, { duration: 1.5 });

        // Подсветка в списке
        document.querySelectorAll('.marker-item').forEach(el => {
            el.classList.remove('active');
        });
        document.querySelector(`.marker-item[data-id="${id}"]`)?.classList.add('active');
    };

    // Подсветка на карте
    function highlightMarkerOnMap(id, highlight = true) {
        const marker = allMarkersData.find(m => m.id === id);
        if (!marker) return;

        map.eachLayer(layer => {
            if (layer instanceof L.Marker) {
                const latLng = layer.getLatLng();
                if (Math.abs(latLng.lat - marker.lat) < 0.00001 && 
                    Math.abs(latLng.lng - marker.lng) < 0.00001) {
                    const el = layer.getElement();
                    if (el) {
                        el.style.transform = highlight ? 'scale(1.3)' : '';
                        el.style.zIndex = highlight ? 1000 : '';
                    }
                }
            }
        });
    }

    // Рендер списка меток
    function renderMarkersList() {
        let filtered = [...allMarkersData];

        const query = searchInput.value.toLowerCase();
        const withPhoto = filterWithPhoto.checked;
        const noPhoto = filterNoPhoto.checked;
        const timeFilter = filterTime.value;
        const sort = sortOrder.value;

        // Поиск
        if (query) {
            filtered = filtered.filter(m =>
                m.caption?.toLowerCase().includes(query) ||
                (m.photo && m.photo.toLowerCase().includes(query))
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

        // Фильтр по времени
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
                case 'az': return a.caption?.localeCompare(b.caption) || 0;
                case 'za': return b.caption?.localeCompare(a.caption) || 0;
                case 'photos': return (b.photo ? 1 : 0) - (a.photo ? 1 : 0);
                case 'newest':
                default: return new Date(b.createdAt) - new Date(a.createdAt);
            }
        });

        // Очистка и рендер
        markersList.innerHTML = '';
        filtered.forEach((m, i) => {
            const item = document.createElement('div');
            item.className = 'marker-item';
            item.dataset.id = m.id;
            item.innerHTML = `
                <h4>${i + 1}. ${m.caption || 'Без названия'}</h4>
                <p>${m.caption && m.caption.length > 50 ? m.caption.slice(0, 50) + '...' : (m.caption || '')}</p>
                <div class="meta">
                    📅 ${new Date(m.createdAt).toLocaleDateString('ru')}
                    ${m.photo ? '📸' : ''}
                </div>
                <div class="actions">
                    <button class="fly" onclick="flyToMarker('${m.id}')">🎯 Перейти</button>
                </div>
            `;
            item.onclick = () => flyToMarker(m.id);
            item.onmouseenter = () => highlightMarkerOnMap(m.id, true);
            item.onmouseleave = () => highlightMarkerOnMap(m.id, false);
            markersList.appendChild(item);
        });

        // Статистика
        const totalPhotos = filtered.reduce((sum, m) => {
            const photos = normalizeMarkerPhotos(m);
            return sum + photos.filter(p => p && p !== '/static/placeholder.jpg').length;
        }, 0);
        
        const totalMarkersEl = document.getElementById('totalMarkers');
        const statTotalEl = document.getElementById('statTotal');
        const statPhotosEl = document.getElementById('statPhotos');
        const statDaysEl = document.getElementById('statDays');
        
        if (totalMarkersEl) totalMarkersEl.textContent = filtered.length;
        if (statTotalEl) statTotalEl.textContent = filtered.length;
        if (statPhotosEl) statPhotosEl.textContent = totalPhotos;
        
        // Уникальные дни
        if (statDaysEl) {
            const uniqueDays = new Set(filtered.map(m => new Date(m.createdAt).toDateString())).size;
            statDaysEl.textContent = uniqueDays;
        }
    }

    // Сброс фильтров
    if (resetFilters) {
        resetFilters.addEventListener('click', () => {
            searchInput.value = '';
            filterWithPhoto.checked = true;
            filterNoPhoto.checked = false;
            filterTime.value = 'month';
            sortOrder.value = 'newest';
            renderMarkersList();
        });
    }

    // Обновление при изменениях
    [searchInput, filterWithPhoto, filterNoPhoto, filterTime, sortOrder].forEach(el => {
        el?.addEventListener('change', renderMarkersList);
    });

    // Первый рендер
    renderMarkersList();

    // Создаем глобальную кнопку сайдбара, если её нет
    if (!document.getElementById('globalSidebarToggle')) {
        const globalToggle = document.createElement('button');
        globalToggle.id = 'globalSidebarToggle';
        globalToggle.className = 'btn-icon';
        globalToggle.innerHTML = '☰';
        globalToggle.title = 'Открыть панель управления';
        document.body.appendChild(globalToggle);
        globalToggle.addEventListener('click', () => toggleSidebar());
    }
}

// Управление заголовком
function initHeaderToggle() {
    const headerContainer = document.getElementById('headerContainer');
    const toggleHeaderBtn = document.getElementById('toggleHeaderBtn');
    
    if (!headerContainer || !toggleHeaderBtn) return;
    
    let isHeaderVisible = true;

    // Восстанавливаем состояние из localStorage
    const savedState = localStorage.getItem('headerVisible');
    if (savedState === 'false') {
        headerContainer.classList.remove('visible');
        headerContainer.classList.add('hidden');
        toggleHeaderBtn.textContent = '⬇️';
        toggleHeaderBtn.classList.add('rotate');
        isHeaderVisible = false;
    }

    // Переключение
    toggleHeaderBtn.addEventListener('click', function () {
        if (isHeaderVisible) {
            headerContainer.classList.remove('visible');
            headerContainer.classList.add('hidden');
            toggleHeaderBtn.textContent = '⬇️';
            toggleHeaderBtn.classList.add('rotate');
            isHeaderVisible = false;
        } else {
            headerContainer.classList.remove('hidden');
            headerContainer.classList.add('visible');
            toggleHeaderBtn.textContent = '⬆️';
            toggleHeaderBtn.classList.remove('rotate');
            isHeaderVisible = true;
        }

        // Сохраняем состояние
        localStorage.setItem('headerVisible', isHeaderVisible);
    });
}

// === ОСНОВНАЯ ИНИЦИАЛИЗАЦИЯ ===
document.addEventListener('DOMContentLoaded', () => {
    console.log("✅ DOM загружен, инициализация просмотра карты...");
    
    // Получаем данные из скрипта
    const header = document.querySelector('.map-header');
    header.style.transform = 'translateX(-50%) translateY(-10px)';

    
    const dataElement = document.getElementById('map-data');
    if (!dataElement) {
        console.error("❌ Элемент #map-data не найден!");
        return;
    }

    let markersData;
    try {
        markersData = JSON.parse(dataElement.textContent);
    } catch (err) {
        console.error("❌ Ошибка парсинга данных карты:", err);
        return;
    }

    // Проверяем, массив ли это
    if (!Array.isArray(markersData)) {
        console.warn("⚠️ markersData — не массив:", markersData);
        markersData = [];
    }

    // Инициализируем карту с оптимизацией
    map = L.map('map', {
        preferCanvas: true,
        fadeAnimation: false,
        zoomAnimation: false,
        markerZoomAnimation: false,
        trackResize: true,
        bounceAtZoomLimits: false
    });

    // Создаем слои
    lightTiles = L.tileLayer('https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png', {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    });
    
    satelliteTiles = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
        attribution: 'Imagery &copy; <a href="https://www.arcgis.com">Esri</a>'
    });
    
    labelsLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', {
        pane: 'overlayPane',
        opacity: 0.9,
        attribution: 'Labels &copy; <a href="https://www.arcgis.com">Esri</a>'
    });

    // Инициализация переключателя вида
    const viewToggle = document.getElementById('viewToggle');
    if (viewToggle) {
        viewToggle.addEventListener('click', toggleMapView);
    }

    // Восстанавливаем сохраненный вид
    const savedView = localStorage.getItem('mapView');
    if (savedView === 'satellite') {
        map.addLayer(satelliteTiles);
        map.addLayer(labelsLayer);
        if (viewToggle) viewToggle.textContent = '🗺️ Карта';
        currentView = 'satellite';
    } else {
        map.addLayer(lightTiles);
        if (viewToggle) viewToggle.textContent = '🌍 Спутник';
        currentView = 'light';
    }

    // Добавляем метки с кластеризацией
    if (markersData.length > 0) {
        markerCluster = addMarkersWithClustering(markersData);
        
        // Автоматически подбираем зум
        if (markersData.length === 1) {
            map.setView([markersData[0].lat, markersData[0].lng], 14);
        } else if (markersData.length <= 10) {
            const group = new L.featureGroup(
                markersData.map(m => L.marker([m.lat, m.lng]))
            );
            map.fitBounds(group.getBounds().pad(0.1));
        } else {
            map.fitBounds(markerCluster.getBounds().pad(0.1));
        }
        
        // Добавляем кнопку "Показать все"
        addShowAllButton(markerCluster, markersData);
        
        // Обновляем кластеризацию при зуме
        map.on('zoomend', function() {
            updateClusterSettings(map.getZoom());
        });
    } else {
        // Нет меток - показываем центр России
        map.setView([55.7558, 37.6176], 5);
        console.log("ℹ️ Нет меток для отображения");
    }

    console.log(`✅ Отображено ${markersData.length} меток с кластеризацией`);
    
    // Добавляем ленивую загрузку
    addLazyLoading();
    
    // Инициализируем переключение заголовка
    initHeaderToggle();
    
    // Инициализируем сайдбар
    setTimeout(() => {
        initViewSidebar();
    }, 500);

    function toggleSidebar(open = !document.getElementById('sidebar').classList.contains('open')) {
        const sidebar = document.getElementById('sidebar');
        if (open) {
            sidebar.classList.remove('closed');
            sidebar.classList.add('open');
        } else {
            sidebar.classList.add('closed');
            sidebar.classList.remove('open');
        }
    }

    function initSwipeForSidebar() {
        const sidebar = document.getElementById('sidebar');
        if (!sidebar) {
            console.warn('❌ #sidebar не найден при инициализации свайпа');
            return;
        }

        let touchStartX = 0;
        let touchStartY = 0;
        let isSwiping = false;
        const swipeThreshold = 20; // Минимальное смещение для распознавания свайпа

        // Позиционирование
        Object.assign(sidebar.style, {
            position: 'fixed',
            top: 0,
            left: 0,
            height: '100%',
            zIndex: 1050,
            overflow: 'hidden',
            transition: 'transform 0.2s ease-out'
        });

        sidebar.addEventListener('touchstart', function(e) {
            // Разрешаем свайп только если сайдбар открыт
            if (!sidebar.classList.contains('open')) return;

            const touch = e.touches[0];
            touchStartX = touch.clientX;
            touchStartY = touch.clientY;
            isSwiping = true;
        }, { passive: true });

        sidebar.addEventListener('touchmove', function(e) {
            if (!isSwiping) return;

            const touch = e.touches[0];
            const diffX = touch.clientX - touchStartX;
            const diffY = Math.abs(touch.clientY - touchStartY);

            // Разрешаем только горизонтальный свайп (вправо ←)
            if (diffY < 50 && diffX < 0) {
                e.preventDefault(); // 🔥 Только с passive: false
                sidebar.style.transform = `translateX(${diffX}px)`; // двигаем влево
            }
        }, { passive: false }); // ← Критично: passive: false

        sidebar.addEventListener('touchend', function() {
            if (!isSwiping) return;
            isSwiping = false;

            const transform = window.getComputedStyle(sidebar).transform;
            let currentX = 0;
            if (transform !== 'none') {
                currentX = parseFloat(transform.split(',')[4]);
            }

            // Сбрасываем transition и transform
            sidebar.style.transition = 'transform 0.2s ease-out';
            sidebar.style.transform = '';

            // Если свайп был значительным влево — закрываем
            if (currentX < -swipeThreshold) {
                toggleSidebar(false);
            }
        }, { passive: true });
    }
    initSwipeForSidebar();

});

// Экспортируем функции для глобального доступа
window.LoveMapView = {
    getMap: () => map,
    getMarkers: () => markerCluster,
    showAllMarkers: function() {
        if (markerCluster) {
            markerCluster.zoomToShowLayer(markerCluster.getLayers()[0]);
        }
    },
    toggleMapView: toggleMapView,
    flyToMarker: (id) => window.flyToMarker(id)
};