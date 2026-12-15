"""Client-facing handlers."""
import html
from datetime import timedelta
import io
import json
import logging
import re

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, Message,
                           ReplyKeyboardMarkup, ReplyKeyboardRemove)
from pypdf import PdfReader
from sqlalchemy import delete, func, select, update

import ai
import alerts
import referrals
import parser3b
import sources
import staff
import insights
from config import cfg
from db import (ChatMessage, DeletedUser, Lead, id_hash, Payment, Reminder, Report, ScoreEntry, Session, User, get_or_create_user,
                has_access, in_trial, is_paid, last_report, message_limit, report_limit, recent_messages, score_history, take_message_quota,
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
    lead_share = State()
    zelle_ref = State()
    fw = State()
    shots = State()


# ---------- keyboards ----------

def main_kb(lang: str) -> ReplyKeyboardMarkup:
    b = lambda k: KeyboardButton(text=t(lang, k))
    return ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
        [b("btn_ask"), b("btn_report")],
        [b("btn_ready")],
        [b("btn_score"), b("btn_plan")],
        [b("btn_goal"), b("btn_remind")],
        [b("btn_business")],
        [b("btn_specialist")],
        [b("btn_sub"), b("btn_lang")],
    ])


def lang_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru"),
        InlineKeyboardButton(text="🇺🇸 English", callback_data="lang:en"),
    ]])


def specialist_btn(lang: str, category: str = "other") -> InlineKeyboardMarkup:
    label = {"authorized_user": t(lang, "btn_au"), "business": t(lang, "btn_business"),
             "inquiries": t(lang, "btn_inq")}.get(category, t(lang, "btn_contact_spec"))
    data = "inq:list" if category == "inquiries" else f"lead:{category}"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label, callback_data=data)]])


async def offer_next(message: Message, lang: str, state: FSMContext | None,
                     report: dict | None = None, qa_totals: dict | None = None):
    """Step after any assessment: serious negatives -> specialist; otherwise tips + company program."""
    tri = insights.triage(lang, report=report, qa_totals=qa_totals, today=utcnow().date())
    if tri["level"] == "serious":
        items = "\n".join(f"• {html.escape(x)}" for x in tri["items"][:8])
        if state is not None:
            await state.update_data(tri_items="; ".join(tri["items"][:8]))
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(lang, "btn_tri_serious"), callback_data="lead:negative_items")]])
        await message.answer(t(lang, "tri_serious", items=items), reply_markup=kb)
    elif tri["level"] == "improve":
        reasons = t(lang, "tri_reasons", reasons=", ".join(tri["reasons"])) if tri["reasons"] else ""
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(lang, "btn_au"), callback_data="lead:authorized_user")]])
        await message.answer(t(lang, "tri_improve", reasons=reasons), reply_markup=kb)
    else:
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(lang, "btn_upload_report"), callback_data="report:intro")]])
        await message.answer(t(lang, "tri_unknown"), reply_markup=kb)
    return tri


def chunks(text: str, size: int = 3900):
    while text:
        cut = text.rfind("\n", 0, size) if len(text) > size else len(text)
        cut = cut if cut > 0 else size
        yield text[:cut]
        text = text[cut:].lstrip("\n")


def limit_text(user: User, kind: str) -> str:
    """Limit reached message; free/trial users also see the bigger subscriber limit."""
    if kind == "reports":
        text = t(user.lang, "limit_reports", n=report_limit(user))
        upsell = t(user.lang, "limit_upsell_reports", n=cfg.paid_monthly_report_limit)
    else:
        text = t(user.lang, "limit_msgs", n=message_limit(user))
        upsell = t(user.lang, "limit_upsell_msgs", n=cfg.paid_daily_message_limit)
    return text if is_paid(user) else f"{text}\n\n{upsell}"


async def load_user(tg_user) -> User:
    async with Session() as s:
        user, _ = await get_or_create_user(s, tg_user)
        return user


def terms_prompt(lang: str) -> tuple[str, InlineKeyboardMarkup]:
    link = t(lang, "terms_link", url=cfg.terms_url) if cfg.terms_url else t(lang, "terms_link_cmd")
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(lang, "btn_accept"), callback_data="terms:accept")]])
    return t(lang, "terms_prompt", terms_link=link), kb


async def deny_if_no_terms(message: Message, user: User) -> bool:
    """Free features still require accepting the terms."""
    if user.accepted_terms_at is None:
        text, kb = terms_prompt(user.lang)
        await message.answer(t(user.lang, "need_terms") + "\n\n" + text, reply_markup=kb, disable_web_page_preview=True)
        return True
    return False


async def deny_if_no_access(message: Message, user: User) -> bool:
    if user.accepted_terms_at is None:
        text, kb = terms_prompt(user.lang)
        await message.answer(t(user.lang, "need_terms") + "\n\n" + text, reply_markup=kb, disable_web_page_preview=True)
        return True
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
    payload = (message.text or "").split(maxsplit=1)[1] if len((message.text or "").split()) > 1 else ""
    async with Session() as s:
        user, created = await get_or_create_user(s, message.from_user)
        if created:
            user.source = sources.from_payload(payload)
            if payload.startswith("ref_") and payload[4:].isdigit():
                ref_id = int(payload[4:])
                if ref_id != user.id and await s.get(User, ref_id):
                    user.referred_by = ref_id
            await s.commit()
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
        first_time = user.accepted_terms_at is None
        user.lang = lang
        await s.commit()
    await cb.message.edit_text(t(lang, "lang_set"))
    if first_time:
        await cb.message.answer(t(lang, "welcome"), reply_markup=main_kb(lang))
        text, kb = terms_prompt(lang)
        await cb.message.answer(text, reply_markup=kb, disable_web_page_preview=True)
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


