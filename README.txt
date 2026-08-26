Maria Game Bot
1) Set BOT_TOKEN to your BotFather token.
2) Set WEBHOOK_URL to your Render service URL, e.g. https://maria-game-bot.onrender.com
3) Set WEBHOOK_SECRET to any random secret string.
4) Build: pip install -r requirements.txt
5) Start: gunicorn --worker-class gthread --threads 4 --bind 0.0.0.0:$PORT bot:app_flask
