"""Deterministic reader for SmartCredit "Classic 3B Report" PDFs (text from pypdf).

In these PDFs each page's text comes out as the column of field labels first, then the column of values with the
creditor headers inline. So statuses are read from the VALUE lines between one account header and the next, and the
"Days Late - Last 7 Years" groups (label column) are matched to accounts by their order.
"""
import re

TUEE = re.compile(r"^(?P<name>.*?)\s*TransUnion\s+Experian\s+Equifax\s*$")
HISTORY_CODES = re.compile(r"^(?:(?:CO|RP|RF|FC|COL|CL|ND|OK|C|\d{2,3})\s*)+$")
FOOTER = re.compile(r"Classic\s*3B\s*Report|smartcredit\.com|^\d{2}\.\d{2}\.\d{4}", re.I)
TRIPLE = re.compile(r"30:\s*(\d+|[–-]+)\s*60:\s*(\d+|[–-]+)\s*90:\s*(\d+|[–-]+)")
STATUS_LINE = re.compile(r"^(?:(?:Open|Closed|——|—)\s*){2,3}$")
LATE_STATUS = re.compile(r"Late\s+(\d+)\s+Days", re.I)
CHARGE = re.compile(r"Collection\s*/\s*Charge\s*-?\s*off|Charged off|reported as a loss|Profit and loss write-?off|"
                    r"Charge-?off", re.I)
COLLECTION = re.compile(r"Placed for collection|Collection account|Collection Agencies|Factoring Companies|"
                        r"assigned to attorney, collection agency|^(?:——\s*){0,2}Collection(?:\s*——)*$", re.I)
REPO = re.compile(r"Merchandise was taken back|Repossess|Foreclos", re.I)
BUREAUS = ("TransUnion", "Experian", "Equifax")


def is_3b(text: str) -> bool:
    return "Days Late - Last 7 Years" in text and bool(re.search(r"TransUnion\s+Experian\s+Equifax", text))


def _name_like(line: str) -> bool:
    s = line.strip()
    if not s or "REPORTED" in s or "®" in s or FOOTER.search(s) or HISTORY_CODES.match(s):
        return False
    letters = [c for c in s if c.isalpha()]
    return len(letters) >= 2 and not any(c.islower() for c in letters) and len(s) <= 45


def _scores(lines: list[str]) -> dict:
    for i, line in enumerate(lines[:80]):
        m = re.fullmatch(r"\s*(\d{3})\s+(\d{3})\s+(\d{3})\s*", line)
        if m and all(300 <= int(x) <= 850 for x in m.groups()):
            return dict(zip(BUREAUS, (int(x) for x in m.groups())))
    return {}


DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
DATE_TRIPLE = re.compile(r"^(?:(?:\d{2}/\d{2}/\d{4}|——|—)\s*){3}$")
BUREAU_LINE = re.compile(r"^(TransUnion|Experian|Equifax)\s*®?$")
SUMMARY_ROWS = ("total_accounts", "open_accounts", "closed_accounts", "delinquent", "derogatory", "balances",
                "payments", "public_records", "inquiries_2y")


def parse_inquiries(lines: list[str]) -> dict:
    """The Inquiries section: every inquiry is 'date / creditor / bureau' on three lines."""
    found = None
    for l in lines:
        m = re.search(r"We found (\d+) inquir", l)
        if m:
            found = int(m.group(1))
            break
    items = []
    clean = [l.strip() for l in lines if l.strip() and not FOOTER.search(l)]
    for i in range(len(clean) - 2):
        d = DATE_RE.match(clean[i])
        b = BUREAU_LINE.match(clean[i + 2])
        if d and b and not DATE_RE.match(clean[i + 1]) and not BUREAU_LINE.match(clean[i + 1]):
            mo, day, yr = (int(x) for x in d.groups())
            items.append({"date": f"{yr:04d}-{mo:02d}-{day:02d}", "creditor": clean[i + 1], "bureau": b.group(1)})
    by = {}
    for it in items:
        by[it["bureau"]] = by.get(it["bureau"], 0) + 1
    return {"found": found, "items": items, "by_bureau": by}