# ---------- terms ----------

@router.callback_query(F.data == "terms:accept")
async def terms_accept(cb: CallbackQuery, state: FSMContext):
    async with Session() as s:
        u, _ = await get_or_create_user(s, cb.from_user)
        already = u.accepted_terms_at is not None
        if not already:
            u.accepted_terms_at = utcnow()
        await s.commit()
    try:
        await cb.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await cb.answer("✅")
    if not already:
        if cfg.notify_new_users:
            await staff.post(cb.bot,
                             f"👋 Новый клиент: {html.escape(u.full_name or '')} (@{html.escape(u.username or '—')}, "
                             f"id <code>{u.id}</code>), язык {u.lang}, источник: {html.escape(sources.label(u.source))}. "
                             f"Триал до {u.trial_ends_at:%Y-%m-%d}.")
        await qa_begin(cb.message, u.lang, state)


@router.message(Command("terms"))
async def terms_cmd(message: Message):
    user = await load_user(message.from_user)
    contact = (("Контакт: " if user.lang == "ru" else "Contact: ") + cfg.company_email) if cfg.company_email else ""
    text = t(user.lang, "terms_full", contact=contact)
    if cfg.terms_url:
        text += "\n\n" + cfg.terms_url
    await message.answer(text, parse_mode=None, disable_web_page_preview=True)


# ---------- quick assessment (no report needed) ----------

QA_SCORE_MID = [550, 625, 705, 760, None]
QA_UTIL_MID = [5, 20, 40, 70, None]
QA_YN = [1, 0, None]


def qa_kb(lang: str, key: str, prefix: str, one_per_row: bool = False) -> InlineKeyboardMarkup:
    opts = T[lang][key]
    buttons = [InlineKeyboardButton(text=o, callback_data=f"qa:{prefix}:{i}") for i, o in enumerate(opts)]
    rows = [[b] for b in buttons] if one_per_row else [buttons[i:i + 3] for i in range(0, len(buttons), 3)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def qa_begin(message: Message, lang: str, state: FSMContext):
    await state.update_data(qa={})
    await message.answer(t(lang, "qa_intro"))
    await message.answer(t(lang, "qa_q_score"), reply_markup=qa_kb(lang, "qa_opts_score", "s"))


@router.message(Command("check"))
@router.message(F.text.in_(all_variants("btn_quick")))
async def qa_cmd(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    if await deny_if_no_terms(message, user):
        return
    await qa_begin(message, user.lang, state)


@router.callback_query(F.data == "qa:start")
async def qa_start_cb(cb: CallbackQuery, state: FSMContext):
    user = await load_user(cb.from_user)
    await cb.answer()
    if await deny_if_no_terms(cb.message, user):
        return
    await qa_begin(cb.message, user.lang, state)


@router.callback_query(F.data.startswith("qa:") & (F.data != "qa:start"))
async def qa_step(cb: CallbackQuery, state: FSMContext, bot: Bot):
    user = await load_user(cb.from_user)
    _, step, idx = cb.data.split(":")
    idx = int(idx)
    data = await state.get_data()
    qa = dict(data.get("qa") or {})
    qa[step] = idx
    await state.update_data(qa=qa)
    lang = user.lang
    answered = {"s": T[lang]["qa_opts_score"], "u": T[lang]["qa_opts_util"], "l": T[lang]["qa_opts_yn"],
                "c": T[lang]["qa_opts_yn"], "g": T[lang]["goal_opts"]}[step][idx]
    try:
        await cb.message.edit_text(f"{cb.message.text}\n➡️ {answered}", reply_markup=None)
    except Exception:
        pass
    await cb.answer()
    nxt = {"s": ("qa_q_util", "qa_opts_util", "u", False), "u": ("qa_q_late", "qa_opts_yn", "l", False),
           "l": ("qa_q_coll", "qa_opts_yn", "c", False), "c": ("qa_q_goal", "goal_opts", "g", True)}
    if step in nxt:
        q, opts, prefix, vertical = nxt[step]
        return await cb.message.answer(t(lang, q), reply_markup=qa_kb(lang, opts, prefix, vertical))
    await qa_finish(cb.message, user, qa, bot, state)


def qa_profile(lang: str, qa: dict) -> tuple[int | None, str | None, dict, str]:
    s_i, u_i, l_i, c_i, g_i = (qa.get(k, -1) for k in ("s", "u", "l", "c", "g"))
    score = QA_SCORE_MID[s_i] if 0 <= s_i < 5 else None
    label = T[lang]["qa_opts_score"][s_i] if score is not None else None
    totals = {
        "utilization_pct": QA_UTIL_MID[u_i] if 0 <= u_i < 5 else None,
        "negative_accounts": QA_YN[l_i] if 0 <= l_i < 3 else None,
        "collections": QA_YN[c_i] if 0 <= c_i < 3 else None,
    }
    goal = T[lang]["goal_opts"][g_i] if 0 <= g_i < len(T[lang]["goal_opts"]) else None
    return score, label, {"totals": totals}, goal


async def qa_finish(message: Message, user: User, qa: dict, bot: Bot, state: FSMContext):
    lang = user.lang
    score, label, pseudo_report, goal = qa_profile(lang, qa)
    if goal:
        async with Session() as s:
            u = await s.get(User, user.id)
            u.goal = goal
            await s.commit()
        user.goal = goal
    card, facts = insights.readiness(lang, goal, pseudo_report, score, utcnow().date(),
                                     score_label=label, no_report_note=False)
    await message.answer(card + "\n\n" + t(lang, "qa_estimate"), parse_mode=None)
    async with Session() as s:
        u = await s.get(User, user.id)
        ai_allowed = take_message_quota(u)
        await s.commit()
    if ai_allowed:
        await bot.send_chat_action(message.chat.id, "typing")
    ask = ("Quick self-assessment answers (no report yet): " + facts + f". Goal: {goal or 'not set'}. "
           "Give exactly 3 numbered, concrete first steps for the next 30 days that the client can do themselves, "
           "then one sentence with a rough timeline (an estimate, no guarantees). Under 900 characters. Do not repeat the list of answers. "
           "Do not mention the authorized user program or the company's specialists and do not add any specialist marker: "
           "the next step is offered separately. If there are collections, charge-offs or late payments, focus the steps on "
           "not making things worse (pay on time, don't open new accounts) and do not explain how to dispute or remove them.")
    try:
        if not ai_allowed:
            raise RuntimeError("daily limit")
        comment, category = await ai.chat_reply(user, [], ask, None, [])
        if category == "authorized_user":
            category = None
        await message.answer(comment, parse_mode=None,
                             reply_markup=specialist_btn(lang, category) if category else None)
    except Exception:
        log.exception("quick assessment comment failed")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_fw"), callback_data="fw:start")],
        [InlineKeyboardButton(text=t(lang, "btn_upload_report"), callback_data="report:intro")]])
    await offer_next(message, lang, state, qa_totals=pseudo_report["totals"])
    nxt = "Что дальше?" if lang == "ru" else "What's next?"
    await message.answer(nxt, reply_markup=kb)


