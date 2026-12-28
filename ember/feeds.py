"""What each launcher's section on Home shows.

Everything comes from the stores' own public pages. No account, key or game list is
sent. Steam is only asked for news and shop details by game number.

A section is {key, kind, title, hint, cards}. "kind" is the layout, see qml/Hub.qml.
"""

import os
import re
import time
from calendar import timegm
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from ember import net
from ember.info import simple

STEAM = "https://store.steampowered.com"
EPIC = "https://store.epicgames.com/en-US"
GOG = "https://www.gog.com"
XBOX = "https://www.xbox.com/en-GB"
GAME_PASS = {
    "leaving": "cc7fc951-d00f-410e-9e02-5e4628e04163",
    "new": "163cdff5-442e-4957-97f5-1050a3546511",
    "popular": "a884932a-f02b-40c8-a903-a008c23b1df1",
}
STEAM_GENRES = ("RPG", "Strategy", "Simulation", "Adventure", "Racing", "Sports", "Casual", "Action", "Indie")
HARDWARE = re.compile(r"(valve )?(steam (deck|machine|controller|frame|link)|index )", re.IGNORECASE)
SIGNS = {"GBP": "£", "USD": "$", "EUR": "€", "CAD": "CA$", "AUD": "A$"}
CURRENCIES = {"GB": "GBP", "US": "USD", "CA": "CAD", "AU": "AUD",
              **dict.fromkeys(("AT", "BE", "DE", "ES", "FI", "FR", "GR", "IE", "IT", "NL", "PT"), "EUR")}


def country():
    """Your country, from the computer's own language settings. Never from your location."""
    for name in ("LC_ALL", "LC_MONETARY", "LANG"):
        found = re.search(r"_([A-Z]{2})\b", os.environ.get(name, "").split(".")[0])
        if found:
            return found[1]
    return "GB"


@dataclass
class Context:
    """What Ember knows about your games, used to choose what to show."""
    games: list
    info: dict = field(default_factory=dict)
    country: str = field(default_factory=country)

    def __post_init__(self):
        self.names = {simple(game.name) for game in self.games}
        self.steam_ids = {game.id for game in self.games if game.store == "steam"}
        self.seen = set(self.steam_ids)  # Steam games already shown, so none appears twice
        self.shop = None
        self.recent = sorted((g for g in self.games if g.last_played), key=lambda g: -g.last_played)

    def has(self, name):
        return simple(name) in self.names


def card(title, link, image="", **extra):
    words = {"note": "", "badge": "", "was": "", "text": "", **extra}
    return {"title": str(title)[:120], "link": link, "image": image if isinstance(image, str) else "",
            **{name: str(value)[:240] for name, value in words.items()}}


def section(key, kind, title, cards=(), hint="", **extra):
    return {"key": key, "kind": kind, "title": title, "hint": hint, "cards": list(cards), **extra}


def day(seconds):
    """A friendly date: today, tomorrow, or Thu 31 Dec."""
    gap = (time.mktime((*time.localtime(seconds)[:3], 12, 0, 0, 0, 0, -1))
           - time.mktime((*time.localtime()[:3], 12, 0, 0, 0, 0, -1)))
    return {0: "today", 1: "tomorrow", -1: "yesterday"}.get(round(gap / 86400)) or time.strftime(
        "%a %-d %b", time.localtime(seconds))


def money(pence, currency):
    if not pence:
        return "Free"
    sign = SIGNS.get(currency)
    return f"{sign}{pence / 100:.2f}" if sign else f"{pence / 100:.2f} {currency}"


# ---------------------------------------------------------------- Steam
def _steam_card(item):
    currency, cut = item.get("currency") or "", item.get("discount_percent") or 0
    price = item.get("final_price")
    return card(item["name"], f"steam://store/{int(item['id'])}", item.get("header_image"),
                note="" if price is None else money(price, currency),
                badge=f"-{int(cut)}%" if cut else "",
                was=money(item.get("original_price"), currency) if cut else "")


def _news(game):
    try:
        reply = net.fetch_json("https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/", params={
            "appid": game.id, "count": 1, "maxlength": 1, "feeds": "steam_community_announcements"})
        item = reply["appnews"]["newsitems"][0]
        return item["date"], card(item["title"], f"{STEAM}/news/app/{game.id}", note=game.name,
                                  badge=day(item["date"]).replace("today", "Today").replace("yesterday", "Yesterday"))
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None  # plenty of games have no news


