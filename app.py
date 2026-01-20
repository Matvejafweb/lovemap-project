from flask import Flask, render_template, request, jsonify, redirect, url_for
from flask import session, request, redirect, url_for, flash
import hashlib
import sqlite3
import uuid
import json
import os
from werkzeug.utils import secure_filename
import requests
from flask_cors import CORS
import random

app = Flask(__name__)
CORS(app)
DB_PATH = "data/maps.db"
app.secret_key = "super-secret-key-change-in-production"

def init_db():
    os.makedirs("data", exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        # Таблица пользователей
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
        # Индекс для очистки старых записей
        conn.execute("CREATE INDEX IF NOT EXISTS idx_geocode_created ON geocode_cache(created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_geocode_used ON geocode_cache(last_used)")


@app.context_processor
def inject_user():
    return {
        "logged_in": "user_id" in session,
        "username": session.get("username")
}
@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("profile"))
    else:
        return redirect(url_for("register"))


# 🔎 Отдельный маршрут для редактирования
@app.route("/edit/<map_id>")
def edit_map(map_id):
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("SELECT id, name, markers FROM maps WHERE id = ?", (map_id,))
        row = cur.fetchone()
        if not row:
            return "Карта не найдена", 404
        map_id, name, markers_json = row
        try:
            markers = json.loads(markers_json)
        except:
            markers = []
        return render_template("index.html", edit_mode=True, map_id=map_id, map_name=name, map_data=markers)


# 🛠 Обновление существующей карты
@app.route("/update/<map_id>", methods=["POST"])
def update_map(map_id):
    if "user_id" not in session:
        return jsonify({"error": "Требуется вход"}), 401

    data = request.json
    name = data.get("name", "Моя любовная карта")
    markers = data.get("markers", [])

    with sqlite3.connect(DB_PATH) as conn:
        # Проверяем, принадлежит ли карта пользователю
        cur = conn.execute("SELECT id FROM maps WHERE id = ? AND user_id = ?",
                           (map_id, session["user_id"]))
        if not cur.fetchone():
            return jsonify({"error": "Нет доступа"}), 403

        conn.execute("UPDATE maps SET name = ?, markers = ? WHERE id = ?",
                     (name, json.dumps(markers), map_id))
    return jsonify({"id": map_id})

# ✅ Создание новой карты (как было)
@app.route("/create", methods=["POST"])
def create_map():
    if "user_id" not in session:
        return jsonify({"error": "Требуется вход"}), 401

    data = request.json
    map_id = str(uuid.uuid4())[:8]
    name = data.get("name", "Моя любовная карта")
    markers = data.get("markers", [])

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("INSERT INTO maps (id, name, markers, user_id) VALUES (?, ?, ?, ?)",
                     (map_id, name, json.dumps(markers), session["user_id"]))
    
    return jsonify({"id": map_id})


@app.route("/create-new")
def create_new_map():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return render_template("index.html", edit_mode=False, map_id=None, map_data=[])

@app.route("/delete/<map_id>", methods=["POST"])
def delete_map(map_id):
    if "user_id" not in session:
        return "Unauthorized", 401

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("DELETE FROM maps WHERE id = ? AND user_id = ?",
                           (map_id, session["user_id"]))
        if cur.rowcount == 0:
            return "Not found or no access", 403
    return "OK"

@app.route("/map/<map_id>")
def view_map(map_id):
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("SELECT name, markers FROM maps WHERE id = ?", (map_id,))
        row = cur.fetchone()
        if not row:
            return "Карта не найдена", 404
        name, markers_json = row
        try:
            markers = json.loads(markers_json)
        except:
            markers = []
        return render_template("view_map.html", map_id=map_id, name=name, markers=markers)

# 🔐 Хэширование пароля
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

# 🧑 Регистрация
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        hashed = hash_password(password)

        try:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("INSERT INTO users (username, password) VALUES (?, ?)",
                             (username, hashed))
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Пользователь с таким именем уже существует")

    return render_template("register.html")

# 🔑 Вход
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        hashed = hash_password(password)

        with sqlite3.connect(DB_PATH) as conn:
            cur = conn.execute("SELECT id, username FROM users WHERE username = ? AND password = ?",
                               (username, hashed))
            user = cur.fetchone()

        if user:
            session["user_id"] = user[0]
            session["username"] = user[1]
            return redirect(url_for("profile"))
        else:
            flash("Неверный логин или пароль")

    return render_template("login.html")

# 🚪 Выход
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

