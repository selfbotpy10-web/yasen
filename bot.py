# -*- coding: utf-8 -*-
"""
NIRO SELF  |  single-file, Railway-ready
  * ربات سازنده (Bot API خام => دکمه‌های رنگی) + سلف‌های درون‌پروسه‌ای (pyrogram)
  * سشن‌ها با AES-256-GCM + scrypt رمزنگاری می‌شوند
  * الماس: موجودی، شرط‌بندی و انتقال در گروه
  * جوین اجباری چندکاناله با مدیریت از پنل ادمین
ENV لازم:  BOT_TOKEN  API_ID  API_HASH
ENV اختیاری: OWNERS  CHANNEL  SUPPORT  DATA_DIR  ENC_KEY  REPORT_CHAT  FONT_PATH
"""
import os, sys, json, time, html, copy, asyncio, logging, random, re, secrets, signal, subprocess, hmac, hashlib, urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiohttp
from PIL import Image, ImageDraw, ImageFont
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from pyrogram import Client, filters, errors
from pyrogram.enums import ChatAction, ChatMemberStatus, ChatType, ParseMode
from pyrogram.handlers import MessageHandler
from pyrogram.raw import functions as rf


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("pyrogram").setLevel(logging.WARNING)
log = logging.getLogger("niro_self")

# ============================ Config ============================
def env(k, d=""):
    return os.environ.get(k, d).strip()

BOT_TOKEN = env("BOT_TOKEN")
REP_CHILD_MODE = env("NIRO_REP_CHILD", "0") == "1"
REP_PRICE = 500000
API_ID = int(env("API_ID") or 0)
API_HASH = env("API_HASH")
ENV_OWNERS = {int(x) for x in re.findall(r"\d+", env("OWNERS"))}
CHANNEL = env("CHANNEL", "Music_sohail_bot1").lstrip("@")
SUPPORT = env("SUPPORT", "KHAN_Sohail_580").lstrip("@")
GAME_GROUP_LINK = env("GAME_GROUP_LINK")
DATA = Path(env("DATA_DIR", "data"))
TZ = timezone(timedelta(hours=3, minutes=30))
if __name__ == "__main__" and not (BOT_TOKEN and API_ID and API_HASH):
    sys.exit("❌ متغیرهای BOT_TOKEN و API_ID و API_HASH باید در Railway (Variables) تنظیم شوند.")
(DATA / "sessions").mkdir(parents=True, exist_ok=True)

def now():
    return int(time.time())

def h(s):
    return html.escape(str(s), quote=False)

# ============================ Storage ===========================
class JStore:
    _all = []

    def __init__(self, name, default):
        self.path = DATA / name
        self.data = default
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text("utf-8"))
            except Exception:
                self.path.rename(self.path.with_suffix(f".bad{now()}"))
        self.dirty = False
        JStore._all.append(self)

    def mark(self):
        self.dirty = True

    def flush(self):
        if not self.dirty:
            return
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False), "utf-8")
        os.replace(tmp, self.path)
        self.dirty = False

async def flusher():
    while True:
        await asyncio.sleep(3)
        for s in JStore._all:
            try:
                s.flush()
            except Exception as e:
                log.error("flush failed: %s", e)

PANEL_DEFAULT = {
    "profile":   {"t": "👤 پروفایل / ساعت", "s": "primary", "on": True},
    "fmt":       {"t": "✍️ فرمت متن", "s": "primary", "on": True},
    "lists":     {"t": "❤️ دوست / دشمن / سکوت", "s": "primary", "on": True},
    "group":     {"t": "👥 گروه", "s": "primary", "on": True},
    "secretary": {"t": "🤫 منشی و AFK", "s": "success", "on": True},
    "react":     {"t": "🔔 ری‌اکشن خودکار", "s": "success", "on": True},
    "reply":     {"t": "💬 پاسخ خودکار", "s": "primary", "on": True},
    "tools":     {"t": "🛠 ابزار", "s": "primary", "on": True},
    "action":    {"t": "⌨️ اکشن", "s": "success", "on": True},
    "system":    {"t": "📊 سیستم و اطلاعات", "s": "success", "on": True},
    "fun":       {"t": "🎲 سرگرمی", "s": "primary", "on": True},
    "health":    {"t": "🛡 سلامت اکانت", "s": "primary", "on": True},
    "security":  {"t": "🛡 امنیت پیشرفته", "s": "success", "on": True},
    "spam":      {"t": "📨 اسپم متن", "s": "success", "on": True},
}
DEFAULT_ENEMY = [
    "فعلاً وقتم برای این بحث نیست 😌",
    "حرفات رو شنیدم، ولی نظرم عوض نشد.",
    "با آرامش جواب می‌دم: نه 🌿",
    "اگه حرف حسابی داری بگو، وگرنه شب خوش 🌙",
    "ممنون که وقت گذاشتی؛ من سرگرم کارهای مهم‌ترم.",
    "هر کی هرچی گفت، من همچنان آرومم 🍃",
    "با ادب باش تا با ادب جواب بگیری.",
    "این‌جا خبری از دعوا نیست؛ یه چایی بخور 🍵",
    "پیامت ثبت شد و رفت تو صف انتظار 📨",
    "بذار این گفتگو رو یه وقت دیگه که حوصله دارم ادامه بدیم.",
]
BAD_TOKENS = {"کیر", "کس", "کون", "ننه", "جنده", "کیری", "کونی", "گا", "fuck", "shit", "bitch"}
BAD_SUBSTR = ["کصکش", "کسکش", "مادرجنده", "حرومزاده", "گاییدم", "کیرم", "کونی", "پدرسگ", "fuck"]

CFG_DEFAULT = {
    "bot_on": True, "force_join": True, "channel": CHANNEL, "force_chans": [CHANNEL],
    "cost": 30, "days": 30, "ref_reward": 5, "daily": 1,
    "start_bal": 300, "bet_fee": 5,
    "support": SUPPORT,
    "buy_text": "💎 برای خرید الماس مبلغ را واریز کنید و رسید را با دکمه زیر ارسال کنید.",
    "help_text": "📖 بعد از فعالسازی، در Saved Messages کلمهٔ <b>پنل</b> را بفرستید تا پنل دکمه‌ای باز شود.",
    "menu_photo": "", "panel_photo": "",
    "panel_title": "✨ پنل سلف",
    "panel_description": "به پنل مدیریت سلف NIRO خوش آمدید 🌟",
    "panel": copy.deepcopy(PANEL_DEFAULT), "panel_order": list(PANEL_DEFAULT), "custom_buttons": [],
    "button_manager": {}, "button_catalog": {},
    "links": [], "admins": [], "owners": [], "bad_words": [], "enemy_texts": [],
}
cfg_store = JStore("config.json", {})
CFG = cfg_store.data
for _k, _v in CFG_DEFAULT.items():
    CFG.setdefault(_k, copy.deepcopy(_v))
for _k, _v in PANEL_DEFAULT.items():
    CFG["panel"].setdefault(_k, copy.deepcopy(_v))
    if _k not in CFG["panel_order"]:
        CFG["panel_order"].append(_k)
if REP_CHILD_MODE:
    CFG["force_join"] = bool(env("REP_FORCE_JOIN", "1") == "1" and CHANNEL)
    CFG["force_chans"] = [CHANNEL] if CHANNEL else []
    cfg_store.mark()
users_store = JStore("users.json", {})
USERS = users_store.data
selfs_store = JStore("selfs.json", {})

# CHALLENGE_PATCH_V2
challenge_store = JStore("referral_challenges.json", {
    "active": None, "items": {}
})
CHALLENGES = challenge_store.data
CHALLENGES.setdefault("active", None)
CHALLENGES.setdefault("items", {})
CH_DRAFT = {}

def challenge_save():
    challenge_store.mark()

def challenge_bot_link(payload):
    username = BOT.get("username", "")
    return f"https://t.me/{username}?start={payload}" if username else ""

def challenge_page():
    cid = CHALLENGES.get("active")
    c = CHALLENGES.get("items", {}).get(str(cid)) if cid else None
    if c:
        t = (
            "🏆 <b>مدیریت چالش رفرال</b>\n\n"
            f"وضعیت: {'🟢 فعال' if c.get('active') else '🔴 متوقف'}\n"
            f"هدف: <b>{c.get('target', 0)}</b> رفرال\n"
            f"جایزه: <b>{c.get('reward', 0)}</b> الماس\n"
            f"شرکت‌کنندگان: <b>{len(c.get('participants', {}))}</b>\n"
            f"رفرال‌های ثبت‌شده: <b>{len(c.get('claimed_users', {}))}</b>"
        )
        rows = []
        if c.get("active"):
            rows.append([B("⛔ توقف چالش", "a:chstop", "danger")])
        rows.append([B("🔄 تازه‌سازی", "a:ch", "primary"), *BACK])
        return t, IK(*rows)
    return (
        "🏆 <b>چالش رفرال</b>\n\nچالش فعالی وجود ندارد.",
        IK([B("➕ ساخت چالش جدید", "a:chn", "success")], BACK)
    )

def challenge_join(uid, cid):
    cid = str(cid)
    c = CHALLENGES.get("items", {}).get(cid)
    if not c or not c.get("active") or CHALLENGES.get("active") != cid:
        return None
    participants = c.setdefault("participants", {})
    key = str(uid)
    if key not in participants:
        participants[key] = {"refs": 0, "paid": False, "joined": now()}
        challenge_save()
    return challenge_bot_link(f"chr_{cid}_{uid}"), c

def challenge_record_referral(new_uid, cid, ref_uid):
    cid, new_uid, ref_uid = str(cid), str(new_uid), str(ref_uid)
    c = CHALLENGES.get("items", {}).get(cid)
    if not c or not c.get("active") or CHALLENGES.get("active") != cid:
        return False
    if new_uid == ref_uid:
        return False
    claimed = c.setdefault("claimed_users", {})
    if new_uid in claimed:
        return False
    participant = c.setdefault("participants", {}).get(ref_uid)
    if not participant or ref_uid not in USERS or new_uid not in USERS:
        return False

    claimed[new_uid] = ref_uid
    participant["refs"] = int(participant.get("refs", 0)) + 1
    target = max(1, int(c.get("target", 1)))
    reward = max(0, int(c.get("reward", 0)))

    if participant["refs"] >= target and not participant.get("paid"):
        participant["paid"] = True
        USERS[ref_uid]["d"] = int(USERS[ref_uid].get("d", 0)) + reward
        users_store.mark()
        c.setdefault("winners", []).append(ref_uid)

    challenge_save()
    return True

async def challenge_publish(admin_uid, message, target, reward):
    if CHALLENGES.get("active"):
        return "⛔ ابتدا چالش فعال را متوقف کنید."

    cid = secrets.token_hex(4)
    c = {
        "id": cid, "active": True,
        "target": int(target), "reward": int(reward),
        "created": now(), "admin": int(admin_uid),
        "participants": {}, "claimed_users": {}, "winners": [],
        "sent": 0, "failed": 0
    }
    CHALLENGES["items"][cid] = c
    CHALLENGES["active"] = cid
    challenge_save()

    kb = IK([B("🏆 پیوستن به چالش", url=challenge_bot_link(f"chj_{cid}"))])
    sent = failed = 0
    for user_id in list(USERS):
        try:
            await bot.call(
                "copyMessage",
                chat_id=int(user_id),
                from_chat_id=int(admin_uid),
                message_id=int(message["message_id"]),
                reply_markup=kb
            )
            sent += 1
        except Exception as e:
            failed += 1
            log.info("challenge broadcast failed for %s: %s", user_id, e)
        await asyncio.sleep(0.04)

    c["sent"], c["failed"] = sent, failed
    challenge_save()
    return (
        "✅ <b>چالش ساخته شد.</b>\n"
        f"هدف: <b>{target}</b> رفرال\n"
        f"جایزه: <b>{reward}</b> الماس\n"
        f"ارسال موفق: <b>{sent}</b>\n"
        f"ناموفق: <b>{failed}</b>"
    )
SELFS = selfs_store.data

def is_owner(u):
    return u in ENV_OWNERS or u in CFG["owners"]

def is_admin(u):
    return is_owner(u) or u in CFG["admins"]

def has_bad_word(text):
    low = text.lower()
    toks = set(re.findall(r"[\w\u0600-\u06FF]+", low))
    if toks & BAD_TOKENS:
        return True
    return any(w in low for w in BAD_SUBSTR + [w.lower() for w in CFG["bad_words"]])

# ============================ Vault (AES-256-GCM) ===============
class Vault:
    MAGIC = b"HS1"

    def __init__(self):
        salt_p, key_p = DATA / ".salt", DATA / ".enc_key"
        if not salt_p.exists():
            salt_p.write_bytes(os.urandom(16))
        self.salt = salt_p.read_bytes()
        secret = env("ENC_KEY")
        self.from_env = bool(secret)
        if not secret:
            if not key_p.exists():
                key_p.write_text(secrets.token_urlsafe(48))
                os.chmod(key_p, 0o600)
            secret = key_p.read_text().strip()
        key = Scrypt(salt=self.salt, length=32, n=2 ** 15, r=8, p=1).derive(secret.encode())
        self.aes = AESGCM(key)

    def _p(self, uid):
        return DATA / "sessions" / f"{uid}.bin"

    def exists(self, uid):
        return self._p(uid).exists()

    def put(self, uid, obj):
        nonce = os.urandom(12)
        ct = self.aes.encrypt(nonce, json.dumps(obj).encode(), str(uid).encode())
        p = self._p(uid)
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(self.MAGIC + nonce + ct)
        os.chmod(tmp, 0o600)
        os.replace(tmp, p)

    def get(self, uid):
        raw = self._p(uid).read_bytes()
        if raw[:3] != self.MAGIC:
            raise ValueError("bad vault blob")
        return json.loads(self.aes.decrypt(raw[3:15], raw[15:], str(uid).encode()))

    def delete(self, uid):
        p = self._p(uid)
        if p.exists():
            size = p.stat().st_size
            p.write_bytes(os.urandom(size))   # بازنویسی قبل از حذف
            p.unlink()

    def count(self):
        return len(list((DATA / "sessions").glob("*.bin")))

# ============================ Bot API (raw) =====================
class TgError(Exception):
    def __init__(self, d):
        self.desc = d.get("description", "")
        self.code = d.get("error_code")
        super().__init__(self.desc)

class BotAPI:
    def __init__(self, token):
        self.base = f"https://api.telegram.org/bot{token}/"
        self.sess = None

    async def call(self, method, **kw):
        if self.sess is None:
            self.sess = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90), trust_env=True)
        kw = {k: v for k, v in kw.items() if v is not None}
        d = {}
        for _ in range(3):
            async with self.sess.post(self.base + method, json=kw) as r:
                d = await r.json()
            if d.get("ok"):
                return d["result"]
            if d.get("error_code") == 429:
                await asyncio.sleep(d.get("parameters", {}).get("retry_after", 1) + 1)
                continue
            raise TgError(d)
        raise TgError(d)

bot = BotAPI(BOT_TOKEN or "0:x")
BOT = {"id": 0, "username": ""}
PANEL_PHOTO_ID = None

# ============================ Keyboards =========================
SYM = {
    "👤": "◇", "✍️": "✎", "❤️": "♥", "👥": "◈", "🤫": "◌", "🔔": "◉", "💬": "❝",
    "🛠": "⚒", "⌨️": "⌘", "📊": "▤", "🎲": "◆", "🛡": "⛨", "🌐": "◎", "🏠": "⌂",
    "❌": "✕", "⬅️": "‹", "✅": "✓", "💎": "◆", "📢": "✉", "📖": "≡", "🆘": "?",
    "🎁": "✦", "👑": "♛", "⚙️": "⚙", "🧩": "❖", "🔐": "⚿", "🔙": "‹", "⏹": "■",
    "▶️": "▶", "🔄": "↻", "🗑": "⌫", "📤": "↑", "🛟": "✚", "🖼": "▣", "🎰": "◈",
    "💰": "◆", "🌊": "≈", "⏳": "◷", "🪙": "○", "⚔️": "⚔",
}

def restyle(t):
    for k, v in SYM.items():
        t = t.replace(k, v)
    return t

BUTTON_REGISTRY = CFG.setdefault("button_catalog", {})
BUTTON_STYLES = ("primary", "success", "danger")

def B(text, data=None, style=None, url=None, manager_key=None, **kw):
    original_text = restyle(str(text))
    key = data if data is not None else (
        ("url:" + str(url)) if url else manager_key
    )

    if key and not str(key).startswith("a:bm"):
        if key not in BUTTON_REGISTRY:
            BUTTON_REGISTRY[key] = {
                "text": original_text,
                "style": style if style in BUTTON_STYLES else "primary"
            }
            cfg_store.mark()

    settings = CFG.setdefault("button_manager", {}).get(key, {}) if key else {}
    shown_text = settings.get("text", original_text)
    shown_style = settings.get(
        "style",
        style if style in BUTTON_STYLES else "primary"
    )
    enabled = settings.get("on", True)

    d = {"text": shown_text, "_niro_hidden": not enabled}
    if data is not None:
        d["callback_data"] = data
    if url:
        d["url"] = url
    if shown_style in BUTTON_STYLES:
        d["style"] = shown_style
    d.update(kw)
    return d

def IK(*rows):
    result = []
    for row in rows:
        clean = [
            {k: v for k, v in b.items() if k != "_niro_hidden"}
            for b in row
            if isinstance(b, dict) and not b.get("_niro_hidden", False)
        ]
        if clean:
            result.append(clean)
    return {"inline_keyboard": result}

def RK(*rows):
    return {"keyboard": [list(r) for r in rows if r], "resize_keyboard": True, "is_persistent": True}

STYLES = ["primary", "success", "danger", None]
STYLE_NAME = {"primary": "🔵 آبی", "success": "🟢 سبز", "danger": "🔴 قرمز", None: "⚪️ پیش‌فرض"}
def ok_style(on):
    return "success" if on else None

def onoff(v):
    return "روشن ✅" if v else "خاموش ❌"

MENU_MSG = {}

async def send(chat, text, kb=None, photo=None):
    if photo:
        try:
            return await bot.call("sendPhoto", chat_id=chat, photo=photo, caption=text,
                                  parse_mode="HTML", reply_markup=kb)
        except TgError as e:
            log.warning("sendPhoto failed: %s", e)
    return await bot.call("sendMessage", chat_id=chat, text=text, parse_mode="HTML",
                          reply_markup=kb, link_preview_options={"is_disabled": True})


async def menu_send(uid, text, kb=None, photo=None):
    msg = MENU_MSG.get(uid)
    if not msg:
        return await send(uid, text, kb, photo)

    chat_id = msg["chat"]["id"]
    message_id = msg["message_id"]
    kw = {
        "chat_id": chat_id,
        "message_id": message_id,
        "parse_mode": "HTML",
        "reply_markup": kb
    }

    try:
        if msg.get("photo"):
            await bot.call("editMessageCaption", caption=text, **kw)
        else:
            await bot.call(
                "editMessageText",
                text=text,
                link_preview_options={"is_disabled": True},
                **kw
            )
        return
    except Exception as e:
        if "not modified" in str(e).lower():
            return
        log.warning("menu edit failed; sending new page: %s", e)

    return await send(uid, text, kb, photo)

async def safe_send(chat, text, kb=None):
    try:
        return await send(chat, text, kb)
    except Exception as e:
        log.info("safe_send %s failed: %s", chat, e)


async def remove_reply_keyboard(chat):
    """بستن کیبورد معمولی تلگرام قبل از نمایش منوی شیشه‌ای."""
    try:
        msg = await bot.call(
            "sendMessage",
            chat_id=chat,
            text="\u2063",
            reply_markup={"remove_keyboard": True}
        )
        if msg and msg.get("message_id"):
            await bot.call(
                "deleteMessage",
                chat_id=chat,
                message_id=msg["message_id"]
            )
    except Exception as e:
        log.info("remove keyboard %s failed: %s", chat, e)

def fmt_remaining(ts):
    left = ts - now()
    if left <= 0:
        return "منقضی شده"
    d, rem = divmod(left, 86400)
    return f"{d} روز و {rem // 3600} ساعت"

# ============================ Self (userbot) ====================
SELF_DEFAULT = {
    "clock": False, "clock_base": "", "font": 0, "fmt": "none",
    "enemy": [], "friend": [], "mute": [], "enemy_on": True, "enemy_texts": [],
    "secretary": False, "secretary_text": "سلام! فعلاً در دسترس نیستم، به‌محض آنلاین شدن جواب می‌دم 🌿",
    "afk": False, "afk_text": "الان آفلاینم و در اولین فرصت پیام‌هات رو می‌خونم 🌙", "afk_since": 0,
    "react_on": False, "react_list": False, "react_users": [], "emoji": "❤️",
    "autoreply_on": False, "replies": {},
    "welcome_on": False, "welcome_text": "سلام {name} 🌸 به گروه خوش اومدی!",
    "tagalert": False, "typing": False, "action": "typing", "online": "auto",
}
FMT = {"none": "بدون فرمت", "bold": "بولد", "italic": "ایتالیک", "mono": "مونو",
       "spoiler": "اسپویلر", "strike": "خط‌خورده", "underline": "زیرخط", "quote": "نقل‌قول"}
FMT_TAG = {"bold": "b", "italic": "i", "mono": "code", "spoiler": "spoiler",
           "strike": "s", "underline": "u", "quote": "blockquote"}
EMOJIS = ["❤️", "👍", "🔥", "🎉", "😁", "👏", "🤩", "🙏"]
ACTIONS = {"typing": ("⌨️ تایپ", ChatAction.TYPING), "playing": ("🎮 بازی", ChatAction.PLAYING),
           "voice": ("🎙 ضبط ویس", ChatAction.RECORD_AUDIO), "photo": ("📷 ارسال عکس", ChatAction.UPLOAD_PHOTO)}
DICE = {"d1": "🎲", "d2": "🎯", "d3": "🏀", "d4": "⚽", "d5": "🎰", "d6": "🎳"}
TOGGLES = {"enemy_on", "secretary", "afk", "react_on", "react_list", "autoreply_on",
           "welcome_on", "tagalert", "typing"}

FONT_DIGITS = [
    "0123456789",
    "𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗",
    "𝟘𝟙𝟚𝟛𝟜𝟝𝟞𝟟𝟠𝟡",
    "𝟢𝟣𝟤𝟥𝟦𝟧𝟨𝟩𝟪𝟫",
    "𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵",
    "𝟶𝟷𝟸𝟹𝟺𝟻𝟼𝟽𝟾𝟿",
    "۰۱۲۳۴۵۶۷۸۹",
    "٠١٢٣٤٥٦٧٨٩",
    "０１２３４５６７８９",
    "⓿①②③④⑤⑥⑦⑧⑨",
    "⓪⑴⑵⑶⑷⑸⑹⑺⑻⑼",
    "⁰¹²³⁴⁵⁶⁷⁸⁹",
    "₀₁₂₃₄₅₆₇₈₉",
    "०१२३४५६७८९",
    "০১২৩৪৫৬৭৮৯",
    "๐๑๒๓๔๕๖๗๘๙",
    "၀၁၂၃၄၅၆၇၈၉",
    "០១២៣៤៥៦៧៨៩",
    "໐໑໒໓໔໕໖໗໘໙",
]

FONT_NAMES = [
    "ساده",
    "بولد",
    "دوبل",
    "سن‌سریف",
    "سن‌سریف بولد",
    "مونو",
    "فارسی",
    "عربی",
    "تمام‌عرض",
    "دایره‌ای",
    "پرانتزی",
    "بالانویس",
    "زیرنویس",
    "هندی",
    "بنگالی",
    "تایلندی",
    "میانماری",
    "خمری",
    "لائوسی",
    "بولد نقطه‌ای",
    "دوبل نقطه‌ای",
    "سن‌سریف نقطه‌ای",
    "بولد سن‌سریف نقطه‌ای",
    "مونو نقطه‌ای",
    "فارسی نقطه‌ای",
    "عربی نقطه‌ای",
    "تمام‌عرض نقطه‌ای",
    "دایره‌ای جداشده",
    "مونو جداشده",
    "فارسی جداشده",
]

FONT_SPECS = [(d, ":") for d in FONT_DIGITS] + [
    (FONT_DIGITS[1], "."),
    (FONT_DIGITS[2], "."),
    (FONT_DIGITS[3], "."),
    (FONT_DIGITS[4], "."),
    (FONT_DIGITS[5], "."),
    (FONT_DIGITS[6], "."),
    (FONT_DIGITS[7], "."),
    (FONT_DIGITS[8], "."),
    (FONT_DIGITS[9], "."),
    (FONT_DIGITS[5], "•"),
    (FONT_DIGITS[6], "•"),
]

def _make_font(chars, separator):
    return str.maketrans("0123456789:", chars + separator)

FONTS = [_make_font(chars, sep) for chars, sep in FONT_SPECS]

_D = re.escape("".join(FONT_DIGITS))
TIME_RE = re.compile(rf"\s*[{_D}]{{1,2}}[:.•][{_D}]{{2}}\s*$")

def stylize(t, i):
    return t.translate(FONTS[i % len(FONTS)])

def SC(uid):
    c = SELFS[str(uid)].setdefault("cfg", {})
    for k, v in SELF_DEFAULT.items():
        c.setdefault(k, copy.deepcopy(v))
    return c

RUN = {}
CMD_HELP = ("<b>دستورات (ریپلای یا داخل پی‌وی)</b>\n"
            "<code>.setenemy</code> / <code>.delenemy</code>\n"
            "<code>.setlove</code> / <code>.dellove</code>\n"
            "<code>.mute</code> / <code>.unmute</code>\n"
            "<code>.react</code> / <code>.unreact</code>\n"
            "<code>.save</code> ذخیره پیام ریپلای‌شده\n"
            "<code>.id</code> | <code>.ping</code> | <code>.dice</code>")

def apply_input(uid, kind, txt):
    c = SC(uid)
    txt = txt.strip()
    if not txt or len(txt) > 500:
        return False, "❌ متن خالی یا خیلی طولانی است"
    if kind in ("secretary_text", "afk_text", "welcome_text"):
        c[kind] = txt
    elif kind == "enemy_add":
        if has_bad_word(txt):
            return False, "⛔ متن شامل الفاظ نامناسب است (برای امنیت اکانت مجاز نیست)"
        if len(c["enemy_texts"]) >= 30:
            return False, "❌ حداکثر ۳۰ متن"
        c["enemy_texts"].append(txt)
    elif kind == "reply_add":
        m = re.match(r"^(.+?)\s*[:|]\s*(.+)$", txt, re.S)
        if not m:
            return False, "❌ فرمت: سوال:جواب"
        if len(c["replies"]) >= 40:
            return False, "❌ حداکثر ۴۰ مورد"
        c["replies"][m.group(1).strip().lower()] = m.group(2).strip()
    else:
        return False, "❌ نامعتبر"
    selfs_store.mark()
    return True, "✅ ذخیره شد"

