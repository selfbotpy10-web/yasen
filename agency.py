import os
import json
import hmac
import hashlib
import sqlite3
import time
import urllib.request
import urllib.error

from pathlib import Path
from urllib.parse import parse_qsl
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parent

AGENCY_DB = Path(
    os.getenv("AGENCY_DB", str(BASE_DIR / "niro_agencies.sqlite3"))
)

MAIN_BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)
ENCRYPTION_KEY = os.getenv("NIRO_TOKEN_ENCRYPTION_KEY", "").strip()

router = APIRouter(prefix="/api/agency", tags=["Agency"])


# ---------------- DATABASE ----------------

def connect():
    AGENCY_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(AGENCY_DB), timeout=30)
    con.row_factory = sqlite3.Row
    return con


def init_agency_db():
    with connect() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS representatives (
                bot_id INTEGER PRIMARY KEY,
                owner_id INTEGER NOT NULL,
                bot_username TEXT NOT NULL DEFAULT '',
                bot_name TEXT NOT NULL DEFAULT '',
                token_encrypted TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS agency_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bot_id INTEGER,
                owner_id INTEGER,
                event TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS agency_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)

        defaults = {
            "activation_enabled": "0",
            "activation_price_diamonds": "0",
            "currency": "تومان"
        }

        for key, value in defaults.items():
            con.execute("""
                INSERT OR IGNORE INTO agency_settings(key, value)
                VALUES (?, ?)
            """, (key, value))


init_agency_db()


# ---------------- TOKEN ENCRYPTION ----------------

def cipher():
    if not ENCRYPTION_KEY:
        raise HTTPException(
            status_code=503,
            detail="NIRO_TOKEN_ENCRYPTION_KEY تنظیم نشده است"
        )

    try:
        return Fernet(ENCRYPTION_KEY.encode())
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="کلید رمزگذاری معتبر نیست"
        )


def encrypt_token(token):
    return cipher().encrypt(token.encode()).decode()


def decrypt_token(encrypted):
    try:
        return cipher().decrypt(encrypted.encode()).decode()
    except InvalidToken:
        raise RuntimeError("Agency token decryption failed")


# ---------------- TELEGRAM AUTH ----------------

def verify_init_data(init_data, bot_token):
    if not init_data or not bot_token:
        return None

    try:
        data = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = data.pop("hash", None)

        if not received_hash:
            return None

        auth_date = int(data.get("auth_date", "0"))
        now = int(time.time())

        if auth_date <= 0 or now - auth_date > 86400 or auth_date > now + 60:
            return None

        check_string = "\n".join(
            f"{key}={value}"
            for key, value in sorted(data.items())
        )

        secret_key = hmac.new(
            b"WebAppData",
            bot_token.encode(),
            hashlib.sha256
        ).digest()

        calculated = hmac.new(
            secret_key,
            check_string.encode(),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(calculated, received_hash):
            return None

        user_data = data.get("user")
        if not user_data:
            return None

        user = json.loads(user_data)
        if not isinstance(user, dict) or not user.get("id"):
            return None

        return user

    except Exception:
        return None


def main_user(authorization):
    init_data = authorization.removeprefix("tma ").strip()
    user = verify_init_data(init_data, MAIN_BOT_TOKEN)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="احراز هویت تلگرام نامعتبر است"
        )

    return user


def require_owner(authorization):
    user = main_user(authorization)

    if not OWNER_ID or int(user["id"]) != OWNER_ID:
        raise HTTPException(
            status_code=403,
            detail="فقط مالک اصلی اجازه دسترسی دارد"
        )

    return user


# ---------------- BOT TOKEN VALIDATION ----------------

def validate_bot_token(token):
    if not token or len(token) > 200:
        raise HTTPException(400, "توکن واردشده معتبر نیست")

    url = "https://api.telegram.org/bot" + token + "/getMe"
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "NIRO-SELF-Agency/1.0"}
    )

    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.loads(response.read().decode("utf-8"))

    except Exception:
        raise HTTPException(
            status_code=400,
            detail="ارتباط با تلگرام یا اعتبارسنجی توکن ناموفق بود"
        )

    if not result.get("ok") or not result.get("result", {}).get("is_bot"):
        raise HTTPException(
            status_code=400,
            detail="این توکن متعلق به یک ربات معتبر نیست"
        )

    return result["result"]


# ---------------- INPUT MODELS ----------------

