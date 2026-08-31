FROM node:22-bookworm-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CODEX_HOME=/var/lib/galo/data/codex

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-minimal git ca-certificates \
    && npm install --global @openai/codex@0.151.0 \
    && apt-get purge -y --auto-remove npm \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin galo \
    && mkdir -p /var/lib/galo/data \
    && chown -R galo:galo /var/lib/galo

WORKDIR /opt/galo/backend
COPY backend/ ./
RUN chown -R galo:galo /opt/galo

USER galo
EXPOSE 8787
VOLUME ["/var/lib/galo/data"]

CMD ["python3", "app.py", "--host", "0.0.0.0", "--port", "8787"]