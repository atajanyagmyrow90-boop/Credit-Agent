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
        if acc.get("type") == "revolving" and not account_is_closed(acc) and words and any(w in name for w in words):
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


CHARGE_RE = re.compile(r"charge\s*-?\s*off|chargeoff|charged\s*-?\s*off|write.?off|reported as a loss", re.I)
COLLECTION_RE = re.compile(r"collection", re.I)
LATE_RE = re.compile(r"late\s*(30|60|90|120|150|180)|\b(30|60|90|120|150|180)\s*days|past\s*due", re.I)


def account_flag(a: dict) -> str | None:
    """'charge_off' | 'collection' | 'late' | 'other' | None for one account, from every field the AI returned."""
    text = " ".join(str(a.get(k) or "") for k in ("status", "payment_status", "remarks", "note"))
    history = str(a.get("history_codes") or "")
    if a.get("charge_off") or CHARGE_RE.search(text) or re.search(r"\bCO\b", history):
        return "charge_off"
    if a.get("collection") or COLLECTION_RE.search(text) or re.search(r"\bCOL\b|\bCL\b", history):
        return "collection"
    if (a.get("late_payments") or 0) > 0 or (a.get("worst_late_days") or 0) >= 30 or LATE_RE.search(text) \
            or re.search(r"\b(30|60|90|120|150|180)\b", history):
        return "late"
    if a.get("negative") or SERIOUS_STATUS.search(text):
        return "other"
    return None


# Field labels whose values describe the account's condition in 3-bureau reports (SmartCredit, IdentityIQ, etc.)
FIELD_RE = re.compile(r"^\s*(payment status|account status|account rating|creditor remarks|remarks|comments?|status)\b", re.I)
SCAN_PATTERNS = [
    ("Collection/Charge-off", re.compile(r"collection\s*/\s*charge\s*-?\s*off|charge\s*-?\s*off|chargeoff|charged\s*-?\s*off|"
                                         r"reported as a loss|profit and loss|write.?off", re.I)),
    ("Collection", re.compile(r"placed for collection|collection account|in collection|collection agency", re.I)),
    ("Late payment", re.compile(r"late\s*(30|60|90|120|150|180)\s*days|(30|60|90|120|150|180)\s*days\s*(past due|late)", re.I)),
    ("Repossession", re.compile(r"repossess", re.I)),
    ("Foreclosure", re.compile(r"foreclos", re.I)),
    ("Settled for less", re.compile(r"settled for less|settlement accepted", re.I)),
]
HEADER_RE = re.compile(r"^[A-Z0-9][A-Z0-9&.,'/ \-]{2,45}$")
NOT_HEADER = re.compile(r"^(TRANSUNION|EXPERIAN|EQUIFAX|ACCOUNT|PAYMENT|DATE|BALANCE|HIGH|CREDIT|LAST|PAST|TERM|CLOSED|OPEN|"
                        r"DISPUTE|CREDITOR|REVOLVING|INSTALLMENT|MORTGAGE|INDIVIDUAL|JOINT|PAID|CURRENT|N/A|NONE)", re.I)


def scan_text(text: str) -> list[dict]:
    """Safety net that does not depend on the AI: finds negative statuses in the account fields of the raw report text.
    Only looks at lines with a status/remarks label (and the 2 lines after it), so legends and explanations don't count."""
    lines = text.splitlines()
    found, seen = [], set()
    creditor = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if HEADER_RE.match(stripped) and not NOT_HEADER.match(stripped) and sum(c.isalpha() for c in stripped) >= 3:
            creditor = stripped
        if not FIELD_RE.match(stripped):
            continue
        # the field's own line plus its wrapped continuation lines (stop at the next field or account header)
        parts = [stripped]
        for nxt in lines[i + 1:i + 3]:
            n = nxt.strip()
            if not n or FIELD_RE.match(n) or (HEADER_RE.match(n) and not NOT_HEADER.match(n)) or re.match(r"^[A-Z][a-z]+( [A-Z][a-z]+)* ", n) and ":" in n:
                break
            if re.match(r"^(account|high|balance|date|credit|last|past|term|payment|creditor|dispute|closed)\b", n, re.I):
                break
            parts.append(n)
        window = " ".join(parts)
        for issue, rx in SCAN_PATTERNS:
            if rx.search(window):
                key = (creditor or "?", issue)
                if key not in seen:
                    seen.add(key)
                    found.append({"creditor": creditor or "", "issue": issue})
                break
    return found