class RegisterInput(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class AdminActionInput(BaseModel):
    bot_id: int
    action: str = Field(pattern="^(approve|suspend|stop|reject|activate)$")


class AgencySettingsInput(BaseModel):
    activation_enabled: bool
    activation_price_diamonds: int = Field(ge=0, le=100000000)
    currency: str = Field(default="تومان", min_length=1, max_length=20)


# ---------------- REPRESENTATIVE REGISTER ----------------

@router.post("/register")
async def register_representative(
    payload: RegisterInput,
    authorization: str = Header(default="")
):
    user = main_user(authorization)
    owner_id = int(user["id"])
    token = payload.token.strip()

    if not ENCRYPTION_KEY:
        raise HTTPException(
            status_code=503,
            detail="سامانه رمزگذاری هنوز پیکربندی نشده است"
        )

    bot = validate_bot_token(token)

    if MAIN_BOT_TOKEN:
        main_bot = validate_bot_token(MAIN_BOT_TOKEN)
        if int(bot["id"]) == int(main_bot["id"]):
            raise HTTPException(
                status_code=400,
                detail="ربات اصلی را نمی‌توان به‌عنوان ربات نماینده ثبت کرد"
            )

    encrypted = encrypt_token(token)
    now = int(time.time())

    try:
        with connect() as con:
            con.execute("""
                INSERT INTO representatives (
                    bot_id, owner_id, bot_username, bot_name,
                    token_encrypted, status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)
            """, (
                int(bot["id"]),
                owner_id,
                bot.get("username", ""),
                bot.get("first_name", ""),
                encrypted,
                now,
                now
            ))

            con.execute("""
                INSERT INTO agency_events(bot_id, owner_id, event, created_at)
                VALUES (?, ?, 'registered', ?)
            """, (int(bot["id"]), owner_id, now))

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="این ربات قبلاً در سامانه ثبت شده است"
        )

    return {
        "ok": True,
        "status": "pending",
        "bot": {
            "id": int(bot["id"]),
            "username": bot.get("username", ""),
            "name": bot.get("first_name", "")
        },
        "message": "درخواست نمایندگی ثبت شد و منتظر تأیید مالک است"
    }


# ---------------- REPRESENTATIVE STATUS ----------------

@router.get("/mine")
async def my_representatives(
    authorization: str = Header(default="")
):
    user = main_user(authorization)

    with connect() as con:
        rows = con.execute("""
            SELECT bot_id, bot_username, bot_name, status,
                   created_at, updated_at
            FROM representatives
            WHERE owner_id=?
            ORDER BY created_at DESC
        """, (int(user["id"]),)).fetchall()

    return {
        "ok": True,
        "items": [dict(row) for row in rows]
    }


# ---------------- OWNER: LIST ----------------

@router.get("/admin/list")
async def admin_list(
    authorization: str = Header(default="")
):
    require_owner(authorization)

    with connect() as con:
        rows = con.execute("""
            SELECT bot_id, owner_id, bot_username, bot_name,
                   status, created_at, updated_at
            FROM representatives
            ORDER BY created_at DESC
        """).fetchall()

    return {
        "ok": True,
        "items": [dict(row) for row in rows]
    }


# ---------------- OWNER: ACTION ----------------

@router.post("/admin/action")
async def admin_action(
    payload: AdminActionInput,
    authorization: str = Header(default="")
):
    require_owner(authorization)

    status_map = {
        "approve": "active",
        "activate": "active",
        "suspend": "suspended",
        "stop": "stopped",
        "reject": "rejected"
    }

    new_status = status_map[payload.action]
    now = int(time.time())

    with connect() as con:
        row = con.execute("""
            SELECT bot_id, owner_id
            FROM representatives
            WHERE bot_id=?
        """, (payload.bot_id,)).fetchone()

        if not row:
            raise HTTPException(404, "نماینده پیدا نشد")

        con.execute("""
            UPDATE representatives
            SET status=?, updated_at=?
            WHERE bot_id=?
        """, (new_status, now, payload.bot_id))

        con.execute("""
            INSERT INTO agency_events(bot_id, owner_id, event, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            payload.bot_id,
            row["owner_id"],
            new_status,
            now
        ))

    return {
        "ok": True,
        "bot_id": payload.bot_id,
        "status": new_status
    }


# ---------------- OWNER: PRICE SETTINGS ----------------

@router.get("/admin/settings")
async def get_agency_settings(
    authorization: str = Header(default="")
):
    require_owner(authorization)

    with connect() as con:
        rows = con.execute(
            "SELECT key, value FROM agency_settings"
        ).fetchall()

    values = {row["key"]: row["value"] for row in rows}

    return {
        "ok": True,
        "activation_enabled": values.get("activation_enabled") == "1",
        "activation_price_diamonds": int(
            values.get("activation_price_diamonds", "0")
        ),
        "currency": values.get("currency", "تومان")
    }


@router.post("/admin/settings")
async def save_agency_settings(
    payload: AgencySettingsInput,
    authorization: str = Header(default="")
):
    require_owner(authorization)

    values = {
        "activation_enabled": "1" if payload.activation_enabled else "0",
        "activation_price_diamonds": str(payload.activation_price_diamonds),
        "currency": payload.currency
    }

    with connect() as con:
        for key, value in values.items():
            con.execute("""
                INSERT INTO agency_settings(key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """, (key, value))

    return {
        "ok": True,
        "message": "تنظیمات قیمت ذخیره شد",
        "payment_enabled": False,
        "note": "تنظیم قیمت فعلاً فقط ذخیره می‌شود؛ کسر الماس و پرداخت خودکار هنوز فعال نیست."
    }
