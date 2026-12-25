# Hermes' support profile for the firm's customers: its Telegram account (bridge.py), its Instagram Direct (instagram.py)
# and the Celery workers that write the answers (tasks.py). One image, built by docker compose.
FROM python:3.12-slim
# ffmpeg: a video a customer sends (a Reels, a post, a clip) is shown to the model as a few frames and its speech
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir --root-user-action=ignore "telethon>=1.46,<2" "celery[redis]>=5.5,<5.7" tzdata
WORKDIR /app
# the `celery` command starts from /usr/local/bin: without this a worker finds /app's modules only while it loads tasks.py
ENV PYTHONPATH=/app
COPY *.py /app/
CMD ["python", "-u", "/app/bridge.py"]