class SelfRunner:
    def __init__(self, uid, session):
        self.uid = uid
        self.client = Client(f"s{uid}", api_id=API_ID, api_hash=API_HASH, session_string=session,
                             in_memory=True, sleep_threshold=20)
        self.me = None
        self.pending = None
        self.sent = set()
        self.cd = {}
        self.t0 = time.time()
        self.tasks = []
        self.clock_last = None
        self.spam_text = ""
        self.spam_count = 5
        self.spam_task = None
        self.chat_spam_task = None

        # NIRO_SECURITY_COMMANDS_V1
        self.security_antispam = False
        self.security_antibot = False
        self.security_locked = False
        self.security_seen = {}

    @property
    def cfg(self):
        return SC(self.uid)

    # ---------- lifecycle ----------
    async def start(self):
        c = self.client
        c.add_handler(MessageHandler(self.h_out, filters.me & ~filters.service), group=0)
        c.add_handler(MessageHandler(self.h_in, filters.private & ~filters.me & ~filters.bot & ~filters.service), group=1)
        c.add_handler(MessageHandler(self.h_tag, filters.group & filters.mentioned & ~filters.me), group=2)
        c.add_handler(MessageHandler(self.h_join, filters.new_chat_members & filters.group), group=3)
        c.add_handler(MessageHandler(self.h_bot_in, filters.private & filters.bot & ~filters.service), group=4)
        await c.start()
        self.me = await c.get_me()
        SELFS[str(self.uid)]["name"] = self.me.first_name or ""
        selfs_store.mark()
        # NIRO SELF no longer changes the Telegram account profile photo.
        self.tasks = [asyncio.create_task(self.clock_loop()), asyncio.create_task(self.online_loop())]

    async def stop(self):
        for t in self.tasks:
            t.cancel()
        if self.spam_task and not self.spam_task.done():
            self.spam_task.cancel()
        if self.chat_spam_task and not self.chat_spam_task.done():
            self.chat_spam_task.cancel()
        try:
            await self.client.stop()
        except Exception:
            pass


    # ---------- helpers ----------
    def cool(self, kind, uid, secs):
        k, t = (kind, uid), time.time()
        if t - self.cd.get(k, 0) < secs:
            return False
        self.cd[k] = t
        if len(self.cd) > 2000:
            self.cd = {a: b for a, b in self.cd.items() if t - b < 3600}
        return True

    def remember(self, text):
        if len(self.sent) > 300:
            self.sent.clear()
        self.sent.add(text)

    async def done(self, m, text):
        try:
            await m.edit_text(text)
        except Exception:
            pass
        asyncio.create_task(self._del_later(m, 3))

    @staticmethod
    async def _del_later(m, s):
        await asyncio.sleep(s)
        try:
            await m.delete()
        except Exception:
            pass

    async def guard(self, coro):
        try:
            return await coro
        except errors.FloodWait as e:
            await asyncio.sleep(min(e.value, 60))
        except Exception as e:
            log.debug("self %s: %s", self.uid, e)

    # ---------- background loops ----------
    async def apply_clock(self, force=False):
        c = self.cfg
        t = datetime.now(TZ).strftime("%H:%M")
        if not force and t == self.clock_last:
            return
        name = f"{c['clock_base'][:48]} {stylize(t, c['font'])}".strip()
        await self.client.update_profile(first_name=name)
        self.clock_last = t

    async def clock_loop(self):
        while True:
            await asyncio.sleep(max(1, 61 - datetime.now(TZ).second))
            if self.cfg["clock"]:
                await self.guard(self.apply_clock())

    async def set_clock(self, on):
        c = self.cfg
        me = await self.client.get_me()
        if on:
            c["clock_base"] = TIME_RE.sub("", me.first_name or "").strip() or "Me"
            c["clock"] = True
            await self.apply_clock(force=True)
            msg = "⏰ ساعت نام فعال شد"
        else:
            c["clock"] = False
            if c["clock_base"]:
                await self.client.update_profile(first_name=c["clock_base"])
            msg = "⏰ ساعت خاموش و نام برگردانده شد"
        selfs_store.mark()
        return msg

    async def online_loop(self):
        while True:
            mode = self.cfg["online"]
            if mode in ("online", "offline"):
                await self.guard(self.client.invoke(rf.account.UpdateStatus(offline=(mode == "offline"))))
            await asyncio.sleep(45)

    async def spam_loop(self):
        task = asyncio.current_task()
        try:
            for i in range(self.spam_count):
                await self.client.send_message("me", self.spam_text)
                if i + 1 < self.spam_count:
                    await asyncio.sleep(5)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("saved-message repeat %s: %s", self.uid, e)
        finally:
            if self.spam_task is task:
                self.spam_task = None

    async def chat_spam_loop(self, chat_id, text, count):
        task = asyncio.current_task()
        try:
            for i in range(count):
                self.remember(text)
                await self.client.send_message(chat_id, text)
                if i + 1 < count:
                    await asyncio.sleep(5)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("chat spam %s: %s", self.uid, e)
        finally:
            if self.chat_spam_task is task:
                self.chat_spam_task = None

    # ---------- panel ----------
    async def open_panel(self, m):
        try:
            res = await self.client.get_inline_bot_results(BOT["username"], "panel")
            await self.client.send_inline_bot_result(m.chat.id, res.query_id, res.results[0].id)
            await m.delete()
        except Exception as e:
            log.warning("open_panel %s: %s", self.uid, e)
            await self.done(m, "❌ پنل باز نشد (Inline ربات در BotFather فعال است؟)")

    async def delete_panels(self):
        ids = []
        async for msg in self.client.get_chat_history("me", limit=20):
            if msg.via_bot and msg.via_bot.id == BOT["id"]:
                ids.append(msg.id)
        if ids:
            await self.client.delete_messages("me", ids)

    async def spambot(self):
        self.remember("/start")
        await self.client.send_message("SpamBot", "/start")
        await asyncio.sleep(4)
        async for msg in self.client.get_chat_history("SpamBot", limit=1):
            return "🛡 " + (msg.text or "—")[:300]
        return "پاسخی نیامد"

    async def sessions(self):
        r = await self.client.invoke(rf.account.GetAuthorizations())
        lines = [f"• {a.device_model} / {a.platform} / {a.country}" + (" (این سلف)" if a.current else "")
                 for a in r.authorizations[:8]]
        return f"🔐 {len(r.authorizations)} نشست فعال:\n" + "\n".join(lines)

    # ---------- NIRO_SECURITY_COMMANDS_V1 ----------
    def security_log(self, event):
        try:
            path = DATA / f"security_{self.uid}.jsonl"
            row = {
                "time": datetime.now(TZ).isoformat(timespec="seconds"),
                "event": str(event)[:120]
            }
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            if path.exists() and path.stat().st_size > 100_000:
                lines = path.read_text("utf-8").splitlines()[-200:]
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except Exception as e:
            log.warning("security log failed: %s", e)

    async def security_scan(self):
        me = await self.client.get_me()
        result = await self.client.invoke(rf.account.GetAuthorizations())
        auths = result.authorizations
        current = sum(1 for a in auths if a.current)
        self.security_log("account_scan")
        return (
            "🛡 <b>گزارش بررسی امنیت NIRO</b>\n"
            f"👤 حساب: {h(me.first_name or '—')}\n"
            f"🆔 شناسه: <code>{me.id}</code>\n"
            f"🔐 نشست‌های فعال: <b>{len(auths)}</b>\n"
            f"📱 نشست فعلی: {current}\n\n"
            "ℹ️ این بررسی فقط اطلاعات قابل مشاهده را می‌سنجد؛ "
            "تضمین کشف تمام نفوذها نیست."
        )

    async def security_encrypt(self, password, plain):
        if len(password) < 8 or len(plain) > 3000:
            raise ValueError("رمز باید حداقل ۸ حرف و متن حداکثر ۳۰۰۰ حرف باشد")
        salt, nonce = os.urandom(16), os.urandom(12)
        key = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1).derive(password.encode())
        encrypted = AESGCM(key).encrypt(nonce, plain.encode(), b"NIRO-TEXT-V1")
        return "NIRO1:" + ":".join(x.hex() for x in (salt, nonce, encrypted))

    async def security_decrypt(self, password, payload):
        parts = payload.strip().split(":")
        if len(parts) != 4 or parts[0] != "NIRO1":
            raise ValueError("فرمت رمزگذاری معتبر نیست")
        salt, nonce, encrypted = (bytes.fromhex(x) for x in parts[1:])
        key = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1).derive(password.encode())
        plain = AESGCM(key).decrypt(nonce, encrypted, b"NIRO-TEXT-V1")
        return plain.decode("utf-8")

    async def h_bot_in(self, c, m):
        if not self.security_antibot or not m.from_user:
            return
        self.security_log("private_bot_message")
        try:
            await self.client.send_message(
                "me",
                "🤖 <b>پیام از یک ربات دریافت شد</b>\n"
                f"نام: {h(m.from_user.first_name or '—')}\n"
                f"شناسه: <code>{m.from_user.id}</code>\n"
                "هیچ مسدودسازی خودکاری انجام نشد."
            )
        except Exception:
            pass

    # ---------- outgoing ----------
    async def h_out(self, c, m):
        if m.via_bot or not m.text or m.text in self.sent:
            return
        txt, cfg = m.text, self.cfg
        if m.chat.id == self.me.id:
            if self.pending and not txt.startswith("."):
                p, self.pending = self.pending, None
                if time.time() - p["t"] < 300:
                    if p["kind"] == "spam_text":
                        value = txt.strip()
                        if not value or len(value) > 500:
                            msg = "❌ متن خالی یا بیشتر از ۵۰۰ حرف است"
                        else:
                            self.spam_text = value
                            msg = "✅ متن ذخیره شد"
                    elif p["kind"] == "spam_count":
                        value = txt.strip()
                        if not value.isdigit() or int(value) < 1:
                            msg = "❌ تعداد باید یک عدد صحیح بزرگ‌تر از صفر باشد"
                        else:
                            self.spam_count = int(value)
                            msg = "✅ تعداد ذخیره شد"
                    else:
                        ok, msg = apply_input(self.uid, p["kind"], txt)
                    await self.done(m, msg)
                    await refresh_panel(self.uid, p["inline"], p["route"])
                    return
            if txt.strip().lower() in ("پنل", "panel", "منو"):
                return await self.open_panel(m)
        if txt.startswith("."):
            return await self.command(m)
        if cfg["fmt"] != "none" and m.chat.id != self.me.id and not m.entities:
            tag = FMT_TAG[cfg["fmt"]]
            await self.guard(m.edit_text(f"<{tag}>{h(txt)}</{tag}>", parse_mode=ParseMode.HTML))

    def target(self, m, arg):
        if m.reply_to_message and m.reply_to_message.from_user:
            return m.reply_to_message.from_user.id
        if arg.strip().lstrip("-").isdigit():
            return int(arg.strip())
        if m.chat.type == ChatType.PRIVATE:
            return m.chat.id
        return None

    async def command(self, m):
        parts = m.text[1:].split(None, 1)
        if not parts:
            return
        name, arg = parts[0].lower(), (parts[1] if len(parts) > 1 else "")
        c = self.cfg

        # NIRO_SECURITY_COMMANDS_V1
        if name in ("scan", "antihack"):
            try:
                return await self.done(m, await self.security_scan())
            except Exception as e:
                log.warning("security scan failed: %s", e)
                return await self.done(m, "❌ بررسی امنیتی انجام نشد")

        if name in ("session", "sessions"):
            try:
                self.security_log("sessions_viewed")
                return await self.done(m, await self.sessions())
            except Exception:
                return await self.done(m, "❌ دریافت نشست‌ها ناموفق بود")

        if name == "antispam":
            self.security_antispam = not self.security_antispam
            self.security_log("antispam_" + ("on" if self.security_antispam else "off"))
            return await self.done(m, "🛡 پایش ضداسپم: " + ("فعال شد" if self.security_antispam else "خاموش شد"))

        if name == "antibot":
            self.security_antibot = not self.security_antibot
            self.security_log("antibot_" + ("on" if self.security_antibot else "off"))
            return await self.done(m, "🤖 پایش ربات‌ها: " + ("فعال شد" if self.security_antibot else "خاموش شد"))

        if name == "lock":
            self.security_locked = True
            self.security_log("automation_lock")
            return await self.done(m, "🔒 قابلیت‌های خودکار ورودی قفل شدند؛ دستورهای کنترلی همچنان فعال‌اند.")

        if name == "unlock":
            self.security_locked = False
            self.security_log("automation_unlock")
            return await self.done(m, "🔓 قابلیت‌های خودکار ورودی دوباره فعال شدند.")

        if name == "ipinfo":
            try:
                timeout = aiohttp.ClientTimeout(total=8)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get("https://api.ipify.org") as resp:
                        ip = (await resp.text()).strip()
                self.security_log("server_public_ip_checked")
                return await self.done(
                    m, "🌐 <b>IP عمومی سرور میزبان</b>\n"
                    f"<code>{h(ip[:80])}</code>\n"
                    "این IP سرور Railway است، نه IP حساب تلگرام شما."
                )
            except Exception:
                return await self.done(m, "❌ دریافت IP سرور ناموفق بود")

        if name == "password":
            value = arg.strip()
            if not value:
                return await self.done(m, "نمونه: <code>.password Test-Only-2026!</code>\nرمز واقعی تلگرام را ارسال نکنید.")
            score = sum([
                len(value) >= 12,
                bool(re.search(r"[a-z]", value)),
                bool(re.search(r"[A-Z]", value)),
                bool(re.search(r"\d", value)),
                bool(re.search(r"[^A-Za-z0-9]", value))
            ])
            level = "ضعیف" if score <= 2 else ("متوسط" if score <= 3 else "قوی")
            return await self.done(m, f"🔐 قدرت عبارت آزمایشی: <b>{level}</b>\nامتیاز: {score}/5\nاین عبارت ذخیره نمی‌شود.")

        if name in ("encrypt", "decrypt"):
            try:
                password, value = arg.split("|", 1)
                password, value = password.strip(), value.strip()
                if not password or not value:
                    raise ValueError("رمز و متن لازم است")
                if name == "encrypt":
                    result = await self.security_encrypt(password, value)
                    self.security_log("text_encrypted")
                    return await self.done(m, "🔒 <b>متن رمزگذاری شد</b>\n<code>" + h(result) + "</code>")
                result = await self.security_decrypt(password, value)
                self.security_log("text_decrypted")
                return await self.done(m, "🔓 <b>متن رمزگشایی شد</b>\n" + h(result))
            except Exception:
                return await self.done(m, "❌ رمز یا فرمت اشتباه است.\nنمونه: <code>.encrypt رمزآزمایشی | متن</code>")

        if name == "logs":
            try:
                path = DATA / f"security_{self.uid}.jsonl"
                lines = path.read_text("utf-8").splitlines()[-10:] if path.exists() else []
                return await self.done(m, "📋 <b>آخرین گزارش‌های امنیتی</b>\n" + ("\n".join(h(x) for x in lines) if lines else "گزارشی ثبت نشده است"))
            except Exception:
                return await self.done(m, "❌ خواندن گزارش‌ها ناموفق بود")

        if name == "photoe":
            if m.chat.type != ChatType.PRIVATE or m.chat.id == self.me.id:
                return await self.done(m, "❌ فقط در پی‌وی شخصی قابل استفاده است")

            photo = Path(__file__).resolve().parent / "assets" / "yaser121314.jpg"

            if not photo.is_file():
                return await self.done(m, "❌ عکس در پوشه Download پیدا نشد")

            try:
                await self.client.send_photo(
                    chat_id=m.chat.id,
                    photo=str(photo),
                    caption="🖼"
                )
            except Exception as e:
                log.exception("Photo command failed: %s", e)
                return await self.done(m, "❌ ارسال عکس ناموفق بود")

            return

        if name in ("اسپم", "spam"):
            if self.chat_spam_task and not self.chat_spam_task.done():
                return await self.done(m, "❌ یک عملیات در حال اجراست؛ اول .توقف را بزن")
            try:
                text, number = arg.rsplit(None, 1)
                count = int(number)
            except (ValueError, TypeError):
                return await self.done(m, "❌ نمونه: .اسپم سلام 5")
            if not text.strip() or len(text) > 500 or not 1 <= count <= 5000:
                return await self.done(m, "❌ تعداد باید بین ۱ تا ۵۰ و متن حداکثر ۵۰۰ حرف باشد")
            self.chat_spam_task = asyncio.create_task(
                self.chat_spam_loop(m.chat.id, text.strip(), count)
            )
            return await self.done(m, f"✅ ارسال محدود شروع شد: {count} پیام")

        if name in ("توقف", "stop"):
            if self.chat_spam_task and not self.chat_spam_task.done():
                self.chat_spam_task.cancel()
                return await self.done(m, "🛑 درخواست توقف ارسال انجام شد")
            return await self.done(m, "ℹ️ ارسالی در حال اجرا نیست")

        if name in ("وضعیت", "status"):
            active = self.chat_spam_task and not self.chat_spam_task.done()
            return await self.done(m, "🟢 ارسال در حال اجراست" if active else "⚪ ارسال فعالی وجود ندارد")

        lists = {"setenemy": ("enemy", True), "delenemy": ("enemy", False),
                 "setlove": ("friend", True), "setfriend": ("friend", True),
                 "dellove": ("friend", False), "delfriend": ("friend", False),
                 "mute": ("mute", True), "unmute": ("mute", False),
                 "react": ("react_users", True), "unreact": ("react_users", False)}
        if name in lists:
            key, add = lists[name]
            t = self.target(m, arg)
            if not t or t == self.me.id:
                return await self.done(m, "❌ کاربر مشخص نیست (ریپلای کنید)")
            s = str(t)
            if add and s not in c[key]:
                c[key].append(s)
            if not add and s in c[key]:
                c[key].remove(s)
            if add and key == "enemy" and s in c["friend"]:
                c["friend"].remove(s)
            selfs_store.mark()
            return await self.done(m, "✅ انجام شد")
        if name == "ping":
            t0 = time.time()
            await self.client.get_me()
            return await self.done(m, f"🏓 {int((time.time() - t0) * 1000)}ms")
        if name == "id":
            r = m.reply_to_message
            return await self.done(m, f"🆔 چت: {m.chat.id}" + (f" | کاربر: {r.from_user.id}" if r and r.from_user else ""))
        if name == "save" and m.reply_to_message:
            try:
                await m.reply_to_message.forward("me")
            except Exception:
                await m.reply_to_message.copy("me")
            return await self.done(m, "💾 ذخیره شد")
        if name in ("dice", "slot", "dart", "ball"):
            emo = {"dice": "🎲", "slot": "🎰", "dart": "🎯", "ball": "🏀"}[name]
            await m.delete()
            return await self.client.send_dice(m.chat.id, emo)
        if name in ("help", "راهنما"):
            return await self.done(m, "برای دستورات پنل را باز کنید")

    # ---------- incoming ----------
    async def h_in(self, c, m):
        if not m.from_user:
            return
        cfg, uid = self.cfg, m.from_user.id
        key = str(uid)

        # Defensive duplicate-message observation only; no automatic deletion.
        if self.security_antispam:
            body = (m.text or m.caption or "").strip()
            if body:
                digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
                previous = self.security_seen.get((uid, digest), 0)
                current = time.time()
                self.security_seen[(uid, digest)] = current
                if current - previous < 20:
                    self.security_log("repeated_private_message_observed")
                if len(self.security_seen) > 500:
                    self.security_seen.clear()

        if self.security_locked:
            return

        if key in cfg["mute"]:
            return await self.guard(m.delete())
        if cfg["typing"]:
            await self.guard(self.client.send_chat_action(m.chat.id, ACTIONS[cfg["action"]][1]))
        if cfg["react_on"] and (not cfg["react_list"] or key in cfg["react_users"]):
            await self.guard(self.client.send_reaction(m.chat.id, m.id, cfg["emoji"]))
        if key in cfg["enemy"] and cfg["enemy_on"]:
            if self.cool("e", uid, 25):
                t = random.choice(cfg["enemy_texts"] or CFG.get("enemy_texts") or DEFAULT_ENEMY)
                self.remember(t)
                await self.guard(m.reply_text(t))
            return
        if key in cfg["friend"]:
            return
        text = (m.text or "").lower().strip()
        if cfg["autoreply_on"] and text:
            for q, a in cfg["replies"].items():
                if q in text:
                    if self.cool("r" + q, uid, 30):
                        self.remember(a)
                        await self.guard(m.reply_text(a))
                    return
        if cfg["afk"] and self.cool("a", uid, 3600):
            mins = max(1, (now() - cfg["afk_since"]) // 60)
            t = f"{cfg['afk_text']}\n⏱ {mins} دقیقه است آفلاینم"
            self.remember(t)
            await self.guard(m.reply_text(t))
        elif cfg["secretary"] and self.cool("s", uid, 21600):
            self.remember(cfg["secretary_text"])
            await self.guard(m.reply_text(cfg["secretary_text"]))

    async def h_tag(self, c, m):
        if not self.cfg["tagalert"] or not self.cool("t", m.chat.id, 20):
            return
        who = m.from_user.first_name if m.from_user else "—"
        text = f"🔔 تگ شدید در «{m.chat.title}»\n👤 {who}\n💬 {(m.text or m.caption or '')[:200]}\n{m.link or ''}"
        self.remember(text)
        await self.guard(self.client.send_message("me", text))

    async def h_join(self, c, m):
        if not self.cfg["welcome_on"] or not m.new_chat_members or not self.cool("w", m.chat.id, 10):
            return
        try:
            mem = await c.get_chat_member(m.chat.id, "me")
            if mem.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                return
        except Exception:
            return
        names = "، ".join(u.first_name for u in m.new_chat_members if not u.is_bot)
        if names:
            t = self.cfg["welcome_text"].replace("{name}", names)
            self.remember(t)
            await self.guard(c.send_message(m.chat.id, t))

# ============================ Panel rendering ===================
def toggle_btn(label, key, route, c):
    return B(f"{label}: {onoff(c[key])}", f"p:t:{key}:{route}", ok_style(c[key]))

def grid(btns, n=2):
    return [btns[i:i + n] for i in range(0, len(btns), n)]

def render(uid, route, note=""):
    c, meta = SC(uid), SELFS[str(uid)]
    r = RUN.get(uid)
    foot = [[B("⬅️ برگشت", "p:set", "primary"), B("🏠 صفحه اول", "p:home", "primary")],
            [B("❌ بستن پنل", "p:close", "danger")]]
    nt = f"\n\n<i>{h(note[:380])}</i>" if note else ""
    if route == "home":
        title = str(CFG.get("panel_title", "✨ پنل سلف"))[:80]
        desc = str(CFG.get("panel_description", ""))[:250]
        t = (f"<b>{h(title)}</b>\n"
             f"{h(desc) + chr(10) if desc else ''}"
             f"👤 {h(meta.get('name', ''))}\n"
             f"⏳ اشتراک: {fmt_remaining(meta['expire'])}")
        rows = [[B("👤 حساب کاربری", "p:acc", "primary"), B("⚙️ تنظیمات سلف", "p:set", "primary")],
                [B("🌐 مدیریت آنلاین سلف", "p:onl", "success")]]
        rows += [[B(l["text"], url=l["url"], style=l.get("s"))] for l in CFG["links"]]
        rows.append([B("❌ بستن پنل", "p:close", "danger")])
        return t + nt, IK(*rows)
    if route == "set":
        btns = [B(CFG["panel"][k]["t"], f"p:c:{k}", CFG["panel"][k]["s"])
                for k in CFG["panel_order"] if k in CFG["panel"] and CFG["panel"][k]["on"]]
        rows = grid(btns) + [[B("🌐 مدیریت آنلاین سلف", "p:onl", "success")],
                             [B("🏠 صفحه اول", "p:home", "primary")], [B("❌ بستن پنل", "p:close", "danger")]]
        return "⚙️ <b>تنظیمات سلف</b>\nیک بخش را انتخاب کنید 👇" + nt, IK(*rows)
    if route == "acc":
        t = (f"👤 <b>حساب کاربری</b>\n🆔 <code>{uid}</code>\n📱 {h(meta.get('phone', '—'))}\n"
             f"⏳ اشتراک: {fmt_remaining(meta['expire'])}\n🔐 سشن: رمزنگاری‌شده (AES-256)")
        return t + nt, IK([B("🏠 صفحه اول", "p:home", "primary")], [B("❌ بستن پنل", "p:close", "danger")])
    if route == "onl":
        cur = c["online"]
        names = {"online": "🟢 آنلاین دائم", "offline": "⚫️ آفلاین دائم", "auto": "🔄 خودکار"}
        btns = [B(("✅ " if k == cur else "") + v, f"p:v:online:{k}:onl", "success" if k == cur else "primary")
                for k, v in names.items()]
        return f"🌐 <b>مدیریت آنلاین سلف</b>\nوضعیت فعلی: {names[cur]}" + nt, IK(btns, [B("🏠 صفحه اول", "p:home", "primary")], [B("❌ بستن پنل", "p:close", "danger")])
    if route in ("confirm_reset", "c:confirm_reset"):
        return "⚠️ همهٔ تنظیمات سلف به حالت اول برمی‌گردد. مطمئنید؟", IK(
            [B("✅ بله، ریست شود", "p:x:resetcfg:set", "danger"), B("❌ خیر", "p:c:tools", "primary")])
    key = route.split(":", 1)[1] if route.startswith("c:") else ""
    rows, t = [], ""
    if key == "profile":
        current_font = int(c.get("font", 0)) % len(FONTS)
        t = (
            f"👤 <b>پروفایل / ساعت</b>\\n"
            f"فونت ساعت: {FONT_NAMES[current_font]}\\n"
            f"پیش‌نمایش: {stylize('12:34', current_font)}\\n"
            f"تعداد فونت‌ها: {len(FONTS)}"
        )
        rows = [
            [B(f"⏰ ساعت در نام: {onoff(c['clock'])}",
               "p:x:clock:c:profile", ok_style(c["clock"]))],
            [
                B("◀️ فونت قبلی",
                  f"p:v:font:{(current_font - 1) % len(FONTS)}:c:profile",
                  "primary"),
                B("فونت بعدی ▶️",
                  f"p:v:font:{(current_font + 1) % len(FONTS)}:c:profile",
                  "primary")
            ],
            [B("🔄 ریست نام", "p:x:clockreset:c:profile", "danger")]
        ]
    elif key == "fmt":
        t = f"✍️ <b>فرمت متن</b>\nپیام‌های خروجی شما خودکار فرمت می‌شود.\nفعلی: {FMT[c['fmt']]}"
        rows = grid([B(("✅ " if k == c["fmt"] else "") + v, f"p:v:fmt:{k}:c:fmt", "success" if k == c["fmt"] else "primary")
                     for k, v in FMT.items()])
    elif key == "lists":
        t = (f"❤️ <b>دوست / دشمن / سکوت</b>\n😡 دشمن: {len(c['enemy'])} | 💚 دوست: {len(c['friend'])} | 🤐 سکوت: {len(c['mute'])}\n"
             "افزودن با ریپلای: <code>.setenemy</code> <code>.setlove</code> <code>.mute</code>\n"
             "پاسخ‌ها مؤدبانه‌اند تا اکانت بن نشود.")
        rows = [[toggle_btn("😡 پاسخ به دشمن", "enemy_on", "c:lists", c)],
                [B("➕ متن دشمن", "p:i:enemy_add:c:lists", "primary"), B("♻️ متن‌های پیش‌فرض", "p:x:enemyreset:c:lists", "primary")],
                [B("🧹 دشمن", "p:x:clearenemy:c:lists", "danger"), B("🧹 دوست", "p:x:clearfriend:c:lists", "danger"),
                 B("🧹 سکوت", "p:x:clearmute:c:lists", "danger")]]
    elif key == "secretary":
        t = (f"🤫 <b>منشی و AFK</b>\nمنشی: {h(c['secretary_text'][:120])}\nAFK: {h(c['afk_text'][:120])}")
        rows = [[toggle_btn("🤫 منشی", "secretary", "c:secretary", c), B("✏️ متن", "p:i:secretary_text:c:secretary", "primary")],
                [toggle_btn("🌙 AFK", "afk", "c:secretary", c), B("✏️ متن", "p:i:afk_text:c:secretary", "primary")]]
    elif key == "react":
        t = f"🔔 <b>ری‌اکشن خودکار</b>\nایموجی: {c['emoji']} | کاربران لیست: {len(c['react_users'])}\nلیست با <code>.react</code> (ریپلای)"
        rows = [[toggle_btn("🔔 ری‌اکشن", "react_on", "c:react", c)],
                [toggle_btn("👥 فقط لیست", "react_list", "c:react", c)]]
        rows += grid([B(("✅ " if e == c["emoji"] else "") + e, f"p:v:emoji:{e}:c:react", "success" if e == c["emoji"] else "primary")
                      for e in EMOJIS], 4)
        rows.append([B("🧹 پاکسازی لیست", "p:x:clearreact:c:react", "danger")])
    elif key == "reply":
        lst = "\n".join(f"• {h(q[:25])} ⟵ {h(a[:30])}" for q, a in list(c["replies"].items())[:8]) or "— خالی —"
        t = f"💬 <b>پاسخ خودکار</b>\n{lst}"
        rows = [[toggle_btn("💬 پاسخ خودکار", "autoreply_on", "c:reply", c)],
                [B("➕ افزودن (سوال:جواب)", "p:i:reply_add:c:reply", "primary"), B("🧹 پاکسازی", "p:x:clearreply:c:reply", "danger")]]
    elif key == "group":
        t = f"👥 <b>گروه</b>\nخوش‌آمدگویی (فقط در گروه‌هایی که ادمینید)\nمتن: {h(c['welcome_text'][:100])}"
        rows = [[toggle_btn("👋 خوش‌آمدگویی", "welcome_on", "c:group", c), B("✏️ متن", "p:i:welcome_text:c:group", "primary")],
                [toggle_btn("🔔 اعلان تگ", "tagalert", "c:group", c)]]
    elif key == "action":
        t = "⌨️ <b>اکشن</b>\nهنگام دریافت پیام در پی‌وی، حالت انتخابی نمایش داده می‌شود."
        rows = [[toggle_btn("اکشن خودکار", "typing", "c:action", c)]]
        rows += grid([B(("✅ " if k == c["action"] else "") + v[0], f"p:v:action:{k}:c:action", "success" if k == c["action"] else "primary")
                      for k, v in ACTIONS.items()])
    elif key == "system":
        r = RUN.get(uid)
        up = int(time.time() - r.t0) if r else 0
        t = (f"📊 <b>سیستم و اطلاعات</b>\n🕒 آپ‌تایم: {up // 3600}h {up % 3600 // 60}m\n"
             f"🤖 ربات: @{BOT['username']}\n⏳ اشتراک: {fmt_remaining(meta['expire'])}")
        rows = [[B("🔄 بروزرسانی", "p:x:sys:c:system", "success")]]
    elif key == "security":
        antispam = bool(r and r.security_antispam)
        antibot = bool(r and r.security_antibot)
        locked = bool(r and r.security_locked)
        t = (
            "🛡 <b>مرکز امنیت پیشرفته NIRO</b>\n"
            "کنترل‌های امنیتی حساب و پایش پیام‌های ورودی\n\n"
            f"🔁 ضداسپم: {'🟢 فعال' if antispam else '⚪ خاموش'}\n"
            f"🤖 ضدربات: {'🟢 فعال' if antibot else '⚪ خاموش'}\n"
            f"🔒 قفل خودکارها: {'🔴 فعال' if locked else '⚪ خاموش'}"
        )
        rows = [
            [B("🔍 اسکن امنیتی", "p:x:secscan:c:security", "success"),
             B("🔐 نشست‌ها", "p:x:secsessions:c:security", "primary")],
            [B("🛡 ضداسپم", "p:x:secspam:c:security", "success" if antispam else "primary"),
             B("🤖 ضدربات", "p:x:secbot:c:security", "success" if antibot else "primary")],
            [B("🔒 قفل خودکارها", "p:x:seclock:c:security", "danger"),
             B("🔓 بازکردن قفل", "p:x:secunlock:c:security", "success")],
            [B("🌐 IP سرور", "p:x:secip:c:security", "primary"),
             B("📋 گزارش‌ها", "p:x:seclogs:c:security", "primary")]
        ]
    elif key == "health":
        t = "🛡 <b>سلامت اکانت</b>\nبررسی ریپورت و نشست‌های فعال اکانت"
        rows = [[B("🔍 بررسی ریپورت (SpamBot)", "p:x:health:c:health", "primary")],
                [B("🔐 نشست‌های فعال", "p:x:sessions:c:health", "primary")]]
    elif key == "spam":
        running = bool(r and r.spam_task and not r.spam_task.done())
        txt = h(r.spam_text[:100]) if r and r.spam_text else "تنظیم نشده"
        count = r.spam_count if r else 5
        t = (f"📨 <b>تکرار متن در پیام‌های ذخیره‌شده</b>\n"
             f"📝 متن: {txt}\n🔢 تعداد: {count}\n"
             f"⏱ فاصله ارسال: ۵ ثانیه\n"
             f"📍 مقصد: فقط Saved Messages خودت\n"
             f"وضعیت: {'🟢 در حال اجرا' if running else '⚪ متوقف'}")
        rows = [
            [B("✏️ تنظیم متن", "p:i:spam_text:c:spam", "primary"),
             B("🔢 تنظیم تعداد", "p:i:spam_count:c:spam", "primary")],
            [B("▶️ شروع", "p:x:spam_start:c:spam", "success"),
             B("⏹ توقف", "p:x:spam_stop:c:spam", "danger")]
        ]
    elif key == "tools":
        t = "🛠 <b>ابزار</b>\n" + CMD_HELP
        rows = [[B("♻️ بازنشانی تنظیمات سلف", "p:c:confirm_reset", "danger")]]
    elif key == "fun":
        t = "🎲 <b>سرگرمی</b>\nیکی را بزنید تا در Saved Messages ارسال شود (یا <code>.dice</code> در هر چت)"
        rows = [[B(e, f"p:x:{k}:c:fun", "primary") for k, e in DICE.items()]]
    else:
        return render(uid, "home", note)
    return t + nt, IK(*rows, *foot)

async def edit_inline(inline_id, text, markup):
    # برای پیام عکسی editMessageCaption، برای پیام متنی editMessageText کار می‌کند
    for method in ("editMessageCaption", "editMessageText"):
        try:
            await bot.call(method, inline_message_id=inline_id, parse_mode="HTML", reply_markup=markup,
                           **{("caption" if method.endswith("Caption") else "text"): text})
            return True
        except TgError as e:
            if "not modified" in e.desc:
                return True
    return False

async def refresh_panel(uid, inline_id, route, note=""):
    t, kb = render(uid, route, note)
    await edit_inline(inline_id, t, kb)

async def panel_action(uid, inline_id, data):
    r = RUN.get(uid)
    if not r or str(uid) not in SELFS:
        return "❌ سلف شما فعال نیست", "home"
    c, p = SC(uid), data.split(":")[1:]
    kind = p[0] if p else "home"
    try:
        if kind == "t" and len(p) >= 3 and p[1] in TOGGLES:
            c[p[1]] = not c[p[1]]
            if p[1] == "afk":
                c["afk_since"] = now()
            selfs_store.mark()
            return None, ":".join(p[2:])
        if kind == "v" and len(p) >= 4:
            k, val, route = p[1], p[2], ":".join(p[3:])
            if k == "fmt" and val in FMT:
                c["fmt"] = val
            elif k == "online" and val in ("online", "offline", "auto"):
                c["online"] = val
            elif k == "font" and val.isdigit() and int(val) < len(FONTS):
                c["font"] = int(val)
                if c["clock"]:
                    await r.apply_clock(force=True)
            elif k == "emoji" and val in EMOJIS:
                c["emoji"] = val
            elif k == "action" and val in ACTIONS:
                c["action"] = val
            else:
                return "❌ نامعتبر", route
            selfs_store.mark()
            return None, route
        if kind == "i" and len(p) >= 3:
            label = {"secretary_text": "متن منشی", "afk_text": "متن AFK", "welcome_text": "متن خوش‌آمدگویی ({name})",
                     "enemy_add": "متن جدید پاسخ دشمن (بدون فحش)", "reply_add": "سوال:جواب",
                     "spam_text": "متن برای تکرار (حداکثر ۵۰۰ حرف)",
                     "spam_count": "تعداد تکرار (هر عدد صحیح از ۱ به بالا)"}.get(p[1])
            if not label:
                return "❌ نامعتبر", "home"
            r.pending = {"kind": p[1], "inline": inline_id, "route": ":".join(p[2:]), "t": time.time()}
            return f"✍️ {label} را همین حالا در Saved Messages بفرستید", ":".join(p[2:])
        if kind == "x" and len(p) >= 3:
            act, route = p[1], ":".join(p[2:])
            clears = {"clearenemy": "enemy", "clearfriend": "friend", "clearmute": "mute", "clearreact": "react_users"}
            if act == "clock":
                return await r.set_clock(not c["clock"]), route
            if act == "clockreset":
                return await r.set_clock(False), route
            if act in clears:
                c[clears[act]] = []
            elif act == "clearreply":
                c["replies"] = {}
            elif act == "enemyreset":
                c["enemy_texts"] = []
            elif act == "sys":
                pass
            elif act == "secscan":
                return await r.security_scan(), route
            elif act == "secsessions":
                r.security_log("sessions_viewed")
                return await r.sessions(), route
            elif act == "secspam":
                r.security_antispam = not r.security_antispam
                r.security_log("antispam_" + ("on" if r.security_antispam else "off"))
            elif act == "secbot":
                r.security_antibot = not r.security_antibot
                r.security_log("antibot_" + ("on" if r.security_antibot else "off"))
            elif act == "seclock":
                r.security_locked = True
                r.security_log("automation_lock")
            elif act == "secunlock":
                r.security_locked = False
                r.security_log("automation_unlock")
            elif act == "seclogs":
                path = DATA / f"security_{uid}.jsonl"
                lines = path.read_text("utf-8").splitlines()[-8:] if path.exists() else []
                return ("📋 <b>گزارش امنیتی</b>\n" +
                        ("\n".join(h(x) for x in lines) if lines else "گزارشی ثبت نشده است")), route
            elif act == "secip":
                try:
                    timeout = aiohttp.ClientTimeout(total=8)
                    async with aiohttp.ClientSession(timeout=timeout) as session:
                        async with session.get("https://api.ipify.org") as resp:
                            ip = (await resp.text()).strip()
                    r.security_log("server_public_ip_checked")
                    return "🌐 <b>IP عمومی سرور</b>\n<code>" + h(ip[:80]) + "</code>\nاین IP سرور میزبان است، نه IP حساب تلگرام.", route
                except Exception:
                    return "❌ دریافت IP سرور ناموفق بود", route
            elif act == "health":
                return await r.spambot(), route
            elif act == "sessions":
                return await r.sessions(), route
            elif act == "spam_start":
                if r.spam_task and not r.spam_task.done():
                    return "⚠️ در حال اجراست؛ اول توقف بزنید", route
                if not r.spam_text.strip():
                    return "❌ اول متن را تنظیم کنید", route
                r.spam_task = asyncio.create_task(r.spam_loop())
                return "▶️ شروع شد؛ فقط در Saved Messages خودت", route
            elif act == "spam_stop":
                if r.spam_task and not r.spam_task.done():
                    r.spam_task.cancel()
                    r.spam_task = None
                    return "⏹ ارسال متوقف شد", route
                return "ℹ️ چیزی در حال اجرا نیست", route
            elif act == "resetcfg":
                if c["clock"]:
                    await r.set_clock(False)
                SELFS[str(uid)]["cfg"] = {}
                SC(uid)
            elif act in DICE:
                await r.client.send_dice("me", DICE[act])
            else:
                return "❌ نامعتبر", route
            selfs_store.mark()
            return "✅ انجام شد", route
    except errors.FloodWait as e:
        return f"⏳ محدودیت تلگرام، {e.value} ثانیه صبر کنید", "home"
    except Exception as e:
        log.warning("panel_action %s: %s", uid, e)
        return "❌ خطا در اجرا", "home"
    return None, (":".join(p) if kind in ("home", "set", "acc", "onl", "c") else "home")

# ============================ Builder bot: users ================
vault = Vault()

def rep_token_encrypt(uid, bid, token):
    nonce = os.urandom(12)
    aad = f"niro-rep:{int(uid)}:{str(bid)}".encode()
    encrypted = vault.aes.encrypt(nonce, token.encode("utf-8"), aad)
    return "R1:" + nonce.hex() + ":" + encrypted.hex()

def rep_token_decrypt(uid, bid, value):
    parts = str(value).split(":", 2)
    if len(parts) != 3 or parts[0] != "R1":
        raise ValueError("فرمت توکن رمزنگاری‌شده معتبر نیست")
    aad = f"niro-rep:{int(uid)}:{str(bid)}".encode()
    raw = vault.aes.decrypt(
        bytes.fromhex(parts[1]),
        bytes.fromhex(parts[2]),
        aad
    )
    return raw.decode("utf-8")

rep_store = JStore("representatives.json", {})
REPS = rep_store.data                 # token ciphertext only; never plaintext

agency_settings_store = JStore("agency_settings.json", {"display_price": 0})
AGENCY_SETTINGS = agency_settings_store.data
AGENCY_LOCK = asyncio.Lock()
REP_RUN = {}                           # bot_id -> subprocess info (full isolated NIRO instance)
STEP, TEMP, LOCKS = {}, {}, {}
AUTH_ERRS = tuple(getattr(errors, n) for n in (
    "AuthKeyUnregistered", "UserDeactivated", "UserDeactivatedBan", "SessionRevoked", "SessionExpired",
    "AuthKeyInvalid") if hasattr(errors, n))

M_ACT, M_ACC, M_MNG = "✅ فعالسازی سلف", "👤 حساب کاربری", "⚙️ مدیریت سلف"
M_BUY, M_HELP, M_FREE, M_ADM = "💎 خرید الماس", "🆘 راهنما و پشتیبانی", "🎁 الماس رایگان", "👑 پنل مدیریت"
M_GAMES, M_GROUP, M_REP = "🎮 بازی‌ها", "👥 گروه بازی", "🔗 اتصال ربات من"

def main_kb(uid):
    rows = []
    if not REP_CHILD_MODE and WEBAPP_URL:
        rows.append([B("✨ باز کردن NIRO Mini App", style="primary",
                        manager_key="webapp:main",
                        web_app={"url": WEBAPP_URL})])

    rows += [
        [B(M_ACT, "m:activate", "success")],
        [B(M_ACC, "m:account", "primary"), B(M_MNG, "m:manage", "primary")],
        [B(M_BUY, "m:buy", "primary")],
        [B(M_HELP, "m:help", "primary"), B(M_FREE, "m:free", "primary")],
        [B(M_GAMES, "m:games", "success"), B(M_GROUP, "m:group", "primary")]
    ]

    if not REP_CHILD_MODE:
        rows.append([B(M_REP, "m:rep", "success")])

    for x in custom_children(""):
        title = x.get("title", "دکمه")[:60]
        if x.get("type") == "url":
            rows.append([B(title, url=x.get("value", ""))])
        else:
            rows.append([B(title, f"m:custom:{x['id']}", "primary")])
    if is_admin(uid):
        rows.append([B(M_ADM, "m:admin", "danger")])

    return IK(*rows)


def custom_children(parent=""):
    return [x for x in CFG.get("custom_buttons", [])
            if str(x.get("parent", "")) == str(parent or "") and x.get("on", True)]

def custom_find(cid):
    return next((x for x in CFG.get("custom_buttons", [])
                 if str(x.get("id")) == str(cid)), None)

async def custom_open(uid, cid):
    if cid == "back":
        return await send(uid, "🌟 <b>منوی اصلی NIRO</b>", main_kb(uid))
    item = custom_find(cid)
    if not item or not item.get("on", True):
        return await send(uid, "این بخش در دسترس نیست.", main_kb(uid))
    if item.get("type") == "text":
        return await send(uid, item.get("value", "")[:4000],
                          IK([B("🔙 منوی اصلی", "m:custom:back", "danger")]))
    if item.get("type") == "url":
        return await send(uid, f"🔗 <b>{h(item.get('title', 'لینک'))}</b>",
                          IK([B("🌐 باز کردن لینک", url=item.get("value", ""))],
                             [B("🔙 منوی اصلی", "m:custom:back", "danger")]))
    rows = []
    for child in custom_children(item["id"]):
        title = child.get("title", "دکمه")[:60]
        if child.get("type") == "url":
            rows.append([B(title, url=child.get("value", ""))])
        else:
            rows.append([B(title, f"m:custom:{child['id']}", "primary")])
    rows.append([B("🔙 منوی اصلی", "m:custom:back", "danger")])
    return await send(uid, f"📂 <b>{h(item.get('title', 'زیرمنو'))}</b>\nیک گزینه را انتخاب کنید:", IK(*rows))

def ensure_user(frm, ref=None):
    k = str(frm["id"])
    u = USERS.get(k)
    new = u is None
    if new:
        u = USERS[k] = {"id": frm["id"], "d": CFG["start_bal"], "sb": True, "ref": None, "refs": 0,
                        "ban": False, "t": now(), "daily": 0}
    u["name"], u["un"] = frm.get("first_name", ""), frm.get("username", "")
    users_store.mark()
    return u, new

def mask_phone(p):
    d = re.sub(r"\D", "", p)
    return f"+{d[:2]}{'*' * max(0, len(d) - 4)}{d[-2:]}"

async def delete_msg(m):
    try:
        await bot.call("deleteMessage", chat_id=m["chat"]["id"], message_id=m["message_id"])
    except Exception:
        pass

async def missing_chans(uid):
    """کانال‌هایی که کاربر هنوز عضوشان نشده."""
    if not CFG["force_join"] or is_admin(uid):
        return []
    out = []
    for ch in CFG["force_chans"]:
        try:
            r = await bot.call("getChatMember", chat_id="@" + ch, user_id=uid)
            if r["status"] not in ("creator", "administrator", "member", "restricted"):
                out.append(ch)
        except Exception as e:
            log.warning("join check %s: %s", ch, e)
    return out

async def send_join(uid, missing):
    rows = [[B(f"📢 {ch}", url=f"https://t.me/{ch}", style="primary")] for ch in missing]
    rows.append([B("✅ عضو شدم", "u:chk", "success")])
    await send(uid, "📢 برای استفاده از ربات ابتدا در کانال‌های زیر عضو شوید، سپس «عضو شدم» را بزنید.",
               IK(*rows))

async def show_menu(uid):
    text = (
        "💎 <b>به NIRO خوش آمدید</b> 💎\n\n"
        "✨ دنیای امکانات ویژه، مدیریت هوشمند و خدمات VIP!\n\n"
        "👑 <b>NIRO | PREMIUM EXPERIENCE</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "💠 فعال‌سازی و مدیریت سلف\n"
        "💎 مشاهده و افزایش موجودی الماس\n"
        "🎁 دریافت الماس رایگان و دعوت دوستان\n"
        "🎮 دسترسی به بازی‌ها و سرگرمی‌ها\n"
        "🤖 مدیریت ربات‌های نمایندگی\n"
        "⚙️ امکانات ویژه و حرفه‌ای\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "🔐 امنیت، سرعت و امکانات هوشمند\n\n"
        "🌟 برای شروع، یکی از دکمه‌های پنل زیر را انتخاب کنید.\n\n"
        "<b>NIRO — فراتر از یک ربات!</b>"
    )
    await send(uid, text, main_kb(uid), photo=await ph_menu(uid))

def self_status(uid):
    s = SELFS.get(str(uid))
    if not s:
        return "غیرفعال ❌"
    if s["expire"] <= now():
        return "منقضی شده ⌛️"
    return ("فعال ✅" if uid in RUN else "خاموش ⏹") + f" ({fmt_remaining(s['expire'])})"

async def cleanup_temp(uid):
    t = TEMP.pop(uid, None)
    if t:
        try:
            await t["cl"].disconnect()
        except Exception:
            pass

# ---------- self lifecycle ----------
async def start_self(uid):
    key = str(uid)
    if uid in RUN:
        return True, ""
    try:
        blob = vault.get(uid)
    except Exception as e:
        log.error("vault read %s: %s", uid, e)
        return False, "سشن قابل خواندن نیست"
    r = SelfRunner(uid, blob["s"])
    try:
        await r.start()
    except AUTH_ERRS:
        await r.stop()
        SELFS[key]["active"] = False
        selfs_store.mark()
        return False, "سشن باطل شده؛ دوباره فعالسازی کنید"
    except Exception as e:
        await r.stop()
        log.warning("start_self %s: %s", uid, e)
        return False, "خطا در اجرای سلف"
    RUN[uid] = r
    SELFS[key]["active"] = True
    selfs_store.mark()
    return True, ""

async def stop_self(uid):
    r = RUN.pop(uid, None)
    if r:
        await r.stop()
    if str(uid) in SELFS:
        SELFS[str(uid)]["active"] = False
        selfs_store.mark()

async def drop_self(uid):
    await stop_self(uid)
    vault.delete(uid)
    SELFS.pop(str(uid), None)
    selfs_store.mark()

# ---------- menu actions ----------
async def act_account(uid):
    u = USERS[str(uid)]
    phone = SELFS.get(str(uid), {}).get("phone", "—")
    t = (f"👤 <b>حساب کاربری</b>\n\n🆔 آیدی : <code>{uid}</code>\n📱 شماره : {h(phone)}\n"
         f"💎 موجودی : <b>{u['d']}</b> الماس\n⏳ سلف : {self_status(uid)}")
    await menu_send(uid, t, IK(
        [B("💎 انتقال الماس", "u:tr", "primary")],
        [B("🔙 بازگشت", "u:back", "danger")]
    ))

async def act_activate(uid):
    u, meta, cost = USERS[str(uid)], SELFS.get(str(uid)), CFG["cost"]
    if meta and meta["expire"] > now() and vault.exists(uid):
        if uid not in RUN:
            ok, err = await start_self(uid)
            if not ok:
                return await menu_send(uid, "❌ " + err, main_kb(uid))
        return await menu_send(uid, f"✅ سلف شما فعال است.\n⏳ {fmt_remaining(meta['expire'])}\nدر Saved Messages بنویسید: <b>پنل</b>", main_kb(uid))
    if u["d"] < cost:
        return await menu_send(uid, f"❌ موجودی کافی نیست. هزینه: <b>{cost}</b> الماس | موجودی: <b>{u['d']}</b>",
                          IK([B("💎 خرید الماس", "u:buy", "primary"), B("🎁 الماس رایگان", "u:free", "success")]))
    if meta and vault.exists(uid):
        return await send(uid, f"♻️ سشن شما ذخیره است. با <b>{cost}</b> الماس سلف دوباره فعال شود؟",
                          IK([B("✅ تایید و فعالسازی", "u:s:rn", "success"), B("❌ انصراف", "u:cancel", "danger")]))
    STEP[uid] = {"n": "act_phone"}
    await send(uid, "📱 برای ورود، با دکمهٔ زیر شمارهٔ خودتان را ارسال کنید.\n"
                    "🔐 سشن با رمزنگاری AES-256 ذخیره می‌شود و رمز دومرحله‌ای ذخیره نمی‌شود.",
               {"keyboard": [[B("📲 ارسال شماره من", style="success", request_contact=True)],
                             [B("❌ انصراف", style="danger")]], "resize_keyboard": True, "one_time_keyboard": True})

async def act_manage(uid):
    meta = SELFS.get(str(uid))
    if not meta:
        return await menu_send(uid, "سلفی ندارید. ابتدا «فعالسازی سلف» را بزنید.",
                               IK([B("🔙 بازگشت", "u:back", "danger")]))
    run = uid in RUN
    await menu_send(uid, f"⚙️ <b>مدیریت سلف</b>\n📱 {h(meta.get('phone', '—'))}\n⏳ {self_status(uid)}",
        IK(
            [B("⏹ خاموش کردن" if run else "▶️ روشن کردن",
               "u:s:" + ("off" if run else "on"),
               "danger" if run else "success")],
            [B("🔄 ری‌استارت", "u:s:rs", "primary"),
             B(f"♻️ تمدید ({CFG['cost']} 💎)", "u:s:rn", "success")],
            [B("📖 راهنما", "u:s:help", "primary"),
             B("🗑 حذف سلف", "u:s:del", "danger")],
            [B("🔙 بازگشت", "u:back", "danger")]
        ))

async def act_buy(uid):
    rows = [[B("📤 ارسال رسید پرداخت", "u:rcpt", "success")]]
    if CFG["support"]:
        rows.append([B("🛟 پشتیبانی", url=f"https://t.me/{CFG['support']}", style="primary")])
    rows.append([B("🔙 بازگشت", "u:back", "danger")])
    await menu_send(uid, CFG["buy_text"], IK(*rows))

async def act_help(uid):
    rows = []
    if CFG["support"]:
        rows.append([B("🛟 پشتیبانی", url=f"https://t.me/{CFG['support']}", style="primary")])
    rows.append([B("🔙 بازگشت", "u:back", "danger")])
    await menu_send(uid, CFG["help_text"], IK(*rows))

async def act_free(uid):
    u = USERS[str(uid)]
    link = f"https://t.me/{BOT['username']}?start=ref_{uid}"
    await menu_send(uid,
        f"🎁 <b>الماس رایگان</b>\n\nبا هر دعوت <b>{CFG['ref_reward']}</b> الماس بگیرید.\n"
        f"👥 دعوت‌های شما: {u['refs']}\n🔗 لینک شما:\n<code>{link}</code>",
        IK(
            [B(f"🎁 جایزه روزانه ({CFG['daily']} 💎)", "u:daily", "success")],
            [B("🔙 بازگشت", "u:back", "danger")]
        ))

async def act_games(uid):
    rows = []
    if GAME_GROUP_LINK:
        rows.append([B("🎲 ورود به گروه و بازی شرطی", url=GAME_GROUP_LINK, style="success")])
    rows.append([B("📋 قوانین بازی", "u:games:rules", "primary")])
    rows.append([B("🔙 بازگشت", "u:back", "danger")])
    await menu_send(uid,
        "🎮 <b>بخش بازی‌های NIRO</b>\n\nدر گروه رسمی می‌توانید بازی شرطی و مینی‌گیم‌های تاس، سنگ‌کاغذقیچی، حدس عدد و دوز را انجام دهید. دستورها: تاس 20، سنگ 20، حدس 20، دوز 20 و بازی‌ها برای دیدن قوانین.",
        IK(*rows))

async def act_group(uid):
    if not GAME_GROUP_LINK:
        return await menu_send(uid,
            "⚠️ لینک گروه هنوز در تنظیمات Railway ثبت نشده است.",
            IK([B("🔙 بازگشت", "u:back", "danger")]))
    await menu_send(uid, "👥 <b>گروه رسمی بازی</b>\nبرای ورود روی دکمه زیر بزنید.",
        IK(
            [B("🚪 ورود به گروه بازی", url=GAME_GROUP_LINK, style="success")],
            [B("🔙 بازگشت", "u:back", "primary")]
        ))


async def act_rep(uid):
    if REP_CHILD_MODE:
        return await menu_send(uid, "⛔ اتصال ربات دیگر از این ربات غیرفعال است.",
                               IK([B("🔙 بازگشت", "u:back", "danger")]))
    owned = [r for r in REPS.values() if int(r.get("owner", 0)) == uid]
    rows = [[B(f"🤖 @{r.get('username','bot')} • {'فعال 🟢' if r.get('running') else 'خاموش 🔴'}",
               f"rep:m:{r['id']}", "primary")] for r in owned[:8]]
    rows.append([B("➕ اتصال ربات جدید", "u:rep:new", "success")])
    rows.append([B("🔙 منوی اصلی", "u:back", "danger")])
    return await menu_send(uid,
        "🔗 <b>اتصال ربات شخصی شما</b>\n\n"
        f"💎 هزینه ثبت هر نمایندگی: <b>{REP_PRICE:,} الماس</b>\n"
        "برای ثبت ربات جدید، دکمه اتصال را بزنید و خرید را تأیید کنید.",
        IK(*rows))


async def rep_begin(uid):
    if REP_CHILD_MODE:
        return await send(uid, "⛔ اتصال ربات دیگر از این ربات غیرفعال است.", main_kb(uid))
    balance = int(USERS[str(uid)].get("d", 0))
    if balance < REP_PRICE:
        return await send(
            uid,
            f"❌ الماس کافی ندارید.\n"
            f"💎 هزینه نمایندگی: {REP_PRICE:,}\n"
            f"💎 موجودی شما: {balance:,}\n"
            f"کمبود: {REP_PRICE - balance:,} الماس",
            IK([B("💎 خرید الماس", "u:buy", "success")],
               [B("🔙 بازگشت", "u:rep:list", "danger")])
        )
    return await send(
        uid,
        f"🤖 <b>خرید و اتصال نمایندگی</b>\n\n"
        f"💎 هزینه: <b>{REP_PRICE:,} الماس</b>\n"
        f"💎 موجودی فعلی: <b>{balance:,} الماس</b>\n\n"
        "پس از تأیید، توکن ربات را از BotFather دریافت می‌کنیم. "
        "الماس فقط پس از اتصال و اجرای موفق ربات کسر می‌شود.",
        IK([B("✅ تأیید و ادامه", "u:rep:confirm", "success")],
           [B("❌ انصراف", "u:rep:list", "danger")])
    )


async def rep_add_token(uid, m, text):
    STEP.pop(uid, None)
    await delete_msg(m)

    token = text.strip()
    if not re.fullmatch(r"\d{5,}:[A-Za-z0-9_-]{20,}", token):
        return await send(uid, "❌ قالب توکن درست نیست. دوباره تلاش کنید.", main_kb(uid))

    if int(USERS[str(uid)].get("d", 0)) < REP_PRICE:
        return await send(uid, "❌ موجودی الماس شما برای خرید نمایندگی کافی نیست.", main_kb(uid))

    test = BotAPI(token)
    try:
        me = await test.call("getMe")
    except Exception:
        return await send(uid, "❌ توکن معتبر نیست یا تلگرام پاسخ نداد.", main_kb(uid))
    finally:
        if test.sess and not test.sess.closed:
            await test.sess.close()

    bid = str(me["id"])
    if bid in REPS:
        return await send(uid, "⚠️ این ربات قبلاً ثبت شده است.", main_kb(uid))

    REPS[bid] = {
        "id": bid, "owner": uid,
        "username": me.get("username", ""),
        "name": me.get("first_name", ""),
        "enc": rep_token_encrypt(uid, bid, token),
        "running": False, "created": now()
    }
    rep_store.mark()

    try:
        await start_rep(bid)
    except Exception as e:
        log.warning("connected bot start %s failed: %s", bid, e)
        try:
            await stop_rep(bid)
        except Exception:
            pass
        REPS.pop(bid, None)
        rep_store.mark()
        return await send(
            uid,
            "❌ اتصال یا اجرای ربات ناموفق بود.\n"
            "هیچ الماسی کسر نشد؛ لطفاً توکن و تنظیمات ربات را بررسی کنید.",
            main_kb(uid)
        )

    # بررسی دوباره موجودی پس از اجرای ربات
    if int(USERS[str(uid)].get("d", 0)) < REP_PRICE:
        try:
            await stop_rep(bid)
        except Exception:
            pass
        REPS.pop(bid, None)
        rep_store.mark()
        return await send(
            uid,
            "❌ موجودی الماس در زمان اتصال کافی نبود. "
            "ربات ثبت نشد و هیچ الماسی کسر نشد.",
            main_kb(uid)
        )

    USERS[str(uid)]["d"] -= REP_PRICE
    users_store.mark()

    REPS[bid]["running"] = True
    rep_store.mark()

    await send(
        uid,
        f"🎉 <b>اتصال نمایندگی موفق شد</b>\n"
        f"🤖 @{h(me.get('username',''))}\n"
        f"🟢 ربات با موفقیت اجرا شد.\n"
        f"💎 الماس کسرشده: {REP_PRICE:,}\n"
        f"💎 موجودی باقی‌مانده: {USERS[str(uid)]['d']:,}",
        main_kb(uid)
    )


async def rep_panel(uid, bid):
    r = REPS.get(str(bid))
    if not r or int(r.get("owner", 0)) != uid:
        return await safe_send(uid, "⛔ این ربات متعلق به شما نیست.")
    item = REP_RUN.get(str(bid))
    running = bool(item and item.get("process") and item["process"].poll() is None)
    kb = IK([B("⏹ توقف" if running else "▶️ اجرا", f"rep:{'stop' if running else 'start'}:{bid}", "danger" if running else "success")],
            [B("🗑 حذف از سیستم", f"rep:confirmdel:{bid}", "danger")],
            [B("🔙 بازگشت", "u:rep:list", "primary")])
    await menu_send(uid, f"🤖 <b>@{h(r.get('display_username') or r.get('username',''))}</b>\n🆔 <code>{bid}</code>\nوضعیت: {'فعال 🟢' if running else 'خاموش 🔴'}\nتوکن ذخیره‌شده: رمزنگاری AES-256-GCM", kb)

# کلیدهای منو با restyle ذخیره می‌شوند، چون متن دکمه‌ها هم همان‌طور ارسال می‌شود
MENU_ACTIONS = {restyle(k): v for k, v in {
    M_ACT: act_activate, M_ACC: act_account, M_MNG: act_manage,
    M_BUY: act_buy, M_HELP: act_help, M_FREE: act_free,
    M_GAMES: act_games, M_GROUP: act_group, M_REP: act_rep}.items()}

# ---------- login flow ----------
async def begin_login(uid, phone):
    await cleanup_temp(uid)
    cl = Client(f"t{uid}", api_id=API_ID, api_hash=API_HASH, in_memory=True)
    try:
        await cl.connect()
        sent = await cl.send_code(phone)
    except errors.PhoneNumberInvalid:
        STEP.pop(uid, None)
        return await send(uid, "❌ شماره نامعتبر است", main_kb(uid))
    except errors.FloodWait as e:
        STEP.pop(uid, None)
        return await send(uid, f"⏳ محدودیت تلگرام؛ {e.value} ثانیه بعد تلاش کنید", main_kb(uid))
    except Exception as e:
        log.warning("send_code: %s", e)
        STEP.pop(uid, None)
        try:
            await cl.disconnect()
        except Exception:
            pass
        return await send(uid, "❌ اتصال ناموفق بود؛ دوباره تلاش کنید", main_kb(uid))
    TEMP[uid] = {"cl": cl, "phone": phone, "hash": sent.phone_code_hash, "t": now()}
    STEP[uid] = {"n": "act_code"}
    await send(uid, "✅ کد ارسال شد. کد ۵ رقمی را <b>با نقطه</b> بفرستید:\n<code>1.2.3.4.5</code>\n"
                    "(ارسال بدون نقطه باعث باطل شدن کد توسط تلگرام می‌شود)", main_kb(uid))

async def finish_login(uid):
    t = TEMP.pop(uid, None)
    STEP.pop(uid, None)
    if not t:
        return
    cl, u = t["cl"], USERS[str(uid)]
    try:
        ss = await cl.export_session_string()
        await cl.disconnect()
    except Exception as e:
        log.warning("export session: %s", e)
        return await send(uid, "❌ خطا در ذخیره سشن", main_kb(uid))
    if u["d"] < CFG["cost"]:
        return await send(uid, "❌ موجودی کافی نیست", main_kb(uid))
    vault.put(uid, {"s": ss, "p": t["phone"]})
    u["d"] -= CFG["cost"]
    SELFS[str(uid)] = {"expire": now() + CFG["days"] * 86400, "active": False, "phone": mask_phone(t["phone"]),
                       "name": "", "cfg": {}, "warned": False}
    selfs_store.mark()
    users_store.mark()
    ok, err = await start_self(uid)
    if ok:
        await send(uid, f"🎉 سلف فعال شد! مدت: {CFG['days']} روز\n\nدر <b>Saved Messages</b> کلمهٔ <b>پنل</b> را بفرستید.", main_kb(uid))
    else:
        u["d"] += CFG["cost"]
        await drop_self(uid)
        await send(uid, f"❌ {err}. الماس برگشت داده شد.", main_kb(uid))

async def on_step(uid, m, text, st):
    n = st["n"]
    if text in ("❌ انصراف", "/cancel"):
        STEP.pop(uid, None)
        await cleanup_temp(uid)
        return await send(uid, "لغو شد.", main_kb(uid))
    if n == "rep_token":
        return await rep_add_token(uid, m, text)
    if n == "act_phone":
        c = m.get("contact")
        if not c or c.get("user_id") != uid:
            return await send(uid, "⚠️ فقط با دکمهٔ «ارسال شماره من» شمارهٔ خودتان را بفرستید")
        return await begin_login(uid, "+" + re.sub(r"\D", "", c["phone_number"]))
    if n in ("act_code", "act_pass"):
        t = TEMP.get(uid)
        await delete_msg(m)
        if not t:
            STEP.pop(uid, None)
            return await send(uid, "⏳ نشست ورود منقضی شد؛ دوباره فعالسازی بزنید", main_kb(uid))
        try:
            if n == "act_code":
                digits = re.sub(r"\D", "", text)
                if len(digits) not in (5, 6):
                    return await send(uid, "⚠️ کد ورود باید ۵ یا ۶ رقم باشد؛ مثال: <code>1.2.3.4.5.6</code>")
                await t["cl"].sign_in(t["phone"], t["hash"], digits)
            else:
                await t["cl"].check_password(text)
        except errors.SessionPasswordNeeded:
            STEP[uid] = {"n": "act_pass"}
            return await send(uid, "🔑 رمز تأیید دومرحله‌ای را بفرستید (پیام شما بلافاصله حذف می‌شود):")
        except errors.PhoneCodeInvalid:
            return await send(uid, "❌ کد اشتباه است، دوباره بفرستید")
        except errors.PasswordHashInvalid:
            return await send(uid, "❌ رمز اشتباه است، دوباره بفرستید")
        except (errors.PhoneCodeExpired, errors.BadRequest) as e:
            await cleanup_temp(uid)
            STEP.pop(uid, None)
            return await send(uid, f"⌛️ کد منقضی شد ({type(e).__name__}). دوباره فعالسازی بزنید", main_kb(uid))
        except errors.FloodWait as e:
            return await send(uid, f"⏳ {e.value} ثانیه صبر کنید")
        return await finish_login(uid)
    if n == "tr_id":
        if not text.isdigit() or text not in USERS or int(text) == uid:
            return await send(uid, "❌ کاربر پیدا نشد (باید قبلاً ربات را استارت کرده باشد)")
        STEP[uid] = {"n": "tr_amt", "to": text}
        return await send(uid, f"💎 تعداد الماس (موجودی: {USERS[str(uid)]['d']}):")
    if n == "tr_amt":
        u, to = USERS[str(uid)], st["to"]
        if not text.isdigit() or not (0 < int(text) <= u["d"]):
            return await send(uid, "❌ مقدار نامعتبر یا بیشتر از موجودی")
        a = int(text)
        u["d"] -= a
        USERS[to]["d"] += a
        users_store.mark()
        STEP.pop(uid, None)
        await send(uid, f"✅ {a} الماس منتقل شد.", main_kb(uid))
        return await safe_send(int(to), f"💎 {a} الماس از طرف <code>{uid}</code> دریافت کردید.")
    if n == "receipt":
        STEP.pop(uid, None)
        for o in {*ENV_OWNERS, *CFG["owners"]}:
            try:
                await bot.call("copyMessage", chat_id=o, from_chat_id=uid, message_id=m["message_id"])
                await send(o, f"🧾 رسید از <a href='tg://user?id={uid}'>{h(USERS[str(uid)].get('name', ''))}</a> (<code>{uid}</code>)",
                           IK([B("✅ تایید و شارژ", f"a:rc:{uid}", "success"), B("❌ رد", f"a:rr:{uid}", "danger")]))
            except Exception as e:
                log.info("receipt fwd: %s", e)
        return await send(uid, "✅ رسید ارسال شد؛ پس از بررسی الماس شارژ می‌شود.", main_kb(uid))
    if is_admin(uid):
        return await admin_step(uid, m, text, st)
    STEP.pop(uid, None)

async def user_cb(cb, uid, parts):
    """callbackهای پیام‌های ربات (u:...)"""
    act, u = parts[1], USERS[str(uid)]
    msg = cb["message"]
    chat = msg["chat"]["id"]
    if act == "rep" and len(parts) > 2:
        if REP_CHILD_MODE:
            return await send(chat, "⛔ این قابلیت در ربات نمایندگی غیرفعال است.", main_kb(uid))
        sub = parts[2]
        if sub == "new": return await rep_begin(uid)
        if sub == "confirm":
            balance = int(u.get("d", 0))
            if balance < REP_PRICE:
                return await send(chat, f"❌ الماس کافی ندارید.\nهزینه: {REP_PRICE:,}\nموجودی: {balance:,}\nکمبود: {REP_PRICE - balance:,}", IK([B("💎 خرید الماس", "u:buy", "success")], [B("🔙 بازگشت", "u:rep:list", "danger")]))
            STEP[uid] = {"n": "rep_token"}
            return await send(chat, "🔐 توکن ربات را از BotFather ارسال کنید.\nتوکن پس از دریافت حذف و رمزنگاری می‌شود.\nلغو: /cancel", main_kb(uid))
        if sub == "list": return await act_rep(uid)
        if sub == "games": return await act_games(uid)
    if act == "games" and len(parts) > 2 and parts[2] == "rules":
        return await send(chat, "📜 <b>قوانین بازی</b>\nشرط فقط با موجودی کافی ثبت می‌شود. برای مشاهده و انجام بازی به گروه رسمی مراجعه کنید.", IK([B("👥 گروه بازی", url=GAME_GROUP_LINK, style="success")]) if GAME_GROUP_LINK else None)
    if act == "back" or act == "cancel":
        STEP.pop(uid, None)
        return await menu_send(
            uid,
            "🌟 <b>به ربات سلف‌ساز خوش آمدید</b>\nاز دکمه‌های زیر استفاده کنید 👇",
            main_kb(uid)
        )
    if act == "chk":
        if not await missing_chans(uid):
            await delete_msg(msg)
            return await show_menu(uid)
        return await bot.call("answerCallbackQuery", callback_query_id=cb["id"],
                              text="❌ هنوز در همهٔ کانال‌ها عضو نشده‌اید", show_alert=True)
    if act == "tr":
        STEP[uid] = {"n": "tr_id"}
        return await send(chat, "🆔 آیدی عددی گیرنده را بفرستید:")
    if act == "buy":
        return await act_buy(uid)
    if act == "free":
        return await act_free(uid)
    if act == "rcpt":
        STEP[uid] = {"n": "receipt"}
        return await send(chat, "📤 تصویر یا متن رسید را بفرستید:")
    if act == "daily":
        if now() - u["daily"] < 86400:
            return await bot.call("answerCallbackQuery", callback_query_id=cb["id"],
                                  text=f"⏳ {fmt_remaining(u['daily'] + 86400)} دیگر", show_alert=True)
        u["daily"], u["d"] = now(), u["d"] + CFG["daily"]
        users_store.mark()
        return await bot.call("answerCallbackQuery", callback_query_id=cb["id"], text=f"🎁 {CFG['daily']} الماس اضافه شد", show_alert=True)
    if act == "s" and len(parts) > 2:
        sub, meta = parts[2], SELFS.get(str(uid))
        if sub == "help":
            return await send(chat, CFG["help_text"])
        if not meta:
            return await send(chat, "سلفی ندارید.")
        if sub == "off":
            await stop_self(uid)
        elif sub in ("on", "rs"):
            if meta["expire"] <= now():
                return await send(chat, "⌛️ اشتراک منقضی شده؛ تمدید کنید.")
            await stop_self(uid)
            ok, err = await start_self(uid)
            if not ok:
                return await send(chat, "❌ " + err)
        elif sub == "rn":
            if u["d"] < CFG["cost"]:
                return await send(chat, "❌ موجودی کافی نیست")
            u["d"] -= CFG["cost"]
            meta["expire"] = max(meta["expire"], now()) + CFG["days"] * 86400
            meta["warned"] = False
            users_store.mark()
            selfs_store.mark()
            if uid not in RUN:
                ok, err = await start_self(uid)
                if not ok:
                    u["d"] += CFG["cost"]
                    return await send(chat, "❌ " + err)
            await send(chat, f"✅ تمدید شد: {fmt_remaining(meta['expire'])}")
        elif sub == "del":
            return await send(chat, "⚠️ حذف قطعی سلف و سشن؟ (الماس برنمی‌گردد)",
                              IK([B("🗑 بله، حذف شود", "u:s:del2", "danger"), B("❌ لغو", "u:cancel", "primary")]))
        elif sub == "del2":
            await drop_self(uid)
            return await send(chat, "🗑 سلف و سشن حذف شد.", main_kb(uid))
        await delete_msg(msg)
        return await act_manage(uid)

# ============================ Admin panel =======================
async def edit(cb, text, kb=None):
    msg = cb["message"]
    kw = dict(chat_id=msg["chat"]["id"], message_id=msg["message_id"], parse_mode="HTML", reply_markup=kb)
    try:
        await bot.call("editMessageText", text=text, link_preview_options={"is_disabled": True}, **kw)
    except TgError as e:
        if "not modified" in e.desc:
            return
        try:
            await bot.call("editMessageCaption", caption=text, **kw)
        except TgError:
            await send(msg["chat"]["id"], text, kb)

BACK = [B("🔙 پنل مدیریت", "a:home", "danger")]

def _bm_keys():
    return list(BUTTON_REGISTRY.keys())

def adm_bm(page=0):
    keys = _bm_keys()
    page_size = 8
    total = len(keys)
    pages = max(1, (total + page_size - 1) // page_size)
    page = max(0, min(int(page), pages - 1))
    rows = []

    for i in range(page * page_size, min(total, (page + 1) * page_size)):
        key = keys[i]
        base = BUTTON_REGISTRY.get(key, {})
        cfg = CFG.get("button_manager", {}).get(key, {})
        name = cfg.get("text", base.get("text", "دکمه"))
        status = "✅" if cfg.get("on", True) else "🚫"
        rows.append([B(f"{status} {str(name)[:35]}", f"a:bmi:{i}", cfg.get("style", base.get("style", "primary")))])

    nav = []
    if page > 0:
        nav.append(B("⬅️ قبلی", f"a:bm:{page-1}", "primary"))
    nav.append(B(f"صفحه {page+1}/{pages}", "a:bm:0", "success"))
    if page + 1 < pages:
        nav.append(B("بعدی ➡️", f"a:bm:{page+1}", "primary"))
    rows.append(nav)
    rows.append([B("🔄 بروزرسانی فهرست", f"a:bm:{page}", "success")])
    rows.append([B("🔙 پنل مدیریت", "a:home", "danger")])

    return (
        f"🎛 <b>مدیریت مرکزی دکمه‌ها</b>\n"
        f"دکمه‌های شناسایی‌شده: <b>{total}</b>\n"
        "یک دکمه را برای ویرایش انتخاب کنید.",
        IK(*rows)
    )

def adm_bm_item(index):
    keys = _bm_keys()
    if not 0 <= index < len(keys):
        return adm_bm()
    key = keys[index]
    base = BUTTON_REGISTRY.get(key, {})
    cfg = CFG.get("button_manager", {}).get(key, {})
    name = cfg.get("text", base.get("text", "دکمه"))
    style = cfg.get("style", base.get("style", "primary"))
    enabled = cfg.get("on", True)
    color_names = {
        "primary": "🔵 آبی",
        "success": "🟢 سبز",
        "danger": "🔴 قرمز"
    }
    return (
        f"🎛 <b>ویرایش دکمه</b>\n\n"
        f"نام: {h(str(name))}\n"
        f"رنگ: {color_names.get(style, '🔵 آبی')}\n"
        f"وضعیت: {'روشن ✅' if enabled else 'خاموش 🚫'}\n"
        f"شناسه: <code>{h(str(key)[:100])}</code>",
        IK(
            [B("✏️ تغییر نام", f"a:bmn:{index}", "primary")],
            [B("🎨 تغییر رنگ", f"a:bmc:{index}", "success")],
            [B("🔘 روشن / خاموش", f"a:bmt:{index}", "danger")],
            [B("🔙 فهرست دکمه‌ها", "a:bm:0", "primary")]
        )
    )

def adm_home():
    return "👑 <b>پنل مدیریت پیشرفته</b>", IK(
        [B("📊 آمار", "a:stats", "primary"), B("📢 ارسال همگانی", "a:bc", "primary")],
        [B("🖼 جایگزین عکس منو", "a:ph:menu", "success"), B("🖼 جایگزین عکس پنل", "a:ph:panel", "success")],
        [B("📢 کانال‌های جوین اجباری", "a:fc", "primary")],
        [B("🎛 مدیریت تمام دکمه‌های ربات", "a:bm:0", "success")],
        [B("🎛 مدیریت دکمه‌های پنل", "a:pb", "primary")],
        [B("🎨 ظاهر پنل سلف", "a:pa", "success")],
        [B("🧩 سازنده منوی سفارشی", "a:cm", "success")],
        [B("💎 الماس", "a:dm", "primary"), B("🚫 بن / آنبن", "a:ban", "primary")],
        [B("🧩 مدیریت سلف‌ها", "a:sl:0", "primary")],
        [B("⚙️ تنظیمات", "a:st", "primary"), B("👥 ادمین‌ها", "a:ad", "primary")],
        [B("🔐 امنیت", "a:sec", "primary")],
        [B("🏆 چالش رفرال", "a:ch", "success")],
        [B("❌ بستن", "a:close", "danger")])

async def admin_home(uid):
    t, kb = adm_home()
    await send(uid, t, kb)

def adm_panel_appearance():
    title = h(str(CFG.get("panel_title", "✨ پنل سلف"))[:80])
    desc = h(str(CFG.get("panel_description", ""))[:250])
    return (
        "🎨 <b>ظاهر پنل سلف</b>\n\n"
        f"عنوان فعلی: {title}\n"
        f"توضیحات فعلی: {desc or '—'}",
        IK(
            [B("✏️ تغییر عنوان", "a:pas:title", "primary")],
            [B("📝 تغییر توضیحات", "a:pas:description", "primary")],
            [B("👁 پیش‌نمایش", "a:papreview", "success")],
            [B("♻️ بازنشانی متن‌ها", "a:pareset", "danger")],
            [B("🔙 پنل مدیریت", "a:home", "primary")]
        )
    )


def adm_pb():
    rows = [[B(("✅ " if CFG["panel"][k]["on"] else "🚫 ") + CFG["panel"][k]["t"], f"a:pbk:{k}", CFG["panel"][k]["s"])]
            for k in CFG["panel_order"] if k in CFG["panel"]]
    return "🎛 <b>مدیریت دکمه‌های پنل سلف</b>\nروی هر دکمه بزنید تا رنگ/نام/ترتیب/نمایش را کنترل کنید.", IK(
        *rows, [B("🔗 دکمه‌های لینکی", "a:pl", "primary")], BACK)

def adm_pbk(k):
    p = CFG["panel"][k]
    return (f"🎛 <b>{h(p['t'])}</b>\nوضعیت: {onoff(p['on'])}\nرنگ: {STYLE_NAME[p['s']]}"), IK(
        [B(f"نمایش: {onoff(p['on'])}", f"a:pbt:{k}", ok_style(p["on"])), B("🎨 تغییر رنگ", f"a:pbc:{k}", p["s"])],
        [B("✏️ تغییر نام", f"a:pbn:{k}", "primary"), B("⬆️", f"a:pbu:{k}", "primary"), B("⬇️", f"a:pbd:{k}", "primary")],
        [B("🔙 لیست دکمه‌ها", "a:pb", "danger")])

def adm_links():
    rows = [
        [B(f"✏️ {l['text'][:28]}", f"a:ple:{i}", "primary"),
         B("🗑 حذف", f"a:pld:{i}", "danger")]
        for i, l in enumerate(CFG["links"])
    ]
    return "🔗 <b>مدیریت لینک‌های زیر پنل</b>\nبرای ویرایش عنوان یا آدرس، روی عنوان بزنید.", IK(
        *rows, [B("➕ افزودن لینک", "a:pla", "success")],
        [B("🔙 لیست دکمه‌ها", "a:pb", "danger")])


def adm_custom():
    items = CFG.get("custom_buttons", [])
    rows = []
    for x in items:
        state = "🟢" if x.get("on", True) else "🔴"
        kind = {"menu":"📂", "url":"🔗", "text":"📝"}.get(x.get("type"), "🔘")
        rows.append([B(f"{state} {kind} {x.get('title','دکمه')[:30]}",
                       f"a:cmi:{x['id']}", "primary")])
    rows += [
        [B("➕ دکمه اصلی", "a:cma", "success")],
        [B("🔙 پنل مدیریت", "a:home", "danger")]
    ]
    return "🧩 <b>سازنده منوی سفارشی</b>\nدکمه را انتخاب یا مورد جدید اضافه کنید.", IK(*rows)

def adm_custom_item(cid):
    x = custom_find(cid)
    if not x:
        return "دکمه پیدا نشد.", IK([B("🔙 برگشت", "a:cm", "danger")])
    state = "فعال 🟢" if x.get("on", True) else "غیرفعال 🔴"
    rows = [
        [B("✏️ تغییر نام", f"a:cme:{cid}", "primary"),
         B("🔄 فعال/غیرفعال", f"a:cmt:{cid}", "success")]
    ]
    if x.get("type") == "menu":
        rows.append([B("📂 افزودن زیرمنو", f"a:cms:{cid}", "success")])
    rows += [
        [B("🗑 حذف", f"a:cmd:{cid}", "danger")],
        [B("🔙 برگشت", "a:cm", "primary")]
    ]
    return (f"🧩 <b>{h(x.get('title','دکمه'))}</b>\nنوع: {h(x.get('type','menu'))}\nوضعیت: {state}",
            IK(*rows))

def adm_fc():
    rows = [[B(f"🗑 @{ch}", f"a:fcd:{i}", "danger")] for i, ch in enumerate(CFG["force_chans"])]
    return "📢 <b>کانال‌های جوین اجباری</b>\n" + ("— خالی —" if not rows else "برای حذف روی کانال بزنید:"), IK(
        *rows, [B("➕ افزودن کانال", "a:fca", "success")], BACK)

SET_LABELS = {"cost": "💎 هزینه فعالسازی", "days": "📅 روز اشتراک", "ref_reward": "🎁 پاداش دعوت",
              "daily": "🎁 جایزه روزانه", "start_bal": "💎 الماس شروع کاربر جدید",
              "bet_fee": "💵 کارمزد شرط‌بندی (٪)", "channel": "🔗 کانال جوین",
              "support": "🛟 یوزرنیم پشتیبان", "buy_text": "🛒 متن خرید", "help_text": "📖 متن راهنما",
              "bad_words": "🚫 کلمات ممنوعه", "enemy_texts": "😡 متن‌های پیش‌فرض دشمن"}

def adm_settings():
    rows = [[B(f"{SET_LABELS[k]}: {CFG[k]}", f"a:sv:{k}", "primary")]
            for k in ("cost", "days", "ref_reward", "daily", "start_bal", "bet_fee")]
    rows += [[B(f"📢 جوین اجباری: {onoff(CFG['force_join'])}", "a:tg:force_join", ok_style(CFG["force_join"])),
              B(f"🔗 @{CFG['channel']}", "a:sv:channel", "primary")],
             [B(f"🔧 ربات: {onoff(CFG['bot_on'])}", "a:tg:bot_on", ok_style(CFG["bot_on"]))],
             [B("🛟 پشتیبان", "a:sv:support", "primary"), B("🛒 متن خرید", "a:sv:buy_text", "primary")],
             [B("📖 متن راهنما", "a:sv:help_text", "primary")],
             [B("🚫 کلمات ممنوعه", "a:sv:bad_words", "primary"), B("😡 متن دشمن", "a:sv:enemy_texts", "primary")]]
    return "⚙️ <b>تنظیمات ربات</b>", IK(*rows, BACK)

def apply_setting(key, text):
    if key in ("cost", "days", "ref_reward", "daily", "start_bal", "bet_fee"):
        if not text.isdigit():
            return False, "❌ عدد معتبر بفرستید"
        val = int(text)
        if key == "bet_fee" and val > 100:
            return False, "❌ کارمزد بین ۰ تا ۱۰۰ باشد"
        if val > 100000:
            return False, "❌ عدد خیلی بزرگ است"
        CFG[key] = val
    elif key in ("channel", "support"):
        CFG[key] = text.lstrip("@").strip()
    elif key in ("buy_text", "help_text"):
        CFG[key] = text
    elif key == "bad_words":
        CFG["bad_words"] = [w.strip() for w in re.split(r"[,\n،]", text) if w.strip()]
    elif key == "enemy_texts":
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        if any(has_bad_word(l) for l in lines):
            return False, "⛔ متن‌ها شامل الفاظ نامناسب است؛ برای امنیت اکانت‌ها مجاز نیست"
        CFG["enemy_texts"] = lines
    cfg_store.mark()
    return True, "✅ ذخیره شد"

async def broadcast(admin, mid):
    ok = fail = 0
    for k in list(USERS):
        try:
            await bot.call("copyMessage", chat_id=int(k), from_chat_id=admin, message_id=mid)
            ok += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    await safe_send(admin, f"📢 ارسال همگانی تمام شد\n✅ موفق: {ok}\n❌ ناموفق: {fail}")

def sl_page(page):
    items = sorted(SELFS.items(), key=lambda x: x[1]["expire"])
    chunk = items[page * 8:(page + 1) * 8]
    rows = [[B(f"{'🟢' if int(k) in RUN else '⚪️'} {k} | {max(0, (v['expire'] - now()) // 86400)}d", f"a:sd:{k}", "primary")]
            for k, v in chunk]
    nav = []
    if page > 0:
        nav.append(B("⬅️", f"a:sl:{page - 1}", "primary"))
    if (page + 1) * 8 < len(items):
        nav.append(B("➡️", f"a:sl:{page + 1}", "primary"))
    return f"🧩 <b>سلف‌ها</b> ({len(items)})", IK(*rows, nav, BACK)

def sd_page(k):
    v = SELFS[k]
    run = int(k) in RUN
    return (f"🧩 <b>سلف {k}</b>\n👤 {h(v.get('name', ''))}\n📱 {h(v.get('phone', ''))}\n⏳ {fmt_remaining(v['expire'])}\n"
            f"وضعیت: {'🟢 در حال اجرا' if run else '⚪️ متوقف'}"), IK(
        [B("➕ افزودن روز", f"a:sda:{k}", "success"), B("⏹ توقف" if run else "▶️ شروع", f"a:sdt:{k}", "danger" if run else "success")],
        [B("🗑 حذف کامل", f"a:sdx:{k}", "danger")], [B("🔙 لیست", "a:sl:0", "primary")])

def ad_page():
    admins = ", ".join(f"<code>{a}</code>" for a in CFG["admins"]) or "—"
    owners = ", ".join(f"<code>{o}</code>" for o in sorted(ENV_OWNERS | set(CFG["owners"])))
    return f"👥 <b>ادمین‌ها:</b> {admins}\n👑 <b>مالک‌ها:</b> {owners}", IK(
        [B("➕ ادمین", "a:ada", "success"), B("➖ ادمین", "a:add", "danger")],
        [B("➕ مالک", "a:owa", "success"), B("➖ مالک", "a:owd", "danger")], BACK)

def reps_admin_page(page=0):
    items = sorted(REPS.items(), key=lambda x: x[1].get("created", 0), reverse=True)
    chunk = items[page * 8:(page + 1) * 8]
    rows = [[B(f"{'🟢' if r.get('running') else '🔴'} @{r.get('display_username') or r.get('username','bot')} | {bid}", f"a:repd:{bid}", "primary")] for bid, r in chunk]
    nav = []
    if page > 0: nav.append(B("⬅️", f"a:reps:{page-1}", "primary"))
    if (page+1)*8 < len(items): nav.append(B("➡️", f"a:reps:{page+1}", "primary"))
    return f"🤖 <b>مدیریت نمایندگی‌ها</b> ({len(items)})\nیک نمایندگی را انتخاب کنید:", IK(*rows, nav, BACK)

def rep_admin_detail(bid):
    r = REPS.get(str(bid), {})
    if not r: return "نمایندگی پیدا نشد", IK(BACK)
    ch = r.get("force_channel", "") or "خاموش"
    grp = r.get("game_group", "") or "تنظیم نشده"
    owner = r.get("owner", "")
    label = r.get("display_username", "") or r.get("username", "")
    enabled = bool(r.get("enabled", True))
    return (f"🤖 <b>تنظیمات نمایندگی @{h(label)}</b>\n🆔 Bot ID: <code>{bid}</code>\n👤 آیدی مدیر: <code>{owner}</code>\n"
            f"🏷 یوزرنیم/نام نمایشی: @{h(label)}\n👥 لینک گروه شرط‌بندی: {h(grp)}\n🆔 آیدی گروه: <code>{h(str(r.get('game_group_id','تنظیم نشده')))}</code>\n📢 جوین اجباری: {h(ch)}\n🔑 کل امکانات: {'فعال 🟢' if enabled else 'خاموش 🔴'}\nاجرای سرویس: {'فعال 🟢' if r.get('running') else 'خاموش 🔴'}"), IK(
        [B("🆔 تغییر آیدی مدیر", f"a:repedit:{bid}:owner", "primary"), B("👤 تغییر یوزرنیم", f"a:repedit:{bid}:username", "primary")],
        [B("👥 لینک گروه", f"a:repedit:{bid}:group", "primary"), B("🆔 آیدی گروه", f"a:repedit:{bid}:groupid", "primary")],
        [B("📢 تنظیم کانال", f"a:repedit:{bid}:channel", "primary")],
        [B(f"🔑 همه امکانات: {'خاموش' if enabled else 'فعال'}", f"a:reptoggle:{bid}", "success" if not enabled else "danger")],
        [B("▶️ اجرای ربات" if not r.get('running') else "⏹ توقف ربات", f"a:repstart:{bid}", "success" if not r.get('running') else "danger")],
        [B("🔙 لیست نمایندگی‌ها", "a:reps:0", "primary")])

async def admin_cb(cb, uid, parts):
    act = parts[1]
    owner_only = {"owa", "owd", "ada", "add", "sec"}
    if act in owner_only and not is_owner(uid):
        return await bot.call("answerCallbackQuery", callback_query_id=cb["id"], text="⛔ فقط مالک", show_alert=True)
    arg = parts[2] if len(parts) > 2 else ""

    if act == "cm":
        return await send(uid, *adm_custom())
    if act == "cmi":
        return await send(uid, *adm_custom_item(arg))
    if act in ("cma", "cms"):
        parent = ""
        if act == "cms":
            parent = arg
            x = custom_find(parent)
            if not x or x.get("type") != "menu":
                return await send(uid, "ابتدا یک منوی اصلی بسازید.", adm_custom()[1])
        STEP[uid] = {"n": "custom_add", "parent": parent}
        return await send(uid, "عنوان و نوع را بفرستید:\nعنوان | menu یا url یا text | مقدار\nنمونه:\nخدمات | menu |\nسایت | url | https://example.com\nاطلاعیه | text | متن پیام")
    if act == "cme":
        x = custom_find(arg)
        if not x:
            return await send(uid, "دکمه پیدا نشد.", adm_custom()[1])
        STEP[uid] = {"n": "custom_edit", "id": arg}
        return await send(uid, "عنوان جدید را بفرستید:")
    if act == "cmt":
        x = custom_find(arg)
        if x:
            x["on"] = not x.get("on", True)
            cfg_store.save()
        return await send(uid, *adm_custom_item(arg))
    if act == "cmd":
        x = custom_find(arg)
        if x:
            if custom_children(arg):
                return await send(uid, "اول زیرمنوهای این دکمه را حذف کنید.", *adm_custom_item(arg))
            CFG["custom_buttons"].remove(x)
            cfg_store.save()
        return await send(uid, *adm_custom())

    if act == "ch":
        t, kb = challenge_page()
        return await edit(cb, t, kb)

    if act == "chn":
        if CHALLENGES.get("active"):
            return await bot.call(
                "answerCallbackQuery", callback_query_id=cb["id"],
                text="ابتدا چالش فعال را متوقف کنید.", show_alert=True
            )
        CH_DRAFT[uid] = {}
        STEP[uid] = {"n": "ch_target"}
        return await send(uid, "🎯 تعداد رفرال موردنیاز را بفرستید.")

    if act == "chstop":
        cid = CHALLENGES.get("active")
        if cid:
            c = CHALLENGES.get("items", {}).get(str(cid))
            if c:
                c["active"] = False
            CHALLENGES["active"] = None
            challenge_save()
        t, kb = challenge_page()
        return await edit(cb, "⛔ چالش متوقف شد.\n\n" + t, kb)
    if act == "reps":
        return await edit(cb, *reps_admin_page(int(arg or 0)))
    if act == "repd" and arg in REPS:
        return await edit(cb, *rep_admin_detail(arg))
    if act == "repedit" and len(parts) >= 4 and parts[2] in REPS:
        bid, key = parts[2], parts[3]
        STEP[uid] = {"n": "rep_admin_edit", "bid": bid, "k": key}
        prompts = {"owner": "آیدی عددی مدیر/مالک نمایندگی را بفرستید:", "username": "یوزرنیم یا نام نمایشی نماینده را بفرستید (با یا بدون @):", "group": "لینک گروه شرط‌بندی (https://t.me/... یا لینک دعوت) را بفرستید؛ برای خاموش‌کردن: خاموش", "channel": "یوزرنیم کانال عمومی (مثلاً @mychannel) را بفرستید؛ برای خاموش‌کردن: خاموش", "groupid": "آیدی عددی گروه شرط‌بندی (معمولاً -100...) را بفرستید؛ برای خاموش‌کردن: خاموش"}
        return await edit(cb, prompts.get(key, "مقدار جدید را ارسال کنید:"), IK([B("لغو", f"a:repd:{bid}", "danger")]))
    if act == "reptoggle" and arg in REPS:
        r = REPS[arg]; r["enabled"] = not bool(r.get("enabled", True))
        if r["enabled"]:
            try: await start_rep(arg); r["running"] = True
            except Exception as e:
                r["enabled"] = False; rep_store.mark()
                return await edit(cb, f"⚠️ فعال‌سازی/اجرا ناموفق: {h(str(e)[:120])}", IK([B("بازگشت", f"a:repd:{arg}", "primary")]))
        else:
            await stop_rep(arg); r["running"] = False
        rep_store.mark()
        return await edit(cb, *rep_admin_detail(arg))
    if act == "repstart" and arg in REPS:
        r = REPS[arg]
        if r.get("running"):
            await stop_rep(arg); r["running"] = False
        else:
            try: await start_rep(arg); r["running"] = True
            except Exception as e: return await edit(cb, f"❌ اجرا نشد: {h(str(e)[:150])}", IK([B("بازگشت", f"a:repd:{arg}", "primary")]))
        rep_store.mark(); return await edit(cb, *rep_admin_detail(arg))
    if act == "home":
        STEP.pop(uid, None)
        return await edit(cb, *adm_home())
    if act == "close":
        return await delete_msg(cb["message"])
    if act == "stats":
        act_n = sum(1 for s in SELFS.values() if s.get("active") and s["expire"] > now())
        t = (f"📊 <b>آمار</b>\n👥 کاربران: {len(USERS)}\n🚫 بن‌شده: {sum(1 for u in USERS.values() if u['ban'])}\n"
             f"🧩 سلف ثبت‌شده: {len(SELFS)}\n🟢 در حال اجرا: {len(RUN)}\n✅ اشتراک فعال: {act_n}\n"
             f"💎 مجموع الماس کاربران: {sum(u['d'] for u in USERS.values())}")
        return await edit(cb, t, IK(BACK))
    if act == "bc":
        STEP[uid] = {"n": "bc"}
        return await edit(cb, "📢 پیام همگانی را بفرستید (متن/عکس/…)", IK(BACK))
    if act == "bcy":
        st = STEP.pop(uid, None)
        if st and st.get("n") == "bc_ok":
            asyncio.create_task(broadcast(uid, st["mid"]))
            return await edit(cb, "⏳ ارسال شروع شد؛ گزارش پایانی می‌آید.", IK(BACK))
    if act == "bcn":
        STEP.pop(uid, None)
        return await edit(cb, *adm_home())
    if act in ("ph", "phs", "phd"):
        k = arg
        if act == "phd":
            CFG[k + "_photo"] = ""
            cfg_store.mark()
        if act == "phs":
            STEP[uid] = {"n": "photo", "k": k}
            return await edit(cb, "🖼 عکس را به‌صورت <b>Photo</b> (نه فایل) بفرستید:", IK(BACK))
        name = "منو" if k == "menu" else "پنل سلف"
        return await edit(cb, f"🖼 <b>عکس جایگزین {name}</b>\n"
                              f"این عکس برای نمایش پنل Saved Messages استفاده می‌شود.\n"
                              f"وضعیت: {'✅ تنظیم شده' if CFG[k + '_photo'] else '❌ ندارد'}", IK(
            [B("📤 ارسال عکس جدید", f"a:phs:{k}", "success"), B("🗑 حذف", f"a:phd:{k}", "danger")], BACK))
    if act == "bm":
        return await edit(cb, *adm_bm(int(arg or 0)))
    if act in ("bmi", "bmt", "bmc", "bmn") and arg.isdigit():
        index = int(arg)
        keys = _bm_keys()
        if index >= len(keys):
            return await edit(cb, *adm_bm())
        key = keys[index]
        settings = CFG.setdefault("button_manager", {}).setdefault(key, {})
        base = BUTTON_REGISTRY.get(key, {})
        if act == "bmi":
            return await edit(cb, *adm_bm_item(index))
        if act == "bmt":
            settings["on"] = not settings.get("on", True)
        elif act == "bmc":
            current = settings.get("style", base.get("style", "primary"))
            if current not in BUTTON_STYLES:
                current = "primary"
            settings["style"] = BUTTON_STYLES[
                (BUTTON_STYLES.index(current) + 1) % len(BUTTON_STYLES)
            ]
        elif act == "bmn":
            STEP[uid] = {"n": "button_manager_name", "i": index}
            return await edit(
                cb,
                "✏️ نام جدید این دکمه را بفرستید (حداکثر ۵۰ حرف):",
                IK([B("🔙 لغو", f"a:bmi:{index}", "danger")])
            )
        cfg_store.mark()
        return await edit(cb, *adm_bm_item(index))

    if act == "pb":
        return await edit(cb, *adm_pb())
    if act.startswith("pb") and act != "pb" and arg in CFG["panel"]:
        p = CFG["panel"][arg]
        if act == "pbt":
            p["on"] = not p["on"]
        elif act == "pbc":
            p["s"] = STYLES[(STYLES.index(p["s"]) + 1) % len(STYLES)]
        elif act == "pbn":
            STEP[uid] = {"n": "pb_name", "k": arg}
            return await edit(cb, f"✏️ نام جدید دکمه «{h(p['t'])}» را بفرستید (می‌توانید ایموجی بگذارید):", IK(BACK))
        elif act in ("pbu", "pbd"):
            o, i = CFG["panel_order"], CFG["panel_order"].index(arg)
            j = i - 1 if act == "pbu" else i + 1
            if 0 <= j < len(o):
                o[i], o[j] = o[j], o[i]
        cfg_store.mark()
        return await edit(cb, *adm_pbk(arg))
    if act == "pbk" and arg in CFG["panel"]:
        return await edit(cb, *adm_pbk(arg))
    if act == "pl":
        return await edit(cb, *adm_links())
    if act == "pla":
        STEP[uid] = {"n": "link_add"}
        return await edit(cb, "🔗 به این شکل بفرستید:\n<code>متن دکمه | https://example.com</code>", IK(BACK))
    if act == "ple" and arg.isdigit() and int(arg) < len(CFG["links"]):
        STEP[uid] = {"n": "link_edit", "i": int(arg)}
        link = CFG["links"][int(arg)]
        return await edit(cb, f"✏️ اطلاعات جدید لینک را بفرستید:\nعنوان فعلی: {h(link['text'])}\nآدرس فعلی: {h(link['url'])}\n\n<code>عنوان جدید | https://example.com</code>", IK(BACK))
    if act == "pld" and arg.isdigit() and int(arg) < len(CFG["links"]):
        CFG["links"].pop(int(arg))
        cfg_store.mark()
        return await edit(cb, *adm_links())
    if act == "fc":
        return await edit(cb, *adm_fc())
    if act == "fca":
        STEP[uid] = {"n": "fc_add"}
        return await edit(cb, "📢 یوزرنیم کانال را بفرستید (مثلاً @mychannel).\nربات باید در آن کانال عضو یا ادمین باشد.", IK(BACK))
    if act == "fcd" and arg.isdigit() and int(arg) < len(CFG["force_chans"]):
        CFG["force_chans"].pop(int(arg))
        cfg_store.mark()
        return await edit(cb, *adm_fc())
    if act == "dm":
        STEP[uid] = {"n": "dm_id"}
        return await edit(cb, "💎 آیدی عددی کاربر را بفرستید:", IK(BACK))
    if act == "ban":
        STEP[uid] = {"n": "ban_id"}
        return await edit(cb, "🚫 آیدی عددی کاربر را بفرستید (بن/آنبن):", IK(BACK))
    if act == "sl":
        return await edit(cb, *sl_page(int(arg or 0)))
    if act == "sd" and arg in SELFS:
        return await edit(cb, *sd_page(arg))
    if act in ("sda", "sdt", "sdx", "sdx2") and arg in SELFS:
        i = int(arg)
        if act == "sda":
            STEP[uid] = {"n": "sd_days", "k": arg}
            return await edit(cb, "➕ تعداد روز (می‌تواند منفی باشد):", IK(BACK))
        if act == "sdt":
            if i in RUN:
                await stop_self(i)
            else:
                await start_self(i)
        if act == "sdx":
            return await edit(cb, f"⚠️ حذف کامل سلف {arg}؟", IK([B("🗑 بله", f"a:sdx2:{arg}", "danger"), B("❌ خیر", f"a:sd:{arg}", "primary")]))
        if act == "sdx2":
            await drop_self(i)
            return await edit(cb, "🗑 حذف شد", IK([B("🔙 لیست", "a:sl:0", "primary")]))
        return await edit(cb, *sd_page(arg))
    if act == "pa":
        return await edit(cb, *adm_panel_appearance())
    if act == "pas" and arg in ("title", "description"):
        STEP[uid] = {"n": "panel_appearance", "k": arg}
        label = "عنوان پنل" if arg == "title" else "توضیحات پنل"
        return await edit(cb, f"✍️ {label} جدید را ارسال کنید:", IK(
            [B("🔙 بازگشت", "a:pa", "danger")]
        ))
    if act == "papreview":
        title = h(str(CFG.get("panel_title", "✨ پنل سلف"))[:80])
        desc = h(str(CFG.get("panel_description", ""))[:250])
        preview = (
            f"<b>{title}</b>\n"
            f"{desc + chr(10) if desc else ''}"
            "👤 نام کاربر نمونه\n"
            "⏳ اشتراک: ۳۰ روز"
        )
        return await edit(cb, preview, IK(
            [B("🎨 تنظیمات ظاهر", "a:pa", "primary")]
        ))
    if act == "pareset":
        CFG["panel_title"] = "✨ پنل سلف"
        CFG["panel_description"] = "به پنل مدیریت سلف NIRO خوش آمدید 🌟"
        cfg_store.mark()
        return await edit(cb, *adm_panel_appearance())
    if act == "st":
        return await edit(cb, *adm_settings())
    if act == "tg" and arg in ("force_join", "bot_on"):
        CFG[arg] = not CFG[arg]
        cfg_store.mark()
        return await edit(cb, *adm_settings())
    if act == "sv" and arg in SET_LABELS:
        STEP[uid] = {"n": "set", "k": arg}
        hint = "\n(هر متن در یک خط)" if arg == "enemy_texts" else ("\n(با ویرگول جدا کنید)" if arg == "bad_words" else "")
        return await edit(cb, f"{SET_LABELS[arg]} — مقدار جدید را بفرستید:{hint}", IK([B("🔙 تنظیمات", "a:st", "danger")]))
    if act == "ad":
        return await edit(cb, *ad_page())
    if act in ("ada", "add", "owa", "owd"):
        STEP[uid] = {"n": "role", "a": act}
        return await edit(cb, "🆔 آیدی عددی را بفرستید:", IK(BACK))
    if act == "sec":
        t = (f"🔐 <b>امنیت</b>\nرمزنگاری سشن: AES-256-GCM + scrypt\nسشن‌های رمزشده: {vault.count()}\n"
             f"منبع کلید: {'ENC_KEY (متغیر محیطی ✅)' if vault.from_env else '⚠️ فایل روی دیسک — ENC_KEY را در Railway تنظیم کنید'}\n"
             f"سلف‌های در حال اجرا: {len(RUN)}\nرمز دومرحله‌ای کاربران ذخیره نمی‌شود.")
        return await edit(cb, t, IK(BACK))
    if act in ("rc", "rr") and arg.isdigit() and arg in USERS:
        if act == "rr":
            await safe_send(int(arg), "❌ رسید شما رد شد. با پشتیبانی تماس بگیرید.")
            return await edit(cb, f"❌ رسید {arg} رد شد.")
        STEP[uid] = {"n": "rc_amt", "to": arg}
        return await edit(cb, f"💎 تعداد الماس برای شارژ کاربر <code>{arg}</code>:")

async def admin_step(uid, m, text, st):
    n = st["n"]
    if n == "custom_add":
        parts = [v.strip() for v in text.split("|", 2)]
        if len(parts) < 2:
            return await send(uid, "فرمت نادرست است. عنوان | menu یا url یا text | مقدار")
        title = parts[0][:55]
        kind = parts[1].lower()
        value = parts[2] if len(parts) > 2 else ""
        if not title or kind not in ("menu", "url", "text"):
            return await send(uid, "عنوان یا نوع نامعتبر است.")
        if kind == "url" and not re.match(r"^https?://\S+$", value):
            return await send(uid, "لینک باید با https:// یا http:// شروع شود.")
        if kind == "menu":
            value = ""
        item = {"id": str(int(time.time() * 1000))[-9:],
                "parent": st.get("parent", ""), "title": title,
                "type": kind, "value": value[:4000], "on": True}
        CFG.setdefault("custom_buttons", []).append(item)
        cfg_store.save()
        STEP.pop(uid, None)
        return await send(uid, "✅ دکمه ساخته شد.", *adm_custom())
    if n == "custom_edit":
        x = custom_find(st.get("id"))
        if not x:
            STEP.pop(uid, None)
            return await send(uid, "دکمه پیدا نشد.", adm_custom()[1])
        x["title"] = text.strip()[:55]
        cfg_store.save()
        STEP.pop(uid, None)
        return await send(uid, "✅ عنوان تغییر کرد.", *adm_custom_item(x["id"]))
    if n == "ch_target":
        try:
            value = int(text)
            if not 1 <= value <= 1000000:
                raise ValueError
        except Exception:
            return await send(uid, "❌ تعداد رفرال باید عدد معتبر و بیشتر از صفر باشد.")
        CH_DRAFT[uid] = {"target": value}
        STEP[uid] = {"n": "ch_reward"}
        return await send(uid, "💎 مقدار جایزه الماس را بفرستید.")

    if n == "ch_reward":
        try:
            value = int(text)
            if not 1 <= value <= 1000000000:
                raise ValueError
        except Exception:
            return await send(uid, "❌ مقدار الماس نامعتبر است.")
        CH_DRAFT.setdefault(uid, {})["reward"] = value
        STEP[uid] = {"n": "ch_message"}
        return await send(uid, "📨 پیام اصلی چالش را بفرستید؛ متن یا عکس یا رسانه.")

    if n == "ch_message":
        draft = CH_DRAFT.pop(uid, {})
        STEP.pop(uid, None)
        if not draft.get("target") or not draft.get("reward"):
            return await send(uid, "❌ اطلاعات ناقص است؛ دوباره چالش بسازید.")
        result = await challenge_publish(uid, m, draft["target"], draft["reward"])
        return await send(uid, result, IK([B("🏆 مدیریت چالش", "a:ch", "success")]))
    if n == "rep_admin_edit":
        bid, key = st.get("bid"), st.get("k")
        if bid not in REPS:
            STEP.pop(uid, None); return await send(uid, "نمایندگی حذف شده است.", main_kb(uid))
        val = text.strip(); rec = REPS[bid]
        if key == "owner":
            if not val.isdigit() or int(val) <= 0: return await send(uid, "❌ آیدی عددی معتبر بفرستید.")
            rec["owner"] = int(val)
        elif key == "username":
            rec["display_username"] = val.lstrip("@").strip()
        elif key == "group":
            rec["game_group"] = "" if val.lower() in ("خاموش", "off", "0", "-") else val
        elif key == "channel":
            rec["force_channel"] = "" if val.lower() in ("خاموش", "off", "0", "-") else val.lstrip("@").strip()
        elif key == "groupid":
            if val.lower() in ("خاموش", "off", "0", "-"):
                rec["game_group_id"] = 0
            elif not re.fullmatch(r"-?\d+", val):
                return await send(uid, "❌ آیدی عددی گروه باید عدد (معمولاً با -100) باشد.")
            else:
                rec["game_group_id"] = int(val)
        rep_store.mark(); STEP.pop(uid, None)
        return await send(uid, "✅ تنظیم نمایندگی ذخیره شد.", IK([B("⚙️ بازگشت به نمایندگی", f"a:repd:{bid}", "primary")]))
    if n == "bc":
        STEP[uid] = {"n": "bc_ok", "mid": m["message_id"]}
        return await send(uid, "ارسال برای همهٔ کاربران؟", IK([B("✅ ارسال", "a:bcy", "success"), B("❌ لغو", "a:bcn", "danger")]))
    if n == "photo":
        if not m.get("photo"):
            return await send(uid, "⚠️ باید Photo باشد؛ دوباره بفرستید")
        CFG[st["k"] + "_photo"] = m["photo"][-1]["file_id"]
        cfg_store.mark()
        STEP.pop(uid, None)
        return await send(uid, "✅ عکس ذخیره شد", IK(BACK), photo=CFG[st["k"] + "_photo"])
    if n == "button_manager_name":
        index = int(st.get("i", -1))
        keys = _bm_keys()
        if not 0 <= index < len(keys):
            STEP.pop(uid, None)
            return await send(uid, "❌ دکمه پیدا نشد.", *adm_bm())
        value = text.strip()
        if not value or len(value) > 50:
            return await send(uid, "❌ نام باید بین ۱ تا ۵۰ حرف باشد.")
        key = keys[index]
        CFG.setdefault("button_manager", {}).setdefault(key, {})["text"] = value
        cfg_store.mark()
        STEP.pop(uid, None)
        return await send(uid, "✅ نام دکمه ذخیره شد.", *adm_bm_item(index))

    if n == "pb_name":
        if not text or len(text) > 40:
            return await send(uid, "❌ نام نامعتبر")
        CFG["panel"][st["k"]]["t"] = text
        cfg_store.mark()
        STEP.pop(uid, None)
        return await send(uid, *adm_pbk(st["k"]))
    if n == "link_add":
        m2 = re.match(r"^(.{1,40}?)\s*\|\s*((?:https?|tg)://\S+)$", text)
        if not m2:
            return await send(uid, "❌ فرمت: <code>متن | https://...</code>")
        CFG["links"].append({"text": m2.group(1), "url": m2.group(2), "s": "primary"})
        cfg_store.mark()
        STEP.pop(uid, None)
        return await send(uid, *adm_links())
    if n == "link_edit":
        i = st.get("i", -1)
        if not isinstance(i, int) or not (0 <= i < len(CFG["links"])):
            STEP.pop(uid, None)
            return await send(uid, "❌ لینک پیدا نشد.", *adm_links())
        m2 = re.match(r"^(.{1,40}?)\s*\|\s*((?:https?|tg)://\S+)$", text)
        if not m2:
            return await send(uid, "❌ فرمت: <code>عنوان جدید | https://example.com</code>")
        CFG["links"][i]["text"] = m2.group(1).strip()
        CFG["links"][i]["url"] = m2.group(2).strip()
        cfg_store.mark()
        STEP.pop(uid, None)
        return await send(uid, "✅ لینک با موفقیت ویرایش شد.", *adm_links())
    if n == "fc_add":
        ch = text.strip().lstrip("@")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,}", ch):
            return await send(uid, "❌ یوزرنیم نامعتبر است، مثل @mychannel بفرستید")
        if ch not in CFG["force_chans"]:
            CFG["force_chans"].append(ch)
        cfg_store.mark()
        STEP.pop(uid, None)
        return await send(uid, *adm_fc())
    if n in ("dm_id", "ban_id", "role") and not text.lstrip("-").isdigit():
        return await send(uid, "❌ آیدی عددی بفرستید")
    if n == "dm_id":
        if text not in USERS:
            return await send(uid, "❌ کاربر پیدا نشد")
        STEP[uid] = {"n": "dm_amt", "to": text}
        return await send(uid, f"💎 موجودی فعلی: {USERS[text]['d']}\nمقدار را با + یا - بفرستید (مثلاً +50 یا -10):")
    if n == "dm_amt":
        if not re.fullmatch(r"[+-]?\d{1,7}", text):
            return await send(uid, "❌ مثل +50 یا -10")
        u = USERS[st["to"]]
        u["d"] = max(0, u["d"] + int(text))
        users_store.mark()
        STEP.pop(uid, None)
        await safe_send(int(st["to"]), f"💎 موجودی شما توسط مدیریت تغییر کرد: <b>{u['d']}</b>")
        return await send(uid, f"✅ موجودی جدید: {u['d']}", IK(BACK))
    if n == "rc_amt":
        if not text.isdigit() or int(text) <= 0:
            return await send(uid, "❌ عدد مثبت بفرستید")
        USERS[st["to"]]["d"] += int(text)
        users_store.mark()
        STEP.pop(uid, None)
        await safe_send(int(st["to"]), f"✅ پرداخت تایید شد؛ <b>{text}</b> الماس شارژ شد.")
        return await send(uid, "✅ شارژ شد", IK(BACK))
    if n == "ban_id":
        if text not in USERS or is_admin(int(text)):
            return await send(uid, "❌ کاربر پیدا نشد یا ادمین است")
        u = USERS[text]
        u["ban"] = not u["ban"]
        users_store.mark()
        STEP.pop(uid, None)
        if u["ban"] and int(text) in RUN:
            await stop_self(int(text))
        return await send(uid, f"{'🚫 بن شد' if u['ban'] else '✅ آنبن شد'}: {text}", IK(BACK))
    if n == "sd_days":
        if not re.fullmatch(r"-?\d{1,4}", text):
            return await send(uid, "❌ عدد بفرستید")
        SELFS[st["k"]]["expire"] += int(text) * 86400
        SELFS[st["k"]]["warned"] = False
        selfs_store.mark()
        STEP.pop(uid, None)
        return await send(uid, *sd_page(st["k"]))
    if n == "panel_appearance":
        key = st["k"]
        value = text.strip()
        limit = 80 if key == "title" else 250
        if not value:
            return await send(uid, "❌ متن نمی‌تواند خالی باشد.")
        if len(value) > limit:
            return await send(uid, f"❌ حداکثر {limit} حرف مجاز است.")
        field = "panel_title" if key == "title" else "panel_description"
        CFG[field] = value
        cfg_store.mark()
        STEP.pop(uid, None)
        return await send(uid, "✅ ذخیره شد.", *adm_panel_appearance())
    if n == "set":
        ok, msg = apply_setting(st["k"], text)
        if ok:
            STEP.pop(uid, None)
        await send(uid, msg)
        if ok:
            await send(uid, *adm_settings())
        return
    if n == "role":
        a, t = st["a"], int(text)
        if a in ("owa", "owd") and not is_owner(uid):
            return
        lst = CFG["admins"] if a in ("ada", "add") else CFG["owners"]
        if a in ("ada", "owa") and t not in lst:
            lst.append(t)
        if a in ("add", "owd"):
            if t in ENV_OWNERS:
                return await send(uid, "⛔ مالک اصلی (ENV) قابل حذف نیست")
            if t in lst:
                lst.remove(t)
        cfg_store.mark()
        STEP.pop(uid, None)
        return await send(uid, *ad_page())

# ============================ Images ============================
IMG = DATA / "img"
IMG.mkdir(parents=True, exist_ok=True)
FONT_PATH = env("FONT_PATH", "fonts/Vazir.ttf")
REPORT_CHAT = int(env("REPORT_CHAT", "-1004414228799") or 0)

def _font(sz):
    try:
        return ImageFont.truetype(FONT_PATH, sz)
    except Exception:
        try:
            return ImageFont.load_default(size=sz)
        except TypeError:
            return ImageFont.load_default()

def fa(s):
    return s  # بدون کتابخانهٔ شکل‌دهی؛ حروف فارسی روی عکس وصل نمی‌شوند

def make_card(path, title, sub, seed, size=(1280, 720)):
    rnd = random.Random(seed)            # هر کاربر طرح ثابت خودش را دارد
    W, H = size
    c1 = [rnd.randint(10, 90) for _ in range(3)]
    c2 = [rnd.randint(120, 255) for _ in range(3)]
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    for _ in range(12):
        r = rnd.randint(W // 16, W // 4)
        x, y = rnd.randint(0, W), rnd.randint(0, H)
        d.ellipse([x - r, y - r, x + r, y + r], outline=(255, 255, 255), width=4)
    d.text((W // 2, H // 2 - H // 10), fa(title), font=_font(W // 12), fill="white", anchor="mm")
    if sub:
        d.text((W // 2, H // 2 + H // 8), fa(sub), font=_font(W // 28), fill="white", anchor="mm")
    img.save(path, "PNG")
    return path

async def upload_photo(path):
    """آپلود عکس به گروه گزارش، گرفتن file_id و حذف پیام آپلود."""
    if bot.sess is None:
        bot.sess = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90), trust_env=True)
    form = aiohttp.FormData()
    form.add_field("chat_id", str(REPORT_CHAT))
    mime = "image/jpeg" if Path(path).suffix.lower() in (".jpg", ".jpeg") else "image/png"
    form.add_field("photo", Path(path).read_bytes(), filename=Path(path).name, content_type=mime)
    async with bot.sess.post(bot.base + "sendPhoto", data=form) as r:
        d = await r.json()
    if not d.get("ok"):
        raise TgError(d)
    msg = d["result"]
    try:
        await bot.call("deleteMessage", chat_id=REPORT_CHAT, message_id=msg["message_id"])
    except Exception as e:
        log.warning("Could not delete temporary panel photo: %s", e)

    photos = msg.get("photo") or []
    if not photos:
        raise RuntimeError("Telegram uploaded no photo")
    return photos[-1]["file_id"]

async def ph_menu(uid):
    """عکس منوی اختصاصی هر کاربر. اگر ساخت خطا داد، عکس جایگزین ادمین."""
    name = USERS.get(str(uid), {}).get("name", "")
    store = USERS.setdefault(str(uid), {}).setdefault("photos", {})
    if "menu" not in store:
        try:
            p = make_card(IMG / f"menu_{uid}.png", name or "سلف‌ساز", f"ID: {uid}", seed=uid)
            store["menu"] = await upload_photo(p)
            users_store.mark()
        except Exception as e:
            log.warning("menu photo %s: %s", uid, e)
            return CFG.get("menu_photo") or None
    return store["menu"]

async def panel_fid(uid):
    """استفاده از عکس ثابت پروژه برای پنل Saved Messages."""
    photo_id = (CFG.get("panel_file_id") or "").strip()
    if photo_id:
        return photo_id

    photo_path = Path(__file__).resolve().parent / "assets" / "niro_panel_cover.jpg"
    if not photo_path.is_file():
        log.error("Panel image not found: %s", photo_path)
        return None

    try:
        photo_id = await upload_photo(photo_path)
        CFG["panel_file_id"] = photo_id
        cfg_store.mark()
        log.info("Local panel image uploaded and cached")
        return photo_id
    except Exception as e:
        log.exception("Local panel image upload failed: %s", e)
        return None


    photo_id = (CFG.get("panel_photo") or "").strip()
    return photo_id or None


# ============================ Group: bets & transfers ===========
HEADER = "◈ ━━━ NIRO SELF ━━━ ◈"
BETS, ECON_LOCK = {}, asyncio.Lock()
MINI_STORE = JStore("mini_games.json", {})
MINI_GAMES = MINI_STORE.data

# Independent storage for NIRO Mini App arcade games.
ARCADE_STORE = JStore("mini_arcade.json", {"rounds": {}, "stats": {}})
ARCADE_DATA = ARCADE_STORE.data
ARCADE_LOCK = asyncio.Lock()
BET_TTL = 600
FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩"
DIGIT_MAP = str.maketrans(FA_DIGITS, "0123456789" * 2)

def norm(t):
    return (t or "").translate(DIGIT_MAP).strip()

def dia(uid):
    return USERS.get(str(uid), {}).get("d", 0)

def add_dia(uid, n):
    u = USERS[str(uid)]
    u["d"] = max(0, u["d"] + n)
    users_store.mark()

BAL_KB = IK([B("🌊 موجودی من", "g:bal", "primary")])

def balance_text(uid):
    return f"{HEADER}\n💰 <b>موجودی شما: {dia(uid):,} الماس</b>\n{HEADER}"

async def send_balance_card(chat, uid, name="کاربر", reply_to=None):
    avatar = await game_avatar(uid)
    card_path = IMG / f"balance_{uid}.png"
    game_card(card_path, "موجودی حساب",
              players=[{"name": name, "uid": uid, "avatar": avatar, "balance": dia(uid)}],
              center={}, footer="NIRO SELF • BALANCE", mode="balance")
    return await gsend_photo(chat, card_path, balance_text(uid), BAL_KB, reply_to=reply_to)

async def gsend(chat, text, kb=None, reply_to=None):
    kw = {"reply_parameters": {"message_id": reply_to}} if reply_to else {}
    return await bot.call("sendMessage", chat_id=chat, text=text, parse_mode="HTML",
                          reply_markup=kb, link_preview_options={"is_disabled": True}, **kw)

GAME_TEMPLATE = Path(__file__).resolve().parent / "assets" / "niro_game_template.png"
GAME_FONT = Path(__file__).resolve().parent / "assets" / "fonts" / "NotoKufiArabic-Regular.ttf"


def _game_font(sz):
    candidates = [env("FONT_PATH", str(GAME_FONT)), str(GAME_FONT),
                 "/usr/share/fonts/truetype/noto/NotoKufiArabic-Regular.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, sz, layout_engine=ImageFont.Layout.RAQM)
        except Exception:
            try:
                return ImageFont.truetype(candidate, sz)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=sz)
    except TypeError:
        return ImageFont.load_default()


def _shape_fa(text):
    text = str(text)
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


def _card_text(draw, text, xy, size, fill, anchor="mm", max_width=None):
    f = _game_font(size)
    raw = str(text)
    shaped = _shape_fa(raw)
    # Use RAQM when Pillow was built with it; on Termux without RAQM,
    # arabic-reshaper + python-bidi provide the shaping before drawing.
    use_raqm = getattr(f, "layout_engine", None) == ImageFont.Layout.RAQM
    rendered = raw if use_raqm else shaped
    kwargs = {}
    if use_raqm:
        kwargs = {"direction": "rtl", "language": "fa"}
    if max_width:
        while rendered:
            try:
                box = draw.textbbox((0, 0), rendered, font=f, **kwargs)
            except (KeyError, ValueError):
                rendered, kwargs = shaped, {}
                box = draw.textbbox((0, 0), rendered, font=f)
            if box[2] - box[0] <= max_width:
                break
            rendered = rendered[:-2] + "…" if len(rendered) > 2 else rendered[:-1]
    try:
        draw.text(xy, rendered, font=f, fill=fill, anchor=anchor,
                  stroke_width=1, stroke_fill=(15, 2, 32), **kwargs)
    except (KeyError, ValueError):
        draw.text(xy, shaped, font=f, fill=fill, anchor=anchor,
                  stroke_width=1, stroke_fill=(15, 2, 32))


async def game_avatar(uid):
    """Fetch the newest Telegram profile photo for game/balance cards (refresh cache each time)."""
    if not uid:
        return None
    target = IMG / f"game_avatar_{uid}.jpg"
    try:
        photos = await bot.call("getUserProfilePhotos", user_id=int(uid), limit=1)
        rows = photos.get("photos") or []
        if not rows or not rows[0]:
            return None
        best = max(rows[0], key=lambda item: item.get("file_size", 0))
        info = await bot.call("getFile", file_id=best["file_id"])
        file_path = info.get("file_path")
        if not file_path:
            return None
        if bot.sess is None:
            bot.sess = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90), trust_env=True)
        file_url = bot.base.replace("api.telegram.org/bot", "api.telegram.org/file/bot") + file_path
        async with bot.sess.get(file_url) as response:
            if response.status != 200:
                return target if target.exists() else None
            data = await response.read()
        from io import BytesIO
        avatar = Image.open(BytesIO(data)).convert("RGB")
        avatar.save(target, "JPEG", quality=90, optimize=True)
        return target
    except Exception as e:
        log.info("game avatar %s unavailable: %s", uid, e)
        return target if target.exists() else None

def _card_text(draw, text, xy, size, fill, anchor="mm", max_width=None):
    f = _game_font(size)
    opts = {"font": f, "fill": fill, "anchor": anchor}
    try:
        opts.update({})
    except Exception:
        pass
    if max_width:
        s = str(text)
        while s:
            box = draw.textbbox((0,0), s, font=f)
            if (box[2] - box[0]) <= max_width:
                break
            s = s[:-2] + "…" if len(s) > 2 else s[:-1]
        text = s
    draw.text(xy, _shape_fa(str(text)), **opts)

def _avatar_circle(img, draw, avatar_path, cx, cy, radius, ring=(190,70,255), fallback_name=""):
    from PIL import ImageOps
    draw.ellipse((cx-radius-9,cy-radius-9,cx+radius+9,cy+radius+9), fill=(25,8,48), outline=ring, width=9)
    if avatar_path and Path(avatar_path).exists():
        try:
            avatar=Image.open(avatar_path).convert("RGB")
            avatar=ImageOps.fit(avatar,(radius*2,radius*2),centering=(0.5,0.5))
            mask=Image.new("L",(radius*2,radius*2),0)
            ImageDraw.Draw(mask).ellipse((0,0,radius*2-1,radius*2-1),fill=255)
            img.paste(avatar,(cx-radius,cy-radius),mask)
            draw.ellipse((cx-radius-4,cy-radius-4,cx+radius+4,cy+radius+4),outline=ring,width=6)
            return
        except Exception as e:
            log.debug("avatar render: %s",e)
    draw.ellipse((cx-radius,cy-radius,cx+radius,cy+radius),fill=(45,20,88),outline=ring,width=5)
    # generic person silhouette
    draw.ellipse((cx-27,cy-radius+24,cx+27,cy-radius+78),fill=(160,110,220))
    draw.rounded_rectangle((cx-54,cy+4,cx+54,cy+radius-12),radius=40,fill=(160,110,220))

def game_card(path, title, players=None, center=None, footer="NIRO SELF • GROUP GAME", mode="game"):
    """Keep the user's original NIRO poster graphic and update only its information panel."""
    W, H = 1231, 1278
    if GAME_TEMPLATE.exists():
        img = Image.open(GAME_TEMPLATE).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    else:
        img = Image.new("RGB", (W, H), (15, 3, 35))
    d = ImageDraw.Draw(img)
    ps = (players or [{}])[:2]
    # A dark glass overlay is confined to the poster's original data panel;
    # the robot, NIRO SELF logo, neon frame, dice and footer art remain intact.
    d.rounded_rectangle((185, 770, 1045, 1070), radius=28,
                        fill=(8, 3, 24), outline=(150, 55, 255), width=4)
    if mode == "balance":
        p = ps[0]
        _avatar_circle(img, d, p.get("avatar"), 315, 900, 92, ring=(195, 80, 255), fallback_name=p.get("name", ""))
        _card_text(d, "حساب کاربر", (315, 1010), 28, (210, 130, 255), max_width=220)
        _card_text(d, p.get("name", "کاربر"), (505, 850), 38, (255, 255, 255), max_width=400)
        _card_text(d, str(p.get("uid", "—")), (505, 915), 28, (210, 190, 245), max_width=400)
        _card_text(d, "موجودی الماس", (800, 855), 34, (220, 150, 255), max_width=320)
        _card_text(d, str(int(p.get("balance", 0))), (800, 940), 60, (255, 255, 255), max_width=350)
        _card_text(d, "الماس", (800, 1010), 28, (195, 100, 255), max_width=320)
        # Replace the game-callout at the poster bottom with a balance callout.
        d.rounded_rectangle((185, 1080, 1045, 1225), radius=30,
                           fill=(12, 3, 32), outline=(155, 45, 255), width=4)
        _card_text(d, "موجودی حساب شما", (615, 1135), 38, (255, 235, 130), max_width=700)
        _card_text(d, "NIRO SELF", (615, 1185), 28, (220, 160, 255), max_width=700)
    else:
        # Two profile photos at opposite sides; VS and stake in the middle.
        for idx, p in enumerate(ps):
            cx = 330 if idx == 0 else 900
            ring = p.get("ring", (190, 70, 255) if idx == 0 else (80, 185, 255))
            _avatar_circle(img, d, p.get("avatar"), cx, 865, 78, ring=ring, fallback_name=p.get("name", ""))
            role = p.get("role", "بازیکن اول" if idx == 0 else "بازیکن دوم")
            _card_text(d, role, (cx, 955), 25, ring, max_width=240)
            _card_text(d, p.get("name", "کاربر"), (cx, 995), 32, (255, 255, 255), max_width=260)
            _card_text(d, str(p.get("uid", "—")), (cx, 1035), 22, (210, 190, 245), max_width=260)
        c = center or {}
        _card_text(d, "در برابر", (615, 855), 34, (255, 210, 95), max_width=180)
        _card_text(d, c.get("label", "مبلغ شرط"), (615, 915), 26, (220, 145, 255), max_width=200)
        _card_text(d, str(int(c.get("amount", 0))), (615, 965), 42, (255, 255, 255), max_width=220)
        _card_text(d, c.get("sub", ""), (615, 1025), 22, (220, 210, 255), max_width=220)
    # Small title update in the existing banner area; the poster's art/logo stays unchanged.
    if title and title != "شروع بازی شرط‌بندی":
        d.rounded_rectangle((260, 655, 970, 745), radius=20, fill=(17, 4, 38), outline=(170, 70, 255), width=3)
        _card_text(d, title, (615, 700), 38, (255, 230, 120), max_width=660)
    img.save(path, "PNG", optimize=True)
    return path

async def gsend_photo(chat, path, caption, kb=None, reply_to=None):
    if bot.sess is None:
        bot.sess = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90), trust_env=True)
    form = aiohttp.FormData()
    form.add_field("chat_id", str(chat))
    form.add_field("photo", Path(path).read_bytes(), filename=Path(path).name, content_type="image/png")
    form.add_field("caption", caption)
    form.add_field("parse_mode", "HTML")
    if kb:
        form.add_field("reply_markup", json.dumps(kb, ensure_ascii=False))
    if reply_to:
        form.add_field("reply_parameters", json.dumps({"message_id": reply_to}))
    async with bot.sess.post(bot.base + "sendPhoto", data=form) as r:
        d = await r.json()
    if not d.get("ok"):
        raise TgError(d)
    return d["result"]

