FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --timeout 300 --retries 5 -r requirements.txt
COPY app.py db.py models.py telegram_bot.py ui.py ./
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