def parse_summary(lines: list[str]) -> dict:
    """The Summary table (per bureau): its 9 value rows follow the 'TransUnion Experian Equifax' line after
    the Consumer Statement row ('NONE REPORTED ...' or the statements)."""
    for i, l in enumerate(lines[:200]):
        if l.strip() == "TransUnion Experian Equifax" and i > 0 and i + 9 < len(lines):
            rows = [lines[i + 1 + k].split() for k in range(9)]
            if all(len(r) == 3 for r in rows) and rows[0][0].isdigit() and rows[-1][0].isdigit() and "$" in lines[i + 6]:
                return {name: dict(zip(BUREAUS, r)) for name, r in zip(SUMMARY_ROWS, rows)}
    return {}


def parse(text: str) -> dict:
    lines = [l.rstrip() for l in text.splitlines()]
    out = {"ok": False, "scores": _scores(lines), "accounts": [], "inquiries": parse_inquiries(lines),
           "summary": parse_summary(lines)}
    if not is_3b(text):
        return out
    # Values of the last accounts on a page can come AFTER the Public Records / Inquiries text of the label column,
    # so the whole document is scanned; an account block stops at the next header or at "Creditor Contacts".
    end = len(lines)
    # 1. account headers: a "TransUnion Experian Equifax" line whose next line is a masked account number
    heads, prev_tuee = [], -1
    for i, line in enumerate(lines[:end]):
        m = TUEE.match(line.strip())
        if not m:
            continue
        nxt = next((l for l in lines[i + 1:i + 4] if l.strip()), "")
        if "*" in nxt:
            name = m.group("name").strip()
            if not name:
                name = next((lines[j].strip() for j in range(i - 1, prev_tuee, -1) if _name_like(lines[j])), "")
            heads.append((i, name or "?"))
        prev_tuee = i

    # 2. Days Late groups, in document order
    groups = []
    for i, line in enumerate(lines[:end + 40]):
        if line.strip().startswith("Days Late - Last 7 Years"):
            found = []
            for l in lines[i + 1:i + 150]:
                if l.strip().startswith("Days Late"):
                    break
                found += TRIPLE.findall(l)
                if len(found) >= 3:
                    break
            groups.append(found[:3])

    # 3. per account: value lines up to the next header
    for k, (start, name) in enumerate(heads):
        stop = heads[k + 1][0] if k + 1 < len(heads) else end
        block = []
        for l in lines[start + 1:stop]:
            if l.strip().startswith("Creditor Contacts") or l.strip().startswith("CreditorContacts"):
                break
            block.append(l.strip())
        joined = "\n".join(block)
        acc = {"creditor": name, "opened": None, "opened_all": [], "closed": False, "open": False, "statuses": [], "charge_off": False,
               "collection": False, "repossession": False, "derogatory": False, "late_status_days": 0,
               "days_late": {}, "negative_bureaus": []}
        triples = [l for l in block if DATE_TRIPLE.match(l)]
        if len(triples) >= 4:
            dates = []
            for tok in triples[3].split():
                m = re.match(r"(\d{2})/(\d{2})/(\d{4})", tok)
                if m:
                    dates.append(f"{m.group(3)}-{m.group(1)}-{m.group(2)}")
            # TransUnion gives the exact day; Experian/Equifax only the month (01 day)
            acc["opened"] = dates[0] if dates else None
            acc["opened_all"] = dates
        for l in block:
            if STATUS_LINE.match(l):
                if "Closed" in l:
                    acc["closed"] = True
                if "Open" in l:
                    acc["open"] = True
            for d in LATE_STATUS.findall(l):
                acc["late_status_days"] = max(acc["late_status_days"], int(d))
            if re.search(r"\bDerogatory\b", l):
                acc["derogatory"] = True
        agency = bool(re.search(r"Collection Agencies|Factoring Companies|Placed for collection|Collection account", joined, re.I))
        acc["collection"] = agency or bool(COLLECTION.search(joined))
        # a collection agency's own account shows "Collection/Chargeoff" too: it is a collection, not the lender's charge-off
        acc["charge_off"] = bool(re.search(r"Charged off|reported as a loss|Profit and loss write-?off", joined, re.I)) or \
            (bool(CHARGE.search(joined)) and not agency)
        acc["repossession"] = bool(REPO.search(joined))
        for st in ("Collection/Chargeoff", "Late 30 Days", "Late 60 Days", "Late 90 Days", "Late 120 Days",
                   "Late 150 Days", "Late 180 Days", "Current"):
            if st in joined:
                acc["statuses"].append(st)
        if len(groups) == len(heads):
            for bureau, triple in zip(BUREAUS, groups[k]):
                vals = [int(x) if x.isdigit() else 0 for x in triple]
                if any(vals):
                    acc["days_late"][bureau] = dict(zip(("30", "60", "90"), vals))
        acc["negative"] = any([acc["charge_off"], acc["collection"], acc["repossession"], acc["derogatory"],
                               acc["late_status_days"] >= 30, bool(acc["days_late"])])
        out["accounts"].append(acc)
    out["ok"] = bool(heads)
    out["days_late_matched"] = len(groups) == len(heads)
    if out["inquiries"]["items"]:
        link_inquiries(out)
    return out


