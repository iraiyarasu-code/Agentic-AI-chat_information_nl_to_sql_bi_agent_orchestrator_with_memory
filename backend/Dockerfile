# Backend Dockerfile
FROM python:3.10

# Install system deps and ODBC Driver 18 for SQL Server
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl gnupg apt-transport-https ca-certificates unixodbc unixodbc-dev \
    && rm -rf /var/lib/apt/lists/*

# Add Microsoft repository and install msodbcsql18
RUN set -eux; \
    curl https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor > /usr/share/keyrings/microsoft.gpg; \
    echo "deb [signed-by=/usr/share/keyrings/microsoft.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" > /etc/apt/sources.list.d/microsoft.list; \
    apt-get update; \
    ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18; \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements first and install (layer caching)
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Copy the rest of the backend code
COPY . /app

# Ensure scripts are executable
RUN chmod +x /app/start.sh || true && chmod +x /app/scripts/reindex_kb.sh || true

EXPOSE 8000

CMD ["./start.sh"]
