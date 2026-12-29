FROM node:24-bookworm-slim AS web
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS app
WORKDIR /app
COPY backend/requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
COPY backend/ /app/
COPY --from=web /build/dist /app/frontend/dist
ENV FRONTEND_DIR=/app/frontend/dist
RUN useradd --create-home --uid 10001 dealforge && chown -R dealforge:dealforge /app
USER dealforge
EXPOSE 8000
CMD ["sh","-c","alembic upgrade head && if [ \"$DEMO_SEED\" = true ]; then python -m dealforge.seed --demo; fi && exec uvicorn dealforge.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --no-access-log"]
