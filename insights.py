"""Readiness check ("Am I ready for credit?") and the weekly digest. Pure logic, no AI calls."""
import json
import re
from datetime import date, datetime, timedelta

# Approximate score guides per goal: (minimum usually needed, level for the best terms).
# These are rough market guides, not lender rules; the bot always says so.
GOALS = {
    "mortgage": {"ru": "Ипотека", "en": "Mortgage", "min": 620, "good": 740},
    "auto": {"ru": "Автокредит", "en": "Auto loan", "min": 600, "good": 700},
    "card": {"ru": "Хорошая кредитка", "en": "Good credit card", "min": 670, "good": 720},
    "rent": {"ru": "Аренда жилья", "en": "Renting a home", "min": 620, "good": 680},
    "general": {"ru": "Общий рост скора", "en": "Raising my score", "min": 670, "good": 740},
}
EMOJI_GOAL = {"🏠": "mortgage", "🚗": "auto", "💳": "card", "🏢": "rent", "📈": "general"}

G, Y, R = "🟢", "🟡", "🔴"


def goal_key(goal_text: str | None) -> str:
    if not goal_text:
        return "general"
    for emoji, key in EMOJI_GOAL.items():
        if goal_text.startswith(emoji):
            return key
    return "general"


def _parse_date(value) -> date | None:
    if not value or not isinstance(value, str):
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m"):
        try:
            return datetime.strptime(value[:len("2000-01-01") if fmt == "%Y-%m-%d" else 7], fmt).date()
        except ValueError:
            continue
    return None


BUREAUS = ("Equifax", "Experian", "TransUnion")
SHORT = {"Equifax": "EQ", "Experian": "EX", "TransUnion": "TU"}


def _bureau(name) -> str | None:
    n = (name or "").lower()
    for b in BUREAUS:
        if b.lower()[:5] in n:
            return b
    return None


def inquiries_by_bureau(report: dict, today: date | None = None) -> dict | None:
    """Hard inquiries per bureau. With today: only those from the last 12 months (the ones that affect the score)."""
    inq = report.get("hard_inquiries") or []
    with_bureau = [i for i in inq if _bureau(i.get("bureau"))]
    if with_bureau and (today is None or all(_parse_date(i.get("date")) for i in with_bureau)):
        counts = {}
        for i in with_bureau:
            if today is not None and today - _parse_date(i.get("date")) > timedelta(days=365):
                continue
            b = _bureau(i.get("bureau"))
            counts[b] = counts.get(b, 0) + 1
        present = {_bureau(i.get("bureau")) for i in with_bureau}
        return {b: counts.get(b, 0) for b in BUREAUS if b in present}
    if today is None:
        by = (report.get("totals") or {}).get("hard_inquiries_by_bureau") or {}
        clean = {b: by.get(b) for b in BUREAUS if isinstance(by.get(b), int)}
        return clean or None
    return None


def format_by_bureau(counts: dict) -> str:
    return " · ".join(f"{SHORT[b]} {n}" for b, n in counts.items())


def inquiries_last_12m(report: dict, today: date) -> int | None:
    """Worst bureau's count for the last 12 months: each bureau's score sees only its own inquiries."""
    by = inquiries_by_bureau(report, today)
    if by:
        return max(by.values())
    inq = report.get("hard_inquiries") or []
    dated = [_parse_date(i.get("date")) for i in inq]
    if inq and all(dated):
        return sum(1 for d in dated if today - d <= timedelta(days=365))
    by_all = inquiries_by_bureau(report)
    if by_all:
        return max(by_all.values())
    total = (report.get("totals") or {}).get("hard_inquiries")
    return total if isinstance(total, int) else None


def inquiries_label(report: dict, today: date) -> str | None:
    by = inquiries_by_bureau(report, today)
    if by:
        return format_by_bureau(by)
    n = inquiries_last_12m(report, today)
    return str(n) if n is not None else None


