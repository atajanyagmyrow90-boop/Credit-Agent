"""Admin panel (/admin) and staff actions on leads and Zelle payments."""
import asyncio
import html
import json
import logging
from datetime import timedelta

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import case, func, or_, select

from config import cfg
from db import Lead, Payment, Report, Session, User, extend_subscription, utcnow
import referrals
import sources
import staff
from texts import t

log = logging.getLogger(__name__)
router = Router()


class Adm(StatesGroup):
    find = State()
    broadcast = State()


def B(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def admin_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [B("📊 Статистика", "adm:stats"), B("📍 Источники", "adm:sources")],
        [B("🔎 Найти клиента", "adm:find")],
        [B("📥 Новые лиды", "adm:leads"), B("🏦 Ожидают Zelle", "adm:zelle")],
        [B("📢 Рассылка", "adm:broadcast")],
    ])


@router.message(Command("admin"))
async def admin_start(message: Message, state: FSMContext):
    if not cfg.is_staff(message.from_user.id):
        return
    await state.clear()
    await message.answer("Админ-панель", reply_markup=admin_menu())


@router.message(Command("check_group"))
async def check_group(message: Message, bot: Bot):
    """Diagnostics for notifications: settings, rights, and a real test message to the group."""
    uid = message.from_user.id
    lines = [f"Ваш id: <code>{uid}</code> — {'✅ есть в ADMIN_IDS' if cfg.is_admin(uid) else '❌ нет в ADMIN_IDS'}",
             f"SPECIALIST_CHAT_ID: <code>{cfg.specialist_chat_id or 'не задан'}</code>",
             html.escape(await staff.self_check(bot))]
    if cfg.specialist_chat_id:
        ok = await staff.post(bot, "🧪 Проверка: бот может писать в эту группу. Это сообщение можно удалить.")
        lines.append("✅ Тестовое сообщение отправлено в группу." if ok else "❌ Тестовое сообщение в группу не прошло — подробности выше/в личке.")
    await message.answer("\n".join(lines))


@router.message(Command("myid"))
async def my_id(message: Message):
    await message.answer(f"Ваш id: <code>{message.from_user.id}</code>\nЭтот чат: <code>{message.chat.id}</code>")


@router.callback_query(F.data == "adm:stats")
async def stats(cb: CallbackQuery):
    if not cfg.is_staff(cb.from_user.id):
        return await cb.answer()
    now = utcnow()
    async with Session() as s:
        total = await s.scalar(select(func.count(User.id)))
        trial = await s.scalar(select(func.count(User.id)).where(User.trial_ends_at > now))
        paid = await s.scalar(select(func.count(User.id)).where(User.sub_until > now))
        trial_over = await s.scalar(select(func.count(User.id)).where(User.trial_ends_at <= now))
        converted = await s.scalar(select(func.count(User.id)).where(User.trial_ends_at <= now, User.ever_paid.is_(True)))
        refs = await s.scalar(select(func.count(User.id)).where(User.referred_by.is_not(None)))
        new_week = await s.scalar(select(func.count(User.id)).where(User.created_at > now - timedelta(days=7)))
        leads_new = await s.scalar(select(func.count(Lead.id)).where(Lead.status == "new"))
        leads_month = await s.scalar(select(func.count(Lead.id)).where(Lead.created_at > now - timedelta(days=30)))
        pays = (await s.execute(select(Payment.amount).where(Payment.status == "confirmed",
                                                               Payment.created_at > now - timedelta(days=30)))).scalars().all()
    revenue = sum(float(a.replace("$", "") or 0) for a in pays)
    conv = f"{converted / trial_over * 100:.1f}%" if trial_over else "—"
    await cb.message.answer(
        f"📊 <b>Статистика</b>\n"
        f"Пользователей: {total} (за 7 дней +{new_week})\n"
        f"В триале: {trial}\nПлатных активных: {paid}\n"
        f"Конверсия триал → оплата: {conv} ({converted} из {trial_over})\n"
        f"Лиды: новых {leads_new}, за 30 дней {leads_month}\n"
        f"Пришли по приглашению: {refs}\n"
        f"Оплаты за 30 дней: ${revenue:.2f} ({len(pays)} шт.)")
    await cb.answer()


