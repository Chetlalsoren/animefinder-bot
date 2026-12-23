import random
import os
import threading
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import httpx

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)


# =========================
# SETTINGS
# =========================

BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is not set.")

ANILIST_URL = "https://graphql.anilist.co"


# =========================
# MAIN MENU
# =========================

def home_keyboard():
    keyboard = [
        ["🔥 Trending Anime", "⭐ Best Anime"],
        ["🇨🇳 Best Donghua", "🎭 Genres"],
        ["🔎 Search", "🎯 Random Anime"],
        ["❤️ Favorites", "📊 Top Rated"],
        ["🆕 Recently Released", "📺 Where to Watch"],
        ["💡 Recommendations", "⚙️ Settings"],
    ]

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True
    )


# =========================
# START
# =========================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    context.user_data["search_mode"] = False

    await update.message.reply_text(
        "👋 <b>Anime & Donghua Finder</b>\n\n"
        "Anime search aur discovery ke liye bot mein welcome! 🎬\n\n"
        "Neeche menu se option choose karo.",
        parse_mode="HTML",
        reply_markup=home_keyboard()
    )


# =========================
# ANILIST REQUEST
# =========================

async def anilist_request(query, variables=None):
    """Send a GraphQL request to AniList and return JSON or None."""
    try:
        async with httpx.AsyncClient(timeout=25) as client:
            response = await client.post(
                ANILIST_URL,
                json={"query": query, "variables": variables or {}}
            )
            response.raise_for_status()
            data = response.json()

        if data.get("errors"):
            print("AniList GraphQL Error:", data["errors"])
            return None

        if not isinstance(data.get("data"), dict):
            print("AniList returned an unexpected response:", data)
            return None

        return data

    except (httpx.HTTPError, ValueError) as error:
        print("AniList request failed:", error)
        return None


def safe_html(value, fallback="Unknown"):
    """Escape API/user text before inserting it into Telegram HTML."""
    if value is None or value == "":
        value = fallback
    return html.escape(str(value), quote=True)


def anime_title(anime):
    title = anime.get("title") or {}
    return title.get("english") or title.get("romaji") or "Untitled Anime"


def anime_year(anime):
    start_date = anime.get("startDate") or {}
    return start_date.get("year") or "Unknown"


def anime_rating(anime):
    score = anime.get("averageScore")
    return f"{score / 10:.1f}/10" if score else "N/A"


async def send_anime_card(message, anime, reply_target):
    """Send an anime card without exceeding Telegram caption limits."""
    cover = (anime.get("coverImage") or {}).get("large")
    try:
        if cover and len(message) <= 1000:
            await reply_target.reply_photo(
                photo=cover,
                caption=message,
                parse_mode="HTML"
            )
        elif cover:
            await reply_target.reply_photo(photo=cover)
            await reply_target.reply_text(message, parse_mode="HTML")
        else:
            await reply_target.reply_text(message, parse_mode="HTML")
    except Exception as error:
        print("Could not send anime poster; sending text:", error)
        await reply_target.reply_text(message, parse_mode="HTML")


# =========================
# SEARCH ANIME
# =========================

