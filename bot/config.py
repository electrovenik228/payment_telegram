import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _int_list(value: str) -> list[int]:
    return [int(x) for x in value.split(",") if x.strip()]


@dataclass(frozen=True)
class Plan:
    code: str
    title: str
    price_kgs: int
    description: str


BOT_TOKEN: str = os.environ["BOT_TOKEN"]
CHANNEL_ID: int = int(os.environ["CHANNEL_ID"])
ADMIN_IDS: list[int] = _int_list(os.environ.get("ADMIN_IDS", ""))
DATABASE_URL: str = os.environ.get("DATABASE_URL", "sqlite+aiosqlite:///./bot.db")
CHECK_INTERVAL_MINUTES: int = int(os.environ.get("CHECK_INTERVAL_MINUTES", "60"))
BILLING_INTERVAL_HOURS: int = int(os.environ.get("BILLING_INTERVAL_HOURS", "24"))

SUBSCRIPTION_PERIOD_DAYS: int = 30

# FreedomPay подключен как платёжный провайдер Telegram через @BotFather -> Payments.
# Этим токеном бот шлёт обычный sendInvoice(currency="KGS") — Telegram сам показывает
# форму оплаты картой, без своего вебхука и подписи запросов.
FREEDOMPAY_PROVIDER_TOKEN: str = os.environ.get("FREEDOMPAY_PROVIDER_TOKEN", "")

# Ниже — для отдельного прямого Merchant API FreedomPay (если понадобится настоящий
# силент-автосписание без переотправки инвойса каждый месяц, см. README).
FREEDOMPAY_MERCHANT_ID: str = os.environ.get("FREEDOMPAY_MERCHANT_ID", "")
FREEDOMPAY_SECRET_KEY: str = os.environ.get("FREEDOMPAY_SECRET_KEY", "")
# Точный хост/путь уточни у личного менеджера FreedomPay после регистрации мерчанта —
# у paybox-совместимых гейтвеев он часто персональный (например, поддомен мерчанта).
FREEDOMPAY_API_URL: str = os.environ.get("FREEDOMPAY_API_URL", "https://api.freedompay.kg/init_payment.php")
FREEDOMPAY_TEST_MODE: bool = os.environ.get("FREEDOMPAY_TEST_MODE", "1") == "1"

# Публичный адрес бота — на него FreedomPay шлёт Result/Success/Failure callbacks.
PUBLIC_BASE_URL: str = os.environ.get("PUBLIC_BASE_URL", "")
WEBHOOK_HOST: str = os.environ.get("WEBHOOK_HOST", "0.0.0.0")
WEBHOOK_PORT: int = int(os.environ.get("WEBHOOK_PORT", "8080"))

# Тарифы: разные продукты/уровни доступа, каждый продлевается ежемесячно.
# Поменяй название, описание и цену (в сомах KGS) под свой канал.
PLANS: list[Plan] = [
    Plan(code="basic", title="Базовый", price_kgs=300, description="Доступ к каналу с сигналами"),
    Plan(code="pro", title="Pro", price_kgs=700, description="Сигналы + разборы + чат"),
    Plan(code="vip", title="VIP", price_kgs=1500, description="Всё из Pro + личные консультации"),
]


def get_plan(code: str) -> Plan | None:
    return next((p for p in PLANS if p.code == code), None)