# ---------- first win: how much to pay before the statement ----------

def first_win(balance: float, limit: float) -> dict:
    now = balance / limit * 100
    target = round(limit * 0.09, 0)
    pay = max(0.0, balance - target)
    pay30 = max(0.0, balance - limit * 0.29)
    if now < 30:
        pay30 = pay
    return {"now": now, "pay": pay, "target": target, "after": target / limit * 100, "pay30": pay30}


@router.callback_query(F.data == "fw:start")
async def fw_start(cb: CallbackQuery, state: FSMContext):
    user = await load_user(cb.from_user)
    await state.set_state(St.fw)
    await cb.message.answer(t(user.lang, "fw_ask"))
    await cb.answer()


@router.message(St.fw)
async def fw_calc(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    m = re.match(r"^\s*\$?([\d,\.]+)\s*[/\\ ]\s*\$?([\d,\.]+)\s*$", message.text or "")
    try:
        balance, limit = float(m.group(1).replace(",", "")), float(m.group(2).replace(",", ""))
        assert limit > 0 and balance >= 0
    except Exception:
        return await message.answer(t(user.lang, "fw_bad"))
    await state.clear()
    r = first_win(balance, limit)
    if r["now"] <= 10:
        return await message.answer(t(user.lang, "fw_ok_low", now=r["now"]), reply_markup=main_kb(user.lang))
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(user.lang, "btn_set_reminder"), callback_data="remind:add")]])
    await message.answer(t(user.lang, "fw_result", **r), reply_markup=kb)


@router.callback_query(F.data == "report:intro")
async def report_intro_cb(cb: CallbackQuery):
    user = await load_user(cb.from_user)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(user.lang, "btn_no_report"), callback_data="report:how")]])
    await cb.message.answer(t(user.lang, "report_intro"), reply_markup=kb)
    await cb.answer()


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
    return pdf_extract(data)[0]


def pdf_extract(data: bytes, max_images: int = 8) -> tuple[str, list[bytes]]:
    """Text of the PDF, plus PNG renders of pages that are real pictures (scans, saved images).
    Pages with no text and almost no ink are pages that had not loaded when the report was saved: they are counted
    in pdf_extract.blank_pages (via the returned list's attribute) and never sent to the AI."""
    reader = PdfReader(io.BytesIO(data))
    parts, low_text = [], []
    for n, page in enumerate(reader.pages[:200]):
        t = page.extract_text() or ""
        parts.append(t)
        body = "\n".join(l for l in t.splitlines() if not re.search(r"Classic\s*3B\s*Report|smartcredit\.com", l))
        if len(body.strip()) < 150:
            low_text.append(n)
    text = "\n".join(parts)
    # strip anything that looks like a full SSN before it leaves the server
    text = re.sub(r"\b\d{3}-\d{2}-\d{4}\b", "XXX-XX-XXXX", text)
    images = ImageList()
    if low_text:
        try:
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(data)
            for n in low_text:
                small = doc[n].render(scale=0.5).to_pil().convert("L")
                hist = small.histogram()
                ink = sum(hist[:200]) / max(1, sum(hist))
                if ink < 0.02:
                    images.blank_pages += 1  # empty page / loading spinner: the section never loaded
                    continue
                if len(images) < max_images:
                    buf = io.BytesIO()
                    doc[n].render(scale=1.4).to_pil().convert("L").save(buf, format="PNG")
                    images.append(buf.getvalue())
        except Exception:
            log.exception("could not render low-text pages")
    return text, images


