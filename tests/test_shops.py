"""The launcher sections on Home, tested with pretend shop replies."""

import json
import time

import pytest
from test_ember import picture

from ember import art, feeds, launch, net
from ember.sources import Game


@pytest.fixture
def shop(monkeypatch):
    """Answer requests from a list of (part of the address, reply)."""
    replies, asked = [], []

    def fetch(url, params=None, **_options):
        net.check(url)  # every address must be on the allowed list
        asked.append((url, params))
        reply = next((reply for part, reply in replies if part in url), None)
        if reply is None:
            raise OSError("no reply")
        return json.dumps(reply(params) if callable(reply) else reply).encode()

    monkeypatch.setattr(net, "fetch", fetch)
    fetch.replies, fetch.asked = replies, asked
    return fetch


def context(*games, **options):
    return feeds.Context(list(games), **{"country": "GB", **options})


def item(number, name, cut=0, **extra):
    return {"id": number, "type": 0, "name": name, "discount_percent": cut, "original_price": 2000,
            "final_price": 20 * (100 - cut), "currency": "GBP",
            "header_image": "https://shared.akamai.steamstatic.com/a.jpg", **extra}


def test_steam_shows_the_best_deal_and_news_and_skips_what_you_own(shop):
    shop.replies += [
        ("featuredcategories", {"specials": {"items": [
            item(1, "Small deal", 10), item(2, "Big deal", 80), item(620, "Portal 2", 90)]},
            "top_sellers": {"items": [item(2, "Big deal", 80), item(9, "Steam Deck OLED"), item(3, "Popular")]}}),
        ("GetNewsForApp", {"appnews": {"newsitems": [{"title": "Update", "date": int(time.time())}]}}),
    ]
    mine = context(Game("steam", "620", "Portal 2", last_played=5))
    deal, sale = feeds.steam(mine)
    assert deal["cards"][0] | {"text": ""} == feeds.card(
        "Big deal", "steam://store/2", "https://shared.akamai.steamstatic.com/a.jpg", note="£4.00", badge="-80%", was="£20.00")
    assert deal["side"][0]["note"] == "Portal 2" and deal["side"][0]["badge"] == "Today"
    assert [card["title"] for card in sale["cards"]] == ["Small deal"]
    top, soon = feeds.steam_more(mine)  # no hardware, and nothing shown twice
    assert [card["title"] for card in top["cards"]] == ["Popular"] and soon["cards"] == []
    assert sum("featuredcategories" in url for url, _ in shop.asked) == 1


def test_steam_suggests_by_the_genre_you_play(shop):
    shop.replies += [
        ("getappsingenre", {"tabs": {"topsellers": {"items": [{"type": 0, "id": 5}, {"type": 0, "id": 620}]}}}),
        ("appdetails", lambda params: {str(params["appids"]): {"data": {"name": "Nice Game", "is_free": True}}}),
    ]
    game = Game("steam", "620", "Portal 2", last_played=5)
    (section,) = feeds.steam_for_you(context(game, info={game.key: {"genres": ["Action", "Strategy"]}}))
    assert section["title"] == "Popular strategy games" and section["hint"] == "Because you play Portal 2"
    assert [(card["title"], card["note"]) for card in section["cards"]] == [("Nice Game", "Free")]
    assert feeds.steam_for_you(context(game)) == []  # nothing known yet


def test_epic_only_shows_games_that_are_really_free(shop):
    def offer(start, end, left):
        when = [time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() + day * 86400)) for day in (start, end)]
        return [{"promotionalOffers": [{"startDate": when[0], "endDate": when[1],
                                        "discountSetting": {"discountPercentage": left}}]}]

    def element(title, group, offers, **extra):
        return {"title": title, "keyImages": [], "promotions": {group: offers}, **extra}

    shop.replies.append(("freeGamesPromotions", {"data": {"Catalog": {"searchStore": {"elements": [
        element("Now", "promotionalOffers", offer(-1, 2, 0), productSlug="now-game/home"),
        element("Just cheaper", "promotionalOffers", offer(-1, 2, 50)),
        element("Finished", "promotionalOffers", offer(-5, -1, 0)),
        element("Next", "upcomingPromotionalOffers", offer(3, 9, 0), productSlug="[]", urlSlug="a" * 32),
        {"title": "No offer", "promotions": None},
    ]}}}}))
    (section,) = feeds.epic(context())
    now, later = section["cards"]
    assert (now["title"], now["badge"], now["link"]) == ("Now", "Free now", f"{feeds.EPIC}/p/now-game")
    assert later["title"] == "Next" and later["badge"].startswith("Free from")
    assert later["link"] == f"{feeds.EPIC}/free-games"  # a code instead of a page name


