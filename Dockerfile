# ---- stage 1: build SPA ----
FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# ---- stage 2: backend ----
# Layout decision: the backend source is copied to /app/backend (not just
# installed into site-packages) and the SPA build lands at /app/frontend/dist.
# main.py resolves the SPA dir as <this-file's-dir>/../../frontend/dist, so we
# run uvicorn with --app-dir backend, which uvicorn puts at the FRONT of
# sys.path. That makes /app/backend/tastearr/main.py the module that actually
# gets imported (shadowing the copy pip installed into site-packages), so
# __file__ resolves under /app/backend/tastearr and ../../frontend/dist
# correctly points at /app/frontend/dist. `pip install .` still runs (and
# still needs the [build-system] table in pyproject.toml) so all runtime
# dependencies declared in pyproject.toml get installed.
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY backend/ ./backend/
RUN pip install --no-cache-dir .
COPY --from=frontend /app/frontend/dist ./frontend/dist
ENV DB_PATH=/data/tastearr.db PORT=8000
VOLUME ["/data"]
EXPOSE 8000
CMD ["uvicorn", "tastearr.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "backend"]