class ImageList(list):
    """List of page images that also remembers how many pages were blank (not loaded)."""
    blank_pages = 0


def format_report(lang: str, data: dict) -> str:
    tot = data.get("totals") or {}
    lines = [t(lang, "report_header"), ""]
    scores = data.get("scores") or []
    if scores:
        lines.append(" • ".join(f"{x.get('bureau')}: {x.get('score')}" for x in scores if x.get("score")))
    labels = {
        "ru": ["Открытых счетов", "Негативных счетов", "Hard inquiries по бюро", "Коллекции (collections)", "Загрузка карт", "Возраст старейшего счёта, лет"],
        "en": ["Open accounts", "Negative accounts", "Hard inquiries by bureau", "Collections", "Card utilization", "Oldest account, years"],
    }[lang if lang in ("ru", "en") else "en"]
    util = tot.get("utilization_pct")
    by = insights.inquiries_by_bureau(data)
    inq_val = insights.format_by_bureau(by) if by else tot.get("hard_inquiries")
    vals = [tot.get("open_accounts"), tot.get("negative_accounts"), inq_val, tot.get("collections"),
            f"{util:.0f}%" if isinstance(util, (int, float)) else None, tot.get("oldest_account_years")]
    for label, v in zip(labels, vals):
        if v is not None:
            lines.append(f"{label}: {v}")
    if data.get("verified_negatives"):
        head = ("⚠️ Негативные записи (проверено по отчёту):" if lang == "ru" else "⚠️ Negative items (checked against the report):")
        items = data["verified_negatives"]
        lines += ["", head] + [f"• {x}" for x in items[:12]]
        if len(items) > 12:
            lines.append(f"… и ещё {len(items) - 12}" if lang == "ru" else f"… and {len(items) - 12} more")
    if data.get("blank_pages"):
        lines += ["", (f"⚠️ Отчёт сохранён не полностью: {data['blank_pages']} стр. пустые — часть разделов не успела "
                       "загрузиться. Счета с этих страниц в разбор не попали. Откройте отчёт в SmartCredit, дождитесь "
                       "полной загрузки страницы и сохраните PDF заново." if lang == "ru" else
                       f"⚠️ The report was saved incomplete: {data['blank_pages']} pages are empty (sections had not "
                       "loaded). Accounts on them are missing. Open the report, wait until it fully loads and save the PDF again.")]
    if data.get("image_pages"):
        lines += ["", (f"ℹ️ {data['image_pages']} стр. отчёта сохранены картинкой — их ИИ прочитал по изображению, "
                       "специалист перепроверит." if lang == "ru" else
                       f"ℹ️ {data['image_pages']} report pages are images; the AI read them from the picture.")]
    if data.get("scan_added") and not data.get("verified_negatives"):
        head = ("⚠️ Важно: в отчёте есть негативные отметки, которые нужно разобрать со специалистом:" if lang == "ru"
                else "⚠️ Important: the report has negative marks that should be reviewed with a specialist:")
        lines += ["", head] + [f"• {x}" for x in data["scan_added"][:8]]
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
    if (doc.mime_type or "").startswith("image/"):
        return await collect_shot(message, state, user, doc.file_id)
    if not (doc.mime_type == "application/pdf" or (doc.file_name or "").lower().endswith(".pdf")):
        return await message.answer(t(user.lang, "report_not_pdf"))
    if doc.file_size and doc.file_size > 20 * 1024 * 1024:
        return await message.answer(t(user.lang, "report_bad"))
    async with Session() as s:
        u = await s.get(User, user.id)
        if not take_report_quota(u):
            return await message.answer(limit_text(user, "reports"))
        await s.commit()
    wait = await message.answer(t(user.lang, "report_wait"))
    try:
        buf = await bot.download(doc)
        text, page_images = pdf_extract(buf.getvalue())
        del buf
        if len(text.strip()) < 300 and not page_images:
            await wait.edit_text(t(user.lang, "report_bad"))
            return
        parsed = parser3b.parse(text)
        data = await ai.analyze_report(user, parser3b.facts_for_ai(parsed) + text, page_images)
        if parsed.get("ok"):
            data = insights.merge_parsed(data, parsed, user.lang, has_image_pages=bool(page_images))
        else:
            data = insights.merge_scan(data, insights.scan_text(text), user.lang)
            data = insights.apply_closed(data, insights.scan_closed(text))
        if page_images:
            data["image_pages"] = len(page_images)
        if getattr(page_images, "blank_pages", 0):
            data["blank_pages"] = page_images.blank_pages
    except Exception:
        log.exception("report analysis failed")
        await wait.edit_text(t(user.lang, "ai_error"))
        return
    await wait.delete()
    await deliver_analysis(message, user, data, state, source_kind="pdf", file_ids=[doc.file_id])


