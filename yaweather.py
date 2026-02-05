import logging
import os
import requests

from dotenv import load_dotenv
from telebot import TeleBot, types
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from typing import Any, Dict
load_dotenv()

secret_token = os.getenv('TOKEN')
bot = TeleBot(token=secret_token)
access_key = os.getenv('KEY')

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

headers = {
    'X-Yandex-Weather-Key': access_key
}

LAT = 55.7558
LON = 37.6176

WEATHER_CODES = {
    "clear": "ясно",
    "partly-cloudy": "малооблачно",
    "cloudy": "облачно с прояснениями",
    "overcast": "пасмурно",
    "light-rain": "небольшой дождь",
    "rain": "дождь",
    "heavy-rain": "сильный дождь",
    "showers": "ливень",
    "wet-snow": "дождь со снегом",
    "light-snow": "небольшой снег",
    "snow": "снег",
    "snow-showers": "снегопад",
    "hail": "град",
    "thunderstorm": "гроза",
    "thunderstorm-with-rain": "дождь с грозой",
    "thunderstorm-with-hail": "гроза с градом",
}


def format_time(s: str) -> str:
    """
    Преобразует ISO-время UTC в локальное время Москвы.

    Аргументы:
        s (str): Время в формате ISO (например, '2026-02-04T09:42:15.196175Z').

    Возвращает:
        str: Время в формате "HH:MM" по Московскому времени.
    """
    dt = datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
    dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(ZoneInfo("Europe/Moscow"))
    return dt.strftime("%H:%M")


def get_weather() -> Dict[str, Any]:
    """
    Получает данные погоды с API Яндекс.Погода.

    Возвращает:
        Dict[str, Any]: Словарь с прогнозом погоды, как JSON-ответ API.
    """
    url = f"https://api.weather.yandex.ru/v2/forecast?lat={LAT}&lon={LON}&hours=true"
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        logger.info("Данные погоды успешно получены")
        return response.json()
    except requests.RequestException as e:
        logger.error(f"Ошибка при получении погоды: {e}")
        return {}


@bot.message_handler(commands=['start'])
def wake_up(message: types.Message) -> None:
    """
    Обработчик команды /start. Показывает пользователю приветственное сообщение и список команд с кнопками.

    Аргументы:
        message (types.Message): Сообщение пользователя.
    """
    logger.info(f"Команда /start вызвана пользователем {message.chat.id}")

    name = message.chat.first_name
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True)
    keyboard.row(
        types.KeyboardButton('/now'),
        types.KeyboardButton('/forecast'),
        types.KeyboardButton('/rain'),
    )

    message_text = (
        f"Привет, {name}! Я погодный бот.\n"
        "Команды:\n"
        "/now — текущая погода в Москве\n"
        "/forecast [6|12|24] — почасовой прогноз на N часов, по умолчанию 12\n"
        "/rain — будет ли дождь в ближайшие 6 часов\n"
    )

    bot.send_message(
        chat_id=message.chat.id,
        text=message_text,
        reply_markup=keyboard,
    )


@bot.message_handler(commands=['now'])
def right_now(message: types.Message) -> None:
    """
    Отправляет текущую погоду в Москве пользователю.

    Аргументы:
        message (types.Message): Сообщение пользователя.
    """
    logger.info(f"Команда /now вызвана пользователем {message.chat.id}")

    data = get_weather()
    fact = data.get('fact', {})
    obs_time = format_time(data.get('now_dt', ''))

    text = (
        "Погода сейчас:\n"
        f"Температура: {fact.get('temp', 'N/A')} °C\n"
        f"Ощущается как: {fact.get('feels_like', 'N/A')} °C\n"
        f"Ветер: {fact.get('wind_speed', 'N/A')} м/с\n"
        f"Осадки: {fact.get('prec_mm', 0)} мм\n"
        f"Описание: {WEATHER_CODES.get(fact.get('condition', ''), 'неизвестно')}\n"
        f"Время наблюдения: {obs_time}"
    )

    bot.send_message(message.chat.id, text)


