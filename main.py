"""MATIN MUSIC VIP — token-only Telegram Bot API build.

Voice-chat streaming and online payments are not included. Music search uses Apple's public
catalogue endpoint and requires no API key. This build runs with BOT_TOKEN only.
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
from contextlib import contextmanager
import os
import re
import sqlite3
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, WebAppInfo
from telegram.constants import ChatType, ParseMode
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler, ContextTypes,
    MessageHandler, filters,
)

load_dotenv()
BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
DATA.mkdir(exist_ok=True)
_db_env = os.getenv("DB_PATH", "").strip()
DB_PATH = Path(_db_env).expanduser() if _db_env else DATA / "matinmusic.sqlite3"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
STARTED_AT = time.time()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = 8551698739
MAX_QUEUE = 30
MAX_PLAYLISTS_FREE = 3
MAX_PLAYLISTS_VIP = 20
MAX_TRACKS_PER_PLAYLIST = 50
MAX_PLAYLIST_DELIVERY = 10
DEFAULT_GROUP_REQUEST_LIMIT = 3
GROUP_REQUEST_WINDOW = 600
MINI_APP_URL = os.getenv("MINI_APP_URL", "https://masihollah00.github.io/MatinMusic2026/").strip()
PRICE_DEFAULT = "۱ ماهه: ۷۰٬۰۰۰ تومان | ۲ ماهه: ۱۴۰٬۰۰۰ تومان | ۳ ماهه: ۲۱۰٬۰۰۰ تومان | ۶ ماهه: ۴۲۰٬۰۰۰ تومان | ۱۲ ماهه: ۸۴۰٬۰۰۰ تومان"
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper(),
                    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("matinmusic")
from voice_player import VoicePlayer
voice_player = VoicePlayer()
async def voice_post_init(application):
    try: await voice_player.start()
    except Exception: log.exception("Voice engine initialization failed; Bot API will continue")
async def voice_post_shutdown(application):
    await voice_player.stop()

@contextmanager
def db():
    """Open one short-lived SQLite connection and always commit/close it."""
    con = None
    try:
        con = sqlite3.connect(str(DB_PATH), timeout=30, cached_statements=256)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA busy_timeout=30000")
        yield con
        con.commit()
    except Exception:
        if con is not None:
            con.rollback()
        raise
    finally:
        if con is not None:
            con.close()

def init_db():
    with db() as con:
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
        except sqlite3.DatabaseError as exc:
            log.warning("SQLite WAL mode unavailable; using default journal mode: %s", exc)
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, joined_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS groups(chat_id INTEGER PRIMARY KEY, title TEXT, created_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS admins(user_id INTEGER PRIMARY KEY, added_by INTEGER NOT NULL, added_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS subscriptions(user_id INTEGER PRIMARY KEY, starts_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, plan_months INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'active', granted_by INTEGER NOT NULL, duration_days INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS queue(id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER NOT NULL, requester_id INTEGER NOT NULL, requester_name TEXT NOT NULL, file_id TEXT NOT NULL, title TEXT NOT NULL, duration INTEGER DEFAULT 0, created_at INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_queue_chat ON queue(chat_id,id);
        CREATE TABLE IF NOT EXISTS favorites(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,file_id TEXT NOT NULL,title TEXT NOT NULL,duration INTEGER DEFAULT 0,created_at INTEGER NOT NULL,UNIQUE(user_id,file_id));
        CREATE TABLE IF NOT EXISTS playlists(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,name TEXT NOT NULL,created_at INTEGER NOT NULL,UNIQUE(user_id,name));
        CREATE TABLE IF NOT EXISTS playlist_tracks(id INTEGER PRIMARY KEY AUTOINCREMENT,playlist_id INTEGER NOT NULL,file_id TEXT NOT NULL,title TEXT NOT NULL,duration INTEGER DEFAULT 0,created_at INTEGER NOT NULL,UNIQUE(playlist_id,file_id),FOREIGN KEY(playlist_id) REFERENCES playlists(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,actor_id INTEGER NOT NULL,action TEXT NOT NULL,target_id INTEGER,details TEXT,created_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS vip_orders(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,plan_months INTEGER NOT NULL,amount_toman INTEGER NOT NULL,status TEXT NOT NULL DEFAULT 'pending',created_at INTEGER NOT NULL,decided_at INTEGER,decided_by INTEGER);
        CREATE INDEX IF NOT EXISTS idx_vip_orders_status ON vip_orders(status,created_at);
        CREATE TABLE IF NOT EXISTS request_history(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id INTEGER NOT NULL,user_id INTEGER NOT NULL,title TEXT NOT NULL,created_at INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_request_history_group ON request_history(chat_id,created_at);
        CREATE TABLE IF NOT EXISTS group_settings(chat_id INTEGER PRIMARY KEY,max_requests INTEGER NOT NULL DEFAULT 3,window_seconds INTEGER NOT NULL DEFAULT 600,updated_by INTEGER NOT NULL,updated_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS skip_votes(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id INTEGER NOT NULL,queue_id INTEGER NOT NULL,user_id INTEGER NOT NULL,created_at INTEGER NOT NULL,UNIQUE(chat_id,queue_id,user_id));
        CREATE INDEX IF NOT EXISTS idx_skip_votes_queue ON skip_votes(chat_id,queue_id);
        """)
        con.execute("""DELETE FROM queue WHERE id NOT IN
                       (SELECT MIN(id) FROM queue GROUP BY chat_id,file_id)""")
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_queue_unique_file ON queue(chat_id,file_id)")

def setting(key, default=""):
    with db() as con:
        row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default

def set_setting(key, value):
    with db() as con:
        con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key,value))

def plan_prices():
    defaults={1:70000,2:140000,3:210000,6:420000,12:840000}
    prices={}
    for months,default in defaults.items():
        try: prices[months]=max(1000,int(setting(f"plan_price_{months}",str(default))))
        except (TypeError,ValueError): prices[months]=default
    return prices

def format_plan_prices(prices=None):
    prices=prices or plan_prices()
    return "\n".join(f"{months} ماهه: {amount:,} تومان" for months,amount in prices.items())

def audit(actor, action, target=None, details=""):
    with db() as con:
        con.execute("INSERT INTO audit(actor_id,action,target_id,details,created_at) VALUES(?,?,?,?,?)",
                    (actor,action,target,details[:400],int(time.time())))