def _steam_shelf(context, name, limit):
    """Games from one shelf of Steam's front page that you don't own and haven't been shown."""
    if context.shop is None:
        context.shop = net.fetch_json(f"{STEAM}/api/featuredcategories/", params={"cc": context.country, "l": "english"})
    found = []
    for item in (context.shop.get(name) or {}).get("items") or []:
        game_id = str(item.get("id"))
        if item.get("type", 0) == 0 and game_id not in context.seen and not HARDWARE.match(item.get("name") or ""):
            context.seen.add(game_id)
            found.append(item)
    return found[:limit]


def steam(context):
    deals = _steam_shelf(context, "specials", 13)
    best = max(deals, key=lambda item: item.get("discount_percent") or 0, default=None)
    sections = []
    with ThreadPoolExecutor(4) as pool:
        news = sorted(filter(None, pool.map(_news, [g for g in context.recent if g.store == "steam"][:8])),
                      key=lambda entry: -entry[0])
    if best:
        big = _steam_card(best)
        big["image"] = best.get("large_capsule_image") or big["image"]
        ends = best.get("discount_expiration")
        big["text"] = f"Offer ends {day(ends)}" if ends else ""
        sections.append(section("steam-deal", "deal", "Biggest saving right now", [big],
                                side=[entry[1] for entry in news[:5]], sideTitle="News for games you play"))
    sections.append(section("steam-sale", "wide", "On sale", map(_steam_card, [d for d in deals if d is not best])))
    return sections


def steam_more(context):
    return [
        section("steam-top", "wide", "Selling fast", map(_steam_card, _steam_shelf(context, "top_sellers", 12)),
                hint="Steam's best sellers that you don't own yet"),
        section("steam-soon", "wide", "Coming soon", [
            {**_steam_card(item), "note": "", "badge": ""} for item in _steam_shelf(context, "coming_soon", 12)]),
    ]


def steam_for_you(context):
    """Popular games of the kind you play most, leaving out ones you already have."""
    played = [(game, context.info.get(game.key, {}).get("genres") or []) for game in context.recent[:15]]
    counts = Counter(genre for _, genres in played for genre in genres if genre in STEAM_GENRES)
    # "Action" and "Indie" fit nearly everything, so anything more telling wins.
    genre = max(counts, key=lambda g: (g not in ("Action", "Indie"), counts[g]), default=None)
    if not genre:
        return []
    reply = net.fetch_json(f"{STEAM}/api/getappsingenre/", params={"genre": genre, "cc": context.country, "l": "english"})
    ids = [int(item["id"]) for item in reply["tabs"]["topsellers"]["items"]
           if item.get("type") == 0 and str(item["id"]) not in context.seen][:9]
    context.seen.update(map(str, ids))

    def details(game_id):
        try:
            data = net.fetch_json(f"{STEAM}/api/appdetails", params={
                "appids": game_id, "cc": context.country, "l": "english"})[str(game_id)]["data"]
            price = data.get("price_overview") or {}
            return _steam_card({
                "id": game_id, "name": data["name"], "header_image": data.get("header_image"),
                "currency": price.get("currency"), "discount_percent": price.get("discount_percent"),
                "original_price": price.get("initial"),
                "final_price": price.get("final") if price else 0 if data.get("is_free") else None})
        except (OSError, ValueError, KeyError, TypeError):
            return None

    with ThreadPoolExecutor(3) as pool:
        cards = [found for found in pool.map(details, ids) if found and not context.has(found["title"])]
    like = " and ".join([game.name for game, genres in played if genre in genres][:2])
    return [section("steam-for-you", "wide", f"Popular {genre if genre == 'RPG' else genre.lower()} games", cards,
                    hint=f"Because you play {like}")]


# ---------------------------------------------------------------- Heroic: Epic and GOG
def _epic_offer(element, group, now):
    """The start and end of a 100%-off offer in one group, or None."""
    for block in (element.get("promotions") or {}).get(group) or []:
        for offer in block.get("promotionalOffers") or []:
            if (offer.get("discountSetting") or {}).get("discountPercentage") == 0:
                start, end = (timegm(time.strptime(offer[name][:19], "%Y-%m-%dT%H:%M:%S"))
                              for name in ("startDate", "endDate"))
                if end > now:
                    return start, end
    return None


def _epic_link(element):
    mappings = (element.get("catalogNs") or {}).get("mappings") or [{}]
    for slug in (mappings[0].get("pageSlug"), element.get("productSlug"), element.get("urlSlug")):
        slug = (slug or "").split("/")[0]
        if re.fullmatch(r"[\w-]{3,150}", slug, re.ASCII) and not re.fullmatch(r"[0-9a-f]{32}", slug):
            return f"{EPIC}/p/{slug}"
    return f"{EPIC}/free-games"