def _norm(name: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (name or "").lower()) if len(w) > 2 and w not in {"bank", "the", "card", "usa", "inc"}}


CLOSED_RE = re.compile(r"\bclosed\b|paid and closed|transferred|closed by (credit )?grantor", re.I)


def account_is_closed(a: dict) -> bool:
    if a.get("is_open") is False or a.get("closed_date"):
        return True
    return bool(CLOSED_RE.search(str(a.get("status") or "")))


def scan_closed(text: str) -> set[str]:
    """Creditor headers whose block has 'Account Status ... Closed' or a real Closed Date (safety net, no AI)."""
    closed, creditor = set(), None
    for line in text.splitlines():
        stripped = line.strip()
        if HEADER_RE.match(stripped) and not NOT_HEADER.match(stripped) and sum(c.isalpha() for c in stripped) >= 3:
            creditor = stripped
            continue
        if not creditor:
            continue
        if re.match(r"^\s*account status\b.*\bclosed\b", stripped, re.I) or \
                re.match(r"^\s*closed date\b.*\d{1,2}/\d{1,2}/\d{2,4}", stripped, re.I):
            closed.add(creditor)
    return closed


def apply_closed(report: dict, closed_creditors: set[str]) -> dict:
    """Marks closed accounts and recomputes open-account count and utilization from open revolving accounts only."""
    accounts = report.get("accounts") or []
    for a in accounts:
        words = _norm(a.get("creditor"))
        if any(words and words & _norm(c) for c in closed_creditors):
            a["is_open"] = False
            if not CLOSED_RE.search(str(a.get("status") or "")):
                a["status"] = (f"{a.get('status')} / Closed" if a.get("status") else "Closed").replace("Open / ", "")
    if not accounts:
        return report
    tot = report.setdefault("totals", {})
    open_accts = [a for a in accounts if not account_is_closed(a)]
    tot["open_accounts"] = len(open_accts)
    rev = [a for a in open_accts if a.get("type") == "revolving"
           and isinstance(a.get("limit"), (int, float)) and a["limit"] > 0 and isinstance(a.get("balance"), (int, float))]
    if rev:
        bal, lim = sum(a["balance"] for a in rev), sum(a["limit"] for a in rev)
        tot["revolving_balance"], tot["revolving_limit"] = bal, lim
        tot["utilization_pct"] = round(bal / lim * 100, 1)
    elif any(a.get("type") == "revolving" for a in accounts):
        tot["utilization_pct"] = None  # only closed cards: no utilization to speak of
    return report


def merge_scan(report: dict, flags: list[dict], lang: str) -> dict:
    """Adds negatives the AI missed (found by scan_text) so the client is routed to a specialist."""
    if not flags:
        return report
    ru = lang == "ru"
    accounts = report.get("accounts") or []
    flagged_by_ai = [a for a in accounts if account_flag(a)]
    added = []
    for f in flags:
        words = _norm(f["creditor"])
        match = next((a for a in accounts if words and words & _norm(a.get("creditor"))), None)
        if match is not None and account_flag(match):
            continue  # the AI already saw it
        name = f["creditor"] or ("счёт" if ru else "account")
        line = f"{name}: {f['issue']}" + (" (найдено в тексте отчёта)" if ru else " (found in the report text)")
        if match is not None:
            # the account is in the analysis but the AI read it as clean: mark it, it is counted from now on
            match["negative"] = True
            if f["issue"].startswith("Collection/Charge"):
                match["charge_off"] = True
            elif f["issue"].startswith("Collection"):
                match["collection"] = True
            elif f["issue"].startswith("Late"):
                match["late_payments"] = max(match.get("late_payments") or 0, 1)
        else:
            report["for_specialist"] = list(report.get("for_specialist") or []) + [line]
        added.append(line)
    if added:
        tot = report.setdefault("totals", {})
        tot["negative_accounts"] = max(tot.get("negative_accounts") or 0, len(flagged_by_ai) + len(added))
        report["scan_added"] = added
        # drop the AI's own "no negatives" claims, which are now wrong
        for key in ("summary_text", "plan"):
            if report.get(key):
                report[key] = "\n".join(l for l in str(report[key]).splitlines() if not NO_NEG_RE.search(l))
    return report