def create_database_backup(keep=7):
    """Create a consistent SQLite snapshot, including committed WAL content."""
    backup_dir = Path(DB_PATH).parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    target = backup_dir / f"matinmusic-{stamp}.sqlite3"
    source = sqlite3.connect(str(DB_PATH), timeout=30)
    destination = sqlite3.connect(str(target))
    try:
        source.backup(destination)
        result = destination.execute("PRAGMA quick_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError(f"Backup integrity check failed: {result}")
    finally:
        destination.close()
        source.close()
    backups = sorted(backup_dir.glob("matinmusic-*.sqlite3"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in backups[max(1, int(keep)):] :
        try:
            old.unlink()
        except OSError:
            log.warning("Could not remove old backup: %s", old)
    return target


def register(update):
    u = update.effective_user
    c = update.effective_chat
    if u:
        with db() as con:
            con.execute("INSERT INTO users VALUES(?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET username=excluded.username,first_name=excluded.first_name",
                        (u.id,u.username or "",u.first_name or "",int(time.time())))
    if c and c.type in (ChatType.GROUP, ChatType.SUPERGROUP):
        with db() as con:
            con.execute("INSERT INTO groups VALUES(?,?,?) ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title",
                        (c.id,c.title or "",int(time.time())))

def owner(uid): return uid == OWNER_ID

def admin(uid):
    if owner(uid): return True
    with db() as con:
        return con.execute("SELECT 1 FROM admins WHERE user_id=?", (uid,)).fetchone() is not None

def expiry(uid):
    with db() as con:
        row = con.execute("SELECT expires_at FROM subscriptions WHERE user_id=? AND status='active'",(uid,)).fetchone()
    return int(row["expires_at"]) if row and row["expires_at"] > int(time.time()) else None

def fmt_date(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))

def digits(value):
    return int(str(value).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩","01234567890123456789")))

def main_keyboard(uid):
    rows = []
    if MINI_APP_URL.startswith("https://"):
        rows.append([InlineKeyboardButton("🎹 ورود به مینی‌اپ MATIN", web_app=WebAppInfo(url=MINI_APP_URL))])
    rows += [
        [InlineKeyboardButton("🎧 راهنمای موسیقی",callback_data="help"),InlineKeyboardButton("💎 عضویت VIP",callback_data="vip")],
        [InlineKeyboardButton("📈 وضعیت حساب",callback_data="status"),InlineKeyboardButton("🌟 قابلیت‌ها",callback_data="features")],
        [InlineKeyboardButton("👤 پروفایل من",callback_data="profile"),InlineKeyboardButton("🎼 پلی‌لیست‌های من",callback_data="playlists")],
    ]
    if owner(uid): rows.append([InlineKeyboardButton("👑 پنل مالک",callback_data="owner")])
    return InlineKeyboardMarkup(rows)

WELCOME = ("🎼 <b>MATIN MUSIC | GOLDEN VIP</b>\n"
           "<i>YOUR MUSIC. YOUR MOMENT.</i>\n"
           "━━━━━━━━━━━━━━━━━━━━\n"
           "✨ <b>به تجربه اختصاصی مدیریت موسیقی خوش آمدید</b>\n"
           "در اینجا می‌توانید درخواست‌های صوتی را ثبت کنید، صف گروه را مدیریت کنید و آرشیو شخصی خود را بسازید.\n\n"
           "🎧 <b>مرکز موسیقی</b> | ثبت و پیگیری درخواست‌های صوتی\n"
           "🎚 <b>مدیریت هوشمند صف</b> | کنترل درخواست‌های هر گروه\n"
           "⭐ <b>آرشیو شخصی</b> | ذخیره و دسترسی به علاقه‌مندی‌ها\n"
           "💎 <b>باشگاه VIP</b> | مشاهده و پیگیری عضویت\n"
           "📱 <b>استودیو دیجیتال</b> | ورود به مینی‌اپ\n"
           "━━━━━━━━━━━━━━━━━━━━\n"
           "🔎 جست‌وجوی کاتالوگ Apple بدون کلید API | پیش‌نمایش کوتاه رسمی\n⚙️ پخش زنده ویس‌چت و پرداخت خودکار: <b>در حال توسعه</b>\n"
           "👇 <b>برای شروع، یکی از گزینه‌های زیر را انتخاب کنید.</b>")
HELP = (
    "🎛 <b>مرکز راهنمای MATIN MUSIC</b>\n"
    "━━━━━━━━━━━━━━━━━━━━\n"
    "🔎 <b>جست‌وجوی کاتالوگ موسیقی</b>\n"
    "• <code>/search نام آهنگ</code> یا «جستجو نام خواننده» — جست‌وجوی کاتالوگ رسمی Apple و لینک پیش‌نمایش کوتاه؛ بدون API Key.\n\n"
    "🎧 <b>ثبت درخواست صوتی</b>\n"
    "روی پیام فایل صوتی ریپلای کنید و عبارت «پخش» را ارسال کنید. درخواست در صف گروه ثبت می‌شود.\n\n"
    "🎚 <b>مدیریت صف گروه</b>\n"
    "• <code>/queue</code> — مشاهده صف\n"
    "• <code>/skip</code> — عبور از درخواست اول (مدیر گروه)\n"
    "• «رأی‌بعدی» — رأی اعضا برای رد آهنگ اول صف\n"
    "• «محدودیت ۵» — تنظیم سقف ۵ درخواست در ۱۰ دقیقه (مدیر گروه)\n"
    "• <code>/remove 2</code> — حذف مورد دوم (مدیر گروه)\n"
    "• <code>/clear</code> — پاک‌سازی صف (مدیر گروه)\n\n"
    "⭐ <b>آرشیو و پلی‌لیست شخصی</b>\n"
    "• ریپلای فایل + «ذخیره» — افزودن به علاقه‌مندی‌ها\n"
    "• <code>/favorites</code> — مشاهده موارد ذخیره‌شده\n"
    "• «ساخت‌پلی‌لیست نام» — ساخت پلی‌لیست (۳ عدد رایگان، ۲۰ عدد VIP)\n"
    "• ریپلای فایل + «افزودن‌به‌پلی‌لیست نام» — افزودن فایل\n"
    "• «پلی‌لیست‌ها» — فهرست پلی‌لیست‌ها\n"
    "• «پخش‌پلی‌لیست نام» — ارسال حداکثر ۱۰ فایل به‌صورت پیام صوتی\n"
    "• «تغییرنام‌پلی‌لیست قدیمی جدید» — تغییر نام پلی‌لیست\n"
    "• «حذف‌آهنگ‌ازپلی‌لیست نام ۲» — حذف آهنگ دوم از پلی‌لیست\n"
    "• «حذف‌پلی‌لیست نام» — حذف پلی‌لیست\n"
    "• «حذف‌علاقه‌مندی ۱» — حذف مورد اول فهرست\n"
    "• «پروفایل» — آمار حساب\n\n"
    "💎 <b>حساب و عضویت</b>\n"
    "• <code>/vip</code> — مشاهده پلن‌ها و شرایط\n"
    "• <code>/status</code> — بررسی وضعیت اشتراک\n"
    "• <code>/buy 1</code> تا <code>/buy 12</code> — ثبت سفارش یکی از پنج پلن\n"
    "• <code>/myorders</code> — پیگیری وضعیت سفارش‌های من\n"
    "• ثبت سفارش فقط در پیوی ربات انجام می‌شود و اعلان برای مالک ارسال می‌گردد.\n"
    "• «پروفایل» — آمار شخصی و روزهای باقی‌مانده VIP\n"
    "• «آمارگروه» — رتبه‌بندی درخواست‌دهندگان ۳۰ روز اخیر گروه\n"
    "━━━━━━━━━━━━━━━━━━━━\n"
    "ℹ️ <b>توضیح عملکرد:</b> جست‌وجو فقط کاتالوگ رسمی و پیش‌نمایش کوتاه ارائه می‌کند؛ فایل کامل موسیقی را دانلود نمی‌کند. فایل‌های صف به‌صورت پیام صوتی ارسال می‌شوند، نه استریم ویس‌چت. پرداخت و تأیید سفارش دستی است."
)
FEATURES = (
    "🌟 <b>امکانات MATIN MUSIC | وضعیت سرویس‌ها</b>\n"
    "━━━━━━━━━━━━━━━━━━━━\n"
    "🟢 منوی فارسی و راهنمای فرمان‌ها\n"
    "🟢 ثبت کاربران و گروه‌ها در پایگاه داده\n"
    "🟢 پنل مالک و مدیریت دسترسی‌ها\n"
    "🟢 ثبت و مدیریت صف درخواست‌ها\n"
    "🟢 آرشیو علاقه‌مندی‌ها و حذف موردی\n"
    "🟢 ساخت، مدیریت و ارسال پلی‌لیست شخصی (۳ رایگان / ۲۰ VIP)\n"
    "🟢 پروفایل کاربر و آمار درخواست‌های موسیقی\n"
    "🟢 رتبه‌بندی درخواست‌دهندگان گروه در ۳۰ روز اخیر\n"
    "🟢 رد درخواست صف و ارسال فایل بعدی به‌صورت پیام صوتی\n"
    "🟢 رأی‌گیری گروهی برای رد آهنگ صف\n"
    "🟢 محدودیت درخواست و ضداسپم قابل تنظیم برای هر گروه\n"
    "🟡 ارسال فایل صوتی در گروه — نیازمند آزمون عملی روی هاست\n"
    "⚙️ پخش زنده ویس‌چت — <b>در حال توسعه</b>\n"
    "🟢 جست‌وجوی کاتالوگ Apple و لینک پیش‌نمایش کوتاه — بدون کلید API\n"
    "⚙️ درگاه پرداخت و تأیید خودکار — <b>در حال توسعه</b>\n"
    "━━━━━━━━━━━━━━━━━━━━\n"
    "📌 نمایش یک قابلیت در فهرست، به معنی فعال بودن آن نیست؛ وضعیت‌ها شفاف اعلام شده‌اند."
)


async def reply(update, text, **kwargs):
    if update.effective_message:
        await update.effective_message.reply_text(text, **kwargs)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    register(update)
    if context.args and context.args[0].startswith("buy_"):
        try:
            months = digits(context.args[0][4:])
        except Exception:
            months = 0
        await create_vip_order(update, context, months)
        return
    await reply(update, WELCOME, parse_mode=ParseMode.HTML,
                 reply_markup=main_keyboard(update.effective_user.id))

async def help_cmd(update, context):
    register(update); await reply(update, HELP, parse_mode=ParseMode.HTML)

async def ping_cmd(update, context):
    started = time.monotonic()
    try:
        with db() as con:
            con.execute("SELECT 1").fetchone()
        db_state = "سالم"
    except Exception:
        log.exception("Ping database check failed")
        db_state = "خطا"
    latency = round((time.monotonic() - started) * 1000)
    uptime = int(time.time() - STARTED_AT)
    hours, rem = divmod(uptime, 3600)
    minutes, seconds = divmod(rem, 60)
    await reply(update,
        "🏓 <b>MATIN MUSIC | گزارش اتصال</b>\\n"
        "━━━━━━━━━━━━━━━━━━━━\\n"
        f"🟢 ربات: آنلاین\\n⚡ پاسخ‌گویی: {latency} ms\\n"
        f"🗄 پایگاه داده: {db_state}\\n"
        f"⏱ زمان فعالیت: {hours:02}:{minutes:02}:{seconds:02}",
        parse_mode=ParseMode.HTML)

async def vip_cmd(update, context):
    register(update)
    exp=expiry(update.effective_user.id)
    status=f"🟢 اشتراک فعال تا <b>{fmt_date(exp)}</b>" if exp else "⚪ اشتراک فعالی ثبت نشده"
    prices_text=format_plan_prices()
    await reply(update, f"💎 <b>باشگاه MATIN MUSIC VIP</b>\n━━━━━━━━━━━━━━━━━━━━\n{status}\n\n<b>پلن‌های قابل سفارش</b>\n{prices_text}\n\nبرای سفارش: <code>/buy 1</code> تا <code>/buy 12</code>\nفعال‌سازی پس از بررسی پرداخت توسط مالک انجام می‌شود.",parse_mode=ParseMode.HTML)

async def status_cmd(update, context):
    exp=expiry(update.effective_user.id)
    await reply(update, f"📈 <b>وضعیت عضویت شما</b>\n{'🟢 اشتراک فعال تا '+fmt_date(exp) if exp else '⚪ در حال حاضر اشتراک فعالی برای حساب شما ثبت نشده است'}",parse_mode=ParseMode.HTML)

async def create_vip_order(update, context, months):
    plans = plan_prices()
    if months not in plans:
        await reply(update, "💎 <b>پلن‌های قابل سفارش</b>\\n" + format_plan_prices(plans) +
                    "\\n\\nنمونه: <code>/buy 1</code>", parse_mode=ParseMode.HTML)
        return
    user = update.effective_user
    chat = update.effective_chat
    if chat.type != ChatType.PRIVATE:
        me = await context.bot.get_me()
        url = f"https://t.me/{me.username}?start=buy_{months}"
        markup = InlineKeyboardMarkup([[InlineKeyboardButton("🔒 ادامه خرید در گفتگوی خصوصی", url=url)]])
        await reply(update, "🔐 برای حفظ حریم خصوصی، ثبت سفارش و پیگیری خرید فقط در گفتگوی خصوصی ربات انجام می‌شود.\\nروی دکمه زیر بزن تا ادامه خرید در پیوی باز شود.", reply_markup=markup)
        return
    with db() as con:
        cur = con.execute(
            "INSERT INTO vip_orders(user_id,plan_months,amount_toman,status,created_at) VALUES(?,?,?,'pending',?)",
            (user.id, months, plans[months], int(time.time())))
        order_id = cur.lastrowid
    username = "@" + user.username if user.username else "بدون نام کاربری"
    body = (f"🧾 <b>سفارش جدید MATIN VIP</b>\\nسفارش: <code>#{order_id}</code>"
            f"\\nکاربر: {html.escape(user.first_name or '')} ({html.escape(username)})"
            f"\\nشناسه: <code>{user.id}</code>\\nپلن: <b>{months} ماهه</b>"
            f"\\nمبلغ: <b>{plans[months]:,} تومان</b>\\n\\nپس از بررسی پرداخت، سفارش را تأیید کن.")
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ تأیید پرداخت و فعال‌سازی", callback_data=f"vipapprove:{order_id}"),
        InlineKeyboardButton("❌ رد سفارش", callback_data=f"vipreject:{order_id}")
    ]])
    try:
        await context.bot.send_message(chat_id=OWNER_ID, text=body, parse_mode=ParseMode.HTML, reply_markup=keyboard)
    except Exception:
        with db() as con:
            con.execute("UPDATE vip_orders SET status='owner_unreachable' WHERE id=?", (order_id,))
        await reply(update, "⚠️ سفارش ثبت شد اما اعلان به مالک نرسید. از پشتیبانی پیگیری کن: https://t.me/fyckiyr")
        return
    await reply(update,
        f"✅ <b>سفارش شما با موفقیت ثبت شد.</b>\\n━━━━━━━━━━━━━━━━━━━━"
        f"\\n🧾 شماره سفارش: <code>#{order_id}</code>\\n💎 پلن: <b>{months} ماهه</b>"
        f"\\n💳 مبلغ: <b>{plans[months]:,} تومان</b>"
        "\\n\\nدرخواست خرید به‌صورت خصوصی برای مالک ارسال شد. پس از بررسی پرداخت و تأیید مالک، اشتراک به‌طور خودکار فعال می‌شود."
        "\\nبرای پیگیری: <code>/myorders</code>\\nپشتیبانی: https://t.me/fyckiyr",
        parse_mode=ParseMode.HTML)


