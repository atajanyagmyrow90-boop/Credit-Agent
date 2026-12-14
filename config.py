"""All settings come from environment variables (Railway → Variables)."""
import os


def _ids(value: str) -> set[int]:
    return {int(x) for x in value.replace(" ", "").split(",") if x.strip().lstrip("-").isdigit()}


def _db_url(raw: str) -> str:
    # Railway gives postgresql://...  SQLAlchemy async needs postgresql+asyncpg://
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]
    if raw.startswith("postgresql://"):
        raw = "postgresql+asyncpg://" + raw[len("postgresql://"):]
    return raw


class Config:
    bot_token = os.environ.get("BOT_TOKEN", "")
    openai_api_key = os.environ.get("OPENAI_API_KEY", "")
    openai_model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    openai_report_model = os.environ.get("OPENAI_REPORT_MODEL", os.environ.get("OPENAI_MODEL", "gpt-4o-mini"))

    database_url = _db_url(os.environ.get("DATABASE_URL", "sqlite+aiosqlite:///bot.db"))

    # Telegram ids of admins (full admin panel) and specialists (confirm Zelle, take leads)
    admin_ids = _ids(os.environ.get("ADMIN_IDS", ""))
    specialist_ids = _ids(os.environ.get("SPECIALIST_IDS", ""))
    # Group/chat where leads and payments are posted (add the bot to the group)
    specialist_chat_id = int(os.environ.get("SPECIALIST_CHAT_ID", "0") or 0)
    # Optional separate group for business-service requests (falls back to SPECIALIST_CHAT_ID)
    business_chat_id = int(os.environ.get("BUSINESS_CHAT_ID", "0") or 0)

    # Stripe
    stripe_secret_key = os.environ.get("STRIPE_SECRET_KEY", "")
    stripe_webhook_secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
    stripe_price_monthly = os.environ.get("STRIPE_PRICE_MONTHLY", "")
    stripe_price_yearly = os.environ.get("STRIPE_PRICE_YEARLY", "")

    # Zelle (yearly plan only)
    zelle_recipient = os.environ.get("ZELLE_RECIPIENT", "")  # email or phone
    zelle_name = os.environ.get("ZELLE_NAME", "")  # company name shown in Zelle
    zelle_yearly_amount = os.environ.get("ZELLE_YEARLY_AMOUNT", "119")

    # Display prices
    price_monthly_label = os.environ.get("PRICE_MONTHLY_LABEL", "$14.99")
    price_yearly_label = os.environ.get("PRICE_YEARLY_LABEL", "$119")

    smartcredit_link = os.environ.get("SMARTCREDIT_LINK", "https://www.smartcredit.com/")
    company_name = os.environ.get("COMPANY_NAME", "Credit Assistant")
    terms_url = os.environ.get("TERMS_URL", "")  # link to Terms of Use & Privacy Policy page
    company_email = os.environ.get("COMPANY_EMAIL", "")
    # Lead follow-up: remind the group if a lead isn't taken within N minutes, during working hours
    lead_sla_minutes = int(os.environ.get("LEAD_SLA_MINUTES", "60"))
    work_hours = os.environ.get("WORK_HOURS", "9-19")  # local hours, start-end
    work_days = os.environ.get("WORK_DAYS", "1-6")  # 1=Mon ... 7=Sun
    work_tz = os.environ.get("WORK_TZ", "America/New_York")
    # Referral: reward for the referrer when an invited friend pays for the first time
    referral_credit_cents = int(os.environ.get("REFERRAL_CREDIT_CENTS", "1499"))
    referral_days = int(os.environ.get("REFERRAL_DAYS", "30"))
    lead_notify_admins = os.environ.get("LEAD_NOTIFY_ADMINS", "1") not in ("0", "false", "no")
    notify_new_users = os.environ.get("NOTIFY_NEW_USERS", "1") not in ("0", "false", "no")

    public_url = os.environ.get("PUBLIC_URL", "").rstrip("/")  # https://xxx.up.railway.app
    port = int(os.environ.get("PORT", "8080"))

    trial_days = int(os.environ.get("TRIAL_DAYS", "30"))
    # Fair-use limits: trial / free users and paying subscribers
    daily_message_limit = int(os.environ.get("DAILY_MESSAGE_LIMIT", "60"))
    monthly_report_limit = int(os.environ.get("MONTHLY_REPORT_LIMIT", "4"))
    paid_daily_message_limit = int(os.environ.get("PAID_DAILY_MESSAGE_LIMIT", "150"))
    paid_monthly_report_limit = int(os.environ.get("PAID_MONTHLY_REPORT_LIMIT", "15"))

    @classmethod
    def is_admin(cls, uid: int) -> bool:
        return uid in cls.admin_ids

    @classmethod
    def is_staff(cls, uid: int) -> bool:
        return uid in cls.admin_ids or uid in cls.specialist_ids


cfg = Config