NO_NEG_RE = re.compile(r"(нет|не найден|не обнаружен|отсутству)\w*[^.\n]{0,40}негатив|негатив\w*[^.\n]{0,40}(нет|не найден|не обнаружен|отсутству)|"
                       r"no (negative|derogatory)|without (any )?negative|clean (credit )?(history|report)|чист\w+ (кредитн\w+ )?истори", re.I)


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
        kinds = [account_flag(a) for a in accounts]
        charge = kinds.count("charge_off")
        late = kinds.count("late")
        other_neg = kinds.count("collection") + kinds.count("other")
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


def _key(name: str) -> str:
    n = re.sub(r"[^A-Z0-9]", "", (name or "").upper())
    for a, b in (("BANKOFAMERICA", "BKOFAMER"), ("CAPITALONE", "CAPONE"), ("AMERICANEXPRESS", "AMEX"),
                 ("WELLSFARGO", "WFBNA"), ("JPMORGANCHASE", "JPMCB"), ("CHASE", "JPMCB"), ("DISCOVER", "DISCOVERC")):
        n = n.replace(a, b)
    return n[:7]


NUM_INQ_RE = re.compile(r"(\d+)(\s+(?:hard\s+)?(?:запрос\w*|inquir\w*))", re.I)
NUM_NEG_RE = re.compile(r"(\d+)(\s+(?:негативн\w*|отрицательн\w*|negative|derogatory))", re.I)