def readiness(lang: str, goal_text: str | None, report: dict | None, score: int | None, today: date,
              score_label: str | None = None, no_report_note: bool = True) -> tuple[str, str]:
    """Returns (card text for the client, compact facts for the AI comment)."""
    ru = lang == "ru"
    key = goal_key(goal_text)
    g = GOALS[key]
    lights, facts = [], []

    if score is not None:
        light = G if score >= g["good"] else (Y if score >= g["min"] else R)
        lights.append(light)
        facts.append(f"score {score} vs approx minimum {g['min']} / best terms {g['good']}")
        shown = score_label or str(score)
        line = (f"{light} Скор {shown} (ориентир: от {g['min']}, лучшие условия от {g['good']})" if ru
                else f"{light} Score {shown} (guide: {g['min']}+, best terms {g['good']}+)")
    else:
        line = ("⚪ Скор неизвестен — добавьте его в «📈 Мой скор» или загрузите отчёт с баллами"
                if ru else "⚪ Score unknown: add it in \"📈 My score\" or upload a report with scores")
    rows = [line]

    if report:
        tot = report.get("totals") or {}
        util = tot.get("utilization_pct")
        if isinstance(util, (int, float)):
            light = G if util < 10 else (Y if util < 30 else R)
            lights.append(light)
            facts.append(f"utilization {util:.0f}%")
            rows.append(f"{light} Загрузка карт {util:.0f}% (лучше до 10%)" if ru else f"{light} Card utilization {util:.0f}% (best under 10%)")
        inq = inquiries_last_12m(report, today)
        if inq is not None:
            label = inquiries_label(report, today)
            light = G if inq <= 1 else (Y if inq <= 3 else R)
            lights.append(light)
            facts.append(f"hard inquiries in last 12 months by bureau: {label}")
            rows.append(f"{light} Hard inquiries за 12 мес: {label}" if ru else f"{light} Hard inquiries in 12 months: {label}")
        coll = tot.get("collections")
        neg = tot.get("negative_accounts")
        if isinstance(coll, int) or isinstance(neg, int):
            known = [x for x in (coll, neg) if isinstance(x, int)]
            light = R if any(known) else G
            lights.append(light)
            facts.append(f"collections {coll if coll is not None else 'unknown'}, negative accounts/late payments {neg if neg is not None else 'unknown'}")
            unk = "?"
            c_txt = str(coll) if isinstance(coll, int) else unk
            n_txt = str(neg) if isinstance(neg, int) else unk
            rows.append(f"{light} Коллекции: {c_txt}, негатив/просрочки: {n_txt}" if ru
                        else f"{light} Collections: {c_txt}, negatives/late payments: {n_txt}")
        age = tot.get("oldest_account_years")
        if isinstance(age, (int, float)):
            light = G if age >= 5 else (Y if age >= 2 else R)
            lights.append(light)
            facts.append(f"oldest account {age} years")
            rows.append(f"{light} Возраст старейшего счёта: {age} лет" if ru else f"{light} Oldest account: {age} years")
    elif no_report_note:
        rows.append("⚪ Нет отчёта — для полной проверки загрузите его в «📄 Разбор отчёта»" if ru
                    else "⚪ No report: upload one in \"📄 Report review\" for a full check")

    if not lights:
        overall = "⚪"
        verdict = "Недостаточно данных" if ru else "Not enough data"
    elif R in lights:
        overall, verdict = R, ("Пока рано подавать заявку" if ru else "Too early to apply")
    elif Y in lights:
        overall, verdict = Y, ("Почти готовы" if ru else "Almost ready")
    else:
        overall, verdict = G, ("Хорошая готовность" if ru else "Well prepared")

    title = g["ru"] if ru else g["en"]
    when = ""
    if goal_text and "—" in goal_text:
        when = " " + goal_text.split("—", 1)[1].strip()
    head = (f"✅ Готовность: {title}{when}" if ru else f"✅ Readiness: {title}{when}")
    note = ("Ориентиры по скору приблизительные: у каждого кредитора свои требования."
            if ru else "Score guides are approximate; every lender has its own requirements.")
    text = "\n".join([head, "", *rows, "", f"Итог: {overall} {verdict}" if ru else f"Result: {overall} {verdict}", "", note])
    return text, "; ".join(facts)