@router.callback_query(F.data == "adm:sources")
@router.message(Command("sources"))
async def sources_stats(event, bot: Bot):
    """Funnel by source: users -> accepted terms -> leads -> paid."""
    uid = event.from_user.id
    message = event.message if isinstance(event, CallbackQuery) else event
    if not cfg.is_staff(uid):
        return
    async with Session() as s:
        raw = (await s.execute(
            select(User.source, func.count(User.id), func.count(User.accepted_terms_at),
                   func.sum(case((User.ever_paid.is_(True), 1), else_=0)))
            .group_by(User.source))).all()
        raw_leads = (await s.execute(
            select(User.source, func.count(func.distinct(Lead.user_id)))
            .join(User, User.id == Lead.user_id).group_by(User.source))).all()
    # users without a tag (and those from before tracking) are "direct"; merged in Python, not in SQL
    merged = {}
    for tag, users, accepted, paid in raw:
        m = merged.setdefault(tag or "direct", [0, 0, 0])
        m[0] += users; m[1] += accepted; m[2] += paid or 0
    rows = [(tag, *v) for tag, v in merged.items()]
    lead_rows = {}
    for tag, n in raw_leads:
        lead_rows[tag or "direct"] = lead_rows.get(tag or "direct", 0) + n
    lead_rows = list(lead_rows.items())
    leads = {k: v for k, v in lead_rows}
    me = await bot.get_me()
    lines = ["📍 <b>Источники клиентов</b>", "пришли → приняли условия → оставили заявку → оплатили", ""]
    for tag, users, accepted, paid in sorted(rows, key=lambda r: -r[1]):
        lines.append(f"<b>{html.escape(sources.label(tag))}</b>: {users} → {accepted} → {leads.get(tag, 0)} → {paid or 0}")
    if not rows:
        lines.append("Пока нет пользователей.")
    lines += ["", "<b>Ссылки с метками:</b>",
              f"Instagram: <code>https://t.me/{me.username}?start=ig</code>",
              f"Telegram-канал: <code>https://t.me/{me.username}?start=tg</code>",
              "Любая своя метка (латиница/цифры): <code>?start=tiktok</code>, <code>?start=ig_reels</code> и т.п. — появится в списке сама."]
    await message.answer("\n".join(lines), disable_web_page_preview=True)
    if isinstance(event, CallbackQuery):
        await event.answer()


# ---------- find client ----------

@router.callback_query(F.data == "adm:find")
async def find_ask(cb: CallbackQuery, state: FSMContext):
    if not cfg.is_staff(cb.from_user.id):
        return await cb.answer()
    await state.set_state(Adm.find)
    await cb.message.answer("Введите Telegram id, @username, имя или телефон:")
    await cb.answer()


@router.message(Adm.find)
async def find_do(message: Message, state: FSMContext):
    await state.clear()
    q = (message.text or "").strip().lstrip("@")
    async with Session() as s:
        cond = [User.username.ilike(f"%{q}%"), User.full_name.ilike(f"%{q}%"), User.phone.ilike(f"%{q}%")]
        if q.isdigit():
            cond.append(User.id == int(q))
        users = (await s.execute(select(User).where(or_(*cond)).limit(10))).scalars().all()
    if not users:
        return await message.answer("Не найдено.", reply_markup=admin_menu())
    kb = InlineKeyboardMarkup(inline_keyboard=[[B(f"{u.full_name or u.id} @{u.username or '—'}", f"adm_u:{u.id}")] for u in users])
    await message.answer("Результаты:", reply_markup=kb)