async def edit_game_photo(msg, path, caption, kb=None):
    if bot.sess is None:
        bot.sess = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90), trust_env=True)
    form = aiohttp.FormData()
    form.add_field("chat_id", str(msg["chat"]["id"]))
    form.add_field("message_id", str(msg["message_id"]))
    form.add_field("media", json.dumps({"type":"photo", "media":"attach://photo", "caption":caption, "parse_mode":"HTML"}, ensure_ascii=False))
    form.add_field("photo", Path(path).read_bytes(), filename=Path(path).name, content_type="image/png")
    if kb:
        form.add_field("reply_markup", json.dumps(kb, ensure_ascii=False))
    async with bot.sess.post(bot.base + "editMessageMedia", data=form) as r:
        d = await r.json()
    if not d.get("ok"):
        raise TgError(d)
    return d["result"]

def challenge_text(name, amt, status="⏳ منتظر حریف..."):
    return (f"{HEADER}\n🎮 <b>بازی جدید!</b>\n{HEADER}\n👤 سازنده: {name}\n"
            f"💎 مقدار: <b>{amt}</b> الماس\n{HEADER}\n{status}")

async def edit_game(msg, text, kb=None):
    try:
        if msg.get("photo"):
            await bot.call("editMessageCaption", chat_id=msg["chat"]["id"], message_id=msg["message_id"],
                           caption=text, parse_mode="HTML", reply_markup=kb)
        else:
            await bot.call("editMessageText", chat_id=msg["chat"]["id"], message_id=msg["message_id"],
                           text=text, parse_mode="HTML", reply_markup=kb)
    except TgError as e:
        log.info("edit game: %s", e)

