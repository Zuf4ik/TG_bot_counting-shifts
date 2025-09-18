import telebot
from telebot import types
import logging
import re
from database import (
    init_db, add_shift, get_total_hours,
    get_shifts_count, get_last_shifts,
    get_shifts_by_month, get_shift_by_date, delete_shift
)
from datetime import datetime, date, timedelta
import calendar
from config import TOKEN
from keep_alive import keep_alive






# Логирование
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = telebot.TeleBot(TOKEN)
user_data = {}


if __name__ == "__main__":
    keep_alive()   # запускаем сервер для UptimeRobot
    bot.polling(non_stop=True)

# Главное меню 
def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        'Посчитать смену', 'Узнать часы',
        'Отработанные смены', 'Мои последние смены',
        'Календарь смен', 'Изменить смену',
        'Удалить смену'
    )
    return markup

# Клавиатура "Отмена" (одна маленькая кнопка)
def cancel_markup():
    return types.ReplyKeyboardMarkup(resize_keyboard=True).add('Отмена')

# Вспомогательные функции
def parse_time(time_str):
    try:
        hours, minutes = map(int, time_str.split(':'))
        return hours + minutes / 60 if 0 <= hours <= 23 and 0 <= minutes <= 59 else None
    except:
        return None

def format_hours(hours_float):
    h = int(hours_float)
    m = round((hours_float - h) * 60)
    if m == 60:
        h += 1
        m = 0
    return f"{h} ч {m} мин"

def calculate_work_hours(start_time, end_time, break_minutes):
    start_decimal = parse_time(start_time)
    end_decimal = parse_time(end_time)
    if start_decimal is None or end_decimal is None:
        return None
    if end_decimal < start_decimal:
        end_decimal += 24
    work_hours = (end_decimal - start_decimal) - (break_minutes / 60)
    return work_hours if work_hours >= 0 else None

# /start
@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.send_message(message.chat.id, "Привет! 👋", reply_markup=main_menu())


# Основной обработчик текста
@bot.message_handler(func=lambda m: True)
def handle_text(message):
    chat_id = message.chat.id
    text = message.text.strip()
    lower_text = text.lower()

    # Отмена в любом случае
    if lower_text == 'отмена':
        user_data.pop(chat_id, None)
        bot.send_message(chat_id, "❌ Действие отменено.", reply_markup=main_menu())
        return

    # Сначала проверяем команды из меню
    if lower_text == 'посчитать смену':
        user_data.pop(chat_id, None)
        start_full_shift(message)
        return
    elif lower_text == 'узнать часы':
        user_data.pop(chat_id, None)
        show_hours(message)
        return
    elif lower_text == 'отработанные смены':
        user_data.pop(chat_id, None)
        show_shifts_count(message)
        return
    elif lower_text == 'мои последние смены':
        user_data.pop(chat_id, None)
        ask_last_shifts_count(message)
        return
    elif lower_text == 'календарь смен':
        user_data.pop(chat_id, None)
        show_calendar(message)
        return
    elif lower_text == 'удалить смену':
        user_data.pop(chat_id, None)
        ask_shift_date_to_delete(message)
        return
    elif lower_text == 'изменить смену':
        user_data.pop(chat_id, None)
        ask_shift_date_to_edit(message)
        return




    # Если не команда — проверяем состояние
    state = user_data.get(chat_id)
    if state:
        input_type = state.get('expecting_input')
        if input_type == 'full_shift':
            handle_full_shift(message)
            return
        elif input_type == 'last_shifts_count':
            handle_last_shifts(message)
            return
        elif input_type == 'delete_shift':
            handle_delete_shift(message)
            return
        elif input_type == 'edit_shift_date':
            handle_edit_shift_date(message)
            return
        elif input_type == 'edit_shift_data':
            handle_edit_shift_data(message)
            return


    # Если ни команда, ни состояние
    bot.send_message(chat_id, "Используй кнопки меню!", reply_markup=main_menu())


# Начало ввода смены одной строкой
def start_full_shift(message):
    chat_id = message.chat.id
    user_data[chat_id] = {'expecting_input': 'full_shift'}
    bot.send_message(
        chat_id,
        "Введи смену в формате:\nДата (ГГГГ-ММ-ДД) Начало (HH:MM) Конец (HH:MM) Перерыв (мин)\nПример:\n2025-09-08 09:00 18:00 60",
        reply_markup=cancel_markup()
    )

