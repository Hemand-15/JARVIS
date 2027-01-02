# A hosted JARVIS for phones that open it in the browser (any phone, including iPhone).
FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends espeak-ng fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-cloud.txt .
RUN pip install --no-cache-dir -r requirements-cloud.txt
COPY jarvis ./jarvis
COPY web ./web
COPY serve.py .
ENV JARVIS_MODE=cloud JARVIS_HOST=0.0.0.0 JARVIS_DATA_DIR=/data PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8765
CMD ["python", "serve.py"]