def games_help_text():
    return (f"{HEADER}\n🎮 <b>مینی‌گیم‌های NIRO</b>\n{HEADER}\n"
            "برای شروع در گروه بنویسید: <code>تاس 20</code>، <code>سنگ 20</code>، <code>حدس 20</code> یا <code>دوز 20</code>\n"
            "🎲 تاس: بالاتر از ربات ببرید\n✊ سنگ‌کاغذقیچی: برنده ۲ برابرِ شرط (با کارمزد)\n🔢 حدس: عدد ۱ تا ۶؛ جایزه ۵ برابر در صورت درست\n⭕ دوز: مقابل ربات بازی کنید؛ برد ۲ برابر، مساوی بازپرداخت\n"
            f"شرط هنگام شروع کسر می‌شود؛ اگر بازی خطا کند، مبلغ بازگردانده می‌شود.\n{HEADER}")

async def mini_start(chat, frm, kind, stake, mid):
    uid = frm['id']
    if stake < 1 or stake > 1_000_000:
        return await gsend(chat, "❌ مبلغ شرط باید بین ۱ تا ۱٬۰۰۰٬۰۰۰ الماس باشد.", reply_to=mid)
    if dia(uid) < stake:
        return await gsend(chat, f"❌ موجودی کافی نیست؛ موجودی شما {dia(uid):,} الماس است.", reply_to=mid)
    gid = secrets.token_hex(3)
    MINI_GAMES[gid] = {'uid':uid,'chat':chat,'stake':stake,'kind':kind,'created':now(),'status':'ready','board':['']*9}
    MINI_STORE.mark()
    labels={'dice':'🎲 تاس','rps':'✊ سنگ‌کاغذقیچی','guess':'🔢 حدس عدد','ttt':'⭕ دوز'}
    avatar=await game_avatar(uid)
    card_path=IMG / f'mini_game_{gid}.png'
    game_card(card_path, labels[kind], players=[{'name':frm.get('first_name','کاربر'),'uid':uid,'avatar':avatar,'role':'بازیکن','ring':(245,185,55)}, {'name':'NIRO BOT','uid':'BOT','avatar':None,'role':'حریف','ring':(80,185,255)}], center={'label':'مبلغ شرط','amount':stake,'sub':'مینی‌گیم'}, footer='NIRO SELF • MINI GAME')
    caption=f"{HEADER}\n🎮 <b>{labels[kind]}</b>\n👤 بازیکن: {h(frm.get('first_name','کاربر'))}\n💎 شرط: <b>{stake:,}</b> الماس\nبرای شروع دکمه را بزنید.\n{HEADER}"
    sent=await gsend_photo(chat,card_path,caption,IK([B('▶️ شروع بازی',f'g:m:{gid}:{uid}:start','success'), B('✕ لغو',f'g:m:{gid}:{uid}:cancel','danger')]),reply_to=mid)
    MINI_GAMES[gid]['message_id']=sent['message_id']; MINI_STORE.mark()