def merge_parsed(report: dict, parsed: dict, lang: str, has_image_pages: bool = False) -> dict:
    """Code-parsed facts (parser3b) win over the AI's reading for open/closed and negatives."""
    import parser3b
    if not parsed or not parsed.get("ok"):
        return report
    ru = lang == "ru"
    facts = parsed["accounts"]
    if parsed.get("scores"):
        report["scores"] = [{"bureau": b, "model": None, "score": s} for b, s in parsed["scores"].items()]
    accounts = report.setdefault("accounts", [])
    used, mapping = set(), {}
    for a in accounts:  # 1) by fact number
        n = a.get("fact_no")
        if isinstance(n, int) and 1 <= n <= len(facts) and n - 1 not in used:
            mapping[id(a)] = n - 1
            used.add(n - 1)
    for a in accounts:  # 2) by name, in order
        if id(a) in mapping:
            continue
        k = next((i for i, f in enumerate(facts) if i not in used and _key(f["creditor"]) == _key(a.get("creditor"))), None)
        if k is not None:
            mapping[id(a)] = k
            used.add(k)
    for a in accounts:
        if id(a) not in mapping:
            continue
        f = facts[mapping[id(a)]]
        if f["closed"]:
            a["is_open"] = False
            if not CLOSED_RE.search(str(a.get("status") or "")):
                a["status"] = "Closed"
        if f["negative"]:
            a["negative"] = True
            a["charge_off"] = a.get("charge_off") or f["charge_off"]
            a["collection"] = a.get("collection") or (f["collection"] and not f["charge_off"])
            lates = sum(d["30"] + d["60"] + d["90"] for d in f["days_late"].values()) if f["days_late"] else 0
            if f["late_status_days"] or lates:
                a["late_payments"] = max(a.get("late_payments") or 0, lates, 1)
        a["creditor"] = f["creditor"] if not a.get("creditor") else a["creditor"]
    # facts the AI left out entirely
    missing = [f for i, f in enumerate(facts) if i not in used]
    for f in missing:
        accounts.append({"creditor": f["creditor"], "type": "other", "status": "Closed" if f["closed"] else "Open",
                         "is_open": not f["closed"], "negative": f["negative"], "charge_off": f["charge_off"],
                         "collection": f["collection"] and not f["charge_off"],
                         "late_payments": 1 if (f["late_status_days"] or f["days_late"]) else 0,
                         "from_parser": True})
    negatives = [parser3b.issue_text(f, ru) for f in facts if f["negative"]]
    report["verified_negatives"] = negatives
    tot = report.setdefault("totals", {})
    # AI-only negatives count only when part of the report was read from page images (the parser can't see those)
    ai_only = [a for a in accounts if id(a) not in mapping and not a.get("from_parser") and account_flag(a)] \
        if has_image_pages else []
    if not has_image_pages:
        # the whole report was read by code: accounts the AI listed that the report doesn't have are dropped
        accounts[:] = [a for a in accounts if id(a) in mapping or a.get("from_parser")]
        report["accounts"] = accounts
    tot["negative_accounts"] = len(negatives) + len(ai_only)
    # inquiries counted by code replace the AI's (often partial) list
    inq = parsed.get("inquiries") or {}
    if inq.get("items"):
        report["hard_inquiries"] = inq["items"]
        tot["hard_inquiries"] = len(inq["items"])
        tot["hard_inquiries_by_bureau"] = {b: inq["by_bureau"].get(b, 0) for b in ("Equifax", "Experian", "TransUnion")}
        if parsed.get("inquiry_links"):
            report["inquiry_links"] = parsed["inquiry_links"]
        if inq.get("found") and inq["found"] != len(inq["items"]):
            report["inquiries_note"] = f"{len(inq['items'])} of {inq['found']}"
    # inquiry numbers in the AI's text must be one of the verified counts
    if inq.get("items"):
        lk = parsed.get("inquiry_links") or {}
        allowed = {len(inq["items"]), *inq["by_bureau"].values(), lk.get("open", -1),
                   lk.get("closed", -1) + lk.get("none", 0)}
        total = len(inq["items"])
        for key in ("summary_text", "plan"):
            if report.get(key):
                report[key] = NUM_INQ_RE.sub(lambda m: m.group(0) if int(m.group(1)) in allowed
                                             else f"{total}{m.group(2)}", report[key])
    # the AI's own numbers in its text must match the verified count
    n = tot["negative_accounts"]
    for key in ("summary_text", "plan"):
        if report.get(key):
            report[key] = NUM_NEG_RE.sub(lambda m: f"{n}{m.group(2)}" if m.group(1) != str(n) else m.group(0), report[key])
    tot["collections"] = max(tot.get("collections") or 0, sum(1 for f in facts if f["collection"] and not f["charge_off"]))
    if negatives:
        for key in ("summary_text", "plan"):
            if report.get(key):
                report[key] = "\n".join(l for l in str(report[key]).splitlines() if not NO_NEG_RE.search(l))
    return apply_closed(report, set())


