import os
import json
import hmac
import hashlib
import sqlite3
import time

from pathlib import Path
from urllib.parse import parse_qsl

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

HTML_FILE = BASE_DIR / "web" / "index.html"

MAIN_DB = Path(
    os.getenv("DB_PATH", str(BASE_DIR / "niro_self.sqlite3"))
)
DATA_DIR = Path(
    os.getenv("NIRO_DATA_DIR", str(BASE_DIR / "data"))
)
AGENCY_DB = Path(
    os.getenv("AGENCY_DB", str(BASE_DIR / "niro_agencies.sqlite3"))
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
AGENT_SECRET = os.getenv("NIRO_AGENT_SECRET", "")

app = FastAPI(title="NIRO SELF")


# ---------------- DATABASE HELPERS ----------------

def open_db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=30)
    con.row_factory = sqlite3.Row
    return con


def get_user_db(tenant_id=""):
    if not tenant_id:
        return MAIN_DB

    try:
        bot_id = int(tenant_id)
    except (TypeError, ValueError):
        raise HTTPException(400, "شناسه نماینده نامعتبر است")

    if bot_id <= 0:
        raise HTTPException(400, "شناسه نماینده نامعتبر است")

    return DATA_DIR / "representatives" / f"{bot_id}.sqlite3"


def init_user_db(path):
    with open_db(path) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS web_settings (
                user_id INTEGER PRIMARY KEY,
                settings TEXT NOT NULL DEFAULT '{}'
            )
        """)


def init_main_db():
    init_user_db(MAIN_DB)

    with open_db(MAIN_DB) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS agent_status (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                authorized INTEGER NOT NULL DEFAULT 0,
                device TEXT NOT NULL DEFAULT 'Termux',
                last_seen TEXT,
                detail TEXT NOT NULL DEFAULT ''
            )
        """)


init_main_db()


# ---------------- TELEGRAM INIT DATA ----------------

def verify_telegram_data(init_data, bot_token):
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

        calculated_hash = hmac.new(
            secret_key,
            check_string.encode(),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(calculated_hash, received_hash):
            return None

        user_raw = data.get("user")
        if not user_raw:
            return None

        user = json.loads(user_raw)

        if not isinstance(user, dict) or not user.get("id"):
            return None

        return user

    except Exception:
        return None


def tenant_token_and_owner(tenant_id):
    try:
        bot_id = int(tenant_id)
    except (TypeError, ValueError):
        raise HTTPException(400, "شناسه نماینده نامعتبر است")

    if not AGENCY_DB.exists():
        raise HTTPException(403, "سامانه نمایندگی در دسترس نیست")

    try:
        with open_db(AGENCY_DB) as con:
            row = con.execute("""
                SELECT owner_id, token_encrypted, status
                FROM representatives
                WHERE bot_id=?
            """, (bot_id,)).fetchone()
    except sqlite3.Error:
        raise HTTPException(503, "پایگاه داده نمایندگی آماده نیست")

    if not row:
        raise HTTPException(404, "ربات نماینده ثبت نشده است")

    if row["status"] != "active":
        raise HTTPException(403, "این ربات نماینده فعال نیست")

    try:
        from agency import decrypt_token
        token = decrypt_token(row["token_encrypted"])
    except Exception:
        raise HTTPException(503, "امکان بازکردن امن توکن نماینده وجود ندارد")

    return token, int(row["owner_id"])


def authenticated_user(init_data, tenant_id=""):
    if tenant_id:
        token, expected_owner = tenant_token_and_owner(tenant_id)
        user = verify_telegram_data(init_data, token)

        if not user:
            raise HTTPException(401, "احراز هویت ربات نماینده نامعتبر است")

        if int(user["id"]) != expected_owner:
            raise HTTPException(403, "این پنل متعلق به حساب شما نیست")

        return user

    user = verify_telegram_data(init_data, BOT_TOKEN)

    if not user:
        raise HTTPException(401, "تأیید هویت تلگرام نامعتبر است")

    return user


def read_authorization(authorization):
    return authorization.removeprefix("tma ").strip()


# ---------------- MAIN ROUTES ----------------

@app.get("/")
async def home():
    if not HTML_FILE.exists():
        raise HTTPException(404, "index.html not found")
    return FileResponse(HTML_FILE)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "NIRO SELF",
        "agency_api": True
    }