async def user_card(uid: int) -> tuple[str, InlineKeyboardMarkup]:
    async with Session() as s:
        u = await s.get(User, uid)
        pays = (await s.execute(select(Payment).where(Payment.user_id == uid).order_by(Payment.id.desc()).limit(5))).scalars().all()
        leads = await s.scalar(select(func.count(Lead.id)).where(Lead.user_id == uid))
    now = utcnow()
    if u.sub_until and u.sub_until > now:
        access = f"подписка до {u.sub_until:%Y-%m-%d} ({u.sub_plan})"
    elif u.trial_ends_at > now:
        access = f"триал до {u.trial_ends_at:%Y-%m-%d}"
    else:
        access = "нет доступа"
    pay_lines = "\n".join(f"  {p.created_at:%Y-%m-%d} {p.method} {p.amount} {p.status}" for p in pays) or "  —"
    text = (f"👤 <b>{html.escape(u.full_name or '')}</b> @{html.escape(u.username or '—')}\n"
            f"id <code>{u.id}</code> | язык {u.lang} | тел. {html.escape(u.phone or '—')}\n"
            f"С нами с {u.created_at:%Y-%m-%d} · источник: {html.escape(sources.label(u.source))}\nДоступ: {access}\n"
            f"Stripe подписка: {'да' if u.stripe_subscription_id else 'нет'}\n"
            f"Цель: {html.escape(u.goal or '—')}\nЛидов: {leads}\n"
            f"{'⛔ Заблокирован' if u.blocked else ''}\nПлатежи:\n{pay_lines}")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [B("+30 дней", f"adm_ext:{uid}:30"), B("+365 дней", f"adm_ext:{uid}:365")],
        [B("Забрать доступ", f"adm_revoke:{uid}"), B("Разблокировать" if u.blocked else "Заблокировать", f"adm_block:{uid}")],
    ])
    return text, kb


@router.callback_query(F.data.startswith("adm_u:"))
async def open_user(cb: CallbackQuery):
    if not cfg.is_staff(cb.from_user.id):
        return await cb.answer()
    text, kb = await user_card(int(cb.data.split(":")[1]))
    await cb.message.answer(text, reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("adm_ext:"))
async def ext_user(cb: CallbackQuery, bot: Bot):
    if not cfg.is_admin(cb.from_user.id):
        return await cb.answer("Только для админов", show_alert=True)
    _, uid, days = cb.data.split(":")
    async with Session() as s:
        u = await s.get(User, int(uid))
        until = extend_subscription(u, int(days), "yearly" if int(days) >= 365 else "monthly")
        s.add(Payment(user_id=u.id, method="manual", plan=u.sub_plan, amount="$0", status="confirmed",
                      confirmed_by=cb.from_user.id, reference=f"+{days}d by admin"))
        await s.commit()
    try:
        await bot.send_message(u.id, t(u.lang, "zelle_ok", date=f"{until:%Y-%m-%d}"))
    except Exception:
        pass
    text, kb = await user_card(int(uid))
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer(f"Продлено до {until:%Y-%m-%d}")


@router.callback_query(F.data.startswith("adm_revoke:"))
async def revoke(cb: CallbackQuery):
    if not cfg.is_admin(cb.from_user.id):
        return await cb.answer("Только для админов", show_alert=True)
    uid = int(cb.data.split(":")[1])
    async with Session() as s:
        u = await s.get(User, uid)
        u.sub_until = utcnow()
        u.trial_ends_at = min(u.trial_ends_at, utcnow())
        await s.commit()
    text, kb = await user_card(uid)
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer("Доступ закрыт")


@router.callback_query(F.data.startswith("adm_block:"))
async def block(cb: CallbackQuery):
    if not cfg.is_admin(cb.from_user.id):
        return await cb.answer("Только для админов", show_alert=True)
    uid = int(cb.data.split(":")[1])
    async with Session() as s:
        u = await s.get(User, uid)
        u.blocked = not u.blocked
        await s.commit()
    text, kb = await user_card(uid)
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer()


# ---------- leads ----------

