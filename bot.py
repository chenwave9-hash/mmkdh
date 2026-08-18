import os
import random
import sqlite3
import logging

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    CopyTextButton,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = "8934225318:AAEn30a2AGEznubZg9q7PRBh-TkFWH2kpCQ"
ADMIN_IDS = {8823946174}

DB_FILE = "numbers.db"
NUMBERS_PER_PAGE = 5
OTP_GROUP_URL = "https://t.me/ISI_LINK_GROUP"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)


def get_db():
    return sqlite3.connect(DB_FILE)


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS countries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            flag TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)

    cur.execute("""
        INSERT OR IGNORE INTO settings (key, value) VALUES ('otp_group_url', ?)
    """, (OTP_GROUP_URL,))

    cur.execute("""
        CREATE TABLE IF NOT EXISTS numbers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            country_id INTEGER NOT NULL,
            number TEXT NOT NULL,
            UNIQUE(country_id, number),
            FOREIGN KEY(country_id) REFERENCES countries(id) ON DELETE CASCADE
        )
    """)

    conn.commit()
    conn.close()


def load_settings():
    global OTP_GROUP_URL
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = 'otp_group_url'")
    row = cur.fetchone()
    conn.close()
    if row and row[0]:
        OTP_GROUP_URL = row[0]


def save_group_url(url):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO settings (key, value) VALUES ('otp_group_url', ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
    """, (url,))
    conn.commit()
    conn.close()


def get_countries():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, name, flag FROM countries ORDER BY name ASC")
    rows = cur.fetchall()
    conn.close()
    return rows


def get_country(country_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, name, flag FROM countries WHERE id = ?",
        (country_id,)
    )
    row = cur.fetchone()
    conn.close()
    return row


def add_country(name, flag):
    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute(
            "INSERT INTO countries (name, flag) VALUES (?, ?)",
            (name, flag)
        )
        country_id = cur.lastrowid
        conn.commit()
    except sqlite3.IntegrityError:
        country_id = None

    conn.close()
    return country_id


def delete_country(country_id):
    conn = get_db()
    cur = conn.cursor()

    cur.execute(
        "DELETE FROM numbers WHERE country_id = ?",
        (country_id,)
    )
    cur.execute(
        "DELETE FROM countries WHERE id = ?",
        (country_id,)
    )

    conn.commit()
    conn.close()


def get_numbers(country_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT number FROM numbers WHERE country_id = ?",
        (country_id,)
    )
    rows = [row[0] for row in cur.fetchall()]
    conn.close()
    return rows


def add_numbers(country_id, numbers):
    conn = get_db()
    cur = conn.cursor()
    added = 0

    for number in numbers:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO numbers (country_id, number)
                VALUES (?, ?)
            """, (country_id, number))

            if cur.rowcount > 0:
                added += 1
        except sqlite3.Error:
            pass

    conn.commit()
    conn.close()
    return added


