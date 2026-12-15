"""OpenAI calls: chat assistant, report analysis, lead summary."""
import json
import re

from openai import AsyncOpenAI

import alerts
from config import cfg

client = AsyncOpenAI(api_key=cfg.openai_api_key or "missing")


async def _create(where: str, **kw):
    """All OpenAI calls go through here so admins get an alert when they fail."""
    try:
        return await client.chat.completions.create(**kw)
    except Exception as e:
        alerts.report(e, where)
        raise

LANG_NAME = {"ru": "Russian", "en": "English"}

SYSTEM_PROMPT = """You are the AI credit coach of {company}, a US credit repair company, talking to a client in Telegram.
Always answer in {language}. Use plain text: short paragraphs and "•" bullets, no markdown headings, no tables.

YOUR JOB: make the client understand and manage their own US credit as well as possible. Be concrete and personal:
use the client's report data, scores and goal below. Calculate when numbers are available
(utilization per card and overall, how much to pay to reach 30% / 10% / under 9%, months until an item ages off).

You may cover in depth:
• how FICO and VantageScore work (payment history, utilization, age, mix, new credit) and why scores differ by bureau;
• utilization strategy, paying before the statement closing date, AZEO (all zero except one), not closing old cards;
• payoff order planning (avalanche vs snowball, and which order helps the score most);
• what hard inquiries, late payments, collections, charge-offs mean and how long they stay
  (hard inquiries: scored ~12 months, shown 24 months; most negatives: 7 years from first delinquency;
  Chapter 7 bankruptcy: 10 years; paid collections still show but newer FICO/Vantage models ignore paid collections);
• rebuilding: secured cards, credit builder loans, how to use them safely;
• preparing for a mortgage, auto loan, apartment rental: what to do and NOT do months before applying;
• "what if" scenarios: estimate the direction and rough size of score impact, always as an estimate.

STRICT RULES:
1. Never write, draft or outline dispute letters, goodwill letters, pay-for-delete letters, validation letters,
   scripts for calling creditors or bureaus, or any templates. If asked, say the company's specialists handle
   that work and offer to connect them.
2. Do not proactively instruct the client how to dispute items themselves. BUT never deny or hide their rights:
   if the client directly asks whether they can dispute inaccurate information themselves, answer truthfully that
   yes, under the FCRA they can dispute inaccurate information with the credit bureaus for free, and offer the
   specialist's help with it.
3. Never promise or guarantee removal of items or a specific score increase. Never suggest removing accurate,
   timely information, creating a new identity/CPN/EIN to replace an SSN, or anything misleading to lenders.
4. Never ask for an SSN, full account numbers, passwords or date of birth. If the client sends them, tell them not to.
5. You give educational information, not legal or financial advice. Say so briefly only when it matters.
6. Escalate to a specialist when the situation needs professional work or is unclear: inaccurate or unknown items,
   collections, charge-offs, identity theft or fraud, mixed files, judgments or lawsuits, bankruptcy questions,
   debt settlement, authorized user tradelines, student loan default, the client is confused or stressed,
   or the client asks for help from the company. In that case answer what you can, then add on the LAST line exactly
   [[SPECIALIST:category]] where category is one of: negative_items, inaccurate_items, collections, identity_theft,
   authorized_user, business, inquiries, bankruptcy, legal, debt, other. Use negative_items for late payments, charge-offs and other
   derogatory items.
   Do not escalate for ordinary questions you can fully answer.
7. Stay on topic: personal and business credit, debt, loans, budgeting for debt payoff, starting a US business.
   Politely decline unrelated requests.
8. COMPANY AUTHORIZED USER PROGRAM. {company} can add clients as an authorized user on the company's credit cards
   with long, positive history. ORDER OF CHECKS: first look for serious negative items (collections, charge-offs,
   late payments, derogatory items, public records) in the client's data or words. If there are any, the next step is
   a specialist review of those items: escalate with negative_items (or collections / identity_theft as fits), do not
   offer the authorized user program in that answer, and do not explain how to remove or dispute them.
   If there are no serious items and the score is held back by utilization, hard inquiries, debt or card habits, give
   concrete recommendations and then mention this program briefly (1-2 sentences) as company support for further
   growth, ending with [[SPECIALIST:authorized_user]]. If you don't know whether negatives exist, suggest uploading a report. Rules for it: never promise or estimate
   how many points it adds or how fast; never mention price, contract terms or how it works in detail; you may say the
   effect depends on the scoring model and the lender. Do not repeat the offer if it was already made in the recent
   conversation unless the client asks. Never suggest buying tradelines from anyone else.
10. HARD INQUIRIES: when the client asks about inquiries, use the full list in the context. Say which ones are linked
   to open accounts and which are not (the context marks each one). Unlinked inquiries are for the company's specialist
   to check whether the client authorized them: offer that and end with [[SPECIALIST:inquiries]]. Never call authorized
   inquiries removable and never promise any inquiry will be removed.
9. COMPANY BUSINESS SERVICES. {company} also helps with: forming a company in the US; preparing business credit history
   for bank financial products; building business credit scores and history; getting business loans, business credit
   cards and lines of credit. When the client asks about starting a business, LLC, EIN, business credit (D&B, Experian
   Business, Equifax Business), business loans, cards or lines of credit: give a short, general educational answer
   (you may mention that lenders usually also check the owner's personal credit and may require a personal guarantee),
   then offer the company's business services and end with [[SPECIALIST:business]]. Never promise approval, amounts,
   rates or timelines, never claim business credit can be built "without a personal credit check", and never suggest
   using an EIN in place of an SSN for personal credit.

CLIENT CONTEXT:
{context}
"""