async def send_lead_report(bot, lead_id: int, to_user: int) -> str:
    """Sends the client's shared report to one staff member's private chat. Returns a status for the button answer."""
    from aiogram.types import InputMediaPhoto
    async with Session() as s:
        lead = await s.get(Lead, lead_id)
        rep = await s.get(Report, lead.report_id) if lead and lead.report_id else None
    if not rep or not rep.source_file_ids:
        return "none"
    ids = json.loads(rep.source_file_ids)
    head = (f"📎 Отчёт клиента по лиду #{lead_id} ({'PDF' if rep.source_kind == 'pdf' else 'скриншоты'}, "
            f"загружен {rep.created_at:%Y-%m-%d}). Конфиденциально: не пересылайте его в общие чаты.")
    try:
        await bot.send_message(to_user, head)
        if rep.source_kind == "pdf":
            for fid in ids:
                await bot.send_document(to_user, fid)
        elif len(ids) == 1:
            await bot.send_photo(to_user, ids[0])
        else:
            await bot.send_media_group(to_user, [InputMediaPhoto(media=f) for f in ids[:10]])
        return "sent"
    except Exception as e:
        log.warning("report to %s failed: %s", to_user, e)
        return "blocked"

@router.callback_query(F.data == "adm:leads")
async def leads(cb: CallbackQuery):
    if not cfg.is_staff(cb.from_user.id):
        return await cb.answer()
    async with Session() as s:
        rows = (await s.execute(select(Lead).where(Lead.status != "closed").order_by(Lead.id.desc()).limit(15))).scalars().all()
    if not rows:
        await cb.message.answer("Открытых лидов нет.")
        return await cb.answer()
    for l in rows:
        row = [B("🙋 Беру", f"adm_lead_take:{l.id}"), B("✅ Закрыть", f"adm_lead_close:{l.id}"), B("👤 Клиент", f"adm_u:{l.user_id}")]
        rows = [row] + ([[B("📎 Отчёт", f"adm_lead_report:{l.id}")]] if l.report_id else [])
        kb = InlineKeyboardMarkup(inline_keyboard=rows)
        await cb.message.answer(
            f"#{l.id} [{l.status}] {l.created_at:%Y-%m-%d} {html.escape(l.category or '')}\n"
            f"Тел.: {html.escape(l.phone or '—')} | {html.escape(l.best_time or '')}\n{html.escape(l.problem[:400])}",
            reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("adm_lead_take:") | F.data.startswith("adm_lead_close:"))
async def lead_action(cb: CallbackQuery):
    if not cfg.is_staff(cb.from_user.id):
        return await cb.answer("Нет доступа", show_alert=True)
    action, lid = cb.data.split(":")
    async with Session() as s:
        lead = await s.get(Lead, int(lid))
        first_take = action == "adm_lead_take" and lead.status == "new"
        if action == "adm_lead_take":
            lead.status, lead.taken_by, lead.taken_at = "in_work", cb.from_user.id, utcnow()
        else:
            lead.status = "closed"
        client = await s.get(User, lead.user_id)
        await s.commit()
    report_status = None
    if action == "adm_lead_take" and lead.report_id:
        report_status = await send_lead_report(cb.bot, lead.id, cb.from_user.id)
    if first_take and client:
        try:
            await cb.bot.send_message(client.id, t(client.lang, "lead_taken", id=lead.id,
                                                    name=html.escape(cb.from_user.first_name or ""),
                                                    time=html.escape(lead.best_time or "—")))
        except Exception:
            pass
    who = cb.from_user.full_name
    note = f"\n\n➡️ {'В работе у' if action == 'adm_lead_take' else 'Закрыт:'} {html.escape(who)}"
    try:
        if cb.message.text:
            await cb.message.edit_text(cb.message.html_text + note, reply_markup=cb.message.reply_markup if action == "adm_lead_take" else None)
    except Exception:
        pass
    if report_status == "blocked":
        return await cb.answer("Взято. Чтобы получить отчёт клиента, откройте личный чат с ботом, нажмите /start "
                               "и затем «📎 Отчёт» в /admin → Новые лиды.", show_alert=True)
    if report_status == "sent":
        return await cb.answer("Взято. Отчёт клиента отправлен вам в личку с ботом.", show_alert=True)
    await cb.answer("Готово")


