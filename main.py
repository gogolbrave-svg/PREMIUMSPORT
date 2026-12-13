from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
import asyncio
import datetime
import logging
import math 
import os
import random
import re
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart 
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)
from aiohttp import ClientSession, ClientTimeout, TCPConnector, web
import asyncpg
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
CRYPTO_BOT_TOKEN = os.getenv("CRYPTO_BOT_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не найден в окружении.")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- Кастомные эмодзи Telegram (через .env / Variables) ---
CUSTOM_EMOJIS = {
    "brand": os.getenv("EMOJI_BRAND_ID", "").strip(),
    "order": os.getenv("EMOJI_ORDER_ID", "").strip(),
    "orders": os.getenv("EMOJI_ORDERS_ID", "").strip(),
    "shield": os.getenv("EMOJI_SHIELD_ID", "").strip(),
    "support": os.getenv("EMOJI_SUPPORT_ID", "").strip(),
    "card": os.getenv("EMOJI_CARD_ID", "").strip(),
    "stars": os.getenv("EMOJI_STARS_ID", "").strip(),
    "cryptobot": os.getenv("EMOJI_CRYPTOBOT_ID", "").strip(),
    "check": os.getenv("EMOJI_CHECK_ID", "").strip(),
    "clock": os.getenv("EMOJI_CLOCK_ID", "").strip(),
}


def icon(key: str, fallback: str) -> str:
  eid = CUSTOM_EMOJIS.get(key)
  if eid and eid.isdigit():
    return f'<tg-emoji emoji-id="{eid}">{fallback}</tg-emoji>'
  return fallback


def btn_emoji(key: str) -> str | None:
  eid = CUSTOM_EMOJIS.get(key)
  return eid if (eid and eid.isdigit()) else None


# --- Финансы и лимиты ---
try:
    STARS_PAYOUT_USD_PER_STAR = float(os.getenv("STARS_PAYOUT_USD_PER_STAR", "0.0171"))
    if STARS_PAYOUT_USD_PER_STAR <= 0:
        STARS_PAYOUT_USD_PER_STAR = 0.0171
except ValueError:
    STARS_PAYOUT_USD_PER_STAR = 0.0171

STARS_INVOICE_MAX_USD = 1500.0
CARD_SPLIT_LIMIT_USD = 900.0

COUNTRY_CURRENCY_CONFIG = {
    "Россия": {
        "code": "RUB",
        "symbol": "₽",
        "rate": float(os.getenv("RATE_USD_RUB", "82.97")),
        "bank_example": "Т-Банк",
        "req_example": "2200 7000 1234 5678",
    },
    "Украина": {
        "code": "UAH",
        "symbol": "грн",
        "rate": float(os.getenv("RATE_USD_UAH", "45.21")),
        "bank_example": "ПриватБанк / Monobank",
        "req_example": "5168 7500 1234 5678",
    },
    "Казахстан": {
        "code": "KZT",
        "symbol": "₸",
        "rate": float(os.getenv("RATE_USD_KZT", "470.41")),
        "bank_example": "Kaspi Bank",
        "req_example": "4400 4300 1234 5678",
    },
    "Беларусь": {
        "code": "BYN",
        "symbol": "BYN",
        "rate": float(os.getenv("RATE_USD_BYN", "3.03")),
        "bank_example": "Беларусбанк / Альфа-Банк",
        "req_example": "4251 0000 1234 5678",
    },
    "Узбекистан": {
        "code": "UZS",
        "symbol": "сум",
        "rate": float(os.getenv("RATE_USD_UZS", "12139.0")),
        "bank_example": "Uzcard / Humo",
        "req_example": "8600 0000 1234 5678",
    },
    "Кыргызстан": {
        "code": "KGS",
        "symbol": "сом",
        "rate": float(os.getenv("RATE_USD_KGS", "87.45")),
        "bank_example": "MBANK / О!Банк",
        "req_example": "4177 0000 1234 5678",
    },
    "Армения": {
        "code": "AMD",
        "symbol": "֏",
        "rate": float(os.getenv("RATE_USD_AMD", "359.20")),
        "bank_example": "Ameriabank / Idram",
        "req_example": "4050 0000 1234 5678",
    },
    "Азербайджан": {
        "code": "AZN",
        "symbol": "₼",
        "rate": float(os.getenv("RATE_USD_AZN", "1.70")),
        "bank_example": "Kapital Bank / ABB",
        "req_example": "4169 7300 1234 5678",
    },
    "Молдова": {
        "code": "MDL",
        "symbol": "леев",
        "rate": float(os.getenv("RATE_USD_MDL", "18.60")),
        "bank_example": "maib / Victoriabank",
        "req_example": "4556 7300 1234 5678",
    },
    "Грузия": {
        "code": "GEL",
        "symbol": "₾",
        "rate": float(os.getenv("RATE_USD_GEL", "2.60")),
        "bank_example": "TBC Bank / Bank of Georgia",
        "req_example": "4628 0000 1234 5678",
    },
}

SPLIT_SERVICES = {"отрубить конечности", "убийство"}


def get_country_currency_info(country: str | None) -> dict:
    if country and country in COUNTRY_CURRENCY_CONFIG:
        return COUNTRY_CURRENCY_CONFIG[country]
    return COUNTRY_CURRENCY_CONFIG["Россия"]


def convert_usd_to_local(amount_usd: float, country: str | None) -> tuple[int, str, str, str]:
    info = get_country_currency_info(country)
    rate = float(info.get("rate") or 1.0)
    symbol = info.get("symbol", "₽")
    code = info.get("code", "RUB")
    converted = max(1, int(round(float(amount_usd) * rate)))
    formatted = f"{converted:,}".replace(",", " ")
    return converted, formatted, symbol, code


def is_split_payment_required(service_name: str | None, amount_usd: float) -> bool:
    s_low = (service_name or "").strip().lower()
    if s_low in SPLIT_SERVICES:
        return True
    return float(amount_usd) >= CARD_SPLIT_LIMIT_USD


def split_card_amount_usd(total_usd: float) -> list[float]:
    if total_usd <= 0:
        return []
    chunks: list[float] = []
    remaining = round(float(total_usd), 6)
    while remaining > 1e-6:
        chunk = min(CARD_SPLIT_LIMIT_USD, remaining)
        chunk_clean = int(chunk) if float(chunk).is_integer() else round(chunk, 2)
        chunks.append(chunk_clean)
        remaining = round(remaining - chunk, 6)
    return chunks


# --- Роли ---
admin_env = (os.getenv("ADMIN_ID") or "").strip()
ADMIN_ID = int(admin_env) if admin_env.isdigit() else None

manager_env = (os.getenv("MANAGER_ID") or "").strip()
MANAGER_ID = int(manager_env) if manager_env.isdigit() else None


def is_admin(user_id: int | None) -> bool:
    return ADMIN_ID is not None and user_id == ADMIN_ID


def is_manager(user_id: int | None) -> bool:
    return MANAGER_ID is not None and user_id == MANAGER_ID


def is_staff(user_id: int | None) -> bool:
    if user_id is None:
        return False
    allowed = {uid for uid in (ADMIN_ID, MANAGER_ID) if uid is not None}
    return bool(allowed) and user_id in allowed


def get_staff_recipients() -> set[int]:
    return {uid for uid in (ADMIN_ID, MANAGER_ID) if uid is not None}


# --- FSM ---
class OrderForm(StatesGroup):
    service = State()
    debt_info = State()
    debt_wallet = State()
    special_task = State()
    country = State()
    target_location = State()
    target_data = State()
    photos = State()
    urgency = State()
    summary = State()
    payment = State()
    receipt = State()


class SupportForm(StatesGroup):
    reason = State()
    photo = State()


class ClientReplyForm(StatesGroup):
    waiting_message = State()


class StaffDirectForm(StatesGroup):
    waiting_reply = State()
    waiting_bill = State()
    waiting_reply_and_bill = State()
    waiting_card_requisites = State()


# --- Состояние в памяти (синхронизируется с PostgreSQL) ---
USER_ORDERS = {}
USER_LAST_COUNTRY = {}
USER_BILLS = {}
USER_LOCKED_AMOUNTS = {}
KNOWN_USERS = {}
USER_LAST_BROADCAST = {}
ABANDONED_CHECKOUTS = {}
ABANDONED_DEADLINES = {}
BANNED_USERS = set()
BANNER_CACHE = {}
BANNER_FILES_MAP = {}
CARD_PAYMENTS = {}
USER_PROFILES = {}
USER_STEP_RANK = {}
ACTIVE_DIALOGS = {}
TICKET_COUNTER = 0
TICKETS = {}
PROBLEM_USERS = {}
ABANDONED_STAFF_NOTIFIED = set()
BACK_AFTER_SERVICE_NOTIFIED = set()

DB_POOL = None
DB_WRITE_QUEUE = None
BOT_INSTANCE: Bot | None = None
HTTP_SESSION: ClientSession | None = None
_INFLIGHT_CALLBACKS: set[str] = set()

router = Router()


async def _fast_answer_cb(callback: CallbackQuery, text: str | None = None, show_alert: bool = False):
    try:
        if text is not None:
            await callback.answer(text=text, show_alert=show_alert)
        else:
            await callback.answer()
    except Exception:
        pass


async def get_http_session() -> ClientSession:
    global HTTP_SESSION
    if HTTP_SESSION is None or HTTP_SESSION.closed:
        connector = TCPConnector(limit=64, limit_per_host=20, ttl_dns_cache=300)
        HTTP_SESSION = ClientSession(
            connector=connector,
            timeout=ClientTimeout(total=2.5, connect=1.0),
        )
    return HTTP_SESSION


def init_banners_map():
    BANNER_FILES_MAP.clear()
    if os.path.exists("banners"):
        for filename in os.listdir("banners"):
            full_path = os.path.join("banners", filename)
            if os.path.isfile(full_path):
                name_without_ext = os.path.splitext(filename)[0].lower()
                BANNER_FILES_MAP[name_without_ext] = full_path


def get_banner_path(banner_name: str):
    base_name = os.path.splitext(banner_name)[0].lower()
    if not BANNER_FILES_MAP and os.path.exists("banners"):
        init_banners_map()
    path = BANNER_FILES_MAP.get(base_name)
    if path and os.path.exists(path):
        return path
    return None


STEP_LABELS = {
    "catalog": "1. Каталог",
    "debt_info": "2. Долг: детали",
    "debt_wallet": "2. Долг: кошелёк",
    "special_task": "2. Особый заказ",
    "country": "3. Страна",
    "target_location": "4. Локация",
    "target_data": "5. Данные цели",
    "photos": "6. Фото",
    "urgency": "7. Срочность",
    "summary": "8. Сводка",
    "payment": "9. Оплата",
    "payment_method": "10. Способ оплаты",
    "receipt": "11. Чек",
    "paid": "12. Оформлено",
}

STEP_RANKS = {k: i + 1 for i, k in enumerate(STEP_LABELS.keys())}


def usd_to_stars_for_net_usd(net_usd: float) -> int:
    if net_usd <= 0:
        return 1
    return max(1, math.ceil(float(net_usd) / STARS_PAYOUT_USD_PER_STAR))


def split_usd_into_invoices(total_usd: float) -> list[float]:
    if total_usd <= 0:
        return []
    chunks: list[float] = []
    remaining = round(float(total_usd), 6)
    while remaining > 1e-6:
        chunk = min(STARS_INVOICE_MAX_USD, remaining)
        chunk_clean = int(chunk) if float(chunk).is_integer() else round(chunk, 2)
        chunks.append(chunk_clean)
        remaining = round(remaining - chunk, 6)
    return chunks


def _build_step_bar(step_num: str, title: str, filled_blocks: int, pct: int) -> str:
    total_blocks = 12
    filled = max(1, min(total_blocks, filled_blocks))
    bar = "■" * filled + "□" * (total_blocks - filled)
    return f"<b>{step_num}/05 · {title}</b>  <code>{bar}</code> {pct}%"


PAYMENT_STAGE_HEADERS = {
    "method": _build_step_bar("04", "ОПЛАТА", 9, 80),
    "card": _build_step_bar("05", "КАРТА", 12, 100),
    "cryptobot": _build_step_bar("05", "CRYPTOBOT", 12, 100),
    "stars": _build_step_bar("05", "STARS", 12, 100),
}

ORDER_STEP_BADGES = {
    "service": _build_step_bar("01", "УСЛУГА", 2, 20),
    "debt_info": _build_step_bar("01", "ДОЛГ", 3, 25),
    "debt_wallet": _build_step_bar("01", "КОШЕЛЁК", 3, 30),
    "special_task": _build_step_bar("01", "ЗАДАЧА", 3, 28),
    "country": _build_step_bar("02", "СТРАНА", 5, 40),
    "target_location": _build_step_bar("02", "ЛОКАЦИЯ", 6, 50),
    "target_data": _build_step_bar("03", "ЦЕЛЬ", 7, 60),
    "photos": _build_step_bar("03", "ФОТО", 8, 68),
    "urgency": _build_step_bar("03", "СРОЧНОСТЬ", 9, 75),
    "summary": _build_step_bar("04", "СВОДКА", 10, 85),
}

_DRAFT_KEYS = (
    "service_name",
    "service_price",
    "urgency",
    "urgency_price",
    "total_price",
    "country",
    "curr_code",
    "curr_symbol",
    "target_location",
    "target_data",
    "debt_info",
    "debt_wallet",
    "special_task",
    "photos",
    "nav_history",
    "payment_method",
)


async def _save_order_draft(user_id: int, state: FSMContext):
    if user_id in BANNED_USERS:
        return
    data = await state.get_data()
    draft = {}
    for k in _DRAFT_KEYS:
        if k in data and data[k] is not None:
            draft[k] = list(data[k]) if isinstance(data[k], list) else data[k]
    if not draft:
        return
    prof = USER_PROFILES.setdefault(
        user_id,
        {
            "username": None,
            "first_seen": datetime.datetime.now(),
            "last_seen": datetime.datetime.now(),
            "last_service": None,
            "max_step": STEP_LABELS.get("catalog"),
        },
    )
    existing = dict(prof.get("saved_draft") or {})
    existing.update(draft)
    prof["saved_draft"] = existing


async def _restore_order_draft_if_needed(user_id: int, state: FSMContext) -> dict:
    data = await state.get_data()
    prof = USER_PROFILES.get(user_id) or {}
    saved = dict(prof.get("saved_draft") or {})
    if not saved:
        return dict(data)
    merged = {**saved, **dict(data)}
    for k, v in saved.items():
        if data.get(k) is None and v is not None:
            merged[k] = list(v) if isinstance(v, list) else v
    await state.update_data(**merged)
    return merged


def _clear_order_draft(user_id: int):
    prof = USER_PROFILES.get(user_id)
    if prof and "saved_draft" in prof:
        prof.pop("saved_draft", None)


def _normalize_price_value(val):
    if val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if num <= 0:
        return 0
    return int(num) if num.is_integer() else round(num, 2)


def _lock_user_amount(user_id: int, amount, service_name: str | None = None, country: str | None = None):
    if user_id in BANNED_USERS:
        return
    norm = _normalize_price_value(amount)
    if norm is None or float(norm) <= 0:
        return
    payload = {
        "total_price": norm,
        "service_name": service_name or (USER_PROFILES.get(user_id) or {}).get("last_service") or "Услуга",
        "country": country or USER_LAST_COUNTRY.get(user_id, "Россия"),
    }
    USER_LOCKED_AMOUNTS[user_id] = payload
    queue_db(("locked_amount_set", user_id, dict(payload)))


def _overwrite_locked_amount(user_id: int, amount, service_name: str | None = None, country: str | None = None):
    _lock_user_amount(user_id, amount, service_name, country)


def _clear_locked_amount(user_id: int):
    USER_LOCKED_AMOUNTS.pop(user_id, None)
    queue_db(("locked_amount_delete", user_id))


def _clear_user_bill(user_id: int):
    USER_BILLS.pop(user_id, None)
    queue_db(("bill_delete", user_id))


def _format_num(val: float | int) -> str:
    num = float(val)
    if num.is_integer():
        return str(int(num))
    return f"{round(num, 2):.2f}".rstrip("0").rstrip(".")


def _is_paid_client_order(order_data: dict) -> bool:
    status_low = (order_data.get("status") or "").strip().lower()
    if not status_low:
        return False
    if any(unpaid in status_low for unpaid in ("счет", "счёт", "расчет", "расчёт", "не оплач", "брошен")):
        return False
    paid_marks = ("оплачено", "оплачен", "проверки чека", "в работе", "выполнен", "оформлен")
    return any(mark in status_low for mark in paid_marks)


def _get_client_paid_orders(user_id: int) -> list[dict]:
    return [o for o in (USER_ORDERS.get(user_id) or []) if _is_paid_client_order(o)]


def _track_user_step(user_id: int, step_key: str, username: str | None = None, service_name: str | None = None):
    if user_id in BANNED_USERS:
        return
    now_dt = datetime.datetime.now()
    KNOWN_USERS[user_id] = now_dt
    queue_db(("known_user", user_id, now_dt, username))

    prof = USER_PROFILES.setdefault(
        user_id,
        {
            "username": username,
            "first_seen": now_dt,
            "last_seen": now_dt,
            "last_service": service_name,
            "max_step": STEP_LABELS.get(step_key, step_key),
        },
    )
    if username:
        prof["username"] = username
    if not prof.get("first_seen"):
        prof["first_seen"] = now_dt
    prof["last_seen"] = now_dt
    if service_name:
        prof["last_service"] = service_name

    new_rank = STEP_RANKS.get(step_key, 0)
    if new_rank >= USER_STEP_RANK.get(user_id, 0):
        USER_STEP_RANK[user_id] = new_rank
        prof["max_step"] = STEP_LABELS.get(step_key, step_key)