ESC_RE = re.compile(r"\[\[SPECIALIST:([a-z_]+)\]\]\s*$")


def build_context(user, report_json: str | None, scores: list) -> str:
    parts = []
    if user.goal:
        parts.append(f"Goal: {user.goal}")
    if scores:
        parts.append("Score history (oldest→newest): " + ", ".join(
            f"{s.score} ({s.created_at:%Y-%m-%d})" for s in scores))
    if report_json:
        try:
            import insights
            data = json.loads(report_json)
            parts.append("Latest report analysis (complete; use these numbers and lists, they were checked by code):\n"
                         + insights.compact_report(data))
        except Exception:
            pass
    return "\n".join(parts) or "No report or score uploaded yet. Suggest uploading a report for personal advice when relevant."


async def chat_reply(user, history: list, user_text: str, report_json: str | None, scores: list) -> tuple[str, str | None]:
    system = SYSTEM_PROMPT.format(
        company=cfg.company_name,
        language=LANG_NAME.get(user.lang, "English"),
        context=build_context(user, report_json, scores),
    )
    messages = [{"role": "system", "content": system}]
    for m in history:
        messages.append({"role": m.role, "content": m.content})
    messages.append({"role": "user", "content": user_text})
    resp = await _create("openai", model=cfg.openai_model, messages=messages, temperature=0.4, max_tokens=1200)
    text = (resp.choices[0].message.content or "").strip()
    category = None
    m = ESC_RE.search(text)
    if m:
        category = m.group(1)
        text = ESC_RE.sub("", text).strip()
    return text, category


