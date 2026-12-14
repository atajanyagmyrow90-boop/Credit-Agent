"""Database models and helpers. Times are stored as naive UTC."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Text, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from config import cfg


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram id
    username: Mapped[str | None] = mapped_column(String(64))
    full_name: Mapped[str | None] = mapped_column(String(256))
    lang: Mapped[str] = mapped_column(String(2), default="en")
    phone: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    trial_ends_at: Mapped[datetime] = mapped_column(DateTime)
    sub_until: Mapped[datetime | None] = mapped_column(DateTime)
    sub_plan: Mapped[str | None] = mapped_column(String(16))  # monthly / yearly
    ever_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(64), index=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(64))
    goal: Mapped[str | None] = mapped_column(Text)
    msgs_day: Mapped[str | None] = mapped_column(String(10))
    msgs_count: Mapped[int] = mapped_column(Integer, default=0)
    reports_month: Mapped[str | None] = mapped_column(String(7))
    reports_count: Mapped[int] = mapped_column(Integer, default=0)
    last_report_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_nudge_at: Mapped[datetime | None] = mapped_column(DateTime)
    trial_notice_3d: Mapped[bool] = mapped_column(Boolean, default=False)
    trial_notice_end: Mapped[bool] = mapped_column(Boolean, default=False)
    blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    digest_off: Mapped[bool] = mapped_column(Boolean, default=False)
    last_digest_at: Mapped[datetime | None] = mapped_column(DateTime)
    accepted_terms_at: Mapped[datetime | None] = mapped_column(DateTime)
    referred_by: Mapped[int | None] = mapped_column(BigInteger)
    source: Mapped[str | None] = mapped_column(String(32), index=True)
    ref_rewarded: Mapped[bool] = mapped_column(Boolean, default=False)


class ChatMessage(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Report(Base):
    """The structured analysis. The file itself stays on Telegram's servers; only its Telegram file_id is kept,
    so it can be forwarded to the specialist who takes the client's request, if the client agrees."""
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    analysis_json: Mapped[str] = mapped_column(Text)
    source_kind: Mapped[str | None] = mapped_column(String(16))  # pdf / photos
    source_file_ids: Mapped[str | None] = mapped_column(Text)  # JSON list of Telegram file_ids
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ScoreEntry(Base):
    __tablename__ = "scores"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    score: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Lead(Base):
    __tablename__ = "leads"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    category: Mapped[str | None] = mapped_column(String(64))
    problem: Mapped[str] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(32))
    best_time: Mapped[str | None] = mapped_column(String(128))
    ai_summary: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="new")  # new / in_work / closed
    taken_by: Mapped[int | None] = mapped_column(BigInteger)
    taken_at: Mapped[datetime | None] = mapped_column(DateTime)
    sla_level: Mapped[int] = mapped_column(Integer, default=0)  # 0 none, 1 group reminded, 2 admins alerted
    report_id: Mapped[int | None] = mapped_column(Integer)  # report the client agreed to share
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DeletedUser(Base):
    """Hash of a deleted Telegram id, so deleting data can't be used to get a new free trial."""
    __tablename__ = "deleted_users"
    id_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    deleted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    method: Mapped[str] = mapped_column(String(16))  # stripe / zelle / manual
    plan: Mapped[str] = mapped_column(String(16))
    amount: Mapped[str] = mapped_column(String(16))
    reference: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending/confirmed/rejected
    confirmed_by: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Reminder(Base):
    """Statement-date reminder for one card."""
    __tablename__ = "reminders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    card_name: Mapped[str] = mapped_column(String(64))
    day_of_month: Mapped[int] = mapped_column(Integer)
    last_sent: Mapped[str | None] = mapped_column(String(10))


