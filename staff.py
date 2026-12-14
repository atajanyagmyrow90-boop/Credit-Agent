"""Everything posted to specialists goes through here: the group first, admins as copy or fallback,
and a clear admin alert (with the fix) when the group can't be reached."""
import logging

from aiogram.exceptions import TelegramMigrateToChat

import alerts
from config import cfg

log = logging.getLogger(__name__)


def explain(err: Exception) -> str:
    low = str(err).lower()
    if "chat not found" in low:
        return ("группа не найдена. Проверьте SPECIALIST_CHAT_ID: напишите /myid прямо в группе и скопируйте число "
                "«Этот чат» целиком, вместе с минусом (обычно начинается с -100). Бот должен быть добавлен в группу.")
    if "kicked" in low or "not a member" in low or "bot was blocked" in low:
        return "бота удалили из группы. Добавьте его обратно в группу специалистов."
    if "not enough rights" in low or "have no rights" in low or "need administrator rights" in low:
        return "у бота нет права писать в группе. Разрешите ему отправлять сообщения (или сделайте администратором группы)."
    if "unauthorized" in low:
        return "неверный BOT_TOKEN."
    return f"{type(err).__name__}: {str(err)[:200]}"


async def _send(bot, chat_id, text, reply_markup=None, photo=None, document=None, parse_mode="HTML"):
    if photo:
        return await bot.send_photo(chat_id, photo, caption=text[:1024], reply_markup=reply_markup, parse_mode=parse_mode)
    if document:
        return await bot.send_document(chat_id, document, caption=text[:1024], reply_markup=reply_markup, parse_mode=parse_mode)
    return await bot.send_message(chat_id, text[:4096], reply_markup=reply_markup, parse_mode=parse_mode)


async def to_admins(bot, text, reply_markup=None, photo=None, document=None, parse_mode="HTML") -> int:
    sent = 0
    for uid in cfg.admin_ids:
        try:
            await _send(bot, uid, text, reply_markup, photo, document, parse_mode)
            sent += 1
        except Exception as e:
            log.warning("admin %s unreachable (did they press /start in the bot?): %s", uid, e)
    return sent


async def post(bot, text, reply_markup=None, photo=None, document=None, copy_to_admins=False, parse_mode="HTML",
               chat_id: int | None = None) -> bool:
    """Post to the specialists' group. Returns True if the group got it.
    Admins get a copy when copy_to_admins, and always when the group failed (so nothing is lost)."""
    ok = False
    chat = chat_id or cfg.specialist_chat_id
    if chat:
        try:
            await _send(bot, chat, text, reply_markup, photo, document, parse_mode)
            ok = True
        except TelegramMigrateToChat as e:
            # The group became a supergroup and got a new id: use it now, ask admins to update the variable
            var = "SPECIALIST_CHAT_ID"
            if chat == cfg.specialist_chat_id:
                cfg.specialist_chat_id = e.migrate_to_chat_id
            else:
                cfg.business_chat_id, var = e.migrate_to_chat_id, "BUSINESS_CHAT_ID"
            alerts.notify("group_migrated", f"⚠️ Группа сменила id (стала супергруппой). Новый id: "
                                            f"{e.migrate_to_chat_id}. Замените {var} в Railway на это число.")
            try:
                await _send(bot, e.migrate_to_chat_id, text, reply_markup, photo, document, parse_mode)
                ok = True
            except Exception as e2:
                alerts.notify("group_fail", f"🚨 Не могу написать в группу специалистов: {explain(e2)}")
        except Exception as e:
            log.exception("group post failed")
            alerts.notify("group_fail", f"🚨 Не могу написать в группу специалистов ({chat}): {explain(e)}\n"
                                        f"Пока это не исправлено, заявки и платежи приходят вам в личку.")
    else:
        alerts.notify("group_missing", "⚠️ Не задан SPECIALIST_CHAT_ID: группа специалистов не подключена, "
                                       "уведомления приходят только админам. Добавьте бота в группу, напишите там /myid "
                                       "и вставьте число в SPECIALIST_CHAT_ID в Railway.")
    if copy_to_admins or not ok:
        await to_admins(bot, text, reply_markup, photo, document, parse_mode)
    return ok


async def self_check(bot) -> str:
    """Run on startup and by /check_group: is everything set up for notifications?"""
    lines = []
    if not cfg.admin_ids:
        lines.append("❌ ADMIN_IDS не задан — оповещения о сбоях и копии заявок некому отправлять.")
    if not cfg.specialist_chat_id:
        lines.append("❌ SPECIALIST_CHAT_ID не задан — группа специалистов не подключена.")
    else:
        try:
            me = await bot.get_me()
            member = await bot.get_chat_member(cfg.specialist_chat_id, me.id)
            status = str(getattr(member.status, "value", member.status))
            if status in ("left", "kicked"):
                lines.append("❌ Бота нет в группе специалистов. Добавьте его обратно.")
            elif status == "restricted" and not getattr(member, "can_send_messages", True):
                lines.append("❌ В группе специалистов у бота нет права писать сообщения.")
            else:
                lines.append("✅ Группа специалистов подключена, бот может писать.")
        except TelegramMigrateToChat as e:
            lines.append(f"❌ Группа стала супергруппой, новый id: {e.migrate_to_chat_id}. Замените SPECIALIST_CHAT_ID.")
        except Exception as e:
            lines.append(f"❌ Группа специалистов недоступна: {explain(e)}")
    return "\n".join(lines)
