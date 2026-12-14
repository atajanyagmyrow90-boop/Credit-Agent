"""Background jobs: trial notices, statement-date reminders, monthly report nudges."""
import asyncio
import calendar
import logging
from datetime import date, timedelta

from sqlalchemy import select

from db import Reminder, Session, User, has_access, utcnow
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


async def run_scheduler(bot, every_seconds: int = 1800) -> None:
    while True:
        try:
            await tick(bot)
        except Exception:
            log.exception("scheduler tick failed")
        await asyncio.sleep(every_seconds)
