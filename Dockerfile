FROM node:22-bookworm-slim AS web
WORKDIR /build
COPY frontend/package*.json frontend/.npmrc ./
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/build_ca; fi; \
    npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000 FRONTEND_DIR=/srv/sunosignal/dist
WORKDIR /srv/sunosignal
COPY backend/requirements.txt .
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi; \
    pip install --no-cache-dir --index-url https://pypi.org/simple -r requirements.txt \
    && useradd --system --uid 10001 --no-create-home sunosignal
COPY --chown=sunosignal:sunosignal backend/app ./app
COPY --chown=sunosignal:sunosignal backend/tests/smoke_live.py ./smoke_live.py
COPY --from=web --chown=sunosignal:sunosignal /build/dist ./dist
USER sunosignal
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\" --workers 1"]
