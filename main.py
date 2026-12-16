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
        logger.error("?????? ????????????: %s", e)
        print(f"\n[?????? ????????????] {e}\n")
        print("?????? ???? .env ? ??????? TELEGRAM_BOT_TOKEN ? GROQ_API_KEY.")
        return

    db = Database()
    try:
        await db.connect()
        logger.info("???? ?????? ??????????")
    except Exception as e:
        logger.exception("?? ??????? ?????????? ???? ??????")
        print(f"\n[?????? ??] ?? ??????? ??????? SQLite: {e}\n")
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

    logger.info("BROBOT ???????????...")
    print("BROBOT ???????. ????? Ctrl+C ??? ?????????.")

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    except TelegramUnauthorizedError:
        logger.error("???????? Telegram ?????")
        print("\n[??????] Telegram ?? ?????? ?????. ??????? TELEGRAM_BOT_TOKEN ? .env.\n")
    except TelegramNetworkError as e:
        logger.error("?????? ???? Telegram: %s", e)
        print(f"\n[?????? ????] ?? ??????? ???????????? ? Telegram: {e}\n")
    except asyncio.CancelledError:
        pass
    except KeyboardInterrupt:
        logger.info("??????????? ?? Ctrl+C")
    finally:
        await bot.session.close()
        await db.close()
        logger.info("BROBOT ??????????")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