def _match_card(card_name: str, accounts: list) -> dict | None:
    words = [w for w in re.findall(r"[a-z0-9]+", card_name.lower()) if len(w) > 2]
    for acc in accounts:
        name = (acc.get("creditor") or "").lower()
        if acc.get("type") == "revolving" and words and any(w in name for w in words):
            return acc
    return None


def weekly_digest(lang: str, goal_text: str | None, report: dict | None, report_at: datetime | None,
                  scores: list, reminders: list, today: date, next_statement) -> str | None:
    """Builds the Monday digest. Returns None when there is nothing useful to say."""
    ru = lang == "ru"
    items = []
    accounts = (report or {}).get("accounts") or []

    for r in reminders:
        st = next_statement(r.day_of_month, today)
        days = (st - today).days
        if 0 <= days <= 7:
            acc = _match_card(r.card_name, accounts)
            limit = acc.get("limit") if acc else None
            if isinstance(limit, (int, float)) and limit > 0:
                target = f"${limit * 0.09:,.0f}"
                items.append(f"• {r.card_name}: выписка {st:%d.%m}. Чтобы в отчёт попало меньше 10%, держите баланс до {target}."
                             if ru else f"• {r.card_name}: statement closes {st:%b %d}. Keep the balance under {target} to report below 10%.")
            else:
                items.append(f"• {r.card_name}: выписка {st:%d.%m}. Погасите баланс до 10% лимита заранее."
                             if ru else f"• {r.card_name}: statement closes {st:%b %d}. Pay it down below 10% of the limit beforehand.")

    aging = {}
    for inq in (report or {}).get("hard_inquiries") or []:
        d = _parse_date(inq.get("date"))
        if not d:
            continue
        stop_scoring = d + timedelta(days=365)
        if today < stop_scoring <= today + timedelta(days=60):
            name = (inq.get("creditor") or "").strip()
            key = (name.upper(), stop_scoring)
            b = _bureau(inq.get("bureau"))
            entry = aging.setdefault(key, [name, set()])
            if b:
                entry[1].add(SHORT[b])
    for (_, stop_scoring), (creditor, bureaus) in sorted(aging.items(), key=lambda x: x[0][1]):
        where = f" ({', '.join(sorted(bureaus))})" if bureaus else ""
        items.append(f"• Запрос {creditor}{where} перестанет влиять на скор примерно {stop_scoring:%d.%m.%Y}."
                     if ru else f"• The {creditor}{where} inquiry should stop affecting your score around {stop_scoring:%b %d, %Y}.")

    if len(scores) >= 2:
        delta = scores[-1].score - scores[0].score
        items.append(f"• Скор: {scores[-1].score} ({delta:+d} с первой записи)." if ru
                     else f"• Score: {scores[-1].score} ({delta:+d} since your first entry).")
    elif not scores:
        items.append("• Добавьте текущий скор в «📈 Мой скор», чтобы видеть прогресс." if ru
                     else "• Add your current score in \"📈 My score\" to track progress.")

    if report_at is None:
        items.append("• Загрузите отчёт — тогда сводка станет точнее." if ru else "• Upload a report to make this digest more precise.")
    elif (today - report_at.date()).days >= 30:
        items.append("• Прошло больше месяца с разбора — пора загрузить свежий отчёт." if ru
                     else "• It's been over a month since your last review; time for a fresh report.")

    if not items:
        return None
    head = "🗓 Ваша сводка на неделю" if ru else "🗓 Your weekly digest"
    goal = f"\n🎯 {goal_text}" if goal_text else ""
    return f"{head}{goal}\n\n" + "\n".join(items)


def report_dict(report_row) -> dict | None:
    if not report_row:
        return None
    try:
        return json.loads(report_row.analysis_json)
    except Exception:
        return None


