"""
LoveMap - объединенная версия (старый рабочий код + улучшения)
"""

import os
from datetime import datetime
import json
import shutil
import gzip
import json
from datetime import datetime, timedelta
import sqlite3
import uuid
import logging
import hashlib
from contextlib import contextmanager
from functools import wraps

from flask import (
    Flask, render_template, request, jsonify, redirect, 
    url_for, session, flash, abort, send_file
)
from flask_wtf.csrf import CSRFProtect, generate_csrf
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import qrcode
import requests
import random
from authlib.integrations.flask_client import OAuth
from urllib.parse import urlencode
import secrets
from dotenv import load_dotenv
load_dotenv()  # Это должно быть ПЕРЕД всеми импортами

# ===================== КОНФИГУРАЦИЯ =====================
class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or "super-secret-key-change-in-production"
    DATABASE_PATH = os.environ.get('DATABASE_PATH', 'data/maps.db')
    UPLOAD_FOLDER = 'static/uploads'
    MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
    SESSION_COOKIE_SECURE = os.environ.get('FLASK_ENV') == 'production'
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    WTF_CSRF_ENABLED = False

    GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID')
    GOOGLE_CLIENT_SECRET = os.environ.get('GOOGLE_CLIENT_SECRET')
    VK_CLIENT_ID = os.environ.get('VK_CLIENT_ID')
    VK_CLIENT_SECRET = os.environ.get('VK_CLIENT_SECRET')
    YANDEX_CLIENT_ID = os.environ.get('YANDEX_CLIENT_ID')
    YANDEX_CLIENT_SECRET = os.environ.get('YANDEX_CLIENT_SECRET')
    GITHUB_CLIENT_ID = os.environ.get('GITHUB_CLIENT_ID')
    GITHUB_CLIENT_SECRET = os.environ.get('GITHUB_CLIENT_SECRET')


# ===================== ИНИЦИАЛИЗАЦИЯ =====================
app = Flask(__name__)
app.config.from_object(Config)

# Безопасность
csrf = CSRFProtect(app)

# Rate limiting
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per day", "50 per hour"],
    storage_uri="memory://",
)

# Логгирование
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/app.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Создаем директории
for folder in ['data', 'static/uploads', 'static/qr', 'static/thumbs', 'logs']:
    os.makedirs(folder, exist_ok=True)


# ===================== OAuth КОНФИГУРАЦИЯ =====================
oauth = OAuth(app)
VK_REDIRECT_URI = f"{os.environ.get('BASE_URL')}/auth/vk/callback"
# Конфигурация OAuth провайдеров
oauth_providers = {
    'google': {
        'client_id': os.environ.get('GOOGLE_CLIENT_ID'),
        'client_secret': os.environ.get('GOOGLE_CLIENT_SECRET'),
        'server_metadata_url': 'https://accounts.google.com/.well-known/openid-configuration',
        'client_kwargs': {'scope': 'openid email profile'}
    },
    # В oauth_providers замените конфигурацию VK:
    'vk': {
        'client_id': os.environ.get('VK_CLIENT_ID'),
        'client_secret': os.environ.get('VK_CLIENT_SECRET'),
        'api_base_url': 'https://api.vk.com/method/',
        'access_token_url': 'https://oauth.vk.com/access_token',
        'authorize_url': 'https://oauth.vk.com/authorize',
        'client_kwargs': {
            'response_type': 'code',
            'v': '5.199',
            'redirect_uri': VK_REDIRECT_URI
        }
    },
    'yandex': {
        'client_id': os.environ.get('YANDEX_CLIENT_ID'),
        'client_secret': os.environ.get('YANDEX_CLIENT_SECRET'),
        'api_base_url': 'https://login.yandex.ru/',
        'access_token_url': 'https://oauth.yandex.ru/token',
        'authorize_url': 'https://oauth.yandex.ru/authorize',
        'client_kwargs': {'scope': 'login:email login:info'}
    },
    'github': {
        'client_id': os.environ.get('GITHUB_CLIENT_ID'),
        'client_secret': os.environ.get('GITHUB_CLIENT_SECRET'),
        'api_base_url': 'https://api.github.com/',
        'access_token_url': 'https://github.com/login/oauth/access_token',
        'authorize_url': 'https://github.com/login/oauth/authorize',
        'client_kwargs': {'scope': 'user:email'}
    }
}

# Регистрируем провайдеры
BASE_URL = os.environ.get('BASE_URL', 'http://localhost:5000')

for provider_name, config in oauth_providers.items():
    if config['client_id'] and config['client_secret']:
        oauth.register(
            name=provider_name,
            client_id=config['client_id'],
            client_secret=config['client_secret'],
            server_metadata_url=config.get('server_metadata_url'),
            api_base_url=config.get('api_base_url'),
            access_token_url=config.get('access_token_url'),
            authorize_url=config.get('authorize_url'),
            client_kwargs=config.get('client_kwargs', {})
        )

# ===================== УТИЛИТЫ БД =====================
def get_db_connection():
    """Простое подключение к БД как в старом коде"""
    conn = sqlite3.connect(app.config['DATABASE_PATH'])
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Инициализация базы данных"""
    os.makedirs("data", exist_ok=True)
    with get_db_connection() as conn:
        # Таблица пользователей
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT,
                email TEXT,
                avatar TEXT,
                is_active BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_login TIMESTAMP,
                auth_provider TEXT,
                provider_id TEXT,
                UNIQUE(auth_provider, provider_id)
            )
        """)
        
        # Таблица социальных аккаунтов
        conn.execute("""
            CREATE TABLE IF NOT EXISTS social_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                provider TEXT NOT NULL,
                provider_id TEXT NOT NULL,
                email TEXT,
                name TEXT,
                avatar TEXT,
                access_token TEXT,
                refresh_token TEXT,
                expires_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
                UNIQUE(provider, provider_id)
            )
        """)
        
        # Таблица карт
        conn.execute("""
            CREATE TABLE IF NOT EXISTS maps (
                id TEXT PRIMARY KEY,
                name TEXT,
                markers TEXT,
                user_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
        """)
        
        # Таблица для кэша геокодирования
        conn.execute("""
            CREATE TABLE IF NOT EXISTS geocode_cache (
                query TEXT PRIMARY KEY,
                results TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_used TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                use_count INTEGER DEFAULT 1
            )
        """)
        
        # Таблица логов для админки
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admin_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                admin_user TEXT NOT NULL,
                action TEXT NOT NULL,
                details TEXT,
                ip_address TEXT
            )
        """)
        
        # Индексы
        conn.execute("CREATE INDEX IF NOT EXISTS idx_geocode_created ON geocode_cache(created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_geocode_used ON geocode_cache(last_used)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_logs_timestamp ON admin_logs(timestamp)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_logs_action ON admin_logs(action)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_users_auth ON users(auth_provider, provider_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_social_accounts_user ON social_accounts(user_id)")
        
        conn.commit()

# ===================== ДЕКОРАТОРЫ =====================
def login_required(f):
    """Декоратор для проверки аутентификации"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Требуется авторизация', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function

# ===================== КОНТЕКСТ ПРОЦЕССОРЫ =====================
@app.context_processor
def inject_user():
    """Добавляет пользователя в контекст шаблонов (как в старом коде)"""
    return {
        "logged_in": "user_id" in session,
        "username": session.get("username")
    }

# ===================== УТИЛИТЫ =====================
def hash_password(password):
    """Хэширование пароля (как в старом коде)"""
    return hashlib.sha256(password.encode()).hexdigest()

