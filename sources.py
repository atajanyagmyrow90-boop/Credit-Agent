"""Where clients come from: the ?start=<tag> in the bot link."""
import re

LABELS = {
    "ig": "Instagram",
    "tg": "Telegram-канал",
    "channel": "Telegram-канал",
    "referral": "Приглашение друга",
    "direct": "Напрямую (без метки)",
}
GROUP = {"channel": "tg"}  # aliases counted together


def from_payload(payload: str) -> str:
    payload = (payload or "").strip()
    if payload.startswith("ref_"):
        return "referral"
    if re.fullmatch(r"[A-Za-z0-9_]{1,32}", payload):
        tag = payload.lower()
        return GROUP.get(tag, tag)
    return "direct"


def label(tag: str | None) -> str:
    tag = tag or "direct"
    return LABELS.get(tag, tag)