async def search_anime(update, context):

    if not context.user_data.get("search_mode"):
        return

    anime_name = update.message.text.strip()

    if not anime_name:
        return

    await update.message.reply_text(
        "🔎 Anime search ho raha hai..."
    )

    query = """
    query ($search: String) {

        Page(page: 1, perPage: 10) {

            media(
                search: $search,
                type: ANIME,
                isAdult: false
            ) {

                id

                title {
                    romaji
                    english
                }

                startDate {
                    year
                }

                episodes

                averageScore

                status

                genres

                description(asHtml: false)

                coverImage {
                    large
                }

                siteUrl

                externalLinks {
                    site
                    url
                }
            }
        }
    }
    """

    data = await anilist_request(
        query,
        {
            "search": anime_name
        }
    )

    if not data:

        await update.message.reply_text(
            "❌ Anime database se response nahi mila.\n"
            "Thodi der baad try karo."
        )

        context.user_data["search_mode"] = False
        return

    anime_list = data.get("data", {}).get("Page", {}).get("media", [])

    if not anime_list:

        await update.message.reply_text(
            "😔 Koi anime nahi mila.\n\n"
            "Example:\n"
            "Naruto\n"
            "One Piece\n"
            "Demon Slayer"
        )

        context.user_data["search_mode"] = False
        return

    context.user_data["search_mode"] = False

    await update.message.reply_text(
        f"🔎 <b>{len(anime_list)} results mile:</b>",
        parse_mode="HTML"
    )

    for i, anime in enumerate(anime_list, start=1):

        title_data = anime.get("title") or {}
        english = title_data.get("english")
        romaji = title_data.get("romaji") or "Unknown"

        title = english or romaji

        year = (anime.get("startDate") or {}).get("year")

        if not year:
            year = "Unknown"

        episodes = anime.get("episodes")

        if not episodes:
            episodes = "Unknown"

        score = anime.get("averageScore")

        if score:
            rating = f"{score / 10:.1f}/10"
        else:
            rating = "N/A"

        genres = anime.get("genres") or []

        if genres:
            genre_text = ", ".join(genres[:5])
        else:
            genre_text = "N/A"

        status = anime.get("status")

        description = anime.get("description")

        if not description:
            description = "Description available nahi hai."

        description = description.replace(
            "<br>", " "
        )

        if len(description) > 300:
            description = description[:180] + "..."

        message = (
            f"🎬 <b>{i}. {safe_html(title)}</b>\n\n"
            f"🇯🇵 Romaji: {safe_html(romaji)}\n"
            f"📅 Year: {safe_html(year)}\n"
            f"📺 Episodes: {episodes}\n"
            f"⭐ Rating: {rating}\n"
            f"📌 Status: {safe_html(status)}\n"
            f"🎭 Genres: {safe_html(genre_text)}\n\n"
            f"📝 {safe_html(description)}"
        )

        # =====================
        # LINKS
        # =====================

        links = anime.get("externalLinks", [])

        if links:

            message += "\n\n🔗 <b>Official / External Links:</b>\n"

            for link in links[:3]:

                site = link.get("site")
                url = link.get("url")

                if site and url:

                    message += (
                        f'• <a href="{safe_html(url)}">{safe_html(site)}</a>\n'
                    )

        # AniList page
        if anime.get("siteUrl"):

            message += (
                f'\n📚 <a href="{safe_html(anime.get("siteUrl"))}">'
                f'View on AniList</a>'
            )

        # India watch note
        message += (
            "\n\n🇮🇳 <b>Where to Watch — India</b>\n"
            "Streaming availability title aur region "
            "ke according change ho sakti hai."
        )

        await send_anime_card(message, anime, update.message)


# =========================
# RANDOM ANIME
# =========================

async def random_anime(update, context):

    await update.message.reply_text(
        "🎯 Random anime choose kar raha hoon..."
    )

    query = """
    query {
        Page(page: 1, perPage: 50) {
            media(
                type: ANIME,
                isAdult: false
            ) {
                id

                title {
                    romaji
                    english
                }

                startDate {
                    year
                }

                episodes

                averageScore

                genres

                coverImage {
                    large
                }

                siteUrl
            }
        }
    }
    """

    data = await anilist_request(query)

    if not data:

        await update.message.reply_text(
            "❌ Database response nahi de raha."
        )
        return

    anime_list = data.get("data", {}).get("Page", {}).get("media", [])

    if not anime_list:
        await update.message.reply_text(
            "😔 Anime nahi mila."
        )
        return

    anime = random.choice(anime_list)

    title = safe_html(anime_title(anime))

    year = (anime.get("startDate") or {}).get("year") or "Unknown"

    episodes = anime.get("episodes") or "Unknown"

    score = anime.get("averageScore")

    rating = (
        f"{score / 10:.1f}/10"
        if score
        else "N/A"
    )

    genres = safe_html(", ".join((anime.get("genres") or [])[:5]))

    message = (
        "🎯 <b>Random Anime</b>\n\n"
        f"🎬 <b>{title}</b>\n"
        f"📅 Year: {safe_html(year)}\n"
        f"📺 Episodes: {episodes}\n"
        f"⭐ Rating: {rating}\n"
        f"🎭 Genres: {genres}\n\n"
        f'📚 <a href="{safe_html(anime.get("siteUrl"))}">'
        "View on AniList</a>"
    )

    await send_anime_card(message, anime, update.message)


# =========================
# TRENDING
# =========================

async def trending_anime(update, context):

    await update.message.reply_text(
        "🔥 Trending anime load ho rahe hain..."
    )

    query = """
    query {

        Page(page: 1, perPage: 10) {

            media(
                type: ANIME,
                isAdult: false,
                sort: TRENDING_DESC
            ) {

                title {
                    romaji
                    english
                }

                startDate {
                    year
                }

                averageScore

                coverImage {
                    large
                }

                siteUrl
            }
        }
    }
    """

    data = await anilist_request(query)

    if not data:

        await update.message.reply_text(
            "❌ Trending data nahi mila."
        )
        return

    anime_list = data.get("data", {}).get("Page", {}).get("media", [])

    for i, anime in enumerate(anime_list, start=1):

        title = safe_html(anime_title(anime))

        year = (anime.get("startDate") or {}).get("year") or "Unknown"

        score = anime.get("averageScore")

        rating = (
            f"{score / 10:.1f}/10"
            if score
            else "N/A"
        )

        message = (
            f"🔥 <b>{i}. {title}</b>\n"
            f"📅 {safe_html(year)}\n"
            f"⭐ {rating}\n\n"
            f'<a href="{safe_html(anime.get("siteUrl"))}">'
            "View Details</a>"
        )

        await send_anime_card(message, anime, update.message)


