"""Client-facing handlers."""
import html
import io
import json
import logging
import re

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, Message,
                           ReplyKeyboardMarkup, ReplyKeyboardRemove)
from pypdf import PdfReader
from sqlalchemy import delete, select

import ai
from config import cfg
from db import (ChatMessage, Lead, Payment, Reminder, Report, ScoreEntry, Session, User, get_or_create_user,
                has_access, in_trial, last_report, recent_messages, score_history, take_message_quota,
                take_report_quota, utcnow)
from payments import create_checkout, create_portal, stripe_enabled
from texts import T, all_variants, t

log = logging.getLogger(__name__)
router = Router()


class St(StatesGroup):
    score = State()
    goal_when = State()
    remind = State()
    lead_problem = State()
    lead_phone = State()
    lead_time = State()
    zelle_ref = State()


# ---------- keyboards ----------

def main_kb(lang: str) -> ReplyKeyboardMarkup:
    b = lambda k: KeyboardButton(text=t(lang, k))
    return ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
        [b("btn_ask"), b("btn_report")],
        [b("btn_score"), b("btn_plan")],
        [b("btn_goal"), b("btn_remind")],
        [b("btn_specialist")],
        [b("btn_sub"), b("btn_lang")],
    ])


def lang_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru"),
        InlineKeyboardButton(text="🇺🇸 English", callback_data="lang:en"),
    ]])


def specialist_btn(lang: str, category: str = "other") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t(lang, "btn_contact_spec"), callback_data=f"lead:{category}")]])


def chunks(text: str, size: int = 3900):
    while text:
        cut = text.rfind("\n", 0, size) if len(text) > size else len(text)
        cut = cut if cut > 0 else size
        yield text[:cut]
        text = text[cut:].lstrip("\n")


async def load_user(tg_user) -> User:
    async with Session() as s:
        user, _ = await get_or_create_user(s, tg_user)
        return user


async def deny_if_no_access(message: Message, user: User) -> bool:
    if has_access(user):
        return False
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(user.lang, "btn_sub"), callback_data="sub:open")],
                                               [InlineKeyboardButton(text=t(user.lang, "btn_contact_spec"), callback_data="lead:other")]])
    await message.answer(t(user.lang, "no_access"), reply_markup=kb)
    return True


# ---------- start / language ----------

@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    async with Session() as s:
        user, created = await get_or_create_user(s, message.from_user)
    if created:
        await message.answer(t(user.lang, "choose_lang"), reply_markup=lang_kb())
        return
    await message.answer(t(user.lang, "menu"), reply_markup=main_kb(user.lang))


@router.message(F.text.in_(all_variants("btn_lang")))
@router.message(Command("language"))
async def choose_lang(message: Message):
    await message.answer(t("en", "choose_lang"), reply_markup=lang_kb())


@router.callback_query(F.data.startswith("lang:"))
async def set_lang(cb: CallbackQuery):
    lang = cb.data.split(":")[1]
    async with Session() as s:
        user, _ = await get_or_create_user(s, cb.from_user)
        first_time = user.msgs_count == 0 and user.last_report_at is None
        user.lang = lang
        await s.commit()
    await cb.message.edit_text(t(lang, "lang_set"))
    if first_time:
        await cb.message.answer(t(lang, "welcome"), reply_markup=main_kb(lang))
    else:
        await cb.message.answer(t(lang, "menu"), reply_markup=main_kb(lang))
    await cb.answer()


@router.message(Command("cancel"))
@router.message(F.text.in_(all_variants("cancel")))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    user = await load_user(message.from_user)
    await message.answer(t(user.lang, "cancelled"), reply_markup=main_kb(user.lang))


@router.message(Command("menu"))
async def menu(message: Message, state: FSMContext):
    await state.clear()
    user = await load_user(message.from_user)
    await message.answer(t(user.lang, "menu"), reply_markup=main_kb(user.lang))


# ---------- report ----------

@router.message(F.text.in_(all_variants("btn_report")))
async def report_intro(message: Message):
    user = await load_user(message.from_user)
    if await deny_if_no_access(message, user):
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(user.lang, "btn_no_report"), callback_data="report:how")]])
    await message.answer(t(user.lang, "report_intro"), reply_markup=kb)