def _touch_user_activity(user_id: int, username: str | None = None):
    _track_user_step(user_id, "catalog", username) if user_id not in USER_PROFILES else None
    if user_id in BANNED_USERS:
        return
    now_dt = datetime.datetime.now()
    KNOWN_USERS[user_id] = now_dt
    queue_db(("known_user", user_id, now_dt, username))
    prof = USER_PROFILES.setdefault(
        user_id,
        {
            "username": username,
            "first_seen": now_dt,
            "last_seen": now_dt,
            "last_service": None,
            "max_step": STEP_LABELS.get("catalog"),
        },
    )
    if username:
        prof["username"] = username
    prof["last_seen"] = now_dt


def _record_problem_user(user_id: int, kind: str, step_label: str, query_text: str = "", data: dict | None = None):
    if user_id in BANNED_USERS:
        return
    clean_data = {}
    if data:
        for k, v in data.items():
            if k in ("bot_msg_id", "invoice_id", "photos", "nav_history") or not v:
                continue
            clean_data[k] = v
    PROBLEM_USERS[user_id] = {
        "kind": kind,
        "step": step_label,
        "query": query_text,
        "data": clean_data,
        "updated_at": datetime.datetime.now(),
    }


def _get_latest_order_status(user_id: int) -> str:
    orders = USER_ORDERS.get(user_id) or []
    if orders:
        return orders[-1].get("status") or "— Нет заказов"
    if user_id in USER_BILLS:
        return "Выставлен счёт"
    if user_id in USER_LOCKED_AMOUNTS:
        return "Сумма зафиксирована"
    return "— Нет заказов"


def _format_user_summary_block(user_id: int, data: dict | None = None) -> str:
    prof = USER_PROFILES.get(user_id, {})
    uname = prof.get("username")
    user_tag = f"@{uname}" if uname else "без @username"
    last_seen = prof.get("last_seen") or KNOWN_USERS.get(user_id)
    last_str = last_seen.strftime("%d.%m.%Y %H:%M") if isinstance(last_seen, datetime.datetime) else "сейчас"
    bill = USER_BILLS.get(user_id) or {}
    locked = USER_LOCKED_AMOUNTS.get(user_id) or {}
    last_order = USER_ORDERS.get(user_id)[-1] if USER_ORDERS.get(user_id) else {}

    service_val = (
        (data or {}).get("service_name")
        or locked.get("service_name")
        or prof.get("last_service")
        or bill.get("service_name")
        or last_order.get("service_name")
        or "не выбрана"
    )
    price_val = locked.get("total_price")
    if price_val in (None, 0):
        price_val = (data or {}).get("total_price") or (data or {}).get("service_price") or bill.get("total_price") or last_order.get("total_price")

    lines = [
        "<b>Карточка клиента</b>",
        f"• Клиент: {user_tag} | ID: <code>{user_id}</code>",
        f"• Услуга: <b>{service_val}</b>",
        f"• Этап: <b>{prof.get('max_step') or STEP_LABELS['catalog']}</b> | Статус: <b>{_get_latest_order_status(user_id)}</b>",
        f"• Активность: <b>{last_str}</b> | Заказов: <b>{len(USER_ORDERS.get(user_id, []))}</b>",
    ]
    if data:
        for field, label in (
            ("country", "Страна"),
            ("target_location", "Локация"),
            ("target_data", "Цель"),
            ("debt_info", "Долг"),
            ("debt_wallet", "Кошелёк"),
            ("special_task", "Задача"),
            ("urgency", "Срочность"),
        ):
            if data.get(field):
                lines.append(f"• {label}: <b>{data[field]}</b>" if field in ("country", "urgency") else f"• {label}: {data[field]}")
    if price_val and float(price_val) > 0:
        lines.append(f"• Сумма: <b>{_format_num(price_val)}$</b>")
    return "\n".join(lines)


# --- Проверка запрещённых ссылок и криптоадресов для менеджера ---
_URL_PATTERN = re.compile(
    r"(?:https?://|www\.|t\.me/|telegram\.me/|telegra\.ph/|[a-zA-Z0-9-]+\.(?:ru|com|net|org|io|me|to|cc|gg|pro|info|biz|xyz|ua|kz|by)(?:/[^\s]*)?)",
    re.IGNORECASE,
)
_CRYPTO_PATTERNS = [
    re.compile(r"\bT[1-9A-HJ-NP-Za-km-z]{33}\b"),
    re.compile(r"\b0x[a-fA-F0-9]{40}\b"),
    re.compile(r"\b(?:bc1|[13])[a-zA-HJ-NP-Z0-9]{25,62}\b"),
    re.compile(r"\b(?:UQ|EQ|kQ|0:)[a-zA-Z0-9_-]{46,48}\b"),
    re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{32,44}\b"),
]


def find_forbidden_requisites_for_manager(text: str, allow_card_requisites: bool = False) -> str | None:
    if not text:
        return None
    if _URL_PATTERN.search(text):
        return "ссылка"
    collapsed = re.sub(r"[\s\-\._,:/\\|()\[\]]+", "", text)
    combined = f"{text}\n{collapsed}"
    for pat in _CRYPTO_PATTERNS:
        m = pat.search(combined)
        if m:
            return f"адрес криптокошелька ({m.group(0)})"
    return None


def _resolve_target_user_id(raw_target: str) -> int | None:
    cleaned = raw_target.strip()
    if not cleaned:
        return None
    if cleaned.isdigit():
        return int(cleaned)
    uname = cleaned.lstrip("@").strip().lower()
    if not uname:
        return None
    for uid, prof in USER_PROFILES.items():
        if (prof.get("username") or "").strip().lower() == uname:
            return int(uid)
    return None


def _schedule_abandoned_reminder(bot: Bot, user_id: int, remind_at: datetime.datetime):
    if user_id in BANNED_USERS:
        return
    old_task = ABANDONED_CHECKOUTS.pop(user_id, None)
    if old_task:
        old_task.cancel()
    ABANDONED_DEADLINES[user_id] = remind_at
    ABANDONED_CHECKOUTS[user_id] = asyncio.create_task(
        delayed_abandoned_cart_reminder(bot, user_id, remind_at)
    )


def _cancel_abandoned_reminder(user_id: int):
    task = ABANDONED_CHECKOUTS.pop(user_id, None)
    if task:
        task.cancel()
    ABANDONED_DEADLINES.pop(user_id, None)
    ABANDONED_STAFF_NOTIFIED.discard(user_id)
    queue_db(("abandoned_delete", user_id))


def _clear_back_after_service_flags(user_id: int):
    for key in [k for k in BACK_AFTER_SERVICE_NOTIFIED if k[0] == user_id]:
        BACK_AFTER_SERVICE_NOTIFIED.discard(key)


def _has_active_unpaid_item(user_id: int) -> bool:
    if user_id in BANNED_USERS:
        return False
    if user_id in USER_BILLS or user_id in USER_LOCKED_AMOUNTS or user_id in CARD_PAYMENTS:
        return True
    if user_id in ABANDONED_CHECKOUTS or user_id in ABANDONED_DEADLINES:
        return True
    orders = USER_ORDERS.get(user_id) or []
    if orders:
        last_status = (orders[-1].get("status") or "").lower()
        if any(marker in last_status for marker in ("счет", "счёт", "ожидает", "не оплач", "брошен")):
            return True
    return False


# --- Автозакрытие диалога через 1 час ---
def _cancel_dialog_timer(user_id: int):
    dlg = ACTIVE_DIALOGS.get(user_id)
    if dlg and dlg.get("task"):
        dlg["task"].cancel()
        dlg["task"] = None


def _close_dialog_state(user_id: int):
    _cancel_dialog_timer(user_id)
    ACTIVE_DIALOGS[user_id] = {"closed": True, "task": None, "expires_at": None, "last_staff_id": None}


async def _auto_close_dialog_after_hour(bot: Bot, user_id: int, expires_at: datetime.datetime):
    try:
        delay = max(0.0, (expires_at - datetime.datetime.now()).total_seconds())
        if delay > 0:
            await asyncio.sleep(delay)
        if user_id in BANNED_USERS:
            _close_dialog_state(user_id)
            return
        dlg = ACTIVE_DIALOGS.get(user_id)
        if not dlg or dlg.get("closed"):
            return
        if dlg.get("expires_at") and dlg["expires_at"] > datetime.datetime.now():
            return
        dlg["closed"] = True
        dlg["task"] = None
        try:
            await bot.send_message(
                chat_id=user_id,
                text="Обращение закрыто автоматически спустя 1 час.",
                parse_mode="HTML",
            )
        except Exception:
            pass
    except asyncio.CancelledError:
        pass


def _arm_dialog_timer(bot: Bot, user_id: int, staff_id: int | None = None):
    if user_id in BANNED_USERS:
        return
    _cancel_dialog_timer(user_id)
    expires_at = datetime.datetime.now() + datetime.timedelta(hours=1)
    task = asyncio.create_task(_auto_close_dialog_after_hour(bot, user_id, expires_at))
    ACTIVE_DIALOGS[user_id] = {"closed": False, "task": task, "expires_at": expires_at, "last_staff_id": staff_id}


def _build_client_send_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="↩ Ответить", callback_data="client_reply_manager", style="primary"),
                InlineKeyboardButton(text="✕ Закрыть", callback_data="client_close_dialog", style="danger"),
            ]
        ]
    )


async def _deliver_send_message_to_client(
    bot: Bot,
    target_user_id: int,
    text_to_send: str,
    prefix: str = "<b>Сообщение от менеджера</b>",
    staff_id: int | None = None,
) -> tuple[bool, str]:
    if target_user_id in BANNED_USERS:
        return False, "Пользователь заблокирован"
    payload = f"{prefix}\n\n{text_to_send}"
    keyboard = _build_client_send_keyboard()
    for attempt in range(2):
        try:
            await bot.send_message(chat_id=target_user_id, text=payload, reply_markup=keyboard, parse_mode="HTML")
            _arm_dialog_timer(bot, target_user_id, staff_id=staff_id)
            return True, ""
        except Exception as err:
            if attempt == 0:
                await asyncio.sleep(0.03)
            else:
                return False, str(err)
    return False, "Ошибка отправки"


# --- Выставление счёта ---
async def _issue_bill_to_client(
    bot: Bot,
    caller_id: int,
    caller_state: FSMContext,
    target_user_id: int,
    service_name: str,
    amount_usd: float,
) -> tuple[bool, str]:
    if target_user_id in BANNED_USERS:
        return False, "Пользователь заблокирован"

    amount_val = int(amount_usd) if amount_usd.is_integer() else round(amount_usd, 2)
    amount_str = _format_num(amount_val)
    country = USER_LAST_COUNTRY.get(target_user_id, "Россия")

    USER_BILLS[target_user_id] = {
        "service_name": service_name,
        "total_price": amount_val,
        "country": country,
        "curr_code": "USD",
        "curr_symbol": "$",
    }
    _overwrite_locked_amount(target_user_id, amount_val, service_name=service_name, country=country)
    if caller_id == target_user_id:
        await caller_state.update_data(
            service_name=service_name,
            total_price=amount_val,
            country=country,
            curr_code="USD",
            curr_symbol="$",
        )
    await _save_order_draft(target_user_id, caller_state)

    bill_text = (
        f"{PAYMENT_STAGE_HEADERS['method']}\n\n"
        f"<b>Счёт на оплату</b>\n"
        f"• Услуга: <b>{service_name}</b>\n"
        f"• Сумма: <b>{amount_str}$</b>\n\n"
        f"Выберите способ оплаты:"
    )

    remind_at = datetime.datetime.now() + datetime.timedelta(minutes=20)
    queue_db(("abandoned_set", target_user_id, remind_at))
    _schedule_abandoned_reminder(bot, target_user_id, remind_at)

    sent_bill = None
    last_err = ""
    for _ in range(2):
        try:
            banner_name = "payment.jpg"
            banner_path = get_banner_path(banner_name)
            kb = build_payment_keyboard(back_callback="order_back_step")
            if banner_name in BANNER_CACHE:
                sent_bill = await bot.send_photo(
                    chat_id=target_user_id, photo=BANNER_CACHE[banner_name], caption=bill_text, reply_markup=kb, parse_mode="HTML"
                )
            elif banner_path:
                sent_bill = await bot.send_photo(
                    chat_id=target_user_id, photo=FSInputFile(banner_path), caption=bill_text, reply_markup=kb, parse_mode="HTML"
                )
                if sent_bill.photo:
                    BANNER_CACHE[banner_name] = sent_bill.photo[-1].file_id
            else:
                sent_bill = await bot.send_message(
                    chat_id=target_user_id, text=bill_text, reply_markup=kb, parse_mode="HTML"
                )
            last_err = ""
            break
        except Exception as e:
            last_err = str(e)
            await asyncio.sleep(0.03)

    if sent_bill is not None:
        USER_BILLS[target_user_id]["bill_msg_id"] = sent_bill.message_id
        queue_db(("bill_set", target_user_id, dict(USER_BILLS[target_user_id])))
        if caller_id == target_user_id:
            await caller_state.update_data(bot_msg_id=sent_bill.message_id)
        _arm_dialog_timer(bot, target_user_id, staff_id=caller_id)
        return True, f"Счёт на <b>{service_name}</b> (<b>{amount_str}$</b>) отправлен <code>{target_user_id}</code>."
    return False, f"Ошибка отправки счёта <code>{target_user_id}</code>: {last_err}"


def _parse_bill_input(raw_text: str, default_service: str = "Особый заказ") -> tuple[str, float] | tuple[None, str]:
    parts = raw_text.strip().split()
    if not parts:
        return None, "Укажите услугу и сумму. Пример: <code>особый заказ 220$</code>"
    raw_amount = parts[-1].replace("$", "").replace("usd", "").replace("USD", "").replace(",", ".").strip()
    try:
        amount_usd = float(raw_amount)
        if amount_usd <= 0:
            raise ValueError()
    except ValueError:
        return None, "Некорректная сумма. Пример: <code>особый заказ 220$</code>"
    service_name = " ".join(parts[:-1]).strip() if len(parts) > 1 else default_service
    return service_name or default_service, amount_usd


def _build_card_requisite_guide(target_user_id: int, part_num: int | None = None) -> str:
    cp = CARD_PAYMENTS.get(target_user_id) or {}
    country = cp.get("country") or USER_LAST_COUNTRY.get(target_user_id, "Россия")
    curr_info = get_country_currency_info(country)
    symbol = curr_info.get("symbol", "₽")
    bank_ex = curr_info.get("bank_example", "Т-Банк")
    req_ex = curr_info.get("req_example", "2200 7000 1234 5678")

    chunks = cp.get("chunks_usd") or []
    is_split = bool(cp.get("is_split"))
    active_part = part_num or cp.get("current_part") or 1

    if is_split and chunks and 1 <= active_part <= len(chunks):
        chunk_usd = chunks[active_part - 1]
        _, chunk_local_str, _, _ = convert_usd_to_local(chunk_usd, country)
        header_part = (
            f"<b>Дробление {active_part} из {len(chunks)}</b> — "
            f"<b>{_format_num(chunk_usd)}$</b> (~<b>{chunk_local_str} {symbol}</b>)\n\n"
        )
        default_sum = f"{chunk_local_str} {symbol}"
    else:
        total_usd = float(cp.get("total_usd") or 100)
        _, total_local_str, _, _ = convert_usd_to_local(total_usd, country)
        header_part = f"Сумма ({_format_num(total_usd)}$): <b>{total_local_str} {symbol}</b>\n\n"
        default_sum = f"{total_local_str} {symbol}"

    return (
        f"<b>Реквизиты по карте · ID <code>{target_user_id}</code></b>\n"
        f"Страна: <b>{country}</b>\n"
        f"{header_part}"
        f"Отправьте одним сообщением:\n"
        f"<code>Сумма: {default_sum}\n"
        f"Банк: {bank_ex}\n"
        f"Реквизиты: {req_ex}</code>"
    )


def _parse_card_requisites_input(raw_text: str, target_user_id: int, default_usd: float, country: str) -> dict:
    _, converted_str, symbol, _ = convert_usd_to_local(default_usd, country)
    default_sum_text = f"{converted_str} {symbol}".strip()
    curr_info = get_country_currency_info(country)

    amount_val = ""
    bank_val = ""
    req_val = ""

    lines = [ln.strip() for ln in raw_text.strip().splitlines() if ln.strip()]
    for ln in lines:
        low = ln.lower()
        if low.startswith("сумма"):
            amount_val = re.sub(r"^сумма\s*:?\s*", "", ln, flags=re.IGNORECASE).strip()
        elif low.startswith("банк"):
            bank_val = re.sub(r"^банк\s*:?\s*", "", ln, flags=re.IGNORECASE).strip()
        elif low.startswith(("реквизиты", "карта")):
            req_val = re.sub(r"^(?:реквизиты|карта)\s*:?\s*", "", ln, flags=re.IGNORECASE).strip()

    if not (amount_val and bank_val and req_val):
        if "|" in raw_text:
            parts = [p.strip() for p in raw_text.split("|")]
            amount_val = amount_val or (parts[0] if len(parts) >= 1 else "")
            bank_val = bank_val or (parts[1] if len(parts) >= 2 else "")
            req_val = req_val or (" | ".join(parts[2:]) if len(parts) >= 3 else "")
        elif len(lines) >= 3:
            amount_val = amount_val or lines[0]
            bank_val = bank_val or lines[1]
            req_val = req_val or " ".join(lines[2:])
        elif len(lines) == 1:
            req_val = req_val or lines[0]

    return {
        "amount": amount_val or default_sum_text,
        "bank": bank_val or curr_info.get("bank_example", "Банковский перевод"),
        "requisites": req_val or raw_text.strip(),
    }