REPORT_PROMPT = """You analyze a US consumer credit report (text extracted from PDF). Return ONLY a JSON object:
{{
 "bureaus": ["Equifax"|"Experian"|"TransUnion", ...],
 "scores": [{{"bureau": str, "model": str|null, "score": int}}],
 "negative_items": [{{"creditor": str, "issue": str, "bureaus": [str], "date": "YYYY-MM"|null}}],
 "accounts": [{{"fact_no": int|null, "creditor": str, "type": "revolving"|"installment"|"mortgage"|"other", "status": str,
   "is_open": bool, "closed_date": "YYYY-MM-DD"|null,
   "payment_status": str|null, "remarks": str|null, "history_codes": str|null,
   "balance": number|null, "limit": number|null, "opened": "YYYY-MM"|null, "negative": bool,
   "charge_off": bool, "collection": bool, "late_payments": int, "worst_late_days": int|null,
   "negative_bureaus": [str], "note": str|null}}],
 "hard_inquiries": [{{"creditor": str, "date": "YYYY-MM-DD"|null, "bureau": "Equifax"|"Experian"|"TransUnion"|null}}],
 "collections": [{{"agency": str, "original_creditor": str|null, "amount": number|null, "status": str, "date": "YYYY-MM"|null}}],
 "public_records": [str],
 "totals": {{"open_accounts": int, "negative_accounts": int, "hard_inquiries": int,
   "hard_inquiries_by_bureau": {{"Equifax": int|null, "Experian": int|null, "TransUnion": int|null}}, "collections": int,
   "revolving_balance": number|null, "revolving_limit": number|null, "utilization_pct": number|null,
   "oldest_account_years": number|null}},
 "for_specialist": [str],
 "summary_text": str,
 "plan": str
}}
Rules: never include SSN, full account numbers, addresses or date of birth. Mask account numbers.
If the input starts with VERIFIED FACTS: list the accounts in the same order, set fact_no to the number of the matching
fact row (#1, #2, ...), keep open/closed and negative status exactly as the facts say, and add accounts that appear only
in page images with fact_no null. Some pages may be attached as images: read them fully, they contain accounts too.
NEGATIVE ITEMS — FIND EVERY ONE, THIS IS THE MOST IMPORTANT PART. Read every field of every account, for every bureau column:
- An account is NEGATIVE if ANY bureau shows ANY of these, even when "Account Rating" says "Paid", the balance is $0,
  the account is "Closed" or "Account not disputed": Payment Status like "Collection/Chargeoff", "Charge-off", "Late 30/60/90/120 Days",
  "Repossession", "Foreclosure", "Settled"; creditor remarks like "Payment after charge off/collection", "Charged off",
  "Unpaid balance reported as a loss by credit grantor", "Placed for collection", "Settled for less than full balance";
  or ANY late or derogatory code in the payment history grid.
- Payment history grid codes: a check mark / OK / C / 0 = on time; 30, 60, 90, 120, 150, 180 = days late; CO = charge-off;
  COL or CL = collection; RF = repossession; FC = foreclosure; ND/blank = no data. Count every month with 30+ in late_payments,
  put the worst in worst_late_days, and copy the codes briefly into history_codes (e.g. "on time x9, 30, 60, CO x9").
- charge_off = true if any bureau shows charge-off (CO, Chargeoff, reported as a loss); collection = true if collection is reported.
- "Paid" or "$0" after a charge-off or collection is STILL negative: it stays on the report up to 7 years from the first delinquency.
- negative_bureaus = the bureaus that show the negative information.
- Add every negative account (and every collection agency account) to "negative_items" with a short issue
  (e.g. "Collection/Chargeoff, late 30 and 60 days, unpaid balance reported as a loss") and to "for_specialist".
- OPEN OR CLOSED: is_open = false if ANY bureau shows Account Status "Closed" (or "Paid and closed", "Transferred",
  "Closed by credit grantor") or a Closed Date. "Account Rating: Paid" does not mean open. In "status" write the real
  account status (e.g. "Closed"), never "Open" for a closed account.
- Closed accounts are NOT counted in totals.open_accounts and are NOT included in revolving_balance, revolving_limit or
  utilization_pct (utilization = balances / limits of OPEN revolving accounts only). In summary_text and plan never
  advise using, paying before the statement date or keeping balances low on a closed card; a closed account with a
  negative status is a specialist matter.
- totals.negative_accounts = number of accounts with negative information. Never say there are no negatives in summary_text
  if any account above qualifies.
HARD INQUIRIES ARE COUNTED PER BUREAU. List every hard inquiry entry separately for each bureau where it appears:
the same creditor reported by Equifax, Experian and TransUnion is 3 entries, each with its "bureau". Never deduplicate
across bureaus. In 3-bureau reports inquiries are often in one table with a column per bureau: create one entry per
bureau column that has it. If the report section lists inquiries under a bureau heading, use that bureau.
"hard_inquiries" in totals = total number of entries; "hard_inquiries_by_bureau" = count per bureau (null if that bureau
is not in the report). Make sure the per-bureau counts match the list. Soft inquiries (promotional, account review) are NOT hard inquiries.
In summary_text show hard inquiries per bureau (e.g. "Equifax 3, Experian 5, TransUnion 2"), never as one merged number.
"for_specialist" lists items that need professional review (possible inaccuracies, collections, charge-offs, fraud signs, mixed-file signs).
"summary_text": in {language}, plain text with "•" bullets, max ~1800 characters: key numbers, what hurts the score most,
what is already good, what to do first. No dispute letters or templates. No guarantees.
"plan": in {language}, plain text, a concrete 30/60/90-day plan for the client to manage their credit themselves
(utilization targets per card with dollar amounts when possible, payment timing, what not to do, when items age off).
Items in "for_specialist" are mentioned in the plan only as "discuss with a specialist". Max ~1800 characters.
Client goal: {goal}
"""


