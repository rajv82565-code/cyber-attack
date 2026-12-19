FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock* ./
RUN uv sync --no-install-project
COPY . .
RUN useradd --create-home sentinel && mkdir -p /var/lib/sentinelmesh/uploads \
    && chown -R sentinel /var/lib/sentinelmesh /app
USER sentinel
EXPOSE 8000