def compact_report(data: dict, max_chars: int = 20000) -> str:
    """Everything the chat assistant needs from the latest analysis, as compact text (no truncated JSON)."""
    out = []
    if data.get("scores"):
        out.append("Scores: " + ", ".join(f"{x.get('bureau')} {x.get('score')}" for x in data["scores"] if x.get("score")))
    tot = data.get("totals") or {}
    keys = ("open_accounts", "negative_accounts", "collections", "hard_inquiries", "utilization_pct",
            "revolving_balance", "revolving_limit", "oldest_account_years")
    out.append("Totals: " + ", ".join(f"{k}={tot[k]}" for k in keys if tot.get(k) is not None))
    if tot.get("hard_inquiries_by_bureau"):
        out.append("Hard inquiries by bureau: " + ", ".join(f"{b} {n}" for b, n in tot["hard_inquiries_by_bureau"].items()))
    if data.get("verified_negatives"):
        out.append("Negative items (verified):\n" + "\n".join(f"- {x}" for x in data["verified_negatives"]))
    accts = []
    for a in (data.get("accounts") or [])[:60]:
        flag = account_flag(a)
        bits = [a.get("creditor") or "?", a.get("type") or "", "closed" if account_is_closed(a) else "open"]
        if a.get("balance") is not None:
            bits.append(f"bal {a['balance']}")
        if a.get("limit"):
            bits.append(f"limit {a['limit']}")
        if flag:
            bits.append(f"NEGATIVE: {flag}")
        accts.append(" | ".join(str(b) for b in bits if b != ""))
    if accts:
        out.append("Accounts:\n" + "\n".join(f"- {x}" for x in accts))
    inq = data.get("hard_inquiries") or []
    if inq:
        short = {"TransUnion": "TU", "Experian": "EX", "Equifax": "EQ"}
        lk = data.get("inquiry_links")
        if lk:
            out.append(f"Inquiry check (by code): linked to open accounts {lk['open']}, NOT linked to an open account "
                       f"{lk['closed'] + lk['none']} (of them {lk['closed']} from accounts now closed). Unlinked ones: a "
                       "specialist checks whether the client authorized them; never promise removal.")

        def tag(i):
            if i.get("linked") == "open":
                return f" → linked: {i.get('linked_account')} (open, opened {i.get('linked_opened')})"
            if i.get("linked") == "closed":
                return f" → not linked to an open account (belongs to closed {i.get('linked_account')})"
            return " → NOT linked to any account" if lk else ""
        out.append(f"Hard inquiries, full list ({len(inq)}):\n" + "\n".join(
            f"- {i.get('date') or '?'} {i.get('creditor')} ({short.get(i.get('bureau'), i.get('bureau') or '?')}){tag(i)}"
            for i in inq))
    for k in ("collections", "public_records", "for_specialist"):
        if data.get(k):
            out.append(f"{k}: " + json.dumps(data[k], ensure_ascii=False)[:2000])
    text = "\n".join(out)
    return text[:max_chars]


def staff_notes(data: dict, created_at=None) -> str:
    """Case notes for the specialist (Russian), from the client's latest report analysis."""
    out = []
    if created_at:
        out.append(f"Отчёт загружен: {created_at:%m/%d/%y}")
    if data.get("scores"):
        out.append("Скоры: " + " · ".join(f"{x.get('bureau')} {x.get('score')}" for x in data["scores"] if x.get("score")))
    tot = data.get("totals") or {}
    row = []
    for key, label in (("open_accounts", "открытых счетов"), ("negative_accounts", "негативных"),
                       ("collections", "коллекций"), ("utilization_pct", "загрузка карт, %")):
        if tot.get(key) is not None:
            row.append(f"{label}: {tot[key]}")
    if row:
        out.append(" · ".join(row))
    if data.get("verified_negatives"):
        out.append("\nНегативные записи (проверено по отчёту):")
        out += [f"• {x}" for x in data["verified_negatives"]]
    elif data.get("for_specialist"):
        out.append("\nНа проверку специалисту:")
        out += [f"• {x}" for x in data["for_specialist"]]
    by = tot.get("hard_inquiries_by_bureau")
    lk = data.get("inquiry_links")
    if tot.get("hard_inquiries") is not None:
        line = f"\nHard inquiries за 2 года: {tot['hard_inquiries']}"
        if by:
            line += " (" + " · ".join(f"{b} {n}" for b, n in by.items()) + ")"
        out.append(line)
        if lk:
            out.append(f"Связаны с открытыми счетами: {lk['open']} · без открытого счёта: {lk['closed'] + lk['none']} "
                       f"(из них {lk['closed']} — от закрытых счетов)")
    if data.get("blank_pages"):
        out.append(f"\n⚠️ Отчёт неполный: {data['blank_pages']} пустых стр. (разделы не загрузились) — попросить клиента пересохранить.")
    if data.get("image_pages"):
        out.append(f"ℹ️ {data['image_pages']} стр. были картинками — прочитаны ИИ, сверить с оригиналом.")
    if data.get("summary_text"):
        out.append("\nРазбор для клиента (кратко):\n" + str(data["summary_text"])[:1500])
    return "\n".join(out).strip()
