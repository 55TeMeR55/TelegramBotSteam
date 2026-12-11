# ТЗ: перенос бота Steam на виртуальную машину Hyper-V (сервер 192.168.1.149)

## Статус: ВЫПОЛНЕНО (11.12.2026)

Фактическая конфигурация:
- VM `steambot` на Hyper-V сервера 192.168.1.149: Ubuntu 24.04.5 LTS,
  IP **192.168.1.240**, пользователь `steambot` (sudo без пароля), SSH по ключу.
- Бот развёрнут в `/opt/steambot` (код без .git, venv из wheels), systemd-юнит
  `steambot.service` (`Restart=always`, `CRAWL_PAGES=40`, `--loop --interval 30`).
- Сеть из VM проверена: Telegram доступен (302 на bot-API), Steam 200, GOG 200.
- Локальный бот на рабочем ПК остановлен, автозапуск (`SteamBot.vbs`) отсутствует.
- Состояния двух линеек слиты 11.12.2026 (sent/seen/wishlist/lists — объединение,
  sent_names и msg_ids дополнены, update_offset — максимум); копия состояния VM
  до слияния: `/opt/steambot/state/state.json.premerge`.
- Исправлена пагинация каталога GOG (API листает `page`, игнорирует `offset`),
  commit `b2ca818`; GOG-кэш на VM сброшен и накопится заново с первой страницы.

Исходное ТЗ ниже — сохранено для справки.

## 1. Цель

Перенести Telegram-бота `@SteamWatch55_bot` (репозиторий
`https://github.com/55TeMeR55/TelegramBotSteam`) с текущего ПК в Linux-VM на
Hyper-V сервера **192.168.1.149** (Windows Server 2025), чтобы бот работал
непрерывно независимо от включения ПК.

## 2. Исходные данные (проверено 10.12.2026)

| Что | Значение |
|---|---|
| Сервер | 192.168.1.149, пингуется с рабочего ПК |
| Открытые порты сервера | 22 (SSH), 5985 (WinRM), 3389 (RDP), 135, 445 |
| Роль Hyper-V | установлена |
| Папки на сервере | `Config`, `Imag` (образы), `Vm` (диски VM) |
| Текущий бот | работает локально на ПК в цикле (`--loop --interval 30`) |
| Состояние бота | `state/state.json` (списки пользователей, отметки отправленного, кэш GOG) |

## 3. Доступы, которые нужны

### 3.1. Хост 192.168.1.149 (обязательно)

Любой из способов:

**A. Ключ SSH (рекомендуется).** Публичный ключ уже сгенерирован:

```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIC6SwoaAT+Fddhy6xg6WjDuGTHa4fc8pg7c8zy/JZUsJ steambot-deploy
```

Добавить его в `C:\ProgramData\ssh\administrators_authorized_keys` (если
вход под админом) или в `%USERPROFILE%\.ssh\authorized_keys` (обычный
пользователь). Формат строки: `keys`-файл для админов требует SID в начале —
проще всего в PowerShell от админа:

```powershell
Add-Content -Path "$env:ProgramData\ssh\administrators_authorized_keys" `
  -Value "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIC6SwoaAT+Fddhy6xg6WjDuGTHa4fc8pg7c8zy/JZUsJ steambot-deploy"