@router.callback_query(F.data == "report:how")
async def report_how(cb: CallbackQuery):
    user = await load_user(cb.from_user)
    await cb.message.answer(t(user.lang, "how_get_report"), disable_web_page_preview=True)
    await cb.answer()


def pdf_to_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    parts = []
    for page in reader.pages[:60]:
        parts.append(page.extract_text() or "")
    text = "\n".join(parts)
    # strip anything that looks like a full SSN before it leaves the server
    text = re.sub(r"\b\d{3}-\d{2}-\d{4}\b", "XXX-XX-XXXX", text)
    return text


def format_report(lang: str, data: dict) -> str:
    tot = data.get("totals") or {}
    lines = [t(lang, "report_header"), ""]
    scores = data.get("scores") or []
    if scores:
        lines.append(" • ".join(f"{x.get('bureau')}: {x.get('score')}" for x in scores if x.get("score")))
    labels = {
        "ru": ["Открытых счетов", "Негативных счетов", "Hard inquiries", "Collections", "Загрузка карт", "Возраст старейшего счёта, лет"],
        "en": ["Open accounts", "Negative accounts", "Hard inquiries", "Collections", "Card utilization", "Oldest account, years"],
    }[lang if lang in ("ru", "en") else "en"]
    util = tot.get("utilization_pct")
    vals = [tot.get("open_accounts"), tot.get("negative_accounts"), tot.get("hard_inquiries"), tot.get("collections"),
            f"{util:.0f}%" if isinstance(util, (int, float)) else None, tot.get("oldest_account_years")]
    for label, v in zip(labels, vals):
        if v is not None:
            lines.append(f"{label}: {v}")
    lines += ["", data.get("summary_text", "")]
    return "\n".join(lines)


@router.message(F.document)
async def report_upload(message: Message, bot: Bot, state: FSMContext):
    if await state.get_state() == St.zelle_ref.state:
        return await zelle_ref(message, state, bot)
    user = await load_user(message.from_user)
    if await deny_if_no_access(message, user):
        return
    doc = message.document
    if not (doc.mime_type == "application/pdf" or (doc.file_name or "").lower().endswith(".pdf")):
        return await message.answer(t(user.lang, "report_not_pdf"))
    if doc.file_size and doc.file_size > 20 * 1024 * 1024:
        return await message.answer(t(user.lang, "report_bad"))
    async with Session() as s:
        u = await s.get(User, user.id)
        if not take_report_quota(u):
            return await message.answer(t(user.lang, "limit_reports", n=cfg.monthly_report_limit))
        await s.commit()
    wait = await message.answer(t(user.lang, "report_wait"))
    try:
        buf = await bot.download(doc)
        text = pdf_to_text(buf.getvalue())
        del buf
        if len(text.strip()) < 300:
            await wait.edit_text(t(user.lang, "report_bad"))
            return
        data = await ai.analyze_report(user, text)
    except Exception:
        log.exception("report analysis failed")
        await wait.edit_text(t(user.lang, "ai_error"))
        return
    async with Session() as s:
        s.add(Report(user_id=user.id, analysis_json=json.dumps(data, ensure_ascii=False)))
        u = await s.get(User, user.id)
        u.last_report_at = utcnow()
        for sc in data.get("scores") or []:
            if isinstance(sc.get("score"), int) and 300 <= sc["score"] <= 850:
                s.add(ScoreEntry(user_id=user.id, score=sc["score"]))
                break
        await s.commit()
    await wait.delete()
    for part in chunks(format_report(user.lang, data)):
        await message.answer(part)
    if data.get("plan"):
        for part in chunks(t(user.lang, "plan_header") + "\n\n" + data["plan"]):
            await message.answer(part)
    if data.get("for_specialist"):
        items = "\n".join(f"• {x}" for x in data["for_specialist"][:10])
        head = "Стоит разобрать со специалистом:" if user.lang == "ru" else "Worth reviewing with a specialist:"
        await message.answer(f"{head}\n{items}", reply_markup=specialist_btn(user.lang, "inaccurate_items"))