async def deliver_analysis(message: Message, user: User, data: dict, state: FSMContext | None = None,
                           source_kind: str | None = None, file_ids: list[str] | None = None):
    async with Session() as s:
        s.add(Report(user_id=user.id, analysis_json=json.dumps(data, ensure_ascii=False), source_kind=source_kind,
                     source_file_ids=json.dumps(file_ids) if file_ids else None))
        u = await s.get(User, user.id)
        u.last_report_at = utcnow()
        for sc in data.get("scores") or []:
            if isinstance(sc.get("score"), int) and 300 <= sc["score"] <= 850:
                s.add(ScoreEntry(user_id=user.id, score=sc["score"]))
                break
        await s.commit()
    for part in chunks(format_report(user.lang, data)):
        await message.answer(part)
    if data.get("plan"):
        for part in chunks(t(user.lang, "plan_header") + "\n\n" + data["plan"]):
            await message.answer(part)
    lk = data.get("inquiry_links")
    if lk and (lk["closed"] + lk["none"]) > 0:
        short = {"TransUnion": "TU", "Experian": "EX", "Equifax": "EQ"}
        by = " · ".join(f"{short.get(b, b)} {n}" for b, n in sorted(lk["not_open_by_bureau"].items()))
        unlinked = lk["closed"] + lk["none"]
        note = t(user.lang, "inq_closed_note", n=lk["closed"]) if lk["closed"] else ""
        if state is not None:
            await state.update_data(inq_summary=f"{unlinked} ({by})")
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(user.lang, "btn_inq"), callback_data="inq:list")]])
        await message.answer(t(user.lang, "inq_block", total=lk["open"] + unlinked, linked=lk["open"], unlinked=unlinked,
                               by=by, closed_note=note), reply_markup=kb)
    await offer_next(message, user.lang, state, report=data)


# ---------- screenshots ----------

async def collect_shot(message: Message, state: FSMContext, user: User, file_id: str):
    data = await state.get_data()
    shots = list(data.get("shots") or []) if await state.get_state() == St.shots.state else []
    if len(shots) >= 8:
        return
    shots.append(file_id)
    await state.set_state(St.shots)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text=f"{t(user.lang, 'btn_shots_go')} ({len(shots)})", callback_data="shots:go")]])
    text = t(user.lang, "shots_got", n=len(shots))
    progress_id = data.get("shots_msg") if len(shots) > 1 else None
    if progress_id:
        try:
            await message.bot.edit_message_text(text, chat_id=message.chat.id, message_id=progress_id, reply_markup=kb)
            await state.update_data(shots=shots)
            return
        except Exception:
            pass
    sent = await message.answer(text, reply_markup=kb)
    await state.update_data(shots=shots, shots_msg=sent.message_id)


@router.message(F.photo, StateFilter(None, St.shots))
async def photo_in(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    if await deny_if_no_access(message, user):
        return
    await collect_shot(message, state, user, message.photo[-1].file_id)


@router.callback_query(F.data == "shots:go")
async def shots_go(cb: CallbackQuery, state: FSMContext, bot: Bot):
    user = await load_user(cb.from_user)
    data = await state.get_data()
    shots = list(data.get("shots") or [])
    await state.clear()
    await cb.answer()
    if not shots:
        return
    try:
        await cb.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    async with Session() as s:
        u = await s.get(User, user.id)
        if not take_report_quota(u):
            return await cb.message.answer(limit_text(user, "reports"))
        await s.commit()
    wait = await cb.message.answer(t(user.lang, "report_wait"))
    try:
        images = []
        for fid in shots:
            buf = await bot.download(fid)
            images.append(buf.getvalue())
        result = insights.apply_closed(await ai.analyze_report_images(user, images), set())
        del images
    except Exception:
        log.exception("screenshot analysis failed")
        return await wait.edit_text(t(user.lang, "ai_error"))
    await wait.delete()
    await deliver_analysis(cb.message, user, result, state, source_kind="photos", file_ids=shots)


# ---------- inquiries without an open account: list, then send to specialists ----------

SHORT_B = {"TransUnion": "TU", "Experian": "EX", "Equifax": "EQ"}


def mmddyy(iso: str | None) -> str:
    try:
        y, m, d = (iso or "").split("-")
        return f"{m}/{d}/{y[2:]}"
    except ValueError:
        return iso or "?"


def unlinked_inquiries_text(lang: str, inq: list[dict]) -> tuple[str, str, int]:
    """(text for the client, compact summary for the lead, count) for inquiries not linked to an open account."""
    items = [i for i in inq if i.get("linked") != "open"]
    by = {}
    for i in items:
        by.setdefault(i.get("bureau") or "?", []).append(i)
    lines = []
    for bureau in ("TransUnion", "Experian", "Equifax", "?"):
        group = sorted(by.get(bureau, []), key=lambda x: x.get("date") or "", reverse=True)
        if not group:
            continue
        lines.append(f"\n{bureau} ({len(group)}):")
        for i in group:
            mark = f" ({t(lang, 'inq_closed_mark')})" if i.get("linked") == "closed" else ""
            lines.append(f"• {i.get('creditor')} - {mmddyy(i.get('date'))}{mark}")
    summary = " · ".join(f"{SHORT_B.get(b, b)} {len(v)}" for b, v in sorted(by.items()))
    return "\n".join(lines).strip(), summary, len(items)


@router.callback_query(F.data == "inq:list")
async def inq_list(cb: CallbackQuery, state: FSMContext):
    user = await load_user(cb.from_user)
    await cb.answer()
    async with Session() as s:
        rep = await last_report(s, user.id)
    data = json.loads(rep.analysis_json) if rep else {}
    inq = data.get("hard_inquiries") or []
    if not data.get("inquiry_links"):
        return await cb.message.answer(t(user.lang, "inq_none"))
    body, summary, n = unlinked_inquiries_text(user.lang, inq)
    if n == 0:
        return await cb.message.answer(t(user.lang, "inq_none"))
    await state.update_data(inq_summary=f"{n} ({summary})", inq_list=body)
    parts = list(chunks(t(user.lang, "inq_list_head", n=n) + "\n" + body))
    for part in parts:
        await cb.message.answer(part, parse_mode=None)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(user.lang, "btn_inq_send"), callback_data="lead:inquiries")]])
    await cb.message.answer(t(user.lang, "inq_list_foot"), reply_markup=kb)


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


