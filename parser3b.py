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


def parse(text: str) -> dict:
    lines = [l.rstrip() for l in text.splitlines()]
    out = {"ok": False, "scores": _scores(lines), "accounts": []}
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
        acc = {"creditor": name, "closed": False, "open": False, "statuses": [], "charge_off": False,
               "collection": False, "repossession": False, "derogatory": False, "late_status_days": 0,
               "days_late": {}, "negative_bureaus": []}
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
    return ("VERIFIED FACTS parsed by code from this report (accounts in report order). Trust them over your own reading "
            "of the layout; use the text below for amounts, dates, inquiries and details:\n"
            + (f"Scores: {scores}\n" if scores else "") + "\n".join(rows) + "\n\n")