# ---------- plan ----------

@router.message(F.text.in_(all_variants("btn_plan")))
async def show_plan(message: Message):
    user = await load_user(message.from_user)
    if await deny_if_no_access(message, user):
        return
    async with Session() as s:
        rep = await last_report(s, user.id)
    if not rep:
        return await message.answer(t(user.lang, "plan_none"))
    data = json.loads(rep.analysis_json)
    plan = data.get("plan") or t(user.lang, "plan_none")
    for part in chunks(f"{t(user.lang, 'plan_header')} ({rep.created_at:%Y-%m-%d})\n\n{plan}"):
        await message.answer(part)


# ---------- score ----------

@router.message(F.text.in_(all_variants("btn_score")))
async def score_menu(message: Message):
    user = await load_user(message.from_user)
    async with Session() as s:
        hist = await score_history(s, user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(user.lang, "btn_add_score"), callback_data="score:add")]])
    if not hist:
        return await message.answer(t(user.lang, "score_empty"), reply_markup=kb)
    lines = "\n".join(f"{h.created_at:%Y-%m-%d} — {h.score}" for h in hist)
    delta = hist[-1].score - hist[0].score
    await message.answer(t(user.lang, "score_hist", lines=lines, delta=f"{delta:+d}"), reply_markup=kb)


@router.callback_query(F.data == "score:add")
async def score_add(cb: CallbackQuery, state: FSMContext):
    user = await load_user(cb.from_user)
    await state.set_state(St.score)
    await cb.message.answer(t(user.lang, "score_ask"))
    await cb.answer()


@router.message(St.score)
async def score_save(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    txt = (message.text or "").strip()
    if not txt.isdigit() or not 300 <= int(txt) <= 850:
        return await message.answer(t(user.lang, "score_bad"))
    async with Session() as s:
        s.add(ScoreEntry(user_id=user.id, score=int(txt)))
        await s.commit()
    await state.clear()
    await message.answer(t(user.lang, "score_saved", score=txt), reply_markup=main_kb(user.lang))


# ---------- goal ----------

@router.message(F.text.in_(all_variants("btn_goal")))
async def goal_menu(message: Message):
    user = await load_user(message.from_user)
    opts = T[user.lang]["goal_opts"]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=o, callback_data=f"goal:{i}")] for i, o in enumerate(opts)])
    current = f"\n\n({user.goal})" if user.goal else ""
    await message.answer(t(user.lang, "goal_ask") + current, reply_markup=kb)


@router.callback_query(F.data.startswith("goal:"))
async def goal_pick(cb: CallbackQuery, state: FSMContext):
    user = await load_user(cb.from_user)
    idx = int(cb.data.split(":")[1])
    await state.set_state(St.goal_when)
    await state.update_data(goal=T[user.lang]["goal_opts"][idx])
    await cb.message.answer(t(user.lang, "goal_when"))
    await cb.answer()


@router.message(St.goal_when)
async def goal_when(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    data = await state.get_data()
    months = re.sub(r"\D", "", message.text or "")
    goal = data.get("goal", "")
    if months:
        goal += f" — через {months} мес." if user.lang == "ru" else f" — in {months} months"
    async with Session() as s:
        u = await s.get(User, user.id)
        u.goal = goal
        await s.commit()
    await state.clear()
    await message.answer(t(user.lang, "goal_saved", goal=goal), reply_markup=main_kb(user.lang))


# ---------- reminders ----------

@router.message(F.text.in_(all_variants("btn_remind")))
async def remind_menu(message: Message):
    user = await load_user(message.from_user)
    if await deny_if_no_access(message, user):
        return
    async with Session() as s:
        rows = (await s.execute(select(Reminder).where(Reminder.user_id == user.id))).scalars().all()
    lst = "\n".join(f"• {html.escape(r.card_name)} — {r.day_of_month}" for r in rows) or t(user.lang, "remind_none")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(user.lang, "btn_add_remind"), callback_data="remind:add")],
        [InlineKeyboardButton(text=t(user.lang, "btn_clear_remind"), callback_data="remind:clear")],
    ])
    await message.answer(t(user.lang, "remind_intro", list=lst), reply_markup=kb)


