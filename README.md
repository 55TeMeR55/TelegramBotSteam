# Steam-бот: ремастеры, ремейки и старые игры → Telegram

Бот следит за Steam-стором и пишет в Telegram, когда появляется
ремастер/ремейк старой игры, старая игра, впервые попавшая в Steam,
а также новости и скидки по играм из твоего списка слежения.
Работает на GitHub Actions по расписанию — сервер не нужен.

## Что бот умеет

1. **Новые карточки Steam.** Каждым запуском смотрит страницы стора,
   отсортированные по дате релиза, свежие релизы на главной, теги
   `Remake` / `Classic` / `Nostalgia` и поиск по словам
   `remaster`, `remake`, `collection` и т.п. Новые appid, которых бот
   раньше не видел, проверяет по фильтрам.
2. **Фильтры** (`config.json`): возраст релиза (`min_age_years`),
   жанры, ключевые слова ремастеров, чёрный список (гайды, саундтреки,
   DLC-мусор), цена, DLC, free-to-play.
3. **Список слежения** (`watched_appids` / `watched_searches`): новости
   игры (RSS Steam) и изменения цен/скидок.
4. **Дедупликация**: состояние лежит в `state/state.json`, GitHub Actions
   коммитит его после каждого цикла, поэтому одно и то же событие бот
   не повторит.

Ограничение, о котором стоит знать: публичного списка всех приложений
Steam больше нет (`ISteamApps/GetAppList` закрыт, новый
`IStoreService/GetAppList` требует ключа разработчика), поэтому «старые
игры впервые в Steam» бот ловит по свежим страницам стора и тегам —
ремастеры/ремейки/классика, вышедшие недавно, он находит надёжно.

## Настройка Telegram

1. Заведи бота у [@BotFather](https://t.me/BotFather) → получи токен.
2. Напиши этому боту любое сообщение.
3. Узнай свой chat id: открой
   `https://api.telegram.org/bot<токен>/getUpdates` и посмотри
   `chat.id` (или напиши [@userinfobot](https://t.me/userinfobot)).

## Локальный запуск

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env    # и впиши токен + chat id
python main.py --probe 4200960 440        # проверить фильтры на своих играх
python main.py --seed                     # записать baseline
python main.py --once --dry-run           # цикл без отправки
python main.py --once                     # цикл с отправкой
```

## GitHub Actions

1. Создай репозиторий и запуши этот код.
2. В Settings → Secrets and variables → Actions добавь:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
3. Workflow (`/.github/workflows/steam-bot.yml`) запускается каждые
   30 минут, исполняет `python main.py --once` и коммитит состояние
   обратно в репозиторий (нужен permission `contents: write`, он уже
   прописан). Первый запуск только записывает baseline, дальше —
   уведомления.
4. Кнопка "Run workflow" (Run workflow) позволяет запустить вне расписания.

## Список слежения

В `config.json`:

```json
"watched_appids": [2320, 866570],
"watched_searches": ["System Shock 2", "Diablo"]
```

`watched_searches` бот превращает в appid через поиск стора и запоминает.
По этим играм бот присылает новости и сообщает о скидках.

## Настройки (`config.json`)

| ключ | смысл |
|---|---|
| `min_age_years` | возраст релиза, после которого игра считается «старой» |
| `scan_pages` | сколько страниц «по дате релиза» смотреть за цикл |
| `tag_scan_pages` | страниц по тегам Remake/Classic/Nostalgia |
| `term_scan_pages` | страниц поиска по словам-ремастерам |
| `remake_tag_ids` | steam-теги: 5708 = Remake, 1693 = Classic, 14720 = Nostalgia |
| `search_terms` | слова для поиска ремастеров |
| `remaster_keywords` | слова в названии, по которым бот помечает ремастер |
| `blacklist_keywords` | что игнорировать (гайды, саундтреки, наборы) |
| `interest_genres` / `exclude_genres` | жанровый фильтр |
| `include_dlc`, `include_free`, `max_price_usd` | цена/тип карточки |
| `max_details_per_run` | сколько карточек разбирать за цикл (лимит времени Actions) |
| `max_messages_per_run` | сколько сообщений слать за цикл |

## Переменные окружения

`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `STEAM_LANG` (english/russian),
`STEAM_CC` (US/ru — валюта в ценах).
