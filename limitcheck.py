"""Где Steam прекращает отдавать страницы при переборе."""
from bot.steamapi import SteamApi

steam = SteamApi()
for start in [725, 750, 800, 1000, 2000, 5000, 10000, 20000]:
    cards = steam.search_cards(start, sort_by="Name_ASC")
    print("start", start, "карточек:", len(cards),
          cards[0]["title"] if cards else "-", cards[0]["released"] if cards else "-")
