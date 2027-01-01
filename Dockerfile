FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    XDG_CONFIG_HOME=/config \
    XDG_DATA_HOME=/data

WORKDIR /app
COPY pyproject.toml setup.py README.md LICENSE requirements.txt ./
COPY fantiadl/ ./fantiadl/

RUN pip install --no-cache-dir .

VOLUME ["/downloads", "/config", "/data"]
WORKDIR /downloads

ENTRYPOINT ["fantiadl-next"]
CMD ["--help"]