def delete_numbers_for_country(country_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM numbers WHERE country_id = ?", (country_id,))
    deleted = cur.rowcount
    conn.commit()
    conn.close()
    return deleted


def is_admin(user_id):
    return user_id in ADMIN_IDS


def clean_number(number):
    number = number.strip()

    if not number:
        return None

    number = number.replace(" ", "")
    number = number.replace("-", "")
    number = number.replace("(", "")
    number = number.replace(")", "")

    if not number.startswith("+"):
        return None

    if not number[1:].isdigit():
        return None

    return number


def get_random_numbers(country_id, previous=None):
    all_numbers = get_numbers(country_id)

    if not all_numbers:
        return []

    previous = previous or []
    wanted = min(NUMBERS_PER_PAGE, len(all_numbers))

    available = [
        number for number in all_numbers
        if number not in previous
    ]

    if len(available) >= wanted:
        pool = available
    else:
        pool = all_numbers

    return random.sample(pool, wanted)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [[
        InlineKeyboardButton(
            "📱 WhatsApp",
            callback_data="menu_whatsapp"
        )
    ]]

    await update.message.reply_text(
        "👋 <b>Selamat Datang</b>\n\n"
        "Pilih layanan yang tersedia:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def show_countries(update, context):
    query = update.callback_query
    await query.answer()

    countries = get_countries()

    if not countries:
        await query.edit_message_text(
            "❌ Belum ada negara yang tersedia."
        )
        return

    keyboard = []

    for country_id, name, flag in countries:
        keyboard.append([
            InlineKeyboardButton(
                f"{flag} {name}",
                callback_data=f"country:{country_id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "🔙 Kembali",
            callback_data="back_start"
        )
    ])

    await query.edit_message_text(
        "🌍 <b>Pilih Negara</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def show_numbers(update, context, country_id):
    query = update.callback_query

    country = get_country(country_id)

    if not country:
        await query.answer(
            "❌ Negara tidak ditemukan.",
            show_alert=True
        )
        return

    _, country_name, flag = country

    previous = context.user_data.get(
        f"numbers_{country_id}",
        []
    )

    numbers = get_random_numbers(
        country_id,
        previous
    )

    if not numbers:
        await query.edit_message_text(
            f"{flag} <b>{country_name}</b>\n\n"
            "❌ Belum ada nomor tersedia.",
            parse_mode="HTML"
        )
        return

    context.user_data[f"numbers_{country_id}"] = numbers

    text = (
        f"{flag} <b>{country_name}</b>\n\n"
        "📱 <i>Nomor tersedia:</i>\n\n"
    )

    keyboard = []

    for number in numbers:
        keyboard.append([
            InlineKeyboardButton(
                f"📋 {number}",
                copy_text=CopyTextButton(text=number)
            )
        ])

    all_numbers = "\n".join(numbers)

    keyboard.append([
        InlineKeyboardButton(
            "📋 Copy All",
            copy_text=CopyTextButton(text=all_numbers)
        )
    ])

    keyboard.append([
        InlineKeyboardButton(
            "🔄 Ganti Nomor",
            callback_data=f"refresh:{country_id}"
        ),
        InlineKeyboardButton(
            "🌍 Ganti Negara",
            callback_data="menu_whatsapp"
        )
    ])

    keyboard.append([
        InlineKeyboardButton(
            "🟢 OTP Group ↗",
            url=OTP_GROUP_URL
        )
    ])

    keyboard.append([
        InlineKeyboardButton(
            "🔙 Menu Utama",
            callback_data="back_start"
        )
    ])

    await query.edit_message_text(
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def user_callbacks(update, context):
    query = update.callback_query
    data = query.data

    if data == "menu_whatsapp":
        await show_countries(update, context)
        return

    if data == "back_start":
        await query.answer()

        keyboard = [[
            InlineKeyboardButton(
                "📱 WhatsApp",
                callback_data="menu_whatsapp"
            )
        ]]

        await query.edit_message_text(
            "👋 <b>Menu Utama</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    if data.startswith("country:"):
        await query.answer()

        country_id = int(data.split(":", 1)[1])

        await show_numbers(
            update,
            context,
            country_id
        )
        return

    if data.startswith("refresh:"):
        await query.answer("🔄 Mengacak nomor...")

        country_id = int(data.split(":", 1)[1])

        await show_numbers(
            update,
            context,
            country_id
        )
        return


async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Kamu bukan admin.")
        return

    keyboard = [
        [InlineKeyboardButton(
            "➕ Tambah Negara",
            callback_data="admin_add_country"
        )],
        [InlineKeyboardButton(
            "📂 Upload Nomor",
            callback_data="admin_upload"
        )],
        [InlineKeyboardButton(
            "📊 Statistik",
            callback_data="admin_stats"
        )],
        [InlineKeyboardButton(
            "🧹 Hapus Semua Nomor",
            callback_data="admin_clear_numbers"
        )],
        [InlineKeyboardButton(
            "🔗 Atur Link Group",
            callback_data="admin_group_link"
        )],
        [InlineKeyboardButton(
            "🗑 Hapus Negara",
            callback_data="admin_delete_country"
        )],
    ]

    await update.message.reply_text(
        "⚙️ <b>ADMIN PANEL</b>\n\n"
        "Kelola negara dan nomor dari menu berikut:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def admin_callbacks(update, context):
    query = update.callback_query

    if not is_admin(query.from_user.id):
        await query.answer(
            "❌ Tidak memiliki akses.",
            show_alert=True
        )
        return

    data = query.data

    if data == "admin_add_country":
        context.user_data["admin_action"] = "add_country"
        await query.answer()

        await query.message.reply_text(
            "➕ <b>Tambah Negara</b>\n\n"
            "Kirim dengan format:\n"
            "<code>🇲🇱|Mali</code>",
            parse_mode="HTML"
        )
        return

    if data == "admin_upload":
        countries = get_countries()

        if not countries:
            await query.answer(
                "❌ Tambahkan negara terlebih dahulu.",
                show_alert=True
            )
            return

        keyboard = []

        for country_id, name, flag in countries:
            keyboard.append([
                InlineKeyboardButton(
                    f"{flag} {name}",
                    callback_data=f"upload_country:{country_id}"
                )
            ])

        await query.answer()

        await query.message.reply_text(
            "📂 <b>Pilih negara:</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    if data.startswith("upload_country:"):
        country_id = int(data.split(":", 1)[1])

        context.user_data["upload_country"] = country_id
        context.user_data["admin_action"] = "upload_file"

        country = get_country(country_id)

        await query.answer()

        await query.message.reply_text(
            f"📂 Negara: {country[2]} {country[1]}\n\n"
            "Sekarang kirim file <code>.txt</code>.\n\n"
            "Format satu nomor per baris.",
            parse_mode="HTML"
        )
        return

    if data == "admin_clear_numbers":
        countries = get_countries()
        if not countries:
            await query.answer("Tidak ada negara.", show_alert=True)
            return
        keyboard = []
        for country_id, name, flag in countries:
            keyboard.append([InlineKeyboardButton(
                f"🧹 {flag} {name}",
                callback_data=f"clear_numbers:{country_id}"
            )])
        await query.answer()
        await query.message.reply_text(
            "🧹 <b>Pilih negara untuk menghapus SEMUA nomor:</b>\n\n"
            "⚠️ Tindakan ini hanya menghapus daftar nomor katalog negara tersebut.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    if data.startswith("clear_numbers:"):
        country_id = int(data.split(":", 1)[1])
        country = get_country(country_id)
        if not country:
            await query.answer("Negara tidak ditemukan.", show_alert=True)
            return
        deleted = delete_numbers_for_country(country_id)
        await query.answer(f"✅ {deleted} nomor dihapus.", show_alert=True)
        await query.message.reply_text(
            f"🧹 <b>Daftar nomor dibersihkan</b>\n\n"
            f"🌍 {country[2]} {country[1]}\n"
            f"🗑 Terhapus: {deleted:,}",
            parse_mode="HTML"
        )
        return

    if data == "admin_group_link":
        context.user_data["admin_action"] = "set_group_link"
        await query.answer()
        await query.message.reply_text(
            "🔗 <b>Atur Link Group</b>\n\n"
            "Kirim link Telegram secara manual, contoh:\n"
            "<code>https://t.me/namagroup</code>",
            parse_mode="HTML"
        )
        return

    if data == "admin_stats":
        await query.answer()

        countries = get_countries()
        text = "📊 <b>STATISTIK NOMOR</b>\n\n"

        if not countries:
            text += "❌ Belum ada negara."
        else:
            total = 0

            for country_id, name, flag in countries:
                count = len(get_numbers(country_id))
                total += count

                text += (
                    f"{flag} <b>{name}</b> — "
                    f"{count:,} nomor\n"
                )

            text += f"\n📦 <b>Total:</b> {total:,}"

        await query.message.reply_text(
            text,
            parse_mode="HTML"
        )
        return

    if data == "admin_delete_country":
        countries = get_countries()

        if not countries:
            await query.answer(
                "Tidak ada negara.",
                show_alert=True
            )
            return

        keyboard = []

        for country_id, name, flag in countries:
            keyboard.append([
                InlineKeyboardButton(
                    f"🗑 {flag} {name}",
                    callback_data=f"delete_country:{country_id}"
                )
            ])

        await query.answer()

        await query.message.reply_text(
            "🗑 <b>Pilih negara:</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    if data.startswith("delete_country:"):
        country_id = int(data.split(":", 1)[1])
        country = get_country(country_id)

        if not country:
            await query.answer(
                "Negara tidak ditemukan.",
                show_alert=True
            )
            return

        delete_country(country_id)

        await query.answer(
            "✅ Negara dihapus.",
            show_alert=True
        )

        await query.message.reply_text(
            f"🗑️ {country[2]} {country[1]} berhasil dihapus."
        )


async def admin_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    action = context.user_data.get("admin_action")

    if action == "set_group_link":
        global OTP_GROUP_URL
        url = update.message.text.strip()
        if not (url.startswith("https://t.me/") or url.startswith("http://t.me/") or url.startswith("https://telegram.me/") or url.startswith("http://telegram.me/")):
            await update.message.reply_text(
                "❌ Link tidak valid. Gunakan link Telegram seperti:\n"
                "<code>https://t.me/namagroup</code>",
                parse_mode="HTML"
            )
            return
        OTP_GROUP_URL = url
        save_group_url(url)
        context.user_data.pop("admin_action", None)
        await update.message.reply_text(
            f"✅ <b>Link group berhasil diperbarui</b>\n\n🔗 {url}",
            parse_mode="HTML"
        )
        return

    if action == "add_country":
        text = update.message.text.strip()

        if "|" not in text:
            await update.message.reply_text(
                "❌ Format salah.\n\n"
                "Contoh:\n"
                "<code>🇲🇱|Mali</code>",
                parse_mode="HTML"
            )
            return

        flag, name = text.split("|", 1)

        flag = flag.strip()
        name = name.strip()

        if not flag or not name:
            await update.message.reply_text(
                "❌ Flag dan nama negara wajib diisi."
            )
            return

        country_id = add_country(name, flag)

        if country_id is None:
            await update.message.reply_text(
                "❌ Negara tersebut sudah ada."
            )
            return

        context.user_data.pop("admin_action", None)

        await update.message.reply_text(
            f"✅ <b>Negara berhasil ditambahkan</b>\n\n"
            f"{flag} {name}",
            parse_mode="HTML"
        )


async def document_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    action = context.user_data.get("admin_action")

    if action != "upload_file":
        return

    country_id = context.user_data.get("upload_country")

    if not country_id:
        await update.message.reply_text(
            "❌ Negara upload belum dipilih."
        )
        return

    document = update.message.document
    filename = document.file_name or ""

    if not filename.lower().endswith(".txt"):
        await update.message.reply_text(
            "❌ File harus berformat .txt"
        )
        return

    country = get_country(country_id)

    if not country:
        await update.message.reply_text(
            "❌ Negara tidak ditemukan."
        )
        return

    status = await update.message.reply_text(
        "⏳ Sedang membaca file..."
    )

    temp_file = f"upload_{update.effective_user.id}.txt"

    try:
        telegram_file = await context.bot.get_file(
            document.file_id
        )

        await telegram_file.download_to_drive(temp_file)

        numbers = []

        with open(
            temp_file,
            "r",
            encoding="utf-8",
            errors="ignore"
        ) as file:
            for line in file:
                number = clean_number(line)

                if number:
                    numbers.append(number)

        added = add_numbers(
            country_id,
            numbers
        )

        duplicates = len(numbers) - added

        await status.edit_text(
            f"✅ <b>Upload berhasil</b>\n\n"
            f"🌍 Negara: {country[2]} {country[1]}\n"
            f"📄 File: <code>{filename}</code>\n"
            f"📥 Nomor terbaca: {len(numbers):,}\n"
            f"➕ Nomor baru: {added:,}\n"
            f"♻️ Duplikat: {duplicates:,}",
            parse_mode="HTML"
        )

    except Exception:
        logging.exception("Upload error")

        await status.edit_text(
            "❌ Terjadi kesalahan saat membaca file."
        )

    finally:
        if os.path.exists(temp_file):
            try:
                os.remove(temp_file)
            except OSError:
                pass

        context.user_data.pop(
            "admin_action",
            None
        )
        context.user_data.pop(
            "upload_country",
            None
        )


async def error_handler(update, context):
    logging.exception(
        "Unhandled exception:",
        exc_info=context.error
    )


def main():
    init_db()
    load_settings()

    if BOT_TOKEN == "ISI_TOKEN_BOT_DI_SINI":
        print("❌ Isi BOT_TOKEN terlebih dahulu.")
        return

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .build()
    )

    app.add_handler(
        CommandHandler("start", start)
    )

    app.add_handler(
        CommandHandler("admin", admin)
    )

    app.add_handler(
        CallbackQueryHandler(
            admin_callbacks,
            pattern=r"^(admin_|upload_country:|delete_country:|clear_numbers:)"
        )
    )

    app.add_handler(
        CallbackQueryHandler(user_callbacks)
    )

    app.add_handler(
        MessageHandler(
            filters.Document.ALL,
            document_handler
        )
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            admin_text
        )
    )

    app.add_error_handler(error_handler)

    print("================================")
    print("🤖 BOT BERHASIL DIMULAI")
    print("================================")

    app.run_polling(
        allowed_updates=Update.ALL_TYPES
    )


if __name__ == "__main__":
    main()