# ---------- readiness check ----------

@router.message(F.text.in_(all_variants("btn_ready")))
async def readiness_check(message: Message, bot: Bot, state: FSMContext):
    user = await load_user(message.from_user)
    if await deny_if_no_access(message, user):
        return
    async with Session() as s:
        rep = await last_report(s, user.id)
        scores = await score_history(s, user.id)
    report = insights.report_dict(rep)
    score = scores[-1].score if scores else None
    if report is None and score is None:
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(user.lang, "btn_quick"), callback_data="qa:start")]])
        return await message.answer(t(user.lang, "ready_no_data_quick"), reply_markup=kb)
    card, facts = insights.readiness(user.lang, user.goal, report, score, utcnow().date())
    await message.answer(card, parse_mode=None)
    if not user.goal:
        hint = "Совет: укажите цель в «🎯 Моя цель» — проверка станет точнее." if user.lang == "ru" else \
            "Tip: set your goal in \"🎯 My goal\" for a more precise check."
        await message.answer(hint)
    async with Session() as s:
        u = await s.get(User, user.id)
        if not take_message_quota(u):
            return
        await s.commit()
    await bot.send_chat_action(message.chat.id, "typing")
    ask = ("Readiness check results: " + facts + f". Goal: {user.goal or 'not set'}. "
           "In 4-6 short sentences: what to fix first for this goal, in what order, and a rough timeline "
           "(as an estimate, no guarantees). Do not repeat the numbers list. "
           "Do not mention the authorized user program or the company's specialists and do not add any specialist marker: "
           "the next step is offered separately. If there are collections, charge-offs or late payments, focus the steps on "
           "not making things worse (pay on time, don't open new accounts) and do not explain how to dispute or remove them.")
    try:
        comment, category = await ai.chat_reply(user, [], ask, rep.analysis_json if rep else None, scores)
    except Exception:
        log.exception("readiness comment failed")
        return await offer_next(message, user.lang, state, report=report)
    if category == "authorized_user":
        category = None
    await message.answer(comment, parse_mode=None,
                         reply_markup=None)
    await offer_next(message, user.lang, state, report=report)


# ---------- weekly digest on/off ----------

@router.callback_query(F.data == "digest:off")
async def digest_off(cb: CallbackQuery):
    async with Session() as s:
        u = await s.get(User, cb.from_user.id)
        u.digest_off = True
        await s.commit()
    await cb.message.answer(t(u.lang, "digest_off_done"))
    await cb.answer()


@router.message(Command("digest"))
async def digest_on(message: Message):
    async with Session() as s:
        u, _ = await get_or_create_user(s, message.from_user)
        u.digest_off = False
        await s.commit()
    await message.answer(t(u.lang, "digest_on_done"))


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

CATEGORY_RU = {
    "authorized_user": "💳 Программа authorized user",
    "negative_items": "⚠️ Негативные записи (collections / charge-off / просрочки)",
    "inquiries": "🔎 Проверка hard inquiries",
    "business": "💼 Бизнес-услуги",
    "business_0": "💼 Открытие компании в США",
    "business_1": "💼 Подготовка бизнес-кредитной истории к продуктам банков",
    "business_2": "💼 Развитие бизнес-скоринга и бизнес-кредитной истории",
    "business_3": "💼 Бизнес-займы, карты и кредитные линии",
    "inaccurate_items": "Ошибки/неточности в отчёте",
    "collections": "Коллекции / charge-off",
    "identity_theft": "Кража личности",
    "bankruptcy": "Банкротство",
    "legal": "Юридический вопрос",
    "debt": "Долги",
    "other": "Общий вопрос",
}