async def mini_edit(chat,mid,text,kb=None):
    # Mini-game cards are photos, so update their captions rather than text.
    try:
        await bot.call('editMessageCaption',chat_id=chat,message_id=mid,caption=text,parse_mode='HTML',reply_markup=kb)
    except TgError:
        await bot.call('editMessageText',chat_id=chat,message_id=mid,text=text,parse_mode='HTML',reply_markup=kb)

async def mini_finish(gid, outcome, detail=''):
    g=MINI_GAMES.get(gid)
    if not g: return
    async with ECON_LOCK:
        if g.get('status')!='playing': return
        uid, stake, chat = g['uid'], g['stake'], g['chat']
        fee_pct = int(CFG.get('bet_fee',0))
        if outcome=='win':
            gross=stake* (5 if g['kind']=='guess' else 2)
            fee=gross*fee_pct//100
            add_dia(uid,gross-fee)
            result=f'🏆 برد! پرداخت {gross-fee:,} الماس (کارمزد {fee:,})'
        elif outcome=='draw':
            add_dia(uid,stake)
            result=f'🤝 مساوی؛ {stake:,} الماس بازگشت شد.'
        else:
            result=f'💔 باخت؛ شرط {stake:,} الماس از دست رفت.'
        g['status']='done'; MINI_STORE.mark()
    await gsend(chat, f"{HEADER}\n🎮 <b>نتیجه بازی</b>\n{h(detail)}\n{result}\n💰 موجودی فعلی: {dia(uid):,} الماس\n{HEADER}", reply_to=g.get('message_id'))
    MINI_GAMES.pop(gid,None); MINI_STORE.mark()

