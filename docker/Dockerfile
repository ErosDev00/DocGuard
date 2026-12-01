FROM python:3.12-slim
ARG WITH_SPACY=1
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt
# NER statistique optionnel (image plus lourde, meilleure détection des noms/organisations/lieux)
RUN if [ "$WITH_SPACY" = "1" ]; then pip install spacy && python -m spacy download fr_core_news_sm && python -m spacy download en_core_web_sm; fi
COPY backend backend
COPY frontend frontend
RUN useradd -m docguard && mkdir -p /app/storage && chown -R docguard /app/storage
USER docguard
WORKDIR /app/backend
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
