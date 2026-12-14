"""Operational alerts to admins (OpenAI balance, bad keys, Stripe errors...). At most one per kind per hour."""
import asyncio
import logging
import time

from config import cfg

log = logging.getLogger(__name__)
BOT = None  # set in main.py
_last: dict[str, float] = {}
COOLDOWN = 3600


def describe(exc: Exception) -> tuple[str, str]:
    """(kind, human text in Russian) for an exception."""
    name = type(exc).__name__
    text = str(exc)
    low = text.lower()
    if "insufficient_quota" in low or "exceeded your current quota" in low:
        return "openai_quota", "Закончился баланс OpenAI API. Пополните: platform.openai.com → Settings → Billing."
    if name == "AuthenticationError" or "invalid_api_key" in low or "incorrect api key" in low:
        return "openai_key", "Неверный ключ OpenAI (OPENAI_API_KEY). Создайте новый ключ и замените переменную в Railway."
    if name == "NotFoundError" or "model_not_found" in low:
        return "openai_model", f"Модель OpenAI недоступна ({cfg.openai_model} / {cfg.openai_report_model}). Проверьте OPENAI_MODEL."
    if name == "RateLimitError":
        return "openai_rate", "OpenAI ограничивает частоту запросов (rate limit). Если повторяется — поднимите лимиты аккаунта."
    if name in ("APIConnectionError", "APITimeoutError"):
        return "openai_conn", "Нет связи с OpenAI (сеть или сбой на их стороне)."
    if "stripe" in type(exc).__module__.lower():
        return "stripe", f"Ошибка Stripe: {text[:300]}"
    return f"other_{name}", f"Ошибка {name}: {text[:300]}"


async def _send(text: str) -> None:
    if BOT is None:
        return
    for uid in cfg.admin_ids:
        try:
            await BOT.send_message(uid, text, parse_mode=None)
        except Exception:
            pass


def report(exc: Exception, where: str = "") -> None:
    """Fire-and-forget admin alert, rate-limited per error kind."""
    try:
        kind, text = describe(exc)
        now = time.monotonic()
        if now - _last.get(kind, -COOLDOWN) < COOLDOWN:
            return
        _last[kind] = now
        suffix = f"\n(где: {where})" if where else ""
        text = "🚨 " + text
        asyncio.get_running_loop().create_task(_send(text + suffix + "\nКлиенты сейчас видят «не получилось получить ответ»."
                                                     if kind.startswith("openai") else text + suffix))
    except Exception:
        log.exception("alert failed")


def notify(kind: str, text: str) -> None:
    """Plain rate-limited admin notice (not from an exception)."""
    now = time.monotonic()
    if now - _last.get(kind, -COOLDOWN) < COOLDOWN:
        return
    _last[kind] = now
    try:
        asyncio.get_running_loop().create_task(_send(text))
    except RuntimeError:
        pass