def _build_staff_action_guide(mode: str, target_user_id: int, part_num: int | None = None) -> str:
    if mode == "card_req":
        return _build_card_requisite_guide(target_user_id, part_num=part_num)
    if mode == "reply":
        return (
            f"<b>Ответ клиенту · ID <code>{target_user_id}</code></b>\n\n"
            f"Отправьте текст сообщения следующим сообщением.\n"
            f"Команда: <code>/send {target_user_id} текст</code>"
        )
    if mode == "bill":
        return (
            f"<b>Счёт клиенту · ID <code>{target_user_id}</code></b>\n\n"
            f"Формат: <code>&lt;услуга&gt; &lt;сумма$&gt;</code>\n"
            f"Пример: <code>особый заказ 220$</code>"
        )
    return (
        f"<b>Ответ и счёт · ID <code>{target_user_id}</code></b>\n\n"
        f"Формат: <code>Текст | услуга сумма$</code>\n"
        f"Пример: <code>Готово к оплате. | особый заказ 220$</code>"
    )


def _build_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="✕ Отмена", callback_data="staff_cancel_mode", style="danger")]]
    )


# --- Тикеты и карточки заказов для персонала ---
def _register_ticket(user_id: int, kind: str, extra_data: dict | None = None) -> int:
    global TICKET_COUNTER
    TICKET_COUNTER += 1
    tid = TICKET_COUNTER
    TICKETS[tid] = {
        "user_id": user_id,
        "kind": kind,
        "status": "Открыто",
        "staff_msgs": {},
        "extra_data": dict(extra_data or {}),
    }
    return tid


def _build_ticket_keyboard(ticket_id: int, user_id: int, kind: str, closed: bool = False, part_num: int | None = None) -> InlineKeyboardMarkup:
    if closed:
        return InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="Закрыто", callback_data=f"tkt_noop_{ticket_id}")]]
        )
    if kind == "card_invoice":
        req_text = f"▪ Реквизиты #{part_num}" if part_num is not None else "▪ Выдать реквизиты"
        req_cb = f"card_req_{user_id}_{part_num}" if part_num is not None else f"card_req_{user_id}"
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=req_text, callback_data=req_cb, style="primary")],
                [
                    InlineKeyboardButton(text="↩ Ответить", callback_data=f"tkt_reply_{ticket_id}", style="primary"),
                    InlineKeyboardButton(text="✕ Закрыть", callback_data=f"tkt_close_{ticket_id}", style="danger"),
                ],
            ]
        )
    if kind == "payment_help":
        return InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="↩ Ответить", callback_data=f"tkt_reply_{ticket_id}", style="primary"),
                InlineKeyboardButton(text="✕ Закрыть", callback_data=f"tkt_close_{ticket_id}", style="danger"),
            ]]
        )
    if kind == "support":
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="↩ Ответить", callback_data=f"tkt_reply_{ticket_id}", style="primary"),
                    InlineKeyboardButton(text="▪ Счёт", callback_data=f"tkt_bill_{ticket_id}", style="primary"),
                ],
                [InlineKeyboardButton(text="✕ Закрыть", callback_data=f"tkt_close_{ticket_id}", style="danger")],
            ]
        )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="↩ Ответить", callback_data=f"tkt_reply_{ticket_id}", style="primary"),
                InlineKeyboardButton(text="▪ Счёт", callback_data=f"tkt_bill_{ticket_id}", style="primary"),
            ],
            [InlineKeyboardButton(text="▪ Ответ + счёт", callback_data=f"tkt_replybill_{ticket_id}", style="primary")],
            [
                InlineKeyboardButton(text="▸ В работе", callback_data=f"tkt_work_{ticket_id}", style="primary"),
                InlineKeyboardButton(text="✓ Выполнен", callback_data=f"tkt_done_{ticket_id}", style="primary"),
            ],
            [InlineKeyboardButton(text="✕ Закрыть", callback_data=f"tkt_close_{ticket_id}", style="danger")],
        ]
    )


def _build_paid_order_keyboard(user_id: int, order_index: int | None = None, in_work: bool = False, is_done: bool = False) -> InlineKeyboardMarkup:
    idx_suffix = f"_{order_index}" if order_index is not None else ""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="↩ Ответить", callback_data=f"order_msg_{user_id}", style="primary"),
                InlineKeyboardButton(text="▪ Счёт", callback_data=f"order_bill_{user_id}", style="primary"),
            ],
            [InlineKeyboardButton(text="▪ Ответ + счёт", callback_data=f"order_replybill_{user_id}", style="primary")],
            [
                InlineKeyboardButton(text="▸ В работе ✓" if in_work else "▸ В работе", callback_data=f"order_work_{user_id}{idx_suffix}", style="primary"),
                InlineKeyboardButton(text="✓ Выполнен ✓" if is_done else "✓ Выполнен", callback_data=f"order_done_{user_id}{idx_suffix}", style="primary"),
            ],
            [InlineKeyboardButton(text="✕ Закрыть", callback_data=f"order_close_{user_id}", style="danger")],
        ]
    )


async def _send_staff_ticket_menu(
    bot: Bot,
    user_id: int,
    kind: str,
    header_title: str,
    body_text: str,
    extra_data: dict | None = None,
    photo_id: str | None = None,
    document_id: str | None = None,
    part_num: int | None = None,
):
    if user_id in BANNED_USERS:
        return
    tid = _register_ticket(user_id, kind, extra_data=extra_data)
    summary = _format_user_summary_block(user_id, extra_data)
    full_text = f"{header_title} · <b>#{tid}</b>\n\n{body_text}\n\n{summary}"
    kb = _build_ticket_keyboard(tid, user_id=user_id, kind=kind, closed=False, part_num=part_num)

    for staff_id in get_staff_recipients():
        try:
            if photo_id:
                sent = await bot.send_photo(chat_id=staff_id, photo=photo_id, caption=full_text, reply_markup=kb, parse_mode="HTML")
            elif document_id:
                sent = await bot.send_document(chat_id=staff_id, document=document_id, caption=full_text, reply_markup=kb, parse_mode="HTML")
            else:
                sent = await bot.send_message(chat_id=staff_id, text=full_text, reply_markup=kb, parse_mode="HTML")
            TICKETS[tid]["staff_msgs"][staff_id] = sent.message_id
        except Exception as e:
            logger.error(f"Ошибка карточки #{tid} для {staff_id}: {e}")