def allowed_file(filename):
    """Проверка расширения файла"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

# ===================== ОБРАБОТЧИКИ ОШИБОК =====================
@app.errorhandler(400)
def bad_request(error):
    return render_template('error.html', 
                         code=400, 
                         message="Некорректный запрос"), 400

@app.errorhandler(403)
def forbidden(error):
    return render_template('error.html', 
                         code=403, 
                         message="Доступ запрещен"), 403

@app.errorhandler(404)
def not_found(error):
    return render_template('error.html', 
                         code=404, 
                         message="Страница не найдена"), 404

@app.errorhandler(429)
def ratelimit_handler(error):
    return render_template('error.html',
                         code=429,
                         message="Слишком много запросов. Попробуйте позже."), 429

@app.errorhandler(500)
def internal_error(error):
    logger.error(f"500 error: {error}", exc_info=True)
    return render_template('error.html',
                         code=500,
                         message="Внутренняя ошибка сервера"), 500

# ===================== МАРШРУТЫ =====================
@app.route('/')
def index():
    """Главная страница (как в старом коде)"""
    if "user_id" in session:
        return redirect(url_for("profile"))
    else:
        return redirect(url_for("register"))

# ---------- АУТЕНТИФИКАЦИЯ ----------
@app.route('/register', methods=['GET', 'POST'])
@limiter.limit("10 per hour")
def register():
    """Регистрация (как в старом коде)"""
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        hashed = hash_password(password)

        try:
            with get_db_connection() as conn:
                conn.execute("INSERT INTO users (username, password) VALUES (?, ?)",
                             (username, hashed))
                conn.commit()
            flash("Регистрация успешна! Теперь войдите в систему.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Пользователь с таким именем уже существует", "danger")

    return render_template("register.html")

@app.route('/login', methods=['GET', 'POST'])
@limiter.limit("10 per hour")
def login():
    """Вход (как в старом коде)"""
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        hashed = hash_password(password)

        with get_db_connection() as conn:
            cur = conn.execute("SELECT id, username FROM users WHERE username = ? AND password = ?",
                               (username, hashed))
            user = cur.fetchone()

        if user:
            session["user_id"] = user[0]
            session["username"] = user[1]
            flash('Вход выполнен успешно!', 'success')
            return redirect(url_for("profile"))
        else:
            flash("Неверный логин или пароль", "danger")

    return render_template("login.html")

@app.route('/logout')
def logout():
    """Выход (как в старом коде)"""
    session.pop("user_id", None)
    session.pop("username", None)
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('index'))

# ---------- ПРОФИЛЬ И КАРТЫ ----------
@app.route('/profile')
@login_required
def profile():
    """Профиль пользователя (как в старом коде)"""
    # Получаем параметры пагинации
    page = request.args.get('page', 1, type=int)
    per_page = 10  # Карт на страницу
    
    with get_db_connection() as conn:
        # Общее количество карт (для пагинации)
        total = conn.execute(
            "SELECT COUNT(*) FROM maps WHERE user_id = ?", 
            (session["user_id"],)
        ).fetchone()[0]
        
        # Данные с LIMIT/OFFSET
        cur = conn.execute("""
            SELECT id, name, markers, created_at FROM maps 
            WHERE user_id = ? 
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
        """, (session["user_id"], per_page, (page-1)*per_page))
        rows = cur.fetchall()

    # Обрабатываем карты
    maps = []
    for row in rows:
        try:
            markers = json.loads(row[2]) if row[2] else []
        except:
            markers = []
        
        # Сохраняем только первую метку для превью
        preview_marker = markers[0] if markers else None
        
        # Нормализуем фото для превью (поддержка старого и нового формата)
        if preview_marker:
            if 'photos' in preview_marker and isinstance(preview_marker['photos'], list):
                # Новый формат с галереей
                preview_marker['photos'] = preview_marker['photos']
                preview_marker['photo'] = preview_marker['photos'][0] if preview_marker['photos'] else None
            elif 'photo' in preview_marker:
                # Старый формат - оставляем как есть
                pass
        
        maps.append({
            'id': row[0],
            'name': row[1],
            'preview': preview_marker,  # Только для превью
            'marker_count': len(markers),
            'created_at': row[3]
        })

    # Рассчитываем общее количество страниц
    total_pages = (total + per_page - 1) // per_page if total > 0 else 1
    
    return render_template(
        "profile.html", 
        maps=maps,
        current_page=page,
        total_pages=total_pages,
        total_maps=total,
        username=session["username"]
    )

# ---------- РАБОТА С КАРТАМИ ----------
@app.route("/create-new")
@login_required
def create_new_map():
    """Создание новой карты (как в старом коде)"""
    return render_template("index.html", edit_mode=False, map_id=None, map_data=[])

@app.route("/edit/<map_id>")
@login_required
def edit_map(map_id):
    """Редактирование карты (как в старом коде)"""
    with get_db_connection() as conn:
        cur = conn.execute("SELECT id, name, markers FROM maps WHERE id = ?", (map_id,))
        row = cur.fetchone()
        if not row:
            flash("Карта не найдена", "danger")
            return redirect(url_for("profile"))
        
        db_map_id, name, markers_json = row
        try:
            markers = json.loads(markers_json)
        except:
            markers = []
            
        return render_template("index.html", edit_mode=True, map_id=db_map_id, map_name=name, map_data=markers)

@app.route("/map/<map_id>")
def view_map(map_id):
    """Просмотр карты (как в старом коде)"""
    with get_db_connection() as conn:
        cur = conn.execute("SELECT name, markers FROM maps WHERE id = ?", (map_id,))
        row = cur.fetchone()
        if not row:
            flash("Карта не найдена", "danger")
            return redirect(url_for("index"))
        
        name, markers_json = row
        try:
            markers = json.loads(markers_json)
        except:
            markers = []
            
        is_owner = 'user_id' in session and session['user_id'] == row['user_id'] if 'user_id' in row else False
        
        return render_template("view_map.html", map_id=map_id, name=name, markers=markers, is_owner=is_owner)

@app.route("/create", methods=["POST"])
@login_required
@csrf.exempt
def create_map():
    """Создание новой карты (API) (как в старом коде)"""
    data = request.json
    map_id = str(uuid.uuid4())[:8]
    name = data.get("name", "Моя любовная карта")
    markers = data.get("markers", [])

    with get_db_connection() as conn:
        conn.execute("INSERT INTO maps (id, name, markers, user_id) VALUES (?, ?, ?, ?)",
                     (map_id, name, json.dumps(markers), session["user_id"]))
        conn.commit()
    
    return jsonify({"id": map_id})

@app.route("/update/<map_id>", methods=["POST"])
@login_required
@csrf.exempt
def update_map(map_id):
    """Обновление карты (API) (как в старом коде)"""
    data = request.json
    name = data.get("name", "Моя любовная карта")
    markers = data.get("markers", [])

    with get_db_connection() as conn:
        # Проверяем, принадлежит ли карта пользователю
        cur = conn.execute("SELECT id FROM maps WHERE id = ? AND user_id = ?",
                           (map_id, session["user_id"]))
        if not cur.fetchone():
            return jsonify({"error": "Нет доступа"}), 403

        conn.execute("UPDATE maps SET name = ?, markers = ? WHERE id = ?",
                     (name, json.dumps(markers), map_id))
        conn.commit()
        
    return jsonify({"id": map_id})

@app.route("/delete/<map_id>", methods=["POST"])
@login_required
@csrf.exempt
def delete_map(map_id):
    """Удаление карты (как в старом коде)"""
    with get_db_connection() as conn:
        cur = conn.execute("DELETE FROM maps WHERE id = ? AND user_id = ?",
                           (map_id, session["user_id"]))
        conn.commit()
        
        if cur.rowcount == 0:
            return jsonify({"error": "Карта не найдена или нет доступа"}), 403
    
    return jsonify({"success": True})

@app.route("/delete-all", methods=["POST"])
@login_required
@csrf.exempt
def delete_all_maps():
    """Удаление всех карт пользователя (как в старом коде)"""
    try:
        with get_db_connection() as conn:
            # Сохраняем количество карт для ответа
            cur = conn.execute("SELECT COUNT(*) FROM maps WHERE user_id = ?", (session["user_id"],))
            count_row = cur.fetchone()
            total_count = count_row[0]

            if total_count == 0:
                return jsonify({"message": "У вас нет карт для удаления"}), 200

            # Удаляем все карты пользователя
            conn.execute("DELETE FROM maps WHERE user_id = ?", (session["user_id"],))
            conn.commit()

        return jsonify({
            "success": True,
            "message": f"Успешно удалено {total_count} карт"
        }), 200

    except Exception as e:
        logger.error(f"Ошибка при удалении всех карт: {e}")
        return jsonify({"error": "Ошибка сервера при удалении"}), 500

# ---------- API И ВСПОМОГАТЕЛЬНЫЕ МАРШРУТЫ ----------
@app.route("/api/map/<map_id>")
def api_get_map(map_id):
    """Получить данные карты (API) (как в старом коде)"""
    with get_db_connection() as conn:
        cur = conn.execute(
            "SELECT id, name, markers FROM maps WHERE id = ?", (map_id,)
        )
        row = cur.fetchone()
        if not row:
            return jsonify({"error": "Карта не найдена"}), 404

        map_id, name, markers_json = row
        try:
            markers = json.loads(markers_json)
        except:
            markers = []

        # Преобразуем createdAt в строку, если он есть
        for marker in markers:
            if 'createdAt' in marker and isinstance(marker['createdAt'], str):
                # Уже строка → ничего не делаем
                pass
            elif 'createdAt' in marker:
                # Если вдруг datetime — но у тебя строка в JSON
                marker['createdAt'] = str(marker['createdAt'])

        return jsonify({
            "id": map_id,
            "name": name,
            "markers": markers
        })

@app.route("/upload-photo", methods=["POST"])
@login_required
@csrf.exempt
def upload_photo():
    """Загрузка фото (как в старом коде)"""
    if "photo" not in request.files:
        return jsonify({"success": False, "error": "No file provided"}), 400

    file = request.files["photo"]
    if file.filename == "":
        return jsonify({"success": False, "error": "Empty filename"}), 400

    if not allowed_file(file.filename):
        return jsonify({"success": False, "error": "Invalid file extension"}), 400

    # Проверка размера файла
    file.seek(0, os.SEEK_END)
    size = file.tell()
    if size > app.config['MAX_FILE_SIZE']:
        return jsonify({"success": False, "error": "File too large (max 5MB)"}), 400
    file.seek(0)

    # Проверка MIME-типа
    mime_type = file.content_type
    if mime_type not in ['image/jpeg', 'image/png', 'image/gif', 'image/webp']:
        return jsonify({"success": False, "error": "Invalid MIME type"}), 400

    # Безопасное имя
    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f"photo-{uuid.uuid4().hex[:8]}.{ext}"
    folder = app.config['UPLOAD_FOLDER']
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, filename)

    try:
        file.save(path)
        return jsonify({
            "success": True,
            "url": f"/static/uploads/{filename}"
        })
    except Exception as e:
        logger.error(f"Ошибка сохранения файла: {e}")
        return jsonify({"success": False, "error": "Upload failed"}), 500

@app.route("/geocode")
def geocode():
    """Геокодирование (как в старом коде)"""
    query = request.args.get("q", "").strip()
    if not query:
        return jsonify([])
    
    logger.info(f"Поиск: {query}")
    
    # 1. Проверяем кэш
    cached = get_cached_geocode(query)
    if cached is not None:
        logger.info(f"Из кэша: {query} ({len(cached)} результатов)")
        return jsonify(cached)
    
    # 2. Если нет в кэше, ищем через Nominatim
    try:
        response = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "format": "json",
                "q": query,
                "limit": 5,
                "countrycodes": "ru",
                "accept-language": "ru",
                "addressdetails": 1
            },
            headers={
                "User-Agent": "LoveMapApp/1.0 (matvejnakonecnyj1@gmail.com)",
                "Referer": "http://localhost:5000"
            },
            timeout=10
        )
        
        logger.info(f"Ответ Nominatim: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            logger.info(f"Найдено через Nominatim: {len(data)} результатов")
            
            # 3. Сохраняем в кэш (только если есть результаты)
            if data:
                set_cached_geocode(query, data)
                
                # Периодически чистим старый кэш
                if random.random() < 0.01:
                    cleanup_old_cache()
            
            return jsonify(data)
        elif response.status_code == 403:
            logger.error("Ошибка 403: Неправильный User-Agent")
            return jsonify([])
        else:
            logger.error(f"Ошибка Nominatim: {response.status_code}")
            # Пробуем fallback-поиск без фильтров
            return try_fallback_search(query)
            
    except requests.exceptions.Timeout:
        logger.error(f"Таймаут при поиске: {query}")
        return jsonify([])
    except Exception as e:
        logger.error(f"Ошибка при геокодировании: {e}")
        return jsonify([])

def try_fallback_search(query):
    """Fallback поиск с упрощенными параметрами"""
    try:
        logger.info(f"Пробуем fallback поиск: {query}")
        response = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "format": "json",
                "q": query,
                "limit": 3
            },
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; LoveMapApp/1.0)"
            },
            timeout=5
        )
        
        if response.status_code == 200:
            data = response.json()
            if data:
                # Сохраняем в кэш и для fallback варианта
                set_cached_geocode(query, data)
            return jsonify(data)
        return jsonify([])
    except Exception as e:
        logger.error(f"Ошибка fallback поиска: {e}")
        return jsonify([])

def get_cached_geocode(query):
    """Получить результаты из кэша"""
    with get_db_connection() as conn:
        cur = conn.execute(
            "SELECT results FROM geocode_cache WHERE query = ?",
            (query,)
        )
        row = cur.fetchone()
        if row:
            # Обновляем счетчик использования
            conn.execute(
                """UPDATE geocode_cache 
                   SET last_used = CURRENT_TIMESTAMP, 
                       use_count = use_count + 1 
                   WHERE query = ?""",
                (query,)
            )
            conn.commit()
            try:
                return json.loads(row[0])
            except json.JSONDecodeError:
                return None
    return None

def set_cached_geocode(query, results):
    """Сохранить результаты в кэш"""
    with get_db_connection() as conn:
        try:
            conn.execute("""
                INSERT INTO geocode_cache (query, results, created_at, last_used, use_count)
                VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 1)
                ON CONFLICT(query) DO UPDATE SET
                    results = excluded.results,
                    last_used = CURRENT_TIMESTAMP,
                    use_count = use_count + 1
            """, (query, json.dumps(results)))
            conn.commit()
        except Exception as e:
            logger.error(f"Ошибка сохранения в кэш: {e}")
            init_db()

def cleanup_old_cache(days=30):
    """Очистить старые записи кэша"""
    with get_db_connection() as conn:
        conn.execute(
            """DELETE FROM geocode_cache 
               WHERE created_at < datetime('now', ?)""",
            (f'-{days} days',)
        )
        conn.commit()
        deleted = conn.total_changes
        if deleted > 0:
            logger.info(f"Очищено {deleted} старых записей кэша")

@app.route("/export/<map_id>")
def export_map(map_id):
    """Экспорт карты (как в старом коде)"""
    with get_db_connection() as conn:
        cur = conn.execute("SELECT name, markers FROM maps WHERE id = ?", (map_id,))
        row = cur.fetchone()
        if not row:
            flash("Карта не найдена", "danger")
            return redirect(url_for("index"))
        
        name, markers_json = row
        try:
            markers = json.loads(markers_json)
        except:
            markers = []

    map_url = f"{request.host_url}map/{map_id}"

    # Генерируем QR и сохраняем как файл
    qr = qrcode.QRCode(version=1, box_size=10, border=4)
    qr.add_data(map_url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="#333333", back_color="white")

    # Путь: static/qr/abc12345.png
    qr_folder = "static/qr"
    os.makedirs(qr_folder, exist_ok=True)
    qr_path = os.path.join(qr_folder, f"{map_id}.png")
    qr_img.save(qr_path)

    return render_template(
        "export.html",
        name=name,
        markers=markers,
        map_id=map_id
    )

# ===================== СОЗДАНИЕ ШАБЛОНА ERROR.HTML =====================
def create_error_template():
    """Создаем шаблон для ошибок, если его нет"""
    error_template = os.path.join(app.template_folder, 'error.html')
    if not os.path.exists(error_template):
        error_html = """<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Ошибка {{ code }} - LoveMap</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { 
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            padding: 20px;
        }
        .error-container {
            background: rgba(255, 255, 255, 0.1);
            backdrop-filter: blur(10px);
            border-radius: 20px;
            padding: 40px;
            max-width: 600px;
            width: 100%;
            text-align: center;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
        }
        .error-code {
            font-size: 120px;
            font-weight: 800;
            line-height: 1;
            margin-bottom: 20px;
            color: #fff;
            text-shadow: 0 5px 15px rgba(0, 0, 0, 0.2);
        }
        .error-message {
            font-size: 24px;
            margin-bottom: 30px;
            color: rgba(255, 255, 255, 0.9);
        }
        .error-description {
            font-size: 16px;
            margin-bottom: 40px;
            color: rgba(255, 255, 255, 0.7);
            line-height: 1.6;
        }
        .home-button {
            display: inline-block;
            background: white;
            color: #667eea;
            padding: 15px 40px;
            border-radius: 50px;
            text-decoration: none;
            font-weight: 600;
            font-size: 16px;
            transition: all 0.3s ease;
            border: none;
            cursor: pointer;
        }
        .home-button:hover {
            transform: translateY(-3px);
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.2);
        }
        .logo {
            font-size: 32px;
            font-weight: 700;
            margin-bottom: 30px;
            color: white;
        }
        @media (max-width: 480px) {
            .error-container { padding: 30px 20px; }
            .error-code { font-size: 80px; }
            .error-message { font-size: 20px; }
        }
    </style>
