import os
import json
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters
)

# ================= تنظیمات =================

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID"))
CHANNEL_USERNAME = os.getenv("CHANNEL_USERNAME")
CHANNEL_ID = os.getenv("CHANNEL_ID")

# بررسی متغیرها
if not all([BOT_TOKEN, ADMIN_ID, CHANNEL_USERNAME, CHANNEL_ID]):
    raise ValueError("❌ متغیرهای محیطی تنظیم نشدن!")

# تنظیمات لاگ
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# مسیر فایل‌های ذخیره
DATA_FILE = "data/files.json"
USERS_FILE = "data/users.json"

# ساخت پوشه data
os.makedirs("data", exist_ok=True)


# ================= توابع کمکی =================

def load_data():
    """بارگذاری اطلاعات فایل‌ها"""
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"files": {}, "next_id": 1}


def save_data(data):
    """ذخیره اطلاعات فایل‌ها"""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_users():
    """بارگذاری لیست کاربران تایید شده"""
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_users(users):
    """ذخیره لیست کاربران"""
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, ensure_ascii=False, indent=2)


async def check_subscription(user_id, context):
    """بررسی عضویت کاربر در کانال"""
    try:
        member = await context.bot.get_chat_member(CHANNEL_ID, user_id)
        return member.status in ["member", "administrator", "creator"]
    except Exception as e:
        logger.error(f"Error checking subscription: {e}")
        return False


async def send_file_to_user(user_id, file_id, context):
    """ارسال فایل به کاربر"""
    data = load_data()
    file_info = data["files"].get(file_id)

    if not file_info:
        await context.bot.send_message(user_id, "❌ فایل پیدا نشد.")
        return

    try:
        if file_info["type"] == "document":
            await context.bot.send_document(
                chat_id=user_id,
                document=file_info["file_id"],
                caption=f"📁 {file_info['name']}"
            )
        elif file_info["type"] == "photo":
            await context.bot.send_photo(
                chat_id=user_id,
                photo=file_info["file_id"],
                caption=f"🖼 {file_info['name']}"
            )
        elif file_info["type"] == "video":
            await context.bot.send_video(
                chat_id=user_id,
                video=file_info["file_id"],
                caption=f"🎥 {file_info['name']}"
            )
        elif file_info["type"] == "audio":
            await context.bot.send_audio(
                chat_id=user_id,
                audio=file_info["file_id"],
                caption=f"🎵 {file_info['name']}"
            )

        await context.bot.send_message(
            user_id,
            f"✅ فایل «{file_info['name']}» برات ارسال شد!"
        )
    except Exception as e:
        logger.error(f"Error sending file: {e}")
        await context.bot.send_message(user_id, "❌ خطا در ارسال فایل.")


# ================= دستورات کاربر =================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """دستور /start با پشتیبانی از deep link"""
    user = update.effective_user
    args = context.args

    users = load_users()
    user_str = str(user.id)

    # آیا کاربر قبلاً تایید شده؟
    is_verified = users.get(user_str, {}).get("verified", False)

    # چک کردن deep link (مثلاً ?start=file_1)
    file_arg = None
    if args and args[0].startswith("file_"):
        file_arg = args[0]

    # اگه قبلاً تایید شده، مستقیم فایل رو بفرست
    if is_verified:
        if file_arg:
            file_id = file_arg.replace("file_", "")
            await send_file_to_user(user.id, file_id, context)
        else:
            await update.message.reply_text(
                f"👋 سلام {user.first_name}!\n"
                f"به ربات فایل‌های گرافیکی خوش اومدی.\n\n"
                f"برای دریافت فایل، روی لینک‌های کانال کلیک کن."
            )
        return

    # چک کردن عضویت فعلی
    is_member = await check_subscription(user.id, context)

    if is_member:
        # عضو هست، ذخیره کن
        users[user_str] = {
            "verified": True,
            "username": user.username,
            "name": user.first_name
        }
        save_users(users)

        if file_arg:
            file_id = file_arg.replace("file_", "")
            await send_file_to_user(user.id, file_id, context)
        else:
            await update.message.reply_text("✅ عضویت شما تایید شد!")
        return

    # عضو نیست، عضویت اجباری
    context.user_data["pending_file"] = file_arg

    await update.message.reply_text(
        f"⚠️ برای دریافت فایل، ابتدا باید در کانال ما عضو بشی:\n\n"
        f"📢 {CHANNEL_USERNAME}\n\n"
        f"بعد از عضویت، روی دکمه زیر بزن:",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton(
                "🔗 عضویت در کانال",
                url=f"https://t.me/{CHANNEL_USERNAME.replace('@', '')}"
            )],
            [InlineKeyboardButton("✅ عضو شدم", callback_data="check_sub")]
        ])
    )