async def buy_cmd(update, context):
    try:
        months = digits(context.args[0]) if context.args else 0
    except Exception:
        months = 0
    await create_vip_order(update, context, months)


async def music_search(update, context):
    query = " ".join(context.args).strip()
    if not query and update.effective_message and update.effective_message.text:
        parts = update.effective_message.text.strip().split(maxsplit=1)
        query = parts[1].strip() if len(parts) > 1 else ""
    if not query:
        await reply(update, "🔎 نام آهنگ یا خواننده را بعد از فرمان بنویس.\\nنمونه: <code>/search Imagine Dragons</code> یا <code>جستجو آهنگ شادمهر</code>", parse_mode=ParseMode.HTML)
        return
    last = context.user_data.get("last_music_search", 0)
    if time.time() - last < 4:
        await reply(update, "⏳ برای جلوگیری از درخواست‌های پیاپی، چند ثانیه صبر کن.")
        return
    context.user_data["last_music_search"] = time.time()
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    def fetch_results():
        params = urllib.parse.urlencode({"term": query, "entity": "song", "limit": 5, "country": "US"})
        request = urllib.request.Request("https://itunes.apple.com/search?" + params, headers={"User-Agent": "MATIN-MUSIC/1.0"})
        with urllib.request.urlopen(request, timeout=12) as response:
            payload = json.loads(response.read(2_000_000).decode("utf-8"))
        return payload.get("results", [])
    try:
        results = await asyncio.to_thread(fetch_results)
    except Exception:
        log.exception("Music catalog search failed")
        await reply(update, "⚠️ سرویس جست‌وجوی کاتالوگ فعلاً در دسترس نیست. کمی بعد دوباره امتحان کن.")
        return
    if not results:
        await reply(update, "🔎 نتیجه‌ای پیدا نشد. نام خواننده یا آهنگ را دقیق‌تر وارد کن.")
        return
    lines = ["🎵 <b>نتایج جست‌وجوی موسیقی</b>", "━━━━━━━━━━━━━━━━━━━━"]
    buttons = []
    for index, item in enumerate(results[:5], 1):
        title = html.escape(str(item.get("trackName") or "بدون عنوان"))
        artist = html.escape(str(item.get("artistName") or "هنرمند نامشخص"))
        album = html.escape(str(item.get("collectionName") or ""))
        lines.append(f"\\n<b>{index}. {title}</b>\\n🎤 {artist}" + (f"\\n💿 {album}" if album else ""))
        row = []
        preview = item.get("previewUrl")
        store = item.get("trackViewUrl")
        if preview and str(preview).startswith("https://"):
            row.append(InlineKeyboardButton(f"▶️ پیش‌نمایش {index}", url=preview))
        if store and str(store).startswith("https://"):
            row.append(InlineKeyboardButton("صفحه رسمی", url=store))
        if row:
            buttons.append(row)
    lines.append("\\n<i>پیش‌نمایش‌ها از کاتالوگ رسمی Apple هستند؛ فایل کامل یا دانلود غیرمجاز ارائه نمی‌شود.</i>")
    await reply(update, "\\n".join(lines), parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(buttons) if buttons else None)


async def owner_guard(update):
    if not owner(update.effective_user.id):
        await reply(update,"🔒 <b>دسترسی محدود</b>\nاین فرمان فقط در اختیار مالک اصلی ربات قرار دارد."); return False
    return True

async def grant(update, context, days=None):
    if not await owner_guard(update): return
    if len(context.args) < (2 if days is None else 2):
        await reply(update,"🧾 <b>ساختار فرمان صحیح</b>\n<code>/grant USER_ID MONTHS</code> برای ماه\n<code>/grantdays USER_ID DAYS</code> برای روز"); return
    try:
        uid=digits(context.args[0]); amount=digits(context.args[1])
        if amount < 1 or amount > (120 if days is None else 3650): raise ValueError()
    except Exception:
        await reply(update,"⚠️ شناسه کاربر یا مدت اشتراک معتبر نیست. مقادیر را بررسی و دوباره ارسال کنید."); return
    duration = amount*30*86400 if days is None else amount*86400
    now=int(time.time())
    old=expiry(uid)
    end=max(now,old or now)+duration
    with db() as con:
        con.execute("""INSERT INTO subscriptions(user_id,starts_at,expires_at,plan_months,status,granted_by,duration_days)
        VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET expires_at=excluded.expires_at,status='active',granted_by=excluded.granted_by,duration_days=excluded.duration_days""",
        (uid,now,end,amount if days is None else 0,"active",update.effective_user.id,amount if days else amount*30))
    audit(update.effective_user.id,"grant_vip",uid,f"{amount} {'days' if days else 'months'}")
    await reply(update,f"✅ اشتراک کاربر <code>{uid}</code> تا {fmt_date(end)} فعال شد.",parse_mode=ParseMode.HTML)

async def grant_months(update, context): await grant(update,context,None)
async def grant_days(update, context): await grant(update,context,True)

async def revoke(update, context):
    if not await owner_guard(update): return
    if not context.args: await reply(update,"فرمت: /revoke USER_ID"); return
    try: uid=digits(context.args[0])
    except Exception: await reply(update,"شناسه نامعتبر است."); return
    with db() as con: con.execute("UPDATE subscriptions SET status='revoked' WHERE user_id=?",(uid,))
    audit(update.effective_user.id,"revoke_vip",uid)
    await reply(update,"✅ اشتراک لغو شد.")

async def manage_admin(update, context, add):
    if not await owner_guard(update): return
    if not context.args: await reply(update,"شناسه کاربر را وارد کنید."); return
    try: uid=digits(context.args[0])
    except Exception: await reply(update,"شناسه نامعتبر است."); return
    with db() as con:
        if add: con.execute("INSERT OR REPLACE INTO admins VALUES(?,?,?)",(uid,update.effective_user.id,int(time.time())))
        else: con.execute("DELETE FROM admins WHERE user_id=?",(uid,))
    audit(update.effective_user.id,"admin_add" if add else "admin_remove",uid)
    await reply(update,"✅ انجام شد.")

async def adminadd(update, context): await manage_admin(update,context,True)
async def adminremove(update, context): await manage_admin(update,context,False)

async def stats(update, context):
    if not await owner_guard(update): return
    now = int(time.time())
    with db() as con:
        users=con.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        groups=con.execute("SELECT COUNT(*) n FROM groups").fetchone()["n"]
        subs=con.execute("SELECT COUNT(*) n FROM subscriptions WHERE status='active' AND expires_at>?",(now,)).fetchone()["n"]
        queued=con.execute("SELECT COUNT(*) n FROM queue").fetchone()["n"]
        pending=con.execute("SELECT COUNT(*) n FROM vip_orders WHERE status='pending'").fetchone()["n"]
        approved=con.execute("SELECT COUNT(*) n FROM vip_orders WHERE status='approved'").fetchone()["n"]
        requests=con.execute("SELECT COUNT(*) n FROM request_history WHERE created_at>=?",(now-86400,)).fetchone()["n"]
    uptime = max(0, int(time.time() - STARTED_AT))
    hours, rem = divmod(uptime, 3600)
    minutes = rem // 60
    await reply(update,
        "📊 <b>گزارش مدیریتی MATIN MUSIC</b>\n━━━━━━━━━━━━━━━━━━━━"
        f"\n👤 کاربران ثبت‌شده: <b>{users:,}</b>\n👥 گروه‌های ثبت‌شده: <b>{groups:,}</b>"
        f"\n💎 اشتراک‌های فعال: <b>{subs:,}</b>\n🧾 سفارش‌های در انتظار: <b>{pending:,}</b>"
        f"\n✅ سفارش‌های تأییدشده: <b>{approved:,}</b>\n🎧 درخواست‌های ۲۴ ساعت: <b>{requests:,}</b>"
        f"\n📚 موارد داخل صف‌ها: <b>{queued:,}</b>\n⏱ زمان فعالیت این اجرا: <b>{hours} ساعت و {minutes} دقیقه</b>",
        parse_mode=ParseMode.HTML)


