import asyncio
import logging
from typing import Optional

from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message
from aiogram.exceptions import TelegramBadRequest

from database import Database
from ai import AIService
from keyboards import main_keyboard
from config import Settings

logger = logging.getLogger(__name__)
router = Router()


def _get_services(message: Message) -> tuple[Database, AIService, Settings]:
    bot = message.bot
    db: Database = bot.db  # type: ignore[attr-defined]
    ai: AIService = bot.ai  # type: ignore[attr-defined]
    settings: Settings = bot.settings  # type: ignore[attr-defined]
    return db, ai, settings


async def _safe_answer(message: Message, text: str) -> None:
    # Telegram limit is 4096 chars per message
    max_len = 4000
    if len(text) <= max_len:
        await message.answer(text)
        return
    parts = [text[i : i + max_len] for i in range(0, len(text), max_len)]
    for part in parts:
        await message.answer(part)


def _user_name(message: Message) -> str:
    if message.from_user and message.from_user.first_name:
        return message.from_user.first_name
    return "друг"


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    db, _, _ = _get_services(message)
    user = message.from_user
    if user:
        await db.upsert_user(user.id, user.username, user.first_name)
    name = _user_name(message)
    text = (
        f"Йо, {name}! Я BROBOT — твой AI-кореш в Telegram.\n\n"
        "Могу поболтать, подколоть, помочь с вопросом или просто выслушать. "
        "Пиши что угодно — разберёмся.\n\n"
        "Команды: /help /clear /about"
    )
    await message.answer(text, reply_markup=main_keyboard())


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    text = (
        "Что я умею:\n"
        "• Болтать на любые темы без корпоративной скукоты\n"
        "• Помнить контекст нашего диалога\n"
        "• Помогать с вопросами и идеями\n"
        "• Поддержать или подколоть — по ситуации\n\n"
        "Команды:\n"
        "/start — начать сначала\n"
        "/help — эта подсказка\n"
        "/clear — очистить историю диалога\n"
        "/about — кто я такой"
    )
    await message.answer(text, reply_markup=main_keyboard())


@router.message(Command("about"))
async def cmd_about(message: Message) -> None:
    text = (
        "BROBOT — AI-собеседник на базе Groq API.\n"
        "Пишу не по скрипту, а генерирую ответы на лету.\n"
        "Историю диалога помню (пока ты её не сотрёшь), но чужие переписки не читаю.\n\n"
        "Если я несу чушь — тыкай /clear или переформулируй вопрос."
    )
    await message.answer(text, reply_markup=main_keyboard())


@router.message(Command("clear"))
async def cmd_clear(message: Message) -> None:
    db, _, _ = _get_services(message)
    user = message.from_user
    if not user:
        await message.answer("Не вижу твой профиль. Попробуй ещё раз.")
        return
    try:
        await db.clear_history(user.id)
        await message.answer("Историю почистил. Чистый лист, как будто не знакомы 😏", reply_markup=main_keyboard())
    except Exception:
        logger.exception("Failed to clear history for user %s", user.id)
        await message.answer("Не смог очистить историю из-за ошибки базы. Попробуй ещё раз.")


@router.message(F.text == "🧠 Что ты умеешь?")
async def btn_help(message: Message) -> None:
    await cmd_help(message)


@router.message(F.text == "ℹ️ О боте")
async def btn_about(message: Message) -> None:
    await cmd_about(message)


@router.message(F.text == "🧹 Очистить историю")
async def btn_clear(message: Message) -> None:
    await cmd_clear(message)


@router.message(F.text == "💬 Поговорить")
async def btn_talk(message: Message) -> None:
    await message.answer("Ну давай, я весь внимание. О чём поболтаем?", reply_markup=main_keyboard())


@router.message(F.text)
async def handle_text(message: Message) -> None:
    db, ai, settings = _get_services(message)
    user = message.from_user
    if not user:
        await message.answer("Не могу определить пользователя. Попробуй ещё раз.")
        return

    text = (message.text or "").strip()
    if not text:
        await message.answer("Пустое сообщение — пустой ответ. Напиши что-нибудь.")
        return

    if len(text) > settings.max_user_message_chars:
        await message.answer(
            f"Это слишком длинно ({len(text)} символов). "
            f"Сократи до {settings.max_user_message_chars} или разбей на части."
        )
        return

    try:
        await db.upsert_user(user.id, user.username, user.first_name)
    except Exception:
        logger.exception("DB error on upsert_user for %s", user.id)
        await message.answer("База данных приболела. Попробуй ещё раз через минуту.")
        return

    try:
        await db.add_message(user.id, "user", text)
        history = await db.get_recent_messages(user.id, settings.max_context_messages)
    except Exception:
        logger.exception("DB error while preparing history for %s", user.id)
        await message.answer("Не смог прочитать историю из базы. Попробуй ещё раз.")
        return

    # Typing indicator while waiting for AI
    typing_task = None
    try:
        async def keep_typing():
            while True:
                try:
                    await message.bot.send_chat_action(message.chat.id, "typing")
                except Exception:
                    pass
                await asyncio.sleep(4)

        typing_task = asyncio.create_task(keep_typing())

        reply = await ai.generate_reply(history)
    except Exception:
        logger.exception("Unexpected error generating reply for %s", user.id)
        reply = "Что-то пошло не так, пока я думал. Попробуй ещё раз."
    finally:
        if typing_task:
            typing_task.cancel()
            try:
                await typing_task
            except asyncio.CancelledError:
                pass

    try:
        await db.add_message(user.id, "assistant", reply)
    except Exception:
        logger.exception("DB error saving assistant reply for %s", user.id)
        # Still try to send reply to user

    try:
        await _safe_answer(message, reply)
    except TelegramBadRequest:
        logger.exception("Telegram rejected message for %s", user.id)
        await message.answer("Ответ получился странным для Telegram. Попробуй переформулировать запрос.")
    except Exception:
        logger.exception("Failed to send message to %s", user.id)


@router.message()
async def handle_non_text(message: Message) -> None:
    await message.answer(
        "Я пока понимаю только текст. Стикеры и картинки — красиво, но ответить на них словами не смогу. "
        "Напиши текстом, поболтаем.",
        reply_markup=main_keyboard(),
    )
