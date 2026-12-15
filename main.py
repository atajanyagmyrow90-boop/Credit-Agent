"""Entry point: Telegram polling + web server for Stripe webhooks + scheduler."""
import asyncio
import logging

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, Message
from aiohttp import web

import alerts
import staff
import handlers_admin
import handlers_user
from config import cfg
from db import init_db
from payments import make_web_app
from scheduler import run_scheduler
from texts import all_variants

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("main")

MENU_BUTTONS = set().union(*(all_variants(k) for k in (
    "btn_ask", "btn_report", "btn_ready", "btn_quick", "btn_score", "btn_plan", "btn_goal", "btn_remind", "btn_business", "btn_specialist", "btn_sub", "btn_lang")))


class ResetStateOnMenu(BaseMiddleware):
    """Pressing a main-menu button always leaves any half-finished form."""

    async def __call__(self, handler, event: Message, data):
        if isinstance(event, Message) and event.text in MENU_BUTTONS:
            state = data.get("state")
            if state:
                await state.clear()
        return await handler(event, data)


async def main() -> None:
    if not cfg.bot_token:
        raise SystemExit("BOT_TOKEN is not set")
    await init_db()
    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    alerts.BOT = bot
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.outer_middleware(ResetStateOnMenu())
    @dp.errors()
    async def on_error(event):
        """Any unhandled error in a handler: log it and alert the admins (rate-limited), instead of silence."""
        exc = event.exception
        log.exception("handler error", exc_info=exc)
        upd = event.update
        what = ""
        if upd.message and upd.message.text:
            what = f"сообщение «{upd.message.text[:40]}»"
        elif upd.callback_query:
            what = f"кнопка «{(upd.callback_query.data or '')[:40]}»"
        alerts.report(exc, f"обработка: {what}" if what else "обработка обновления")
        return True

    dp.include_router(handlers_admin.router)  # admin first: its states must win
    dp.include_router(handlers_user.router)

    await bot.set_my_commands([
        BotCommand(command="start", description="Start / Начать"),
        BotCommand(command="menu", description="Menu / Меню"),
        BotCommand(command="check", description="Quick assessment / Быстрая оценка"),
        BotCommand(command="subscription", description="Subscription / Подписка"),
        BotCommand(command="language", description="Language / Язык"),
        BotCommand(command="digest", description="Weekly digest on / Включить сводки"),
        BotCommand(command="invite", description="Invite a friend / Пригласить друга"),
        BotCommand(command="terms", description="Terms / Условия"),
        BotCommand(command="delete_me", description="Delete my data / Удалить мои данные"),
        BotCommand(command="cancel", description="Cancel / Отмена"),
    ])

    runner = web.AppRunner(make_web_app(bot))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", cfg.port).start()
    log.info("Web server on port %s", cfg.port)

    asyncio.create_task(run_scheduler(bot))
    try:
        report = await staff.self_check(bot)
        log.info("Startup check:\n%s", report)
        await staff.to_admins(bot, "🔄 Бот запущен. Проверка уведомлений:\n" + report, parse_mode=None)
    except Exception:
        log.exception("startup check failed")
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