@bot.message_handler(commands=['forecast'])
def forecast(message: types.Message) -> None:
    """
    Показывает почасовой прогноз погоды на 6, 12 или 24 часа.

    Если пользователь не указал количество часов, выводит кнопки выбора (6, 12, 24).

    Аргументы:
        message (types.Message): Сообщение пользователя.
    """
    logger.info(f"Команда /forecast вызвана пользователем {message.chat.id}")
    args = message.text.split()

    if len(args) == 1:
        keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True)
        keyboard.row(
            types.KeyboardButton('/forecast 6'),
            types.KeyboardButton('/forecast 12'),
            types.KeyboardButton('/forecast 24'),
        )
        keyboard.row(
            types.KeyboardButton('Главное меню'),
        )

        bot.send_message(
            message.chat.id,
            "На сколько часов показать прогноз?",
            reply_markup=keyboard
        )
        return

    hours_count = int(args[1])

    data = get_weather()
    lines = [f"Почасовой прогноз на {hours_count} часов:\n"]

    now_utc = datetime.now(timezone.utc)

    count = 0

    for forecast in data['forecasts'][:2]:
        date_str = forecast['date']

        for h in forecast['hours']:
            time_full = f"{date_str}T{str(h['hour']).zfill(2)}:00:00Z"

            time_str = format_time(time_full)

            dt_utc = datetime.strptime(
                time_full[:19], "%Y-%m-%dT%H:%M:%S"
            ).replace(tzinfo=timezone.utc)

            if dt_utc < now_utc:
                continue

            lines.append(
                f"{time_str} — "
                f"{h['temp']}°C, "
                f"{h.get('prec_prob', 0)}%, "
                f"{h.get('prec_mm', 0)} мм, "
                f"{WEATHER_CODES.get(h['condition'], 'неизвестно')}"
            )

            count += 1
            if count == hours_count:
                bot.send_message(message.chat.id, "\n".join(lines))
                logger.info(f"Отправлен прогноз на {hours_count} часов пользователю {message.chat.id}")
                return


@bot.message_handler(commands=['rain'])
def rain(message: types.Message) -> None:
    """
    Проверяет, будет ли дождь в ближайшие 6 часов, и сообщает пользователю время ближайших осадков.

    Аргументы:
        message (types.Message): Сообщение пользователя.
    """
    logger.info(f"Команда /rain вызвана пользователем {message.chat.id}")

    data = get_weather()
    hours = data.get('forecasts', [{}])[0].get('hours', [])[:6]

    rain_hour = None
    for h in hours:
        if h.get('prec_mm', 0) > 0 or h.get('prec_prob', 0) >= 50:
            rain_hour = format_time(f"{data['forecasts'][0]['date']}T{int(h['hour']):02d}:00:00Z")
            break

    if rain_hour is None:
        text = "В ближайшие 6 часов дождя не ожидается"
        logger.info(f"Дождя не ожидается для пользователя {message.chat.id}")
    else:
        text = f"Да, в ближайшие 6 часов ожидаются осадки\nБлижайшие - около {rain_hour}"
        logger.info(f"Дождь ожидается в {rain_hour} для пользователя {message.chat.id}")

    bot.send_message(message.chat.id, text)


@bot.message_handler(func=lambda message: message.text == "Главное меню")
def main_menu(message: types.Message) -> None:
    """
    Отображает главное меню с кнопками команд.

    Аргументы:
        message (types.Message): Сообщение пользователя.
    """
    logger.info(f"Главное меню вызвано пользователем {message.chat.id}")

    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True)
    keyboard.row(
        types.KeyboardButton('/now'),
        types.KeyboardButton('/forecast'),
    )
    keyboard.row(
        types.KeyboardButton('/rain'),
    )

    text = "Выбери команду:"
    bot.send_message(chat_id=message.chat.id, text=text, reply_markup=keyboard)


@bot.message_handler(content_types=['text'])
def say_hi(message: types.Message) -> None:
    """
    Текстовый хэндлер, реагирует на слово 'бж' и отправляет ответ пользователю.

    Аргументы:
        message (types.Message): Сообщение пользователя.
    """
    if 'бж' in message.text.lower():
        bot.send_message(message.chat.id, text='бжжжжжжж')
        logger.info(f"Отправлен ответ 'бжжжжжжж' пользователю {message.chat.id}")


if __name__ == '__main__':
    logger.info("Starting bot...")
    bot.polling(none_stop=True)