@router.callback_query(F.data == "remind:add")
async def remind_add(cb: CallbackQuery, state: FSMContext):
    user = await load_user(cb.from_user)
    await state.set_state(St.remind)
    await cb.message.answer(t(user.lang, "remind_ask"))
    await cb.answer()


@router.callback_query(F.data == "remind:clear")
async def remind_clear(cb: CallbackQuery):
    user = await load_user(cb.from_user)
    async with Session() as s:
        await s.execute(delete(Reminder).where(Reminder.user_id == user.id))
        await s.commit()
    await cb.message.answer(t(user.lang, "remind_cleared"))
    await cb.answer()


@router.message(St.remind)
async def remind_save(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    m = re.match(r"^\s*(.+?)\s*[,;]\s*(\d{1,2})\s*$", message.text or "")
    if not m or not 1 <= int(m.group(2)) <= 31:
        return await message.answer(t(user.lang, "remind_bad"))
    card, day = m.group(1)[:60], int(m.group(2))
    async with Session() as s:
        s.add(Reminder(user_id=user.id, card_name=card, day_of_month=day))
        await s.commit()
    await state.clear()
    await message.answer(t(user.lang, "remind_saved", card=html.escape(card), day=day), reply_markup=main_kb(user.lang))


# ---------- lead to specialist (free for everyone) ----------

@router.message(F.text.in_(all_variants("btn_specialist")))
async def lead_start_msg(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    await state.set_state(St.lead_problem)
    await state.update_data(category="other")
    await message.answer(t(user.lang, "lead_problem"))


@router.callback_query(F.data.startswith("lead:"))
async def lead_start_cb(cb: CallbackQuery, state: FSMContext):
    user = await load_user(cb.from_user)
    await state.set_state(St.lead_problem)
    await state.update_data(category=cb.data.split(":")[1])
    await cb.message.answer(t(user.lang, "lead_problem"))
    await cb.answer()


@router.message(St.lead_problem)
async def lead_problem(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    await state.update_data(problem=(message.text or "")[:2000])
    await state.set_state(St.lead_phone)
    kb = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True, keyboard=[
        [KeyboardButton(text=t(user.lang, "btn_share_phone"), request_contact=True)],
        [KeyboardButton(text=t(user.lang, "cancel"))]])
    await message.answer(t(user.lang, "lead_phone"), reply_markup=kb)


@router.message(St.lead_phone)
async def lead_phone(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    phone = message.contact.phone_number if message.contact else (message.text or "").strip()[:32]
    await state.update_data(phone=phone)
    await state.set_state(St.lead_time)
    await message.answer(t(user.lang, "lead_time"), reply_markup=ReplyKeyboardRemove())


@router.message(St.lead_time)
async def lead_time(message: Message, state: FSMContext, bot: Bot):
    user = await load_user(message.from_user)
    data = await state.get_data()
    await state.clear()
    async with Session() as s:
        rep = await last_report(s, user.id)
        hist = await recent_messages(s, user.id, 10)
    try:
        summary = await ai.lead_summary(user, data.get("problem", ""), hist, rep.analysis_json if rep else None)
    except Exception:
        log.exception("lead summary failed")
        summary = ""
    async with Session() as s:
        lead = Lead(user_id=user.id, category=data.get("category"), problem=data.get("problem", ""),
                    phone=data.get("phone"), best_time=(message.text or "")[:128], ai_summary=summary)
        s.add(lead)
        u = await s.get(User, user.id)
        if data.get("phone"):
            u.phone = data["phone"]
        await s.commit()
    await message.answer(t(user.lang, "lead_done", id=lead.id), reply_markup=main_kb(user.lang))
    if cfg.specialist_chat_id:
        status = "оплачен" if user.sub_until and user.sub_until > utcnow() else ("триал" if in_trial(user) else "без подписки")
        text = (
            f"🆕 <b>Лид #{lead.id}</b> ({html.escape(lead.category or 'other')})\n"
            f"Клиент: {html.escape(user.full_name or '')} (@{html.escape(user.username or '—')}, id <code>{user.id}</code>)\n"
            f"Язык: {user.lang} | Доступ: {status}\n"
            f"Телефон: {html.escape(lead.phone or '—')}\nУдобное время: {html.escape(lead.best_time or '—')}\n"
            f"Цель: {html.escape(user.goal or '—')}\n\n"
            f"<b>Проблема:</b> {html.escape(lead.problem)}\n\n<b>Сводка ИИ:</b>\n{html.escape(summary or '—')}"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🙋 Беру в работу", callback_data=f"adm_lead_take:{lead.id}"),
            InlineKeyboardButton(text="✅ Закрыть", callback_data=f"adm_lead_close:{lead.id}")]])
        try:
            await bot.send_message(cfg.specialist_chat_id, text[:4000], reply_markup=kb)
        except Exception:
            log.exception("could not post lead")


# ---------- subscription ----------

async def sub_text(user: User) -> str:
    now = utcnow()
    if user.sub_until and user.sub_until > now:
        plan = t(user.lang, "plan_year" if user.sub_plan == "yearly" else "plan_month")
        status = t(user.lang, "sub_status_active", date=f"{user.sub_until:%Y-%m-%d}", plan=plan)
    elif user.trial_ends_at > now:
        status = t(user.lang, "sub_status_trial", date=f"{user.trial_ends_at:%Y-%m-%d}")
    else:
        status = t(user.lang, "sub_status_none")
    return status + "\n\n" + t(user.lang, "sub_offer")


def sub_kb(user: User) -> InlineKeyboardMarkup:
    rows = []
    if stripe_enabled():
        rows.append([InlineKeyboardButton(text=t(user.lang, "btn_pay_month"), callback_data="pay:monthly")])
        if cfg.stripe_price_yearly:
            rows.append([InlineKeyboardButton(text=t(user.lang, "btn_pay_year"), callback_data="pay:yearly")])
    if cfg.zelle_recipient:
        rows.append([InlineKeyboardButton(text=t(user.lang, "btn_pay_zelle"), callback_data="pay:zelle")])
    if user.stripe_customer_id and stripe_enabled():
        rows.append([InlineKeyboardButton(text=t(user.lang, "btn_manage"), callback_data="pay:portal")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(F.text.in_(all_variants("btn_sub")))
@router.message(Command("subscription"))
async def sub_menu(message: Message):
    user = await load_user(message.from_user)
    await message.answer(await sub_text(user), reply_markup=sub_kb(user))


@router.callback_query(F.data == "sub:open")
async def sub_open(cb: CallbackQuery):
    user = await load_user(cb.from_user)
    await cb.message.answer(await sub_text(user), reply_markup=sub_kb(user))
    await cb.answer()


@router.callback_query(F.data.in_({"pay:monthly", "pay:yearly", "pay:portal"}))
async def pay_stripe(cb: CallbackQuery, bot: Bot):
    user = await load_user(cb.from_user)
    me = await bot.get_me()
    try:
        if cb.data == "pay:portal":
            url = await create_portal(user.id, me.username)
        else:
            url = await create_checkout(user.id, cb.data.split(":")[1], me.username)
    except Exception:
        log.exception("stripe error")
        url = None
    if not url:
        await cb.message.answer(t(user.lang, "pay_unavailable"))
    elif cb.data == "pay:portal":
        await cb.message.answer(url, disable_web_page_preview=True)
    else:
        await cb.message.answer(t(user.lang, "pay_link", url=url), disable_web_page_preview=True)
    await cb.answer()


@router.callback_query(F.data == "pay:zelle")
async def pay_zelle(cb: CallbackQuery):
    user = await load_user(cb.from_user)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(user.lang, "btn_zelle_sent"), callback_data="zelle:sent")]])
    await cb.message.answer(t(user.lang, "zelle_info", amount=f"${cfg.zelle_yearly_amount}",
                              recipient=html.escape(cfg.zelle_recipient), name=html.escape(cfg.zelle_name),
                              code=f"TG{user.id}"), reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data == "zelle:sent")
