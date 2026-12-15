from aiogram.types import ReplyKeyboardMarkup, KeyboardButton


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="💬 Поговорить"), KeyboardButton(text="🧠 Что ты умеешь?")],
            [KeyboardButton(text="🧹 Очистить историю"), KeyboardButton(text="ℹ️ О боте")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Напиши что-нибудь...",
    )