# --- PostgreSQL ---
async def init_db():
    global DB_POOL, DB_WRITE_QUEUE
    init_banners_map()
    if not DATABASE_URL:
        logger.warning("DATABASE_URL не задан — используется память.")
        return

    dsn = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    DB_POOL = await asyncpg.create_pool(dsn=dsn, min_size=2, max_size=12, timeout=5.0, command_timeout=10.0)

    async with DB_POOL.acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS banned_users (user_id BIGINT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS known_users (
                user_id BIGINT PRIMARY KEY,
                username TEXT NULL,
                last_seen TIMESTAMP NULL,
                last_broadcast TIMESTAMP NULL
            );
            CREATE TABLE IF NOT EXISTS user_last_country (user_id BIGINT PRIMARY KEY, country TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS user_orders (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                service_name TEXT NOT NULL,
                total_price INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS user_bills (
                user_id BIGINT PRIMARY KEY,
                service_name TEXT NOT NULL,
                total_price INTEGER NOT NULL,
                country TEXT NOT NULL,
                curr_code TEXT NOT NULL,
                curr_symbol TEXT NOT NULL,
                bill_msg_id BIGINT NULL
            );
            CREATE TABLE IF NOT EXISTS user_locked_amounts (
                user_id BIGINT PRIMARY KEY,
                service_name TEXT NOT NULL,
                total_price INTEGER NOT NULL,
                country TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS abandoned_checkouts (
                user_id BIGINT PRIMARY KEY,
                remind_at TIMESTAMP NOT NULL
            );
        """)
        await conn.execute("ALTER TABLE known_users ADD COLUMN IF NOT EXISTS last_broadcast TIMESTAMP NULL")
        await conn.execute("ALTER TABLE known_users ADD COLUMN IF NOT EXISTS username TEXT NULL")

        BANNED_USERS.clear()
        for row in await conn.fetch("SELECT user_id FROM banned_users"):
            BANNED_USERS.add(int(row["user_id"]))

        KNOWN_USERS.clear()
        USER_LAST_BROADCAST.clear()
        for row in await conn.fetch("SELECT user_id, username, last_seen, last_broadcast FROM known_users"):
            uid = int(row["user_id"])
            uname = row["username"]
            KNOWN_USERS[uid] = row["last_seen"]
            USER_PROFILES.setdefault(
                uid,
                {
                    "username": uname,
                    "first_seen": row["last_seen"],
                    "last_seen": row["last_seen"],
                    "last_service": None,
                    "max_step": STEP_LABELS.get("catalog"),
                },
            )
            if uname:
                USER_PROFILES[uid]["username"] = uname
            if row["last_broadcast"] is not None:
                USER_LAST_BROADCAST[uid] = row["last_broadcast"]

        USER_LAST_COUNTRY.clear()
        for row in await conn.fetch("SELECT user_id, country FROM user_last_country"):
            USER_LAST_COUNTRY[int(row["user_id"])] = row["country"]

        USER_ORDERS.clear()
        for row in await conn.fetch("SELECT user_id, service_name, total_price, status FROM user_orders ORDER BY id ASC"):
            USER_ORDERS.setdefault(int(row["user_id"]), []).append({
                "service_name": row["service_name"],
                "total_price": row["total_price"],
                "status": row["status"],
            })

        USER_BILLS.clear()
        for row in await conn.fetch("SELECT user_id, service_name, total_price, country, curr_code, curr_symbol, bill_msg_id FROM user_bills"):
            USER_BILLS[int(row["user_id"])] = {
                "service_name": row["service_name"],
                "total_price": row["total_price"],
                "country": row["country"],
                "curr_code": row["curr_code"],
                "curr_symbol": row["curr_symbol"],
                "bill_msg_id": row["bill_msg_id"],
            }

        USER_LOCKED_AMOUNTS.clear()
        for row in await conn.fetch("SELECT user_id, service_name, total_price, country FROM user_locked_amounts"):
            USER_LOCKED_AMOUNTS[int(row["user_id"])] = {
                "service_name": row["service_name"],
                "total_price": row["total_price"],
                "country": row["country"],
            }

        ABANDONED_DEADLINES.clear()
        for row in await conn.fetch("SELECT user_id, remind_at FROM abandoned_checkouts"):
            ABANDONED_DEADLINES[int(row["user_id"])] = row["remind_at"]

    DB_WRITE_QUEUE = asyncio.Queue(maxsize=4096)
    asyncio.create_task(db_writer_worker())
    logger.info("PostgreSQL подключен.")


async def _exec_db_action(action: tuple):
    if not DB_POOL:
        return
    kind = action[0]
    try:
        async with DB_POOL.acquire() as conn:
            if kind == "ban_add":
                await conn.execute("INSERT INTO banned_users (user_id) VALUES ($1) ON CONFLICT DO NOTHING", action[1])
            elif kind == "ban_remove":
                await conn.execute("DELETE FROM banned_users WHERE user_id = $1", action[1])
            elif kind == "known_user":
                uname = action[3] if len(action) > 3 else None
                await conn.execute(
                    """
                    INSERT INTO known_users (user_id, username, last_seen) VALUES ($1, $2, $3)
                    ON CONFLICT (user_id) DO UPDATE SET
                        last_seen = EXCLUDED.last_seen,
                        username = COALESCE(EXCLUDED.username, known_users.username)
                    """,
                    action[1], uname, action[2],
                )
            elif kind == "last_broadcast":
                await conn.execute(
                    """
                    INSERT INTO known_users (user_id, last_seen, last_broadcast) VALUES ($1, $2, $2)
                    ON CONFLICT (user_id) DO UPDATE SET last_broadcast = EXCLUDED.last_broadcast
                    """,
                    action[1], action[2],
                )
            elif kind == "last_country":
                await conn.execute(
                    """
                    INSERT INTO user_last_country (user_id, country) VALUES ($1, $2)
                    ON CONFLICT (user_id) DO UPDATE SET country = EXCLUDED.country
                    """,
                    action[1], action[2],
                )
            elif kind == "order_add":
                _, uid, s_name, price, status = action
                await conn.execute(
                    "INSERT INTO user_orders (user_id, service_name, total_price, status) VALUES ($1, $2, $3, $4)",
                    uid, s_name, int(round(float(price or 0))), status,
                )
            elif kind == "order_set_last_status":
                row = await conn.fetchrow("SELECT id FROM user_orders WHERE user_id = $1 ORDER BY id DESC LIMIT 1", action[1])
                if row:
                    await conn.execute("UPDATE user_orders SET status = $1 WHERE id = $2", action[2], row["id"])
            elif kind == "order_set_index_status":
                rows = await conn.fetch("SELECT id FROM user_orders WHERE user_id = $1 ORDER BY id ASC", action[1])
                if 0 <= action[2] < len(rows):
                    await conn.execute("UPDATE user_orders SET status = $1 WHERE id = $2", action[3], rows[action[2]]["id"])
            elif kind == "bill_set":
                _, uid, b = action
                await conn.execute(
                    """
                    INSERT INTO user_bills (user_id, service_name, total_price, country, curr_code, curr_symbol, bill_msg_id)
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                    ON CONFLICT (user_id) DO UPDATE SET
                        service_name = EXCLUDED.service_name,
                        total_price = EXCLUDED.total_price,
                        country = EXCLUDED.country,
                        curr_code = EXCLUDED.curr_code,
                        curr_symbol = EXCLUDED.curr_symbol,
                        bill_msg_id = EXCLUDED.bill_msg_id
                    """,
                    uid,
                    b.get("service_name", "Услуга"),
                    int(round(float(b.get("total_price", 0) or 0))),
                    b.get("country", "Россия"),
                    b.get("curr_code", "USD"),
                    b.get("curr_symbol", "$"),
                    b.get("bill_msg_id"),
                )
            elif kind == "bill_delete":
                await conn.execute("DELETE FROM user_bills WHERE user_id = $1", action[1])
            elif kind == "locked_amount_set":
                _, uid, l_data = action
                await conn.execute(
                    """
                    INSERT INTO user_locked_amounts (user_id, service_name, total_price, country)
                    VALUES ($1, $2, $3, $4)
                    ON CONFLICT (user_id) DO UPDATE SET
                        service_name = EXCLUDED.service_name,
                        total_price = EXCLUDED.total_price,
                        country = EXCLUDED.country
                    """,
                    uid,
                    l_data.get("service_name", "Услуга"),
                    int(round(float(l_data.get("total_price", 0) or 0))),
                    l_data.get("country", "Россия"),
                )
            elif kind == "locked_amount_delete":
                await conn.execute("DELETE FROM user_locked_amounts WHERE user_id = $1", action[1])
            elif kind == "abandoned_set":
                await conn.execute(
                    """
                    INSERT INTO abandoned_checkouts (user_id, remind_at) VALUES ($1, $2)
                    ON CONFLICT (user_id) DO UPDATE SET remind_at = EXCLUDED.remind_at
                    """,
                    action[1], action[2],
                )
            elif kind == "abandoned_delete":
                await conn.execute("DELETE FROM abandoned_checkouts WHERE user_id = $1", action[1])
    except Exception as e:
        logger.error(f"Ошибка записи в БД ({kind}): {e}")


async def db_writer_worker():
    while True:
        action = await DB_WRITE_QUEUE.get()
        try:
            await _exec_db_action(action)
        finally:
            DB_WRITE_QUEUE.task_done()


def queue_db(action: tuple):
    if not DATABASE_URL:
        return
    if DB_WRITE_QUEUE is not None:
        try:
            DB_WRITE_QUEUE.put_nowait(action)
        except asyncio.QueueFull:
            asyncio.create_task(_exec_db_action(action))
    else:
        asyncio.create_task(_exec_db_action(action))


# --- Middleware ---
@router.message.middleware()
async def ban_middleware(handler, event, data):
    if event.from_user and event.from_user.id in BANNED_USERS:
        return
    return await handler(event, data)


@router.callback_query.middleware()
async def ban_callback_middleware(handler, event: CallbackQuery, data):
    if event.from_user and event.from_user.id in BANNED_USERS:
        return
    lock_key = f"{event.from_user.id if event.from_user else 0}:{event.id}"
    if lock_key in _INFLIGHT_CALLBACKS:
        return
    _INFLIGHT_CALLBACKS.add(lock_key)
    try:
        return await handler(event, data)
    finally:
        _INFLIGHT_CALLBACKS.discard(lock_key)


# --- Клавиатуры и контекст оплаты ---
def build_payment_keyboard(back_callback: str = "order_back_step") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="▸ Карта", callback_data="pay_card", style="danger")],
            [InlineKeyboardButton(text="★ Telegram Stars", callback_data="pay_stars", style="primary")],
            [InlineKeyboardButton(text="💠 CryptoBot", callback_data="pay_cryptobot", style="primary")],
            [InlineKeyboardButton(text="← Назад", callback_data=back_callback, style="danger")],
        ]
    )


async def get_payment_context(user_id: int, state: FSMContext):
    data = await _restore_order_draft_if_needed(user_id, state)
    bill = USER_BILLS.get(user_id, {})
    locked = USER_LOCKED_AMOUNTS.get(user_id, {})
    prof = USER_PROFILES.get(user_id, {})
    prob_data = (PROBLEM_USERS.get(user_id) or {}).get("data") or {}

    country = (
        data.get("country")
        or bill.get("country")
        or locked.get("country")
        or prob_data.get("country")
        or USER_LAST_COUNTRY.get(user_id, "Россия")
    )

    if data.get("total_price") is not None and float(data.get("total_price") or 0) > 0:
        total_price = data.get("total_price")
    elif data.get("service_price") is not None and float(data.get("service_price") or 0) > 0:
        total_price = float(data.get("service_price") or 0) + float(data.get("urgency_price") or 0)
    elif bill and _normalize_price_value(bill.get("total_price")) and float(bill.get("total_price")) > 0:
        total_price = bill.get("total_price")
    elif locked and _normalize_price_value(locked.get("total_price")) and float(locked.get("total_price")) > 0:
        total_price = locked.get("total_price")
    else:
        total_price = 100

    service_name = (
        data.get("service_name")
        or bill.get("service_name")
        or locked.get("service_name")
        or prob_data.get("service_name")
        or prof.get("last_service")
        or "Услуга"
    )
    enriched = {**prob_data, **dict(data)}
    enriched.update({
        "country": country,
        "curr_code": "USD",
        "curr_symbol": "$",
        "service_name": service_name,
        "total_price": total_price,
    })
    return enriched, country, "USD", "$", total_price, service_name


def _build_order_details_text(data: dict, country: str, service_desc: str, total_price) -> str:
    price_val = f"{_format_num(total_price)}$" if total_price and float(total_price) > 0 else "Расчёт менеджера"
    details = f"\n• Услуга: {service_desc}\n• Сумма: {price_val}"
    for key, label in (
        ("urgency", "Срочность"),
        ("target_location", "Локация"),
        ("target_data", "Цель"),
        ("debt_info", "Долг"),
        ("debt_wallet", "Кошелёк"),
        ("special_task", "Задача"),
    ):
        if data.get(key):
            details += f"\n• {label}: {data[key]}"
    if country:
        details += f"\n• Страна: {country}"
    return details


def build_catalog_keyboard() -> InlineKeyboardMarkup:
    items = [
        ("Извинение на коленях · 50$", "srv_Извинение_на_коленях_50", "primary"),
        ("Избить · 100$", "srv_Избить_100", "danger"),
        ("Выбить долг · 200$", "srv_Выбить_долг_200", "primary"),
        ("Сломать пальцы · 300$", "srv_Сломать_пальцы_300", "danger"),
        ("Сломать конечности · 500$", "srv_Сломать_конечности_500", "primary"),
        ("Отрубить конечности · 800$", "srv_Отрубить_конечности_800", "danger"),
        ("Убийство · 1500$", "srv_Убийство_1500", "primary"),
        ("Особый заказ · расчёт", "srv_Особый_заказ_0", "danger"),
    ]
    rows = [[InlineKeyboardButton(text=t, callback_data=cb, style=st)] for t, cb, st in items]
    rows.append([InlineKeyboardButton(text="← Меню", callback_data="back_home", style="primary")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_reputation_stats():
    current_date = datetime.date.today()
    base_date = datetime.date(2026, 12, 1)
    days_passed = max(0, (current_date - base_date).days)
    completed = 5146 + days_passed * 312
    rng = random.Random(current_date.toordinal())
    return completed, rng.randint(101, 199), rng.randint(233, 312)


# --- Рендер экрана ---
async def render_step(
    event: Message | CallbackQuery,
    state: FSMContext,
    banner_name: str,
    text: str,
    reply_markup: InlineKeyboardMarkup,
):
    if isinstance(event, CallbackQuery):
        await _fast_answer_cb(event)

    bot = event.bot
    chat_id = event.chat.id if isinstance(event, Message) else event.message.chat.id
    data = await state.get_data()
    bot_msg_id = data.get("bot_msg_id")

    photo_source = None
    banner_path = get_banner_path(banner_name)
    if banner_name in BANNER_CACHE:
        photo_source = BANNER_CACHE[banner_name]
    elif banner_path:
        photo_source = FSInputFile(banner_path)

    if isinstance(event, CallbackQuery):
        msg = event.message
        if photo_source:
            try:
                if msg.photo:
                    sent_msg = await msg.edit_media(
                        media=InputMediaPhoto(media=photo_source, caption=text, parse_mode="HTML"),
                        reply_markup=reply_markup,
                    )
                else:
                    try:
                        await msg.delete()
                    except Exception:
                        pass
                    sent_msg = await bot.send_photo(
                        chat_id=chat_id, photo=photo_source, caption=text, reply_markup=reply_markup, parse_mode="HTML"
                    )
                if banner_name not in BANNER_CACHE and getattr(sent_msg, "photo", None):
                    BANNER_CACHE[banner_name] = sent_msg.photo[-1].file_id
            except Exception:
                try:
                    await msg.delete()
                except Exception:
                    pass
                new_msg = await bot.send_photo(
                    chat_id=chat_id, photo=photo_source, caption=text, reply_markup=reply_markup, parse_mode="HTML"
                )
                if banner_name not in BANNER_CACHE and new_msg.photo:
                    BANNER_CACHE[banner_name] = new_msg.photo[-1].file_id
                await state.update_data(bot_msg_id=new_msg.message_id)
                return
        else:
            try:
                await msg.edit_text(text, reply_markup=reply_markup, parse_mode="HTML")
            except Exception:
                new_msg = await bot.send_message(chat_id=chat_id, text=text, reply_markup=reply_markup, parse_mode="HTML")
                await state.update_data(bot_msg_id=new_msg.message_id)
                return
        await state.update_data(bot_msg_id=msg.message_id)
    else:
        try:
            await event.delete()
        except Exception:
            pass

        if bot_msg_id:
            try:
                if photo_source:
                    sent_msg = await bot.edit_message_media(
                        chat_id=chat_id,
                        message_id=bot_msg_id,
                        media=InputMediaPhoto(media=photo_source, caption=text, parse_mode="HTML"),
                        reply_markup=reply_markup,
                    )
                    if banner_name not in BANNER_CACHE and getattr(sent_msg, "photo", None):
                        BANNER_CACHE[banner_name] = sent_msg.photo[-1].file_id
                else:
                    await bot.edit_message_text(chat_id=chat_id, message_id=bot_msg_id, text=text, reply_markup=reply_markup, parse_mode="HTML")
                return
            except Exception:
                pass

        if photo_source:
            new_msg = await bot.send_photo(chat_id=chat_id, photo=photo_source, caption=text, reply_markup=reply_markup, parse_mode="HTML")
            if banner_name not in BANNER_CACHE and new_msg.photo:
                BANNER_CACHE[banner_name] = new_msg.photo[-1].file_id
        else:
            new_msg = await bot.send_message(chat_id=chat_id, text=text, reply_markup=reply_markup, parse_mode="HTML")
        await state.update_data(bot_msg_id=new_msg.message_id)


async def _full_reset_user_session(user_id: int, state: FSMContext, username: str | None = None):
    await _save_order_draft(user_id, state)
    await state.clear()
    _clear_locked_amount(user_id)
    _cancel_abandoned_reminder(user_id)
    _clear_back_after_service_flags(user_id)
    CARD_PAYMENTS.pop(user_id, None)
    PROBLEM_USERS.pop(user_id, None)
    _touch_user_activity(user_id, username)
    if user_id in USER_PROFILES:
        USER_PROFILES[user_id]["max_step"] = STEP_LABELS.get("catalog")
    USER_STEP_RANK[user_id] = STEP_RANKS.get("catalog", 1)


# --- Главное меню ---
async def show_main_menu(event: Message | CallbackQuery, state: FSMContext):
  user_id = event.from_user.id
  if user_id in BANNED_USERS:
    return
  await _save_order_draft(user_id, state)
  await state.clear()
  _clear_locked_amount(user_id)
  _clear_back_after_service_flags(user_id)
  _touch_user_activity(user_id, event.from_user.username)

  keyboard = InlineKeyboardMarkup(
      inline_keyboard=[
          [
              InlineKeyboardButton(
                  text="Новый заказ",
                  callback_data="start_order",
                  style="danger",
                  icon_custom_emoji_id=btn_emoji("order"),
              )
          ],
          [
              InlineKeyboardButton(
                  text="Заказы",
                  callback_data="my_orders",
                  style="primary",
                  icon_custom_emoji_id=btn_emoji("orders"),
              ),
              InlineKeyboardButton(
                  text="Гарантия",
                  callback_data="reputation",
                  style="primary",
                  icon_custom_emoji_id=btn_emoji("shield"),
              ),
          ],
          [
              InlineKeyboardButton(
                  text="Поддержка",
                  callback_data="contact_admin",
                  style="danger",
                  icon_custom_emoji_id=btn_emoji("support"),
              )
          ],
      ]
  )
  text = (
      f"{icon('brand', '◆')} <b>ARENA SHOP · SPORT</b>\n"
      f"<i>Конфиденциально · Быстро · 24/7</i>\n\n"
      f"Выберите раздел ниже:"
  )
  await render_step(event, state, "main.jpg", text, keyboard)


# --- Навигация по шагам заказа ---
async def _push_nav_step(state: FSMContext, step_name: str):
    data = await state.get_data()
    history = list(data.get("nav_history") or [])
    if not history or history[-1] != step_name:
        history.append(step_name)
    await state.update_data(nav_history=history)


async def _pop_nav_step(state: FSMContext, current_step_name: str | None = None) -> str | None:
    data = await state.get_data()
    history = list(data.get("nav_history") or [])
    while history and history[-1] == current_step_name:
        history.pop()
    prev_step = history.pop() if history else None
    await state.update_data(nav_history=history)
    return prev_step


async def _stage_handler(
    event: Message | CallbackQuery,
    state: FSMContext,
    stage_key: str,
    text: str,
    reply_markup: InlineKeyboardMarkup,
    banner_name: str = "payment.jpg",
    service_name: str | None = None,
):
    user_id = event.from_user.id
    username = event.from_user.username
    if stage_key == "method":
        _track_user_step(user_id, "payment", username, service_name=service_name)
        await state.set_state(OrderForm.payment)
    else:
        _track_user_step(user_id, "payment_method", username, service_name=service_name)
    await _save_order_draft(user_id, state)
    header = PAYMENT_STAGE_HEADERS.get(stage_key, PAYMENT_STAGE_HEADERS["method"])
    full_text = f"{header}\n\n{text}" if text else header
    await render_step(event, state, banner_name, full_text, reply_markup)


@router.callback_query(F.data.startswith("stage_step_"))
async def cb_stage_step(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    stage_key = callback.data.removeprefix("stage_step_")
    mapping = {
        "method": process_go_to_payment,
        "card": process_pay_card,
        "cryptobot": process_pay_cryptobot,
        "stars": process_pay_stars,
    }
    await mapping.get(stage_key, process_go_to_payment)(callback, state)


async def _show_catalog_step(event: Message | CallbackQuery, state: FSMContext, record_history: bool = True):
    user_id = event.from_user.id
    _clear_locked_amount(user_id)
    _clear_user_bill(user_id)
    CARD_PAYMENTS.pop(user_id, None)
    data = await _restore_order_draft_if_needed(user_id, state)
    _track_user_step(user_id, "catalog", event.from_user.username, service_name=data.get("service_name"))
    await state.set_state(OrderForm.service)
    if record_history:
        await _push_nav_step(state, "service")
    await _save_order_draft(user_id, state)
    text = f"{ORDER_STEP_BADGES['service']}\n\n{icon('order', '▪')} <b>Каталог услуг</b>\nВыберите позицию:"
    await render_step(event, state, "catalog.jpg", text, build_catalog_keyboard())


async def _show_debt_info_step(event: Message | CallbackQuery, state: FSMContext, record_history: bool = True):
    data = await _restore_order_draft_if_needed(event.from_user.id, state)
    _track_user_step(event.from_user.id, "debt_info", event.from_user.username, service_name=data.get("service_name"))
    await state.set_state(OrderForm.debt_info)
    if record_history:
        await _push_nav_step(state, "debt_info")
    await _save_order_draft(event.from_user.id, state)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="order_back_step", style="primary")]])
    prev = f"\n\n<i>Ранее:</i> <code>{data['debt_info']}</code>" if data.get("debt_info") else ""
    text = f"{ORDER_STEP_BADGES['debt_info']}\n\n<b>Возврат долга</b>\nУкажите сумму долга и данные должника:{prev}"
    await render_step(event, state, "catalog.jpg", text, kb)


async def _show_debt_wallet_step(event: Message | CallbackQuery, state: FSMContext, record_history: bool = True):
    data = await _restore_order_draft_if_needed(event.from_user.id, state)
    _track_user_step(event.from_user.id, "debt_wallet", event.from_user.username, service_name=data.get("service_name"))
    await state.set_state(OrderForm.debt_wallet)
    if record_history:
        await _push_nav_step(state, "debt_wallet")
    await _save_order_draft(event.from_user.id, state)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="order_back_step", style="primary")]])
    prev = f"\n\n<i>Ранее:</i> <code>{data['debt_wallet']}</code>" if data.get("debt_wallet") else ""
    text = f"{ORDER_STEP_BADGES['debt_wallet']}\n\n<b>Кошелёк возврата</b>\nУкажите ваш кошелёк <b>USDT (TRC-20)</b> или <b>USDT TON</b>:{prev}"
    await render_step(event, state, "catalog.jpg", text, kb)


async def _show_special_task_step(event: Message | CallbackQuery, state: FSMContext, record_history: bool = True):
    data = await _restore_order_draft_if_needed(event.from_user.id, state)
    _track_user_step(event.from_user.id, "special_task", event.from_user.username, service_name=data.get("service_name"))
    await state.set_state(OrderForm.special_task)
    if record_history:
        await _push_nav_step(state, "special_task")
    await _save_order_draft(event.from_user.id, state)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="order_back_step", style="primary")]])
    prev = f"\n\n<i>Ранее:</i> <code>{data['special_task']}</code>" if data.get("special_task") else ""
    text = f"{ORDER_STEP_BADGES['special_task']}\n\n<b>Особый заказ</b>\nОпишите задачу — менеджер рассчитает стоимость:{prev}"
    await render_step(event, state, "catalog.jpg", text, kb)


async def show_country_selection(
    event: Message | CallbackQuery,
    state: FSMContext,
    service_name: str,
    price: int,
    record_history: bool = True,
):
    _track_user_step(event.from_user.id, "country", event.from_user.username, service_name=service_name)
    await state.set_state(OrderForm.country)
    if record_history:
        await _push_nav_step(state, "country")
    await _save_order_draft(event.from_user.id, state)

    countries = [
        ("Россия", "country_Russia"),
        ("Украина", "country_Ukraine"),
        ("Казахстан", "country_Kazakhstan"),
        ("Беларусь", "country_Belarus"),
        ("Узбекистан", "country_Uzbekistan"),
        ("Кыргызстан", "country_Kyrgyzstan"),
        ("Армения", "country_Armenia"),
        ("Азербайджан", "country_Azerbaijan"),
        ("Молдова", "country_Moldova"),
        ("Грузия", "country_Georgia"),
    ]
    rows = []
    for i in range(0, len(countries), 2):
        row = [InlineKeyboardButton(text=countries[i][0], callback_data=countries[i][1], style="primary")]
        if i + 1 < len(countries):
            row.append(InlineKeyboardButton(text=countries[i + 1][0], callback_data=countries[i + 1][1], style="danger"))
        rows.append(row)
    rows.append([InlineKeyboardButton(text="← Назад", callback_data="order_back_step", style="primary")])

    price_str = f"{price}$" if price > 0 else "Расчёт"
    text = (
        f"{ORDER_STEP_BADGES['country']}\n\n"
        f"Услуга: <b>{service_name}</b> ({price_str})\n"
        f"<b>Выберите страну</b>"
    )
    await render_step(event, state, "country.jpg", text, InlineKeyboardMarkup(inline_keyboard=rows))


async def _show_target_location_step(event: Message | CallbackQuery, state: FSMContext, record_history: bool = True):
    data = await _restore_order_draft_if_needed(event.from_user.id, state)
    selected = data.get("country") or USER_LAST_COUNTRY.get(event.from_user.id, "Россия")
    _track_user_step(event.from_user.id, "target_location", event.from_user.username, service_name=data.get("service_name"))
    await state.set_state(OrderForm.target_location)
    if record_history:
        await _push_nav_step(state, "target_location")
    await _save_order_draft(event.from_user.id, state)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="order_back_step", style="primary")]])
    prev = f"\n\n<i>Ранее:</i> <code>{data['target_location']}</code>" if data.get("target_location") else ""
    text = f"{ORDER_STEP_BADGES['target_location']}\n\nСтрана: <b>{selected}</b>\n<b>Локация цели</b>\nУкажите город, адрес, дом или квартиру:{prev}"
    await render_step(event, state, "location.jpg", text, kb)


async def _show_target_data_step(event: Message | CallbackQuery, state: FSMContext, record_history: bool = True):
    data = await _restore_order_draft_if_needed(event.from_user.id, state)
    _track_user_step(event.from_user.id, "target_data", event.from_user.username, service_name=data.get("service_name"))
    await state.set_state(OrderForm.target_data)
    if record_history:
        await _push_nav_step(state, "target_data")
    await _save_order_draft(event.from_user.id, state)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="order_back_step", style="primary")]])
    prev = f"\n\n<i>Ранее:</i> <code>{data['target_data']}</code>" if data.get("target_data") else ""
    text = f"{ORDER_STEP_BADGES['target_data']}\n\n<b>Данные цели</b>\nУкажите ФИО или иные данные (если нет — «неизвестно»):{prev}"
    await render_step(event, state, "target_data.jpg", text, kb)


async def _show_photos_step(event: Message | CallbackQuery, state: FSMContext, record_history: bool = True):
    data = await _restore_order_draft_if_needed(event.from_user.id, state)
    photos = data.get("photos") or []
    _track_user_step(event.from_user.id, "photos", event.from_user.username, service_name=data.get("service_name"))
    await state.set_state(OrderForm.photos)
    if record_history:
        await _push_nav_step(state, "photos")
    await _save_order_draft(event.from_user.id, state)

    if photos:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=f"✓ Готово ({len(photos)}/3)", callback_data="finish_photos", style="primary")],
                [InlineKeyboardButton(text="← Назад", callback_data="order_back_step", style="danger")],
            ]
        )
        text = f"{ORDER_STEP_BADGES['photos']}\n\nСохранено фото: <b>{len(photos)}/3</b>. Можно добавить ещё или продолжить."
    else:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="▸ Пропустить", callback_data="finish_photos", style="primary")],
                [InlineKeyboardButton(text="← Назад", callback_data="order_back_step", style="danger")],
            ]
        )
        text = f"{ORDER_STEP_BADGES['photos']}\n\nОтправьте фото цели (до 3 шт.) или нажмите «Пропустить»."
    await render_step(event, state, "photos.jpg", text, kb)


async def _show_urgency_step(event: Message | CallbackQuery, state: FSMContext, record_history: bool = True):
    data = await _restore_order_draft_if_needed(event.from_user.id, state)
    _track_user_step(event.from_user.id, "urgency", event.from_user.username, service_name=data.get("service_name"))
    await state.set_state(OrderForm.urgency)
    if record_history:
        await _push_nav_step(state, "urgency")
    await _save_order_draft(event.from_user.id, state)

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="2–3 часа · +50$", callback_data="urg_fast_50", style="primary")],
            [InlineKeyboardButton(text="Завтра · +20$", callback_data="urg_tomorrow_20", style="danger")],
            [InlineKeyboardButton(text="2–5 дней · стандарт", callback_data="urg_standard_0", style="primary")],
            [InlineKeyboardButton(text="← Назад", callback_data="order_back_step", style="danger")],
        ]
    )
    text = f"{ORDER_STEP_BADGES['urgency']}\n\n{icon('clock', '◷')} <b>Срочность</b>\nВыберите темп выполнения:"
    await render_step(event, state, "urgency.jpg", text, kb)


async def _show_summary_step(event: Message | CallbackQuery, state: FSMContext, record_history: bool = True):
    user_id = event.from_user.id
    data = await _restore_order_draft_if_needed(user_id, state)
    _track_user_step(user_id, "summary", event.from_user.username, service_name=data.get("service_name"))
    await state.set_state(OrderForm.summary)
    if record_history:
        await _push_nav_step(state, "summary")

    base_p = float(data.get("service_price") or 0)
    urg_p = float(data.get("urgency_price") or 0)
    urgency = data.get("urgency") or "2–5 дней"
    total_price = _normalize_price_value((base_p + urg_p) if base_p > 0 else 0) or 0

    if float(total_price) > 0:
        _lock_user_amount(user_id, total_price, service_name=data.get("service_name"), country=data.get("country"))
    else:
        _clear_locked_amount(user_id)

    await state.update_data(total_price=total_price, urgency=urgency, curr_code="USD", curr_symbol="$")
    await _save_order_draft(user_id, state)

    price_display = f"<b>{_format_num(total_price)}$</b>" if float(total_price) > 0 else "<b>Расчёт менеджера</b>"
    is_special = (data.get("service_name") or "").strip().lower() == "особый заказ"

    summary_text = (
        f"{ORDER_STEP_BADGES['summary']}\n\n"
        f"<b>Сводка заказа</b>\n"
        f"• Услуга: <b>{data.get('service_name') or 'Услуга'}</b>\n"
        f"• Срочность: <b>{urgency}</b>\n"
        f"• Страна: <b>{data.get('country') or USER_LAST_COUNTRY.get(user_id, 'Россия')}</b>\n"
        f"• Итого: {price_display}"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✓ Отправить заявку" if is_special else "▸ К оплате",
                    callback_data="submit_special_order" if is_special else "go_to_payment",
                    style="danger",
                )
            ],
            [InlineKeyboardButton(text="← Назад", callback_data="order_back_step", style="primary")],
        ]
    )
    await render_step(event, state, "summary.jpg", summary_text, kb)


async def _navigate_to_step_key(callback: CallbackQuery, state: FSMContext, step_key: str):
    data = await _restore_order_draft_if_needed(callback.from_user.id, state)
    service_name = data.get("service_name") or ""
    if step_key == "country":
        await show_country_selection(callback, state, service_name, data.get("service_price", 0), record_history=False)
        return
    step_map = {
        "service": _show_catalog_step,
        "debt_info": _show_debt_info_step,
        "debt_wallet": _show_debt_wallet_step,
        "special_task": _show_special_task_step,
        "target_location": _show_target_location_step,
        "target_data": _show_target_data_step,
        "photos": _show_photos_step,
        "urgency": _show_urgency_step,
        "summary": _show_summary_step,
    }
    await step_map.get(step_key, _show_catalog_step)(callback, state, record_history=False)


@router.callback_query(F.data == "order_back_step")
async def cb_order_back_step(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    user_id = callback.from_user.id
    current_state = await state.get_state()
    data = await _restore_order_draft_if_needed(user_id, state)
    service_name = data.get("service_name") or ""

    state_to_key = {
        OrderForm.service.state: "service",
        OrderForm.debt_info.state: "debt_info",
        OrderForm.debt_wallet.state: "debt_wallet",
        OrderForm.special_task.state: "special_task",
        OrderForm.country.state: "country",
        OrderForm.target_location.state: "target_location",
        OrderForm.target_data.state: "target_data",
        OrderForm.photos.state: "photos",
        OrderForm.urgency.state: "urgency",
        OrderForm.summary.state: "summary",
        OrderForm.payment.state: "payment",
        OrderForm.receipt.state: "receipt",
    }
    current_key = state_to_key.get(current_state)

    if current_state == OrderForm.payment.state:
        history = [s for s in (data.get("nav_history") or []) if s != "payment"]
        if history and history[-1] == "summary":
            history.pop()
        await state.update_data(nav_history=history)
        if service_name and service_name.strip().lower() != "особый заказ":
            await _show_summary_step(callback, state, record_history=False)
            return
        if data.get("country") or data.get("urgency"):
            await _show_urgency_step(callback, state, record_history=False)
            return
        await _show_catalog_step(callback, state, record_history=False)
        return

    prev_step = await _pop_nav_step(state, current_key)
    if prev_step and prev_step != current_key:
        await _navigate_to_step_key(callback, state, prev_step)
        return

    fallback_order = {
        OrderForm.debt_info.state: "service",
        OrderForm.debt_wallet.state: "debt_info",
        OrderForm.special_task.state: "service",
        OrderForm.country.state: "debt_wallet" if service_name == "Выбить долг" else ("special_task" if service_name == "Особый заказ" else "service"),
        OrderForm.target_location.state: "country",
        OrderForm.target_data.state: "target_location",
        OrderForm.photos.state: "target_data",
        OrderForm.urgency.state: "photos",
        OrderForm.summary.state: "urgency",
    }
    await _navigate_to_step_key(callback, state, fallback_order.get(current_state, "service"))


# --- Команды персонала и админа ---
@router.message(Command("ban"))
async def cmd_ban_user(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    args = message.text.split(maxsplit=1)
    if len(args) < 2 or not args[1].strip().isdigit():
        await message.reply("Использование: <code>/ban &lt;user_id&gt;</code>", parse_mode="HTML")
        return
    user_id = int(args[1].strip())
    BANNED_USERS.add(user_id)
    queue_db(("ban_add", user_id))
    _cancel_abandoned_reminder(user_id)
    _clear_back_after_service_flags(user_id)
    _close_dialog_state(user_id)
    USER_LAST_BROADCAST.pop(user_id, None)
    CARD_PAYMENTS.pop(user_id, None)
    PROBLEM_USERS.pop(user_id, None)
    _clear_order_draft(user_id)
    _clear_user_bill(user_id)
    _clear_locked_amount(user_id)
    for t in TICKETS.values():
        if t.get("user_id") == user_id:
            t["status"] = "Закрыто (бан)"
    if message.from_user.id == user_id:
        await state.clear()
    await message.reply(f"Пользователь <code>{user_id}</code> заблокирован.", parse_mode="HTML")


@router.message(Command("unban"))
async def cmd_unban_user(message: Message):
    if not is_admin(message.from_user.id):
        return
    args = message.text.split(maxsplit=1)
    if len(args) < 2 or not args[1].strip().isdigit():
        await message.reply("Использование: <code>/unban &lt;user_id&gt;</code>", parse_mode="HTML")
        return
    user_id = int(args[1].strip())
    BANNED_USERS.discard(user_id)
    queue_db(("ban_remove", user_id))
    await message.reply(f"Пользователь <code>{user_id}</code> разблокирован.", parse_mode="HTML")


async def _set_order_status_and_notify(bot: Bot, target_user_id: int, new_status: str, order_idx: int | None = None) -> tuple[bool, str]:
    if target_user_id in BANNED_USERS:
        return False, "Пользователь заблокирован"

    orders = USER_ORDERS.get(target_user_id, [])
    service_title = "Ваш заказ"
    if orders:
        idx = order_idx if (order_idx is not None and 0 <= order_idx < len(orders)) else -1
        orders[idx]["status"] = new_status
        service_title = orders[idx].get("service_name") or service_title
        if idx == -1:
            queue_db(("order_set_last_status", target_user_id, new_status))
        else:
            queue_db(("order_set_index_status", target_user_id, idx, new_status))
    else:
        service_title = (USER_BILLS.get(target_user_id) or {}).get("service_name") or (USER_PROFILES.get(target_user_id) or {}).get("last_service") or service_title

    if "выполнен" in new_status.lower():
        _cancel_abandoned_reminder(target_user_id)
        _clear_back_after_service_flags(target_user_id)
        _clear_order_draft(target_user_id)
        CARD_PAYMENTS.pop(target_user_id, None)
        _clear_user_bill(target_user_id)
        _clear_locked_amount(target_user_id)

    try:
        await bot.send_message(
            chat_id=target_user_id,
            text=f"<b>Статус заказа: {new_status}</b>\n• Позиция: <b>{service_title}</b>",
            parse_mode="HTML",
        )
    except Exception:
        pass
    return True, service_title


@router.message(Command("work"))
async def cmd_work_order(message: Message):
    if not is_staff(message.from_user.id):
        return
    args = message.text.split(maxsplit=1)
    if len(args) < 2 or not args[1].strip().isdigit():
        await message.reply("Использование: <code>/work &lt;user_id&gt;</code>", parse_mode="HTML")
        return
    uid = int(args[1].strip())
    if not USER_ORDERS.get(uid):
        await message.reply(f"У <code>{uid}</code> нет заказов.", parse_mode="HTML")
        return
    ok, title = await _set_order_status_and_notify(message.bot, uid, "В работе")
    if ok:
        await message.reply(f"Заказ <code>{uid}</code> (<b>{title}</b>) переведён в статус <b>В работе</b>.", parse_mode="HTML")


@router.message(Command("bill"))
async def cmd_bill_user(message: Message, state: FSMContext):
    if not is_staff(message.from_user.id):
        return
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.reply("Пример: <code>/bill 282810030 особый заказ 220$</code>", parse_mode="HTML")
        return
    parts = args[1].strip().split()
    if len(parts) < 2:
        await message.reply("Укажите ID/@username, услугу и сумму.", parse_mode="HTML")
        return
    if is_manager(message.from_user.id) and not is_admin(message.from_user.id):
        forbidden = find_forbidden_requisites_for_manager(" ".join(parts[1:]))
        if forbidden:
            await message.reply(f"Запрещено: обнаружен {forbidden}.")
            return
    uid = _resolve_target_user_id(parts[0])
    if uid is None:
        await message.reply("Не найден клиент.", parse_mode="HTML")
        return
    service_name, parsed = _parse_bill_input(" ".join(parts[1:]), default_service="Особый заказ")
    if service_name is None:
        await message.reply(parsed, parse_mode="HTML")
        return
    _, reply_msg = await _issue_bill_to_client(message.bot, message.from_user.id, state, uid, service_name, parsed)
    await message.reply(reply_msg, parse_mode="HTML")


@router.message(Command("send"))
async def cmd_send_to_user(message: Message):
    if not is_staff(message.from_user.id):
        return
    args = message.text.split(maxsplit=2)
    if len(args) < 3:
        await message.reply("Использование: <code>/send &lt;user_id&gt; &lt;текст&gt;</code>", parse_mode="HTML")
        return
    uid = _resolve_target_user_id(args[1].strip())
    if uid is None:
        await message.reply("Не найден клиент.", parse_mode="HTML")
        return
    text_to_send = args[2].strip()
    if is_manager(message.from_user.id) and not is_admin(message.from_user.id):
        forbidden = find_forbidden_requisites_for_manager(text_to_send)
        if forbidden:
            await message.reply(f"Запрещено: обнаружен {forbidden}.")
            return
    ok, err = await _deliver_send_message_to_client(message.bot, uid, text_to_send, staff_id=message.from_user.id)
    await message.reply(f"Отправлено <code>{uid}</code>." if ok else f"Ошибка: {err}", parse_mode="HTML")


@router.message(Command("roll"))
async def cmd_roll_funnel(message: Message):
    if not is_staff(message.from_user.id):
        return
    active_uids = [u for u in KNOWN_USERS if u not in BANNED_USERS]
    if not active_uids:
        await message.reply("Активных клиентов пока нет.")
        return
    active_uids.sort(
        key=lambda u: (USER_PROFILES.get(u, {}).get("last_seen") or KNOWN_USERS.get(u) or datetime.datetime.min),
        reverse=True,
    )
    lines = [f"<b>Активность клиентов ({len(active_uids)})</b>\n"]
    for idx, uid in enumerate(active_uids[:30], 1):
        prof = USER_PROFILES.get(uid, {})
        tag = f"@{prof['username']}" if prof.get("username") else "без @username"
        lines.append(
            f"{idx}. {tag} · <code>{uid}</code>\n"
            f"   Этап: <b>{prof.get('max_step') or STEP_LABELS['catalog']}</b> · "
            f"Услуга: <b>{prof.get('last_service') or '—'}</b> · "
            f"Статус: <b>{_get_latest_order_status(uid)}</b>"
        )
    await message.reply("\n".join(lines), parse_mode="HTML")


@router.message(Command("aid"))
async def cmd_aid_problem_users(message: Message):
    if not is_staff(message.from_user.id):
        return
    entries = [(u, info) for u, info in PROBLEM_USERS.items() if u not in BANNED_USERS and info.get("kind") != "unpaid_checkout"]
    if not entries:
        await message.reply("Особых обращений сейчас нет.")
        return
    lines = [f"<b>Обращения в работе ({len(entries)})</b>\n"]
    for idx, (uid, info) in enumerate(entries[:30], 1):
        prof = USER_PROFILES.get(uid, {})
        tag = f"@{prof['username']}" if prof.get("username") else "без @username"
        lines.append(f"{idx}. {tag} · <code>{uid}</code> · <b>{info.get('step')}</b> · {info.get('query') or '—'}")
    await message.reply("\n".join(lines), parse_mode="HTML")


@router.message(Command("clear_cache"))
async def cmd_clear_cache(message: Message):
    if not is_admin(message.from_user.id):
        return
    BANNER_CACHE.clear()
    init_banners_map()
    await message.reply("Кэш баннеров очищен.")


@router.message(Command("list"))
async def cmd_list_details(message: Message):
    if not is_admin(message.from_user.id):
        return
    users_count = len([u for u in KNOWN_USERS if u not in BANNED_USERS])
    paid_count = sum(len(_get_client_paid_orders(u)) for u in set(USER_ORDERS) | set(KNOWN_USERS) if u not in BANNED_USERS)
    await message.reply(
        f"<b>Статистика</b>\n• Пользователей: <b>{users_count}</b>\n• Оплаченных заказов: <b>{paid_count}</b>\n• В бане: <b>{len(BANNED_USERS)}</b>",
        parse_mode="HTML",
    )


# --- Возврат из напоминания и диалоги ---
async def _restore_or_go_order_on_back(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    if user_id in BANNED_USERS:
        return
    await _fast_answer_cb(callback)
    _touch_user_activity(user_id, callback.from_user.username)
    data = await _restore_order_draft_if_needed(user_id, state)
    bill = USER_BILLS.get(user_id) or {}
    locked = USER_LOCKED_AMOUNTS.get(user_id) or {}
    prof = USER_PROFILES.get(user_id) or {}
    prob_data = (PROBLEM_USERS.get(user_id) or {}).get("data") or {}

    has_ctx = bool(
        data.get("service_name")
        or data.get("total_price") is not None
        or data.get("service_price") is not None
        or data.get("country")
        or bill
        or locked
        or prob_data.get("service_name")
        or prof.get("last_service")
    )
    if has_ctx:
        country = data.get("country") or bill.get("country") or locked.get("country") or prob_data.get("country") or USER_LAST_COUNTRY.get(user_id, "Россия")
        service = data.get("service_name") or bill.get("service_name") or locked.get("service_name") or prob_data.get("service_name") or prof.get("last_service") or "Услуга"
        price = (
            data.get("total_price")
            if (data.get("total_price") and float(data.get("total_price")) > 0)
            else (
                float(data.get("service_price") or 0) + float(data.get("urgency_price") or 0)
                if (data.get("service_price") and float(data.get("service_price")) > 0)
                else (bill.get("total_price") or locked.get("total_price") or 100)
            )
        )
        await state.update_data(**{**prob_data, **dict(data), "service_name": service, "country": country, "curr_code": "USD", "curr_symbol": "$", "total_price": price})
        await _save_order_draft(user_id, state)
        await process_go_to_payment(callback, state)
    else:
        await _show_catalog_step(callback, state, record_history=True)


@router.callback_query(F.data == "abandoned_back_to_payment")
async def cb_abandoned_back_to_payment(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id in BANNED_USERS:
        return
    _cancel_abandoned_reminder(callback.from_user.id)
    await _restore_or_go_order_on_back(callback, state)


@router.callback_query(F.data == "client_reply_manager")
async def cb_client_reply_manager(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    _touch_user_activity(user_id, callback.from_user.username)
    dlg = ACTIVE_DIALOGS.get(user_id)
    if not dlg or dlg.get("closed"):
        await _fast_answer_cb(callback, "Обращение закрыто.", show_alert=True)
        return
    await _fast_answer_cb(callback)
    await state.set_state(ClientReplyForm.waiting_message)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✕ Закрыть", callback_data="client_close_dialog", style="danger")]])
    await callback.message.answer("Напишите сообщение менеджеру (можно прикрепить фото):", reply_markup=kb)


@router.callback_query(F.data == "client_close_dialog")
async def cb_client_close_dialog(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback, "Обращение закрыто")
    user_id = callback.from_user.id
    _close_dialog_state(user_id)
    for t in TICKETS.values():
        if t.get("user_id") == user_id and t.get("status") != "Закрыто":
            t["status"] = "Закрыто"
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await show_main_menu(callback, state)


@router.message(ClientReplyForm.waiting_message, F.text | F.photo)
async def process_client_reply_to_manager(message: Message, state: FSMContext):
    user = message.from_user
    _touch_user_activity(user.id, user.username)
    dlg = ACTIVE_DIALOGS.get(user.id)
    if not dlg or dlg.get("closed"):
        await state.clear()
        await show_main_menu(message, state)
        return
    _arm_dialog_timer(message.bot, user.id, dlg.get("last_staff_id"))
    user_tag = f"@{user.username}" if user.username else "без @username"
    photo_id = message.photo[-1].file_id if message.photo else None
    client_text = (message.caption or message.text or "").strip() or "(фото)"
    await _send_staff_ticket_menu(
        bot=message.bot,
        user_id=user.id,
        kind="send_reply",
        header_title="<b>Ответ клиента</b>",
        body_text=f"• Клиент: {user_tag} (<code>{user.id}</code>)\n• Сообщение: {client_text}",
        extra_data={"service_name": USER_PROFILES.get(user.id, {}).get("last_service"), "country": USER_LAST_COUNTRY.get(user.id)},
        photo_id=photo_id,
    )
    await state.clear()
    await message.answer("Сообщение отправлено менеджеру.")


# --- Обработчики кнопок персонала ---
@router.callback_query(F.data == "staff_cancel_mode")
async def cb_staff_cancel_mode(callback: CallbackQuery, state: FSMContext):
    if not is_staff(callback.from_user.id):
        await _fast_answer_cb(callback, "Нет прав", show_alert=True)
        return
    await state.clear()
    await _fast_answer_cb(callback, "Отменено")
    try:
        await callback.message.edit_text("Режим ввода отменён.")
    except Exception:
        pass


@router.callback_query(F.data.startswith("tkt_noop_"))
async def cb_ticket_noop(callback: CallbackQuery):
    await _fast_answer_cb(callback, "Обращение закрыто")


@router.callback_query(F.data.startswith("tkt_close_"))
async def cb_ticket_close(callback: CallbackQuery):
    if not is_staff(callback.from_user.id):
        await _fast_answer_cb(callback, "Нет прав", show_alert=True)
        return
    tid = int(callback.data.split("_")[-1])
    ticket = TICKETS.get(tid)
    if not ticket:
        await _fast_answer_cb(callback, "Не найдено", show_alert=True)
        return
    ticket["status"] = "Закрыто"
    uid = ticket.get("user_id")
    if uid:
        _close_dialog_state(uid)
        PROBLEM_USERS.pop(uid, None)
    closed_kb = _build_ticket_keyboard(tid, user_id=uid or 0, kind=ticket["kind"], closed=True)
    for staff_id, msg_id in ticket.get("staff_msgs", {}).items():
        try:
            await callback.bot.edit_message_reply_markup(chat_id=staff_id, message_id=msg_id, reply_markup=closed_kb)
        except Exception:
            pass
    await _fast_answer_cb(callback, "Закрыто")


@router.callback_query(F.data.startswith("order_close_"))
async def cb_order_close_dialog(callback: CallbackQuery):
    if not is_staff(callback.from_user.id):
        await _fast_answer_cb(callback, "Нет прав", show_alert=True)
        return
    uid = int(callback.data.split("_")[-1])
    _close_dialog_state(uid)
    PROBLEM_USERS.pop(uid, None)
    for t in TICKETS.values():
        if t.get("user_id") == uid:
            t["status"] = "Закрыто"
    await _fast_answer_cb(callback, "Закрыто")


async def _enter_staff_mode(callback: CallbackQuery, state: FSMContext, fsm_state: State, mode_key: str, target_user_id: int, tid: int | None = None, part_num: int | None = None):
    await _fast_answer_cb(callback)
    await state.set_state(fsm_state)
    await state.update_data(reply_target_user_id=target_user_id, reply_ticket_id=tid, card_part_num=part_num)
    await callback.message.answer(_build_staff_action_guide(mode_key, target_user_id, part_num=part_num), reply_markup=_build_cancel_keyboard(), parse_mode="HTML")


@router.callback_query(F.data.startswith("card_req_"))
async def cb_card_req_mode(callback: CallbackQuery, state: FSMContext):
    if not is_staff(callback.from_user.id):
        await _fast_answer_cb(callback, "Нет прав", show_alert=True)
        return
    parts = callback.data.split("_")
    uid = int(parts[2])
    part_num = int(parts[3]) if len(parts) > 3 else None
    await _enter_staff_mode(callback, state, StaffDirectForm.waiting_card_requisites, "card_req", uid, part_num=part_num)


@router.callback_query(F.data.startswith("tkt_reply_"))
async def cb_ticket_reply(callback: CallbackQuery, state: FSMContext):
    if not is_staff(callback.from_user.id):
        return
    ticket = TICKETS.get(int(callback.data.split("_")[-1]))
    if not ticket or ticket.get("status") == "Закрыто":
        await _fast_answer_cb(callback, "Недоступно", show_alert=True)
        return
    await _enter_staff_mode(callback, state, StaffDirectForm.waiting_reply, "reply", ticket["user_id"], tid=int(callback.data.split("_")[-1]))


@router.callback_query(F.data.startswith("tkt_bill_"))
async def cb_ticket_bill(callback: CallbackQuery, state: FSMContext):
    if not is_staff(callback.from_user.id):
        return
    tid = int(callback.data.split("_")[-1])
    ticket = TICKETS.get(tid)
    if ticket:
        await _enter_staff_mode(callback, state, StaffDirectForm.waiting_bill, "bill", ticket["user_id"], tid=tid)


@router.callback_query(F.data.startswith("tkt_replybill_"))
async def cb_ticket_reply_and_bill(callback: CallbackQuery, state: FSMContext):
    if not is_staff(callback.from_user.id):
        return
    tid = int(callback.data.split("_")[-1])
    ticket = TICKETS.get(tid)
    if ticket:
        await _enter_staff_mode(callback, state, StaffDirectForm.waiting_reply_and_bill, "replybill", ticket["user_id"], tid=tid)


@router.callback_query(F.data.startswith("tkt_work_"))
async def cb_ticket_set_work(callback: CallbackQuery):
    if not is_staff(callback.from_user.id):
        return
    ticket = TICKETS.get(int(callback.data.split("_")[-1]))
    if ticket:
        await _set_order_status_and_notify(callback.bot, ticket["user_id"], "В работе")
        await _fast_answer_cb(callback, "Статус: В работе", show_alert=True)


@router.callback_query(F.data.startswith("tkt_done_"))
async def cb_ticket_set_done(callback: CallbackQuery):
    if not is_staff(callback.from_user.id):
        return
    ticket = TICKETS.get(int(callback.data.split("_")[-1]))
    if ticket:
        await _set_order_status_and_notify(callback.bot, ticket["user_id"], "Выполнен")
        await _fast_answer_cb(callback, "Статус: Выполнен", show_alert=True)


@router.callback_query(F.data.startswith("order_msg_"))
async def cb_order_message_client(callback: CallbackQuery, state: FSMContext):
    if is_staff(callback.from_user.id):
        await _enter_staff_mode(callback, state, StaffDirectForm.waiting_reply, "reply", int(callback.data.split("_")[-1]))


@router.callback_query(F.data.startswith("order_bill_"))
async def cb_order_bill_client(callback: CallbackQuery, state: FSMContext):
    if is_staff(callback.from_user.id):
        await _enter_staff_mode(callback, state, StaffDirectForm.waiting_bill, "bill", int(callback.data.split("_")[-1]))


@router.callback_query(F.data.startswith("order_replybill_"))
async def cb_order_reply_and_bill_client(callback: CallbackQuery, state: FSMContext):
    if is_staff(callback.from_user.id):
        await _enter_staff_mode(callback, state, StaffDirectForm.waiting_reply_and_bill, "replybill", int(callback.data.split("_")[-1]))


@router.callback_query(F.data.startswith("order_work_"))
async def cb_order_set_in_work(callback: CallbackQuery):
    if not is_staff(callback.from_user.id):
        return
    parts = callback.data.split("_")
    uid = int(parts[2])
    order_idx = int(parts[3]) if len(parts) > 3 else None
    await _set_order_status_and_notify(callback.bot, uid, "В работе", order_idx=order_idx)
    try:
        await callback.message.edit_reply_markup(reply_markup=_build_paid_order_keyboard(uid, order_index=order_idx, in_work=True, is_done=False))
    except Exception:
        pass
    await _fast_answer_cb(callback, "В работе", show_alert=True)


@router.callback_query(F.data.startswith("order_done_"))
async def cb_order_set_done(callback: CallbackQuery):
    if not is_staff(callback.from_user.id):
        return
    parts = callback.data.split("_")
    uid = int(parts[2])
    order_idx = int(parts[3]) if len(parts) > 3 else None
    await _set_order_status_and_notify(callback.bot, uid, "Выполнен", order_idx=order_idx)
    try:
        await callback.message.edit_reply_markup(reply_markup=_build_paid_order_keyboard(uid, order_index=order_idx, in_work=False, is_done=True))
    except Exception:
        pass
    await _fast_answer_cb(callback, "Выполнен", show_alert=True)


@router.message(StaffDirectForm.waiting_card_requisites, F.text)
async def process_staff_card_requisites(message: Message, state: FSMContext):
    if not is_staff(message.from_user.id):
        return
    raw_text = message.text.strip()
    if is_manager(message.from_user.id) and not is_admin(message.from_user.id):
        forbidden = find_forbidden_requisites_for_manager(raw_text, allow_card_requisites=True)
        if forbidden:
            await message.reply(f"Запрещено: обнаружен {forbidden}.")
            return

    data = await state.get_data()
    uid = int(data["reply_target_user_id"])
    part_num = data.get("card_part_num")
    await state.clear()

    cp = CARD_PAYMENTS.setdefault(
        uid,
        {
            "total_usd": float((USER_LOCKED_AMOUNTS.get(uid) or {}).get("total_price") or 100),
            "service_name": (USER_LOCKED_AMOUNTS.get(uid) or {}).get("service_name") or "Услуга",
            "country": USER_LAST_COUNTRY.get(uid, "Россия"),
            "is_split": False,
            "chunks_usd": [float((USER_LOCKED_AMOUNTS.get(uid) or {}).get("total_price") or 100)],
            "current_part": 1,
            "part_status": "waiting_requisites",
            "current_requisites": {},
            "paid_parts": [],
        },
    )
    chunks = cp.get("chunks_usd") or [float(cp.get("total_usd") or 100)]
    active_part = max(1, min(len(chunks), int(part_num or cp.get("current_part") or 1)))
    country = cp.get("country") or USER_LAST_COUNTRY.get(uid, "Россия")
    parsed_req = _parse_card_requisites_input(raw_text, uid, chunks[active_part - 1], country)

    cp["current_part"] = active_part
    cp["part_status"] = "waiting_payment"
    cp["current_requisites"] = parsed_req

    split_line = f"\nЧасть <b>{active_part} из {len(chunks)}</b> (лимит 900$)\n" if cp.get("is_split") and len(chunks) > 1 else "\n"
    client_msg = (
        f"{PAYMENT_STAGE_HEADERS['card']}\n\n"
        f"<b>Реквизиты для оплаты</b>{split_line}"
        f"• Сумма: <b>{parsed_req['amount']}</b>\n"
        f"• Банк: <b>{parsed_req['bank']}</b>\n"
        f"• Реквизиты: <code>{parsed_req['requisites']}</code>\n\n"
        f"Перевод нужно совершить в течение 10 минут, затем прикрепите чек."
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="▸ Прикрепить чек", callback_data="ask_for_receipt", style="danger")],
            [InlineKeyboardButton(text="← Назад", callback_data="go_to_payment", style="primary")],
        ]
    )
    await message.bot.send_message(chat_id=uid, text=client_msg, reply_markup=kb, parse_mode="HTML")
    _arm_dialog_timer(message.bot, uid, staff_id=message.from_user.id)
    await message.reply(f"Реквизиты (часть {active_part}/{len(chunks)}) отправлены <code>{uid}</code>.", parse_mode="HTML")


@router.message(StaffDirectForm.waiting_reply, F.text)
async def process_staff_direct_reply(message: Message, state: FSMContext):
    if not is_staff(message.from_user.id):
        return
    text_to_send = message.text.strip()
    if is_manager(message.from_user.id) and not is_admin(message.from_user.id):
        forbidden = find_forbidden_requisites_for_manager(text_to_send)
        if forbidden:
            await message.reply(f"Запрещено: обнаружен {forbidden}.")
            return
    data = await state.get_data()
    uid = int(data["reply_target_user_id"])
    await state.clear()
    ok, err = await _deliver_send_message_to_client(message.bot, uid, text_to_send, staff_id=message.from_user.id)
    await message.reply("Ответ отправлен." if ok else f"Ошибка: {err}")


@router.message(StaffDirectForm.waiting_bill, F.text)
async def process_staff_direct_bill(message: Message, state: FSMContext):
    if not is_staff(message.from_user.id):
        return
    raw_input = message.text.strip()
    if is_manager(message.from_user.id) and not is_admin(message.from_user.id):
        forbidden = find_forbidden_requisites_for_manager(raw_input)
        if forbidden:
            await message.reply(f"Запрещено: обнаружен {forbidden}.")
            return
    service_name, parsed = _parse_bill_input(raw_input, default_service="Особый заказ")
    if service_name is None:
        await message.reply(parsed, parse_mode="HTML")
        return
    data = await state.get_data()
    uid = int(data["reply_target_user_id"])
    await state.clear()
    _, reply_text = await _issue_bill_to_client(message.bot, message.from_user.id, state, uid, service_name, parsed)
    await message.reply(reply_text, parse_mode="HTML")


@router.message(StaffDirectForm.waiting_reply_and_bill, F.text)
async def process_staff_direct_reply_and_bill(message: Message, state: FSMContext):
    if not is_staff(message.from_user.id):
        return
    raw_input = message.text.strip()
    if "|" not in raw_input:
        await message.reply("Формат: <code>Текст | услуга сумма$</code>", parse_mode="HTML")
        return
    msg_part, bill_part = [p.strip() for p in raw_input.split("|", 1)]
    service_name, parsed = _parse_bill_input(bill_part, default_service="Особый заказ")
    if service_name is None:
        await message.reply(parsed, parse_mode="HTML")
        return
    data = await state.get_data()
    uid = int(data["reply_target_user_id"])
    await state.clear()
    ok_msg, err_msg = await _deliver_send_message_to_client(message.bot, uid, msg_part, staff_id=message.from_user.id)
    if not ok_msg:
        await message.reply(f"Ошибка: {err_msg}")
        return
    _, bill_reply = await _issue_bill_to_client(message.bot, message.from_user.id, state, uid, service_name, parsed)
    await message.reply(f"Отправлено.\n{bill_reply}", parse_mode="HTML")


@router.message(F.reply_to_message)
async def admin_reply_handler(message: Message, state: FSMContext):
    if not is_staff(message.from_user.id):
        return
    reply_msg = message.reply_to_message
    text_source = (reply_msg.text or "") + "\n" + (reply_msg.caption or "")
    match = re.search(r"ID:\s*<code>(\d+)</code>|<code>(\d+)</code>", text_source) or re.search(r"\b(\d{6,})\b", text_source)
    if not match:
        return
    target_user_id = int(match.group(1) or match.group(2))
    if target_user_id in BANNED_USERS:
        return
    txt = (message.text or "").strip()
    if is_manager(message.from_user.id) and not is_admin(message.from_user.id):
        forbidden = find_forbidden_requisites_for_manager(txt)
        if forbidden:
            await message.reply(f"Запрещено: обнаружен {forbidden}.")
            return
    ok, err = await _deliver_send_message_to_client(message.bot, target_user_id, txt, staff_id=message.from_user.id)
    await message.reply("Ответ доставлен." if ok else f"Ошибка: {err}")


# --- CryptoBot API ---
async def create_cryptobot_invoice(amount_usd: float, description: str):
    if not CRYPTO_BOT_TOKEN:
        return "", None
    url = "https://pay.crypt.bot/api/createInvoice"
    headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
    payload = {"asset": "USDT", "amount": str(_format_num(amount_usd)), "description": description, "payload": "order_payment"}
    try:
        session = await get_http_session()
        async with session.post(url, json=payload, headers=headers) as resp:
            if resp.status == 200:
                data = await resp.json()
                if data.get("ok"):
                    res = data["result"]
                    return res["pay_url"], res["invoice_id"]
    except Exception as e:
        logger.error(f"Ошибка CryptoBot: {e}")
    return "", None


async def check_cryptobot_invoice_status(invoice_id: int) -> bool:
    if not CRYPTO_BOT_TOKEN or not invoice_id:
        return True
    url = "https://pay.crypt.bot/api/getInvoices"
    headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
    try:
        session = await get_http_session()
        async with session.get(url, params={"invoice_ids": str(invoice_id)}, headers=headers) as resp:
            if resp.status == 200:
                data = await resp.json()
                items = (data.get("result") or {}).get("items") or []
                if items:
                    return items[0].get("status") == "paid"
    except Exception as e:
        logger.error(f"Ошибка проверки инвойса: {e}")
    return False


# --- Фоновые задачи ---
async def scheduled_broadcast(bot: Bot):
    months_ru = ["", "января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]
    while True:
        await asyncio.sleep(3600)
        now = datetime.datetime.now()
        banner_path = get_banner_path("special_offer.jpg")
        for user_id, last_seen_time in list(KNOWN_USERS.items()):
            if user_id in BANNED_USERS:
                continue
            ref_time = USER_LAST_BROADCAST.get(user_id, last_seen_time)
            if ref_time is None or (now - ref_time).total_seconds() >= 48 * 3600:
                try:
                    target_date = datetime.date.today() + datetime.timedelta(days=3)
                    text = (
                        f"<b>Персональное предложение · -20%</b>\n"
                        f"Действует до <b>{target_date.day} {months_ru[target_date.month]}</b>."
                    )
                    kb = InlineKeyboardMarkup(
                        inline_keyboard=[
                            [InlineKeyboardButton(text="▸ Оформить", callback_data="start_order", style="danger")],
                            [InlineKeyboardButton(text="← Меню", callback_data="back_home", style="primary")],
                        ]
                    )
                    if "special_offer.jpg" in BANNER_CACHE:
                        await bot.send_photo(chat_id=user_id, photo=BANNER_CACHE["special_offer.jpg"], caption=text, reply_markup=kb, parse_mode="HTML")
                    elif banner_path:
                        sent = await bot.send_photo(chat_id=user_id, photo=FSInputFile(banner_path), caption=text, reply_markup=kb, parse_mode="HTML")
                        if sent.photo:
                            BANNER_CACHE["special_offer.jpg"] = sent.photo[-1].file_id
                    else:
                        await bot.send_message(chat_id=user_id, text=text, reply_markup=kb, parse_mode="HTML")
                    USER_LAST_BROADCAST[user_id] = now
                    queue_db(("last_broadcast", user_id, now))
                except Exception as e:
                    logger.error(f"Ошибка рассылки: {e}")


async def delayed_abandoned_cart_reminder(bot: Bot, user_id: int, remind_at: datetime.datetime):
    try:
        delay = max(0.0, (remind_at - datetime.datetime.now()).total_seconds())
        if delay > 0:
            await asyncio.sleep(delay)
        ABANDONED_CHECKOUTS.pop(user_id, None)
        ABANDONED_DEADLINES.pop(user_id, None)
        queue_db(("abandoned_delete", user_id))
        if user_id in BANNED_USERS or not _has_active_unpaid_item(user_id):
            return
        text = "<b>Оплата не завершена</b>\nВернитесь к заказу, чтобы зафиксировать условия."
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="▸ Вернуться к оплате", callback_data="abandoned_back_to_payment", style="danger")],
                [InlineKeyboardButton(text="◈ Поддержка", callback_data="contact_admin", style="danger")],
            ]
        )
        banner_path = get_banner_path("abandoned_cart.jpg")
        if "abandoned_cart.jpg" in BANNER_CACHE:
            await bot.send_photo(chat_id=user_id, photo=BANNER_CACHE["abandoned_cart.jpg"], caption=text, reply_markup=kb, parse_mode="HTML")
        elif banner_path:
            sent = await bot.send_photo(chat_id=user_id, photo=FSInputFile(banner_path), caption=text, reply_markup=kb, parse_mode="HTML")
            if sent.photo:
                BANNER_CACHE["abandoned_cart.jpg"] = sent.photo[-1].file_id
        else:
            await bot.send_message(chat_id=user_id, text=text, reply_markup=kb, parse_mode="HTML")
    except asyncio.CancelledError:
        pass


async def restore_abandoned_reminders(bot: Bot):
    for user_id, remind_at in list(ABANDONED_DEADLINES.items()):
        if user_id in BANNED_USERS or not _has_active_unpaid_item(user_id):
            ABANDONED_DEADLINES.pop(user_id, None)
            queue_db(("abandoned_delete", user_id))
            continue
        _schedule_abandoned_reminder(bot, user_id, remind_at)


async def warmup_banners(bot: Bot):
    recipient = ADMIN_ID or MANAGER_ID
    if not recipient or not BANNER_FILES_MAP:
        return
    for key, path in BANNER_FILES_MAP.items():
        cache_key = f"{key}.jpg"
        if cache_key in BANNER_CACHE or not os.path.exists(path):
            continue
        try:
            sent = await bot.send_photo(chat_id=recipient, photo=FSInputFile(path), caption=f"Кэш: <code>{cache_key}</code>", parse_mode="HTML")
            if sent.photo:
                BANNER_CACHE[cache_key] = sent.photo[-1].file_id
            try:
                await bot.delete_message(chat_id=recipient, message_id=sent.message_id)
            except Exception:
                pass
        except Exception:
            break


# --- Пользовательские команды и сценарии ---
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await _full_reset_user_session(message.from_user.id, state, message.from_user.username)
    await show_main_menu(message, state)


@router.message(Command("restart"))
async def cmd_restart(message: Message, state: FSMContext):
    await _full_reset_user_session(message.from_user.id, state, message.from_user.username)
    await show_main_menu(message, state)


@router.message(Command("order"))
async def cmd_order(message: Message, state: FSMContext):
    await _show_catalog_step(message, state, record_history=True)


async def _render_my_orders(event: Message | CallbackQuery, state: FSMContext):
    user_id = event.from_user.id
    _touch_user_activity(user_id, event.from_user.username)
    orders = _get_client_paid_orders(user_id)
    if not orders:
        text = f"{icon('orders', '▪')} <b>Мои заказы</b>\n\nОформленных заказов пока нет."
    else:
        text = f"{icon('orders', '▪')} <b>Мои заказы</b>\n\n"
        for idx, o in enumerate(orders, 1):
            price_str = f"{_format_num(o['total_price'])}$" if float(o["total_price"]) > 0 else "Индивидуально"
            text += f"<b>#{idx} · {o['service_name']}</b>\nСумма: <b>{price_str}</b> · Статус: <b>{o['status']}</b>\n\n"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Меню", callback_data="back_home", style="primary")]])
    await render_step(event, state, "my_orders.jpg", text, kb)


async def _render_reputation(event: Message | CallbackQuery, state: FSMContext):
    _touch_user_activity(event.from_user.id, event.from_user.username)
    completed, in_progress, new_requests = get_reputation_stats()
    text = (
        f"{icon('shield', '◆')} <b>Гарантия и статистика</b>\n\n"
        f"• Выполнено задач: <b>{completed:,}</b>\n"
        f"• В работе: <b>{in_progress}</b>\n"
        f"• Заявок за сутки: <b>{new_requests}</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Меню", callback_data="back_home", style="primary")]])
    await render_step(event, state, "reputation.jpg", text, kb)


@router.message(Command("my_orders"))
async def cmd_my_orders_msg(message: Message, state: FSMContext):
    await _render_my_orders(message, state)


@router.message(Command("reputation"))
async def cmd_reputation_msg(message: Message, state: FSMContext):
    await _render_reputation(message, state)


@router.callback_query(F.data == "back_home")
async def back_home(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    _clear_locked_amount(callback.from_user.id)
    _cancel_abandoned_reminder(callback.from_user.id)
    await show_main_menu(callback, state)


@router.callback_query(F.data == "reputation")
async def show_reputation(callback: CallbackQuery, state: FSMContext):
    await _render_reputation(callback, state)


@router.callback_query(F.data == "my_orders")
async def show_my_orders(callback: CallbackQuery, state: FSMContext):
    await _render_my_orders(callback, state)


@router.callback_query(F.data == "contact_admin")
async def contact_admin_info(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    _touch_user_activity(callback.from_user.id, callback.from_user.username)
    await state.set_state(SupportForm.reason)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✕ Отмена", callback_data="back_home", style="danger")]])
    text = f"{icon('support', '◈')} <b>Поддержка</b>\n\nОпишите вопрос или ситуацию:"
    await render_step(callback, state, "support.jpg", text, kb)


@router.message(SupportForm.reason, F.text)
async def process_support_reason(message: Message, state: FSMContext):
    user_id = message.from_user.id
    _touch_user_activity(user_id, message.from_user.username)
    reason_text = message.text.strip()
    await state.update_data(reason=reason_text)
    data = await state.get_data()
    _record_problem_user(user_id=user_id, kind="support", step_label="Поддержка", query_text=reason_text, data=data)
    await state.set_state(SupportForm.photo)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="▸ Пропустить", callback_data="skip_support_photo", style="primary")],
            [InlineKeyboardButton(text="✕ Отмена", callback_data="back_home", style="danger")],
        ]
    )
    await render_step(message, state, "support.jpg", "Прикрепите фото при необходимости или нажмите «Пропустить».", kb)


async def _finalize_support_ticket(event: Message | CallbackQuery, state: FSMContext, photo_id: str | None = None):
    data = await state.get_data()
    user = event.from_user
    _touch_user_activity(user.id, user.username)
    _record_problem_user(user_id=user.id, kind="support", step_label="Поддержка", query_text=data.get("reason") or "", data=data)
    user_info = f"@{user.username}" if user.username else "без @username"
    await _send_staff_ticket_menu(
        bot=event.bot,
        user_id=user.id,
        kind="support",
        header_title="<b>Обращение в поддержку</b>",
        body_text=f"• Клиент: {user_info} (<code>{user.id}</code>)\n• Вопрос: {data.get('reason')}",
        extra_data=data,
        photo_id=photo_id,
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Меню", callback_data="back_home", style="danger")]])
    await render_step(event, state, "main.jpg", "Запрос отправлен. Менеджер ответит в ближайшее время.", kb)
    await state.clear()


@router.message(SupportForm.photo, F.photo)
async def process_support_photo(message: Message, state: FSMContext):
    await _finalize_support_ticket(message, state, photo_id=message.photo[-1].file_id)


@router.callback_query(SupportForm.photo, F.data == "skip_support_photo")
async def skip_support_photo(callback: CallbackQuery, state: FSMContext):
    await _finalize_support_ticket(callback, state, photo_id=None)


# --- Сборка заказа ---
@router.callback_query(F.data == "start_order")
async def process_start_order(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    uid = callback.from_user.id
    _clear_locked_amount(uid)
    _clear_user_bill(uid)
    CARD_PAYMENTS.pop(uid, None)
    _cancel_abandoned_reminder(uid)
    await _restore_order_draft_if_needed(uid, state)
    await state.update_data(nav_history=["service"])
    await _show_catalog_step(callback, state, record_history=False)


@router.callback_query(OrderForm.service, F.data.startswith("srv_"))
async def process_service(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    parts = callback.data.split("_")
    price = int(parts[-1])
    service_name = " ".join(parts[1:-1]).replace("_", " ")

    uid = callback.from_user.id
    _clear_locked_amount(uid)
    _clear_user_bill(uid)
    _clear_back_after_service_flags(uid)
    _track_user_step(uid, "catalog", callback.from_user.username, service_name=service_name)
    await state.update_data(service_name=service_name, service_price=price, urgency_price=0, total_price=price, nav_history=["service"])
    await _save_order_draft(uid, state)

    if service_name == "Выбить долг":
        _record_problem_user(uid, "debt_return", STEP_LABELS["debt_info"], service_name, {"service_name": service_name, "service_price": price})
        await _show_debt_info_step(callback, state, record_history=True)
    elif service_name == "Особый заказ":
        _record_problem_user(uid, "special_order", STEP_LABELS["special_task"], service_name, {"service_name": service_name, "service_price": price})
        await _show_special_task_step(callback, state, record_history=True)
    else:
        await show_country_selection(callback, state, service_name, price, record_history=True)


@router.message(OrderForm.debt_info, F.text)
async def process_debt_info(message: Message, state: FSMContext):
    _track_user_step(message.from_user.id, "debt_info", message.from_user.username)
    await state.update_data(debt_info=message.text.strip())
    await _save_order_draft(message.from_user.id, state)
    await _show_debt_wallet_step(message, state, record_history=True)


@router.message(OrderForm.debt_wallet, F.text)
async def process_debt_wallet(message: Message, state: FSMContext):
    _track_user_step(message.from_user.id, "debt_wallet", message.from_user.username)
    await state.update_data(debt_wallet=message.text.strip())
    await _save_order_draft(message.from_user.id, state)
    data = await state.get_data()
    await show_country_selection(message, state, data.get("service_name"), data.get("service_price"), record_history=True)


@router.message(OrderForm.special_task, F.text)
async def process_special_task(message: Message, state: FSMContext):
    _track_user_step(message.from_user.id, "special_task", message.from_user.username)
    await state.update_data(special_task=message.text.strip())
    await _save_order_draft(message.from_user.id, state)
    data = await state.get_data()
    await show_country_selection(message, state, data.get("service_name"), data.get("service_price"), record_history=True)


@router.callback_query(OrderForm.country, F.data.startswith("country_"))
async def process_country(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    c_code = callback.data.split("_")[1]
    names = {
        "Russia": "Россия",
        "Belarus": "Беларусь",
        "Ukraine": "Украина",
        "Kazakhstan": "Казахстан",
        "Uzbekistan": "Узбекистан",
        "Kyrgyzstan": "Кыргызстан",
        "Armenia": "Армения",
        "Azerbaijan": "Азербайджан",
        "Moldova": "Молдова",
        "Georgia": "Грузия",
    }
    selected = names.get(c_code, c_code)
    USER_LAST_COUNTRY[callback.from_user.id] = selected
    queue_db(("last_country", callback.from_user.id, selected))
    await state.update_data(country=selected, curr_code="USD", curr_symbol="$")
    await _save_order_draft(callback.from_user.id, state)
    await _show_target_location_step(callback, state, record_history=True)


@router.message(OrderForm.target_location, F.text)
async def process_target_location(message: Message, state: FSMContext):
    _track_user_step(message.from_user.id, "target_location", message.from_user.username)
    await state.update_data(target_location=message.text.strip())
    await _save_order_draft(message.from_user.id, state)
    await _show_target_data_step(message, state, record_history=True)


@router.message(OrderForm.target_data, F.text)
async def process_target_data(message: Message, state: FSMContext):
    _track_user_step(message.from_user.id, "target_data", message.from_user.username)
    existing = await state.get_data()
    await state.update_data(target_data=message.text.strip(), photos=existing.get("photos") or [])
    await _save_order_draft(message.from_user.id, state)
    await _show_photos_step(message, state, record_history=True)


@router.message(OrderForm.photos, F.photo)
async def process_photo(message: Message, state: FSMContext):
    _track_user_step(message.from_user.id, "photos", message.from_user.username)
    data = await state.get_data()
    photos = list(data.get("photos", []))
    if len(photos) >= 3:
        await message.answer("Максимум 3 фото.")
        return
    pid = message.photo[-1].file_id
    if pid not in photos:
        photos.append(pid)
        await state.update_data(photos=photos)
        await _save_order_draft(message.from_user.id, state)
    await _show_photos_step(message, state, record_history=False)


@router.callback_query(OrderForm.photos, F.data == "finish_photos")
async def finish_photos(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    await _show_urgency_step(callback, state, record_history=True)


@router.callback_query(OrderForm.urgency, F.data.startswith("urg_"))
async def process_urgency(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    parts = callback.data.split("_")
    urg_price = int(parts[2])
    urg_map = {"fast": "2–3 часа", "tomorrow": "Завтра", "standard": "2–5 дней"}
    urgency = urg_map.get(parts[1], "2–5 дней")
    data = await state.get_data()
    base_price = float(data.get("service_price") or 0)
    new_total = _normalize_price_value(base_price + urg_price) if base_price > 0 else 0
    await state.update_data(urgency=urgency, urgency_price=urg_price, total_price=new_total)
    if float(new_total or 0) > 0:
        _lock_user_amount(callback.from_user.id, new_total, service_name=data.get("service_name"), country=data.get("country"))
    await _save_order_draft(callback.from_user.id, state)
    await _show_summary_step(callback, state, record_history=True)


@router.callback_query(F.data == "submit_special_order")
async def process_special_order_submit(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    user = callback.from_user
    uid = user.id
    data = await _restore_order_draft_if_needed(uid, state)
    service_name = data.get("service_name") or "Особый заказ"

    _cancel_abandoned_reminder(uid)
    _clear_back_after_service_flags(uid)
    _clear_order_draft(uid)
    _clear_user_bill(uid)
    _clear_locked_amount(uid)
    _track_user_step(uid, "paid", user.username, service_name=service_name)
    _record_problem_user(uid, "special_order", STEP_LABELS["paid"], data.get("special_task") or service_name, data)

    order_idx = len(USER_ORDERS.get(uid) or [])
    user_tag = f"@{user.username}" if user.username else "без @username"
    extra_info = _build_order_details_text(data, data.get("country") or "", service_name, 0)
    target_photos = data.get("photos") or []
    order_kb = _build_paid_order_keyboard(uid, order_index=order_idx, in_work=False)

    for staff_id in get_staff_recipients():
        try:
            if target_photos:
                await callback.bot.send_photo(
                    chat_id=staff_id,
                    photo=target_photos[0],
                    caption=f"<b>Особый заказ</b> · {user_tag} (<code>{uid}</code>){extra_info}",
                    reply_markup=order_kb,
                    parse_mode="HTML",
                )
                for p_id in target_photos[1:]:
                    await callback.bot.send_photo(chat_id=staff_id, photo=p_id, caption=f"Фото · <code>{uid}</code>", parse_mode="HTML")
            else:
                await callback.bot.send_message(
                    chat_id=staff_id,
                    text=f"<b>Особый заказ</b> · {user_tag} (<code>{uid}</code>){extra_info}",
                    reply_markup=order_kb,
                    parse_mode="HTML",
                )
        except Exception:
            pass

    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Меню", callback_data="back_home", style="danger")]])
    await render_step(callback, state, "main.jpg", "Заявка передана менеджеру. Ожидайте расчёт.", kb)
    await state.clear()


@router.callback_query(F.data == "go_to_payment")
async def process_go_to_payment(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    uid = callback.from_user.id
    await _restore_order_draft_if_needed(uid, state)
    await state.set_state(OrderForm.payment)
    await _push_nav_step(state, "payment")
    await _save_order_draft(uid, state)
    _track_user_step(uid, "payment", callback.from_user.username)
    _, country, _, _, total_price, service_name = await get_payment_context(uid, state)

    if service_name.strip().lower() == "особый заказ" and uid not in USER_BILLS and uid not in USER_LOCKED_AMOUNTS:
        await process_special_order_submit(callback, state)
        return

    if float(total_price) > 0:
        _lock_user_amount(uid, total_price, service_name=service_name, country=country)

    remind_at = datetime.datetime.now() + datetime.timedelta(minutes=20)
    queue_db(("abandoned_set", uid, remind_at))
    _schedule_abandoned_reminder(callback.bot, uid, remind_at)

    payment_text = (
        f"<b>К оплате: {_format_num(total_price)}$</b>\n"
        f"Услуга: <b>{service_name}</b>\n\n"
        f"Выберите способ оплаты:"
    )
    await _stage_handler(
        callback,
        state,
        stage_key="method",
        text=payment_text,
        reply_markup=build_payment_keyboard(back_callback="order_back_step"),
        banner_name="payment.jpg",
        service_name=service_name,
    )


# --- Оплата картой ---
@router.callback_query(F.data == "pay_card")
async def process_pay_card(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    user = callback.from_user
    uid = user.id
    data, country, _, _, total_price, service_name = await get_payment_context(uid, state)
    if float(total_price) <= 0:
        total_price = 100
    total_usd = float(total_price)
    _lock_user_amount(uid, total_usd, service_name=service_name, country=country)
    await state.update_data(payment_method="card", country=country)
    await _save_order_draft(uid, state)
    _track_user_step(uid, "payment_method", user.username, service_name=service_name)

    _, local_str, symbol, curr_code = convert_usd_to_local(total_usd, country)
    is_split = is_split_payment_required(service_name, total_usd)
    chunks_usd = split_card_amount_usd(total_usd) if is_split else [total_usd]

    existing = CARD_PAYMENTS.get(uid)
    if not existing or float(existing.get("total_usd") or 0) != total_usd or existing.get("country") != country or existing.get("service_name") != service_name:
        CARD_PAYMENTS[uid] = {
            "total_usd": total_usd,
            "service_name": service_name,
            "country": country,
            "is_split": is_split,
            "chunks_usd": chunks_usd,
            "current_part": 1,
            "part_status": "waiting_requisites",
            "current_requisites": {},
            "paid_parts": [],
        }

    cp = CARD_PAYMENTS[uid]
    active_part = cp.get("current_part", 1)
    first_chunk_usd = chunks_usd[active_part - 1]
    _, first_chunk_local_str, _, _ = convert_usd_to_local(first_chunk_usd, country)

    split_note = ""
    if is_split and len(chunks_usd) > 1:
        parts_list = "\n".join(
            f"  • Часть {i}: <b>{_format_num(c)}$</b> (~<b>{convert_usd_to_local(c, country)[1]} {symbol}</b>)"
            for i, c in enumerate(chunks_usd, 1)
        )
        split_note = f"\n\n<b>Дробление (лимит 900$/часть):</b>\n{parts_list}\nОплата идёт по очереди с части <b>#{active_part}</b>."

    client_text = (
        f"{icon('card', '▸')} <b>Оплата картой ({curr_code})</b>\n\n"
        f"• Сумма: <b>{local_str} {symbol}</b> ({_format_num(total_usd)}$)\n"
        f"• Страна: <b>{country}</b>\n\n"
        f"Запрос реквизитов отправлен. Ожидайте 5–10 минут на этом экране.{split_note}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Способы оплаты", callback_data="go_to_payment", style="primary")]])
    await _stage_handler(callback, state, stage_key="card", text=client_text, reply_markup=kb, banner_name="money.jpg", service_name=service_name)
    _record_problem_user(uid, "card_invoice", STEP_LABELS["payment_method"], f"Карта ({country}, {local_str} {symbol})", data)

    user_tag = f"@{user.username}" if user.username else "без @username"
    curr_info = get_country_currency_info(country)
    if is_split and len(chunks_usd) > 1:
        breakdown = "\n".join(
            f"  • Часть {i}: <b>{_format_num(c)}$</b> → <b>{convert_usd_to_local(c, country)[1]} {symbol}</b>"
            for i, c in enumerate(chunks_usd, 1)
        )
        staff_body = (
            f"• Клиент: {user_tag} (<code>{uid}</code>)\n"
            f"• Страна: <b>{country}</b> · Услуга: <b>{service_name}</b>\n"
            f"• Итого: <b>{_format_num(total_usd)}$</b> ({local_str} {symbol})\n"
            f"<b>Части (лимит 900$):</b>\n{breakdown}\n\n"
            f"<code>Сумма: {first_chunk_local_str} {symbol}\n"
            f"Банк: {curr_info['bank_example']}\n"
            f"Реквизиты: {curr_info['req_example']}</code>"
        )
    else:
        staff_body = (
            f"• Клиент: {user_tag} (<code>{uid}</code>)\n"
            f"• Страна: <b>{country}</b> · Услуга: <b>{service_name}</b>\n"
            f"• Сумма: <b>{_format_num(total_usd)}$</b> ({local_str} {symbol})\n\n"
            f"<code>Сумма: {local_str} {symbol}\n"
            f"Банк: {curr_info['bank_example']}\n"
            f"Реквизиты: {curr_info['req_example']}</code>"
        )

    await _send_staff_ticket_menu(
        bot=callback.bot,
        user_id=uid,
        kind="card_invoice",
        header_title="<b>Запрос реквизитов по карте</b>",
        body_text=staff_body,
        extra_data=data,
        part_num=active_part if is_split else None,
    )


# --- Оплата Telegram Stars ---
@router.callback_query(F.data == "pay_stars")
async def process_pay_stars(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    uid = callback.from_user.id
    await _restore_order_draft_if_needed(uid, state)
    _track_user_step(uid, "payment_method", callback.from_user.username)
    await state.update_data(payment_method="stars")
    await _save_order_draft(uid, state)

    _, country, _, _, total_price, service_name = await get_payment_context(uid, state)
    if float(total_price) <= 0:
        total_price = 100
    total_usd = float(total_price)
    _lock_user_amount(uid, total_usd, service_name=service_name, country=country)

    total_stars = usd_to_stars_for_net_usd(total_usd)
    usd_chunks = split_usd_into_invoices(total_usd)
    invoices_count = len(usd_chunks)
    split_notice = (
        f"\n\nСумма превышает лимит одного счёта — сформировано <b>{invoices_count}</b> счёта. Оплатите их по очереди."
        if invoices_count > 1
        else ""
    )

    text = f"{icon('stars', '★')} <b>Telegram Stars</b>\n\nК оплате: <b>{total_stars} ★</b>{split_notice}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="go_to_payment", style="primary")]])
    await _stage_handler(callback, state, stage_key="stars", text=text, reply_markup=kb, banner_name="money.jpg", service_name=service_name)

    for idx, chunk_usd in enumerate(usd_chunks, 1):
        chunk_stars = usd_to_stars_for_net_usd(chunk_usd)
        suffix = f" ({idx}/{invoices_count})" if invoices_count > 1 else ""
        try:
            await callback.bot.send_invoice(
                chat_id=callback.message.chat.id,
                title=f"{service_name}{suffix}"[:32],
                description=f"Оплата «{service_name}» ({_format_num(chunk_usd)}$)"[:255],
                payload=f"stars_order:{uid}:{idx}:{invoices_count}",
                provider_token="",
                currency="XTR",
                prices=[LabeledPrice(label=f"{_format_num(chunk_usd)}$", amount=chunk_stars)],
            )
        except Exception as e:
            logger.error(f"Ошибка Stars инвойса: {e}")
            await callback.message.answer("Не удалось выставить счёт в Stars.")
            return


@router.pre_checkout_query()
async def process_stars_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    if pre_checkout_query.currency == "XTR":
        await pre_checkout_query.answer(ok=True)


async def _record_paid_order(bot: Bot, state: FSMContext, user, data: dict, country: str, total_price, service_desc: str, status_label: str, extra_line: str = ""):
    uid = user.id
    _cancel_abandoned_reminder(uid)
    _clear_back_after_service_flags(uid)
    _clear_order_draft(uid)
    CARD_PAYMENTS.pop(uid, None)
    PROBLEM_USERS.pop(uid, None)
    _track_user_step(uid, "paid", user.username, service_name=service_desc)

    USER_ORDERS.setdefault(uid, [])
    order_idx = len(USER_ORDERS[uid])
    USER_ORDERS[uid].append({"service_name": service_desc, "total_price": total_price, "status": status_label})
    queue_db(("order_add", uid, service_desc, total_price, status_label))
    _clear_user_bill(uid)
    _clear_locked_amount(uid)

    details = _build_order_details_text(data, country, service_desc, total_price) + extra_line
    user_tag = f"@{user.username}" if user.username else "без @username"
    staff_text = f"<b>{status_label}</b> · {user_tag} (<code>{uid}</code>){details}"
    target_photos = data.get("photos") or []
    order_kb = _build_paid_order_keyboard(uid, order_index=order_idx, in_work=True)

    for staff_id in get_staff_recipients():
        try:
            await bot.send_message(chat_id=staff_id, text=staff_text, reply_markup=order_kb, parse_mode="HTML")
            for p_id in target_photos:
                await bot.send_photo(chat_id=staff_id, photo=p_id, caption=f"Фото цели · <code>{uid}</code>", parse_mode="HTML")
        except Exception:
            pass

    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Меню", callback_data="back_home", style="danger")]])
    if isinstance(state, FSMContext):
        target_event = bot
        try:
            await bot.send_photo(chat_id=uid, photo=BANNER_CACHE["main.jpg"], caption="<b>Оплата подтверждена.</b> Заказ принят в работу.", reply_markup=kb, parse_mode="HTML") if "main.jpg" in BANNER_CACHE else await bot.send_message(chat_id=uid, text="<b>Оплата подтверждена.</b> Заказ принят в работу.", reply_markup=kb, parse_mode="HTML")
        except Exception:
            pass
        await state.clear()


@router.message(F.successful_payment)
async def process_stars_successful_payment(message: Message, state: FSMContext):
    sp = message.successful_payment
    if not sp or sp.currency != "XTR":
        return
    data, country, _, _, total_price, service_desc = await get_payment_context(message.from_user.id, state)
    await _record_paid_order(
        message.bot, state, message.from_user, data, country, total_price, service_desc,
        "Оплачено (Stars)", f"\n• Stars: {sp.total_amount}",
    )


# --- Оплата CryptoBot ---
@router.callback_query(F.data == "pay_cryptobot")
async def process_pay_cryptobot(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    uid = callback.from_user.id
    await _restore_order_draft_if_needed(uid, state)
    _track_user_step(uid, "payment_method", callback.from_user.username)
    await state.update_data(payment_method="cryptobot")
    await _save_order_draft(uid, state)

    _, country, _, _, total_price, service_name = await get_payment_context(uid, state)
    if float(total_price) <= 0:
        total_price = 100
    _lock_user_amount(uid, total_price, service_name=service_name, country=country)

    pay_url, inv_id = await create_cryptobot_invoice(float(total_price), "Оплата услуг")
    if not pay_url:
        await _fast_answer_cb(callback, "CryptoBot недоступен.", show_alert=True)
        return

    await state.update_data(invoice_id=inv_id)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💠 Оплатить в CryptoBot", url=pay_url, style="primary")],
            [InlineKeyboardButton(text="✓ Проверить оплату", callback_data="cryptobot_check_success", style="danger")],
            [InlineKeyboardButton(text="← Назад", callback_data="go_to_payment", style="primary")],
        ]
    )
    text = f"{icon('cryptobot', '💠')} <b>CryptoBot · USDT</b>\n\nК оплате: <b>{_format_num(total_price)} USDT</b>"
    await _stage_handler(callback, state, stage_key="cryptobot", text=text, reply_markup=kb, banner_name="money.jpg", service_name=service_name)


@router.callback_query(F.data == "cryptobot_check_success")
async def process_cryptobot_check(callback: CallbackQuery, state: FSMContext):
    data, country, _, _, total_price, service_desc = await get_payment_context(callback.from_user.id, state)
    if not await check_cryptobot_invoice_status(data.get("invoice_id")):
        await _fast_answer_cb(callback, "Платёж ещё не поступил.", show_alert=True)
        return
    await _fast_answer_cb(callback)
    await _record_paid_order(callback.bot, state, callback.from_user, data, country, total_price, service_desc, "Оплачено (CryptoBot)")


# --- Чек и дробление ---
@router.callback_query(F.data == "ask_for_receipt")
async def ask_for_receipt(callback: CallbackQuery, state: FSMContext):
    await _fast_answer_cb(callback)
    await _restore_order_draft_if_needed(callback.from_user.id, state)
    _track_user_step(callback.from_user.id, "receipt", callback.from_user.username)
    await state.set_state(OrderForm.receipt)
    await _save_order_draft(callback.from_user.id, state)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="go_to_payment", style="primary")]])
    await render_step(callback, state, "check.jpg", f"{icon('check', '✓')} Отправьте фото или файл чека об оплате.", kb)


async def _handle_receipt_submission(message: Message, state: FSMContext, photo_id: str | None = None, document_id: str | None = None):
    user = message.from_user
    uid = user.id
    data, country, _, _, total_price, service_desc = await get_payment_context(uid, state)
    user_tag = f"@{user.username}" if user.username else "без @username"

    cp = CARD_PAYMENTS.get(uid)
    if cp and cp.get("is_split") and len(cp.get("chunks_usd") or []) > 1:
        chunks = cp["chunks_usd"]
        active_part = int(cp.get("current_part") or 1)
        paid_parts = list(cp.get("paid_parts") or [])
        paid_parts.append({"part": active_part, "amount_usd": chunks[active_part - 1], "requisites": cp.get("current_requisites") or {}})
        cp["paid_parts"] = paid_parts

        caption = f"<b>Чек · Часть {active_part}/{len(chunks)}</b> · {user_tag} (<code>{uid}</code>) · <b>{_format_num(chunks[active_part - 1])}$</b>"
        for staff_id in get_staff_recipients():
            try:
                if photo_id:
                    await message.bot.send_photo(chat_id=staff_id, photo=photo_id, caption=caption, parse_mode="HTML")
                elif document_id:
                    await message.bot.send_document(chat_id=staff_id, document=document_id, caption=caption, parse_mode="HTML")
            except Exception:
                pass

        if active_part < len(chunks):
            next_part = active_part + 1
            cp["current_part"] = next_part
            cp["part_status"] = "waiting_requisites"
            next_usd = chunks[next_part - 1]
            _, next_local, symbol, _ = convert_usd_to_local(next_usd, country)
            curr_info = get_country_currency_info(country)
            await state.set_state(OrderForm.payment)
            await message.answer(
                f"Чек по части <b>{active_part}</b> принят. Ожидайте реквизиты для части <b>{next_part}/{len(chunks)}</b> (<b>{_format_num(next_usd)}$</b> / ~<b>{next_local} {symbol}</b>).",
                parse_mode="HTML",
            )
            next_kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"▪ Реквизиты #{next_part}", callback_data=f"card_req_{uid}_{next_part}", style="danger")]])
            for staff_id in get_staff_recipients():
                try:
                    await message.bot.send_message(
                        chat_id=staff_id,
                        text=(
                            f"<b>Следующая часть {next_part}/{len(chunks)}</b> · {user_tag} (<code>{uid}</code>)\n"
                            f"Сумма: <b>{_format_num(next_usd)}$</b> → <b>{next_local} {symbol}</b>\n\n"
                            f"<code>Сумма: {next_local} {symbol}\nБанк: {curr_info['bank_example']}\nРеквизиты: {curr_info['req_example']}</code>"
                        ),
                        reply_markup=next_kb,
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
            return

    pay_label = "Карта" if data.get("payment_method") == "card" else "Оплата"
    await _record_paid_order(message.bot, state, user, data, country, total_price, service_desc, f"В работе ({pay_label})")


@router.message(OrderForm.receipt, F.photo)
async def process_receipt_photo(message: Message, state: FSMContext):
    await _handle_receipt_submission(message, state, photo_id=message.photo[-1].file_id)


@router.message(OrderForm.receipt, F.document)
async def process_receipt_document(message: Message, state: FSMContext):
    await _handle_receipt_submission(message, state, document_id=message.document.file_id)


# --- Fallback хендлеры ---
FALLBACK_MESSAGES = {
    OrderForm.debt_info.state: "Введите информацию о долге текстом.",
    OrderForm.debt_wallet.state: "Введите кошелёк USDT или TON текстом.",
    OrderForm.special_task.state: "Опишите задачу текстом.",
    OrderForm.target_location.state: "Укажите локацию цели текстом.",
    OrderForm.target_data.state: "Укажите данные цели текстом.",
    OrderForm.photos.state: "Отправьте фото или нажмите кнопку.",
    OrderForm.receipt.state: "Отправьте фото или файл чека.",
    SupportForm.reason.state: "Опишите вопрос текстом.",
    SupportForm.photo.state: "Отправьте фото или нажмите «Пропустить».",
}


@router.message()
async def fallback_router(message: Message, state: FSMContext):
    current = await state.get_state()
    if current in FALLBACK_MESSAGES:
        await message.reply(FALLBACK_MESSAGES[current])


# --- Веб-сервер и запуск ---
async def handle_ping(request):
    return web.Response(text="OK")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()


async def main():
    global BOT_INSTANCE, HTTP_SESSION
    await init_db()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    BOT_INSTANCE = bot
    HTTP_SESSION = ClientSession(
        connector=TCPConnector(limit=64, limit_per_host=20, ttl_dns_cache=300),
        timeout=ClientTimeout(total=2.5, connect=1.0),
    )
    dp = Dispatcher()
    dp.include_router(router)

    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="Меню"),
            BotCommand(command="order", description="Новый заказ"),
            BotCommand(command="my_orders", description="Заказы"),
            BotCommand(command="reputation", description="Гарантия"),
        ])
    except Exception as e:
        logger.warning(f"Не удалось задать команды: {e}")

    await restore_abandoned_reminders(bot)
    asyncio.create_task(warmup_banners(bot))
    asyncio.create_task(start_web_server())
    asyncio.create_task(scheduled_broadcast(bot))
    await bot.delete_webhook(drop_pending_updates=True)

    try:
        while True:
            try:
                await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
            except Exception as e:
                logger.error(f"Ошибка поллинга: {e}")
                await asyncio.sleep(1)
    finally:
        if HTTP_SESSION and not HTTP_SESSION.closed:
            await HTTP_SESSION.close()


if __name__ == "__main__":
    asyncio.run(main())
