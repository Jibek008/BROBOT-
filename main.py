import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramUnauthorizedError, TelegramNetworkError

from config import load_settings
from database import Database
from ai import AIService
from handlers import router


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("brobot.log", encoding="utf-8"),
        ],
    )
    # Reduce noise from libraries
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


async def main() -> None:
    setup_logging()
    logger = logging.getLogger("brobot")

    try:
        settings = load_settings()
    except ValueError as e:
        logger.error("Ошибка конфигурации: %s", e)
        print(f"\n[ОШИБКА КОНФИГУРАЦИИ] {e}\n")
        print("Открой файл .env и заполни TELEGRAM_BOT_TOKEN и GROQ_API_KEY.")
        return

    db = Database()
    try:
        await db.connect()
        logger.info("База данных подключена")
    except Exception as e:
        logger.exception("Не удалось подключить базу данных")
        print(f"\n[ОШИБКА БД] Не удалось открыть SQLite: {e}\n")
        return

    ai = AIService(
        api_key=settings.groq_api_key,
        model=settings.groq_model,
        max_reply_tokens=settings.max_reply_tokens,
    )

    bot = Bot(token=settings.telegram_bot_token)

    # Make services available to handlers
    bot.db = db  # type: ignore[attr-defined]
    bot.ai = ai  # type: ignore[attr-defined]
    bot.settings = settings  # type: ignore[attr-defined]

    dp = Dispatcher()
    dp.include_router(router)

    # Quick sanity check for Groq model on startup (non-fatal)
    try:
        test = await ai.client.models.retrieve(settings.groq_model)
        logger.info("Groq модель доступна: %s", getattr(test, "id", settings.groq_model))
    except Exception as e:
        logger.warning("Не удалось подтвердить доступность модели Groq '%s': %s", settings.groq_model, e)
        print(
            f"\n[ПРЕДУПРЕЖДЕНИЕ] Не удалось проверить модель Groq '{settings.groq_model}'. "
            "Бот всё равно запустится, но если модель недоступна — ответы будут с ошибкой. "
            "Проверь GROQ_MODEL в .env.\n"
        )

    logger.info("BROBOT запускается...")
    print("BROBOT запущен. Нажми Ctrl+C для остановки.")

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    except TelegramUnauthorizedError:
        logger.error("Неверный Telegram токен")
        print("\n[ОШИБКА] Telegram не принял токен. Проверь TELEGRAM_BOT_TOKEN в .env.\n")
    except TelegramNetworkError as e:
        logger.error("Ошибка сети Telegram: %s", e)
        print(f"\n[ОШИБКА СЕТИ] Не удалось подключиться к Telegram: {e}\n")
    except asyncio.CancelledError:
        pass
    except KeyboardInterrupt:
        logger.info("Остановка по Ctrl+C")
    finally:
        await bot.session.close()
        await db.close()
        logger.info("BROBOT остановлен")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
