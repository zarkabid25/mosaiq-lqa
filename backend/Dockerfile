# Stage 1: Base build stage
FROM python:3.13-slim AS builder
# Set the working directory (creates /app automatically)
WORKDIR /app

# Set environment variables to optimize Python
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install build dependencies
RUN apt-get update && apt-get install -y \
   libsqlite3-dev build-essential \
   libpq-dev \
#    libmagic1 \
#    libmagic-dev \
   && rm -rf /var/lib/apt/lists/*

# Upgrade pip and install dependencies
RUN pip install --upgrade pip
# Copy the requirements file first (better caching)
COPY requirements.txt /app/
# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Stage 2: Production stage
FROM python:3.13-slim
RUN useradd -m -r appuser && \
  mkdir /app && \
  chown -R appuser /app
# Copy the Python dependencies from the builder stage
COPY --from=builder /usr/local/lib/python3.13/site-packages/ /usr/local/lib/python3.13/site-packages/
COPY --from=builder /usr/local/bin/ /usr/local/bin/
# Set the working directory
WORKDIR /app
# Copy application code
COPY --chown=appuser:appuser . .

# Collect static files
# RUN python manage.py collectstatic --noinput
# RUN python manage.py makemigrations --noinput
# RUN python manage.py migrate --noinput
# COPY db.sqlite3 /app/db.sqlite3

RUN chmod +x /app/*.sh

# Set environment variables to optimize Python
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app"

EXPOSE 8000

