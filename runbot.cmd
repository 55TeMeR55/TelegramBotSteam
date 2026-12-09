@echo off
cd /d C:\Users\TeMeR\Documents\GitHub\TelegramBotSteam
set CRAWL_PAGES=40
.venv\Scripts\python.exe -X utf8 main.py --loop --interval 30 --log bot.log