# ---------- triage: serious negative items vs. "just needs better habits" ----------

SERIOUS_STATUS = re.compile(r"charge|collect|repossess|foreclos|derog|bankrupt|settled|judg|default|write.?off", re.I)


def triage(lang: str, report: dict | None = None, qa_totals: dict | None = None, today: date | None = None) -> dict:
    """Decides the next step deterministically from the analysis (not from free AI text).

    Returns {"level": "serious" | "improve" | "unknown", "items": [...], "reasons": [...]}.
    serious  -> negative/derogatory items the company works on: offer a specialist.
    improve  -> no serious items, score held back by utilization/inquiries/habits: tips + company program.
    unknown  -> not enough data to tell (quick assessment with "don't know"): ask for a report.
    """
    ru = lang == "ru"
    today = today or date.today()
    items, reasons = [], []

    if report is not None and report.get("totals") is not None and qa_totals is None:
        tot = report.get("totals") or {}
        accounts = report.get("accounts") or []
        colls = report.get("collections") or []
        n_coll = max(len(colls), tot.get("collections") or 0)
        charge = sum(1 for a in accounts if re.search(r"charge|write.?off", str(a.get("status") or ""), re.I))
        late = sum(1 for a in accounts if (a.get("late_payments") or 0) > 0)
        other_neg = sum(1 for a in accounts if (a.get("negative") or SERIOUS_STATUS.search(str(a.get("status") or "")))
                        and not re.search(r"charge|write.?off", str(a.get("status") or ""), re.I)
                        and not (a.get("late_payments") or 0) > 0)
        public = report.get("public_records") or []
        if n_coll:
            items.append(f"Коллекции (collections): {n_coll}" if ru else f"Collections: {n_coll}")
        if charge:
            items.append(f"Списанные счета (charge-off): {charge}" if ru else f"Charge-offs: {charge}")
        if late:
            items.append(f"Счета с просрочками (late payments): {late}" if ru else f"Accounts with late payments: {late}")
        if other_neg:
            items.append(f"Другие негативные счета: {other_neg}" if ru else f"Other negative accounts: {other_neg}")
        if public:
            items.append(f"Публичные записи (суд, банкротство): {len(public)}" if ru else f"Public records (judgments, bankruptcy): {len(public)}")
        if not items and (tot.get("negative_accounts") or 0) > 0:
            items.append(f"Негативные счета: {tot['negative_accounts']}" if ru else f"Negative accounts: {tot['negative_accounts']}")
        for x in (report.get("for_specialist") or [])[:5]:
            items.append(str(x))
        util = tot.get("utilization_pct")
        if isinstance(util, (int, float)) and util >= 30:
            reasons.append(f"высокая загрузка карт ({util:.0f}%)" if ru else f"high card utilization ({util:.0f}%)")
        inq = inquiries_last_12m(report, today)
        if inq:
            label = inquiries_label(report, today)
            reasons.append(f"hard inquiries за 12 мес ({label})" if ru else f"hard inquiries in 12 months ({label})")
        return {"level": "serious" if items else "improve", "items": items, "reasons": reasons}

    if qa_totals is not None:
        coll, late = qa_totals.get("collections"), qa_totals.get("negative_accounts")
        if coll == 1:
            items.append("Коллекции или charge-off (со слов клиента)" if ru else "Collections or charge-offs (self-reported)")
        if late == 1:
            items.append("Просрочки за последние 2 года (со слов клиента)" if ru else "Late payments in the last 2 years (self-reported)")
        util = qa_totals.get("utilization_pct")
        if isinstance(util, (int, float)) and util >= 30:
            reasons.append("высокая загрузка карт" if ru else "high card utilization")
        if items:
            return {"level": "serious", "items": items, "reasons": reasons}
        if coll is None or late is None:
            return {"level": "unknown", "items": [], "reasons": reasons}
        return {"level": "improve", "items": [], "reasons": reasons}

    return {"level": "unknown", "items": [], "reasons": []}