async def health_cmd(update, context):
    try:
        with db() as con:
            integrity = con.execute("PRAGMA quick_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(integrity)
        await reply(update, "🟢 <b>وضعیت سرویس: سالم</b>\nپایگاه داده: بررسی شد\nنسخه: Token Bot API", parse_mode=ParseMode.HTML)
    except Exception:
        log.exception("Health check failed")
        await reply(update, "🔴 بررسی سلامت با خطا روبه‌رو شد؛ مدیر سامانه باید گزارش هاست را بررسی کند.")


async def backup_cmd(update, context):
    if not await owner_guard(update):
        return
    try:
        path = create_database_backup()
        with path.open("rb") as stream:
            await context.bot.send_document(chat_id=update.effective_user.id, document=stream,
                filename=path.name, caption="🛡 نسخه پشتیبان پایگاه داده MATIN MUSIC\nاعتبار فایل با بررسی SQLite تأیید شده است.")
        audit(update.effective_user.id, "database_backup_created", None, path.name)
        await reply(update, "✅ نسخه پشتیبان ساخته و به گفتگوی خصوصی مالک ارسال شد.")
    except Exception:
        log.exception("Database backup failed")
        await reply(update, "❌ تهیه نسخه پشتیبان ناموفق بود؛ فضای دیسک و مجوز نوشتن هاست را بررسی کن.")


async def orders_cmd(update, context):
    if not await owner_guard(update):
        return
    with db() as con:
        rows = con.execute("SELECT id,user_id,plan_months,amount_toman,status FROM vip_orders ORDER BY created_at DESC LIMIT 15").fetchall()
    if not rows:
        await reply(update, "🧾 هنوز سفارشی ثبت نشده است.")
        return
    labels = {"pending": "در انتظار", "approved": "تأییدشده", "rejected": "ردشده", "owner_unreachable": "اعلان ناموفق"}
    lines = ["🧾 <b>آخرین سفارش‌های MATIN VIP</b>"]
    for row in rows:
        lines.append(f"#{row['id']} • کاربر <code>{row['user_id']}</code> • {row['plan_months']} ماه • {row['amount_toman']:,} تومان • {labels.get(row['status'], row['status'])}")
    await reply(update, "\n".join(lines), parse_mode=ParseMode.HTML)


async def myorders_cmd(update, context):
    user = update.effective_user
    with db() as con:
        rows = con.execute("SELECT id,plan_months,amount_toman,status FROM vip_orders WHERE user_id=? ORDER BY created_at DESC LIMIT 5", (user.id,)).fetchall()
    if not rows:
        await reply(update, "🧾 برای حساب شما هنوز سفارشی ثبت نشده است. برای شروع از «خرید» یا /buy استفاده کن.")
        return
    labels = {"pending": "در انتظار بررسی مالک", "approved": "تأیید و فعال‌شده", "rejected": "ردشده", "owner_unreachable": "ثبت شده؛ اعلان به مالک ناموفق"}
    lines = ["🧾 <b>پیگیری سفارش‌های شما</b>"]
    for row in rows:
        lines.append(f"#{row['id']} • پلن {row['plan_months']} ماهه • {row['amount_toman']:,} تومان\nوضعیت: <b>{labels.get(row['status'], row['status'])}</b>")
    await reply(update, "\n\n".join(lines), parse_mode=ParseMode.HTML)


async def prices(update, context):
    if not await owner_guard(update): return
    months_list=(1,2,3,6,12)
    if len(context.args)!=5:
        await reply(update,"فرمت: /setprices 70000 140000 210000 420000 840000\nترتیب مبالغ: ۱، ۲، ۳، ۶ و ۱۲ ماهه"); return
    try:
        values=[digits(x) for x in context.args]
        if any(value<1000 or value>100000000 for value in values): raise ValueError()
    except Exception:
        await reply(update,"⚠️ هر پنج مبلغ باید عددی بین ۱٬۰۰۰ تا ۱۰۰٬۰۰۰٬۰۰۰ تومان باشد."); return
    for months,amount in zip(months_list,values):
        set_setting(f"plan_price_{months}",str(amount))
    audit(update.effective_user.id,"vip_prices_updated",None,",".join(map(str,values)))
    await reply(update,"✅ تعرفه پنج پلن ذخیره شد. از این پس سفارش‌های جدید با قیمت‌های تازه ثبت می‌شوند؛ سفارش‌های قبلی تغییر نمی‌کنند.")


async def announce(update, context):
    if not await owner_guard(update): return
    if update.effective_chat.type not in (ChatType.GROUP,ChatType.SUPERGROUP):
        await reply(update,"این دستور را در گروه مقصد اجرا کن."); return
    body=" ".join(context.args).strip()
    if not body: await reply(update,"فرمت: /announce متن"); return
    await reply(update,"📢 <b>اطلاعیه مدیریت</b>\n\n"+html.escape(body),parse_mode=ParseMode.HTML)

async def group_admin(update, context):
    """Only Telegram's role in this exact chat grants group-admin powers."""
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return False
    try:
        member = await context.bot.get_chat_member(chat.id, user.id)
        return member.status in ("administrator", "creator")
    except Exception:
        log.exception("Could not verify group administrator | chat=%s user=%s", chat.id, user.id)
        return False

def audio_of(message):
    media=message.audio or message.voice or (message.document if message.document and (message.document.mime_type or "").startswith("audio/") else None)
    if not media: return None
    return media.file_id, (getattr(media,"title",None) or getattr(media,"file_name",None) or "فایل صوتی"), int(getattr(media,"duration",0) or 0)

def player_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⏭ آهنگ بعدی", callback_data="player:next"),
         InlineKeyboardButton("📋 مشاهده صف", callback_data="player:queue")],
        [InlineKeyboardButton("⭐ ذخیره در علاقه‌مندی‌ها", callback_data="player:favorite")]
    ])

async def play_file(update, context):
    register(update)
    msg=update.effective_message
    if msg.chat.type not in (ChatType.GROUP,ChatType.SUPERGROUP):
        await reply(update,"این فرمان را داخل گروه اجرا کن."); return
    if not msg.reply_to_message:
        await reply(update,"روی پیام فایل صوتی ریپلای کن و «پخش» بفرست."); return
    audio=audio_of(msg.reply_to_message)
    if not audio: await reply(update,"پیام ریپلای‌شده فایل صوتی معتبر ندارد."); return
    fid,title,dur=audio
    now=int(time.time())
    with db() as con:
        count=con.execute("SELECT COUNT(*) n FROM queue WHERE chat_id=?",(msg.chat_id,)).fetchone()["n"]
        if count>=MAX_QUEUE: await reply(update,"ظرفیت صف پر شده است."); return
        duplicate=con.execute("SELECT 1 FROM queue WHERE chat_id=? AND file_id=? LIMIT 1",(msg.chat_id,fid)).fetchone()
        if duplicate:
            await reply(update,"🔁 این فایل همین حالا در صف گروه وجود دارد؛ برای جلوگیری از تکرار، دوباره ثبت نشد.")
            return
        cfg=con.execute("SELECT max_requests,window_seconds FROM group_settings WHERE chat_id=?",(msg.chat_id,)).fetchone()
        user_limit=int(cfg["max_requests"]) if cfg else DEFAULT_GROUP_REQUEST_LIMIT
        window=int(cfg["window_seconds"]) if cfg else GROUP_REQUEST_WINDOW
        recent=con.execute("SELECT COUNT(*) n FROM request_history WHERE chat_id=? AND user_id=? AND created_at>=?",
                           (msg.chat_id,update.effective_user.id,now-window)).fetchone()["n"]
        if recent>=user_limit:
            await reply(update,f"⏳ محدودیت درخواست گروه فعال است؛ هر کاربر حداکثر {user_limit} درخواست در {window//60} دقیقه می‌تواند ثبت کند.")
            return
        try:
            cur=con.execute("INSERT INTO queue(chat_id,requester_id,requester_name,file_id,title,duration,created_at) VALUES(?,?,?,?,?,?,?)",
                            (msg.chat_id,update.effective_user.id,update.effective_user.first_name,fid,title,dur,now))
        except sqlite3.IntegrityError:
            await reply(update,"🔁 این فایل هم‌زمان توسط عضو دیگری ثبت شد؛ درخواست تکراری پذیرفته نشد.")
            return
        con.execute("INSERT INTO request_history(chat_id,user_id,title,created_at) VALUES(?,?,?,?)",
                    (msg.chat_id,update.effective_user.id,title,now))
        pos=con.execute("SELECT COUNT(*) n FROM queue WHERE chat_id=? AND id<=?",(msg.chat_id,cur.lastrowid)).fetchone()["n"]
    # Bot API can resend an audio file as a message; it cannot stream into a voice chat.
    if pos==1 and voice_player.ready:
        try: await voice_player.play_file_id(context.bot,msg.chat_id,fid)
        except Exception: log.warning("Live voice auto-start unavailable; request remains queued",exc_info=True)
    if pos==1:
        try:
            await context.bot.send_audio(chat_id=msg.chat_id,audio=fid,caption="🎵 MATIN MUSIC | در حال ارسال درخواست صوتی",reply_markup=player_keyboard())
        except Exception as exc:
            log.exception("send_audio failed")
            await reply(update,"درخواست در صف ثبت شد؛ ارسال فایل ناموفق بود. بررسی دسترسی ربات لازم است.")
            return
    await reply(update,f"✅ «{html.escape(title)}» در صف ثبت شد. جایگاه: {pos}",parse_mode=ParseMode.HTML)