async def zelle_sent(cb: CallbackQuery, state: FSMContext):
    user = await load_user(cb.from_user)
    await state.set_state(St.zelle_ref)
    await cb.message.answer(t(user.lang, "zelle_ask_ref"))
    await cb.answer()


@router.message(St.zelle_ref)
async def zelle_ref(message: Message, state: FSMContext, bot: Bot):
    user = await load_user(message.from_user)
    ref = (message.text or message.caption or "screenshot")[:500]
    await state.clear()
    async with Session() as s:
        p = Payment(user_id=user.id, method="zelle", plan="yearly", amount=f"${cfg.zelle_yearly_amount}", reference=ref)
        s.add(p)
        await s.commit()
    await message.answer(t(user.lang, "zelle_pending"), reply_markup=main_kb(user.lang))
    if cfg.specialist_chat_id:
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Деньги получены", callback_data=f"adm_zelle_ok:{p.id}"),
            InlineKeyboardButton(text="❌ Не найдено", callback_data=f"adm_zelle_no:{p.id}")]])
        text = (f"🏦 <b>Zelle на проверку</b> #{p.id}\nКлиент: {html.escape(user.full_name or '')} "
                f"(@{html.escape(user.username or '—')}, id <code>{user.id}</code>)\n"
                f"Сумма: ${cfg.zelle_yearly_amount} (годовая)\nКод в комментарии: <code>TG{user.id}</code>\n"
                f"От клиента: {html.escape(ref)}\n\nПроверьте поступление и нажмите кнопку — подписка продлится автоматически.")
        try:
            if message.photo:
                await bot.send_photo(cfg.specialist_chat_id, message.photo[-1].file_id, caption=text[:1000], reply_markup=kb)
            elif message.document:
                await bot.send_document(cfg.specialist_chat_id, message.document.file_id, caption=text[:1000], reply_markup=kb)
            else:
                await bot.send_message(cfg.specialist_chat_id, text, reply_markup=kb)
        except Exception:
            log.exception("could not post zelle payment")


