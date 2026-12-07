"""Где steamid и где данные игр."""
from bot.steamapi import SteamApi

steam = SteamApi()
r = steam.session.get("https://steamcommunity.com/id/TeMeR55/", timeout=30)
text = r.text
i = text.find("76561198093545625")
print("steamid в профиле:", repr(text[i - 100:i + 80]))

r2 = steam.session.get("https://steamcommunity.com/profiles/76561198093545625/games", timeout=30)
body = r2.text
for marker in ("rgGames", "PlayTime", "game_", "data-appid", "app/"):
    j = body.find(marker)
    print(marker, ":", j, repr(body[j - 60:j + 100]) if j > 0 else "-")