def issue_text(a: dict, ru: bool = True) -> str:
    parts = []
    if a["charge_off"]:
        parts.append("charge-off (списан как убыток)" if ru else "charge-off")
    if a["collection"] and not a["charge_off"]:
        parts.append("коллекция" if ru else "collection")
    if a["repossession"]:
        parts.append("изъятие залога (repossession)" if ru else "repossession")
    if a["late_status_days"]:
        parts.append(f"статус: просрочка {a['late_status_days']} дней" if ru else f"status: {a['late_status_days']} days late")
    if a["days_late"]:
        worst = max(int(k) for d in a["days_late"].values() for k, v in d.items() if v)
        where = ", ".join(a["days_late"].keys())
        parts.append((f"просрочки в истории до {worst}+ дней ({where})" if ru else f"late payments up to {worst}+ days ({where})"))
    if not parts and a["derogatory"]:
        parts.append("отмечен как Derogatory" if ru else "marked Derogatory")
    if a["closed"] and a["open"]:
        status = "открыт/закрыт по разным бюро" if ru else "open/closed depending on bureau"
    elif a["closed"]:
        status = "закрыт" if ru else "closed"
    else:
        status = "открыт" if ru else "open"
    return f"{a['creditor']} ({status}): " + "; ".join(parts)


def facts_for_ai(parsed: dict) -> str:
    """Compact verified facts put before the report text, so the AI doesn't misread the layout."""
    if not parsed.get("ok"):
        return ""
    rows = []
    for n, a in enumerate(parsed["accounts"], 1):
        flags = [k for k in ("charge_off", "collection", "repossession", "derogatory") if a[k]]
        if a["late_status_days"]:
            flags.append(f"payment status late {a['late_status_days']} days")
        if a["days_late"]:
            flags.append("days late " + ", ".join(f"{b} 30:{d['30']} 60:{d['60']} 90+:{d['90']}" for b, d in a["days_late"].items()))
        state = "OPEN AT SOME BUREAUS, CLOSED AT OTHERS" if a["closed"] and a["open"] else ("CLOSED" if a["closed"] else "OPEN")
        rows.append(f"#{n} {a['creditor']}: {state}; "
                    f"{'NEGATIVE: ' + '; '.join(flags) if a['negative'] else 'no negative marks found'}")
    scores = ", ".join(f"{b} {s}" for b, s in parsed["scores"].items())
    n_neg = sum(1 for a in parsed["accounts"] if a["negative"])
    inq = parsed.get("inquiries") or {}
    inq_line = ""
    if inq.get("items"):
        by = ", ".join(f"{b} {n}" for b, n in inq["by_bureau"].items())
        lk = parsed.get("inquiry_links") or {}
        inq_line = (f"Hard inquiries (last 2 years, counted by code): {len(inq['items'])} entries — {by}. "
                    f"Linked to OPEN accounts (opened on/just after the inquiry): {lk.get('open', 0)}; "
                    f"NOT linked to an open account: {lk.get('closed', 0) + lk.get('none', 0)} "
                    f"(of them {lk.get('closed', 0)} belong to accounts that are now closed). The unlinked ones are for a "
                    "specialist to check whether the client authorized them; never promise their removal. "
                    "The full list is added to the analysis by code: in hard_inquiries return an EMPTY list and in "
                    "summary_text use exactly these numbers.\n")
    return ("VERIFIED FACTS parsed by code from this report (accounts in report order). Trust them over your own reading "
            "of the layout; use the text below for amounts, dates and details:\n"
            + (f"Scores: {scores}\n" if scores else "")
            + f"Negative accounts: exactly {n_neg}. Use this number everywhere.\n" + inq_line
            + "\n".join(rows) + "\n\n")


