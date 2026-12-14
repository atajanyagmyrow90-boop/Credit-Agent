"""'Invite a friend': reward the referrer when an invited friend pays for the first time."""
import asyncio
import logging

import stripe

import alerts
from config import cfg
from db import Session, User, extend_subscription
from texts import t

log = logging.getLogger(__name__)


async def reward_referrer(bot, friend_id: int) -> None:
    async with Session() as s:
        friend = await s.get(User, friend_id)
        if not friend or not friend.referred_by or friend.ref_rewarded:
            return
        ref = await s.get(User, friend.referred_by)
        friend.ref_rewarded = True
        if ref is None:
            await s.commit()
            return
        detail = ""
        if ref.stripe_subscription_id and ref.stripe_customer_id and cfg.stripe_secret_key:
            # Active card subscription: credit the next invoice instead of extending locally (Stripe would still charge)
            try:
                await asyncio.to_thread(
                    stripe.Customer.create_balance_transaction, ref.stripe_customer_id,
                    amount=-cfg.referral_credit_cents, currency="usd",
                    description=f"Referral reward: friend {friend_id}")
                detail = ("Скидка ${:.2f} будет списана со следующего платежа." if ref.lang == "ru"
                          else "${:.2f} will be taken off your next payment.").format(cfg.referral_credit_cents / 100)
            except Exception as e:
                alerts.report(e, "реферальный бонус Stripe")
                until = extend_subscription(ref, cfg.referral_days, paid=False)
                detail = f"→ {until:%Y-%m-%d}"
        else:
            until = extend_subscription(ref, cfg.referral_days, paid=False)
            detail = (f"Доступ продлён до {until:%Y-%m-%d}." if ref.lang == "ru" else f"Access extended until {until:%Y-%m-%d}.")
        await s.commit()
    try:
        await bot.send_message(ref.id, t(ref.lang, "ref_reward", detail=detail))
    except Exception:
        pass