async def mini_callback(cb, parts):
    gid=parts[2]; uid=cb['from']['id']; action=parts[4] if len(parts)>4 else ''
    g=MINI_GAMES.get(gid); msg=cb.get('message')
    async def answer(t='', alert=False):
        await bot.call('answerCallbackQuery', callback_query_id=cb['id'], text=t or None, show_alert=alert)
    if not g or g['uid']!=uid: return await answer('این بازی برای شما نیست یا پایان یافته.',True)
    if now()-int(g.get('created',now()))>1800:
        if g.get('status')=='playing': add_dia(uid,g['stake'])
        MINI_GAMES.pop(gid,None); MINI_STORE.mark()
        return await answer('بازی منقضی شد؛ شرط به حساب شما برگشت.',True)
    if g['status']=='ready':
        if action=='cancel': MINI_GAMES.pop(gid,None); MINI_STORE.mark(); return await answer('لغو شد')
        if action!='start': return await answer('نامعتبر',True)
        async with ECON_LOCK:
            if g['status']!='ready': return await answer('این بازی قبلاً شروع شده است.',True)
            if dia(uid)<g['stake']: MINI_GAMES.pop(gid,None); MINI_STORE.mark(); return await answer('الماس کافی نیست',True)
            add_dia(uid,-g['stake'])
            g['status']='playing'; g['message_id']=msg['message_id']; MINI_STORE.mark()
        if g['kind']=='rps':
            await mini_edit(g['chat'],msg['message_id'],text=f"{HEADER}\n✊ انتخاب کن\nشرط: {g['stake']:,} الماس\n{HEADER}",kb=IK([B('✊ سنگ',f'g:m:{gid}:{uid}:r:rock'),B('📄 کاغذ',f'g:m:{gid}:{uid}:r:paper'),B('✂️ قیچی',f'g:m:{gid}:{uid}:r:scissors')]))
        elif g['kind']=='guess':
            await mini_edit(g['chat'],msg['message_id'],text=f"{HEADER}\n🔢 عدد ۱ تا ۶ را حدس بزن؛ جایزه ۵ برابر!\n{HEADER}",kb=IK([B(str(n),f'g:m:{gid}:{uid}:n:{n}') for n in range(1,7)]))
        elif g['kind']=='dice':
            await mini_edit(g['chat'],msg['message_id'],text=f"{HEADER}\n🎲 دکمه پرتاب را بزن. اگر عدد تو از ربات بیشتر شود برنده‌ای؛ مساوی بازپرداخت.\n{HEADER}",kb=IK([B('🎲 پرتاب تاس',f'g:m:{gid}:{uid}:roll')]))
        else:
            await mini_ttt_render(gid, msg['chat']['id'], msg['message_id'])
        return await answer('شرط کسر شد؛ بازی شروع شد')
    if g['status']!='playing': return await answer('این بازی پایان یافته',True)
    kind=g['kind']
    if kind=='rps' and action=='r':
        choice=parts[5] if len(parts)>5 else ''
        bot_choice=random.choice(['rock','paper','scissors']); wins={'rock':'scissors','paper':'rock','scissors':'paper'}
        labels={'rock':'سنگ','paper':'کاغذ','scissors':'قیچی'}
        if choice==bot_choice: outcome='draw'
        elif wins[choice]==bot_choice: outcome='win'
        else: outcome='lose'
        await answer('نتیجه آماده شد')
        return await mini_finish(gid,outcome,f"انتخاب شما: {labels[choice]} | ربات: {labels[bot_choice]}")
    if kind=='guess' and action=='n':
        n=int(parts[5]); target=random.randint(1,6); await answer('حدس ثبت شد')
        return await mini_finish(gid,'win' if n==target else 'lose',f'حدس شما {n}؛ عدد ربات {target}')
    if kind=='dice' and action=='roll':
        # use Telegram dice result for player's animation; opponent score is random
        try:
            sent=await bot.call('sendDice',chat_id=g['chat'],emoji='🎲',reply_to_message_id=g['message_id'])
            player=int(sent.get('dice',{}).get('value',random.randint(1,6)))
        except Exception: player=random.randint(1,6)
        rival=random.randint(1,6); outcome='win' if player>rival else ('draw' if player==rival else 'lose')
        await answer('تاس انداخته شد')
        return await mini_finish(gid,outcome,f'عدد شما {player} | عدد ربات {rival}')
    if kind=='ttt' and action=='cell':
        idx=int(parts[5]); board=g['board']
        async with ECON_LOCK:
            if g.get('status')!='playing': return await answer('بازی پایان یافته است.',True)
            if idx<0 or idx>8 or board[idx]: return await answer('خانه پر است',True)
            board[idx]='X'; MINI_STORE.mark(); outcome=ttt_winner(board)
            if not outcome:
                avail=[i for i,v in enumerate(board) if not v]
                if avail: board[ttt_ai(board)]='O'; MINI_STORE.mark()
                outcome=ttt_winner(board)
        if outcome=='X': await answer('حرکت ثبت شد'); return await mini_finish(gid,'win','دوز: شما بردید')
        if outcome=='O': await answer('ربات حرکت کرد'); return await mini_finish(gid,'lose','دوز: ربات برد')
        if outcome=='draw': await answer('مساوی شد'); return await mini_finish(gid,'draw','دوز مساوی شد')
        await answer('حرکت شما ثبت شد')
        return await mini_ttt_render(gid,msg['chat']['id'],msg['message_id'])
    return await answer('دستور نامعتبر',True)


