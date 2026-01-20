import sqlite3
import json
import random
from datetime import datetime, timedelta

# Путь к базе
DB_PATH = "data/maps.db"

# Список красивых мест (можно расширить)
PLACES = [
    ("55.7558", "37.6176", "Красная площадь", "Москва"),
    ("59.9343", "30.3351", "Эрмитаж", "Санкт-Петербург"),
    ("48.8566", "2.3522", "Эйфелева башня", "Париж"),
    ("40.7128", "-74.0060", "Статуя Свободы", "Нью-Йорк"),
    ("35.6895", "139.6917", "Скайтауэр", "Токио"),
    ("51.5074", "-0.1278", "Биг Бен", "Лондон"),
    ("41.9028", "12.4964", "Колизей", "Рим"),
    ("48.2082", "16.3738", "Венский лес", "Вена"),
    ("55.6761", "12.5683", "Русалочка", "Копенгаген"),
    ("60.1699", "24.9384", "Церковь Темппелиаукио", "Хельсинки"),
    ("50.8503", "4.3517", "Атомиум", "Брюссель"),
    ("48.1351", "11.5820", "Мюнхенская ратуша", "Мюнхен"),
    ("45.4642", "9.1900", "Дуомо", "Милан"),
    ("52.5200", "13.4050", "Бранденбургские ворота", "Берлин"),
    ("41.3851", "2.1734", "Саграда Фамилия", "Барселона"),
    ("40.4168", "-3.7038", "Парк Ретиро", "Мадрид"),
    ("39.9042", "116.4074", "Запретный город", "Пекин"),
    ("37.7749", "-122.4194", "Золотые ворота", "Сан-Франциско"),
    ("34.0522", "-118.2437", "Голливуд", "Лос-Анджелес"),
    ("47.3686", "8.5392", "Озеро Цюриха", "Цюрих"),
]

# Фото с Unsplash (тематика: любовь, путешествия)
def random_photo():
    tags = ["love", "travel", "couple", "city", "nature", "sunset", "adventure"]
    return f"https://source.unsplash.com/random/800x600?{random.choice(tags)},{random.randint(1,100)}"

# Генерация 50 меток
def generate_test_markers():
    markers = []
    for i in range(200):
        lat, lng, caption, city = random.choice(PLACES)
        
        # Лёгкое смещение координат, чтобы метки не накладывались
        lat = float(lat) + random.uniform(-0.01, 0.01)
        lng = float(lng) + random.uniform(-0.01, 0.01)
        
        marker = {
            "id": f"mrk_{i:03d}_{random.randint(100, 999)}",
            "lat": round(lat, 6),
            "lng": round(lng, 6),
            "caption": caption,
            "photo": random_photo(),
            "createdAt": (datetime.now() - timedelta(minutes=random.randint(0, 1440))).isoformat()
        }
        markers.append(marker)
    
    # Сортируем по дате (новые сверху)
    markers.sort(key=lambda x: x["createdAt"], reverse=True)
    return markers

# Обновление поля markers у карты
def add_test_markers_to_map(map_id):
    markers = generate_test_markers()
    markers_json = json.dumps(markers, ensure_ascii=False, indent=2)

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE maps SET markers = ? WHERE id = ?", (markers_json, map_id))
        
        if cursor.rowcount == 0:
            print(f"❌ Карта с id='{map_id}' не найдена.")
            return
        
        conn.commit()
        print(f"✅ Успешно добавлено 50 меток в карту '{map_id}'")
        print(f"   Пример: {markers[0]['caption']} — {markers[0]['lat']:.4f}, {markers[0]['lng']:.4f}")

# === ЗАПУСК ===
if __name__ == "__main__":
    # 🔴 Замени на реальный ID своей карты!
    MAP_ID = "8e86b58c"  # ← например: "map_1729123456"
    
    add_test_markers_to_map(MAP_ID)
