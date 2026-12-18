import logging
import os
import sqlite3
from telegram import (
    Update, ReplyKeyboardMarkup,
    InlineKeyboardMarkup, InlineKeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)

ADMIN_ID = 7064825384
DB = os.environ.get("DB_PATH", "dxbaba_store.db")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)
log = logging.getLogger(__name__)

ADMIN_MENU = ReplyKeyboardMarkup([
    ["📤 ফাইল আপলোড", "📁 সব ফাইল"],
    ["📝 ক্যাপশন এডিট", "🗑 ফাইল ডিলিট"],
    ["📊 পরিসংখ্যান", "📢 ব্রডকাস্ট"],
    ["📣 চ্যানেল ম্যানেজ", "✍️ ওয়েলকাম মেসেজ"],
    ["⚙️ সেটিংস", "❓ অ্যাডমিন সাহায্য"]
], resize_keyboard=True)

def db():
    return sqlite3.connect(DB)

def setup():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS files(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_id TEXT NOT NULL,
            file_type TEXT NOT NULL,
            name TEXT
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS channels(
            channel TEXT PRIMARY KEY,
            link TEXT NOT NULL
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS settings(
            key TEXT PRIMARY KEY,
            value TEXT
        )""")
        c.execute(
            "INSERT OR IGNORE INTO settings VALUES(?,?)",
            ("welcome", "আসসালামু আলাইকুম! আমাদের বটে স্বাগতম।")
        )
        c.execute(
            "INSERT OR IGNORE INTO settings VALUES(?,?)",
            ("welcome_on", "1")
        )
        c.execute(
            "INSERT OR IGNORE INTO settings VALUES(?,?)",
            ("maintenance", "0")
        )

def setting(key):
    with db() as c:
        r = c.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ).fetchone()
    return r[0] if r else ""

def set_setting(key, value):
    with db() as c:
        c.execute(
            "INSERT OR REPLACE INTO settings VALUES(?,?)",
            (key, value)
        )

def channels():
    with db() as c:
        return c.execute(
            "SELECT channel,link FROM channels ORDER BY rowid"
        ).fetchall()

def admin(uid):
    return uid == ADMIN_ID

async def joined(uid, context):
    for channel, link in channels():
        try:
            m = await context.bot.get_chat_member(
                chat_id=channel, user_id=uid
            )
            if m.status not in ("member", "administrator", "creator"):
                return False
        except Exception:
            return False
    return True

async def welcome_and_gate(message, context):
    if setting("welcome_on") == "1":
        await message.reply_text(setting("welcome"))
    else:
        await message.reply_text("স্বাগতম!")

    if channels():
        buttons = []
        for i, (channel, link) in enumerate(channels(), 1):
            buttons.append([
                InlineKeyboardButton(
                    f"📢 চ্যানেল {i}-তে জয়েন করুন", url=link
                )
            ])
        buttons.append([
            InlineKeyboardButton(
                "✅ জয়েন যাচাই করুন", callback_data="verify"
            )
        ])
        await message.reply_text(
            "বট ব্যবহার করার আগে নিচের সব চ্যানেলে জয়েন করুন।",
            reply_markup=InlineKeyboardMarkup(buttons)
        )

async def send_file(chat_id, row, context):
    file_id, file_type, caption = row
    caption = caption or "আপনার ফাইল"

    if file_type == "photo":
        await context.bot.send_photo(
            chat_id, file_id, caption=caption
        )
    elif file_type == "video":
        await context.bot.send_video(
            chat_id, file_id, caption=caption
        )
    elif file_type == "audio":
        await context.bot.send_audio(
            chat_id, file_id, caption=caption
        )
    elif file_type == "animation":
        await context.bot.send_animation(
            chat_id, file_id, caption=caption
        )
    elif file_type == "voice":
        await context.bot.send_voice(chat_id, file_id)
    elif file_type == "video_note":
        await context.bot.send_video_note(chat_id, file_id)
    else:
        await context.bot.send_document(
            chat_id, file_id, caption=caption
        )

async def deliver_pending(chat_id, context):
    fid = context.user_data.pop("pending_file", None)
    if fid is None:
        return

    with db() as c:
        row = c.execute(
            "SELECT file_id,file_type,name FROM files WHERE id=?",
            (fid,)
        ).fetchone()

    if row:
        await send_file(chat_id, row, context)
    else:
        await context.bot.send_message(
            chat_id,
            "দুঃখিত, এই ফাইলটি পাওয়া যাচ্ছে না অথবা ডিলিট করা হয়েছে।"
        )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    with db() as c:
        c.execute(
            "INSERT OR IGNORE INTO users(user_id) VALUES(?)", (uid,)
        )

    # প্রতিবার /start-এ পুরোনো pending link মুছে নতুনটি নেওয়া
    context.user_data.pop("pending_file", None)
    if context.args:
        try:
            context.user_data["pending_file"] = int(context.args[0])
        except ValueError:
            pass

    if admin(uid):
        await update.message.reply_text(
            "স্বাগতম DX BABA অ্যাডমিন প্যানেলে।",
            reply_markup=ADMIN_MENU
        )
        return

    if setting("maintenance") == "1":
        await update.message.reply_text(
            "বট বর্তমানে রক্ষণাবেক্ষণের কাজে বন্ধ আছে। পরে আবার চেষ্টা করুন।"
        )
        return

    # আগে ওয়েলকাম, এরপর চ্যানেল যাচাই
    if setting("welcome_on") == "1":
        await update.message.reply_text(setting("welcome"))
    else:
        await update.message.reply_text("স্বাগতম!")

    if not await joined(uid, context):
        await show_join_buttons(update.message, context)
        return

    await deliver_pending(update.effective_chat.id, context)

async def show_join_buttons(message, context):
    chs = channels()
    if not chs:
        return

    buttons = []
    for i, (channel, link) in enumerate(chs, 1):
        buttons.append([
            InlineKeyboardButton(
                f"📢 চ্যানেল {i}-তে জয়েন করুন", url=link
            )
        ])
    buttons.append([
        InlineKeyboardButton(
            "✅ জয়েন যাচাই করুন", callback_data="verify"
        )
    ])
    await message.reply_text(
        "বট ব্যবহার করতে নিচের সব চ্যানেলে জয়েন করে যাচাই করুন।",
        reply_markup=InlineKeyboardMarkup(buttons)
    )

async def cancel(update, context):
    for key in ("state", "pending_upload"):
        context.user_data.pop(key, None)
    await update.message.reply_text("চলমান কাজ বাতিল করা হয়েছে।")

async def skip(update, context):
    if not admin(update.effective_user.id):
        return
    if context.user_data.get("state") != "upload_caption":
        await update.message.reply_text("এখন স্কিপ করার মতো কোনো কাজ নেই।")
        return
    await finish_upload(update, context, "")

async def channel_menu(message):
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ চ্যানেল যোগ করুন", callback_data="ch_add")],
        [InlineKeyboardButton("📋 চ্যানেল তালিকা", callback_data="ch_list")],
        [InlineKeyboardButton("➖ চ্যানেল বাদ দিন", callback_data="ch_remove")],
        [InlineKeyboardButton("🔙 মূল মেনু", callback_data="home")]
    ])
    await message.reply_text(
        "📣 চ্যানেল ম্যানেজমেন্ট",
        reply_markup=keyboard
    )

async def add_channel(value, context):
    chat = await context.bot.get_chat(value)
    bot_user = await context.bot.get_me()
    member = await context.bot.get_chat_member(chat.id, bot_user.id)

    if member.status not in ("administrator", "creator"):
        raise ValueError("বট চ্যানেলের অ্যাডমিন নয়")

    if chat.username:
        link = "https://t.me/" + chat.username
    else:
        invite = await context.bot.create_chat_invite_link(chat.id)
        link = invite.invite_link

    with db() as c:
        c.execute(
            "INSERT OR REPLACE INTO channels(channel,link) VALUES(?,?)",
            (str(chat.id), link)
        )

async def callbacks(update, context):
    q = update.callback_query
    uid = q.from_user.id
    data = q.data

    if data == "verify":
        if setting("maintenance") == "1" and not admin(uid):
            await q.answer("বট সাময়িকভাবে বন্ধ আছে।", show_alert=True)
            return

        if await joined(uid, context):
            await q.answer("জয়েন যাচাই সফল!", show_alert=True)
            await q.message.reply_text("ধন্যবাদ! যাচাই সম্পন্ন হয়েছে।")
            await deliver_pending(q.message.chat_id, context)
        else:
            await q.answer(
                "সব চ্যানেলে জয়েন করে আবার যাচাই করুন।",
                show_alert=True
            )
        return

    if not admin(uid):
        await q.answer("আপনার অনুমতি নেই।", show_alert=True)
        return

    await q.answer()

    if data == "home":
        await q.message.reply_text("অ্যাডমিন মেনু", reply_markup=ADMIN_MENU)

    elif data == "channel_menu":
        await channel_menu(q.message)

    elif data == "ch_add":
        context.user_data["state"] = "add_channel"
        await q.message.reply_text(
            "চ্যানেলের @username অথবা -100 দিয়ে শুরু হওয়া ID পাঠান।\n"
            "বাতিল: /cancel"
        )

    elif data == "ch_list":
        chs = channels()
        if not chs:
            await q.message.reply_text("কোনো চ্যানেল যোগ করা নেই।")
        else:
            out = "📋 যুক্ত চ্যানেলসমূহ:\n\n"
            for i, (ch, link) in enumerate(chs, 1):
                out += f"{i}. {ch}\n{link}\n\n"
            await q.message.reply_text(
                out,
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton(
                        "🔙 চ্যানেল মেনু", callback_data="channel_menu"
                    )
                ]])
            )

    elif data == "ch_remove":
        chs = channels()
        buttons = [
            [InlineKeyboardButton(
                ch, callback_data="delch:" + ch
            )]
            for ch, link in chs
        ]
        buttons.append([
            InlineKeyboardButton(
                "🔙 চ্যানেল মেনু", callback_data="channel_menu"
            )
        ])
        await q.message.reply_text(
            "যে চ্যানেলটি বাদ দিতে চান সেটি নির্বাচন করুন:",
            reply_markup=InlineKeyboardMarkup(buttons)
        )

    elif data.startswith("delch:"):
        ch = data.split(":", 1)[1]
        with db() as c:
            c.execute("DELETE FROM channels WHERE channel=?", (ch,))
        await q.message.reply_text(
            "চ্যানেল বাদ দেওয়া হয়েছে।",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "🔙 চ্যানেল মেনু", callback_data="channel_menu"
                )
            ]])
        )

    elif data.startswith("del:"):
        fid = int(data.split(":", 1)[1])
        with db() as c:
            cur = c.execute("DELETE FROM files WHERE id=?", (fid,))
        await q.message.reply_text(
            "ফাইল ডিলিট হয়েছে।" if cur.rowcount else "ফাইলটি পাওয়া যায়নি।"
        )

    elif data.startswith("edit:"):
        fid = int(data.split(":", 1)[1])
        with db() as c:
            row = c.execute(
                "SELECT id,name FROM files WHERE id=?", (fid,)
            ).fetchone()
        if not row:
            await q.message.reply_text("ফাইল পাওয়া যায়নি।")
            return
        context.user_data["state"] = "edit_caption"
        context.user_data["edit_file_id"] = fid
        await q.message.reply_text(
            f"ফাইল ID: {fid}\nবর্তমান ক্যাপশন: {row[1] or 'নেই'}\n\n"
            "নতুন ক্যাপশন লিখে পাঠান।"
        )

async def save_media(update, context):
    msg = update.message
    media = None
    kind = None
    name = ""

    if msg.document:
        media, kind = msg.document.file_id, "document"
        name = msg.document.file_name or ""
    elif msg.photo:
        media, kind = msg.photo[-1].file_id, "photo"
    elif msg.video:
        media, kind = msg.video.file_id, "video"
        name = msg.video.file_name or ""
    elif msg.audio:
        media, kind = msg.audio.file_id, "audio"
        name = msg.audio.file_name or ""
    elif msg.animation:
        media, kind = msg.animation.file_id, "animation"
    elif msg.voice:
        media, kind = msg.voice.file_id, "voice"
    elif msg.video_note:
        media, kind = msg.video_note.file_id, "video_note"

    if not media:
        await msg.reply_text("সাপোর্টেড ছবি, ভিডিও, অডিও বা ফাইল পাঠান।")
        return

    context.user_data["pending_upload"] = {
        "file_id": media,
        "file_type": kind,
        "name": name
    }
    context.user_data["state"] = "upload_caption"

    await msg.reply_text(
        "✅ ফাইল পাওয়া গেছে।\n\n"
        "এখন ফাইলের ক্যাপশন/বর্ণনা লিখে পাঠান।\n"
        "ক্যাপশন না দিতে চাইলে /skip লিখুন।\n"
        "বাতিল করতে /cancel লিখুন।"
    )

async def finish_upload(update, context, caption):
    item = context.user_data.pop("pending_upload", None)
    context.user_data.pop("state", None)

    if not item:
        await update.message.reply_text("আপলোডের ফাইল পাওয়া যায়নি। আবার চেষ্টা করুন।")
        return

    name = caption.strip() or item["name"] or "ফাইল"

    with db() as c:
        cur = c.execute(
            "INSERT INTO files(file_id,file_type,name) VALUES(?,?,?)",
            (item["file_id"], item["file_type"], name)
        )
        fid = cur.lastrowid

    bot_name = (await context.bot.get_me()).username
    link = f"https://t.me/{bot_name}?start={fid}"

    await update.message.reply_text(
        "✅ ফাইল সফলভাবে সংরক্ষণ হয়েছে!\n\n"
        f"🆔 ফাইল ID: {fid}\n"
        f"📝 ক্যাপশন: {name}\n\n"
        f"🔗 ব্যক্তিগত ফাইল লিংক:\n{link}",
        reply_markup=ADMIN_MENU
    )

async def text_handler(update, context):
    uid = update.effective_user.id
    msg = update.message.text.strip()
    state = context.user_data.get("state")

    if not admin(uid):
        # ইউজারদের জন্য কোনো ফাইল তালিকা/হেল্প/মেনু নেই
        if setting("maintenance") == "1":
            await update.message.reply_text("বট বর্তমানে সাময়িকভাবে বন্ধ আছে।")
            return
        if not await joined(uid, context):
            await show_join_buttons(update.message, context)
        return

    if state == "add_channel":
        try:
            await add_channel(msg, context)
            context.user_data.pop("state", None)
            await update.message.reply_text("✅ চ্যানেল যোগ হয়েছে।", reply_markup=ADMIN_MENU)
        except Exception as e:
            log.warning("Channel add error: %s", e)
            await update.message.reply_text(
                "চ্যানেল যোগ করা যায়নি। বটকে চ্যানেলের অ্যাডমিন করুন এবং সঠিক "
                "@username বা ID দিন।"
            )
        return

    if state == "upload_caption":
        await finish_upload(update, context, msg)
        return

    if state == "edit_caption":
        fid = context.user_data.pop("edit_file_id", None)
        context.user_data.pop("state", None)
        with db() as c:
            cur = c.execute(
                "UPDATE files SET name=? WHERE id=?", (msg, fid)
            )
        await update.message.reply_text(
            "✅ ক্যাপশন পরিবর্তন হয়েছে।" if cur.rowcount else "ফাইল পাওয়া যায়নি।",
            reply_markup=ADMIN_MENU
        )
        return

    if state == "welcome":
        set_setting("welcome", msg)
        context.user_data.pop("state", None)
        await update.message.reply_text("✅ ওয়েলকাম মেসেজ পরিবর্তন হয়েছে।", reply_markup=ADMIN_MENU)
        return

    if state == "broadcast":
        context.user_data.pop("state", None)
        with db() as c:
            users = c.execute("SELECT user_id FROM users").fetchall()
        sent = 0
        for (user_id,) in users:
            try:
                await context.bot.send_message(user_id, msg)
                sent += 1
            except Exception:
                pass
        await update.message.reply_text(
            f"ব্রডকাস্ট শেষ। সফলভাবে পাঠানো হয়েছে: {sent}",
            reply_markup=ADMIN_MENU
        )
        return

    if msg == "📤 ফাইল আপলোড":
        context.user_data["state"] = "upload"
        await update.message.reply_text(
            "এখন ছবি, ভিডিও, অডিও বা যেকোনো সাপোর্টেড ফাইল পাঠান।\n"
            "বাতিল: /cancel"
        )

    elif msg == "📁 সব ফাইল":
        with db() as c:
            rows = c.execute(
                "SELECT id,name,file_type FROM files ORDER BY id DESC LIMIT 50"
            ).fetchall()
        if not rows:
            await update.message.reply_text("এখনো কোনো ফাইল আপলোড করা হয়নি।")
            return
        out = "📁 সর্বশেষ ৫০টি ফাইল:\n\n"
        for fid, name, kind in rows:
            out += f"ID: {fid} | {kind}\n{name or 'নাম নেই'}\n\n"
        await update.message.reply_text(out)

    elif msg == "📝 ক্যাপশন এডিট":
        with db() as c:
            rows = c.execute(
                "SELECT id,name FROM files ORDER BY id DESC LIMIT 50"
            ).fetchall()
        if not rows:
            await update.message.reply_text("এডিট করার মতো ফাইল নেই।")
            return
        buttons = [
            [InlineKeyboardButton(
                f"✏️ ID {fid}: {(name or 'নাম নেই')[:35]}",
                callback_data=f"edit:{fid}"
            )]
            for fid, name in rows
        ]
        await update.message.reply_text(
            "যে ফাইলের ক্যাপশন পরিবর্তন করবেন সেটি নির্বাচন করুন:",
            reply_markup=InlineKeyboardMarkup(buttons)
        )

    elif msg == "🗑 ফাইল ডিলিট":
        with db() as c:
            rows = c.execute(
                "SELECT id,name FROM files ORDER BY id DESC LIMIT 50"
            ).fetchall()
        if not rows:
            await update.message.reply_text("ডিলিট করার মতো ফাইল নেই।")
            return
        buttons = [
            [InlineKeyboardButton(
                f"🗑 ID {fid}: {(name or 'নাম নেই')[:35]}",
                callback_data=f"del:{fid}"
            )]
            for fid, name in rows
        ]
        await update.message.reply_text(
            "ডিলিট করার ফাইল নির্বাচন করুন:",
            reply_markup=InlineKeyboardMarkup(buttons)
        )

    elif msg == "📊 পরিসংখ্যান":
        with db() as c:
            nf = c.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            nu = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            nc = c.execute("SELECT COUNT(*) FROM channels").fetchone()[0]
        await update.message.reply_text(
            f"📊 বট পরিসংখ্যান\n\n"
            f"👥 মোট ইউজার: {nu}\n"
            f"📁 মোট ফাইল: {nf}\n"
            f"📣 যুক্ত চ্যানেল: {nc}\n"
            f"🛠 মেইনটেন্যান্স: {'চালু' if setting('maintenance') == '1' else 'বন্ধ'}"
        )

    elif msg == "📢 ব্রডকাস্ট":
        context.user_data["state"] = "broadcast"
        await update.message.reply_text(
            "সব ইউজারকে পাঠানোর মেসেজ লিখুন অথবা ছবি/ভিডিও পাঠান।\n"
            "বাতিল: /cancel"
        )

    elif msg == "📣 চ্যানেল ম্যানেজ":
        await channel_menu(update.message)

    elif msg == "✍️ ওয়েলকাম মেসেজ":
        context.user_data["state"] = "welcome"
        await update.message.reply_text("নতুন ওয়েলকাম মেসেজ লিখে পাঠান।")

    elif msg == "⚙️ সেটিংস":
        new_value = "0" if setting("welcome_on") == "1" else "1"
        set_setting("welcome_on", new_value)
        await update.message.reply_text(
            "ওয়েলকাম মেসেজ " + ("চালু" if new_value == "1" else "বন্ধ") + " করা হয়েছে।"
        )

    elif msg == "❓ অ্যাডমিন সাহায্য":
        await update.message.reply_text(
            "অ্যাডমিন কমান্ড:\n"
            "/start — অ্যাডমিন প্যানেল\n"
            "/cancel — চলমান কাজ বাতিল\n"
            "/skip — আপলোডের ক্যাপশন বাদ\n\n"
            "ফাইল আপলোডের পর ক্যাপশন লিখে পাঠাবেন।"
        )

async def media_handler(update, context):
    uid = update.effective_user.id
    if not admin(uid):
        return

    if context.user_data.get("state") == "broadcast":
        context.user_data.pop("state", None)
        with db() as c:
            users = c.execute("SELECT user_id FROM users").fetchall()
        sent = 0
        for (user_id,) in users:
            try:
                await context.bot.copy_message(
                    chat_id=user_id,
                    from_chat_id=update.effective_chat.id,
                    message_id=update.message.message_id
                )
                sent += 1
            except Exception:
                pass
        await update.message.reply_text(
            f"মিডিয়া ব্রডকাস্ট শেষ। সফলভাবে পাঠানো হয়েছে: {sent}",
            reply_markup=ADMIN_MENU
        )
        return

    if context.user_data.get("state") == "upload":
        await save_media(update, context)

async def error_handler(update, context):
    log.error("Bot error: %s", context.error)

def main():
    token = os.environ.get("BOT_TOKEN", "").strip()
    if not token:
        token = input("Bot Token দিন: ").strip()
    if not token or ":" not in token:
        print("ভুল Bot Token।")
        return

    setup()
    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CommandHandler("skip", skip))
    app.add_handler(CallbackQueryHandler(callbacks))
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND, text_handler
    ))

    media_filter = (
        filters.PHOTO | filters.VIDEO | filters.Document.ALL |
        filters.AUDIO | filters.ANIMATION | filters.VOICE |
        filters.VIDEO_NOTE
    )
    app.add_handler(MessageHandler(media_filter, media_handler))
    app.add_error_handler(error_handler)

    log.info("DX BABA FILE STORE BOT started.")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
