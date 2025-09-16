import sqlite3
import os

# Безопасный путь к базе данных (в той же папке, что и скрипт)
DB_NAME = os.path.join(os.path.dirname(__file__), "work_hours.db")

def init_db():
    """
    Инициализация базы данных и создание таблицы, если она не существует
    """
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS work_hours (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            shift_date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            break_minutes INTEGER NOT NULL,
            hours REAL NOT NULL
        )
    ''')
    # Индексы для оптимизации поиска
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON work_hours (user_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_shift_date ON work_hours (shift_date)')
    conn.commit()
    conn.close()

def add_shift(user_id, shift_date, start_time, end_time, break_minutes, hours):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO work_hours (user_id, shift_date, start_time, end_time, break_minutes, hours)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (user_id, shift_date, start_time, end_time, break_minutes, hours))
    conn.commit()
    conn.close()

def update_shift(user_id, shift_date, start_time, end_time, break_minutes, hours):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE work_hours
        SET start_time = ?, end_time = ?, break_minutes = ?, hours = ?
        WHERE user_id = ? AND shift_date = ?
    ''', (start_time, end_time, break_minutes, hours, user_id, shift_date))
    conn.commit()
    conn.close()

def delete_shift(user_id, shift_date_str):
    """
    Удаляет смену по дате для конкретного пользователя.
    Возвращает True, если смена реально удалена.
    """
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # Сначала проверим, есть ли смена
    cursor.execute(
        "SELECT 1 FROM work_hours WHERE user_id = ? AND shift_date = ?",
        (user_id, shift_date_str)
    )
    exists = cursor.fetchone()

    if not exists:
        conn.close()
        return False

    # Удаляем
    cursor.execute(
        "DELETE FROM work_hours WHERE user_id = ? AND shift_date = ?",
        (user_id, shift_date_str)
    )
    conn.commit()
    conn.close()
    return True



def get_total_hours(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT SUM(hours) FROM work_hours WHERE user_id = ?', (user_id,))
    result = cursor.fetchone()[0]
    conn.close()
    return result or 0

def get_shifts_count(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) FROM work_hours WHERE user_id = ?', (user_id,))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_last_shifts(user_id, limit=5):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT shift_date, start_time, end_time, hours
        FROM work_hours
        WHERE user_id = ?
        ORDER BY shift_date DESC, id DESC
        LIMIT ?
    ''', (user_id, limit))
    records = cursor.fetchall()
    conn.close()
    return records

def get_shifts_by_month(user_id, year, month):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT shift_date, hours FROM work_hours
        WHERE user_id = ?
        AND strftime('%Y', shift_date) = ?
        AND strftime('%m', shift_date) = ?
    ''', (user_id, str(year), f"{month:02d}"))
    records = cursor.fetchall()
    conn.close()
    return {d: h for d, h in records}

def get_shift_by_date(user_id, shift_date):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM work_hours WHERE user_id = ? AND shift_date = ?", (user_id, str(shift_date)))
    result = cursor.fetchone()
    conn.close()
    return result

if __name__ == "__main__":
    init_db()
    print("База данных создана/проверена:", DB_NAME)
