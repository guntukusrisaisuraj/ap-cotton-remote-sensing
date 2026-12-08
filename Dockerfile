# Multi-stage production Dockerfile for Google Cloud Run
# Stage 1: Build React/Vite/Leaflet frontend
FROM node:20-alpine AS frontend-builder
WORKDIR /app/web_app
COPY web_app/package*.json ./
RUN npm ci
COPY web_app/ ./
RUN npm run build

# Stage 2: Python Geospatial Starlette/Uvicorn runtime
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive \
    PORT=8080

WORKDIR /app

# Install system dependencies including GDAL, PROJ, and libpq
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgdal-dev \
    gdal-bin \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies
COPY deployment/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend and data files
COPY backend_api /app/backend_api
COPY prototype_v1 /app/prototype_v1
COPY dashboard /app/dashboard

# Copy built frontend assets to web_app/dist
COPY --from=frontend-builder /app/web_app/dist /app/web_app/dist

# Set permissions
RUN useradd -m appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8080

CMD ["python", "-m", "uvicorn", "backend_api.server:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "2"]
