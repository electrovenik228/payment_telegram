import datetime as dt
import logging
import secrets
import xml.etree.ElementTree as ET

from aiogram import Bot
from aiohttp import web
from sqlalchemy import select

from bot.config import SUBSCRIPTION_PERIOD_DAYS, get_plan
from bot.database import Order, Payment, SessionLocal, Subscription
from bot.services.channel import create_single_use_invite
from bot.services.freedompay import signature, verify_signature
from bot.texts import PAYMENT_SUCCESS_TEXT, RENEWAL_SUCCESS_TEXT

logger = logging.getLogger(__name__)

# Имя скрипта, которым FreedomPay подписывает callback на Result URL.
# Подтверди по документации/в личном кабинете при первом тестовом платеже —
# если подпись не совпадёт, проверь именно это значение первым делом.
RESULT_URL_SCRIPT_NAME = "result_url"


def _signed_xml_response(status: str, description: str = "") -> str:
    params = {
        "pg_status": status,
        "pg_description": description,
        "pg_salt": secrets.token_hex(8),
    }
    params["pg_sig"] = signature(RESULT_URL_SCRIPT_NAME, params)
    root = ET.Element("response")
    for key, value in params.items():
        ET.SubElement(root, key).text = value
    return ET.tostring(root, encoding="unicode")


async def handle_result(request: web.Request) -> web.Response:
    params = dict(await request.post())

    if not verify_signature(RESULT_URL_SCRIPT_NAME, params):
        logger.warning("FreedomPay result_url: bad signature, params=%s", params)
        return web.Response(text=_signed_xml_response("rejected", "bad signature"), content_type="text/xml")

    order_id = params.get("pg_order_id", "")
    payment_id = params.get("pg_payment_id", "")
    is_paid = params.get("pg_result") == "1"

    bot: Bot = request.app["bot"]

    async with SessionLocal() as session:
        order = await session.get(Order, order_id)
        if order is None:
            logger.error("FreedomPay result_url: unknown order_id=%s", order_id)
            return web.Response(text=_signed_xml_response("rejected", "unknown order"), content_type="text/xml")

        if not is_paid:
            order.status = "failed"
            await session.commit()
            return web.Response(text=_signed_xml_response("ok"), content_type="text/xml")

        existing_payment = (
            await session.execute(select(Payment).where(Payment.provider_payment_id == payment_id))
        ).scalars().first()
        if existing_payment is not None:
            return web.Response(text=_signed_xml_response("ok"), content_type="text/xml")

        plan = get_plan(order.plan_code)
        if plan is None:
            logger.error("FreedomPay result_url: unknown plan_code=%s", order.plan_code)
            return web.Response(text=_signed_xml_response("rejected", "unknown plan"), content_type="text/xml")

        order.status = "paid"
        expires_at = dt.datetime.utcnow() + dt.timedelta(days=SUBSCRIPTION_PERIOD_DAYS)

        result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == order.user_id,
                Subscription.plan_code == order.plan_code,
                Subscription.status == "active",
            )
        )
        subscription = result.scalars().first()
        is_first = subscription is None

        if subscription is None:
            subscription = Subscription(
                user_id=order.user_id,
                plan_code=order.plan_code,
                status="active",
                expires_at=expires_at,
                recurring_profile_id=params.get("pg_recurring_profile_id", ""),
            )
            session.add(subscription)
        else:
            subscription.expires_at = expires_at
            subscription.auto_renew_canceled = False
            if params.get("pg_recurring_profile_id"):
                subscription.recurring_profile_id = params["pg_recurring_profile_id"]

        await session.flush()
        session.add(
            Payment(
                subscription_id=subscription.id,
                order_id=order_id,
                provider_payment_id=payment_id,
                amount_kgs=plan.price_kgs,
                is_first=is_first,
            )
        )
        await session.commit()

        user_id = order.user_id

    if is_first:
        invite_link = await create_single_use_invite(bot)
        await bot.send_message(
            user_id,
            PAYMENT_SUCCESS_TEXT.format(plan_title=plan.title, expires_at=expires_at, invite_link=invite_link),
        )
    else:
        await bot.send_message(
            user_id, RENEWAL_SUCCESS_TEXT.format(plan_title=plan.title, expires_at=expires_at)
        )

    return web.Response(text=_signed_xml_response("ok"), content_type="text/xml")


def create_webhook_app(bot: Bot) -> web.Application:
    app = web.Application()
    app["bot"] = bot
    app.router.add_post("/freedompay/result", handle_result)
    return app