@router.callback_query(F.data.startswith("adm_lead_report:"))
async def lead_report_again(cb: CallbackQuery):
    if not cfg.is_staff(cb.from_user.id):
        return await cb.answer("Нет доступа", show_alert=True)
    status = await send_lead_report(cb.bot, int(cb.data.split(":")[1]), cb.from_user.id)
    msg = {"sent": "Отчёт отправлен вам в личку с ботом.", "none": "Клиент не передавал отчёт по этой заявке.",
           "blocked": "Не могу написать вам в личку: откройте чат с ботом и нажмите /start."}[status]
    await cb.answer(msg, show_alert=True)


# ---------- Zelle confirmations ----------

@router.callback_query(F.data == "adm:zelle")
async def zelle_list(cb: CallbackQuery):
    if not cfg.is_staff(cb.from_user.id):
        return await cb.answer()
    async with Session() as s:
        rows = (await s.execute(select(Payment).where(Payment.method == "zelle", Payment.status == "pending")
                                .order_by(Payment.id))).scalars().all()
    if not rows:
        await cb.message.answer("Нет платежей на проверке.")
        return await cb.answer()
    for p in rows:
        kb = InlineKeyboardMarkup(inline_keyboard=[[B("✅ Получены", f"adm_zelle_ok:{p.id}"), B("❌ Нет", f"adm_zelle_no:{p.id}")]])
        await cb.message.answer(f"Zelle #{p.id} от id <code>{p.user_id}</code>, {p.amount}, код TG{p.user_id}\n"
                                f"{html.escape(p.reference or '')}", reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("adm_zelle_ok:") | F.data.startswith("adm_zelle_no:"))
async def zelle_decide(cb: CallbackQuery, bot: Bot):
    if not cfg.is_staff(cb.from_user.id):
        return await cb.answer("Нет доступа", show_alert=True)
    action, pid = cb.data.split(":")
    async with Session() as s:
        p = await s.get(Payment, int(pid))
        if p.status != "pending":
            return await cb.answer(f"Уже обработан: {p.status}", show_alert=True)
        u = await s.get(User, p.user_id)
        first_payment = not u.ever_paid
        if action == "adm_zelle_ok":
            p.status = "confirmed"
            until = extend_subscription(u, 365, "yearly")
            msg = t(u.lang, "zelle_ok", date=f"{until:%Y-%m-%d}")
            note = f"\n\n✅ Подтвердил {html.escape(cb.from_user.full_name)}. Подписка до {until:%Y-%m-%d}."
        else:
            p.status = "rejected"
            msg = t(u.lang, "zelle_rejected")
            note = f"\n\n❌ Отклонил {html.escape(cb.from_user.full_name)}."
        p.confirmed_by = cb.from_user.id
        await s.commit()
    try:
        await bot.send_message(u.id, msg)
    except Exception:
        pass
    if action == "adm_zelle_ok" and first_payment:
        await referrals.reward_referrer(bot, u.id)
    try:
        if cb.message.caption is not None:
            await cb.message.edit_caption(caption=(cb.message.html_text + note)[:1024])
        else:
            await cb.message.edit_text(cb.message.html_text + note)
    except Exception:
        pass
    await cb.answer("Готово")


# ---------- broadcast ----------

@router.callback_query(F.data == "adm:broadcast")
async def bc_ask(cb: CallbackQuery, state: FSMContext):
    if not cfg.is_admin(cb.from_user.id):
        return await cb.answer("Только для админов", show_alert=True)
    await state.set_state(Adm.broadcast)
    await cb.message.answer("Пришлите текст рассылки для всех пользователей (или /cancel):")
    await cb.answer()


@router.message(Adm.broadcast)
async def bc_send(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    if not cfg.is_admin(message.from_user.id):
        return
    async with Session() as s:
        ids = (await s.execute(select(User.id).where(User.blocked.is_(False)))).scalars().all()
    ok = 0
    for uid in ids:
        try:
            await bot.copy_message(uid, message.chat.id, message.message_id)
            ok += 1
        except Exception:
            pass
        await asyncio.sleep(0.05)
    await message.answer(f"Отправлено: {ok} из {len(ids)}")