</head>
<body>
    <div class="error-container">
        <div class="logo">💖 LoveMap</div>
        <div class="error-code">{{ code }}</div>
        <div class="error-message">{{ message }}</div>
        <div class="error-description">
            {% if code == 400 %}
                Возможно, вы отправили некорректные данные. Проверьте форму и попробуйте снова.
            {% elif code == 403 %}
                У вас недостаточно прав для доступа к этой странице.
            {% elif code == 404 %}
                Страница, которую вы ищете, не существует или была перемещена.
            {% elif code == 429 %}
                Вы сделали слишком много запросов. Пожалуйста, подождите немного.
            {% elif code == 500 %}
                Произошла внутренняя ошибка сервера. Мы уже работаем над её устранением.
            {% endif %}
        </div>
        <a href="/" class="home-button">На главную</a>
    </div>
</body>
</html>"""
        
        os.makedirs(app.template_folder, exist_ok=True)
        with open(error_template, 'w', encoding='utf-8') as f:
            f.write(error_html)


# ===================== АДМИН ФУНКЦИОНАЛЬНОСТЬ =====================

# Конфигурация админки
ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME', 'admin')
ADMIN_PASSWORD_HASH = os.environ.get('ADMIN_PASSWORD_HASH', 
    hashlib.sha256('admin123'.encode()).hexdigest())  # По умолчанию admin123

def is_admin():
    """Проверяет, является ли пользователь администратором"""
    return session.get('is_admin', False)

def admin_required(f):
    """Декоратор для защиты админских маршрутов"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not is_admin():
            flash('Требуются права администратора', 'danger')
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

