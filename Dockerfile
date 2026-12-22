# One image for every MarketLens service; each service picks its entrypoint with a command.
# Base images are pinned by digest (multi-arch index) so builds are reproducible.

FROM python:3.12-slim@sha256:dddfd7e07f9d15aeeca61529320492139d21cac7f0070c00609243e51e4e0016 AS builder

COPY --from=ghcr.io/astral-sh/uv:0.11.29@sha256:eb2843a1e56fd9e30c7276ce1a52cba86e64c7b385f5e3279a0e08e02dd058fc /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Dependencies first, so editing source does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# --no-editable: the runtime stage gets only the virtualenv, so the project must live in it
# rather than be a .pth pointer back to /app/src.
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable


FROM python:3.12-slim@sha256:dddfd7e07f9d15aeeca61529320492139d21cac7f0070c00609243e51e4e0016 AS runtime

# A new volume mounted on /data/raw takes the owner of this folder; without it, it belongs to root and
# the workers of a release cannot write to it (docker-compose.prod.yml).
RUN useradd --system --uid 10001 --user-group --no-create-home app \
    && install -d -o app -g app /data/raw

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

COPY --from=builder /app/.venv /app/.venv
# The company sync reads config/universe.yaml, found at the default path relative to /app.
COPY config /app/config
# The migrations, so a release can run `alembic upgrade head` in a one-off container of this image
# (docs/specs/launch.md 3); alembic.ini finds them next to itself.
COPY alembic.ini /app/alembic.ini
COPY alembic /app/alembic

USER app
WORKDIR /app

EXPOSE 8000

# Default entrypoint is the API. Configuration comes from environment variables at run time;
# nothing secret is baked into the image. --no-proxy-headers: uvicorn would otherwise replace the
# client address by itself for some callers; `client_ip` (api/rate_limit.py) is the one place.
CMD ["uvicorn", "marketlens.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
