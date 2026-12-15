import asyncio
import logging
from typing import List, Dict

from openai import AsyncOpenAI, APIConnectionError, APITimeoutError, AuthenticationError, BadRequestError, NotFoundError, RateLimitError

from prompts import SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class AIService:
    def __init__(self, api_key: str, model: str, max_reply_tokens: int = 700):
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1",
            timeout=30.0,
        )
        self.model = model
        self.max_reply_tokens = max_reply_tokens

    async def generate_reply(self, messages: List[Dict[str, str]]) -> str:
        payload = [{"role": "system", "content": SYSTEM_PROMPT}] + messages

        last_error: Exception | None = None
        for attempt in range(2):
            try:
                response = await self.client.chat.completions.create(
                    model=self.model,
                    messages=payload,
                    temperature=0.8,
                    max_tokens=self.max_reply_tokens,
                )
                message = response.choices[0].message
                content = (message.content or "").strip()
                if not content:
                    # Some models may return reasoning-only output when token budget is exhausted.
                    reasoning = getattr(message, "reasoning", None)
                    finish = getattr(response.choices[0], "finish_reason", None)
                    if reasoning and not content:
                        logger.warning("Model returned reasoning-only output (finish=%s, model=%s)", finish, self.model)
                        return "Модель ушла в свои мысли и не выдала ответ. Попробуй ещё раз или смени GROQ_MODEL в .env."
                    return "Я что-то завис и выдал пустоту. Давай ещё раз, переформулируй."
                return content
            except AuthenticationError:
                logger.error("Groq authentication failed")
                return "Ключ Groq не принимается. Проверь GROQ_API_KEY в .env."
            except NotFoundError:
                logger.error("Groq model not found: %s", self.model)
                return (
                    f"Модель '{self.model}' не найдена или больше не доступна. "
                    "Поменяй GROQ_MODEL в .env на актуальную."
                )
            except BadRequestError as e:
                msg = str(e).lower()
                if "model" in msg and ("not found" in msg or "decommission" in msg or "does not exist" in msg):
                    logger.error("Groq model error: %s", e)
                    return (
                        f"С моделью '{self.model}' беда (не поддерживается). "
                        "Проверь GROQ_MODEL в .env."
                    )
                logger.exception("Groq bad request")
                return "Groq не принял запрос. Попробуй переформулировать сообщение."
            except RateLimitError:
                logger.warning("Groq rate limit hit")
                return "Слишком много запросов к Groq, лимит упёрся. Подожди чуть-чуть и попробуй снова."
            except (APITimeoutError, asyncio.TimeoutError):
                last_error = None
                logger.warning("Groq timeout, attempt %s", attempt + 1)
                if attempt == 0:
                    await asyncio.sleep(1)
                    continue
                return "Groq тупит по таймауту. Дай ему секунду и попробуй ещё раз."
            except APIConnectionError as e:
                last_error = e
                logger.warning("Groq connection error, attempt %s: %s", attempt + 1, e)
                if attempt == 0:
                    await asyncio.sleep(1)
                    continue
                return "Не могу достучаться до Groq. Проверь интернет или попробуй позже."
            except Exception:
                logger.exception("Unexpected AI error")
                return "У меня что-то сломалось на стороне AI. Попробуй ещё раз чуть позже."

        if last_error:
            logger.error("Groq connection failed after retries: %s", last_error)
        return "Не получилось получить ответ от AI. Попробуй ещё раз."