async def queue_cmd(update, context):
    chat=update.effective_chat.id
    with db() as con: rows=con.execute("SELECT title,requester_name FROM queue WHERE chat_id=? ORDER BY id LIMIT 20",(chat,)).fetchall()
    if not rows: await reply(update,"🎧 صف خالی است."); return
    lines=["🎼 <b>صف درخواست‌ها</b>"]+[f"{i}. {html.escape(r['title'])} — {html.escape(r['requester_name'])}" for i,r in enumerate(rows,1)]
    await reply(update,"\n".join(lines),parse_mode=ParseMode.HTML)

async def remove_queue(update, context, first=False, clear=False):
    if not await group_admin(update,context):
        await reply(update,"⛔ فقط مدیر گروه می‌تواند این کار را انجام دهد."); return
    chat=update.effective_chat.id
    next_track=None
    with db() as con:
        if clear:
            cur=con.execute("DELETE FROM queue WHERE chat_id=?",(chat,)); n=cur.rowcount
            con.execute("DELETE FROM skip_votes WHERE chat_id=?",(chat,))
        else:
            pos=1
            if not first:
                if not context.args: await reply(update,"فرمت: /remove 2"); return
                try: pos=digits(context.args[0])
                except Exception: await reply(update,"شماره نامعتبر است."); return
                if pos<1: await reply(update,"شماره باید بزرگ‌تر از صفر باشد."); return
            row=con.execute("SELECT id FROM queue WHERE chat_id=? ORDER BY id LIMIT 1 OFFSET ?",(chat,pos-1)).fetchone()
            if not row: await reply(update,"این شماره در صف وجود ندارد."); return
            con.execute("DELETE FROM queue WHERE id=?",(row["id"],)); n=1
            con.execute("DELETE FROM skip_votes WHERE chat_id=? AND queue_id=?",(chat,row["id"]))
            if first:
                next_track=con.execute("SELECT file_id,title FROM queue WHERE chat_id=? ORDER BY id LIMIT 1",(chat,)).fetchone()
    if clear and voice_player.ready:
        try: await voice_player.leave(chat)
        except Exception: log.exception("Voice stop after clear failed")
    if first and voice_player.ready:
        try:
            if next_track: await voice_player.play_file_id(context.bot,chat,next_track["file_id"])
            else: await voice_player.leave(chat)
        except Exception: log.exception("Voice queue advance failed")
    if first and next_track:
        try:
            await context.bot.send_audio(chat_id=chat,audio=next_track["file_id"],caption="🎵 MATIN MUSIC | درخواست بعدی صف",reply_markup=player_keyboard())
        except Exception:
            log.exception("Could not send next queued audio")
            await reply(update,"⚠️ مورد قبلی از صف حذف شد، اما ارسال فایل بعدی ناموفق بود. دسترسی ارسال فایل ربات را بررسی کن.")
            return
    if first and next_track:
        await reply(update,f"⏭ درخواست قبلی رد شد؛ «{html.escape(next_track['title'])}» به‌عنوان مورد بعدی ارسال شد.",parse_mode=ParseMode.HTML)
    elif clear:
        await reply(update,f"🧹 صف پاک شد؛ {n} درخواست حذف شد. این کار پیام صوتی ارسال‌شده را از گروه حذف نمی‌کند.")
    else:
        await reply(update,f"✅ {n} مورد از صف حذف شد.")

