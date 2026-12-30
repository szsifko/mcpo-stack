# Headless Chromium render service for JS-heavy pages.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        wget ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir fastapi "uvicorn[standard]" playwright==1.49.1

RUN python -m playwright install --with-deps chromium

WORKDIR /app
COPY app.py /app/app.py

EXPOSE 8012
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8012"]