def handle_full_shift(message):
    chat_id = message.chat.id
    markup = cancel_markup()

    try:
        parts = message.text.strip().split()
        if len(parts) != 4:
            raise ValueError("Неверное количество данных. Формат: ГГГГ-ММ-ДД ЧЧ:ММ ЧЧ:ММ Перерыв")

        shift_date_str, start_time, end_time, break_str = parts

        # Проверка даты
        shift_date = datetime.strptime(shift_date_str, "%Y-%m-%d").date()
        today = date.today()
        min_date = date(2000, 1, 1)
        if not (min_date <= shift_date <= today):
            raise ValueError(f"Дата должна быть между {min_date} и {today}")

        # Проверка времени
        if not re.match(r'^(?:[01]?\d|2[0-3]):[0-5]\d$', start_time):
            raise ValueError("Неверный формат времени начала")
        if not re.match(r'^(?:[01]?\d|2[0-3]):[0-5]\d$', end_time):
            raise ValueError("Неверный формат времени окончания")

        # Проверка перерыва
        break_minutes = int(break_str)
        if break_minutes < 0:
            raise ValueError("Перерыв не может быть отрицательным")

        # Расчет рабочих часов с учётом ночной смены
        start_dt = datetime.strptime(f"{shift_date_str} {start_time}", "%Y-%m-%d %H:%M")
        end_dt = datetime.strptime(f"{shift_date_str} {end_time}", "%Y-%m-%d %H:%M")
        if end_dt <= start_dt:
            end_dt += timedelta(days=1)

        total_hours = (end_dt - start_dt).total_seconds() / 3600 - (break_minutes / 60)
        if total_hours < 0:
            raise ValueError("Ошибка в расчетах часов")

        # Проверка на дублирование смены на эту дату
        existing_shift = get_shift_by_date(chat_id, shift_date)
        if existing_shift:
            bot.send_message(
                chat_id,
                f"❌ На {shift_date} уже есть смена. Выберите другую дату или измените время.",
                reply_markup=cancel_markup()
            )
            return

        # Сохраняем смену в базу
        add_shift(chat_id, shift_date_str, start_time, end_time, break_minutes, total_hours)

        bot.send_message(
            chat_id,
            f"✅ Смена сохранена!\nДата: {shift_date_str}\nНачало: {start_time}\nКонец: {end_time}\nПерерыв: {break_minutes} мин\nОтработано: {format_hours(total_hours)}",
            reply_markup=main_menu()
        )
        user_data.pop(chat_id, None)

    except Exception as e:
        bot.send_message(chat_id, f"❌ Ошибка: {str(e)}\nПопробуй еще раз.", reply_markup=markup)

