cp /mnt/c/Users/TeMeR/Documents/GitHub/TelegramBotSteam/.env ~/steambot/.env
cd ~/steambot
python3 -c "import os; print('token len', len(open('.env').read()))"
python3 main.py --once 2>&1 | tail -4