@router.message(F.text.in_(all_variants("btn_specialist")))
async def lead_start_msg(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    await state.set_state(St.lead_problem)
    await state.update_data(category="other")
    await message.answer(t(user.lang, "lead_problem"))


@router.callback_query(F.data.startswith("lead:"))
async def lead_start_cb(cb: CallbackQuery, state: FSMContext):
    user = await load_user(cb.from_user)
    category = cb.data.split(":")[1]
    await state.update_data(category=category)
    await cb.answer()
    if category == "authorized_user":
        await state.update_data(problem=t(user.lang, "au_problem"))
        return await ask_phone(cb.message, user.lang, state)
    if category == "business":
        return await biz_menu_send(cb.message, user.lang)
    if category.startswith("business_"):
        idx = int(category.split("_")[1])
        await state.update_data(problem=t(user.lang, "biz_problem", service=T[user.lang]["biz_opts"][idx]))
        await cb.message.answer(t(user.lang, "biz_note"))
        return await ask_phone(cb.message, user.lang, state)
    if category == "inquiries":
        summary = (await state.get_data()).get("inq_summary") or "—"
        n, _, by = summary.partition(" ")
        await state.update_data(problem=t(user.lang, "inq_problem", n=n, by=by.strip("()") or "—"))
        return await ask_phone(cb.message, user.lang, state)
    if category == "negative_items":
        items = (await state.get_data()).get("tri_items") or "—"
        await state.update_data(problem=t(user.lang, "tri_problem", items=items))
        return await ask_phone(cb.message, user.lang, state)
    await state.set_state(St.lead_problem)
    await cb.message.answer(t(user.lang, "lead_problem"))


async def biz_menu_send(message: Message, lang: str):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=o, callback_data=f"lead:business_{i}")]
                                               for i, o in enumerate(T[lang]["biz_opts"])])
    await message.answer(t(lang, "biz_intro"), reply_markup=kb)


@router.message(F.text.in_(all_variants("btn_business")))
async def biz_menu(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    if await deny_if_no_terms(message, user):
        return
    await biz_menu_send(message, user.lang)


async def ask_phone(message: Message, lang: str, state: FSMContext):
    await state.set_state(St.lead_phone)
    kb = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True, keyboard=[
        [KeyboardButton(text=t(lang, "btn_share_phone"), request_contact=True)],
        [KeyboardButton(text=t(lang, "cancel"))]])
    await message.answer(t(lang, "lead_phone"), reply_markup=kb)


@router.message(St.lead_problem)
async def lead_problem(message: Message, state: FSMContext):
    user = await load_user(message.from_user)
    await state.update_data(problem=(message.text or "")[:2000])
    await ask_phone(message, user.lang, state)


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
    await state.update_data(best_time=(message.text or "")[:128])
    async with Session() as s:
        rep = await last_report(s, user.id)
    if rep and rep.source_file_ids and utcnow() - rep.created_at < timedelta(days=120):
        await state.set_state(St.lead_share)
        kind = t(user.lang, "kind_photos" if rep.source_kind == "photos" else "kind_pdf")
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=t(user.lang, "btn_share_yes"), callback_data=f"leadshare:{rep.id}"),
            InlineKeyboardButton(text=t(user.lang, "btn_share_no"), callback_data="leadshare:no")]])
        return await message.answer(t(user.lang, "share_ask", date=f"{rep.created_at:%Y-%m-%d}", kind=kind), reply_markup=kb)
    await finish_lead(message, user, state, bot, share_report_id=None)


@router.callback_query(St.lead_share, F.data.startswith("leadshare:"))
async def lead_share(cb: CallbackQuery, state: FSMContext, bot: Bot):
    user = await load_user(cb.from_user)
    await cb.answer()
    try:
        await cb.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    choice = cb.data.split(":")[1]
    await finish_lead(cb.message, user, state, bot, share_report_id=int(choice) if choice.isdigit() else None)