# =========================
# TOP RATED
# =========================

async def top_rated(update, context):

    await update.message.reply_text(
        "📊 Top rated anime load ho rahe hain..."
    )

    query = """
    query {

        Page(page: 1, perPage: 10) {

            media(
                type: ANIME,
                isAdult: false,
                sort: SCORE_DESC
            ) {

                title {
                    romaji
                    english
                }

                averageScore

                startDate {
                    year
                }

                coverImage {
                    large
                }

                siteUrl
            }
        }
    }
    """

    data = await anilist_request(query)

    if not data:

        await update.message.reply_text(
            "❌ Top rated data nahi mila."
        )
        return

    anime_list = data.get("data", {}).get("Page", {}).get("media", [])

    for i, anime in enumerate(anime_list, start=1):

        title = safe_html(anime_title(anime))

        score = anime.get("averageScore")

        rating = (
            f"{score / 10:.1f}/10"
            if score
            else "N/A"
        )

        message = (
            f"🏆 <b>{i}. {title}</b>\n\n"
            f"⭐ Rating: {rating}\n"
            f"📅 Year: {safe_html(anime_year(anime))}\n\n"
            f'<a href="{safe_html(anime.get("siteUrl"))}">'
            "View Details</a>"
        )

        await send_anime_card(message, anime, update.message)


# =========================
# RECENTLY RELEASED
# =========================

async def recently_released(update, context):
    await update.message.reply_text("🆕 Recently released anime load ho rahe hain...")

    query = """
    query {
        Page(page: 1, perPage: 10) {
            media(type: ANIME, isAdult: false, sort: START_DATE_DESC) {
                title { romaji english }
                startDate { year month day }
                averageScore
                coverImage { large }
                siteUrl
            }
        }
    }
    """

    data = await anilist_request(query)
    if not data:
        await update.message.reply_text("❌ Recent anime data nahi mila. Thodi der baad try karo.")
        return

    anime_list = data.get("data", {}).get("Page", {}).get("media", [])
    if not anime_list:
        await update.message.reply_text("😔 Abhi recently released anime nahi mile.")
        return

    for i, anime in enumerate(anime_list, start=1):
        date = anime.get("startDate") or {}
        release_date = (
            f"{date.get('day') or '?'}/{date.get('month') or '?'}/{date.get('year')}"
            if date.get("year") else "Unknown"
        )
        site_url = anime.get("siteUrl") or "https://anilist.co"
        message = (
            f"🆕 <b>{i}. {safe_html(anime_title(anime))}</b>\n\n"
            f"📅 Release: {safe_html(release_date)}\n"
            f"⭐ Rating: {safe_html(anime_rating(anime))}\n\n"
            f'<a href="{safe_html(site_url)}">View Details</a>'
        )
        await send_anime_card(message, anime, update.message)


# =========================
# GENRES
# =========================

