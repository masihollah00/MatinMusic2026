"""MATIN MUSIC VIP — Persian Telegram group music bot.

Implemented in this build:
- Persian start/help menus and inline navigation
- Persistent SQLite users, groups, admins, subscriptions, and request queue
- Owner/admin access control and subscription administration
- VIP plan display and safe manual activation workflow
- Audio-file reply requests, per-group queue, queue display, skip/remove/clear
- PyTgCalls playback when the group already has an active voice chat

Important: automatic voice-chat creation, online payment processing, audio catalogue
search, and automatic stream-end advancement are deliberately not advertised as
working until their Telegram/provider integrations are implemented and tested.
"""
from __future__ import annotations

import asyncio
import html
import logging
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pyrogram import Client, filters
from pyrogram.enums import ChatType, ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

load_dotenv()
BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
MEDIA = DATA / "media"
DATA.mkdir(exist_ok=True)
MEDIA.mkdir(exist_ok=True)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("matinmusic")
OWNER_ID = 8551698739  # Matin: fixed owner Telegram ID
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
def read_int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name, str(default)).strip()
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise RuntimeError(f"Environment variable {name} must be a whole number.")
    if not minimum <= value <= maximum:
        raise RuntimeError(f"Environment variable {name} must be between {minimum} and {maximum}.")
    return value

API_ID = read_int_env("API_ID", 0, 0, 2147483647)
API_HASH = os.getenv("API_HASH", "").strip()
PLAYER_SESSION = os.getenv("PLAYER_SESSION_STRING", "").strip()
DB_PATH = Path(os.getenv("DB_PATH", str(DATA / "matinmusic.sqlite3"))).expanduser()
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
MAX_QUEUE = read_int_env("MAX_QUEUE_PER_GROUP", 30, 1, 500)
PLANS = {2: "۲ ماهه", 3: "۳ ماهه", 6: "۶ ماهه", 12: "۱۲ ماهه"}
PRICE_TEXT = os.getenv("PLAN_PRICES_TEXT", "قیمت هر پلن از پنل مالک تنظیم می‌شود.")
MINI_APP_URL = os.getenv("MINI_APP_URL", "https://masihollah00.github.io/MatinMusic2026/").strip()
DB_LOCK = asyncio.Lock()

def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con