async def skip(update, context): await remove_queue(update,context,first=True)
async def vote_skip(update, context):
    chat=update.effective_chat
    user=update.effective_user
    if chat.type not in (ChatType.GROUP,ChatType.SUPERGROUP):
        await reply(update,"این رأی‌گیری فقط داخل گروه فعال است."); return
    if not user or user.is_bot:
        await reply(update,"فقط اعضای انسانی گروه می‌توانند رأی بدهند."); return
    with db() as con:
        current=con.execute("SELECT id,title FROM queue WHERE chat_id=? ORDER BY id LIMIT 1",(chat.id,)).fetchone()
        if not current:
            await reply(update,"🎧 صف خالی است؛ آهنگی برای رأی‌گیری وجود ندارد."); return
        cur=con.execute("INSERT OR IGNORE INTO skip_votes(chat_id,queue_id,user_id,created_at) VALUES(?,?,?,?)",
                        (chat.id,current["id"],user.id,int(time.time())))
        votes=con.execute("SELECT COUNT(*) n FROM skip_votes WHERE chat_id=? AND queue_id=?",
                          (chat.id,current["id"])).fetchone()["n"]
    if cur.rowcount==0:
        await reply(update,"🗳 رأی شما قبلاً برای این آهنگ ثبت شده است."); return
    try:
        members=await context.bot.get_chat_member_count(chat.id)
        threshold=min(5,max(2,(int(members)+9)//10))
    except Exception:
        threshold=3
    if votes<threshold:
        await reply(update,f"🗳 رأی رد آهنگ ثبت شد: <b>{votes}/{threshold}</b>\nآهنگ: {html.escape(current['title'])}",parse_mode=ParseMode.HTML)
        return
    next_track=None
    advanced=False
    with db() as con:
        latest=con.execute("SELECT id FROM queue WHERE chat_id=? ORDER BY id LIMIT 1",(chat.id,)).fetchone()
        if latest and latest["id"]==current["id"]:
            con.execute("DELETE FROM queue WHERE id=?",(current["id"],))
            next_track=con.execute("SELECT file_id,title FROM queue WHERE chat_id=? ORDER BY id LIMIT 1",(chat.id,)).fetchone()
            con.execute("DELETE FROM skip_votes WHERE chat_id=?",(chat.id,))
            advanced=True
    if not advanced:
        await reply(update,"ℹ️ صف هم‌زمان تغییر کرد؛ رأی‌گیری قبلی بسته شد."); return
    if next_track:
        if voice_player.ready:
            try: await voice_player.play_file_id(context.bot,chat.id,next_track["file_id"])
            except Exception: log.exception("Voice playback after vote skip failed")
        try:
            await context.bot.send_audio(chat_id=chat.id,audio=next_track["file_id"],caption="🎵 MATIN MUSIC | آهنگ بعدی صف",reply_markup=player_keyboard())
        except Exception:
            log.exception("Could not send next audio after skip vote")
            await reply(update,"⚠️ رأی‌ها به حد نصاب رسید و آهنگ قبلی از صف خارج شد؛ ارسال آهنگ بعدی ناموفق بود.")
            return
        await reply(update,f"⏭ رأی‌گیری کامل شد؛ آهنگ بعدی ارسال شد: «{html.escape(next_track['title'])}»",parse_mode=ParseMode.HTML)
    else:
        await reply(update,"⏭ رأی‌گیری کامل شد؛ آهنگ از صف خارج شد و صف اکنون خالی است.")

async def group_limit(update, context):
    if update.effective_chat.type not in (ChatType.GROUP,ChatType.SUPERGROUP):
        await reply(update,"تنظیم محدودیت فقط داخل گروه انجام می‌شود."); return
    if not await group_admin(update,context):
        await reply(update,"⛔ فقط مدیر گروه می‌تواند محدودیت درخواست را تغییر دهد."); return
    if not context.args:
        with db() as con:
            cfg=con.execute("SELECT max_requests,window_seconds FROM group_settings WHERE chat_id=?",(update.effective_chat.id,)).fetchone()
        limit=int(cfg["max_requests"]) if cfg else DEFAULT_GROUP_REQUEST_LIMIT
        window=int(cfg["window_seconds"]) if cfg else GROUP_REQUEST_WINDOW
        await reply(update,f"🛡 محدودیت فعلی: هر کاربر حداکثر {limit} درخواست در {window//60} دقیقه.\nبرای تغییر: محدودیت ۵")
        return
    try:
        limit=digits(context.args[0])
        if not 1<=limit<=10: raise ValueError()
    except Exception:
        await reply(update,"عدد محدودیت باید بین ۱ تا ۱۰ باشد. نمونه: محدودیت ۵"); return
    with db() as con:
        con.execute("""INSERT INTO group_settings(chat_id,max_requests,window_seconds,updated_by,updated_at)
            VALUES(?,?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET max_requests=excluded.max_requests,
            window_seconds=excluded.window_seconds,updated_by=excluded.updated_by,updated_at=excluded.updated_at""",
            (update.effective_chat.id,limit,GROUP_REQUEST_WINDOW,update.effective_user.id,int(time.time())))
    audit(update.effective_user.id,"group_request_limit",update.effective_chat.id,f"limit={limit};window={GROUP_REQUEST_WINDOW}")
    await reply(update,f"✅ محدودیت ذخیره شد؛ هر کاربر حداکثر {limit} درخواست در ۱۰ دقیقه می‌تواند ثبت کند.")

async def clear(update, context): await remove_queue(update,context,clear=True)
async def vstart_cmd(update, context):
    chat=update.effective_chat
    if chat.type not in (ChatType.GROUP,ChatType.SUPERGROUP):
        await reply(update,"این فرمان را داخل گروه اجرا کن."); return
    if not voice_player.ready:
        await reply(update,"⚠️ موتور ویس‌چت آماده نیست؛ API_ID، API_HASH، VOICE_SESSION_STRING و FFmpeg را بررسی کن."); return
    with db() as con:
        track=con.execute("SELECT file_id,title FROM queue WHERE chat_id=? ORDER BY id LIMIT 1",(chat.id,)).fetchone()
    if not track:
        await reply(update,"صف خالی است؛ ابتدا یک فایل صوتی به صف اضافه کن."); return
    try:
        await voice_player.play_file_id(context.bot,chat.id,track["file_id"])
        await reply(update,f"🔊 پخش زنده آغاز شد: {html.escape(track['title'])}",parse_mode=ParseMode.HTML)
    except Exception:
        log.exception("Voice-chat start failed")
        await reply(update,"❌ پخش شروع نشد. باید ویس‌چت گروه از قبل فعال باشد و حساب پخش‌کننده عضو گروه باشد.")
async def vstop_cmd(update, context):
    if not voice_player.ready:
        await reply(update,"موتور ویس‌چت پیکربندی نشده است."); return
    await voice_player.leave(update.effective_chat.id)
    await reply(update,"⏹ پخش زنده متوقف شد.")
async def vstatus_cmd(update, context):
    await reply(update,"🎚 موتور ویس‌چت: "+("آماده" if voice_player.ready else "غیرفعال؛ session یا FFmpeg تنظیم نیست"))
async def stop_cmd(update, context):
    await vstop_cmd(update, context)
async def remove(update, context): await remove_queue(update,context)


async def save_favorite(update, context):
    msg=update.effective_message
    if not msg.reply_to_message: await reply(update,"روی فایل صوتی ریپلای کن و «ذخیره» بفرست."); return
    audio=audio_of(msg.reply_to_message)
    if not audio: await reply(update,"فایل صوتی معتبر پیدا نشد."); return
    fid,title,dur=audio
    with db() as con:
        cur=con.execute("INSERT OR IGNORE INTO favorites(user_id,file_id,title,duration,created_at) VALUES(?,?,?,?,?)",
                        (update.effective_user.id,fid,title,dur,int(time.time())))
    await reply(update,"⭐ به علاقه‌مندی‌ها اضافه شد." if cur.rowcount else "این فایل قبلاً ذخیره شده است.")

async def favorites(update, context):
    with db() as con: rows=con.execute("SELECT title FROM favorites WHERE user_id=? ORDER BY id DESC LIMIT 20",(update.effective_user.id,)).fetchall()
    if not rows: await reply(update,"⭐ فهرست علاقه‌مندی‌ها خالی است."); return
    await reply(update,"⭐ علاقه‌مندی‌ها\n"+"\n".join(f"{i}. {html.escape(r['title'])}" for i,r in enumerate(rows,1)),parse_mode=ParseMode.HTML)

def playlist_name(context):
    return " ".join(getattr(context,"args",[]) or []).strip()[:40]

async def create_playlist(update, context):
    name=playlist_name(context)
    if not name:
        await reply(update,"فرمت: ساخت‌پلی‌لیست نام پلی‌لیست"); return
    uid=update.effective_user.id
    with db() as con:
        count=con.execute("SELECT COUNT(*) n FROM playlists WHERE user_id=?",(uid,)).fetchone()["n"]
        limit=MAX_PLAYLISTS_VIP if expiry(uid) else MAX_PLAYLISTS_FREE
        if count>=limit:
            await reply(update,f"ظرفیت پلی‌لیست حساب شما تکمیل است ({limit} مورد)."); return
        try:
            con.execute("INSERT INTO playlists(user_id,name,created_at) VALUES(?,?,?)",(uid,name,int(time.time())))
        except sqlite3.IntegrityError:
            await reply(update,"این نام قبلاً برای پلی‌لیست شما ثبت شده است."); return
    await reply(update,f"✅ پلی‌لیست «{html.escape(name)}» ساخته شد.",parse_mode=ParseMode.HTML)

async def list_playlists(update, context):
    uid=update.effective_user.id
    with db() as con:
        rows=con.execute("""SELECT p.id,p.name,COUNT(t.id) tracks FROM playlists p
            LEFT JOIN playlist_tracks t ON t.playlist_id=p.id
            WHERE p.user_id=? GROUP BY p.id ORDER BY p.created_at DESC""",(uid,)).fetchall()
    if not rows:
        await reply(update,"🎼 هنوز پلی‌لیستی نساخته‌ای. برای شروع بنویس: ساخت‌پلی‌لیست نام"); return
    lines=["🎼 <b>کتابخانه پلی‌لیست‌های تو</b>"]
    lines.extend(f"{i}. <b>{html.escape(x['name'])}</b> — {x['tracks']} فایل" for i,x in enumerate(rows,1))
    lines.append("\nبرای افزودن فایل: روی صوت ریپلای کن و «افزودن‌به‌پلی‌لیست نام» را بفرست.")
    await reply(update,"\n".join(lines),parse_mode=ParseMode.HTML)

async def add_playlist_track(update, context):
    name=playlist_name(context)
    msg=update.effective_message
    if not name or not msg.reply_to_message:
        await reply(update,"روی فایل صوتی ریپلای کن و بنویس: افزودن‌به‌پلی‌لیست نام"); return
    audio=audio_of(msg.reply_to_message)
    if not audio:
        await reply(update,"پیام ریپلای‌شده فایل صوتی معتبر ندارد."); return
    fid,title,dur=audio
    with db() as con:
        pl=con.execute("SELECT id FROM playlists WHERE user_id=? AND name=?",(update.effective_user.id,name)).fetchone()
        if not pl:
            await reply(update,"این پلی‌لیست پیدا نشد. ابتدا آن را بساز یا نامش را بررسی کن."); return
        count=con.execute("SELECT COUNT(*) n FROM playlist_tracks WHERE playlist_id=?",(pl["id"],)).fetchone()["n"]
        if count>=MAX_TRACKS_PER_PLAYLIST:
            await reply(update,"هر پلی‌لیست حداکثر ۵۰ فایل می‌پذیرد."); return
        try:
            con.execute("INSERT INTO playlist_tracks(playlist_id,file_id,title,duration,created_at) VALUES(?,?,?,?,?)",
                (pl["id"],fid,title,dur,int(time.time())))
        except sqlite3.IntegrityError:
            await reply(update,"این فایل از قبل در پلی‌لیست وجود دارد."); return
    await reply(update,f"➕ «{html.escape(title)}» به پلی‌لیست «{html.escape(name)}» اضافه شد.",parse_mode=ParseMode.HTML)

async def play_playlist(update, context):
    name=playlist_name(context)
    if not name:
        await reply(update,"فرمت: پخش‌پلی‌لیست نام پلی‌لیست"); return
    with db() as con:
        pl=con.execute("SELECT id FROM playlists WHERE user_id=? AND name=?",(update.effective_user.id,name)).fetchone()
        if not pl:
            await reply(update,"پلی‌لیست موردنظر پیدا نشد."); return
        tracks=con.execute("SELECT file_id,title FROM playlist_tracks WHERE playlist_id=? ORDER BY id LIMIT ?",(pl["id"],MAX_PLAYLIST_DELIVERY)).fetchall()
    if not tracks:
        await reply(update,"این پلی‌لیست هنوز فایلی ندارد."); return
    await reply(update,f"🎼 ارسال {len(tracks)} فایل اول پلی‌لیست «{html.escape(name)}» آغاز شد. این ارسال پیام صوتی است، نه پخش زنده ویس‌چت.",parse_mode=ParseMode.HTML)
    for track in tracks:
        try:
            await context.bot.send_audio(chat_id=update.effective_chat.id,audio=track["file_id"],
                caption=f"🎵 {html.escape(track['title'])}",parse_mode=ParseMode.HTML)
        except Exception:
            log.exception("Playlist delivery failed")
            await reply(update,"⚠️ ارسال ادامه پلی‌لیست متوقف شد؛ مجوز ارسال فایل یا دسترسی ربات را بررسی کن.")
            break

async def rename_playlist(update, context):
    args=getattr(context,"args",[]) or []
    if len(args)<2:
        await reply(update,"فرمت: تغییرنام‌پلی‌لیست نام‌قدیمی نام‌جدید"); return
    old_name=args[0].strip()[:40]
    new_name=" ".join(args[1:]).strip()[:40]
    if not old_name or not new_name:
        await reply(update,"نام قدیمی و جدید باید وارد شوند."); return
    with db() as con:
        try:
            cur=con.execute("UPDATE playlists SET name=? WHERE user_id=? AND name=?",
                            (new_name,update.effective_user.id,old_name))
        except sqlite3.IntegrityError:
            await reply(update,"این نام برای یکی دیگر از پلی‌لیست‌های شما استفاده شده است."); return
    await reply(update,f"✏️ نام پلی‌لیست به «{html.escape(new_name)}» تغییر کرد." if cur.rowcount else "پلی‌لیست قبلی پیدا نشد.",parse_mode=ParseMode.HTML)

async def remove_playlist_track(update, context):
    args=getattr(context,"args",[]) or []
    if len(args)<2:
        await reply(update,"فرمت: حذف‌آهنگ‌ازپلی‌لیست نام‌پلی‌لیست شماره"); return
    name=args[0].strip()[:40]
    try: pos=digits(args[1])
    except Exception: pos=0
    if pos<1:
        await reply(update,"شماره آهنگ باید عددی بزرگ‌تر از صفر باشد."); return
    with db() as con:
        pl=con.execute("SELECT id FROM playlists WHERE user_id=? AND name=?",
                       (update.effective_user.id,name)).fetchone()
        if not pl:
            await reply(update,"پلی‌لیست پیدا نشد."); return
        track=con.execute("SELECT id,title FROM playlist_tracks WHERE playlist_id=? ORDER BY id LIMIT 1 OFFSET ?",
                          (pl["id"],pos-1)).fetchone()
        if track:
            con.execute("DELETE FROM playlist_tracks WHERE id=?",(track["id"],))
    if track:
        await reply(update,f"🗑 «{html.escape(track['title'])}» از پلی‌لیست «{html.escape(name)}» حذف شد.",parse_mode=ParseMode.HTML)
    else:
        await reply(update,"این شماره در پلی‌لیست وجود ندارد.")

async def delete_playlist(update, context):
    name=playlist_name(context)
    if not name:
        await reply(update,"فرمت: حذف‌پلی‌لیست نام پلی‌لیست"); return
    with db() as con:
        cur=con.execute("DELETE FROM playlists WHERE user_id=? AND name=?",(update.effective_user.id,name))
    await reply(update,"🗑 پلی‌لیست و فایل‌های داخل آن حذف شد." if cur.rowcount else "پلی‌لیست پیدا نشد.")

async def remove_favorite(update, context):
    try: pos=digits(context.args[0]) if context.args else 0
    except Exception: pos=0
    if pos<1:
        await reply(update,"فرمت: حذف‌علاقه‌مندی شماره؛ ابتدا «علاقه‌مندی» را ببین."); return
    with db() as con:
        row=con.execute("SELECT id FROM favorites WHERE user_id=? ORDER BY id DESC LIMIT 1 OFFSET=?",
                        (update.effective_user.id,pos-1)).fetchone()
        if row: con.execute("DELETE FROM favorites WHERE id=?",(row["id"],))
    await reply(update,"🗑 مورد انتخاب‌شده حذف شد." if row else "این شماره در علاقه‌مندی‌ها وجود ندارد.")

async def profile(update, context):
    uid=update.effective_user.id
    with db() as con:
        fav=con.execute("SELECT COUNT(*) n FROM favorites WHERE user_id=?",(uid,)).fetchone()["n"]
        pls=con.execute("SELECT COUNT(*) n FROM playlists WHERE user_id=?",(uid,)).fetchone()["n"]
        req=con.execute("SELECT COUNT(*) n FROM request_history WHERE user_id=?",(uid,)).fetchone()["n"]
    exp=expiry(uid)
    remaining=max(0,(exp-int(time.time())+86399)//86400) if exp else 0
    await reply(update,f"👤 <b>پروفایل MATIN MUSIC</b>\n━━━━━━━━━━━━━━━━\nنام: {html.escape(update.effective_user.first_name or 'کاربر')}\nدرخواست‌های ثبت‌شده: <b>{req}</b>\nعلاقه‌مندی‌ها: <b>{fav}</b>\nپلی‌لیست‌ها: <b>{pls}</b>\nوضعیت VIP: <b>{'فعال' if exp else 'غیرفعال'}</b>\nروزهای باقی‌مانده: <b>{remaining}</b>",parse_mode=ParseMode.HTML)

async def group_leaderboard(update, context):
    if update.effective_chat.type not in (ChatType.GROUP,ChatType.SUPERGROUP):
        await reply(update,"این گزارش فقط داخل گروه قابل مشاهده است."); return
    since=int(time.time())-30*86400
    with db() as con:
        rows=con.execute("""SELECT h.user_id,COUNT(*) total,MAX(u.first_name) first_name,MAX(u.username) username
            FROM request_history h LEFT JOIN users u ON u.user_id=h.user_id
            WHERE h.chat_id=? AND h.created_at>=? GROUP BY h.user_id ORDER BY total DESC LIMIT 10""",
            (update.effective_chat.id,since)).fetchall()
    if not rows:
        await reply(update,"📊 هنوز درخواست ثبت‌شده‌ای برای رتبه‌بندی این گروه وجود ندارد."); return
    lines=["🏆 <b>فعال‌ترین درخواست‌دهندگان موسیقی | ۳۰ روز اخیر</b>"]
    lines.extend(f"{i}. {html.escape('@'+row['username'] if row['username'] else (row['first_name'] or str(row['user_id'])))} — {row['total']} درخواست" for i,row in enumerate(rows,1))
    await reply(update,"\n".join(lines),parse_mode=ParseMode.HTML)

async def callback(update, context):
    q=update.callback_query
    uid=q.from_user.id; key=q.data
    if key == "player:queue":
        chat_id = q.message.chat_id
        with db() as con:
            rows = con.execute("SELECT title,requester_name FROM queue WHERE chat_id=? ORDER BY id LIMIT 15",(chat_id,)).fetchall()
        await q.answer("صف به‌روزرسانی شد.")
        body = "🎼 <b>صف پخش MATIN MUSIC</b>\\n" + ("\\n".join(f"{i}. {html.escape(row['title'])} — {html.escape(row['requester_name'])}" for i,row in enumerate(rows,1)) if rows else "صف در حال حاضر خالی است.")
        await context.bot.send_message(chat_id=chat_id,text=body,parse_mode=ParseMode.HTML,reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔄 به‌روزرسانی صف",callback_data="player:queue")]]))
        return
    if key == "player:favorite":
        media = getattr(q.message,"audio",None) or getattr(q.message,"voice",None)
        if not media:
            await q.answer("فایل صوتی این پیام در دسترس نیست.",show_alert=True); return
        title = getattr(media,"title",None) or getattr(media,"file_name",None) or "فایل صوتی"
        with db() as con:
            cur = con.execute("INSERT OR IGNORE INTO favorites(user_id,file_id,title,duration,created_at) VALUES(?,?,?,?,?)",
                (uid,media.file_id,title,int(getattr(media,"duration",0) or 0),int(time.time())))
        await q.answer("به علاقه‌مندی‌ها اضافه شد." if cur.rowcount else "این فایل قبلاً ذخیره شده است.",show_alert=True)
        return
    if key == "player:next":
        await q.answer("در حال بررسی دسترسی و رفتن به درخواست بعدی…")
        await skip(update,context)
        return
    if key.startswith("vipapprove:") or key.startswith("vipreject:"):
        if not owner(uid):
            await q.answer("فقط مالک می‌تواند سفارش را بررسی کند.",show_alert=True); return
        await q.answer()
        try: oid=int(key.split(":",1)[1])
        except Exception: return
        with db() as con:
            order=con.execute("SELECT * FROM vip_orders WHERE id=?",(oid,)).fetchone()
            if not order or order["status"]!="pending":
                await q.edit_message_reply_markup(reply_markup=None)
                await context.bot.send_message(chat_id=uid,text="ℹ️ این سفارش قبلاً بررسی شده یا وجود ندارد.")
                return
            target=int(order["user_id"])
            if key.startswith("vipapprove:"):
                now=int(time.time()); months=int(order["plan_months"])
                old=expiry(target); end=max(now,old or now)+months*30*86400
                con.execute("""INSERT INTO subscriptions(user_id,starts_at,expires_at,plan_months,status,granted_by,duration_days)
                    VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET starts_at=excluded.starts_at,expires_at=excluded.expires_at,plan_months=excluded.plan_months,status='active',granted_by=excluded.granted_by,duration_days=excluded.duration_days""",
                    (target,now,end,months,"active",uid,months*30))
                con.execute("UPDATE vip_orders SET status='approved',decided_at=?,decided_by=? WHERE id=?",(now,uid,oid))
                audit(uid,"vip_order_approved",target,f"order={oid};months={months}")
            else:
                con.execute("UPDATE vip_orders SET status='rejected',decided_at=?,decided_by=? WHERE id=?",(int(time.time()),uid,oid))
                audit(uid,"vip_order_rejected",target,f"order={oid}")
        if key.startswith("vipapprove:"):
            try: await context.bot.send_message(chat_id=target,text=f"🎉 اشتراک MATIN VIP شما فعال شد.\nپلن: {months} ماهه\nاعتبار تا: {fmt_date(end)}")
            except Exception: pass
            await q.edit_message_text(f"✅ سفارش #{oid} تأیید شد و اشتراک {months} ماهه فعال شد.")
        else:
            try: await context.bot.send_message(chat_id=target,text=f"❌ سفارش MATIN VIP شما (#{oid}) تأیید نشد. برای پیگیری با پشتیبانی تماس بگیر: https://t.me/fyckiyr")
            except Exception: pass
            await q.edit_message_text(f"❌ سفارش #{oid} رد شد.")
        return
    await q.answer()
    if key=="home": text=WELCOME; markup=main_keyboard(uid)
    elif key=="help": text=HELP; markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 بازگشت",callback_data="home")]])
    elif key=="vip":
        exp=expiry(uid); text=f"💎 وضعیت عضویت: {'فعال تا '+fmt_date(exp) if exp else 'غیرفعال'}\nپلن‌ها: /buy 1، /buy 2، /buy 3، /buy 6، /buy 12"; markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 بازگشت",callback_data="home")]])
    elif key=="status":
        exp=expiry(uid); text=f"📈 وضعیت حساب: {'فعال تا '+fmt_date(exp) if exp else 'بدون اشتراک فعال'}"; markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 بازگشت",callback_data="home")]])
    elif key=="profile":
        with db() as con:
            fav=con.execute("SELECT COUNT(*) n FROM favorites WHERE user_id=?",(uid,)).fetchone()["n"]
            pls=con.execute("SELECT COUNT(*) n FROM playlists WHERE user_id=?",(uid,)).fetchone()["n"]
            req=con.execute("SELECT COUNT(*) n FROM request_history WHERE user_id=?",(uid,)).fetchone()["n"]
        exp=expiry(uid); remaining=max(0,(exp-int(time.time())+86399)//86400) if exp else 0
        text=f"👤 <b>پروفایل MATIN MUSIC</b>\nدرخواست‌ها: {req}\nعلاقه‌مندی‌ها: {fav}\nپلی‌لیست‌ها: {pls}\nVIP: {'فعال' if exp else 'غیرفعال'}\nروزهای باقی‌مانده: {remaining}"
        markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 بازگشت",callback_data="home")]])
    elif key=="playlists":
        with db() as con:
            rows=con.execute("""SELECT p.name,COUNT(t.id) tracks FROM playlists p LEFT JOIN playlist_tracks t ON t.playlist_id=p.id
                WHERE p.user_id=? GROUP BY p.id ORDER BY p.created_at DESC LIMIT 15""",(uid,)).fetchall()
        text="🎼 <b>پلی‌لیست‌های من</b>\n"+"\n".join(f"• {html.escape(x['name'])} — {x['tracks']} فایل" for x in rows) if rows else "🎼 هنوز پلی‌لیستی نساخته‌ای.\nبرای ساخت: ساخت‌پلی‌لیست نام"
        markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 بازگشت",callback_data="home")]])
    elif key=="features": text=FEATURES; markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 بازگشت",callback_data="home")]])
    elif key=="owner" and owner(uid):
        text="👑 <b>کنسول مدیریت مالک | MATIN MUSIC</b>\n━━━━━━━━━━━━━━━━━━━━\n💎 <b>مدیریت اشتراک</b>\n<code>/grant USER_ID MONTHS</code> — اعطای اشتراک ماهانه\n<code>/grantdays USER_ID DAYS</code> — اعطای اشتراک روزانه\n<code>/revoke USER_ID</code> — لغو اشتراک\n\n🛡 <b>مدیریت دسترسی مدیران</b>\n<code>/adminadd USER_ID</code> — افزودن مدیر\n<code>/adminremove USER_ID</code> — حذف مدیر\n\n📊 <b>گزارش و تنظیمات</b>\n<code>/stats</code> — داشبورد آمار و عملکرد\n<code>/orders</code> — گزارش سفارش‌های اخیر\n<code>/backup</code> — ساخت نسخه پشتیبان دیتابیس\n<code>/health</code> — بررسی سلامت پایگاه داده\n<code>/setprices 70000 140000 210000 420000 840000</code> — تنظیم پنج تعرفه\n<code>/announce متن</code> — ثبت پیام اطلاع‌رسانی در همین گفتگو\n━━━━━━━━━━━━━━━━━━━━\n🔐 دسترسی این بخش فقط برای مالک اصلی فعال است."
        markup=InlineKeyboardMarkup([[InlineKeyboardButton("🧾 سفارش‌های در انتظار",callback_data="ownerorders")],[InlineKeyboardButton("🏠 بازگشت",callback_data="home")]])
    elif key=="ownerorders" and owner(uid):
        with db() as con:
            orders=con.execute("SELECT id,user_id,plan_months,amount_toman FROM vip_orders WHERE status='pending' ORDER BY created_at DESC LIMIT 10").fetchall()
        text="🧾 <b>سفارش‌های در انتظار بررسی</b>\n"+("\n".join(f"#{x['id']} • کاربر {x['user_id']} • {x['plan_months']} ماه • {x['amount_toman']:,} تومان" for x in orders) if orders else "سفارشی برای بررسی وجود ندارد.")
        rows=[[InlineKeyboardButton(f"✅ تأیید #{x['id']}",callback_data=f"vipapprove:{x['id']}"),InlineKeyboardButton(f"❌ رد #{x['id']}",callback_data=f"vipreject:{x['id']}")] for x in orders]
        rows.append([InlineKeyboardButton("🏠 بازگشت",callback_data="home")])
        markup=InlineKeyboardMarkup(rows)
    else: text="⛔ این بخش در دسترس نیست."; markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 بازگشت",callback_data="home")]])
    try: await q.edit_message_text(text,parse_mode=ParseMode.HTML,reply_markup=markup)
    except Exception: pass

async def error_handler(update, context):
    error = context.error
    if error is not None:
        log.error("Update handler error", exc_info=(type(error), error, error.__traceback__))
    else:
        log.error("Update handler error without exception details")

def main():
    if not BOT_TOKEN or ":" not in BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is missing or invalid. Set it in Wispbyte Environment Variables.")
    init_db()
    app=(Application.builder().token(BOT_TOKEN)
         .connect_timeout(20).read_timeout(40).write_timeout(40).pool_timeout(10)
         .post_init(voice_post_init).post_shutdown(voice_post_shutdown).build())
    for names,fn in [
        (["start","menu"],start),(["help","راهنما"],help_cmd),(["vip"],vip_cmd),(["status"],status_cmd),
        (["buy"],buy_cmd),(["search"],music_search),(["health"],health_cmd),(["backup"],backup_cmd),(["orders"],orders_cmd),(["myorders"],myorders_cmd),(["grant"],grant_months),(["grantdays"],grant_days),(["شارژ","فعال‌سازی"],grant_days),
        (["revoke","لغو"],revoke),(["adminadd","افزودن‌مدیر"],adminadd),(["adminremove","حذف‌مدیر"],adminremove),
        (["stats","آمار"],stats),(["setprices"],prices),(["announce","اطلاعیه"],announce),
        (["queue","صف"],queue_cmd),(["skip","بعدی"],skip),(["remove","حذف‌ازصف"],remove),
        (["clear","پاکسازی"],clear),(["stop"],stop_cmd),(["favorite","save","ذخیره"],save_favorite),
        (["favorites","علاقه‌مندی"],favorites),(["profile"],profile),
        (["createplaylist"],create_playlist),(["playlists"],list_playlists),
        (["addtoplaylist"],add_playlist_track),(["playplaylist"],play_playlist),
        (["deleteplaylist"],delete_playlist),(["removefavorite"],remove_favorite),
        (["leaderboard"],group_leaderboard),(["voteskip"],vote_skip),(["grouplimit"],group_limit),
    ]:
        valid_names = [name for name in names if re.fullmatch(r"[a-z0-9_]{1,32}", name)]
        if valid_names:
            app.add_handler(CommandHandler(valid_names,fn))
    app.add_handler(CommandHandler("panel", start))
    app.add_handler(CommandHandler("ping", ping_cmd))
    app.add_handler(CommandHandler("vstart", vstart_cmd))
    app.add_handler(CommandHandler("vstop", vstop_cmd))
    app.add_handler(CommandHandler("vstatus", vstatus_cmd))
    async def persian_router(update, context):
        parts = (update.effective_message.text or "").strip().split()
        if not parts:
            return
        raw = parts[0].replace("ي","ی").replace("ك","ک").replace("\u200c","")
        aliases = {
            "راهنما": help_cmd, "وی‌آی‌پی": vip_cmd, "وضعیت": status_cmd, "اشتراک": vip_cmd, "خرید": buy_cmd, "پنل": start, "منو": start, "پینگ": ping_cmd,
            "شارژ": grant_days, "فعال‌سازی": grant_months, "لغو": revoke,
            "افزودن‌مدیر": adminadd, "حذف‌مدیر": adminremove, "آمار": stats,
            "اطلاعیه": announce, "صف": queue_cmd, "بعدی": skip,
            "حذف‌ازصف": remove, "پاکسازی": clear, "توقف": stop_cmd,
            "ذخیره": save_favorite, "علاقه‌مندی": favorites,
            "ساخت‌پلی‌لیست": create_playlist, "پلی‌لیست‌ها": list_playlists,
            "افزودن‌به‌پلی‌لیست": add_playlist_track, "پخش‌پلی‌لیست": play_playlist,
            "حذف‌پلی‌لیست": delete_playlist, "تغییرنام‌پلی‌لیست": rename_playlist,
            "حذف‌آهنگ‌ازپلی‌لیست": remove_playlist_track, "حذف‌علاقه‌مندی": remove_favorite,
            "پروفایل": profile, "آمارگروه": group_leaderboard, "تنظیم‌قیمت": prices, "رأی‌بعدی": vote_skip, "محدودیت": group_limit,
            "شروع‌ویس": vstart_cmd, "توقف‌ویس": vstop_cmd, "وضعیت‌ویس": vstatus_cmd, "سلامت": health_cmd, "پشتیبان": backup_cmd, "سفارش‌ها": orders_cmd, "سفارش‌های‌من": myorders_cmd, "جستجو": music_search, "جستجوی‌آهنگ": music_search,
        }
        fn = aliases.get(raw)
        if fn:
            from types import SimpleNamespace
            await fn(update, SimpleNamespace(args=parts[1:], bot=context.bot))
    app.add_handler(MessageHandler(filters.Regex(r"^(راهنما|وی‌آی‌پی|وضعیت|اشتراک|خرید|پنل|منو|پینگ|شارژ|فعال‌سازی|لغو|افزودن‌مدیر|حذف‌مدیر|آمار|اطلاعیه|صف|بعدی|حذف‌ازصف|پاکسازی|توقف|تنظیم‌قیمت|ذخیره|علاقه‌مندی|ساخت‌پلی‌لیست|پلی‌لیست‌ها|افزودن‌به‌پلی‌لیست|پخش‌پلی‌لیست|حذف‌پلی‌لیست|تغییرنام‌پلی‌لیست|حذف‌آهنگ‌ازپلی‌لیست|حذف‌علاقه‌مندی|پروفایل|آمارگروه|رأی‌بعدی|محدودیت|شروع‌ویس|توقف‌ویس|وضعیت‌ویس|سلامت|پشتیبان|سفارش‌ها|سفارش‌های‌من|جستجو|جستجوی‌آهنگ)(?:\s+.*)?$"), persian_router))
    app.add_handler(MessageHandler(filters.Regex(r"^(پخش)$") & filters.REPLY,play_file))
    app.add_handler(CallbackQueryHandler(callback))
    app.add_error_handler(error_handler)
    with db() as con:
        check=con.execute("PRAGMA quick_check").fetchone()[0]
        if check != "ok":
            raise RuntimeError(f"SQLite integrity check failed: {check}")
    log.info("Startup checks passed | Python Bot API | database=%s", DB_PATH)
    log.info("Starting token-only MATIN MUSIC VIP Bot API build")
    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        poll_interval=1.0,
        timeout=30,
        bootstrap_retries=3,
        read_timeout=40,
        write_timeout=40,
        connect_timeout=20,
        pool_timeout=10,
        drop_pending_updates=False,
    )

if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        log.info("Shutdown requested by host")
    except Exception:
        log.exception("Fatal startup/runtime error; check BOT_TOKEN, host network and writable SQLite storage")
        raise
