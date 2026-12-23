FROM python:3.12-slim

WORKDIR /app
COPY app.py brain.py booking.py images.py menus.py knowledge.md ./
COPY assets ./assets

RUN mkdir -p /app/data

ENV PORT=8000 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    REQUIRE_SIGNATURE=1 \
    TIMEZONE=Asia/Kolkata

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["python3", "-u", "app.py", "serve"]