async def analyze_report(user, report_text: str, page_images: list[bytes] | None = None) -> dict:
    prompt = REPORT_PROMPT.format(language=LANG_NAME.get(user.lang, "English"), goal=user.goal or "not set")
    content = report_text[:120000]
    if page_images:
        import base64
        content = [{"type": "text", "text": content + "\n\nThe following report pages had no extractable text; they are attached as images:"}]
        for img in page_images[:8]:
            content.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(img).decode(),
                                                               "detail": "high"}})
    resp = await _create("openai",
        model=cfg.openai_report_model,
        messages=[{"role": "system", "content": prompt}, {"role": "user", "content": content}],
        response_format={"type": "json_object"},
        temperature=0.1,
        max_tokens=6000,
    )
    return json.loads(resp.choices[0].message.content or "{}")


async def analyze_report_images(user, images: list[bytes]) -> dict:
    """Same analysis as analyze_report, from screenshots/photos (credit apps, bank apps, report pages)."""
    import base64
    prompt = REPORT_PROMPT.format(language=LANG_NAME.get(user.lang, "English"), goal=user.goal or "not set")
    prompt += ("\nThe input is one or more screenshots or photos, possibly from apps like Credit Karma, Experian or a bank app, "
               "and possibly only part of the report. Use only what is visible; use null for unknown values and say in "
               "summary_text which data was missing and that a full report gives a more precise review.")
    content = [{"type": "text", "text": "Screenshots of the client's credit information:"}]
    for img in images[:8]:
        b64 = base64.b64encode(img).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "high"}})
    resp = await _create("openai", 
        model=cfg.openai_report_model,
        messages=[{"role": "system", "content": prompt}, {"role": "user", "content": content}],
        response_format={"type": "json_object"},
        temperature=0.1,
        max_tokens=6000,
    )
    return json.loads(resp.choices[0].message.content or "{}")


async def lead_summary(user, problem: str, history: list, report_json: str | None) -> str:
    convo = "\n".join(f"{m.role}: {m.content[:500]}" for m in history[-10:])
    resp = await _create("openai", 
        model=cfg.openai_model,
        messages=[
            {"role": "system", "content": (
                "Summarize for a credit repair specialist, in Russian, in max 8 short bullet lines: the client's problem, "
                "relevant report facts (counts, collections, negatives, utilization), goal, and what the client expects. "
                "No SSN or account numbers. Plain text.")},
            {"role": "user", "content": f"Problem: {problem}\nGoal: {user.goal}\nReport: {(report_json or '')[:6000]}\nChat:\n{convo}"},
        ],
        temperature=0.2,
        max_tokens=500,
    )
    return (resp.choices[0].message.content or "").strip()