# 🧑‍💼 Личный кабинет
@app.route("/profile")
def profile():
    if "user_id" not in session:
        return redirect(url_for("login"))

    # Получаем параметры пагинации
    page = request.args.get('page', 1, type=int)
    per_page = 10  # Карт на страницу
    
    with sqlite3.connect(DB_PATH) as conn:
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
    total_pages = (total + per_page - 1) // per_page
    
    return render_template(
        "profile.html", 
        maps=maps,
        current_page=page,
        total_pages=total_pages,
        total_maps=total,
        username=session["username"]
    )


@app.route("/upload-photo", methods=["POST"])
def upload_photo():
    if "user_id" not in session:
        return jsonify({"success": False, "error": "Unauthorized"}), 401

    if "photo" not in request.files:
        return jsonify({"success": False, "error": "No file"}), 400

    file = request.files["photo"]
    if file.filename == "":
        return jsonify({"success": False, "error": "Empty filename"}), 400

    # Генерируем уникальное имя
    filename = f"photo-{uuid.uuid4().hex[:8]}.jpg"
    folder = "static/uploads"
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, filename)

    # Сохраняем
    file.save(path)

    # ВАЖНО: /static/uploads/ — а не /uploads/
    return jsonify({
        "success": True,
        "url": f"/static/uploads/{filename}"
    })



# Простой кэш в памяти (для продакшена — Redis)
search_cache = {}

@app.route("/geocode")
def geocode():
    query = request.args.get("q", "").strip()
    if not query:
        return jsonify([])
    
    print(f"🔍 Поиск: {query}")
    
    # 1. Проверяем кэш
    cached = get_cached_geocode(query)
    if cached is not None:
        print(f"✅ Из кэша: {query} ({len(cached)} результатов)")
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
                # ВАЖНО: Замените email на ваш реальный!
                "User-Agent": "LoveMapApp/1.0 (matvejnakonecnyj1@gmail.com)",
                "Referer": "http://localhost:5000"
            },
            timeout=10
        )
        
        print(f"📡 Ответ Nominatim: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Найдено через Nominatim: {len(data)} результатов")
            
            # 3. Сохраняем в кэш (только если есть результаты)
            if data:
                set_cached_geocode(query, data)
                
                # Периодически чистим старый кэш
                if random.random() < 0.01:
                    cleanup_old_cache()
            
            return jsonify(data)
        elif response.status_code == 403:
            print("❌ Ошибка 403: Неправильный User-Agent")
            print("ℹ️ Замените 'your-email@example.com' на ваш реальный email в коде!")
            return jsonify([])
        else:
            print(f"❌ Ошибка Nominatim: {response.status_code}")
            # Пробуем fallback-поиск без фильтров
            return try_fallback_search(query)
            
    except requests.exceptions.Timeout:
        print(f"⏰ Таймаут при поиске: {query}")
        return jsonify([])
    except Exception as e:
        print(f"❌ Ошибка при геокодировании: {e}")
        return jsonify([])
    
def try_fallback_search(query):
    """Fallback поиск с упрощенными параметрами"""
    try:
        print(f"🔄 Пробуем fallback поиск: {query}")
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
    except:
        return jsonify([])


def get_cached_geocode(query):
    """Получить результаты из кэша"""
    with sqlite3.connect(DB_PATH) as conn:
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
            try:
                return json.loads(row[0])
            except json.JSONDecodeError:
                return None
    return None

def set_cached_geocode(query, results):
    """Сохранить результаты в кэш"""
    with sqlite3.connect(DB_PATH) as conn:
        try:
            conn.execute("""
                INSERT INTO geocode_cache (query, results, created_at, last_used, use_count)
                VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 1)
                ON CONFLICT(query) DO UPDATE SET
                    results = excluded.results,
                    last_used = CURRENT_TIMESTAMP,
                    use_count = use_count + 1
            """, (query, json.dumps(results)))
        except Exception as e:
            print(f"Ошибка сохранения в кэш: {e}")
            # Если таблицы нет, создаем её
            init_db()

def cleanup_old_cache(days=30):
    """Очистить старые записи кэша"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """DELETE FROM geocode_cache 
               WHERE created_at < datetime('now', ?)""",
            (f'-{days} days',)
        )
        deleted = conn.total_changes
        if deleted > 0:
            print(f"🧹 Очищено {deleted} старых записей кэша")


# 🌐 API: Получить данные карты (для PDF, экспорта и т.д.)
@app.route("/api/map/<map_id>")
def api_get_map(map_id):
    with sqlite3.connect(DB_PATH) as conn:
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


if __name__ == "__main__":
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)