def epic(context):
    reply = net.fetch_json("https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions", params={
        "locale": "en-GB", "country": context.country, "allowCountries": context.country})
    now, free, soon = time.time(), [], []
    for element in reply["data"]["Catalog"]["searchStore"]["elements"]:
        pictures = {p.get("type"): p.get("url") for p in element.get("keyImages") or []}
        picture = pictures.get("OfferImageTall") or pictures.get("DieselStoreFrontTall") or pictures.get("Thumbnail") or ""
        if picture.startswith("https://cdn1.epicgames.com/"):
            picture += "?w=480&h=640&quality=medium&resize=1"
        for group, found in (("promotionalOffers", free), ("upcomingPromotionalOffers", soon)):
            offer = _epic_offer(element, group, now)
            if offer:
                start, end = offer
                current = start <= now
                have = context.has(element["title"])
                found.append((start, card(
                    element["title"], _epic_link(element), picture,
                    badge=("You have it" if have else "Free now") if current else f"Free from {day(start)}",
                    note=f"Until {day(end)}" if current else "", text="now" if current else "")))
                break
    cards = [entry[1] for entry in sorted(free, key=lambda e: e[0]) + sorted(soon, key=lambda e: e[0])]
    return [section("epic-free", "gifts", "Free from Epic", cards,
                    hint="Yours to keep. Get it on Epic's site, and it turns up in Heroic.")]


def gog(context):
    currency = CURRENCIES.get(context.country, "USD")
    reply = net.fetch_json("https://catalog.gog.com/v1/catalog", params={
        "limit": 20, "order": "desc:trending", "discounted": "eq:true", "productType": "in:game",
        "countryCode": context.country, "currencyCode": currency, "locale": "en-US"})
    cards = []
    for product in reply["products"]:
        price = product.get("price") or {}
        if re.fullmatch(r"\w{1,120}", product.get("slug") or "", re.ASCII) and not context.has(product["title"]):
            cards.append(card(product["title"], f"{GOG}/en/game/{product['slug']}", product.get("coverVertical"),
                              note=price.get("final") or "", badge=price.get("discount") or "", was=price.get("base") or ""))
    return [section("gog-sale", "tall", "On sale at GOG", cards, hint="No copy protection. These run without a launcher.")]


# ---------------------------------------------------------------- Nexus: PC Game Pass
def _game_pass_list(name, context):
    reply = net.fetch_json("https://catalog.gamepass.com/sigls/v2", params={
        "id": GAME_PASS[name], "language": "en-gb", "market": context.country})
    return [item["id"] for item in reply if re.fullmatch(r"[0-9A-Z]{12}", item.get("id") or "")][:16]


def game_pass(context):
    lists = {name: _game_pass_list(name, context) for name in GAME_PASS}
    wanted, products = list(dict.fromkeys(i for ids in lists.values() for i in ids)), {}
    for start in range(0, len(wanted), 20):
        reply = net.fetch_json("https://displaycatalog.mp.microsoft.com/v7.0/products", limit=20 * net.MB, params={
            "bigIds": ",".join(wanted[start:start + 20]), "market": context.country,
            "languages": "en-gb", "MS-CV": "DGU1mcuYo0WMMp.1"})
        for product in reply["Products"]:
            words = {**product, **(product.get("LocalizedProperties") or [{}])[0]}
            pictures = {p.get("ImagePurpose"): p.get("Uri") or "" for p in reversed(words.get("Images") or [])}

            def picture(size, *kinds, pictures=pictures):
                address = next((pictures[kind] for kind in kinds if pictures.get(kind)), "")
                return f"https:{address}?{size}&q=85" if address.startswith("//") else ""

            title, game_id = words.get("ProductTitle") or "", product.get("ProductId") or ""
            if title and re.fullmatch(r"[0-9A-Z]{12}", game_id):
                slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:100] or "game"
                products[game_id] = card(
                    title, f"{XBOX}/games/store/{slug}/{game_id}", picture("w=480&h=720", "Poster", "BoxArt"),
                    badge="You have it" if context.has(title) else "",
                    text=words.get("ShortDescription") or "") | {
                        "wide": picture("w=1600&h=900", "SuperHeroArt", "TitledHeroArt", "Screenshot")}
    cards = {name: [products[i] for i in ids if i in products] for name, ids in lists.items()}
    star = next((c for c in cards["new"] if c["wide"]), None)
    return [
        *([section("pass-new", "cinema", "Just added to Game Pass", [{**star, "image": star["wide"]}])] if star else []),
        section("pass-leaving", "tall", "Leaving soon", cards["leaving"], hint="Play these before they go"),
        section("pass-more", "tall", "More new arrivals", [c for c in cards["new"] if c is not star]),
        section("pass-popular", "tall", "Most popular", cards["popular"]),
    ]