# ---------- АДМИН АУТЕНТИФИКАЦИЯ ----------
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    """Вход в админку"""
    if is_admin():
        return redirect(url_for('admin_dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        password_hash = hash_password(password)
        
        if username == ADMIN_USERNAME and password_hash == ADMIN_PASSWORD_HASH:
            session['is_admin'] = True
            session['admin_username'] = username
            flash('Вход в админ-панель выполнен', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Неверные учетные данные', 'danger')
    
    return render_template('admin/login.html')

@app.route('/admin/logout')
def admin_logout():
    """Выход из админки"""
    session.pop('is_admin', None)
    session.pop('admin_username', None)
    flash('Выход из админ-панели выполнен', 'info')
    return redirect(url_for('admin_login'))

# ---------- АДМИН МАРШРУТЫ ----------
@app.route('/admin')
@admin_required
def admin_dashboard():
    """Админская панель - дашборд"""
    with get_db_connection() as conn:
        # Общая статистика
        stats = conn.execute("""
            SELECT 
                COUNT(DISTINCT u.id) as total_users,
                COUNT(DISTINCT m.id) as total_maps,
                COUNT(DISTINCT CASE WHEN u.created_at > date('now', '-7 days') THEN u.id END) as new_users_7d,
                COUNT(DISTINCT CASE WHEN m.created_at > date('now', '-7 days') THEN m.id END) as new_maps_7d,
                COUNT(DISTINCT CASE WHEN u.last_login > date('now', '-1 day') THEN u.id END) as active_users_24h
            FROM users u
            LEFT JOIN maps m ON u.id = m.user_id
        """).fetchone()
        
        # Последние действия
        recent_actions = conn.execute("""
            SELECT 
                'user_registered' as type,
                username,
                created_at as timestamp,
                'Новый пользователь' as description
            FROM users
            WHERE created_at > datetime('now', '-7 days')
            UNION ALL
            SELECT 
                'map_created' as type,
                (SELECT username FROM users WHERE id = maps.user_id) as username,
                created_at as timestamp,
                'Создана карта: ' || name as description
            FROM maps
            WHERE created_at > datetime('now', '-7 days')
            ORDER BY timestamp DESC
            LIMIT 20
        """).fetchall()
        
        # Проблемные данные (упрощенная версия без таблицы logs)
        problem_data = conn.execute("""
            SELECT 
                'users_no_maps' as type,
                COUNT(*) as count,
                'Пользователи без карт' as description
            FROM users u
            LEFT JOIN maps m ON u.id = m.user_id
            WHERE m.id IS NULL
            UNION ALL
            SELECT 
                'maps_no_markers' as type,
                COUNT(*) as count,
                'Карты без меток' as description
            FROM maps
            WHERE markers = '[]' OR markers IS NULL OR markers = ''
            UNION ALL
            SELECT 
                'inactive_users' as type,
                COUNT(*) as count,
                'Неактивные пользователи (7 дней)' as description
            FROM users
            WHERE last_login < datetime('now', '-7 days') OR last_login IS NULL
        """).fetchall()
    
    return render_template('admin/dashboard.html',
                         stats=dict(stats),
                         recent_actions=recent_actions,
                         problem_data=problem_data)

@app.route('/admin/users')
@admin_required
def admin_users():
    """Управление пользователями"""
    page = request.args.get('page', 1, type=int)
    per_page = 20
    search = request.args.get('search', '')
    
    with get_db_connection() as conn:
        query = "SELECT * FROM users WHERE 1=1"
        params = []
        
        if search:
            query += " AND (username LIKE ? OR email LIKE ?)"
            params.extend([f'%{search}%', f'%{search}%'])
        
        # Общее количество
        count_query = f"SELECT COUNT(*) FROM ({query})"
        total = conn.execute(count_query, params).fetchone()[0]
        
        # Пагинация
        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([per_page, (page-1)*per_page])
        
        users = conn.execute(query, params).fetchall()
        
        # Статистика по пользователям
        user_stats = conn.execute("""
            SELECT 
                u.id,
                u.username,
                COUNT(m.id) as map_count,
                MAX(m.created_at) as last_map_date,
                u.created_at as reg_date
            FROM users u
            LEFT JOIN maps m ON u.id = m.user_id
            GROUP BY u.id
            ORDER BY u.created_at DESC
        """).fetchall()
    
    total_pages = (total + per_page - 1) // per_page if total > 0 else 1
    
    return render_template('admin/users.html',
                         users=users,
                         user_stats=user_stats,
                         current_page=page,
                         total_pages=total_pages,
                         total_users=total,
                         search=search)

@app.route('/admin/maps')
@admin_required
def admin_maps():
    """Управление картами"""
    page = request.args.get('page', 1, type=int)
    per_page = 20
    search = request.args.get('search', '')
    
    with get_db_connection() as conn:
        query = """
            SELECT m.*, u.username 
            FROM maps m 
            LEFT JOIN users u ON m.user_id = u.id 
            WHERE 1=1
        """
        params = []
        
        if search:
            query += " AND (m.name LIKE ? OR u.username LIKE ?)"
            params.extend([f'%{search}%', f'%{search}%'])
        
        # Общее количество
        count_query = f"SELECT COUNT(*) FROM ({query})"
        total = conn.execute(count_query, params).fetchone()[0]
        
        # Пагинация
        query += " ORDER BY m.created_at DESC LIMIT ? OFFSET ?"
        params.extend([per_page, (page-1)*per_page])
        
        maps = conn.execute(query, params).fetchall()
        
        # Статистика по картам
        map_stats = conn.execute("""
            SELECT 
                COUNT(*) as total_maps,
                COUNT(DISTINCT user_id) as users_with_maps,
                AVG(LENGTH(markers) - LENGTH(REPLACE(markers, '"lat"', ''))) / 5 as avg_markers_per_map,
                COUNT(CASE WHEN markers = '[]' OR markers IS NULL OR markers = '' THEN 1 END) as empty_maps
            FROM maps
        """).fetchone()
    
    total_pages = (total + per_page - 1) // per_page if total > 0 else 1
    
    return render_template('admin/maps.html',
                         maps=maps,
                         map_stats=dict(map_stats),
                         current_page=page,
                         total_pages=total_pages,
                         total_maps=total,
                         search=search)

@app.route('/admin/logs')
@admin_required
def admin_logs():
    """Просмотр логов из файла"""
    page = request.args.get('page', 1, type=int)
    per_page = 50
    level = request.args.get('level', '')
    
    log_file = 'logs/app.log'
    logs = []
    
    if os.path.exists(log_file):
        try:
            # Пробуем разные кодировки для русских текстов
            with open(log_file, 'r', encoding='utf-8') as f:
                all_logs = f.readlines()
        except UnicodeDecodeError:
            # Если utf-8 не работает, пробуем windows-1251
            try:
                with open(log_file, 'r', encoding='windows-1251') as f:
                    all_logs = f.readlines()
            except:
                # Если ничего не работает, возвращаем ошибку
                all_logs = ["Ошибка чтения файла логов (проверьте кодировку)"]
        
        # Фильтрация по уровню
        if level:
            all_logs = [log for log in all_logs if f' - {level} - ' in log]
        
        # Пагинация
        total = len(all_logs)
        start = (page - 1) * per_page
        end = start + per_page
        logs = all_logs[start:end]
    else:
        total = 0
    
    total_pages = (total + per_page - 1) // per_page if total > 0 else 1
    
    return render_template('admin/logs.html',
                         logs=logs,
                         current_page=page,
                         total_pages=total_pages,
                         total_logs=total,
                         level=level)

# ---------- АДМИН ДЕЙСТВИЯ ----------
@app.route('/admin/user/<int:user_id>/toggle', methods=['POST'])
@admin_required
def admin_toggle_user(user_id):
    """Активировать/деактивировать пользователя"""
    action = request.form.get('action')
    
    with get_db_connection() as conn:
        if action == 'delete':
            # Удаляем пользователя и его карты
            conn.execute("DELETE FROM maps WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            flash('Пользователь удален', 'success')
        elif action == 'ban':
            # Помечаем как неактивного
            conn.execute("UPDATE users SET is_active = 0 WHERE id = ?", (user_id,))
            flash('Пользователь заблокирован', 'success')
        elif action == 'activate':
            conn.execute("UPDATE users SET is_active = 1 WHERE id = ?", (user_id,))
            flash('Пользователь активирован', 'success')
    
    return redirect(url_for('admin_users'))

@app.route('/admin/map/<map_id>/delete', methods=['POST'])
@admin_required
def admin_delete_map(map_id):
    """Удалить карту"""
    with get_db_connection() as conn:
        conn.execute("DELETE FROM maps WHERE id = ?", (map_id,))
        flash('Карта удалена', 'success')
    
    return redirect(url_for('admin_maps'))

@app.route('/admin/system/cleanup', methods=['POST'])
@admin_required
def admin_system_cleanup():
    """Очистка системы"""
    action = request.form.get('action')
    
    with get_db_connection() as conn:
        if action == 'cache':
            # Очистка кэша геокодирования старше 30 дней
            conn.execute("DELETE FROM geocode_cache WHERE created_at < datetime('now', '-30 days')")
            deleted = conn.total_changes
            flash(f'Очищено {deleted} записей кэша', 'success')
            
        elif action == 'orphaned_photos':
            # Находим и удаляем неиспользуемые фото
            flash('Функция в разработке', 'info')
            
        elif action == 'old_logs':
            try:
                # Копируем логи вместо переименования
                log_file = 'logs/app.log'
                if os.path.exists(log_file):
                    import shutil
                    import datetime
                    
                    # Создаем имя для архива
                    archive_name = f'logs/app-{datetime.datetime.now().strftime("%Y%m%d-%H%M%S")}.log'
                    
                    # Копируем файл
                    shutil.copy2(log_file, archive_name)
                    
                    # Очищаем оригинальный файл
                    with open(log_file, 'w', encoding='utf-8') as f:
                        f.write(f'Логи очищены {datetime.datetime.now()}\n')
                    
                    flash(f'Логи архивированы в {archive_name}', 'success')
                else:
                    flash('Файл логов не найден', 'warning')
            except Exception as e:
                flash(f'Ошибка архивации логов: {str(e)}', 'danger')
    
    return redirect(url_for('admin_dashboard'))

# ---------- API ДЛЯ АДМИНКИ ----------
@app.route('/admin/api/stats')
@admin_required
def admin_api_stats():
    """API для получения статистики в реальном времени"""
    try:
        with get_db_connection() as conn:
            # Простая статистика (без сложных запросов)
            daily_stats = conn.execute("""
                SELECT 
                    'today' as period,
                    COUNT(*) as new_users_today
                FROM users
                WHERE date(created_at) = date('now')
                UNION ALL
                SELECT 
                    'yesterday' as period,
                    COUNT(*) as new_users_yesterday
                FROM users
                WHERE date(created_at) = date('now', '-1 day')
            """).fetchall()
            
            # Общая статистика
            total_stats = conn.execute("""
                SELECT 
                    COUNT(*) as total_users,
                    (SELECT COUNT(*) FROM maps) as total_maps,
                    (SELECT COUNT(*) FROM users WHERE date(created_at) = date('now')) as new_users_today
                FROM users
            """).fetchone()
        
        return jsonify({
            'daily_stats': [dict(row) for row in daily_stats],
            'total_stats': dict(total_stats),
            'status': 'success'
        })
    except Exception as e:
        logger.error(f"Ошибка API статистики: {e}")
        return jsonify({
            'status': 'error',
            'message': str(e)
        }), 500

# Обновим init_db() для добавления поля is_active в users
# Добавьте в функцию init_db():
# conn.execute("ALTER TABLE users ADD COLUMN is_active BOOLEAN DEFAULT 1")


def get_map_stats():
    """Получение статистики по картам"""
    with get_db_connection() as conn:
        stats = conn.execute("""
            SELECT 
                COUNT(*) as total_maps,
                COUNT(DISTINCT user_id) as users_with_maps,
                COUNT(CASE WHEN markers = '[]' OR markers IS NULL OR markers = '' THEN 1 END) as empty_maps
            FROM maps
        """).fetchone()
        
        # Рассчитываем среднее количество меток
        maps_with_markers = conn.execute("""
            SELECT markers FROM maps 
            WHERE markers != '[]' AND markers IS NOT NULL AND markers != ''
        """).fetchall()
        
        total_markers = 0
        for map_row in maps_with_markers:
            try:
                markers = json.loads(map_row[0])
                total_markers += len(markers)
            except:
                pass
        
        avg_markers = total_markers / len(maps_with_markers) if maps_with_markers else 0
        
        return {
            'total_maps': stats['total_maps'],
            'users_with_maps': stats['users_with_maps'],
            'empty_maps': stats['empty_maps'],
            'avg_markers_per_map': avg_markers
        }

# Добавьте массовое действие для очистки пустых карт
@app.route('/admin/cleanup/empty-maps', methods=['POST'])
@admin_required
def cleanup_empty_maps():
    """Удаление пустых карт"""
    with get_db_connection() as conn:
        # Находим пустые карты
        empty_maps = conn.execute("""
            SELECT id FROM maps 
            WHERE markers = '[]' OR markers IS NULL OR markers = ''
        """).fetchall()
        
        # Удаляем их
        conn.execute("""
            DELETE FROM maps 
            WHERE markers = '[]' OR markers IS NULL OR markers = ''
        """)
        
        deleted_count = len(empty_maps)
        flash(f'Удалено {deleted_count} пустых карт', 'success')
    
    return redirect(url_for('admin_maps'))

# Добавьте фильтр для шаблонов
@app.template_filter('from_json')
def from_json_filter(value):
    """Фильтр для преобразования JSON строки в объект"""
    try:
        return json.loads(value) if value else []
    except:
        return []
    
# ===================== НАСТРОЙКИ РЕЗЕРВНОГО КОПИРОВАНИЯ =====================
BACKUP_CONFIG = {
    'backup_dir': 'backups',
    'max_backups': 30,  # Максимальное количество хранимых бэкапов
    'auto_backup_days': 7,  # Автоматическое создание бэкапа раз в N дней
    'backup_time': '03:00',  # Время автоматического бэкапа (ночью)
    'compression': True,  # Сжатие бэкапов
    'include_logs': True,  # Включать ли логи в бэкап
    'include_uploads': False  # Включать ли загруженные фото
}

def init_backup_system():
    """Инициализация системы бэкапов"""
    os.makedirs(BACKUP_CONFIG['backup_dir'], exist_ok=True)
    os.makedirs(os.path.join(BACKUP_CONFIG['backup_dir'], 'manual'), exist_ok=True)
    os.makedirs(os.path.join(BACKUP_CONFIG['backup_dir'], 'auto'), exist_ok=True)

def log_admin_action(action, details=''):
    """Логирование действий администратора"""
    try:
        ip_address = request.remote_addr if request else 'unknown'
        admin = session.get('admin_username', 'unknown')
        
        with get_db_connection() as conn:
            conn.execute("""
                INSERT INTO admin_logs (admin_user, action, details, ip_address)
                VALUES (?, ?, ?, ?)
            """, (admin, action, details, ip_address))
            conn.commit()
        
        # Также записываем в файл логов
        logger.info(f"Admin action: {admin} - {action} - {details}")
        
    except Exception as e:
        logger.error(f"Ошибка логирования действия админа: {e}")

@app.template_filter('filesizeformat')
def filesizeformat_filter(value):
    """Форматирование размера файла"""
    if value is None:
        return "0 B"
    
    for unit in ['B', 'KB', 'MB', 'GB']:
        if value < 1024.0:
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} TB"

# ===================== ФУНКЦИИ БЭКАПА =====================

def create_backup(backup_type='manual', description=''):
    """
    Создание резервной копии БД
    backup_type: 'manual' или 'auto'
    description: описание бэкапа
    """
    try:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_dir = os.path.join(BACKUP_CONFIG['backup_dir'], backup_type)
        
        # Основная БД
        db_file = 'data/maps.db'
        backup_name = f'maps_{timestamp}.db'
        backup_path = os.path.join(backup_dir, backup_name)
        
        # Копируем БД
        shutil.copy2(db_file, backup_path)
        
        # Сжатие если включено
        if BACKUP_CONFIG['compression']:
            with open(backup_path, 'rb') as f_in:
                with gzip.open(backup_path + '.gz', 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
            os.remove(backup_path)
            backup_path += '.gz'
            backup_name += '.gz'
        
        # Метаданные бэкапа
        metadata = {
            'timestamp': timestamp,
            'datetime': datetime.now().isoformat(),
            'type': backup_type,
            'description': description,
            'size': os.path.getsize(backup_path),
            'compressed': BACKUP_CONFIG['compression'],
            'db_schema': get_db_schema(),
            'stats': get_db_stats()
        }
        
        # Сохраняем метаданные
        meta_file = backup_path.replace('.db', '.json').replace('.gz', '')
        with open(meta_file, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, indent=2, ensure_ascii=False)
        
        # Включаем логи если нужно
        if BACKUP_CONFIG['include_logs'] and os.path.exists('logs/app.log'):
            log_backup = os.path.join(backup_dir, f'logs_{timestamp}.log.gz')
            with open('logs/app.log', 'rb') as f_in:
                with gzip.open(log_backup, 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
        
        # Очистка старых бэкапов
        cleanup_old_backups()
        
        return {
            'success': True,
            'backup_path': backup_path,
            'backup_name': backup_name,
            'size': metadata['size'],
            'timestamp': timestamp
        }
        
    except Exception as e:
        logger.error(f"Ошибка создания бэкапа: {e}")
        return {'success': False, 'error': str(e)}

def get_db_schema():
    """Получение схемы БД для метаданных"""
    schema = {}
    with get_db_connection() as conn:
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        for table in tables:
            table_name = table[0]
            columns = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
            schema[table_name] = [col[1] for col in columns]  # Имена колонок
    return schema

def get_db_stats():
    """Получение статистики БД"""
    with get_db_connection() as conn:
        stats = {
            'users': conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            'maps': conn.execute("SELECT COUNT(*) FROM maps").fetchone()[0],
            'geocode_cache': conn.execute("SELECT COUNT(*) FROM geocode_cache").fetchone()[0]
        }
    return stats

def list_backups(backup_type=None):
    """Список всех бэкапов"""
    backups = []
    
    if backup_type:
        dirs = [os.path.join(BACKUP_CONFIG['backup_dir'], backup_type)]
    else:
        dirs = [
            os.path.join(BACKUP_CONFIG['backup_dir'], 'manual'),
            os.path.join(BACKUP_CONFIG['backup_dir'], 'auto')
        ]
    
    for backup_dir in dirs:
        if not os.path.exists(backup_dir):
            continue
            
        for file in os.listdir(backup_dir):
            if file.endswith('.db') or file.endswith('.db.gz'):
                backup_path = os.path.join(backup_dir, file)
                meta_file = backup_path.replace('.db', '.json').replace('.gz', '')
                
                backup_info = {
                    'name': file,
                    'path': backup_path,
                    'dir': backup_dir.split('/')[-1],
                    'size': os.path.getsize(backup_path),
                    'created': datetime.fromtimestamp(os.path.getctime(backup_path))
                }
                
                # Загружаем метаданные если есть
                if os.path.exists(meta_file):
                    try:
                        with open(meta_file, 'r', encoding='utf-8') as f:
                            metadata = json.load(f)
                            backup_info.update(metadata)
                    except:
                        pass
                
                backups.append(backup_info)
    
    # Сортируем по дате (новые сверху)
    backups.sort(key=lambda x: x['created'], reverse=True)
    return backups

def restore_backup(backup_path):
    """
    Восстановление БД из бэкапа
    """
    try:
        # Проверяем существование бэкапа
        if not os.path.exists(backup_path):
            return {'success': False, 'error': 'Файл бэкапа не найден'}
        
        # Создаем резервную копию текущей БД перед восстановлением
        emergency_backup = create_backup('manual', 'Предвосстановительный бэкап')
        
        # Распаковываем если нужно
        temp_backup = backup_path
        if backup_path.endswith('.gz'):
            temp_backup = backup_path.replace('.gz', '')
            with gzip.open(backup_path, 'rb') as f_in:
                with open(temp_backup, 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
        
        # Проверяем валидность SQLite файла
        try:
            test_conn = sqlite3.connect(temp_backup)
            test_conn.execute("SELECT 1")
            test_conn.close()
        except:
            if backup_path.endswith('.gz'):
                os.remove(temp_backup)
            return {'success': False, 'error': 'Некорректный файл БД'}
        
        # Останавливаем текущие соединения
        # Закрываем все соединения с текущей БД
        
        # Копируем бэкап поверх текущей БД
        shutil.copy2(temp_backup, 'data/maps.db')
        
        # Очищаем временные файлы
        if backup_path.endswith('.gz'):
            os.remove(temp_backup)
        
        # Обновляем метаданные восстановления
        restore_meta = {
            'restored_at': datetime.now().isoformat(),
            'from_backup': backup_path,
            'emergency_backup': emergency_backup.get('backup_name', '')
        }
        
        meta_file = os.path.join(BACKUP_CONFIG['backup_dir'], 'last_restore.json')
        with open(meta_file, 'w', encoding='utf-8') as f:
            json.dump(restore_meta, f, indent=2, ensure_ascii=False)
        
        return {
            'success': True,
            'message': 'БД успешно восстановлена',
            'emergency_backup': emergency_backup.get('backup_name')
        }
        
    except Exception as e:
        logger.error(f"Ошибка восстановления бэкапа: {e}")
        return {'success': False, 'error': str(e)}

def cleanup_old_backups():
    """Очистка старых бэкапов"""
    all_backups = list_backups()
    
    # Группируем по типу
    manual_backups = [b for b in all_backups if b['dir'] == 'manual']
    auto_backups = [b for b in all_backups if b['dir'] == 'auto']
    
    # Удаляем лишние ручные бэкапы
    if len(manual_backups) > BACKUP_CONFIG['max_backups']:
        for backup in manual_backups[BACKUP_CONFIG['max_backups']:]:
            try:
                os.remove(backup['path'])
                meta_file = backup['path'].replace('.db', '.json').replace('.gz', '')
                if os.path.exists(meta_file):
                    os.remove(meta_file)
            except:
                pass
    
    # Удаляем лишние автоматические бэкапы
    if len(auto_backups) > BACKUP_CONFIG['max_backups']:
        for backup in auto_backups[BACKUP_CONFIG['max_backups']:]:
            try:
                os.remove(backup['path'])
                meta_file = backup['path'].replace('.db', '.json').replace('.gz', '')
                if os.path.exists(meta_file):
                    os.remove(meta_file)
            except:
                pass

def get_backup_stats():
    """Статистика по бэкапам"""
    backups = list_backups()
    total_size = sum(b['size'] for b in backups)
    
    return {
        'total_backups': len(backups),
        'total_size': total_size,
        'manual_count': len([b for b in backups if b['dir'] == 'manual']),
        'auto_count': len([b for b in backups if b['dir'] == 'auto']),
        'oldest_backup': min([b['created'] for b in backups]) if backups else None,
        'newest_backup': max([b['created'] for b in backups]) if backups else None
    }


# ===================== МАРШРУТЫ ДЛЯ БЭКАПОВ =====================

@app.route('/admin/backup')
@admin_required
def admin_backup():
    """Страница управления бэкапами"""
    backups = list_backups()
    stats = get_backup_stats()
    db_stats = get_db_stats()
    
    return render_template('admin/backup.html',
                         backups=backups,
                         backup_stats=stats,
                         db_stats=db_stats,
                         backup_config=BACKUP_CONFIG)

@app.route('/admin/backup/create', methods=['POST'])
@admin_required
def admin_create_backup():
    """Создание ручного бэкапа"""
    description = request.form.get('description', 'Ручной бэкап')
    
    result = create_backup('manual', description)
    
    if result['success']:
        flash(f'Бэкап создан: {result["backup_name"]}', 'success')
        # Логируем действие
        log_admin_action('backup_created', 
                        f'{result["backup_name"]} ({result["size"]} bytes)')
    else:
        flash(f'Ошибка создания бэкапа: {result["error"]}', 'danger')
    
    return redirect(url_for('admin_backup'))

@app.route('/admin/backup/restore', methods=['POST'])
@admin_required
def admin_restore_backup():
    """Восстановление из бэкапа"""
    backup_path = request.form.get('backup_path')
    
    if not backup_path:
        flash('Не указан путь к бэкапу', 'danger')
        return redirect(url_for('admin_backup'))
    
    # Подтверждение
    confirm = request.form.get('confirm', '').lower()
    if confirm != 'восстановить':
        flash('Подтверждение неверно. Введите "восстановить" для подтверждения.', 'danger')
        return redirect(url_for('admin_backup'))
    
    result = restore_backup(backup_path)
    
    if result['success']:
        flash(f'БД восстановлена из бэкапа. Создан аварийный бэкап: {result["emergency_backup"]}', 'success')
        # Логируем действие
        log_admin_action('backup_restored', backup_path)
    else:
        flash(f'Ошибка восстановления: {result["error"]}', 'danger')
    
    return redirect(url_for('admin_backup'))

@app.route('/admin/backup/delete', methods=['POST'])
@admin_required
def admin_delete_backup():
    """Удаление бэкапа"""
    backup_path = request.form.get('backup_path')
    
    if not backup_path or not os.path.exists(backup_path):
        flash('Файл бэкапа не найден', 'danger')
        return redirect(url_for('admin_backup'))
    
    try:
        os.remove(backup_path)
        
        # Удаляем метаданные если есть
        meta_file = backup_path.replace('.db', '.json').replace('.gz', '')
        if os.path.exists(meta_file):
            os.remove(meta_file)
        
        flash('Бэкап удален', 'success')
        log_admin_action('backup_deleted', backup_path)
    except Exception as e:
        flash(f'Ошибка удаления: {str(e)}', 'danger')
    
    return redirect(url_for('admin_backup'))

@app.route('/admin/backup/download/<path:filename>')
@admin_required
def admin_download_backup(filename):
    """Скачивание бэкапа"""
    backup_path = os.path.join(BACKUP_CONFIG['backup_dir'], filename)
    
    if not os.path.exists(backup_path):
        flash('Файл не найден', 'danger')
        return redirect(url_for('admin_backup'))
    
    return send_file(backup_path, as_attachment=True)

@app.route('/admin/backup/config', methods=['POST'])
@admin_required
def admin_update_backup_config():
    """Обновление конфигурации бэкапов"""
    try:
        BACKUP_CONFIG['max_backups'] = int(request.form.get('max_backups', 30))
        BACKUP_CONFIG['compression'] = 'compression' in request.form
        BACKUP_CONFIG['include_logs'] = 'include_logs' in request.form
        
        flash('Настройки бэкапов обновлены', 'success')
        log_admin_action('backup_config_updated', str(BACKUP_CONFIG))
    except Exception as e:
        flash(f'Ошибка обновления настроек: {str(e)}', 'danger')
    
    return redirect(url_for('admin_backup'))

# ===================== OAuth УТИЛИТЫ =====================

def generate_username(email, provider):
    """Генерация уникального имени пользователя из email"""
    if email:
        base_username = email.split('@')[0]
    else:
        base_username = f"{provider}_user"
    
    # Проверяем уникальность
    with get_db_connection() as conn:
        counter = 1
        username = base_username
        while True:
            cur = conn.execute("SELECT id FROM users WHERE username = ?", (username,))
            if not cur.fetchone():
                break
            username = f"{base_username}_{counter}"
            counter += 1
    
    return username

def find_or_create_user_from_oauth(provider, provider_user, access_token=None):
    """
    Найти или создать пользователя из OAuth данных
    """
    provider_id = str(provider_user.get('id') or provider_user.get('sub') or 
                     provider_user.get('user_id'))
    email = provider_user.get('email')
    name = provider_user.get('name') or provider_user.get('display_name') or email
    
    with get_db_connection() as conn:
        # Пытаемся найти существующего пользователя
        # 1. По provider + provider_id
        cur = conn.execute("""
            SELECT u.* FROM users u 
            WHERE u.auth_provider = ? AND u.provider_id = ?
        """, (provider, provider_id))
        user = cur.fetchone()
        
        if user:
            # Обновляем последний логин
            conn.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?", 
                        (user['id'],))
            conn.commit()
            return dict(user)
        
        # 2. По email (если есть)
        if email:
            cur = conn.execute("SELECT * FROM users WHERE email = ?", (email,))
            user = cur.fetchone()
            if user:
                # Связываем соц аккаунт с существующим пользователем
                conn.execute("""
                    INSERT INTO social_accounts 
                    (user_id, provider, provider_id, email, name, avatar, access_token)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (user['id'], provider, provider_id, email, name, 
                     provider_user.get('picture'), access_token))
                
                # Обновляем пользователя
                conn.execute("""
                    UPDATE users SET 
                        auth_provider = ?, 
                        provider_id = ?,
                        last_login = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (provider, provider_id, user['id']))
                conn.commit()
                return dict(user)
        
        # 3. Создаем нового пользователя
        username = generate_username(email, provider)
        avatar = provider_user.get('picture') or provider_user.get('avatar')
        
        # Вставляем пользователя
        conn.execute("""
            INSERT INTO users 
            (username, email, avatar, auth_provider, provider_id, last_login)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (username, email, avatar, provider, provider_id))
        
        # Получаем ID вставленного пользователя
        cur = conn.execute("SELECT last_insert_rowid()")
        user_id = cur.fetchone()[0]
        
        # Сохраняем в social_accounts
        conn.execute("""
            INSERT INTO social_accounts 
            (user_id, provider, provider_id, email, name, avatar, access_token)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user_id, provider, provider_id, email, name, avatar, access_token))
        
        conn.commit()
        
        # Получаем созданного пользователя
        cur = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        user = cur.fetchone()
        return dict(user) if user else None

def validate_oauth_state(state):
    """Валидация state параметра для защиты от CSRF"""
    if 'oauth_state' not in session:
        return False
    return session['oauth_state'] == state


# ===================== OAuth МАРШРУТЫ =====================

@app.route('/auth/<provider>/login')
def oauth_login(provider):
    """Начало OAuth аутентификации"""
    if provider not in oauth_providers:
        flash('Неподдерживаемый провайдер', 'danger')
        return redirect(url_for('login'))
    
    # Генерируем state для защиты от CSRF
    state = secrets.token_urlsafe(16)
    session['oauth_state'] = state
    session['oauth_provider'] = provider
    
    # Сохраняем редирект URL если есть
    redirect_to = request.args.get('next', url_for('profile'))
    session['oauth_redirect'] = redirect_to
    
    # Для каждого провайдера свой redirect_uri
    if provider == 'google':
        callback_url = url_for('oauth_callback', provider='google', _external=True)
        return oauth.google.authorize_redirect(callback_url, state=state)
    
    elif provider == 'vk':
        # Используем точно такой же redirect_uri как в настройках VK
        redirect_uri = VK_REDIRECT_URI
        
        params = {
            'client_id': oauth_providers['vk']['client_id'],
            'redirect_uri': redirect_uri,  # Используем ту же переменную
            'response_type': 'code',
            'scope': '',  # Пустой scope для теста
            'state': state,
            'display': 'page',
            'v': '5.199'
        }
        
        url = f"{oauth_providers['vk']['authorize_url']}?{urlencode(params)}"
        
        # Логируем URL для отладки
        logger.info(f"VK Auth URL: {url}")
        logger.info(f"VK Redirect URI: {redirect_uri}")
        
        return redirect(url)
    
    elif provider == 'yandex':
        callback_url = url_for('oauth_callback', provider='yandex', _external=True)
        return oauth.yandex.authorize_redirect(callback_url, state=state)
    
    elif provider == 'github':
        callback_url = url_for('oauth_callback', provider='github', _external=True)
        return oauth.github.authorize_redirect(callback_url, state=state)
    
    else:
        flash('Неподдерживаемый провайдер', 'danger')
        return redirect(url_for('login'))
    
@app.route('/debug/vk-redirect')
def debug_vk_redirect():
    """Страница для отладки VK Redirect URI"""
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Debug VK Redirect URI</title>
        <style>
            body {{ font-family: Arial, sans-serif; padding: 20px; }}
            .code {{ background: #f5f5f5; padding: 10px; border-radius: 5px; margin: 10px 0; }}
            .important {{ color: #d32f2f; font-weight: bold; }}
        </style>
    </head>
    <body>
        <h1>Debug VK Redirect URI</h1>
        
        <h2>Текущие значения:</h2>
        <div class="code">
            <strong>BASE_URL:</strong> {BASE_URL}<br>
            <strong>VK_REDIRECT_URI:</strong> {VK_REDIRECT_URI}<br>
            <strong>VK_CLIENT_ID:</strong> {os.environ.get('VK_CLIENT_ID')}
        </div>
        
        <h2>Что должно быть в настройках VK:</h2>
        <p class="important">Добавьте В ТОЧНОСТИ эти URI в настройках VK приложения:</p>
        <div class="code">
            http://localhost:5000/auth/vk/callback<br>
            http://127.0.0.1:5000/auth/vk/callback
        </div>
        
        <h2>Тестируем:</h2>
        <p>
            <a href="/auth/vk/login" style="padding: 10px 20px; background: #4C75A3; color: white; text-decoration: none; border-radius: 5px;">
                Тест VK OAuth
            </a>
        </p>
        
        <h2>Как проверить в настройках VK:</h2>
        <ol>
            <li>Зайдите в <a href="https://vk.com/apps?act=manage" target="_blank">управление приложениями VK</a></li>
            <li>Найдите приложение с ID {os.environ.get('VK_CLIENT_ID')}</li>
            <li>Нажмите "Редактировать"</li>
            <li>В разделе "Настройки" найдите "Redirect URI" или "Адрес сайта"</li>
            <li>Добавьте указанные выше URI</li>
            <li>Сохраните изменения</li>
        </ol>
        
        <h2>Лог для проверки:</h2>
        <div class="code">
            <strong>Сервер запущен на:</strong><br>
            http://localhost:5000<br>
            http://127.0.0.1:5000<br>
            http://{request.host.split(':')[0]}:5000
        </div>
    </body>
    </html>
    """

@app.route('/auth/<provider>/callback')
def oauth_callback(provider):
    """Callback обработчик OAuth"""
    logger.info(f"=== OAuth Callback для {provider} ===")
    logger.info(f"Параметры запроса: {dict(request.args)}")
    logger.info(f"Куки: {request.cookies}")
    try:
        # Проверяем state
        state = request.args.get('state')
        if not validate_oauth_state(state):
            flash('Ошибка безопасности при авторизации', 'danger')
            return redirect(url_for('login'))
        
        # Получаем access token
        if provider == 'google':
            # Получаем токен
            token = oauth.google.authorize_access_token()
            logger.info(f"Google token получен")
            
            # Получаем userinfo через API
            userinfo_url = 'https://www.googleapis.com/oauth2/v3/userinfo'
            headers = {'Authorization': f'Bearer {token["access_token"]}'}
            user_resp = requests.get(userinfo_url, headers=headers)
            
            if user_resp.status_code != 200:
                logger.error(f"Ошибка получения userinfo: {user_resp.status_code}")
                flash('Ошибка получения данных пользователя Google', 'danger')
                return redirect(url_for('login'))
            
            userinfo = user_resp.json()
            logger.info(f"Google userinfo получен: {userinfo.get('email')}")
            
            provider_user = {
                'id': userinfo.get('sub'),
                'email': userinfo.get('email'),
                'name': userinfo.get('name'),
                'picture': userinfo.get('picture')
            }
            
        elif provider == 'vk':
            logger.info("Обработка VK OAuth...")
            code = request.args.get('code')
            
            if not code:
                logger.error("Нет кода авторизации от VK")
                flash('Ошибка авторизации VK: нет кода', 'danger')
                return redirect(url_for('login'))
            
            # Получаем access token
            token_url = 'https://oauth.vk.com/access_token'
            params = {
                'client_id': oauth_providers['vk']['client_id'],
                'client_secret': oauth_providers['vk']['client_secret'],
                'redirect_uri': f"{BASE_URL}/auth/vk/callback",
                'code': code
            }
            
            logger.info(f"Запрашиваем токен VK с параметрами: {params}")
            response = requests.get(token_url, params=params, timeout=10)
            
            if response.status_code != 200:
                logger.error(f"Ошибка получения токена VK: {response.status_code}")
                logger.error(f"Текст ответа: {response.text}")
                flash('Ошибка подключения к VK', 'danger')
                return redirect(url_for('login'))
            
            token_data = response.json()
            logger.info(f"Ответ VK: {token_data}")
            
            if 'error' in token_data:
                error_msg = token_data.get('error_description', 'Неизвестная ошибка')
                logger.error(f"Ошибка VK: {error_msg}")
                flash(f"Ошибка VK: {error_msg}", 'danger')
                return redirect(url_for('login'))
            
            # Проверяем наличие необходимых полей
            if 'user_id' not in token_data or 'access_token' not in token_data:
                logger.error(f"Некорректный ответ от VK: {token_data}")
                flash('Некорректный ответ от VK', 'danger')
                return redirect(url_for('login'))
            
            user_id = token_data['user_id']
            email = token_data.get('email', '')
            access_token = token_data['access_token']
            
            # Получаем информацию о пользователе
            api_url = 'https://api.vk.com/method/users.get'
            api_params = {
                'user_ids': user_id,
                'fields': 'photo_200,first_name,last_name,screen_name',
                'access_token': access_token,
                'v': '5.199'
            }
            
            logger.info(f"Запрашиваем данные пользователя VK")
            user_response = requests.get(api_url, params=api_params, timeout=10)
            
            if user_response.status_code != 200:
                logger.error(f"Ошибка получения данных пользователя: {user_response.status_code}")
                flash('Ошибка получения данных пользователя VK', 'danger')
                return redirect(url_for('login'))
            
            user_data = user_response.json()
            logger.info(f"Данные пользователя VK: {user_data}")
            
            if 'error' in user_data:
                error_msg = user_data['error'].get('error_msg', 'Неизвестная ошибка')
                logger.error(f"Ошибка VK API: {error_msg}")
                flash(f'Ошибка VK API: {error_msg}', 'danger')
                return redirect(url_for('login'))
            
            if 'response' not in user_data or not user_data['response']:
                logger.error(f"Нет данных о пользователе: {user_data}")
                flash('Нет данных о пользователе', 'danger')
                return redirect(url_for('login'))
            
            vk_user = user_data['response'][0]
            
            # Формируем данные пользователя
            provider_user = {
                'id': vk_user['id'],
                'email': email,
                'name': f"{vk_user.get('first_name', '')} {vk_user.get('last_name', '')}".strip(),
                'avatar': vk_user.get('photo_200')
            }
            
            token = {'access_token': access_token}
            
        elif provider == 'yandex':
            logger.info("Обработка Яндекс OAuth...")
            
            try:
                # Получаем access token
                token = oauth.yandex.authorize_access_token()
                logger.info(f"Яндекс token получен")
                
                # Получаем информацию о пользователе через Яндекс API
                userinfo_url = 'https://login.yandex.ru/info'
                headers = {'Authorization': f'OAuth {token["access_token"]}'}
                user_resp = requests.get(userinfo_url, headers=headers, timeout=10)
                
                if user_resp.status_code != 200:
                    logger.error(f"Ошибка получения userinfo от Яндекс: {user_resp.status_code}")
                    logger.error(f"Текст ошибки: {user_resp.text}")
                    flash('Ошибка получения данных пользователя Яндекс', 'danger')
                    return redirect(url_for('login'))
                
                yandex_user = user_resp.json()
                logger.info(f"Яндекс userinfo получен: {yandex_user.get('login', 'no login')}")
                
                # Формируем данные пользователя
                provider_user = {
                    'id': yandex_user.get('id', ''),
                    'email': yandex_user.get('default_email', ''),
                    'name': yandex_user.get('display_name') or 
                            yandex_user.get('real_name') or 
                            yandex_user.get('login', 'Яндекс пользователь'),
                    'picture': f"https://avatars.yandex.net/get-yapic/{yandex_user.get('default_avatar_id')}/islands-200" 
                              if yandex_user.get('default_avatar_id') else None
                }
                
                # Логируем для отладки
                logger.info(f"Яндекс пользователь: ID={provider_user['id']}, Email={provider_user['email']}")
                
            except Exception as e:
                logger.error(f"Ошибка Яндекс OAuth: {str(e)}", exc_info=True)
                flash(f'Ошибка авторизации через Яндекс: {str(e)}', 'danger')
                return redirect(url_for('login'))
            
        elif provider == 'github':
            # ... существующий код GitHub ...
            pass
            
        else:
            flash('Неподдерживаемый провайдер', 'danger')
            return redirect(url_for('login'))
        
        # Находим или создаем пользователя
        user = find_or_create_user_from_oauth(
            provider, 
            provider_user, 
            token.get('access_token')
        )
        
        if not user:
            flash('Ошибка создания пользователя', 'danger')
            return redirect(url_for('login'))
        
        # Логиним пользователя
        session['user_id'] = user['id']
        session['username'] = user['username']
        session['oauth_provider'] = provider
        
        # Очищаем OAuth сессию
        session.pop('oauth_state', None)
        session.pop('oauth_provider', None)
        
        redirect_to = session.pop('oauth_redirect', url_for('profile'))
        flash(f'Вход через {provider} выполнен успешно!', 'success')
        
        return redirect(redirect_to)
        
    except Exception as e:
        logger.error(f"Ошибка OAuth callback для {provider}: {e}", exc_info=True)
        flash(f'Ошибка авторизации через {provider}', 'danger')
        return redirect(url_for('login'))

# ===================== ЗАПУСК =====================
if __name__ == '__main__':
    # Создаем шаблон для ошибок если его нет
    create_error_template()
    
    # Инициализация базы данных
    init_backup_system()
    init_db()
    logger.info("База данных инициализирована")
    
    app.run(
        host=os.environ.get('HOST', '0.0.0.0'),
        port=int(os.environ.get('PORT', 5000)),
        debug=(os.environ.get('FLASK_ENV') == 'development')
    )