async def handle_check_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """وقتی کاربر دکمه «عضو شدم» رو می‌زنه"""
    query = update.callback_query
    await query.answer()

    is_member = await check_subscription(query.from_user.id, context)

    if is_member:
        # ذخیره وضعیت
        users = load_users()
        users[str(query.from_user.id)] = {
            "verified": True,
            "username": query.from_user.username,
            "name": query.from_user.first_name
        }
        save_users(users)

        pending_file = context.user_data.get("pending_file")

        if pending_file:
            file_id = pending_file.replace("file_", "")
            await send_file_to_user(query.from_user.id, file_id, context)
            await query.edit_message_text("✅ عضویت تایید شد! فایل در حال ارسال...")
        else:
            await query.edit_message_text("✅ عضویت شما تایید شد!")
    else:
        await query.edit_message_text(
            "❌ هنوز عضو کانال نشدی!\nلطفاً اول عضو شو:",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(
                    "🔗 عضویت در کانال",
                    url=f"https://t.me/{CHANNEL_USERNAME.replace('@', '')}"
                )],
                [InlineKeyboardButton("✅ عضو شدم", callback_data="check_sub")]
            ])
        )


# ================= پنل ادمین =================

async def admin_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """دستور /admin - فقط برای ادمین"""
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔️ دسترسی غیرمجاز!")
        return

    await update.message.reply_text(
        "🔐 **پنل مدیریت**\n\n"
        "فایل رو بفرست تا لینک دانلود برات تولید بشه.\n"
        "برای لغو: /cancel",
        parse_mode="Markdown"
    )
    context.user_data["admin_mode"] = True
    context.user_data["waiting_file"] = True


async def handle_admin_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """دریافت فایل از ادمین"""
    if update.effective_user.id != ADMIN_ID:
        return

    if not context.user_data.get("waiting_file"):
        return

    message = update.message

    # تشخیص نوع فایل
    file_info = None
    if message.document:
        file_info = {
            "type": "document",
            "file_id": message.document.file_id,
            "original_name": message.document.file_name
        }
    elif message.photo:
        file_info = {
            "type": "photo",
            "file_id": message.photo[-1].file_id,
            "original_name": "photo"
        }
    elif message.video:
        file_info = {
            "type": "video",
            "file_id": message.video.file_id,
            "original_name": "video"
        }
    elif message.audio:
        file_info = {
            "type": "audio",
            "file_id": message.audio.file_id,
            "original_name": message.audio.file_name or "audio"
        }

    if file_info:
        context.user_data["pending_file_info"] = file_info
        context.user_data["waiting_file"] = False
        context.user_data["waiting_name"] = True

        await message.reply_text(
            "✅ فایل دریافت شد.\n"
            "حالا **نام نمایشی** فایل رو بنویس:\n"
            "(مثلاً: گرادینت آبی)",
            parse_mode="Markdown"
        )
    else:
        await message.reply_text("❌ فقط فایل (document/photo/video/audio) قابل قبوله.")


async def handle_admin_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """دریافت نام فایل از ادمین"""
    if update.effective_user.id != ADMIN_ID:
        return

    if not context.user_data.get("waiting_name"):
        return

    file_name = update.message.text
    pending_file = context.user_data.get("pending_file_info")

    if not pending_file:
        return

    # ذخیره فایل
    data = load_data()
    file_id = str(data["next_id"])

    data["files"][file_id] = {
        "id": file_id,
        "name": file_name,
        "type": pending_file["type"],
        "file_id": pending_file["file_id"]
    }
    data["next_id"] += 1
    save_data(data)

    # تولید لینک deep link
    bot_info = await context.bot.get_me()
    bot_username = bot_info.username
    download_link = f"https://t.me/{bot_username}?start=file_{file_id}"

    await update.message.reply_text(
        f"✅ فایل ذخیره شد!\n\n"
        f"📝 نام: {file_name}\n"
        f"🔢 شناسه: #{file_id}\n\n"
        f"🔗 **لینک دانلود برای کانال:**\n`{download_link}`\n\n"
        f"این لینک رو توی پست کانال روی کلمه «دانلود» لینک کن.",
        parse_mode="Markdown"
    )

    # پاک کردن وضعیت
    context.user_data.pop("pending_file_info", None)
    context.user_data.pop("waiting_name", None)
    context.user_data.pop("waiting_file", None)
    context.user_data.pop("admin_mode", None)


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """لغو عملیات جاری"""
    context.user_data.clear()
    await update.message.reply_text("❌ عملیات لغو شد.")


# ================= اجرای ربات =================

def main():
    """اجرای اصلی ربات"""
    app = Application.builder().token(BOT_TOKEN).build()

    # دستورات
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_start))
    app.add_handler(CommandHandler("cancel", cancel))

    # دکمه عضو شدم
    app.add_handler(CallbackQueryHandler(handle_check_sub, pattern="^check_sub$"))

    # پیام‌های متنی (برای نام فایل)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_admin_name))

    # فایل‌های ارسالی
    app.add_handler(MessageHandler(
        (filters.Document.ALL | filters.PHOTO | filters.VIDEO | filters.AUDIO) & ~filters.COMMAND,
        handle_admin_file
    ))

    logger.info("🤖 ربات در حال اجراست...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