async def finish_lead(message: Message, user: User, state: FSMContext, bot: Bot, share_report_id: int | None):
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
        shared = await s.get(Report, share_report_id) if share_report_id else None
        if shared and shared.user_id != user.id:
            shared = None
        lead = Lead(user_id=user.id, category=data.get("category"), problem=data.get("problem", ""),
                    phone=data.get("phone"), best_time=data.get("best_time"), ai_summary=summary,
                    report_id=shared.id if shared else None)
        s.add(lead)
        u = await s.get(User, user.id)
        if data.get("phone"):
            u.phone = data["phone"]
        await s.commit()
    await message.answer(t(user.lang, "lead_done", id=lead.id), reply_markup=main_kb(user.lang))
    status = "оплачен" if user.sub_until and user.sub_until > utcnow() else ("триал" if in_trial(user) else "без подписки")
    if shared:
        n = len(json.loads(shared.source_file_ids or "[]"))
        what = "PDF" if shared.source_kind == "pdf" else f"скриншоты ({n} шт.)"
        report_line = f"📎 Отчёт: {what} от {shared.created_at:%Y-%m-%d} — клиент разрешил передать. Придёт в личку тому, кто возьмёт заявку."
    elif rep and rep.source_file_ids:
        report_line = "📎 Отчёт: есть, но клиент не разрешил его передавать."
    else:
        report_line = "📎 Отчёт: клиент не загружал."
    text = (
        f"🆕 <b>Лид #{lead.id}</b> — {CATEGORY_RU.get(lead.category or 'other', html.escape(lead.category or 'other'))}\n"
        f"Клиент: {html.escape(user.full_name or '')} (@{html.escape(user.username or '—')}, id <code>{user.id}</code>)\n"
        f"Язык: {user.lang} | Доступ: {status}\n"
        f"Телефон: {html.escape(lead.phone or '—')}\nУдобное время: {html.escape(lead.best_time or '—')}\n"
        f"Цель: {html.escape(user.goal or '—')}\nИсточник: {html.escape(sources.label(user.source))}\n{report_line}\n\n"
        f"<b>Проблема:</b> {html.escape(lead.problem)}\n\n<b>Сводка ИИ:</b>\n{html.escape(summary or '—')}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🙋 Беру в работу", callback_data=f"adm_lead_take:{lead.id}"),
        InlineKeyboardButton(text="✅ Закрыть", callback_data=f"adm_lead_close:{lead.id}")]])
    is_biz = (lead.category or "").startswith("business")
    await staff.post(bot, text[:4000], reply_markup=kb, copy_to_admins=cfg.lead_notify_admins,
                     chat_id=cfg.business_chat_id if is_biz and cfg.business_chat_id else None)
    if rep and utcnow() - rep.created_at < timedelta(days=120):
        try:
            notes = insights.staff_notes(json.loads(rep.analysis_json), rep.created_at)
        except Exception:
            log.exception("staff notes failed")
            notes = ""
        if notes:
            for part in chunks(f"📊 Лид #{lead.id}: заметки по разбору отчёта\n" + notes, 3800):
                await staff.post(bot, part, parse_mode=None, copy_to_admins=cfg.lead_notify_admins,
                                 chat_id=cfg.business_chat_id if is_biz and cfg.business_chat_id else None)
    if lead.category == "inquiries" and data.get("inq_list"):
        head = f"📋 Лид #{lead.id}: запросы клиента без открытого счёта (клиент согласился на проверку)\n"
        for part in chunks(head + data["inq_list"], 3800):
            await staff.post(bot, part, parse_mode=None, copy_to_admins=cfg.lead_notify_admins)
            head = ""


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
    rows.append([InlineKeyboardButton(text=t(user.lang, "btn_ref"), callback_data="ref:show")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "ref:show")
@router.message(Command("invite"))
async def ref_show(event, bot: Bot):
    message = event.message if isinstance(event, CallbackQuery) else event
    user = await load_user(event.from_user)
    me = await bot.get_me()
    async with Session() as s:
        n = await s.scalar(select(func.count(User.id)).where(User.referred_by == user.id))
        paid = await s.scalar(select(func.count(User.id)).where(User.referred_by == user.id, User.ever_paid.is_(True)))
    link = f"https://t.me/{me.username}?start=ref_{user.id}"
    await message.answer(t(user.lang, "ref_text", link=link, n=n, paid=paid), disable_web_page_preview=True)
    if isinstance(event, CallbackQuery):
        await event.answer()


# ---------- delete my data ----------

@router.message(Command("delete_me"))
async def delete_me(message: Message, state: FSMContext):
    await state.clear()
    user = await load_user(message.from_user)
    if user.stripe_subscription_id:
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(user.lang, "btn_manage"), callback_data="pay:portal")]])
        return await message.answer(t(user.lang, "del_sub_first"), reply_markup=kb)
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t(user.lang, "btn_del_yes"), callback_data="del:yes"),
        InlineKeyboardButton(text=t(user.lang, "cancel"), callback_data="del:no")]])
    await message.answer(t(user.lang, "del_confirm"), reply_markup=kb)


@router.callback_query(F.data.in_({"del:yes", "del:no"}))
async def delete_confirm(cb: CallbackQuery, state: FSMContext, bot: Bot):
    user = await load_user(cb.from_user)
    await cb.answer()
    try:
        await cb.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    if cb.data == "del:no":
        return await cb.message.answer(t(user.lang, "cancelled"))
    lang, uid = user.lang, user.id
    async with Session() as s:
        for model in (ChatMessage, Report, ScoreEntry, Reminder, Lead):
            await s.execute(delete(model).where(model.user_id == uid))
        # payments are kept for accounting, without the free-text details
        await s.execute(update(Payment).where(Payment.user_id == uid).values(reference=None))
        await s.execute(update(User).where(User.referred_by == uid).values(referred_by=None))
        u = await s.get(User, uid)
        if u:
            await s.delete(u)
        if not await s.get(DeletedUser, id_hash(uid)):
            s.add(DeletedUser(id_hash=id_hash(uid)))
        await s.commit()
    await state.clear()
    await cb.message.answer(t(lang, "del_done"), reply_markup=ReplyKeyboardRemove())
    await staff.post(bot, f"🗑 Клиент id <code>{uid}</code> удалил свои данные в боте. "
                          f"Если его данные есть у вас вне бота (CRM, таблицы), удалите их тоже.")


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
    except Exception as e:
        log.exception("stripe error")
        alerts.report(e, "оплата Stripe (создание ссылки)")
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
    if True:
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Деньги получены", callback_data=f"adm_zelle_ok:{p.id}"),
            InlineKeyboardButton(text="❌ Не найдено", callback_data=f"adm_zelle_no:{p.id}")]])
        text = (f"🏦 <b>Zelle на проверку</b> #{p.id}\nКлиент: {html.escape(user.full_name or '')} "
                f"(@{html.escape(user.username or '—')}, id <code>{user.id}</code>)\n"
                f"Сумма: ${cfg.zelle_yearly_amount} (годовая)\nКод в комментарии: <code>TG{user.id}</code>\n"
                f"От клиента: {html.escape(ref)}\n\nПроверьте поступление и нажмите кнопку — подписка продлится автоматически.")
        await staff.post(bot, text, reply_markup=kb,
                         photo=message.photo[-1].file_id if message.photo else None,
                         document=message.document.file_id if message.document else None)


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
            return await message.answer(limit_text(user, "msgs"))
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
