"""Background jobs: trial notices, statement-date reminders, monthly report nudges."""
import asyncio
import calendar
import logging
from datetime import date, timedelta

from sqlalchemy import select

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import alerts
import insights
from db import Lead, Reminder, Session, User, has_access, last_report, score_history, utcnow
from config import cfg
from texts import t

log = logging.getLogger(__name__)


def next_statement(day: int, today: date) -> date:
    def clamp(y, m):
        return date(y, m, min(day, calendar.monthrange(y, m)[1]))
    d = clamp(today.year, today.month)
    if d < today:
        y, m = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        d = clamp(y, m)
    return d


async def _send(bot, uid, text):
    try:
        await bot.send_message(uid, text)
    except Exception:
        pass
    await asyncio.sleep(0.05)


async def tick(bot) -> None:
    now = utcnow()
    today = now.date()
    async with Session() as s:
        # trial notices
        users = (await s.execute(select(User).where(User.blocked.is_(False), User.ever_paid.is_(False)))).scalars().all()
        for u in users:
            left = u.trial_ends_at - now
            if timedelta(0) < left <= timedelta(days=3) and not u.trial_notice_3d:
                u.trial_notice_3d = True
                await _send(bot, u.id, t(u.lang, "trial_3d"))
            elif left <= timedelta(0) and not u.trial_notice_end and not has_access(u):
                u.trial_notice_end = True
                await _send(bot, u.id, t(u.lang, "trial_end"))
        await s.commit()

        # statement reminders: send once, 3 days before, after 14:00 UTC (morning in the US)
        if now.hour >= 14:
            rems = (await s.execute(select(Reminder))).scalars().all()
            for r in rems:
                if r.last_sent == today.isoformat():
                    continue
                if (next_statement(r.day_of_month, today) - today).days != 3:
                    continue
                u = await s.get(User, r.user_id)
                if not u or u.blocked or not has_access(u):
                    continue
                r.last_sent = today.isoformat()
                await _send(bot, u.id, t(u.lang, "remind_msg", card=r.card_name))
            await s.commit()

            # monthly nudge to upload a fresh report
            users = (await s.execute(select(User).where(User.last_report_at.is_not(None), User.blocked.is_(False)))).scalars().all()
            for u in users:
                if not has_access(u) or now - u.last_report_at < timedelta(days=30):
                    continue
                if u.last_nudge_at and now - u.last_nudge_at < timedelta(days=30):
                    continue
                u.last_nudge_at = now
                await _send(bot, u.id, t(u.lang, "nudge_report"))
            await s.commit()

    await lead_followups(bot, now)

    if now.weekday() == 0 and now.hour >= 14:
        await send_digests(bot, now)


def _range(spec: str, default: tuple[int, int]) -> tuple[int, int]:
    try:
        a, b = (int(x) for x in spec.split("-"))
        return a, b
    except Exception:
        return default


def in_work_hours(now_utc) -> bool:
    from datetime import timezone
    from zoneinfo import ZoneInfo
    try:
        local = now_utc.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(cfg.work_tz))
    except Exception:
        local = now_utc
    h1, h2 = _range(cfg.work_hours, (9, 19))
    d1, d2 = _range(cfg.work_days, (1, 6))
    return d1 <= local.isoweekday() <= d2 and h1 <= local.hour < h2


async def lead_followups(bot, now) -> int:
    """Remind the group about untaken leads; escalate to admins later. Only during working hours."""
    if not cfg.specialist_chat_id or not in_work_hours(now):
        return 0
    sla = timedelta(minutes=cfg.lead_sla_minutes)
    sent = 0
    async with Session() as s:
        leads = (await s.execute(select(Lead).where(Lead.status == "new"))).scalars().all()
        for lead in leads:
            age = now - lead.created_at
            mins = int(age.total_seconds() // 60)
            if lead.sla_level == 0 and age >= sla:
                lead.sla_level = 1
                kb = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="🙋 Беру в работу", callback_data=f"adm_lead_take:{lead.id}")]])
                try:
                    await bot.send_message(cfg.specialist_chat_id,
                                           f"⏰ Лид #{lead.id} ждёт уже {mins} мин. Тел.: {lead.phone or '—'}, "
                                           f"удобное время: {lead.best_time or '—'}", reply_markup=kb, parse_mode=None)
                    sent += 1
                except Exception:
                    pass
            elif lead.sla_level == 1 and age >= sla * 4:
                lead.sla_level = 2
                for uid in cfg.admin_ids:
                    try:
                        await bot.send_message(uid, f"🚨 Лид #{lead.id} никто не взял уже {mins // 60} ч {mins % 60} мин. "
                                                    f"Откройте /admin → Новые лиды.", parse_mode=None)
                        sent += 1
                    except Exception:
                        pass
        await s.commit()
    return sent


async def send_digests(bot, now) -> int:
    """Monday digests, from 14:00 UTC (morning in the US). Returns how many were sent."""
    sent = 0
    today = now.date()
    async with Session() as s:
        users = (await s.execute(select(User).where(User.blocked.is_(False), User.digest_off.is_not(True)))).scalars().all()
        for u in users:
            if not has_access(u):
                continue
            if u.last_digest_at and now - u.last_digest_at < timedelta(days=6):
                continue
            rep = await last_report(s, u.id)
            scores = await score_history(s, u.id)
            rems = (await s.execute(select(Reminder).where(Reminder.user_id == u.id))).scalars().all()
            text = insights.weekly_digest(u.lang, u.goal, insights.report_dict(rep), u.last_report_at,
                                          scores, rems, today, next_statement)
            u.last_digest_at = now
            if not text:
                continue
            kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(u.lang, "btn_digest_off"), callback_data="digest:off")]])
            try:
                await bot.send_message(u.id, text, reply_markup=kb, parse_mode=None)
                sent += 1
            except Exception:
                pass
            await asyncio.sleep(0.05)
        await s.commit()
    return sent


async def run_scheduler(bot, every_seconds: int = 600) -> None:
    while True:
        try:
            await tick(bot)
        except Exception as e:
            log.exception("scheduler tick failed")
            alerts.report(e, "планировщик")
        await asyncio.sleep(every_seconds)
