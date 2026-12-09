cd ~/steambot
ls -la
pgrep -af "main.py" | head -3
python3 main.py --once 2>&1 | head -20