def ttt_winner(board):
    lines=((0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6))
    for a,b,c in lines:
        if board[a] and board[a]==board[b]==board[c]: return board[a]
    if all(board): return 'draw'
    return None

def ttt_ai(board):
    # Win immediately if possible, otherwise block the player's immediate win.
    for mark in ('O','X'):
        for i,v in enumerate(board):
            if not v:
                test=board.copy(); test[i]=mark
                if ttt_winner(test)==mark: return i
    if not board[4]: return 4
    corners=[i for i in (0,2,6,8) if not board[i]]
    if corners: return random.choice(corners)
    return random.choice([i for i,v in enumerate(board) if not v])

async def mini_ttt_render(gid,chat,mid):
    g=MINI_GAMES[gid]; board=g['board']; symbols={'':'▫️','X':'❌','O':'⭕'}
    kb=[]
    for row in range(3): kb.append([B(symbols[board[i]],f'g:m:{gid}:{g["uid"]}:cell:{i}') for i in range(row*3,row*3+3)])
    await mini_edit(chat,mid,f"{HEADER}\n⭕ دوز | شما ❌ ، ربات ⭕\nشرط: {g['stake']:,} الماس\n{HEADER}",kb=IK(*kb))

async def mini_expiry_loop():
    while True:
        await asyncio.sleep(60)
        expired=[]
        async with ECON_LOCK:
            for gid,g in list(MINI_GAMES.items()):
                if now()-int(g.get('created',now()))>1800:
                    if g.get('status')=='playing':
                        add_dia(g['uid'],g['stake'])
                        expired.append((g['chat'],g.get('message_id'),g['stake']))
                    MINI_GAMES.pop(gid,None)
            if expired: MINI_STORE.mark()
        for chat,mid,stake in expired:
            try: await gsend(chat,f"⌛ بازی به دلیل عدم فعالیت لغو شد؛ {stake:,} الماس به حساب بازیکن برگشت.",reply_to=mid)
            except Exception: log.exception('mini-game timeout notice failed')

async def start_bet(chat, frm, amt, mid):
    uid = frm["id"]
    name = h(frm.get("first_name", "") or "کاربر")
    if amt <= 0 or dia(uid) < amt:
        return await gsend(chat, f"❌ الماس کافی ندارید (موجودی: {dia(uid)})", reply_to=mid)
    card_path = IMG / f"game_start_{chat}_{mid}.png"
    creator_avatar = await game_avatar(uid)
    game_card(card_path, "شروع بازی شرط‌بندی",
              players=[{"name": frm.get("first_name","کاربر"), "uid": uid, "avatar": creator_avatar,
                        "balance": dia(uid), "role":"سازنده", "ring":(245,180,65)},
                       {"name":"منتظر حریف", "uid":"—", "avatar":None, "balance":"—",
                        "role":"بازیکن دوم", "ring":(190,70,255)}],
              center={"label":"مبلغ شرط", "amount":amt, "detail":f"هر نفر: {amt:,} الماس", "sub":"منتظر پیوستن حریف"})
    sent = await gsend_photo(chat, card_path, challenge_text(name, amt))
    key = f"{chat}:{sent['message_id']}"
    BETS[key] = {"creator": uid, "name": name, "amount": amt, "t": now(), "photo": True, "start_mid": mid, "creator_avatar": creator_avatar}
    await bot.call("editMessageReplyMarkup", chat_id=chat, message_id=sent["message_id"],
                   reply_markup=IK([B("⚔️ قبول شرط", f"g:a:{key}", "success"),
                                    B("✕ لغو", f"g:c:{key}", "danger")]))

async def transfer(chat, frm, to, amt, mid):
    uid, tid = frm["id"], to.get("id")
    if not tid or to.get("is_bot") or tid == uid or amt <= 0:
        return await gsend(chat, "❌ روی پیام کاربر دیگری ریپلای کنید", reply_to=mid)
    ensure_user(to)
    async with ECON_LOCK:
        if dia(uid) < amt:
            return await gsend(chat, f"❌ موجودی کافی نیست ({dia(uid)})", reply_to=mid)
        add_dia(uid, -amt)
        add_dia(tid, amt)
    await gsend(chat, f"✅ {amt} الماس از {h(frm.get('first_name', ''))} به "
                      f"{h(to.get('first_name', ''))} منتقل شد", reply_to=mid)

async def on_group(m):
    frm = m.get("from") or {}
    if frm.get("is_bot") or not frm.get("id"):
        return
    text = norm(m.get("text"))
    if not text:
        return
    is_cmd = text in ("موجودی", "💰", "بازی‌ها", "مینی‌گیم‌ها") or re.fullmatch(r"(بازی|انتقال|تاس|سنگ|حدس|دوز)\s+\d{1,7}", text)
    if not is_cmd:
        return
    u, _ = ensure_user(frm)
    if u["ban"]:
        return
    uid, chat, mid = frm["id"], m["chat"]["id"], m["message_id"]
    if text in ("بازی‌ها", "مینی‌گیم‌ها"):
        return await gsend(chat, games_help_text(), reply_to=mid)
    mm = re.fullmatch(r"(تاس|سنگ|حدس|دوز)\s+(\d{1,7})", text)
    if mm:
        kind={"تاس":"dice","سنگ":"rps","حدس":"guess","دوز":"ttt"}[mm.group(1)]
        return await mini_start(chat, frm, kind, int(mm.group(2)), mid)
    if text in ("موجودی", "💰"):
        return await send_balance_card(chat, uid, frm.get("first_name","کاربر"), reply_to=mid)
    mm = re.fullmatch(r"بازی\s+(\d{1,7})", text)
    if mm:
        return await start_bet(chat, frm, int(mm.group(1)), mid)
    mm = re.fullmatch(r"انتقال\s+(\d{1,7})", text)
    if mm and m.get("reply_to_message"):
        return await transfer(chat, frm, m["reply_to_message"].get("from") or {}, int(mm.group(1)), mid)

async def game_cb(cb, parts):
    if len(parts)>1 and parts[1]=="m": return await mini_callback(cb, parts)
    act, uid = parts[1], cb["from"]["id"]
    msg = cb["message"]

    async def answer(t, alert=False):
        await bot.call("answerCallbackQuery", callback_query_id=cb["id"], text=t, show_alert=alert)

    if act == "bal":
        await send_balance_card(msg["chat"]["id"], uid, cb["from"].get("first_name","کاربر"),
                                reply_to=msg["message_id"])
        return await answer("کارت موجودی ارسال شد")

    ensure_user(cb["from"])
    key = ":".join(parts[2:])
    async with ECON_LOCK:
        bet = BETS.get(key)
        if not bet:
            return await answer("⛔ این شرط دیگر فعال نیست", True)
        if act == "c":
            if uid != bet["creator"]:
                return await answer("فقط سازنده می‌تواند لغو کند", True)
            BETS.pop(key, None)
            await edit_game(msg, f"{HEADER}\n✕ شرط لغو شد.\n{HEADER}")
            return await answer("لغو شد")
        if act != "a":
            return await answer("نامعتبر", True)
        if uid == bet["creator"]:
            return await answer("❌ با خودتان نمی‌توانید شرط ببندید", True)
        if now() - bet["t"] > BET_TTL:
            BETS.pop(key, None)
            await edit_game(msg, f"{HEADER}\n⌛ شرط منقضی شد.\n{HEADER}")
            return await answer("منقضی شد", True)
        a = bet["amount"]
        if dia(uid) < a or dia(bet["creator"]) < a:
            return await answer(f"❌ هر دو طرف باید حداقل {a} الماس داشته باشند", True)

        BETS.pop(key, None)
        acc_name = h(cb["from"].get("first_name", "") or "کاربر")
        names = {bet["creator"]: bet["name"], uid: acc_name}
        winner, loser = random.choice([(uid, bet["creator"]), (bet["creator"], uid)])
        fee = a * CFG["bet_fee"] // 100
        add_dia(loser, -a)
        add_dia(winner, a - fee)

    # Fetch both Telegram profile photos and place them on the original game card.
    creator_avatar = await game_avatar(bet["creator"])
    join_avatar = await game_avatar(uid)
    avatars_by_uid = {bet["creator"]: creator_avatar, uid: join_avatar}
    balances_after = {bet["creator"]: dia(bet["creator"]), uid: dia(uid)}
    result_players = [
        {"name": names[winner], "uid": winner, "avatar": avatars_by_uid[winner],
         "balance": balances_after[winner], "role":"برنده", "ring":(245,185,55)},
        {"name": names[loser], "uid": loser, "avatar": avatars_by_uid[loser],
         "balance": balances_after[loser], "role":"بازنده", "ring":(240,65,95)}
    ]
    result_path = IMG / f"game_result_{msg['chat']['id']}_{msg['message_id']}.png"
    game_card(result_path, "نتیجه بازی", players=result_players,
              center={"label":"جایزه برنده", "amount":a-fee, "detail":f"شرط هر نفر: {a:,} الماس", "sub":f"کارمزد: {fee:,} الماس"})
    result = (f"{HEADER}\n🎰 برنده: {names[winner]} (ID: <code>{winner}</code>)\n💔 بازنده: {names[loser]} (ID: <code>{loser}</code>)\n"
              f"🎁 جایزه: {a - fee} الماس\n💵 کارمزد: {fee} الماس\n{HEADER}")
    if msg.get("photo"):
        try:
            await edit_game_photo(msg, result_path, result, BAL_KB)
        except TgError as e:
            log.info("edit game photo: %s", e)
            await edit_game(msg, result, BAL_KB)
    else:
        await edit_game(msg, result, BAL_KB)
    await safe_send(REPORT_CHAT, f"🎰 بازی گروه {msg['chat']['id']}: برنده {winner} | بازنده {loser} | مبلغ {a} | کارمزد {fee}")
    return await answer("نتیجه ثبت شد")

# ============================ Dispatch ==========================
async def on_msg(m):
    ct = m["chat"]["type"]
    if ct in ("group", "supergroup"):
        return await on_group(m)
    if ct != "private":
        return
    frm = m["from"]
    uid = frm["id"]
    if frm.get("is_bot"):
        return
    text = (m.get("text") or "").strip()


    ref = None
    if text.startswith("/start"):
        p = text.split()
        if len(p) > 1 and p[1].startswith("ref_") and p[1][4:].isdigit():
            ref = int(p[1][4:])
    challenge_ref = None
    if text.startswith("/start"):
        start_parts = text.split(maxsplit=1)
        start_payload = start_parts[1].strip() if len(start_parts) > 1 else ""
        if start_payload.startswith("chr_"):
            bits = start_payload.split("_")
            if len(bits) == 3 and bits[1].isalnum() and bits[2].isdigit():
                challenge_ref = (bits[1], int(bits[2]))
    u, new = ensure_user(frm)
    if new and ref and ref != uid and str(ref) in USERS:
        u["ref"] = ref
        USERS[str(ref)]["d"] += CFG["ref_reward"]
        USERS[str(ref)]["refs"] += 1
        users_store.mark()
        await safe_send(ref, f"🎁 یک نفر با لینک شما وارد شد؛ <b>{CFG['ref_reward']}</b> الماس گرفتید.")
    if new and challenge_ref:
        challenge_record_referral(uid, challenge_ref[0], challenge_ref[1])
    if u["ban"] and not is_admin(uid):
        return
    if not CFG["bot_on"] and not is_admin(uid):
        return await safe_send(uid, "🛠 ربات موقتاً در دست تعمیر است")
    missing = await missing_chans(uid)
    if missing:
        STEP.pop(uid, None)
        return await send_join(uid, missing)
    if text.startswith("/start"):
        payload = text.split(maxsplit=1)[1].strip() if len(text.split(maxsplit=1)) > 1 else ""
        if payload.startswith("chj_"):
            cid = payload[4:]
            joined = challenge_join(uid, cid)
            if not joined:
                return await safe_send(uid, "⛔ این چالش فعال نیست یا پایان یافته است.")
            personal_link, challenge = joined
            return await safe_send(
                uid,
                "🏆 <b>با موفقیت وارد چالش شدی!</b>\n\n"
                f"هدف: <b>{challenge['target']}</b> رفرال\n"
                f"جایزه: <b>{challenge['reward']}</b> الماس\n\n"
                "لینک اختصاصی دعوت شما:\n"
                f"<code>{personal_link}</code>\n\n"
                "کاربران جدیدی که از لینک اختصاصی شما وارد شوند، برایتان حساب می‌شوند."
            )
        if payload.startswith("mini_"):
            target = payload[5:]
            mini_actions = {"buy": act_buy, "games": act_games, "group": act_group,
                            "free": act_free, "account": act_account, "activate": act_activate,
                            "manage": act_manage}
            STEP.pop(uid, None)
            await cleanup_temp(uid)
            if target == "balance":
                return await send_balance_card(uid, uid, frm.get("first_name", "کاربر"))
            if target in mini_actions:
                return await mini_actions[target](uid)
    if text.startswith("/start") or text == "/menu":
        STEP.pop(uid, None)
        await cleanup_temp(uid)
        return await show_menu(uid)
    key = restyle(text)
    if (text == "/panel" or key == restyle(M_ADM)) and is_admin(uid):
        STEP.pop(uid, None)
        return await admin_home(uid)
    if key in MENU_ACTIONS:
        STEP.pop(uid, None)
        await cleanup_temp(uid)
        return await MENU_ACTIONS[key](uid)
    st = STEP.get(uid)
    if st:
        return await on_step(uid, m, text, st)
    await show_menu(uid)

async def cb_panel(cb):
    uid, data, iid = cb["from"]["id"], cb["data"], cb["inline_message_id"]
    if data == "p:close":
        r = RUN.get(uid)
        await bot.call("answerCallbackQuery", callback_query_id=cb["id"])
        try:
            if r:
                return await r.delete_panels()
        except Exception as e:
            log.info("close panel: %s", e)
        return await edit_inline(iid, "✖️ پنل بسته شد", {"inline_keyboard": []})
    toast, route = await panel_action(uid, iid, data)
    await bot.call("answerCallbackQuery", callback_query_id=cb["id"], text=(toast or "")[:190] or None,
                   show_alert=data.startswith("p:i:"))
    if str(uid) in SELFS:
        await refresh_panel(uid, iid, route, note=toast or "")

async def on_cb(cb):
    uid, data = cb["from"]["id"], cb.get("data", "")
    if cb.get("inline_message_id") and data.startswith("p:"):
        return await cb_panel(cb)
    if not cb.get("message"):
        return await bot.call("answerCallbackQuery", callback_query_id=cb["id"])
    ensure_user(cb["from"])
    MENU_MSG[uid] = cb["message"]
    parts = data.split(":")
    if USERS[str(uid)]["ban"] and not is_admin(uid):
        return await bot.call("answerCallbackQuery", callback_query_id=cb["id"])

    if parts[0] == "m":
        actions = {
            "activate": act_activate,
            "account": act_account,
            "manage": act_manage,
            "buy": act_buy,
            "help": act_help,
            "free": act_free,
            "games": act_games,
            "group": act_group,
            "rep": act_rep,
        }

        if len(parts) >= 3 and parts[1] == "custom":
            await bot.call("answerCallbackQuery", callback_query_id=cb["id"])
            STEP.pop(uid, None)
            return await custom_open(uid, parts[2])

        if len(parts) != 2:
            return await bot.call("answerCallbackQuery", callback_query_id=cb["id"])

        if parts[1] == "admin":
            if not is_admin(uid):
                return await bot.call(
                    "answerCallbackQuery",
                    callback_query_id=cb["id"],
                    text="⛔ فقط مدیر",
                    show_alert=True
                )
            await bot.call("answerCallbackQuery", callback_query_id=cb["id"])
            return await admin_home(uid)

        action = actions.get(parts[1])
        if not action:
            return await bot.call("answerCallbackQuery", callback_query_id=cb["id"])

        await bot.call("answerCallbackQuery", callback_query_id=cb["id"])
        STEP.pop(uid, None)
        await cleanup_temp(uid)
        return await action(uid)

    if parts[0] == "rep":
        await bot.call("answerCallbackQuery", callback_query_id=cb["id"])
        if len(parts) >= 3:
            action, bid = parts[1], parts[2]
            rec = REPS.get(str(bid))
            if not rec or int(rec.get("owner", 0)) != uid:
                return await safe_send(uid, "⛔ دسترسی ندارید.")
            if action == "m": return await rep_panel(uid, bid)
            if action == "start":
                try: await start_rep(str(bid)); rec["running"] = True; rep_store.mark()
                except Exception as e: return await safe_send(uid, f"❌ اجرا نشد: {h(str(e)[:150])}")
                return await rep_panel(uid, bid)
            if action == "stop":
                await stop_rep(str(bid)); rec["running"] = False; rep_store.mark()
                return await rep_panel(uid, bid)
            if action == "confirmdel":
                return await safe_send(uid, "⚠️ حذف، ربات را از NIRO پاک می‌کند ولی توکن را در BotFather با /revoke باطل کنید.", IK([B("🗑 تأیید حذف", f"rep:delete:{bid}", "danger"), B("لغو", f"rep:m:{bid}", "primary")]))
            if action == "delete":
                await stop_rep(str(bid)); REPS.pop(str(bid), None); rep_store.mark()
                return await safe_send(uid, "🗑 از سیستم حذف شد. برای بی‌اعتبارکردن توکن، در BotFather /revoke بزنید.", IK([B("بازگشت", "u:rep:list", "primary")]))
        return
    if parts[0] == "g":
        return await game_cb(cb, parts)
    if parts[0] == "a" and not is_admin(uid):
        return await bot.call("answerCallbackQuery", callback_query_id=cb["id"], text="⛔", show_alert=True)
    if parts[0] not in ("a", "u") or len(parts) < 2:
        return await bot.call("answerCallbackQuery", callback_query_id=cb["id"])
    # daily / chk خودشان با پیام هشدار پاسخ می‌دهند
    if not (parts[0] == "u" and parts[1] in ("daily", "chk")):
        await bot.call("answerCallbackQuery", callback_query_id=cb["id"])
    if parts[0] == "a":
        return await admin_cb(cb, uid, parts)
    return await user_cb(cb, uid, parts)