def test_gog_and_game_pass(shop):
    shop.replies += [
        ("catalog.gog.com", {"products": [
            {"title": "Good", "slug": "good_game", "coverVertical": "https://images.gog-statics.com/a.jpg",
             "price": {"final": "£2.49", "base": "£9.99", "discount": "-75%"}},
            {"title": "Odd", "slug": "../../evil"}]}),
        ("catalog.gamepass.com", [{"title": "list"}, {"id": "9ABCDEFGHIJ1"}, {"id": "evil/../1"}]),
        ("displaycatalog", {"Products": [{"ProductId": "9ABCDEFGHIJ1", "LocalizedProperties": [{
            "ProductTitle": "Forza: Horizon!", "ShortDescription": "Drive.", "Images": [
                {"ImagePurpose": "Poster", "Uri": "//store-images.s-microsoft.com/image/x"},
                {"ImagePurpose": "SuperHeroArt", "Uri": "//store-images.s-microsoft.com/image/y"}]}]}]}),
    ]
    (sale,) = feeds.gog(context())
    assert [card["title"] for card in sale["cards"]] == ["Good"] and sale["cards"][0]["badge"] == "-75%"
    sections = feeds.game_pass(context(Game("nexus", "0a", "Forza Horizon")))
    star = sections[0]["cards"][0]
    assert star["link"] == "https://www.xbox.com/en-GB/games/store/forza-horizon/9ABCDEFGHIJ1"
    assert star["badge"] == "You have it" and "/y?w=1600" in star["image"]
    for section in (sale, *sections):
        for card in section["cards"]:
            launch.page(card["link"])


def test_every_fixed_link_can_be_opened():
    for hub in feeds.HUBS.values():
        for _, link in hub["pages"]:
            launch.page(link)
    for section in feeds.lutris(None):
        for card in section["cards"]:
            assert launch.page(card["link"])[0] == "xdg-open"


@pytest.mark.parametrize("link", [
    "steam://run/620", "steam://store/1\n", "steam://openurl/https://evil.example", "file:///etc/passwd",
    "https://store.steampowered.com.evil.example/", "https://www.gog.com/en/game/../../logout",
    "https://store.epicgames.com/en-US/p/x?redirect=evil", "--help", "", "javascript:alert(1)",
    "https://www.protondb.com/app/1/../../x",
])
def test_unknown_links_are_never_opened(link):
    with pytest.raises(ValueError):
        launch.page(link)


def test_shop_pictures_are_checked_before_they_are_kept(monkeypatch):
    monkeypatch.setattr(net, "fetch", lambda url, **_: b"<html>not a picture</html>")
    with pytest.raises(ValueError):
        art.remember("https://cdn1.epicgames.com/bad.jpg")
    monkeypatch.setattr(net, "fetch", lambda url, **_: picture())
    assert art.remember("https://cdn1.epicgames.com/good.jpg")


def test_country_comes_from_the_computer_language(monkeypatch):
    for name in ("LC_ALL", "LC_MONETARY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LANG", "de_AT.UTF-8")
    assert feeds.country() == "AT"
    monkeypatch.setenv("LANG", "C")
    assert feeds.country() == "GB"


def test_money_and_days():
    assert [feeds.money(499, "GBP"), feeds.money(0, "GBP"), feeds.money(1050, "PLN")] == ["£4.99", "Free", "10.50 PLN"]
    assert [feeds.day(time.time()), feeds.day(time.time() + 86400)] == ["today", "tomorrow"]