@router.message(St.zelle_ref, F.photo)
async def zelle_photo(message: Message, state: FSMContext, bot: Bot):
    await zelle_ref(message, state, bot)


# ---------- AI chat (catch-all, must be last) ----------

@router.message(F.text.in_(all_variants("btn_ask")))
async def ask_hint(message: Message):
    user = await load_user(message.from_user)
    hint = ("Напишите вопрос — например: «Сколько нужно погасить на картах, чтобы загрузка была 10%?» "
            "или «Как подготовиться к ипотеке через полгода?»") if user.lang == "ru" else (
        "Type your question, e.g. \"How much should I pay down to get to 10% utilization?\" "
        "or \"How do I prepare for a mortgage in 6 months?\"")
    await message.answer(hint)


@router.message(F.text, ~F.text.startswith("/"))
async def ai_chat(message: Message, bot: Bot):
    if message.chat.type != "private":
        return
    user = await load_user(message.from_user)
    if user.blocked:
        return
    if await deny_if_no_access(message, user):
        return
    async with Session() as s:
        u = await s.get(User, user.id)
        if not take_message_quota(u):
            return await message.answer(t(user.lang, "limit_msgs", n=cfg.daily_message_limit))
        await s.commit()
        history = await recent_messages(s, user.id)
        rep = await last_report(s, user.id)
        scores = await score_history(s, user.id)
    await bot.send_chat_action(message.chat.id, "typing")
    text_in = message.text[:3000]
    try:
        answer, category = await ai.chat_reply(user, history, text_in, rep.analysis_json if rep else None, scores)
    except Exception:
        log.exception("AI chat failed")
        return await message.answer(t(user.lang, "ai_error"))
    async with Session() as s:
        s.add(ChatMessage(user_id=user.id, role="user", content=text_in))
        s.add(ChatMessage(user_id=user.id, role="assistant", content=answer))
        await s.commit()
    parts = list(chunks(answer or t(user.lang, "ai_error")))
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        await message.answer(part, parse_mode=None,
                             reply_markup=specialist_btn(user.lang, category) if (last and category) else None)