ALIASES = [("CAPITALONE", "CAPONE"), ("CAPONENA", "CAPONE"), ("BANKOFAMERICA", "BKOFAMER"), ("ALLYFINANCIAL", "ALLY"),
           ("ALLYFINANCI", "ALLY"), ("ALLYFINANC", "ALLY"), ("WELLSFARGO", "WFBNA"), ("JPMORGANCHASE", "JPMCB"),
           ("CHASE", "JPMCB"), ("CITIBANK", "CBNA"), ("CITICARDS", "CBNA"), ("CITI", "CBNA"), ("AMERICANEXPRESS", "AMEX"),
           ("TBOMMILESTO", "MILESTONE"), ("TBOMMILESTONE", "MILESTONE"), ("LANDMARKCRU", "LANDMARK"),
           ("LANDMARKCREDITUNION", "LANDMARK"), ("ONEMAINFINANCIAL", "ONEMAIN"), ("DISCOVERCARD", "DISCOVER"),
           ("DISCOVERC", "DISCOVER"), ("SYNCB", "SYNCHRONY"), ("SANTANDERCONSUMERUSA", "SANTANDER"),
           ("CONSUMERFINANCIALSVC", "CONSUMERFIN"), ("CFSOFPALATINE", "CONSUMERFIN")]


def creditor_key(name: str) -> str:
    n = re.sub(r"[^A-Z0-9]", "", (name or "").upper())
    n = re.sub(r"^\d+CREDIT", "", n)  # "700 CREDIT/PATRICK BMW" is a dealer platform, keep the dealer part
    for a, b in ALIASES:
        if n.startswith(a):
            return b
    return n


def same_creditor(a: str, b: str) -> bool:
    ka, kb = creditor_key(a), creditor_key(b)
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    short, long_ = sorted((ka, kb), key=len)
    return len(short) >= 4 and long_.startswith(short)


def link_inquiries(parsed: dict, before_days: int = 45, after_days: int = 35) -> dict:
    """Each account claims, per bureau, the ONE inquiry closest to its opening date (on the day or shortly before;
    up to a month after is allowed because Experian/Equifax show only the month of opening), plus same-day duplicates
    from that creditor. Other inquiries from the same creditor were separate applications and stay unlinked.
    An inquiry claimed by an open account is 'open'; by a closed account only, 'closed'."""
    from datetime import date as _d

    def to_date(x):
        try:
            y, m, d = (int(v) for v in x.split("-"))
            return _d(y, m, d)
        except Exception:
            return None

    items = (parsed.get("inquiries") or {}).get("items", [])
    for inq in items:
        inq["linked"], inq["linked_account"], inq["linked_opened"] = None, None, None
    for a in parsed.get("accounts", []):
        if not a.get("opened"):
            continue
        state = "closed" if a["closed"] and not a["open"] else "open"
        opened = [o for o in (to_date(x) for x in (a.get("opened_all") or [a["opened"]])) if o]
        by_bureau = {}
        for inq in items:
            d = to_date(inq["date"])
            if not d or not same_creditor(inq["creditor"], a["creditor"]):
                continue
            gaps = [(o - d).days for o in opened if -after_days <= (o - d).days <= before_days]
            if not gaps:
                continue
            # prefer inquiries on/before the opening date, the closer the better
            score = min(g if g >= 0 else -g * 2 for g in gaps)
            by_bureau.setdefault(inq["bureau"], []).append((score, inq["date"], inq))
        for bureau, cands in by_bureau.items():
            best_date = min(cands)[1]
            for _, d, inq in cands:
                if d != best_date:
                    continue
                if inq["linked"] is None or (inq["linked"] == "closed" and state == "open"):
                    inq["linked"], inq["linked_account"], inq["linked_opened"] = state, a["creditor"], a["opened"]
    stats = {"open": 0, "closed": 0, "none": 0, "not_open_by_bureau": {}}
    for inq in items:
        key = inq["linked"] or "none"
        stats[key] += 1
        if key != "open":
            stats["not_open_by_bureau"][inq["bureau"]] = stats["not_open_by_bureau"].get(inq["bureau"], 0) + 1
    parsed["inquiry_links"] = stats
    return stats
