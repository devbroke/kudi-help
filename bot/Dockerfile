FROM python:3.13-slim
WORKDIR /app
COPY bot/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot/straylink_bot ./straylink_bot
COPY data ./data
ENV DATA_DIR=/app/data PYTHONUNBUFFERED=1
# Без root и без записи на диск: боту нечего сохранять.
USER nobody
CMD ["python", "-m", "straylink_bot.main"]
