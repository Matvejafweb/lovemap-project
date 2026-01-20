// === LOADER.JS - Минималистичный прелоадер ===

class PageLoader {
    constructor() {
        this.loader = document.getElementById('page-loader');
        this.startTime = Date.now();
        this.minDisplayTime = 200; // Минимальное время показа 0.8 сек
        
        // Если лоадер уже есть в HTML (например, добавлен вручную)
        if (this.loader) {
            this.init();
        } else {
            this.createLoader();
        }
    }
    
    createLoader() {
        // Проверяем, не был ли уже создан лоадер
        if (document.getElementById('page-loader')) {
            this.loader = document.getElementById('page-loader');
            this.init();
            return;
        }
        
        const loaderHTML = `
            <div id="page-loader">
                <div class="loader-circle">
                    <div class="loader-dot"></div>
                </div>
            </div>
        `;
        
        document.body.insertAdjacentHTML('afterbegin', loaderHTML);
        this.loader = document.getElementById('page-loader');
        this.init();
    }
    
    init() {
        // Блокируем скролл
        document.body.style.overflow = 'hidden';
        
        // Если страница уже загружена, быстро скрываем
        if (document.readyState === 'complete') {
            setTimeout(() => this.hide(), 200);
            return;
        }
        
        // Ждём загрузки DOM
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', () => this.onDomReady());
        } else {
            this.onDomReady();
        }
        
        // Фолбэк на всякий случай
        setTimeout(() => this.hide(), 200);
    }
    
    onDomReady() {
        // Даём время на инициализацию скриптов
        setTimeout(() => {
            if (document.readyState === 'complete') {
                this.hide();
            } else {
                window.addEventListener('load', () => {
                    setTimeout(() => this.hide(), 200);
                });
            }
        }, 300);
    }
    
    hide() {
        const elapsedTime = Date.now() - this.startTime;
        const remainingTime = Math.max(0, this.minDisplayTime - elapsedTime);
        
        setTimeout(() => {
            // Добавляем класс для анимации исчезновения
            this.loader.classList.add('loader-fade-out');
            
            // Даём время на анимацию
            setTimeout(() => {
                this.loader.classList.add('hidden');
                
                // Восстанавливаем скролл
                document.body.style.overflow = '';
                document.body.style.overflowX = 'hidden';
                
                // Удаляем из DOM через время
                setTimeout(() => {
                    if (this.loader && this.loader.parentNode) {
                        this.loader.parentNode.removeChild(this.loader);
                    }
                }, 500);
                
            }, 500);
            
        }, remainingTime);
    }
    
    // Публичные методы
    hideNow() {
        this.hide();
    }
    
    show() {
        if (!this.loader || !this.loader.parentNode) {
            this.createLoader();
        } else {
            this.loader.classList.remove('hidden');
            this.loader.classList.remove('loader-fade-out');
            document.body.style.overflow = 'hidden';
        }
    }
}

// Автоматическая инициализация
(function initLoader() {
    // Не показываем если:
    // 1. Страница уже полностью загружена
    // 2. Лоадер уже существует
    // 3. Пользователь предпочитает уменьшенное движение
    if (document.readyState === 'complete' || 
        document.getElementById('page-loader') ||
        window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        return;
    }
    
    // Небольшая задержка для предотвращения мерцания
    setTimeout(() => {
        try {
            window.PageLoader = new PageLoader();
            
            // Экспортируем методы
            window.hideLoader = () => window.PageLoader?.hideNow();
            window.showLoader = () => window.PageLoader?.show();
        } catch (e) {
            console.warn('Loader init error:', e);
        }
    }, 50);
})();