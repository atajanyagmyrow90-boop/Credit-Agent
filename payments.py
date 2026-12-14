"""Stripe checkout, billing portal and webhook processing."""
import asyncio
import logging
from datetime import datetime, timedelta

import stripe
from aiohttp import web
from sqlalchemy import select

from config import cfg
from db import Payment, Session, User, utcnow
import alerts
import referrals
from texts import t

log = logging.getLogger(__name__)
stripe.api_key = cfg.stripe_secret_key

PLAN_PRICE = {"monthly": lambda: cfg.stripe_price_monthly, "yearly": lambda: cfg.stripe_price_yearly}


def stripe_enabled() -> bool:
    return bool(cfg.stripe_secret_key and cfg.stripe_price_monthly)


async def _ensure_customer(user: User) -> str:
    if user.stripe_customer_id:
        return user.stripe_customer_id
    customer = await asyncio.to_thread(
        stripe.Customer.create,
        name=user.full_name or str(user.id),
        metadata={"telegram_id": str(user.id)},
    )
    return customer["id"]


async def create_checkout(user_id: int, plan: str, bot_username: str) -> str | None:
    price = PLAN_PRICE[plan]()
    if not (stripe_enabled() and price):
        return None
    async with Session() as s:
        user = await s.get(User, user_id)
        user.stripe_customer_id = await _ensure_customer(user)
        await s.commit()
        back = f"https://t.me/{bot_username}"
        session = await asyncio.to_thread(
            stripe.checkout.Session.create,
            mode="subscription",
            customer=user.stripe_customer_id,
            line_items=[{"price": price, "quantity": 1}],
            client_reference_id=str(user.id),
            metadata={"telegram_id": str(user.id), "plan": plan},
            subscription_data={"metadata": {"telegram_id": str(user.id), "plan": plan}},
            success_url=back,
            cancel_url=back,
        )
        return session["url"]


async def create_portal(user_id: int, bot_username: str) -> str | None:
    async with Session() as s:
        user = await s.get(User, user_id)
        if not (stripe_enabled() and user and user.stripe_customer_id):
            return None
    portal = await asyncio.to_thread(
        stripe.billing_portal.Session.create,
        customer=user.stripe_customer_id,
        return_url=f"https://t.me/{bot_username}",
    )
    return portal["url"]


def _plan_from_interval(invoice) -> str:
    try:
        line = invoice["lines"]["data"][0]
        price = line.get("price") or (line.get("pricing") or {}).get("price_details", {}).get("price")
        price_id = price["id"] if isinstance(price, dict) else price
        if price_id and price_id == cfg.stripe_price_yearly:
            return "yearly"
        period = line["period"]
        return "yearly" if period["end"] - period["start"] > 40 * 86400 else "monthly"
    except Exception:
        return "monthly"


async def handle_stripe_event(event, bot) -> None:
    etype = event["type"]
    obj = event["data"]["object"]
    if etype == "invoice.paid":
        customer = obj.get("customer")
        async with Session() as s:
            user = (await s.execute(select(User).where(User.stripe_customer_id == customer))).scalar_one_or_none()
            if user is None:
                log.warning("invoice.paid for unknown customer %s", customer)
                return
            period_end = obj["lines"]["data"][0]["period"]["end"]
            plan = _plan_from_interval(obj)
            first_payment = not user.ever_paid
            new_until = datetime.utcfromtimestamp(period_end) + timedelta(days=1)  # 1-day grace
            if not user.sub_until or new_until > user.sub_until:
                user.sub_until = new_until
            user.sub_plan = plan
            user.ever_paid = True
            sub_id = obj.get("subscription") or (obj.get("parent") or {}).get("subscription_details", {}).get("subscription")
            if sub_id:
                user.stripe_subscription_id = sub_id
            amount = f"${obj.get('amount_paid', 0) / 100:.2f}"
            s.add(Payment(user_id=user.id, method="stripe", plan=plan, amount=amount,
                          reference=obj.get("id"), status="confirmed"))
            await s.commit()
        try:
            await bot.send_message(user.id, t(user.lang, "stripe_ok", date=f"{user.sub_until:%Y-%m-%d}"))
        except Exception:
            pass
        if first_payment:
            await referrals.reward_referrer(bot, user.id)
        if cfg.specialist_chat_id:
            try:
                await bot.send_message(
                    cfg.specialist_chat_id,
                    f"💳 Stripe: оплата {amount} ({plan}) от {user.full_name} (@{user.username or '—'}, id {user.id}). "
                    f"Подписка продлена автоматически до {user.sub_until:%Y-%m-%d}.",
                )
            except Exception:
                pass
    elif etype == "customer.subscription.deleted":
        async with Session() as s:
            user = (await s.execute(select(User).where(User.stripe_customer_id == obj.get("customer")))).scalar_one_or_none()
            if user:
                user.stripe_subscription_id = None
                await s.commit()  # access stays until sub_until
    elif etype == "invoice.payment_failed":
        log.info("Payment failed for customer %s", obj.get("customer"))


def make_web_app(bot) -> web.Application:
    async def stripe_webhook(request: web.Request) -> web.Response:
        payload = await request.read()
        sig = request.headers.get("Stripe-Signature", "")
        try:
            event = stripe.Webhook.construct_event(payload, sig, cfg.stripe_webhook_secret)
        except Exception as e:
            log.warning("Bad Stripe webhook: %s", e)
            alerts.notify("stripe_sig", "🚨 Stripe-вебхук отклонён: неверная подпись. Проверьте STRIPE_WEBHOOK_SECRET "
                                        "(должен совпадать с Signing secret этого endpoint в Stripe).")
            return web.Response(status=400)
        try:
            await handle_stripe_event(event, bot)
        except Exception as e:
            log.exception("Stripe event failed")
            alerts.report(e, "Stripe webhook")
            return web.Response(status=500)
        return web.Response(text="ok")

    async def health(_):
        return web.Response(text="ok")

    app = web.Application()
    app.router.add_post("/stripe/webhook", stripe_webhook)
    app.router.add_get("/", health)
    return app