icacls "$env:ProgramData\ssh\administrators_authorized_keys" /inheritance:r /grant "Administrators:F" /grant "SYSTEM:F"
```

**B. Логин+пароль.** Прислать учётку с правами администратора (лучше отдельную,
например `botadmin`); после переноса пароль сменить или учётку удалить.

### 3.2. Виртуалка с Linux (нужна после её создания)

Варианты (достаточно любого):

- **Через хост (рекомендуется):** я захожу на VM сам через
  `Enter-PSSession -VMName <имя> -Credential ...` (PowerShell Direct) или
  `ssh` с хоста на IP виртуалки. Тогда отдельно открывать VM не нужно.
- **Напрямую с рабочего ПК:** на VM должен быть установлен `openssh-server`,
  VM — во внешнем виртуальном коммутаторе (External Switch) с IP из локальной
  сети, и тот же публичный ключ (или логин+пароль) в `~/.ssh/authorized_keys`.

## 4. Этапы работ

### Этап 1. Инвентаризация хоста
1. Подключение к 192.168.1.149.
2. `Get-VM` — есть ли уже Linux-VM; список папок `Config/Imag/Vm`.
3. Проверка Free Space на диске с папкой `Vm` (нужно ≥ 40 ГБ).

### Этап 2. Создание VM
Если Linux-VM ещё нет:
1. Образ: Ubuntu Server 24.04 LTS (если в `Imag` нетsuitable ISO — скачать).
2. Параметры VM: имя `steambot`, 2 vCPU, 4 ГБ RAM (dynamic), диск 32 ГБ,
   External Virtual Switch, generation 2.
3. Бесконфигураемая установка: seed-ISO (cloud-init/autoinstall) с пользователем
   `steambot`, включённым SSH, автообновлением безопасности. Ручные клики по
   установщику не нужны.

### Этап 3. Настройка VM
1. `apt update && apt upgrade -y`.
2. Python 3.12 + venv, git.
3. Проверка сети VM: `curl -s https://api.telegram.org` и `store.steampowered.com`
   **КРИТИЧНО**: на рабочем ПК Telegram был доступен только с хоста Windows.
   Если из VM Telegram недоступен — бот ставится на хост сервера (этап 3'.).

### Этап 3'. План Б (если Telegram из VM заблокирован)
Бот запускается процессом на хосте 192.168.1.149 (Windows), VM остаётся для
других задач. Код и автозапуск те же.

### Этап 4. Развёртывание бота
1. `git clone https://github.com/55TeMeR55/TelegramBotSteam /opt/steambot`.
2. Файл `.env` (не в git):
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID=1126687231`
   - `STEAM_API_KEY`
   - `BOT_ENCRYPTION_KEY`
3. Перенос состояния: скопировать `state/state.json` с рабочего ПК в VM
   (иначе бот снова пришлёт все уже отправленные игры).
4. systemd-юнит `steambot.service`: `ExecStart=/opt/steambot/.venv/bin/python
   main.py --loop --interval 30 --log bot.log`, `Restart=always`,
   `WantedBy=multi-user.target`.
5. `systemctl enable --now steambot`.

### Этап 5. Переключение
1. Проверка: в логе VM циклы, `GOG catalog: +N titles`, отправка сообщений.
2. Остановить локального бота на рабочем ПК и убрать `SteamBot.vbs` из
   автозагрузки (чтобы не было двух обработчиков getUpdates).
3. Отправить боту `/start` и `/status` из Telegram — получить меню и настройки.

### Этап 6. Откат (если нужно)
Запустить `runbot.cmd` на ПК обратно; VM-сервис остановить
(`systemctl stop steambot`).

## 5. Критерии приёмки

- [ ] Бот отвечает на `/start` меню с кнопками и языком.
- [ ] Циклы в логу VM идут каждые ~30 с после окончания цикла, ошибок нет.
- [ ] После перезагрузки сервера и VM бот поднимается сам (systemd).
- [ ] Локальный бот на ПК остановлен, автозапуск убран.
- [ ] Уже отправленные игры не пришли повторно (state перенесён).

## 6. Риски

| Риск | Митигация |
|---|---|
| Telegram недоступен из VM | План Б: бот на хосте сервера |
| Нет ISO Ubuntu в `Imag` | Скачать с ubuntu.com во время работ |
| Двойная обработка getUpdates при переключении | Сначала остановить ПК-бота, потом запускать VM-бота |
| Потеря state при неаккуратном переносе | Копия `state.json` сохраняется на ПК до приёмки |