def parse_date(date_str):
    """
    Преобразует введённую пользователем дату в формат YYYY-MM-DD.
    Поддерживает форматы: YYYY-MM-DD, DD.MM.YYYY, YYYY/MM/DD
    """
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(date_str, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None

# Удаление смены
def ask_shift_date_to_delete(message):
    chat_id = message.chat.id
    user_data[chat_id] = {'expecting_input': 'delete_shift'}
    bot.send_message(chat_id, "Введите дату смены, которую хотите удалить (ГГГГ-ММ-ДД):", reply_markup=cancel_markup())

def handle_delete_shift(message):
    chat_id = message.chat.id
    shift_date_str = message.text.strip()

    # Парсим дату
    parsed_date = parse_date(shift_date_str)
    if not parsed_date:
        bot.send_message(chat_id, "❌ Неверный формат даты. Используй ГГГГ-ММ-ДД или ДД.ММ.ГГГГ.")
        return

    # Удаляем
    deleted = delete_shift(chat_id, parsed_date)
    if deleted:
        bot.send_message(chat_id, f"✅ Смена на {parsed_date} удалена.", reply_markup=main_menu())
    else:
        bot.send_message(chat_id, f"❌ На {parsed_date} смена не найдена.", reply_markup=main_menu())

    # ✅ Сбрасываем состояние
    user_data.pop(chat_id, None)


# === Изменение смены ===
def ask_shift_date_to_edit(message):
    chat_id = message.chat.id
    user_data[chat_id] = {'expecting_input': 'edit_shift_date'}
    bot.send_message(chat_id, "Введите дату смены, которую хотите изменить (ГГГГ-ММ-ДД):", reply_markup=cancel_markup())

def handle_edit_shift_date(message):
    chat_id = message.chat.id
    shift_date_str = parse_date(message.text.strip())

    if not shift_date_str:
        bot.send_message(chat_id, "❌ Неверный формат даты.", reply_markup=main_menu())
        user_data.pop(chat_id, None)
        return

    shift = get_shift_by_date(chat_id, shift_date_str)
    if not shift:
        bot.send_message(chat_id, f"❌ На {shift_date_str} смена не найдена.", reply_markup=main_menu())
        user_data.pop(chat_id, None)
        return

    # Сохраняем дату в состояние
    user_data[chat_id] = {
        'expecting_input': 'edit_shift_data',
        'edit_date': shift_date_str
    }
    bot.send_message(
        chat_id,
        f"Смена на {shift_date_str} найдена.\n"
        f"Введите новые данные в формате:\nНачало(ЧЧ:ММ) Конец(ЧЧ:ММ) Перерыв(мин)\n"
        f"Пример: 09:00 18:00 60",
        reply_markup=cancel_markup()
    )

def handle_edit_shift_data(message):
    chat_id = message.chat.id
    try:
        start_time, end_time, break_str = message.text.strip().split()
        shift_date_str = user_data[chat_id]['edit_date']

        # Проверка времени
        if not re.match(r'^(?:[01]?\d|2[0-3]):[0-5]\d$', start_time):
            raise ValueError("Неверный формат времени начала")
        if not re.match(r'^(?:[01]?\d|2[0-3]):[0-5]\d$', end_time):
            raise ValueError("Неверный формат времени окончания")

        # Перерыв
        break_minutes = int(break_str)
        if break_minutes < 0:
            raise ValueError("Перерыв не может быть отрицательным")

        # Пересчет часов
        start_dt = datetime.strptime(f"{shift_date_str} {start_time}", "%Y-%m-%d %H:%M")
        end_dt = datetime.strptime(f"{shift_date_str} {end_time}", "%Y-%m-%d %H:%M")
        if end_dt <= start_dt:
            end_dt += timedelta(days=1)
        total_hours = (end_dt - start_dt).total_seconds() / 3600 - (break_minutes / 60)

        if total_hours < 0:
            raise ValueError("Ошибка в расчетах часов")

        # Удаляем старую и сохраняем новую смену
        delete_shift(chat_id, shift_date_str)
        add_shift(chat_id, shift_date_str, start_time, end_time, break_minutes, total_hours)

        bot.send_message(
            chat_id,
            f"✅ Смена обновлена!\nДата: {shift_date_str}\nНачало: {start_time}\nКонец: {end_time}\nПерерыв: {break_minutes} мин\nОтработано: {format_hours(total_hours)}",
            reply_markup=main_menu()
        )
    except Exception as e:
        bot.send_message(chat_id, f"❌ Ошибка: {e}", reply_markup=cancel_markup())
    finally:
        user_data.pop(chat_id, None)



# Показать суммарные часы
def show_hours(message):
    total = get_total_hours(message.chat.id) or 0
    bot.send_message(message.chat.id, f"🕒 Всего отработано: {format_hours(total)}", reply_markup=main_menu())

# Показать количество смен
def show_shifts_count(message):
    count = get_shifts_count(message.chat.id)
    bot.send_message(message.chat.id, f"📋 Количество смен: {count}", reply_markup=main_menu())

# Последние N смен
def ask_last_shifts_count(message):
    chat_id = message.chat.id
    user_data[chat_id] = {'expecting_input': 'last_shifts_count'}
    bot.send_message(chat_id, "Сколько последних смен показать? Введи число:", reply_markup=cancel_markup())

def handle_last_shifts(message):
    chat_id = message.chat.id
    try:
        limit = int(message.text)
        if limit <= 0:
            raise ValueError
    except ValueError:
        bot.send_message(chat_id, "❌ Введи корректное число!", reply_markup=main_menu())
        user_data.pop(chat_id, None)
        return

    records = get_last_shifts(chat_id, limit)
    if not records:
        bot.send_message(chat_id, "⚠️ История смен пока пуста.", reply_markup=main_menu())
        user_data.pop(chat_id, None)
        return

    msg = f"📋 Последние {len(records)} смен:\n"
    for rec in records:
        date_str = datetime.strptime(rec[0], "%Y-%m-%d").strftime("%d.%m.%Y")
        msg += f"{date_str}: {rec[1]}–{rec[2]} ({format_hours(rec[3])})\n"

    bot.send_message(chat_id, msg, reply_markup=main_menu())
    user_data.pop(chat_id, None)

# Календарь
def show_calendar(message):
    chat_id = message.chat.id
    today = date.today()
    year, month = today.year, today.month

    shifts = get_shifts_by_month(chat_id, year, month)
    cal = calendar.monthcalendar(year, month)
    month_name = calendar.month_name[month]

    msg = f"📅 Календарь смен на {month_name} {year}\n\nПн  Вт  Ср  Чт  Пт  Сб  Вс\n"
    for week in cal:
        for day in week:
            if day == 0:
                msg += " -- "
            else:
                d_str = f"{year}-{month:02d}-{day:02d}"
                msg += f"[{day:2d}]" if d_str in shifts else f" {day:2d} "
            msg += " "
        msg += "\n"

    total_month_hours = sum(shifts.values()) if shifts else 0
    msg += f"\n✅ Всего за месяц: {format_hours(total_month_hours)}"
    bot.send_message(chat_id, msg, reply_markup=main_menu())



# Запуск
if __name__ == "__main__":
    logger.info("Запуск бота...")
    init_db()
    try:
        bot.polling(non_stop=True)
    except Exception as e:
        logger.error(f"Ошибка: {e}")
