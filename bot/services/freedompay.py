"""
Интеграция с FreedomPay (Кыргызстан) — карточный эквайринг, протокол совместим с paybox.money.

Подтверждено документацией (freedompay.kg/docs, paybox.money):
- создание платежа с рекуррентным профилем (`pg_recurring_start`, `pg_recurring_lifetime`)
- подпись запроса/ответа: MD5(script_name;<значения полей по алфавиту>;secret_key) = pg_sig
- ответ — XML с pg_status/pg_redirect_url/pg_payment_id/pg_recurring_profile_id

НЕ подтверждено (нужно уточнить у менеджера FreedomPay или в документации личного кабинета,
когда будут тестовые credentials): точный скрипт/параметры для повторного списания по уже
созданному pg_recurring_profile_id. См. charge_recurring() ниже — она прямо падает с понятной
ошибкой, чтобы не списывать деньги "наугад" по неподтверждённому API.
"""

import hashlib
import logging
import secrets
import xml.etree.ElementTree as ET

import aiohttp

from bot.config import FREEDOMPAY_MERCHANT_ID, FREEDOMPAY_SECRET_KEY, FREEDOMPAY_TEST_MODE

logger = logging.getLogger(__name__)

INIT_PAYMENT_SCRIPT = "init_payment.php"
INIT_PAYMENT_URL = f"https://api.freedompay.kg/{INIT_PAYMENT_SCRIPT}"


class FreedomPayError(Exception):
    pass


class RecurringChargeNotConfigured(FreedomPayError):
    """Вызов повторного списания не подтверждён по документации — см. docstring модуля."""


def signature(script_name: str, params: dict[str, str]) -> str:
    sorted_values = [str(v) for _, v in sorted(params.items())]
    raw = ";".join([script_name, *sorted_values, FREEDOMPAY_SECRET_KEY])
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def verify_signature(script_name: str, params: dict[str, str]) -> bool:
    received_sig = params.get("pg_sig", "")
    payload = {k: v for k, v in params.items() if k != "pg_sig"}
    return signature(script_name, payload) == received_sig


def _parse_xml_response(body: str) -> dict[str, str]:
    root = ET.fromstring(body)
    return {child.tag: (child.text or "") for child in root}


async def init_payment(
    *,
    order_id: str,
    amount_kgs: int,
    description: str,
    result_url: str,
    success_url: str,
    failure_url: str,
    recurring_lifetime_months: int = 12,
) -> dict[str, str]:
    params = {
        "pg_merchant_id": FREEDOMPAY_MERCHANT_ID,
        "pg_order_id": order_id,
        "pg_amount": f"{amount_kgs:.2f}",
        "pg_currency": "KGS",
        "pg_description": description,
        "pg_salt": secrets.token_hex(8),
        "pg_result_url": result_url,
        "pg_success_url": success_url,
        "pg_failure_url": failure_url,
        "pg_recurring_start": "1",
        "pg_recurring_lifetime": str(recurring_lifetime_months),
        "pg_testing_mode": "1" if FREEDOMPAY_TEST_MODE else "0",
    }
    params["pg_sig"] = signature(INIT_PAYMENT_SCRIPT, params)

    async with aiohttp.ClientSession() as session:
        async with session.post(INIT_PAYMENT_URL, data=params) as resp:
            body = await resp.text()

    result = _parse_xml_response(body)
    if result.get("pg_status") != "ok":
        logger.error("FreedomPay init_payment failed: %s", result)
        raise FreedomPayError(result.get("pg_error_description", "init_payment failed"))

    return result


async def charge_recurring(*, recurring_profile_id: str, order_id: str, amount_kgs: int) -> dict[str, str]:
    raise RecurringChargeNotConfigured(
        "Вызов повторного списания по recurring_profile_id не подтверждён документацией FreedomPay. "
        "Уточни у менеджера/в личном кабинете точный API-метод и допиши его здесь."
    )