def init_db() -> None:
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
          joined_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS groups(
          chat_id INTEGER PRIMARY KEY, title TEXT, created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS admins(
          user_id INTEGER PRIMARY KEY, added_by INTEGER NOT NULL, added_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS subscriptions(
          user_id INTEGER PRIMARY KEY, starts_at INTEGER NOT NULL,
          expires_at INTEGER NOT NULL, plan_months INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'active', granted_by INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS queue(
          id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER NOT NULL,
          requester_id INTEGER NOT NULL, requester_name TEXT NOT NULL,
          file_id TEXT NOT NULL, title TEXT NOT NULL, duration INTEGER DEFAULT 0,
          created_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_queue_chat ON queue(chat_id,id);
        CREATE TABLE IF NOT EXISTS favorites(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          file_id TEXT NOT NULL, title TEXT NOT NULL, duration INTEGER DEFAULT 0,
          created_at INTEGER NOT NULL, UNIQUE(user_id,file_id)
        );
        CREATE INDEX IF NOT EXISTS idx_favorites_user ON favorites(user_id,id);
        CREATE TABLE IF NOT EXISTS playlists(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          name TEXT NOT NULL, created_at INTEGER NOT NULL,
          UNIQUE(user_id,name)
        );
        CREATE TABLE IF NOT EXISTS playlist_tracks(
          id INTEGER PRIMARY KEY AUTOINCREMENT, playlist_id INTEGER NOT NULL,
          file_id TEXT NOT NULL, title TEXT NOT NULL, duration INTEGER DEFAULT 0,
          created_at INTEGER NOT NULL,
          UNIQUE(playlist_id,file_id),
          FOREIGN KEY(playlist_id) REFERENCES playlists(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_playlists_user ON playlists(user_id,id);
        CREATE INDEX IF NOT EXISTS idx_playlist_tracks ON playlist_tracks(playlist_id,id);
        CREATE TABLE IF NOT EXISTS audit(
          id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id INTEGER NOT NULL,
          action TEXT NOT NULL, target_id INTEGER, details TEXT,
          created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS settings(
          key TEXT PRIMARY KEY, value TEXT NOT NULL
        );
        """)
        # Safe additive migration for databases created by older bot versions.
        columns = {row[1] for row in con.execute("PRAGMA table_info(subscriptions)")}
        if "duration_days" not in columns:
            con.execute("ALTER TABLE subscriptions ADD COLUMN duration_days INTEGER NOT NULL DEFAULT 0")

def get_setting(key: str, default: str = "") -> str:
    with db() as con:
        row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return str(row["value"]) if row else default

def set_setting(key: str, value: str) -> None:
    with db() as con:
        con.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

def audit(actor: int, action: str, target: Optional[int] = None, details: str = "") -> None:
    with db() as con:
        con.execute(
            "INSERT INTO audit(actor_id,action,target_id,details,created_at) VALUES(?,?,?,?,?)",
            (actor, action, target, details[:500], int(time.time())),
        )

def is_admin(user_id: int) -> bool:
    if user_id == OWNER_ID and OWNER_ID:
        return True
    with db() as con:
        return con.execute("SELECT 1 FROM admins WHERE user_id=?", (user_id,)).fetchone() is not None

def vip_expiry(user_id: int) -> Optional[int]:
    with db() as con:
        row = con.execute(
            "SELECT expires_at FROM subscriptions WHERE user_id=? AND status='active'",
            (user_id,),
        ).fetchone()
    if row and row["expires_at"] > int(time.time()):
        return int(row["expires_at"])
    return None

def has_vip(user_id: int) -> bool:
    return vip_expiry(user_id) is not None

def fmt_date(ts: int) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts))

def add_months(ts: int, months: int) -> int:
    # Billing periods use 30 days per month to keep duration deterministic.
    return ts + months * 30 * 24 * 60 * 60

def register_user(user) -> None:
    with db() as con:
        con.execute(
            """INSERT INTO users(user_id,username,first_name,joined_at)
            VALUES(?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
            username=excluded.username, first_name=excluded.first_name""",
            (user.id, user.username or "", user.first_name or "", int(time.time())),
        )

def register_group(chat) -> None:
    with db() as con:
        con.execute(
            """INSERT INTO groups(chat_id,title,created_at) VALUES(?,?,?)
            ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title""",
            (chat.id, chat.title or "", int(time.time())),
        )

def queue_rows(chat_id: int):
    with db() as con:
        return con.execute(
            "SELECT * FROM queue WHERE chat_id=? ORDER BY id", (chat_id,)
        ).fetchall()

def favorite_add(user_id: int, file_id: str, title: str, duration: int) -> bool:
    with db() as con:
        cur = con.execute(
            "INSERT OR IGNORE INTO favorites(user_id,file_id,title,duration,created_at) VALUES(?,?,?,?,?)",
            (user_id, file_id, title[:180], duration, int(time.time())),
        )
        return cur.rowcount > 0

def favorite_rows(user_id: int):
    with db() as con:
        return con.execute(
            "SELECT * FROM favorites WHERE user_id=? ORDER BY id DESC", (user_id,)
        ).fetchall()

def favorite_get(user_id: int, position: int):
    with db() as con:
        return con.execute(
            "SELECT * FROM favorites WHERE user_id=? ORDER BY id DESC LIMIT 1 OFFSET ?",
            (user_id, position - 1),
        ).fetchone()

def playlist_create(user_id: int, name: str):
    clean = name.strip()[:60]
    if not clean:
        return None
    with db() as con:
        con.execute(
            "INSERT OR IGNORE INTO playlists(user_id,name,created_at) VALUES(?,?,?)",
            (user_id, clean, int(time.time())),
        )
        return con.execute(
            "SELECT * FROM playlists WHERE user_id=? AND name=?", (user_id, clean)
        ).fetchone()

def playlist_rows(user_id: int):
    with db() as con:
        return con.execute(
            """SELECT p.*, COUNT(t.id) AS track_count
            FROM playlists p LEFT JOIN playlist_tracks t ON t.playlist_id=p.id
            WHERE p.user_id=? GROUP BY p.id ORDER BY p.id DESC""",
            (user_id,),
        ).fetchall()

def playlist_get(user_id: int, name: str):
    with db() as con:
        return con.execute(
            "SELECT * FROM playlists WHERE user_id=? AND name=?",
            (user_id, name.strip()),
        ).fetchone()

def playlist_add_track(playlist_id: int, file_id: str, title: str, duration: int) -> bool:
    with db() as con:
        cur = con.execute(
            "INSERT OR IGNORE INTO playlist_tracks(playlist_id,file_id,title,duration,created_at) VALUES(?,?,?,?,?)",
            (playlist_id, file_id, title[:180], duration, int(time.time())),
        )
        return cur.rowcount > 0

def playlist_tracks(playlist_id: int):
    with db() as con:
        return con.execute(
            "SELECT * FROM playlist_tracks WHERE playlist_id=? ORDER BY id",
            (playlist_id,),
        ).fetchall()

def queue_add(chat_id: int, user_id: int, user_name: str, file_id: str, title: str, duration: int):
    with db() as con:
        count = con.execute("SELECT COUNT(*) n FROM queue WHERE chat_id=?", (chat_id,)).fetchone()["n"]
        if count >= MAX_QUEUE:
            raise ValueError("صف این گروه به سقف مجاز رسیده است.")
        cur = con.execute(
            """INSERT INTO queue(chat_id,requester_id,requester_name,file_id,title,duration,created_at)
            VALUES(?,?,?,?,?,?,?)""",
            (chat_id, user_id, user_name, file_id, title[:180], duration, int(time.time())),
        )
        return cur.lastrowid, count + 1

def queue_pop(chat_id: int):
    with db() as con:
        row = con.execute(
            "SELECT * FROM queue WHERE chat_id=? ORDER BY id LIMIT 1", (chat_id,)
        ).fetchone()
        if row:
            con.execute("DELETE FROM queue WHERE id=?", (row["id"],))
        return row

def queue_remove(chat_id: int, position: int) -> bool:
    with db() as con:
        row = con.execute(
            "SELECT id FROM queue WHERE chat_id=? ORDER BY id LIMIT 1 OFFSET ?",
            (chat_id, position - 1),
        ).fetchone()
        if not row:
            return False
        con.execute("DELETE FROM queue WHERE id=?", (row["id"],))
        return True

def queue_clear(chat_id: int) -> int:
    with db() as con:
        cur = con.execute("DELETE FROM queue WHERE chat_id=?", (chat_id,))
        return cur.rowcount

def pretty_duration(seconds: int) -> str:
    if not seconds:
        return "نامشخص"
    return f"{seconds // 60:02d}:{seconds % 60:02d}"

def home_keyboard(is_owner: bool = False, mini_app: bool = True):
    rows = [
        [InlineKeyboardButton("🎧 مرکز پخش موسیقی", callback_data="help_play"),
         InlineKeyboardButton("💎 باشگاه عضویت VIP", callback_data="vip")],
        [InlineKeyboardButton("🎛 راهنمای فرمان‌ها", callback_data="commands"),
         InlineKeyboardButton("📈 داشبورد حساب من", callback_data="my_status")],
        [InlineKeyboardButton("🌟 تجربه و قابلیت‌ها", callback_data="features")],
    ]
    if mini_app and MINI_APP_URL.startswith("https://"):
        rows.insert(0, [InlineKeyboardButton("🎹 ورود به استودیو دیجیتال MATIN", web_app=WebAppInfo(url=MINI_APP_URL))])
    if is_owner:
        rows.append([InlineKeyboardButton("👑 کنسول فرماندهی مالک", callback_data="owner")])
    return InlineKeyboardMarkup(rows)

WELCOME = (
    "🎼 <b>MATIN MUSIC</b>  <i>GOLDEN VIP EXPERIENCE</i>\n"
    "━━━━━━━━━━━━━━━━━━━━\n"
    "✨ <b>به فضای اختصاصی موسیقی گروهی خوش آمدید</b>\n"
    "اینجا موسیقی فقط پخش نمی‌شود؛ انتخاب، صف‌بندی و مدیریت آن با تجربه‌ای منظم و حرفه‌ای همراه است.\n\n"
    "🎧 درخواست و مدیریت فایل‌های صوتی\n"
    "🎚 صف مستقل برای هر گروه و ابزارهای کنترل مدیران\n"
    "⭐ علاقه‌مندی‌ها و پلی‌لیست‌های شخصی\n"
    "💎 مشاهده وضعیت عضویت و پلن‌های VIP\n"
    "🚀 دسترسی سریع به مینی‌اپ و راهنمای فرمان‌ها\n"
    "━━━━━━━━━━━━━━━━━━━━\n"
    "🎵 <b>یک بخش را انتخاب کنید و تجربه‌تان را آغاز کنید.</b>"
)

HELP_TEXT = (
    "🎛 <b>مرکز راهنمای MATIN MUSIC</b>\n"
    "━━━━━━━━━━━━━━━━━━━━\n"
    "🎧 <b>۱ | پخش و مدیریت صف</b>\n"
    "• روی پیام فایل صوتی ریپلای کنید و <code>پخش</code> را بفرستید.\n"
    "• <code>/queue</code> یا <code>صف</code> — مشاهده صف گروه\n"
    "• <code>/skip</code> یا <code>بعدی</code> — عبور از مورد جاری (مدیر گروه)\n"
    "• <code>/remove 2</code> یا <code>حذف‌ازصف 2</code> — حذف مورد دوم (مدیر گروه)\n"
    "• <code>/clear</code> یا <code>پاکسازی</code> — پاک‌سازی صف (مدیر گروه)\n"
    "• <code>/pause</code> و <code>/resume</code> — مکث و ادامه (نیازمند ویس‌چت فعال)\n\n"
    "⭐ <b>۲ | آرشیو شخصی موسیقی</b>\n"
    "• ریپلای روی فایل صوتی + <code>ذخیره</code> — افزودن به علاقه‌مندی‌ها\n"
    "• <code>/علاقه‌مندی</code> — نمایش آرشیو شخصی\n"
    "• <code>پخش‌علاقه 1</code> — افزودن اولین مورد به صف گروه\n"
    "• <code>/playlist create نام</code> — ساخت پلی‌لیست\n"
    "• ریپلای فایل + <code>/playlist add نام</code> — افزودن آهنگ\n"
    "• <code>/playlist list</code> — نمایش پلی‌لیست‌ها\n"
    "• <code>/playlist play نام</code> — افزودن پلی‌لیست به صف\n\n"
    "💎 <b>۳ | حساب و عضویت</b>\n"
    "• <code>/vip</code> — پلن‌ها و شرایط عضویت\n"
    "• <code>/status</code> — وضعیت اشتراک\n"
    "• <code>/buy 2</code> — ثبت درخواست راهنمای پلن دوماهه\n"
    "━━━━━━━━━━━━━━━━━━━━\n"
    "🔊 <b>پیش‌نیاز پخش زنده:</b> گروه باید ویس‌چت فعال داشته باشد و حساب پخش‌کننده با مجوز لازم داخل آن حضور داشته باشد. جست‌وجوی آنلاین آهنگ و پرداخت خودکار هنوز فعال نیست."
)

FEATURE_TEXT = (
    "🌟 <b>MATIN GOLDEN VIP | باشگاه تجربه ویژه</b>\n"
    "━━━━━━━━━━━━━━━━━━━━\n"
    "🎧 مدیریت درخواست‌ها و صف موسیقی گروه\n"
    "⭐ ذخیره آهنگ‌ها در علاقه‌مندی‌های شخصی\n"
    "🎼 ساخت و مدیریت پلی‌لیست‌های اختصاصی\n"
    "👑 مدیریت اشتراک و دسترسی‌های مالک\n"
    "📱 دسترسی به مینی‌اپ و کاتالوگ ۲۰۰ ایده قابلیت\n"
    "━━━━━━━━━━━━━━━━━━━━\n"
    "🧭 <b>شفافیت قابلیت‌ها</b>\n"
    "موارد کاتالوگ، همگی به معنی فعال بودن در ربات نیستند. قابلیت‌های آماده، آزمایشی و برنامه‌ریزی‌شده جداگانه مشخص شده‌اند. مزیت فعال‌نشده به‌عنوان سرویس قابل‌استفاده معرفی نمی‌شود."
)

def vip_text(user_id: int) -> str:
    exp = vip_expiry(user_id)
    status = f"🟢 فعال تا <b>{fmt_date(exp)}</b>" if exp else "⚪ عضویت فعالی ثبت نشده است"
    return (
        "💎 <b>MATIN GOLDEN VIP</b>  <i>MEMBERSHIP CENTER</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📍 <b>وضعیت عضویت:</b> {status}\n\n"
        "👑 <b>پلن‌های قابل درخواست</b>\n"
        "🥈 <code>/buy 2</code>  |  دو ماهه\n"
        "🥇 <code>/buy 3</code>  |  سه ماهه\n"
        "💠 <code>/buy 6</code>  |  شش ماهه\n"
        "🏆 <code>/buy 12</code> |  دوازده ماهه\n\n"
        f"💳 <b>اطلاعات قیمت:</b> {html.escape(get_setting('plan_prices_text', PRICE_TEXT))}\n"
        "برای ثبت درخواست، فرمان پلن دلخواه را ارسال کنید.\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🔐 <b>فعال‌سازی اشتراک فقط پس از تأیید مالک انجام می‌شود.</b>\n"
        "⚠️ درگاه پرداخت آنلاین هنوز متصل نیست؛ تا اعلام رسمی، وجهی واریز نکنید."
    )

def owner_help() -> str:
    return (
        "👑 <b>MATIN COMMAND | کنسول فرماندهی مالک</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🎛 <b>مرکز کنترل و مدیریت سامانه</b>\n"
        "💎 مدیریت اشتراک و تمدید دسترسی کاربران\n"
        "🛡 کنترل مدیران و سطح دسترسی‌ها\n"
        "📊 مشاهده آمار کاربران، گروه‌ها و اشتراک‌ها\n"
        "🏷 تنظیم متن قیمت پلن‌های عضویت\n"
        "📢 ارسال اطلاعیه در گروه مقصد\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🔐 این کنسول فقط برای مالک اصلی فعال است. برای ورود به هر بخش، دکمه مربوط را انتخاب کنید."
    )

def owner_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💎 مدیریت اشتراک‌ها", callback_data="owner_vip"),
         InlineKeyboardButton("🛡 مدیریت مدیران", callback_data="owner_admin")],
        [InlineKeyboardButton("📊 آمار سامانه", callback_data="owner_stats"),
         InlineKeyboardButton("🏷 تنظیم قیمت‌ها", callback_data="owner_prices")],
        [InlineKeyboardButton("📢 راهنمای اطلاعیه", callback_data="owner_announce")],
        [InlineKeyboardButton("🏠 بازگشت به داشبورد", callback_data="home")],
    ])

async def safe_answer(message, text: str, **kwargs):
    try:
        return await message.reply_text(text, quote=True, **kwargs)
    except Exception as exc:
        log.warning("Could not send reply: %s", exc)
        return None

def parse_int(value: str) -> Optional[int]:
    try:
        digits = str(value).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
        return int(digits)
    except (TypeError, ValueError):
        return None

async def owner_only(message) -> bool:
    uid = message.from_user.id if message.from_user else 0
    if uid != OWNER_ID or not OWNER_ID:
        await safe_answer(message, "🔒 این فرمان در سطح دسترسی مالک اصلی قرار دارد.")
        return False
    return True

async def admin_or_group_admin(client: Client, message) -> bool:
    uid = message.from_user.id if message.from_user else 0
    if is_admin(uid):
        return True
    try:
        member = await client.get_chat_member(message.chat.id, uid)
        if str(member.status).lower().split(".")[-1] in ("administrator", "owner"):
            return True
    except Exception:
        pass
    await safe_answer(message, "⛔ برای این عملیات به دسترسی مدیر گروه نیاز دارید.")
    return False

def extract_media(message):
    media = message.audio or message.voice or message.document
    if not media:
        return None
    mime = getattr(media, "mime_type", "") or ""
    if message.document and not mime.startswith("audio/"):
        return None
    title = getattr(media, "title", None) or getattr(media, "file_name", None) or "فایل صوتی"
    duration = int(getattr(media, "duration", 0) or 0)
    return media, title, duration

async def main():
    missing = [name for name, value in (
        ("BOT_TOKEN", BOT_TOKEN), ("API_ID", API_ID),
        ("API_HASH", API_HASH), ("PLAYER_SESSION_STRING", PLAYER_SESSION),
    ) if not value]
    if missing:
        raise RuntimeError("Missing required environment variables: " + ", ".join(missing))
    if ":" not in BOT_TOKEN or len(BOT_TOKEN) < 30:
        raise RuntimeError("BOT_TOKEN format looks invalid. Copy the full token from BotFather.")
    if API_ID <= 0:
        raise RuntimeError("API_ID must be the numeric API ID from my.telegram.org.")
    if len(API_HASH) < 20:
        raise RuntimeError("API_HASH looks incomplete. Copy the full API Hash from my.telegram.org.")
    if len(PLAYER_SESSION) < 50:
        raise RuntimeError("PLAYER_SESSION_STRING looks incomplete. Generate a valid Pyrogram session string.")
    if not MINI_APP_URL.startswith("https://"):
        raise RuntimeError("MINI_APP_URL must be a valid HTTPS URL.")
    init_db()

    bot = Client("matin_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN, workdir=str(DATA))
    player = Client("matin_player", api_id=API_ID, api_hash=API_HASH,
                    session_string=PLAYER_SESSION, workdir=str(DATA))

    calls = None
    MediaStream = None
    call_filters = None
    StreamEnded = None
    playback_locks: dict[int, asyncio.Lock] = {}
    try:
        from pytgcalls import PyTgCalls, filters as call_filters
        from pytgcalls.types import MediaStream, StreamEnded
        calls = PyTgCalls(player)
    except Exception as exc:
        log.exception("PyTgCalls is required but could not be loaded: %s", exc)
        raise RuntimeError("PyTgCalls failed to load. Reinstall dependencies from requirements.txt before starting the bot.") from exc

    await bot.start()
    await player.start()
    log.info("MATIN MUSIC clients connected; preparing playback handlers")

    async def start_queue_item(chat_id: int, row) -> bool:
        if not calls or not MediaStream or not row:
            return False
        local_path = MEDIA / f"{chat_id}_{row['id']}.audio"
        try:
            downloaded = await bot.download_media(row["file_id"], file_name=str(local_path))
            if not downloaded:
                return False
            await calls.play(chat_id, MediaStream(str(downloaded)))
            return True
        except Exception:
            log.exception("Playback start failed for chat=%s queue_id=%s", chat_id, row["id"])
            try:
                local_path.unlink(missing_ok=True)
            except Exception:
                pass
            return False

    async def advance_queue(chat_id: int, completed: bool = False) -> None:
        lock = playback_locks.setdefault(chat_id, asyncio.Lock())
        async with lock:
            if completed:
                queue_pop(chat_id)
            rows = queue_rows(chat_id)
            if not rows:
                if calls:
                    try:
                        await calls.leave_call(chat_id)
                    except Exception:
                        log.debug("No active call to leave for %s", chat_id, exc_info=True)
                return
            started = await start_queue_item(chat_id, rows[0])
            if not started:
                log.error("Could not start queued item %s in %s", rows[0]["id"], chat_id)

    if calls and call_filters and StreamEnded:
        @calls.on_update(call_filters.stream_end())
        async def stream_end_handler(_, update: StreamEnded):
            await advance_queue(update.chat_id, completed=True)

    if calls:
        await calls.start()
    log.info("MATIN MUSIC VIP started")

    @bot.on_message(filters.private & filters.command(["start", "menu"]))
    async def start_handler(_, message):
        register_user(message.from_user)
        await message.reply_text(WELCOME, reply_markup=home_keyboard(message.from_user.id == OWNER_ID),
                                 parse_mode=ParseMode.HTML)

    @bot.on_message(filters.private & filters.command(["help", "راهنما"]))
    async def help_private(_, message):
        register_user(message.from_user)
        await message.reply_text(HELP_TEXT, parse_mode=ParseMode.HTML)

    @bot.on_message(filters.group & filters.command(["start", "help"]))
    async def group_welcome(_, message):
        register_group(message.chat)
        await message.reply_text(WELCOME + "\n\n" + HELP_TEXT,
                                 parse_mode=ParseMode.HTML,
                                 reply_markup=home_keyboard(mini_app=False))

    @bot.on_callback_query()
    async def callback_handler(_, query):
        uid = query.from_user.id
        data = query.data or ""
        if data == "home":
            await query.message.edit_text(WELCOME, reply_markup=home_keyboard(uid == OWNER_ID),
                                          parse_mode=ParseMode.HTML)
        elif data in ("help_play", "commands"):
            await query.message.edit_text(HELP_TEXT, reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🏠 بازگشت به داشبورد", callback_data="home")]]),
                parse_mode=ParseMode.HTML)
        elif data == "vip":
            await query.message.edit_text(vip_text(uid), reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🏠 بازگشت به داشبورد", callback_data="home")]]),
                parse_mode=ParseMode.HTML)
        elif data == "features":
            await query.message.edit_text(FEATURE_TEXT, reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🏠 بازگشت به داشبورد", callback_data="home")]]),
                parse_mode=ParseMode.HTML)
        elif data == "my_status":
            exp = vip_expiry(uid)
            body = ("💎 عضویت VIP شما تا " + fmt_date(exp) + " فعال است.") if exp else "▫️ در حال حاضر عضویت VIP فعالی ندارید."
            await query.message.edit_text("📈 <b>داشبورد وضعیت حساب</b>\n\n" + body,
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 بازگشت به داشبورد", callback_data="home")]]),
                parse_mode=ParseMode.HTML)
        elif data.startswith("owner") and uid != OWNER_ID:
            await query.answer("🔒 این بخش فقط برای مالک اصلی فعال است.", show_alert=True)
            return
        elif data == "owner":
            await query.message.edit_text(owner_help(), parse_mode=ParseMode.HTML,
                                          reply_markup=owner_keyboard())
        elif data == "owner_vip":
            body = (
                "💎 <b>مرکز مدیریت اشتراک‌ها</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                "<code>/grant USER_ID MONTHS</code> — فعال‌سازی پلن ۲، ۳، ۶ یا ۱۲ ماهه\n"
                "<code>/شارژ USER_ID DAYS</code> — شارژ با ۱ تا ۳۶۵۰ روز\n"
                "<code>/revoke USER_ID</code> — لغو اشتراک کاربر\n\n"
                "نمونه: <code>/شارژ 123456789 30</code>"
            )
            await query.message.edit_text(body, parse_mode=ParseMode.HTML,
                                          reply_markup=owner_keyboard())
        elif data == "owner_admin":
            body = (
                "🛡 <b>مرکز کنترل مدیران</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                "<code>/adminadd USER_ID</code> — افزودن مدیر ربات\n"
                "<code>/adminremove USER_ID</code> — حذف مدیر ربات\n\n"
                "⚠️ فقط شناسه کاربر مورد اعتماد را اضافه کنید."
            )
            await query.message.edit_text(body, parse_mode=ParseMode.HTML,
                                          reply_markup=owner_keyboard())
        elif data == "owner_stats":
            with db() as con:
                users = con.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
                groups = con.execute("SELECT COUNT(*) n FROM groups").fetchone()["n"]
                active = con.execute("SELECT COUNT(*) n FROM subscriptions WHERE status='active' AND expires_at>?",
                                     (int(time.time()),)).fetchone()["n"]
                queued = con.execute("SELECT COUNT(*) n FROM queue").fetchone()["n"]
            body = (
                "📊 <b>گزارش زنده سامانه</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                f"👤 کاربران ثبت‌شده: <b>{users}</b>\n"
                f"👥 گروه‌های ثبت‌شده: <b>{groups}</b>\n"
                f"💎 اشتراک‌های فعال: <b>{active}</b>\n"
                f"🎧 درخواست‌های در صف: <b>{queued}</b>"
            )
            await query.message.edit_text(body, parse_mode=ParseMode.HTML,
                                          reply_markup=owner_keyboard())
        elif data == "owner_prices":
            body = (
                "🏷 <b>مدیریت نمایش قیمت‌ها</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                "برای تغییر متن قیمت‌ها، این فرمان را ارسال کنید:\n"
                "<code>/setprices متن قیمت‌ها و توضیحات پلن‌ها</code>\n\n"
                "متن فعلی:\n" + html.escape(get_setting("plan_prices_text", PRICE_TEXT))
            )
            await query.message.edit_text(body, parse_mode=ParseMode.HTML,
                                          reply_markup=owner_keyboard())
        elif data == "owner_announce":
            body = (
                "📢 <b>مرکز اطلاع‌رسانی</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                "در گروه مقصد این فرمان را ارسال کنید:\n"
                "<code>/announce متن اطلاعیه</code>\n\n"
                "این فرمان در همان گروهی که اجرا شود اطلاعیه می‌فرستد."
            )
            await query.message.edit_text(body, parse_mode=ParseMode.HTML,
                                          reply_markup=owner_keyboard())
        else:
            await query.answer("این بخش در دسترس نیست.", show_alert=True)
            return
        await query.answer()

    @bot.on_message(filters.private & filters.command(["vip"]))
    @bot.on_message(filters.group & filters.command(["vip"]))
    async def vip_handler(_, message):
        if not message.from_user:
            return
        register_user(message.from_user)
        await safe_answer(message, vip_text(message.from_user.id), parse_mode=ParseMode.HTML)

    @bot.on_message(filters.private & filters.command(["status"]))
    @bot.on_message(filters.group & filters.command(["status"]))
    async def status_handler(_, message):
        if not message.from_user:
            return
        uid = message.from_user.id
        exp = vip_expiry(uid)
        text = (f"💎 عضویت شما فعال است.\nتاریخ پایان: <b>{fmt_date(exp)}</b>"
                if exp else "▫️ عضویت VIP فعالی برای حساب شما ثبت نشده است.")
        await safe_answer(message, "📊 <b>وضعیت حساب</b>\n\n" + text, parse_mode=ParseMode.HTML)

    @bot.on_message(filters.command(["buy"]))
    async def buy_handler(_, message):
        if not message.from_user:
            return
        register_user(message.from_user)
        args = message.text.split(maxsplit=1)
        months = parse_int(args[1]) if len(args) > 1 else None
        if months not in PLANS:
            await safe_answer(message, "💎 پلن موردنظر را مشخص کنید:\n<code>/buy 2</code>\n<code>/buy 3</code>\n<code>/buy 6</code>\n<code>/buy 12</code>", parse_mode=ParseMode.HTML)
            return
        notice = (
            f"🧾 <b>درخواست عضویت {PLANS[months]}</b>\n"
            f"شناسه کاربری: <code>{message.from_user.id}</code>\n"
            f"نام کاربر: {html.escape(message.from_user.first_name or 'بدون نام')}\n"
            f"شناسه گروه/چت: <code>{message.chat.id}</code>"
        )
        owner_notified = False
        try:
            await bot.send_message(OWNER_ID, notice, parse_mode=ParseMode.HTML)
            owner_notified = True
        except Exception as exc:
            log.warning("Could not notify owner about purchase request: %s", exc)
        response = (
            "درگاه پرداخت هنوز فعال نیست؛ هیچ وجهی ارسال نکنید. درخواست شما برای بررسی مالک ارسال شد."
            if owner_notified else
            "درگاه پرداخت هنوز فعال نیست؛ هیچ وجهی ارسال نکنید. فعلاً امکان ارسال خودکار درخواست به مالک وجود ندارد."
        )
        await safe_answer(message, notice + "\n\n" + response, parse_mode=ParseMode.HTML)

    @bot.on_message(filters.command(["grant"]))
    async def grant_handler(_, message):
        if not await owner_only(message):
            return
        args = message.text.split()
        if len(args) != 3:
            await safe_answer(message, "فرمت صحیح: <code>/grant USER_ID MONTHS</code>", parse_mode=ParseMode.HTML)
            return
        target, months = parse_int(args[1]), parse_int(args[2])
        if not target or months not in PLANS:
            await safe_answer(message, "شناسه یا مدت اشتباه است. مدت‌های مجاز: 2، 3، 6، 12")
            return
        now = int(time.time())
        current = vip_expiry(target)
        start = current if current and current > now else now
        expiry = add_months(start, months)
        with db() as con:
            con.execute("""INSERT INTO subscriptions(user_id,starts_at,expires_at,plan_months,status,granted_by)
                VALUES(?,?,?,?, 'active', ?)
                ON CONFLICT(user_id) DO UPDATE SET starts_at=excluded.starts_at,
                expires_at=excluded.expires_at,plan_months=excluded.plan_months,duration_days=0,
                status='active',granted_by=excluded.granted_by""",
                (target, now, expiry, months, message.from_user.id))
        audit(message.from_user.id, "vip_grant", target, f"months={months};expires={expiry}")
        await safe_answer(message, f"✅ عضویت {PLANS[months]} برای <code>{target}</code> تا <b>{fmt_date(expiry)}</b> فعال شد.", parse_mode=ParseMode.HTML)

    @bot.on_message(filters.command(["grantdays", "فعال‌سازی"]) | filters.regex(r"^/?شارژ\s+") | filters.regex(r"^/?فعال‌سازی\s+"))
    async def grant_days_handler(_, message):
        if not await owner_only(message):
            return
        args = message.text.split()
        target = parse_int(args[1]) if len(args) == 3 else None
        days = parse_int(args[2]) if len(args) == 3 else None
        if not target or not days or days < 1 or days > 3650:
            await safe_answer(message, "فرمت صحیح: <code>/شارژ USER_ID DAYS</code>\nمثال: <code>/شارژ 123456789 30</code>\nحداکثر مدت مجاز ۳۶۵۰ روز است.", parse_mode=ParseMode.HTML)
            return
        now = int(time.time())
        current = vip_expiry(target)
        start = current if current and current > now else now
        expiry = start + days * 24 * 60 * 60
        with db() as con:
            con.execute(
                """INSERT INTO subscriptions(user_id,starts_at,expires_at,plan_months,duration_days,status,granted_by)
                VALUES(?,?,?,?,?,'active',?)
                ON CONFLICT(user_id) DO UPDATE SET starts_at=excluded.starts_at,
                expires_at=excluded.expires_at,plan_months=0,duration_days=excluded.duration_days,
                status='active',granted_by=excluded.granted_by""",
                (target, now, expiry, 0, days, message.from_user.id),
            )
        audit(message.from_user.id, "vip_grant_days", target, f"days={days};expires={expiry}")
        await safe_answer(message, f"✅ اشتراک کاربر <code>{target}</code> به مدت <b>{days}</b> روز فعال شد.\n📅 پایان اشتراک: <b>{fmt_date(expiry)}</b>", parse_mode=ParseMode.HTML)

    @bot.on_message((filters.command(["revoke", "لغواشتراک", "لغو"]) | filters.regex(r"^لغو\s+\d+$")))
    async def revoke_handler(_, message):
        if not await owner_only(message):
            return
        args = message.text.split()
        target = parse_int(args[1]) if len(args) == 2 else None
        if not target:
            await safe_answer(message, "فرمت صحیح: <code>/revoke USER_ID</code>", parse_mode=ParseMode.HTML)
            return
        with db() as con:
            cur = con.execute("UPDATE subscriptions SET status='revoked' WHERE user_id=?", (target,))
        audit(message.from_user.id, "vip_revoke", target)
        await safe_answer(message, "✅ عضویت لغو شد." if cur.rowcount else "برای این کاربر اشتراک فعالی ثبت نشده است.")

    @bot.on_message((filters.command(["adminadd", "adminremove", "افزودن‌مدیر", "حذف‌مدیر"]) | filters.regex(r"^(افزودن‌مدیر|حذف‌مدیر)\s+\d+$")))
    async def admin_handler(_, message):
        if not await owner_only(message):
            return
        args = message.text.split()
        target = parse_int(args[1]) if len(args) == 2 else None
        if not target or target == OWNER_ID:
            await safe_answer(message, "فرمت: <code>/adminadd USER_ID</code> یا <code>/adminremove USER_ID</code>", parse_mode=ParseMode.HTML)
            return
        command_name = (message.command[0] if message.command else args[0]).lower()
        add = command_name in ("adminadd", "افزودن‌مدیر")
        with db() as con:
            if add:
                con.execute("INSERT OR REPLACE INTO admins(user_id,added_by,added_at) VALUES(?,?,?)",
                            (target, message.from_user.id, int(time.time())))
            else:
                con.execute("DELETE FROM admins WHERE user_id=?", (target,))
        audit(message.from_user.id, "admin_add" if add else "admin_remove", target)
        await safe_answer(message, "✅ دسترسی مدیر ثبت شد." if add else "✅ دسترسی مدیر حذف شد.")

    @bot.on_message(filters.command(["stats", "آمار"]) | filters.regex(r"^آمار$"))
    async def stats_handler(_, message):
        if not await owner_only(message):
            return
        with db() as con:
            users = con.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
            groups = con.execute("SELECT COUNT(*) n FROM groups").fetchone()["n"]
            active = con.execute("SELECT COUNT(*) n FROM subscriptions WHERE status='active' AND expires_at>?",
                                 (int(time.time()),)).fetchone()["n"]
            requests = con.execute("SELECT COUNT(*) n FROM queue").fetchone()["n"]
        await safe_answer(message,
            f"📊 <b>گزارش MATIN MUSIC</b>\n━━━━━━━━━━━━\n👤 کاربران ثبت‌شده: <b>{users}</b>\n👥 گروه‌ها: <b>{groups}</b>\n💎 اشتراک‌های فعال: <b>{active}</b>\n🎧 درخواست‌های در صف: <b>{requests}</b>",
            parse_mode=ParseMode.HTML)

    @bot.on_message(filters.command(["setprices"]) | filters.regex(r"^قیمت‌ها\s+"))
    async def set_prices_handler(_, message):
        if not await owner_only(message):
            return
        args = (message.text or "").split(maxsplit=1)
        if len(args) < 2 or not args[1].strip():
            await safe_answer(message, "فرمت: <code>/setprices متن قیمت‌ها</code>", parse_mode=ParseMode.HTML)
            return
        value = args[1].strip()[:700]
        set_setting("plan_prices_text", value)
        audit(message.from_user.id, "set_plan_prices", None, value[:300])
        await safe_answer(message, "✅ متن قیمت پلن‌ها ذخیره شد و در بخش VIP نمایش داده می‌شود.")

    @bot.on_message(filters.command(["announce", "اطلاعیه"]) | filters.regex(r"^اطلاعیه\s+"))
    async def announce_handler(_, message):
        if not await owner_only(message):
            return
        body = message.text.split(maxsplit=1)
        if len(body) < 2:
            await safe_answer(message, "متن اطلاعیه را بعد از دستور بنویسید: <code>/announce متن</code>", parse_mode=ParseMode.HTML)
            return
        if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
            await safe_answer(message, "برای ارسال اطلاعیه، این دستور را در گروه مقصد اجرا کنید.")
            return
        await message.reply_text("📢 <b>اطلاعیه مدیریت</b>\n\n" + html.escape(body[1]), parse_mode=ParseMode.HTML)
        audit(message.from_user.id, "announce", message.chat.id, body[1][:300])

    @bot.on_message(filters.command(["favorite", "save", "ذخیره"]) | filters.regex(r"^ذخیره$"))
    async def favorite_save_handler(_, message):
        if not message.from_user:
            return
        source = message.reply_to_message
        if not source:
            await safe_answer(message, "برای ذخیره، روی پیام فایل صوتی ریپلای کنید و «ذخیره» را بفرستید.")
            return
        found = extract_media(source)
        if not found:
            await safe_answer(message, "پیام ریپلای‌شده فایل صوتی معتبر ندارد.")
            return
        media, title, duration = found
        added = favorite_add(message.from_user.id, media.file_id, title, duration)
        register_user(message.from_user)
        await safe_answer(message, "⭐ به علاقه‌مندی‌ها اضافه شد." if added else "این فایل قبلاً ذخیره شده است.")

    @bot.on_message(filters.command(["favorites", "علاقه‌مندی"]) | filters.regex(r"^علاقه‌مندی$"))
    async def favorites_list_handler(_, message):
        if not message.from_user:
            return
        rows = favorite_rows(message.from_user.id)
        if not rows:
            await safe_answer(message, "⭐ هنوز آهنگی ذخیره نکرده‌اید. روی یک فایل صوتی ریپلای کنید و «ذخیره» بفرستید.")
            return
        lines = ["⭐ <b>علاقه‌مندی‌های شما</b>", "━━━━━━━━━━━━━━━━━━"]
        for index, row in enumerate(rows[:20], 1):
            lines.append(f"{index}. {html.escape(row['title'][:80])} — {pretty_duration(row['duration'])}")
        if len(rows) > 20:
            lines.append(f"… و {len(rows) - 20} مورد دیگر")
        await safe_answer(message, "\n".join(lines), parse_mode=ParseMode.HTML)

    @bot.on_message((filters.command(["favplay"]) | filters.regex(r"^پخش‌علاقه\s+\d+$")) & filters.group)
    async def favorite_play_handler(_, message):
        if not message.from_user:
            return
        args = (message.text or "").split()
        position = parse_int(args[1]) if len(args) == 2 else None
        if not position or position < 1:
            await safe_answer(message, "فرمت: <code>/favplay 1</code> یا <code>پخش‌علاقه 1</code>", parse_mode=ParseMode.HTML)
            return
        item = favorite_get(message.from_user.id, position)
        if not item:
            await safe_answer(message, "این شماره در فهرست علاقه‌مندی‌های شما وجود ندارد.")
            return
        register_user(message.from_user)
        try:
            item_id, queue_position = queue_add(
                message.chat.id, message.from_user.id,
                message.from_user.first_name or str(message.from_user.id),
                item["file_id"], item["title"], item["duration"],
            )
        except ValueError as exc:
            await safe_answer(message, str(exc))
            return
        await safe_answer(message, f"⭐ «{html.escape(item['title'])}» به صف اضافه شد؛ جایگاه: {queue_position}.",
                          parse_mode=ParseMode.HTML)
        if queue_position == 1:
            lock = playback_locks.setdefault(message.chat.id, asyncio.Lock())
            async with lock:
                rows = queue_rows(message.chat.id)
                if rows and rows[0]["id"] == item_id:
                    if not await start_queue_item(message.chat.id, rows[0]):
                        await safe_answer(message, "⚠️ به صف اضافه شد، اما پخش شروع نشد.")

    @bot.on_message(filters.command(["playlist"]) | filters.regex(r"^پلی‌لیست(?:\s|$)"))
    async def playlist_handler(_, message):
        if not message.from_user:
            return
        args = (message.text or "").split(maxsplit=2)
        action = args[1].lower() if len(args) > 1 else "list"
        if action in ("list", "فهرست", "لیست"):
            rows = playlist_rows(message.from_user.id)
            if not rows:
                await safe_answer(message, "🎼 هنوز پلی‌لیستی نساخته‌اید.\nساخت: <code>/playlist create نام</code>")
                return
            lines = ["🎼 <b>پلی‌لیست‌های شما</b>", "━━━━━━━━━━━━━━━━━━"]
            for row in rows[:20]:
                lines.append(f"• {html.escape(row['name'])} — {row['track_count']} آهنگ")
            await safe_answer(message, "\n".join(lines), parse_mode=ParseMode.HTML)
            return
        if action in ("create", "ایجاد", "ساخت"):
            if len(args) < 3:
                await safe_answer(message, "فرمت: <code>/playlist create نام پلی‌لیست</code>")
                return
            row = playlist_create(message.from_user.id, args[2])
            await safe_answer(message, f"✅ پلی‌لیست «{html.escape(row['name'])}» آماده است.", parse_mode=ParseMode.HTML)
            return
        if action in ("add", "افزودن", "اضافه"):
            if len(args) < 3 or not message.reply_to_message:
                await safe_answer(message, "برای افزودن آهنگ: روی فایل صوتی ریپلای کنید و بنویسید <code>/playlist add نام</code>.")
                return
            playlist = playlist_get(message.from_user.id, args[2])
            if not playlist:
                await safe_answer(message, "این پلی‌لیست پیدا نشد؛ ابتدا آن را بسازید.")
                return
            found = extract_media(message.reply_to_message)
            if not found:
                await safe_answer(message, "پیام ریپلای‌شده فایل صوتی معتبر ندارد.")
                return
            media, title, duration = found
            added = playlist_add_track(playlist["id"], media.file_id, title, duration)
            await safe_answer(message, "✅ آهنگ به پلی‌لیست اضافه شد." if added else "این آهنگ قبلاً در پلی‌لیست وجود دارد.")
            return
        if action in ("play", "پخش") and len(args) >= 3:
            if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
                await safe_answer(message, "پخش پلی‌لیست فقط داخل گروه انجام می‌شود.")
                return
            playlist = playlist_get(message.from_user.id, args[2])
            if not playlist:
                await safe_answer(message, "این پلی‌لیست پیدا نشد.")
                return
            tracks = playlist_tracks(playlist["id"])
            if not tracks:
                await safe_answer(message, "این پلی‌لیست هنوز آهنگی ندارد.")
                return
            with db() as con:
                count = con.execute("SELECT COUNT(*) n FROM queue WHERE chat_id=?", (message.chat.id,)).fetchone()["n"]
            if count + len(tracks) > MAX_QUEUE:
                await safe_answer(message, f"صف ظرفیت کافی ندارد؛ ظرفیت آزاد فعلی: {MAX_QUEUE-count}.")
                return
            register_group(message.chat)
            added = 0
            for track in tracks:
                try:
                    queue_add(message.chat.id, message.from_user.id,
                              message.from_user.first_name or str(message.from_user.id),
                              track["file_id"], track["title"], track["duration"])
                    added += 1
                except ValueError:
                    break
            await safe_answer(message, f"🎼 تعداد {added} آهنگ از پلی‌لیست به صف گروه اضافه شد.")
            if count == 0 and added:
                lock = playback_locks.setdefault(message.chat.id, asyncio.Lock())
                async with lock:
                    rows = queue_rows(message.chat.id)
                    if rows and not await start_queue_item(message.chat.id, rows[0]):
                        await safe_answer(message, "⚠️ پلی‌لیست به صف اضافه شد، اما پخش شروع نشد.")
            return
        await safe_answer(message,
            "🎼 <b>راهنمای پلی‌لیست</b>\n"
            "<code>/playlist create نام</code> ساخت\n"
            "<code>/playlist add نام</code> افزودن فایل ریپلای‌شده\n"
            "<code>/playlist list</code> نمایش فهرست\n"
            "<code>/playlist play نام</code> پخش در گروه",
            parse_mode=ParseMode.HTML)

    @bot.on_message((filters.command(["queue"]) | filters.regex(r"^صف$")) & filters.group)
    async def queue_handler(_, message):
        rows = queue_rows(message.chat.id)
        if not rows:
            await safe_answer(message, "🎧 صف این گروه در حال حاضر خالی است.")
            return
        lines = ["🎼 <b>صف پخش MATIN MUSIC</b>", "━━━━━━━━━━━━━━━━━━"]
        for i, row in enumerate(rows[:20], 1):
            lines.append(f"{i}. {html.escape(row['title'][:70])} — <i>{html.escape(row['requester_name'][:30])}</i>")
        if len(rows) > 20:
            lines.append(f"… و {len(rows)-20} درخواست دیگر")
        await safe_answer(message, "\n".join(lines), parse_mode=ParseMode.HTML)

    @bot.on_message((filters.command(["remove", "حذف‌ازصف"]) | filters.regex(r"^حذف‌ازصف\s+\d+$")) & filters.group)
    async def remove_handler(_, message):
        if not await admin_or_group_admin(bot, message):
            return
        args = message.text.split()
        pos = parse_int(args[1]) if len(args) == 2 else None
        if not pos or pos < 1:
            await safe_answer(message, "فرمت صحیح: <code>/remove 2</code>", parse_mode=ParseMode.HTML)
            return
        await safe_answer(message, "✅ درخواست از صف حذف شد." if queue_remove(message.chat.id, pos)
                          else "این شماره در صف وجود ندارد.")

    @bot.on_message((filters.command(["clear", "stop", "پاکسازی", "توقف"]) | filters.regex(r"^(پاکسازی|توقف)$")) & filters.group)
    async def clear_handler(_, message):
        if not await admin_or_group_admin(bot, message):
            return
        removed = queue_clear(message.chat.id)
        if calls:
            try:
                await calls.leave_call(message.chat.id)
            except Exception:
                pass
        await safe_answer(message, f"⏹ صف پاک شد. {removed} درخواست حذف شد.")

    @bot.on_message((filters.command(["skip"]) | filters.regex(r"^بعدی$")) & filters.group)
    async def skip_handler(_, message):
        if not await admin_or_group_admin(bot, message):
            return
        lock = playback_locks.setdefault(message.chat.id, asyncio.Lock())
        async with lock:
            row = queue_pop(message.chat.id)
            if not row:
                await safe_answer(message, "صف خالی است.")
                return
            rows = queue_rows(message.chat.id)
            if not rows:
                if calls:
                    try:
                        await calls.leave_call(message.chat.id)
                    except Exception:
                        pass
                await safe_answer(message, f"⏭ «{row['title']}» رد شد؛ صف بعدی خالی است.")
                return
            started = await start_queue_item(message.chat.id, rows[0])
        state = "پخش مورد بعدی آغاز شد." if started else "مورد بعدی در صف ماند، اما شروع پخش ناموفق بود."
        await safe_answer(message,
            f"⏭ درخواست قبلی رد شد.\n🎵 <b>{html.escape(rows[0]['title'])}</b>\n{state}",
            parse_mode=ParseMode.HTML)

    @bot.on_message((filters.command(["play"]) | filters.regex(r"^پخش$")) & filters.group)
    async def play_handler(_, message):
        if not message.from_user:
            return
        media_message = message.reply_to_message
        if not media_message:
            await safe_answer(message, "🎵 برای افزودن آهنگ، روی یک فایل صوتی ریپلای کنید و بنویسید <code>پخش</code>.\nجست‌وجوی آنلاین تا اتصال منبع مجاز موسیقی فعال نشده، در دسترس نیست.", parse_mode=ParseMode.HTML)
            return
        found = extract_media(media_message)
        if not found:
            await safe_answer(message, "این پیام فایل صوتی قابل پخش ندارد. یک فایل صوتی یا ویس معتبر ارسال کنید.")
            return
        media, title, duration = found
        register_user(message.from_user)
        register_group(message.chat)
        try:
            item_id, position = queue_add(message.chat.id, message.from_user.id,
                message.from_user.first_name or str(message.from_user.id),
                media.file_id, title, duration)
        except ValueError as exc:
            await safe_answer(message, f"⚠️ {exc}")
            return
        await safe_answer(message,
            f"✅ <b>به صف اضافه شد</b>\n🎵 {html.escape(title[:100])}\n⏱ {pretty_duration(duration)}\n📍 جایگاه در صف: <b>{position}</b>\n🆔 <code>{item_id}</code>",
            parse_mode=ParseMode.HTML)
        # Actual streaming is started only when PyTgCalls is available and the
        # MTProto account is already in a compatible active group voice chat.
        if position == 1:
            lock = playback_locks.setdefault(message.chat.id, asyncio.Lock())
            async with lock:
                rows = queue_rows(message.chat.id)
                if rows and rows[0]["id"] == item_id:
                    started = await start_queue_item(message.chat.id, rows[0])
                    if not started:
                        await safe_answer(message, "⚠️ درخواست ثبت شد، اما پخش شروع نشد. ویس‌چت باید فعال باشد و حساب پخش‌کننده اجازه حضور داشته باشد.")

    @bot.on_message((filters.command(["pause", "مکث"]) | filters.regex(r"^مکث$")) & filters.group)
    async def pause_handler(_, message):
        if not await admin_or_group_admin(bot, message):
            return
        if not calls:
            await safe_answer(message, "⚠️ موتور پخش در دسترس نیست.")
            return
        try:
            await calls.pause(message.chat.id)
            await safe_answer(message, "⏸ پخش مکث شد.")
        except Exception as exc:
            log.warning("Pause failed in %s: %s", message.chat.id, exc)
            await safe_answer(message, "⚠️ مکث انجام نشد؛ ممکن است آهنگی در حال پخش نباشد.")

    @bot.on_message((filters.command(["resume", "ادامه"]) | filters.regex(r"^ادامه$")) & filters.group)
    async def resume_handler(_, message):
        if not await admin_or_group_admin(bot, message):
            return
        if not calls:
            await safe_answer(message, "⚠️ موتور پخش در دسترس نیست.")
            return
        try:
            await calls.resume(message.chat.id)
            await safe_answer(message, "▶️ پخش ادامه یافت.")
        except Exception as exc:
            log.warning("Resume failed in %s: %s", message.chat.id, exc)
            await safe_answer(message, "⚠️ ادامه پخش انجام نشد؛ ممکن است آهنگی مکث نشده باشد.")

    @bot.on_message(filters.text & filters.group & ~filters.command(["start", "help", "vip", "status", "buy", "grant", "grantdays", "فعال‌سازی", "revoke", "adminadd", "adminremove", "stats", "announce", "queue", "صف", "remove", "clear", "stop", "skip", "بعدی", "play", "پخش", "pause", "مکث", "resume", "ادامه"]))
    async def natural_play_hint(_, message):
        # Friendly discovery: support "پخش ..." requests without pretending
        # that title-based search is available yet.
        text = (message.text or "").strip()
        if text.startswith("پخش ") and len(text) > 4:
            await safe_answer(message, "🔎 جست‌وجوی عنوان هنوز به منبع موسیقی مجاز متصل نشده است. فعلاً روی فایل صوتی ریپلای کنید و «پخش» بنویسید.")

    try:
        await asyncio.Event().wait()
    finally:
        if calls:
            await calls.stop()
        await player.stop()
        await bot.stop()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception:
        log.exception("MATIN MUSIC VIP terminated")
        raise
