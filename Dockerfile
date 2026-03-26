FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg nodejs npm curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir fastapi uvicorn yt-dlp

COPY main.py /app/

# yt-dlp 최신 버전 보장
RUN pip install --no-cache-dir --upgrade yt-dlp

EXPOSE 8001

CMD uvicorn main:app --host 0.0.0.0 --port ${PORT:-8001}