# ---------------------------------------------------------------- Lutris
# Lutris asks other programs not to read its website, so this part is written by hand.
LUTRIS_LAUNCHERS = (
    ("Battle.net", "Diablo, Overwatch, World of Warcraft", "#0f4c8a"),
    ("EA app", "Battlefield, The Sims, Mass Effect", "#a3262a"),
    ("Ubisoft Connect", "Assassin's Creed, Far Cry, Anno", "#3b3f8f"),
    ("Rockstar Games Launcher", "Red Dead, Grand Theft Auto", "#a8690c"),
    ("itch.io", "Small and strange games, many free", "#b03a52"),
    ("Minecraft", "Java edition and mod packs", "#3f7a36"),
)
LUTRIS_CONSOLES = (
    ("RetroArch", "Most older consoles in one place", "#4a4a55"),
    ("Dolphin", "GameCube and Wii", "#19739c"),
    ("PCSX2", "PlayStation 2", "#3a55a8"),
    ("DuckStation", "PlayStation", "#8a6d12"),
    ("PPSSPP", "PSP", "#2e6c8f"),
    ("DOSBox", "Old PC games from the DOS days", "#5b4636"),
)


def lutris(_context):
    def tiles(entries):
        return [card(name, f"https://lutris.net/games?q={name.replace(' ', '+')}", note=note) | {"colour": colour}
                for name, note, colour in entries]

    return [
        section("lutris-launchers", "tiles", "Set up another launcher", tiles(LUTRIS_LAUNCHERS),
                hint="Lutris has ready-made installers for these. Press Install on the page and Lutris does the rest."),
        section("lutris-consoles", "tiles", "Play older consoles", tiles(LUTRIS_CONSOLES),
                hint="You'll need your own copies of the games."),
    ]


# ---------------------------------------------------------------- Putting it together
def your_games(key, title, hint=""):
    def part(_context):
        return [section(key, "games", title, hint=hint)]

    part.offline = True
    return part


lutris.offline = True  # these parts still show when shop news is turned off


# Each launcher: the parts that fill its section (in order), which of your games to
# show there, and buttons for useful places.
HUBS = {
    "Steam": {
        "about": "Deals, and what's new in the games you play",
        "parts": (steam, steam_for_you, your_games("steam-ready", "Ready to install"), steam_more),
        "games": {"store": "steam", "installed": "no"},
        "pages": (("Store", "https://store.steampowered.com/"), ("Downloads", "steam://open/downloads"),
                  ("Friends", "steam://open/friends")),
    },
    "Heroic": {
        "about": "Free games from Epic, and deals at GOG",
        "parts": (epic, gog, your_games("heroic-games", "Installed with Heroic")),
        "games": {"store": "epic gog amazon sideload", "installed": "yes"},
        "pages": (("Epic store", f"{EPIC}/"), ("GOG store", f"{GOG}/en/")),
    },
    "Lutris": {
        "about": "Other launchers, older consoles and anything unusual",
        "parts": (your_games("lutris-games", "Installed with Lutris"), lutris),
        "games": {"store": "lutris", "installed": "yes"},
        "pages": (("Browse games", "https://lutris.net/games"),),
    },
    "Nexus": {
        "about": "What's coming and going on PC Game Pass",
        "parts": (game_pass, your_games("nexus-games", "Installed with Nexus")),
        "games": {"store": "nexus", "installed": "yes"},
        "pages": (("Game Pass", f"{XBOX}/xbox-game-pass/pc-game-pass"),),
    },
    "Windows": {
        "about": "Your own Windows games, run by Proton inside Ember",
        "parts": (your_games("windows-games", "Your Windows games"),),
        "games": {"store": "windows", "installed": ""},
        "pages": (),
    },
    "Emulators": {
        "about": "Games from other consoles, in one place",
        "parts": (your_games("emulator-games", "Your console games"),),
        "games": {"store": "emulated", "installed": "yes"},
        "pages": (),
    },
}
