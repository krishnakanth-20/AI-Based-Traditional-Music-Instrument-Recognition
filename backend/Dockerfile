FROM python:3.13-slim-bookworm AS dependencies
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY backend/requirements.txt /tmp/backend-requirements.txt
COPY ml/requirements.txt /tmp/ml-requirements.txt
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu 'torch==2.15.0+cpu' \
    && pip install --no-cache-dir -r /tmp/backend-requirements.txt -r /tmp/ml-requirements.txt \
    && pip check

FROM python:3.13-slim-bookworm
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    HOME=/tmp NUMBA_CACHE_DIR=/tmp/numba \
    HF_HOME=/tmp/huggingface HF_HUB_DISABLE_TELEMETRY=1 \
    MPLCONFIGDIR=/tmp/matplotlib IMAGEIO_FFMPEG_EXE=/usr/bin/ffmpeg
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libpq5 libsndfile1 libgomp1 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 raga \
    && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /tmp raga \
    && install -d -m 0750 -o raga -g raga /app/data/private-audio /app/data/private-dataset \
        /app/data/pretrained /app/data/learning-media /app/data/mail \
    && for directory in /app/data/*; do install -m 0640 -o raga -g raga /dev/null "$directory/.keep"; done
WORKDIR /app
COPY --from=dependencies /opt/venv /opt/venv
COPY backend backend
COPY audio audio
COPY ml ml
COPY workers workers
COPY database database
COPY alembic.ini ./
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