async def show_genres(update, context):

    keyboard = [

        [
            InlineKeyboardButton(
                "⚔️ Action",
                callback_data="genre_Action"
            ),
            InlineKeyboardButton(
                "😂 Comedy",
                callback_data="genre_Comedy"
            )
        ],

        [
            InlineKeyboardButton(
                "❤️ Romance",
                callback_data="genre_Romance"
            ),
            InlineKeyboardButton(
                "🧙 Fantasy",
                callback_data="genre_Fantasy"
            )
        ],

        [
            InlineKeyboardButton(
                "🌌 Sci-Fi",
                callback_data="genre_Sci-Fi"
            ),
            InlineKeyboardButton(
                "🕵️ Mystery",
                callback_data="genre_Mystery"
            )
        ],

        [
            InlineKeyboardButton(
                "🏫 School",
                callback_data="genre_School"
            ),
            InlineKeyboardButton(
                "🎭 Drama",
                callback_data="genre_Drama"
            )
        ],

    ]

    await update.message.reply_text(
        "🎭 <b>Select Genre</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# =========================
# GENRE SEARCH
# =========================

async def genre_search(update, context, genre):

    query = """
    query ($genre: String) {

        Page(page: 1, perPage: 10) {

            media(
                genre: $genre,
                type: ANIME,
                isAdult: false,
                sort: POPULARITY_DESC
            ) {

                title {
                    romaji
                    english
                }

                startDate {
                    year
                }

                averageScore

                coverImage {
                    large
                }

                siteUrl
            }
        }
    }
    """

    data = await anilist_request(
        query,
        {
            "genre": genre
        }
    )

    if not data:

        await update.callback_query.message.reply_text(
            "❌ Genre data nahi mila."
        )
        return

    anime_list = data.get("data", {}).get("Page", {}).get("media", [])

    await update.callback_query.message.reply_text(
        f"🎭 <b>{genre} Anime</b>",
        parse_mode="HTML"
    )

    for i, anime in enumerate(anime_list, start=1):

        title = safe_html(anime_title(anime))

        score = anime.get("averageScore")

        rating = (
            f"{score / 10:.1f}/10"
            if score
            else "N/A"
        )

        message = (
            f"🎬 <b>{i}. {title}</b>\n"
            f"📅 Year: {safe_html(anime_year(anime))}\n"
            f"⭐ Rating: {rating}\n\n"
            f'<a href="{safe_html(anime.get("siteUrl"))}">'
            "View Details</a>"
        )

        await send_anime_card(message, anime, update.callback_query.message)


# =========================
# BUTTON HANDLER
# =========================

async def button_handler(update, context):

    query = update.callback_query

    await query.answer()

    data = query.data

    if data.startswith("genre_"):

        genre = data.replace(
            "genre_",
            ""
        )

        await genre_search(
            update,
            context,
            genre
        )


# =========================
# TEXT MENU
# =========================

async def menu_handler(update, context):

    text = (update.message.text or "").strip()
    menu_options = {
        "🔎 Search", "🎯 Random Anime", "🔥 Trending Anime", "📊 Top Rated",
        "🆕 Recently Released", "🎭 Genres", "⭐ Best Anime", "🇨🇳 Best Donghua",
        "❤️ Favorites", "📺 Where to Watch", "💡 Recommendations", "⚙️ Settings"
    }
    if text in menu_options and text != "🔎 Search":
        context.user_data["search_mode"] = False

    if text == "🔎 Search":

        context.user_data["search_mode"] = True

        await update.message.reply_text(
            "🔎 Anime ka naam type karo:\n\n"
            "Example: <b>Naruto</b>",
            parse_mode="HTML"
        )

    elif text == "🎯 Random Anime":

        await random_anime(
            update,
            context
        )

    elif text == "🔥 Trending Anime":

        await trending_anime(
            update,
            context
        )

    elif text == "📊 Top Rated":

        await top_rated(
            update,
            context
        )

    elif text == "🆕 Recently Released":

        await recently_released(
            update,
            context
        )

    elif text == "🎭 Genres":

        await show_genres(
            update,
            context
        )

    elif text == "⭐ Best Anime":

        await top_rated(
            update,
            context
        )

    elif text == "🇨🇳 Best Donghua":

        await update.message.reply_text(
            "🇨🇳 Donghua section next update mein "
            "dedicated database ke saath add karenge."
        )

    elif text == "❤️ Favorites":

        await update.message.reply_text(
            "❤️ Favorites system next update mein add hoga."
        )

    elif text == "📺 Where to Watch":

        await update.message.reply_text(
            "🇮🇳 <b>Where to Watch — India</b>\n\n"
            "Legal platforms ke links sirf "
            "verified availability ke basis par "
            "dikhaye jayenge.\n\n"
            "Available platforms mein title ke "
            "according se Crunchyroll, Netflix, "
            "Prime Video jaise services ho sakti hain.",
            parse_mode="HTML"
        )

    elif text == "💡 Recommendations":

        await update.message.reply_text(
            "💡 Recommendation system next update mein "
            "add karenge."
        )

    elif text == "⚙️ Settings":

        await update.message.reply_text(
            "⚙️ Settings\n\n"
            "Language: Hindi/English\n"
            "Region: 🇮🇳 India"
        )

    else:

        # Agar search mode ON hai
        if context.user_data.get("search_mode"):

            await search_anime(
                update,
                context
            )


# =========================
# RENDER HTTP SERVER
# =========================

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"Anime bot is running!")

    def log_message(self, format, *args):
        return


def start_http_server():
    port = int(os.environ.get("PORT", "10000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    print(f"HTTP server listening on port {port}")
    server.serve_forever()


# =========================
# MAIN
# =========================

def main():

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .build()
    )

    app.add_handler(
        CommandHandler(
            "start",
            start
        )
    )

    app.add_handler(
        CallbackQueryHandler(
            button_handler
        )
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            menu_handler
        )
    )

    print("🤖 Anime & Donghua Finder started...")

    # Render Web Service requires an HTTP port.
    threading.Thread(target=start_http_server, daemon=True).start()

    app.run_polling()


# =========================
# RUN
# =========================

if __name__ == "__main__":
    main()