async def on_inline(q):
    uid = q["from"]["id"]
    if q.get("query", "").strip() != "panel":
        return await bot.call("answerInlineQuery", inline_query_id=q["id"], results=[], cache_time=0)

    if uid in RUN:
        t, kb = render(uid, "home")
        photo_id = await panel_fid(uid)

        if photo_id:
            res = {
                "type": "photo",
                "id": "panel",
                "photo_file_id": photo_id,
                "caption": t,
                "parse_mode": "HTML",
                "reply_markup": kb
            }
        else:
            # اگر عکس پروفایل در دسترس نبود، پنل متنی قبلی حفظ شود
            res = {
                "type": "article",
                "id": "panel",
                "title": "پنل سلف",
                "description": "باز کردن پنل",
                "input_message_content": {"message_text": t, "parse_mode": "HTML"},
                "reply_markup": kb
            }
    else:
        res = {
            "type": "article",
            "id": "off",
            "title": "سلف فعال نیست",
            "input_message_content": {
                "message_text": "❌ سلف شما فعال نیست. از ربات سازنده فعالسازی کنید."
            }
        }

    await bot.call(
        "answerInlineQuery",
        inline_query_id=q["id"],
        results=[res],
        cache_time=0,
        is_personal=True
    )

async def rep_child_update(api, bid, owner, update):
    msg = update.get("message")
    cb = update.get("callback_query")
    if msg and msg.get("chat", {}).get("type") == "private":
        uid = msg.get("from", {}).get("id")
        text = (msg.get("text") or "").strip()
        if text.startswith("/start") or text in ("🎮 بازی‌ها", "بازی‌ها"):
            rows = [[B("🎮 بازی‌ها", "child:games", "success")]]
            if GAME_GROUP_LINK: rows.append([B("👥 گروه بازی", url=GAME_GROUP_LINK, style="primary")])
            rows.append([B("🛟 پشتیبانی", url=f"https://t.me/{SUPPORT}", style="primary")])
            await api.call("sendMessage", chat_id=uid, text=f"🤖 به @{REPS[bid].get('display_username') or REPS[bid].get('username','')} خوش آمدید\nاین ربات نمایندگی NIRO است.", reply_markup=IK(*rows))
        elif text == "/games":
            if GAME_GROUP_LINK: await api.call("sendMessage", chat_id=uid, text="برای بازی وارد گروه شوید.", reply_markup=IK([B("ورود به گروه بازی", url=GAME_GROUP_LINK, style="success")]))
            else: await api.call("sendMessage", chat_id=uid, text="لینک گروه هنوز تنظیم نشده است.")
        elif text.startswith("/help"):
            await api.call("sendMessage", chat_id=uid, text="برای بازی و شرط‌بندی به گروه رسمی مراجعه کنید.")
    if cb:
        uid = cb.get("from", {}).get("id")
        await api.call("answerCallbackQuery", callback_query_id=cb["id"])
        if cb.get("data") == "child:games" and GAME_GROUP_LINK:
            await api.call("sendMessage", chat_id=uid, text="🎮 بازی در گروه رسمی انجام می‌شود.", reply_markup=IK([B("👥 ورود به گروه", url=GAME_GROUP_LINK, style="success")]))

async def rep_poll(bid, api, owner):
    offset = 0
    await api.call("deleteWebhook")
    while True:
        try:
            updates = await api.call("getUpdates", offset=offset, timeout=40, allowed_updates=["message", "callback_query"])
            for u in updates:
                offset = u["update_id"] + 1
                try: await rep_child_update(api, bid, owner, u)
                except Exception: log.warning("rep update %s failed", bid)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("rep polling %s: %s", bid, str(e)[:120])
            await asyncio.sleep(4)

async def start_rep(bid):
    """Launch the representative as a full isolated copy of this NIRO bot."""
    bid = str(bid)
    if bid in REP_RUN:
        proc = REP_RUN[bid].get("process")
        if proc and proc.poll() is None:
            return
        REP_RUN.pop(bid, None)
    rec = REPS[bid]
    if not rec.get("enabled", True):
        raise RuntimeError("نمایندگی از پنل اصلی غیرفعال شده است")
    token = rep_token_decrypt(rec["owner"], bid, rec["enc"])
    child_data = DATA / "representatives" / bid
    child_data.mkdir(parents=True, exist_ok=True)
    log_path = DATA / "representative_logs"
    log_path.mkdir(parents=True, exist_ok=True)
    log_file = open(log_path / f"{bid}.log", "a", encoding="utf-8")
    child_env = os.environ.copy()
    child_env.update({
        "BOT_TOKEN": token,
        "OWNERS": str(rec["owner"]),
        "DATA_DIR": str(child_data),
        "NIRO_REP_CHILD": "1",
        "CHANNEL": str(rec.get("force_channel", CHANNEL) or ""),
        "SUPPORT": SUPPORT,
        "GAME_GROUP_LINK": str(rec.get("game_group", GAME_GROUP_LINK) or ""),
        "REP_GAME_GROUP_ID": str(rec.get("game_group_id", 0) or 0),
        "REP_FORCE_JOIN": "1" if rec.get("force_channel", CHANNEL) else "0",
    })
    # Keep the same encryption key if configured by Railway; otherwise each instance
    # creates and retains its own key inside its own persistent data directory.
    proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve())],
                            env=child_env, cwd=str(Path(__file__).resolve().parent),
                            stdout=log_file, stderr=subprocess.STDOUT)
    REP_RUN[bid] = {"process": proc, "log": log_file}
    await asyncio.sleep(1.2)
    if proc.poll() is not None:
        log_file.close()
        REP_RUN.pop(bid, None)
        raise RuntimeError(f"نمایندگی با کد {proc.returncode} متوقف شد؛ گزارش در {log_path / (bid + '.log')} است")

async def stop_rep(bid):
    item = REP_RUN.pop(str(bid), None)
    if not item:
        return
    proc = item.get("process")
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            await asyncio.wait_for(asyncio.to_thread(proc.wait), timeout=8)
        except asyncio.TimeoutError:
            proc.kill()
            await asyncio.to_thread(proc.wait)
    f = item.get("log")
    if f:
        try: f.close()
        except Exception: pass

async def resume_reps():
    for bid, rec in list(REPS.items()):
        if rec.get("running"):
            try: await start_rep(bid)
            except Exception as e:
                log.warning("representative bot %s restore failed: %s", bid, e)
                rec["running"] = False; rep_store.mark()
            await asyncio.sleep(0.5)

async def dispatch(u):
    obj = u.get("message") or u.get("callback_query") or u.get("inline_query") or {}
    key = obj.get("from", {}).get("id")
    async with LOCKS.setdefault(key, asyncio.Lock()):
        try:
            if "message" in u:
                await on_msg(u["message"])
            elif "callback_query" in u:
                await on_cb(u["callback_query"])
            elif "inline_query" in u:
                await on_inline(u["inline_query"])
        except Exception:
            log.exception("update failed")

async def poll():
    offset = 0
    while True:
        try:
            ups = await bot.call("getUpdates", offset=offset, timeout=50,
                                 allowed_updates=["message", "callback_query", "inline_query"])
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("getUpdates: %s", e)
            await asyncio.sleep(3)
            continue
        for u in ups:
            offset = u["update_id"] + 1
            asyncio.create_task(dispatch(u))

# ============================ NIRO Mini App (same process) ======
from aiohttp import web

WEBAPP_URL = env("NIRO_WEBAPP_URL")
if not WEBAPP_URL and env("RAILWAY_PUBLIC_DOMAIN"):
    WEBAPP_URL = "https://" + env("RAILWAY_PUBLIC_DOMAIN")
if not WEBAPP_URL:
    WEBAPP_URL = "https://yasen-production.up.railway.app"
WEBAPP_URL = WEBAPP_URL.rstrip("/")
WEB_DIR = Path(__file__).resolve().parent / "web"


def verify_webapp_init_data(init_data: str):
    """Verify Telegram WebApp initData using the official HMAC-SHA256 scheme."""
    if not init_data or not BOT_TOKEN:
        return None
    try:
        pairs = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
        received = pairs.pop("hash", "")
        auth_date = int(pairs.get("auth_date", "0"))
        if not received or abs(now() - auth_date) > 86400:
            return None
        check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received):
            return None
        user = json.loads(pairs.get("user", "{}"))
        uid = int(user.get("id", 0))
        if uid <= 0:
            return None
        return user
    except Exception:
        return None


def mini_self_is_active(uid):
    try:
        meta = SELFS.get(str(uid)) or {}
        return bool(
            uid in RUN
            and int(meta.get("expire", 0)) > now()
            and vault.exists(uid)
        )
    except Exception:
        return False


@web.middleware
async def mini_auth_middleware(request, handler):
    if request.path in ("/health", "/app", "/") or request.path.startswith("/assets/"):
        return await handler(request)
    raw = request.headers.get("X-Telegram-Init-Data", "")
    tg_user = verify_webapp_init_data(raw)
    if not tg_user:
        return web.json_response({"ok": False, "error": "unauthorized", "message": "لطفاً Mini App را از داخل ربات NIRO باز کنید."}, status=401)
    uid = int(tg_user["id"])
    if USERS.get(str(uid), {}).get("ban") and not is_admin(uid):
        return web.json_response({"ok": False, "message": "دسترسی این حساب محدود شده است."}, status=403)
    if not CFG.get("bot_on", True) and not is_admin(uid):
        return web.json_response({"ok": False, "message": "ربات موقتاً در حالت تعمیرات است."}, status=503)
    missing = await missing_chans(uid)
    if missing:
        return web.json_response({"ok": False, "message": "ابتدا در کانال‌های اجباری ربات عضو شوید: " + ", ".join("@" + x for x in missing)}, status=403)
    request["tg_user"] = tg_user
    if request.path.startswith("/api/agency/") and not is_admin(uid):
        return web.json_response({"ok": False, "error": "forbidden", "message": "بخش نمایندگی فقط برای مدیران فعال است."}, status=403)
    if request.path.startswith("/api/") and request.path != "/api/me" and not mini_self_is_active(uid):
        return web.json_response({"ok": False, "error": "self_inactive", "message": "برای استفاده از امکانات، ابتدا سلف خود را فعال کنید."}, status=403)
    return await handler(request)


async def mini_health(request):
    return web.json_response({"ok": True, "service": "NIRO SELF", "mini_app": True})


async def mini_index(request):
    f = WEB_DIR / "index.html"
    if not f.exists():
        return web.Response(text="NIRO Mini App is not installed", status=503)
    return web.FileResponse(f)


async def mini_me(request):
    tg = request["tg_user"]
    uid = int(tg["id"])
    u, _ = ensure_user(tg)
    self_rec = SELFS.get(str(uid), {})
    created = u.get("t", now())
    me = {
        "id": uid, "name": u.get("name") or tg.get("first_name") or "کاربر",
        "username": u.get("un") or tg.get("username") or "",
        "photo_url": tg.get("photo_url", ""), "balance": int(u.get("d", 0)),
        "referrals": int(u.get("refs", 0)), "daily_reward": int(CFG.get("daily", 1)),
        "daily_ready": now() - int(u.get("daily", 0)) >= 86400,
        "self_status": self_status(uid), "self_active": mini_self_is_active(uid), "is_admin": is_admin(uid), "is_owner": is_owner(uid),
        "joined_at": datetime.fromtimestamp(created, TZ).strftime("%Y/%m/%d"),
        "bot_username": BOT.get("username", ""),
        "support": SUPPORT, "game_group": GAME_GROUP_LINK,
        "ref_link": f"https://t.me/{BOT.get('username','')}?start=ref_{uid}" if BOT.get("username") else ""
    }
    return web.json_response({"ok": True, "user": me})


async def mini_daily(request):
    tg = request["tg_user"]; uid = int(tg["id"])
    u, _ = ensure_user(tg)
    async with LOCKS.setdefault(uid, asyncio.Lock()):
        if now() - int(u.get("daily", 0)) < 86400:
            return web.json_response({"ok": False, "error": "already_claimed", "message": "جایزه امروز را قبلاً دریافت کرده‌اید."}, status=409)
        reward = max(0, int(CFG.get("daily", 1)))
        u["daily"] = now(); u["d"] = int(u.get("d", 0)) + reward
        users_store.mark()
    return web.json_response({"ok": True, "message": f"{reward} الماس به حساب شما اضافه شد.", "balance": int(u["d"])})


async def mini_referral(request):
    tg = request["tg_user"]; uid = int(tg["id"])
    u, _ = ensure_user(tg)
    link = f"https://t.me/{BOT.get('username','')}?start=ref_{uid}"
    return web.json_response({"ok": True, "link": link, "count": int(u.get("refs", 0)), "reward": int(CFG.get("ref_reward", 0))})


async def mini_games(request):
    tg = request["tg_user"]; uid = int(tg["id"])
    # Return only public, non-expired game records; never expose internal state or other users' balances.
    items = []
    for gid, game in list(MINI_GAMES.items())[-30:]:
        if not isinstance(game, dict):
            continue
        status = str(game.get("status", "waiting"))
        if status in ("waiting", "playing", "active", "ready"):
            items.append({"id": str(gid), "status": status, "created": int(game.get("created", now()))})
    return web.json_response({"ok": True, "games": items, "group_link": GAME_GROUP_LINK})



async def mini_arcade_wheel(request):
    tg = request["tg_user"]
    uid = int(tg["id"])
    ensure_user(tg)

    try:
        data = await request.json()
        stake = int(data.get("stake", 0))
        request_id = str(data.get("request_id", ""))
        if stake < 1 or stake > 1000000:
            raise ValueError()
        if not (8 <= len(request_id) <= 80) or not request_id.replace("-", "").replace("_", "").isalnum():
            raise ValueError()
    except Exception:
        return web.json_response(
            {"ok": False, "message": "مقدار شرط باید بین ۱ تا ۱٬۰۰۰٬۰۰۰ الماس باشد."},
            status=400
        )

    async with ECON_LOCK:
        history = ARCADE_DATA.setdefault("rounds", {})
        user_history = history.setdefault(str(uid), [])

        # Prevent duplicate processing of the same spin request.
        previous = next((x for x in reversed(user_history) if x.get("request_id") == request_id), None)
        if previous:
            return web.json_response({
                "ok": True,
                "symbol": previous.get("symbol", "🎡"),
                "result": previous["result"],
                "stake": previous["stake"],
                "multiplier": previous["multiplier"],
                "payout": previous["payout"],
                "balance": dia(uid),
                "duplicate": True
            })

        balance = dia(uid)
        if stake > balance:
            return web.json_response(
                {"ok": False, "message": "موجودی الماس شما کافی نیست."},
                status=400
            )

        # Server-side result. Multipliers include the returned stake.
        roll = secrets.randbelow(100)
        if roll < 45:
            multiplier, symbol, label = 0, "💥", "باخت"
        elif roll < 75:
            multiplier, symbol, label = 1, "💎", "بازگشت شرط"
        elif roll < 93:
            multiplier, symbol, label = 2, "✨", "دو برابر"
        elif roll < 99:
            multiplier, symbol, label = 3, "🔥", "سه برابر"
        else:
            multiplier, symbol, label = 5, "👑", "جایزه ویژه"

        payout = stake * multiplier
        add_dia(uid, payout - stake)

        record = {
            "time": now(),
            "request_id": request_id,
            "stake": stake,
            "symbol": symbol,
            "multiplier": multiplier,
            "payout": payout,
            "result": label
        }
        user_history.append(record)
        del user_history[:-30]

        ARCADE_STORE.mark()
        users_store.mark()

        new_balance = dia(uid)

    return web.json_response({
        "ok": True,
        "symbol": symbol,
        "result": label,
        "stake": stake,
        "multiplier": multiplier,
        "payout": payout,
        "balance": new_balance
    })


async def mini_arcade_history(request):
    uid = str(int(request["tg_user"]["id"]))
    items = ARCADE_DATA.get("rounds", {}).get(uid, [])
    return web.json_response({"ok": True, "history": items[-10:]})

async def mini_support(request):
    return web.json_response({"ok": True, "username": SUPPORT, "url": f"https://t.me/{SUPPORT}" if SUPPORT else ""})



# ================= NIRO AGENCY MINI APP V1 =================

def agency_public_record(bid, rec):
    status = rec.get("status")
    if not status:
        status = "approved" if rec.get("enabled", True) else "suspended"
    return {
        "id": str(bid),
        "username": str(rec.get("display_username") or rec.get("username") or ""),
        "name": str(rec.get("name") or ""),
        "owner": int(rec.get("owner", 0)),
        "status": status,
        "running": bool(
            REP_RUN.get(str(bid))
            and REP_RUN[str(bid)].get("process")
            and REP_RUN[str(bid)]["process"].poll() is None
        ),
        "created": int(rec.get("created", 0))
    }

async def mini_agency_mine(request):
    uid = int(request["tg_user"]["id"])
    items = []
    for bid, rec in list(REPS.items()):
        if int(rec.get("owner", 0)) == uid:
            items.append(agency_public_record(bid, rec))
    return web.json_response({
        "ok": True,
        "bots": items,
        "display_price": int(AGENCY_SETTINGS.get("display_price", 0))
    })

async def mini_agency_register(request):
    return web.json_response({
        "ok": False,
        "message": "ثبت نمایندگی فقط از داخل ربات تلگرام امکان‌پذیر است."
    }, status=403)


async def mini_agency_admin_list(request):
    uid = int(request["tg_user"]["id"])
    if not is_owner(uid):
        return web.json_response({"ok": False, "message": "دسترسی مالک لازم است."}, status=403)

    items = [
        agency_public_record(bid, rec)
        for bid, rec in list(REPS.items())
    ]
    return web.json_response({"ok": True, "bots": items})

async def mini_agency_admin_settings(request):
    uid = int(request["tg_user"]["id"])
    if not is_owner(uid):
        return web.json_response({"ok": False, "message": "دسترسی مالک لازم است."}, status=403)

    if request.method == "GET":
        return web.json_response({
            "ok": True,
            "display_price": int(AGENCY_SETTINGS.get("display_price", 0))
        })

    try:
        data = await request.json()
        price = int(data.get("display_price", 0))
        if price < 0 or price > 1000000000:
            raise ValueError()
    except Exception:
        return web.json_response({"ok": False, "message": "قیمت نامعتبر است."}, status=400)

    AGENCY_SETTINGS["display_price"] = price
    agency_settings_store.mark()
    return web.json_response({"ok": True, "message": "قیمت نمایندگی ذخیره شد.", "display_price": price})

async def mini_agency_admin_action(request):
    uid = int(request["tg_user"]["id"])
    if not is_owner(uid):
        return web.json_response({"ok": False, "message": "دسترسی مالک لازم است."}, status=403)

    try:
        data = await request.json()
        bid = str(data.get("bot_id", "")).strip()
        action = str(data.get("action", "")).strip()
    except Exception:
        return web.json_response({"ok": False, "message": "درخواست نامعتبر است."}, status=400)

    if bid not in REPS:
        return web.json_response({"ok": False, "message": "ربات پیدا نشد."}, status=404)

    rec = REPS[bid]

    async with AGENCY_LOCK:
        if action == "approve":
            rec["enabled"] = True
            rec["status"] = "approved"
            rec["running"] = True
            rep_store.mark()
            try:
                await start_rep(bid)
                rec["running"] = True
                rec["status"] = "running"
                rep_store.mark()
                return web.json_response({"ok": True, "message": "نمایندگی تأیید و اجرا شد."})
            except Exception as e:
                rec["running"] = False
                rec["status"] = "approved"
                rep_store.mark()
                log.warning("agency approve %s failed: %s", bid, e)
                return web.json_response({"ok": False, "message": "تأیید شد اما اجرا نشد؛ گزارش سرور را بررسی کنید."}, status=500)

        if action == "stop":
            await stop_rep(bid)
            rec["running"] = False
            rec["status"] = "stopped"
            rep_store.mark()
            return web.json_response({"ok": True, "message": "ربات متوقف شد."})

        if action == "suspend":
            await stop_rep(bid)
            rec["enabled"] = False
            rec["running"] = False
            rec["status"] = "suspended"
            rep_store.mark()
            return web.json_response({"ok": True, "message": "نمایندگی تعلیق شد."})

        if action == "reject":
            await stop_rep(bid)
            REPS.pop(bid, None)
            rep_store.mark()
            return web.json_response({"ok": True, "message": "درخواست نمایندگی رد و حذف شد."})

        return web.json_response({"ok": False, "message": "عملیات ناشناخته است."}, status=400)

# ================= END NIRO AGENCY MINI APP V1 =================


async def start_mini_server():
    if REP_CHILD_MODE:
        return None
    app = web.Application(middlewares=[mini_auth_middleware], client_max_size=64 * 1024)
    app.router.add_get("/health", mini_health)
    app.router.add_get("/", mini_index)
    app.router.add_get("/app", mini_index)
    app.router.add_get("/api/me", mini_me)
    app.router.add_post("/api/daily/claim", mini_daily)
    app.router.add_get("/api/referral", mini_referral)
    app.router.add_get("/api/games", mini_games)
    app.router.add_post("/api/arcade/wheel", mini_arcade_wheel)
    app.router.add_get("/api/arcade/history", mini_arcade_history)
    app.router.add_get("/api/support", mini_support)

    app.router.add_get("/api/agency/mine", mini_agency_mine)
    app.router.add_post("/api/agency/register", mini_agency_register)
    app.router.add_get("/api/agency/admin/list", mini_agency_admin_list)
    app.router.add_get("/api/agency/admin/settings", mini_agency_admin_settings)
    app.router.add_post("/api/agency/admin/settings", mini_agency_admin_settings)
    app.router.add_post("/api/agency/admin/action", mini_agency_admin_action)
    runner = web.AppRunner(app, access_log=log)
    await runner.setup()
    port = int(env("PORT", "8080") or 8080)
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info("🌐 NIRO Mini App running on port %s (%s)", port, WEBAPP_URL or "URL not configured")
    return runner

# ============================ Background ========================
async def expiry_loop():
    while True:
        await asyncio.sleep(300)
        t = now()
        for k, v in list(SELFS.items()):
            uid = int(k)
            if v.get("active") and v["expire"] <= t:
                await stop_self(uid)
                await safe_send(uid, "⌛️ اشتراک سلف شما تمام شد. از «مدیریت سلف» تمدید کنید.")
            elif v.get("active") and v["expire"] - t < 3 * 86400 and not v.get("warned"):
                v["warned"] = True
                selfs_store.mark()
                await safe_send(uid, f"⏰ اشتراک سلف شما {fmt_remaining(v['expire'])} دیگر تمام می‌شود.")
        for uid, tmp in list(TEMP.items()):
            if t - tmp["t"] > 600:
                STEP.pop(uid, None)
                await cleanup_temp(uid)

async def resume_selfs():
    for k, v in list(SELFS.items()):
        if v.get("active") and v["expire"] > now():
            ok, err = await start_self(int(k))
            if not ok:
                await safe_send(int(k), f"⚠️ {err}")
            await asyncio.sleep(1.5)

async def shutdown():
    runner = globals().get("MINI_WEB_RUNNER")
    if runner:
        await runner.cleanup()
    for bid in list(REP_RUN):
        await stop_rep(bid)
    for uid in list(RUN):
        await RUN.pop(uid).stop()
    for s in JStore._all:
        s.flush()
    if bot.sess:
        await bot.sess.close()

async def main():
    me = await bot.call("getMe")
    BOT.update(id=me["id"], username=me["username"])
    if not me.get("supports_inline_queries"):
        log.warning("⚠️ Inline Mode خاموش است! در BotFather: /setinline را بزنید وگرنه پنل Saved Messages کار نمی‌کند.")
    await bot.call("deleteWebhook")

    # یک‌بار: ۳۰۰ الماس شروع برای کاربران قدیمی که قبلاً این هدیه را نگرفته‌اند
    for u in USERS.values():
        if not u.get("sb"):
            u["d"] = u.get("d", 0) + CFG["start_bal"]
            u["sb"] = True
    users_store.mark()

    global MINI_WEB_RUNNER
    MINI_WEB_RUNNER = await start_mini_server()
    asyncio.create_task(flusher())
    asyncio.create_task(expiry_loop())
    asyncio.create_task(mini_expiry_loop())
    asyncio.create_task(resume_selfs())
    asyncio.create_task(resume_reps())
    task = asyncio.create_task(poll())
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, task.cancel)
        except NotImplementedError:
            pass
    log.info("✅ @%s آماده است", BOT["username"])
    if not WEBAPP_URL:
        log.warning("NIRO_WEBAPP_URL / RAILWAY_PUBLIC_DOMAIN تنظیم نیست؛ دکمه Mini App لینک ندارد")
    try:
        await task
    except asyncio.CancelledError:
        pass
    finally:
        await shutdown()

if __name__ == "__main__":
    asyncio.run(main())