engine = create_async_engine(cfg.database_url, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


# Columns added after the first release: (table, column, SQL type). Added automatically on start.
MIGRATIONS = [
    ("users", "digest_off", "BOOLEAN DEFAULT FALSE"),
    ("users", "last_digest_at", "TIMESTAMP"),
    ("users", "accepted_terms_at", "TIMESTAMP"),
    ("users", "referred_by", "BIGINT"),
    ("users", "ref_rewarded", "BOOLEAN DEFAULT FALSE"),
    ("users", "source", "VARCHAR(32)"),
    ("leads", "taken_at", "TIMESTAMP"),
    ("leads", "sla_level", "INTEGER DEFAULT 0"),
    ("leads", "report_id", "INTEGER"),
    ("reports", "source_kind", "VARCHAR(16)"),
    ("reports", "source_file_ids", "TEXT"),
]


async def init_db() -> None:
    from sqlalchemy import inspect, text
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        existing = await conn.run_sync(
            lambda c: {t: {col["name"] for col in inspect(c).get_columns(t)} for t in {m[0] for m in MIGRATIONS}})
        for table, column, sqltype in MIGRATIONS:
            if column not in existing.get(table, set()):
                await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {sqltype}"))


async def get_or_create_user(s: AsyncSession, tg_user, lang: str | None = None) -> tuple[User, bool]:
    user = await s.get(User, tg_user.id)
    created = False
    if user is None:
        returning = await s.get(DeletedUser, id_hash(tg_user.id))
        guess = lang or ("ru" if (tg_user.language_code or "").startswith(("ru", "uk", "be", "kk")) else "en")
        user = User(
            id=tg_user.id,
            username=tg_user.username,
            full_name=tg_user.full_name,
            lang=guess,
            trial_ends_at=utcnow() if returning else utcnow() + timedelta(days=cfg.trial_days),
        )
        s.add(user)
        created = True
    else:
        user.username = tg_user.username
        user.full_name = tg_user.full_name
    await s.commit()
    return user, created


def id_hash(uid: int) -> str:
    import hashlib
    return hashlib.sha256(f"{uid}:{cfg.bot_token.split(':')[-1]}".encode()).hexdigest()


def has_access(user: User) -> bool:
    now = utcnow()
    return now < user.trial_ends_at or (user.sub_until is not None and now < user.sub_until)


def in_trial(user: User) -> bool:
    return utcnow() < user.trial_ends_at and not (user.sub_until and utcnow() < user.sub_until)


def extend_subscription(user: User, days: int, plan: str | None = None, paid: bool = True) -> datetime:
    base = user.sub_until if user.sub_until and user.sub_until > utcnow() else utcnow()
    user.sub_until = base + timedelta(days=days)
    if plan:
        user.sub_plan = plan
    if days > 0 and paid:
        user.ever_paid = True
    return user.sub_until


def is_paid(user: User) -> bool:
    return user.sub_until is not None and utcnow() < user.sub_until


def message_limit(user: User) -> int:
    return cfg.paid_daily_message_limit if is_paid(user) else cfg.daily_message_limit


def report_limit(user: User) -> int:
    return cfg.paid_monthly_report_limit if is_paid(user) else cfg.monthly_report_limit


def take_message_quota(user: User) -> bool:
    today = utcnow().strftime("%Y-%m-%d")
    if user.msgs_day != today:
        user.msgs_day, user.msgs_count = today, 0
    if user.msgs_count >= message_limit(user):
        return False
    user.msgs_count += 1
    return True


def take_report_quota(user: User) -> bool:
    month = utcnow().strftime("%Y-%m")
    if user.reports_month != month:
        user.reports_month, user.reports_count = month, 0
    if user.reports_count >= report_limit(user):
        return False
    user.reports_count += 1
    return True


async def last_report(s: AsyncSession, user_id: int) -> Report | None:
    r = await s.execute(select(Report).where(Report.user_id == user_id).order_by(Report.id.desc()).limit(1))
    return r.scalar_one_or_none()


async def score_history(s: AsyncSession, user_id: int, limit: int = 12) -> list[ScoreEntry]:
    r = await s.execute(
        select(ScoreEntry).where(ScoreEntry.user_id == user_id).order_by(ScoreEntry.id.desc()).limit(limit)
    )
    return list(reversed(r.scalars().all()))


async def recent_messages(s: AsyncSession, user_id: int, limit: int = 14) -> list[ChatMessage]:
    r = await s.execute(
        select(ChatMessage).where(ChatMessage.user_id == user_id).order_by(ChatMessage.id.desc()).limit(limit)
    )
    return list(reversed(r.scalars().all()))