@app.get("/api/me")
async def me(
    authorization: str = Header(default=""),
    tenant_id: str = Query(default="")
):
    user = authenticated_user(
        read_authorization(authorization),
        tenant_id
    )

    return {
        "ok": True,
        "user": {
            "id": user["id"],
            "first_name": user.get("first_name", ""),
            "username": user.get("username", "")
        },
        "tenant_id": tenant_id or None
    }


# ---------------- SETTINGS API ----------------

class SettingsInput(BaseModel):
    settings: dict


@app.get("/api/settings")
async def get_settings(
    authorization: str = Header(default=""),
    tenant_id: str = Query(default="")
):
    user = authenticated_user(
        read_authorization(authorization),
        tenant_id
    )

    path = get_user_db(tenant_id)
    init_user_db(path)

    with open_db(path) as con:
        row = con.execute(
            "SELECT settings FROM web_settings WHERE user_id=?",
            (int(user["id"]),)
        ).fetchone()

    settings = json.loads(row["settings"]) if row else {}

    return {"ok": True, "settings": settings}


@app.post("/api/settings")
async def save_settings(
    payload: SettingsInput,
    authorization: str = Header(default=""),
    tenant_id: str = Query(default="")
):
    user = authenticated_user(
        read_authorization(authorization),
        tenant_id
    )

    allowed = {
        "bio_clock",
        "surname_clock",
        "auto_reply",
        "reply_text",
        "media_save",
        "clock_style"
    }

    settings = {
        key: value
        for key, value in payload.settings.items()
        if key in allowed
    }

    path = get_user_db(tenant_id)
    init_user_db(path)

    with open_db(path) as con:
        con.execute("""
            INSERT INTO web_settings(user_id, settings)
            VALUES (?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET settings=excluded.settings
        """, (
            int(user["id"]),
            json.dumps(settings, ensure_ascii=False)
        ))

    return {"ok": True, "message": "تنظیمات ذخیره شد"}


# ---------------- NIRO PHONE AGENT ----------------

with open_db(MAIN_DB) as con:
    con.execute("""
        CREATE TABLE IF NOT EXISTS agent_status (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            authorized INTEGER NOT NULL DEFAULT 0,
            device TEXT NOT NULL DEFAULT 'Termux',
            last_seen TEXT,
            detail TEXT NOT NULL DEFAULT ''
        )
    """)


class AgentHeartbeat(BaseModel):
    authorized: bool
    device: str = "Termux"
    detail: str = ""


def verify_agent_secret(secret):
    if not AGENT_SECRET or not hmac.compare_digest(
        secret, AGENT_SECRET
    ):
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.post("/api/agent/heartbeat")
async def agent_heartbeat(
    payload: AgentHeartbeat,
    x_agent_secret: str = Header(
        default="",
        alias="X-NIRO-AGENT-SECRET"
    )
):
    verify_agent_secret(x_agent_secret)

    from datetime import datetime, timezone
    now_utc = datetime.now(timezone.utc).isoformat()

    with open_db(MAIN_DB) as con:
        con.execute("""
            INSERT INTO agent_status
                (id, authorized, device, last_seen, detail)
            VALUES (1, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                authorized=excluded.authorized,
                device=excluded.device,
                last_seen=excluded.last_seen,
                detail=excluded.detail
        """, (
            int(payload.authorized),
            payload.device[:40],
            now_utc,
            payload.detail[:200]
        ))

    return {"ok": True}


@app.get("/api/agent/status")
async def agent_status(
    x_agent_secret: str = Header(
        default="",
        alias="X-NIRO-AGENT-SECRET"
    )
):
    verify_agent_secret(x_agent_secret)

    with open_db(MAIN_DB) as con:
        row = con.execute("""
            SELECT authorized, device, last_seen, detail
            FROM agent_status WHERE id=1
        """).fetchone()

    if not row or not row["last_seen"]:
        return {
            "online": False,
            "authorized": False,
            "last_seen": None
        }

    from datetime import datetime, timezone, timedelta

    seen = datetime.fromisoformat(row["last_seen"])
    online = datetime.now(timezone.utc) - seen < timedelta(seconds=120)

    return {
        "online": online,
        "authorized": bool(row["authorized"]) if online else False,
        "device": row["device"],
        "last_seen": row["last_seen"],
        "detail": row["detail"] if online else "Agent heartbeat expired"
    }


# ---------------- AGENCY ROUTER ----------------

from agency import router as agency_router
app.include_router(agency_router)
