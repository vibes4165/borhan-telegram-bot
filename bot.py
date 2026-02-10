
import os
import yt_dlp
from datetime import date
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, ContextTypes, CommandHandler,
    MessageHandler, filters
)

# ---------- Load config ----------
config = {}
with open("config.txt", "r", encoding="utf-8") as f:
    for line in f:
        if "=" in line:
            k, v = line.strip().split("=", 1)
            config[k.strip()] = v.strip()

BOT_TOKEN = config["BOT_TOKEN"]
ADMIN_ID = int(config["ADMIN_ID"])
FORCE_CHANNEL_1 = config["FORCE_CHANNEL_1"]
FORCE_CHANNEL_2 = config["FORCE_CHANNEL_2"]
WELCOME_MESSAGE = config["WELCOME_MESSAGE"]
DAILY_LIMIT = int(config["DAILY_LIMIT"])
BOT_NAME = config.get("BOT_NAME", "Video Downloader Bot")

USERS_FILE = "users.db"

# ---------- Helpers ----------
def load_users():
    data = {}
    if not os.path.exists(USERS_FILE):
        return data
    with open(USERS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            uid, cnt, day, bonus, ref_by = line.strip().split("|")
            data[int(uid)] = {
                "count": int(cnt),
                "day": day,
                "bonus": int(bonus),
                "ref_by": int(ref_by)
            }
    return data

def save_users(data):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        for uid, info in data.items():
            f.write(f"{uid}|{info['count']}|{info['day']}|{info['bonus']}|{info['ref_by']}\n")

async def is_member(bot, user_id, channel):
    try:
        member = await bot.get_chat_member(channel, user_id)
        return member.status in ("member", "administrator", "creator")
    except:
        return False

def today_str():
    return str(date.today())

def limits_for(user):
    return DAILY_LIMIT + user.get("bonus", 0)

# ---------- Commands ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    users = load_users()
    uid = update.effective_user.id

    # referral handling
    referrer = 0
    if context.args:
        try:
            referrer = int(context.args[0])
        except:
            referrer = 0

    if uid not in users:
        users[uid] = {"count": 0, "day": today_str(), "bonus": 0, "ref_by": 0}
        if referrer and referrer != uid and referrer in users:
            users[uid]["ref_by"] = referrer
        save_users(users)

    # force join check
    ok1 = await is_member(context.bot, uid, FORCE_CHANNEL_1)
    ok2 = await is_member(context.bot, uid, FORCE_CHANNEL_2)

    if not (ok1 and ok2):
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("📢 Join Channel 1", url=f"https://t.me/{FORCE_CHANNEL_1.lstrip('@')}")],
            [InlineKeyboardButton("📢 Join Channel 2", url=f"https://t.me/{FORCE_CHANNEL_2.lstrip('@')}")],
        ])
        await update.message.reply_text(
            "⚠️ Bot ব্যবহার করতে হলে নিচের ২টা channel join করতে হবে 👇",
            reply_markup=kb
        )
        return

    await update.message.reply_text(WELCOME_MESSAGE)

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"🤖 {BOT_NAME}\n\n"
        "🔗 যেকোনো social media ভিডিও link পাঠাও\n"
        "📥 আমি ডাউনলোড করে দেব\n\n"
        "🎁 Refer করে extra limit নাও:\n"
        "Use /refer\n\n"
        "📊 নিজের স্ট্যাটাস দেখতে /stats"
    )

async def refer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    link = f"https://t.me/{context.bot.username}?start={uid}"
    await update.message.reply_text(
        "🎁 Refer System\n\n"
        "এই link বন্ধুদের পাঠাও 👇\n"
        f"{link}\n\n"
        "বন্ধু bot start করবে + ২টা channel join করলে\n"
        "👉 তুমি পাবে +10 daily limit 🔥"
    )

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    users = load_users()
    uid = update.effective_user.id
    if uid not in users:
        return
    user = users[uid]
    if user["day"] != today_str():
        user["count"] = 0
        user["day"] = today_str()
        save_users(users)
    await update.message.reply_text(
        f"📊 Your Stats\n\n"
        f"Today used: {user['count']}\n"
        f"Daily limit: {limits_for(user)}\n"
        f"Bonus limit: {user['bonus']}"
    )

async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    users = load_users()
    await update.message.reply_text(f"👑 Admin Panel\n\nTotal users: {len(users)}")

# ---------- Download ----------
async def download(update: Update, context: ContextTypes.DEFAULT_TYPE):
    users = load_users()
    uid = update.effective_user.id

    # force join
    ok1 = await is_member(context.bot, uid, FORCE_CHANNEL_1)
    ok2 = await is_member(context.bot, uid, FORCE_CHANNEL_2)
    if not (ok1 and ok2):
        await update.message.reply_text("❌ আগে ২টা channel join করো, তারপর আবার try করো")
        return

    if uid not in users:
        users[uid] = {"count": 0, "day": today_str(), "bonus": 0, "ref_by": 0}

    user = users[uid]
    if user["day"] != today_str():
        user["count"] = 0
        user["day"] = today_str()

    if user["count"] >= limits_for(user):
        await update.message.reply_text("⛔ আজকের limit শেষ 😔\n🎁 /refer করে limit বাড়াও")
        save_users(users)
        return

    url = update.message.text.strip()
    await update.message.reply_text("⏳ Download হচ্ছে...")

    ydl_opts = {
        "outtmpl": "video.%(ext)s",
        "format": "mp4",
        "quiet": True,
        "noplaylist": True
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        sent = False
        for f in os.listdir():
            if f.startswith("video."):
                await update.message.reply_video(open(f, "rb"))
                os.remove(f)
                sent = True
                break

        if sent:
            user["count"] += 1

            # referral reward
            if user["ref_by"] and user["ref_by"] in users:
                ref = users[user["ref_by"]]
                if ref.get("bonus", 0) == 0:
                    ref["bonus"] += 10
                    users[user["ref_by"]] = ref

            users[uid] = user
            save_users(users)
        else:
            await update.message.reply_text("❌ File send করা যায়নি")

    except:
        await update.message.reply_text("❌ Download failed")

# ---------- App ----------
app = ApplicationBuilder().token(BOT_TOKEN).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("help", help_cmd))
app.add_handler(CommandHandler("refer", refer))
app.add_handler(CommandHandler("stats", stats))
app.add_handler(CommandHandler("admin", admin))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, download))

app.run_polling()
