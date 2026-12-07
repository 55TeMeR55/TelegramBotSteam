"""Открыт ли вишлист Steam."""
from bot.owned import full_wishlist, wishlist_page
from bot.steamapi import SteamApi

steam = SteamApi()
for slug in ("TeMeR55", "76561198093545625"):
    items, has_more = wishlist_page(slug, steam.session, 1)
    print(slug, "страница 1:", len(items), "дальше:", has_more, items[:2])
