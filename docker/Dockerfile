# Multi-stage build with uv；最終映像不含 uv 本體。
# 參見：https://github.com/astral-sh/uv-docker-example

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1 \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# poetry-dynamic-versioning 需要 git 歷史以計算版本
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY . /app

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked \
    && rm -rf /app/.git


FROM python:3.12-slim-bookworm AS runner

WORKDIR /app

# Keep runtime code, locked environment, and required resources only.
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/javsp /app/javsp
COPY --from=builder /app/config.yml /app/config.yml
COPY --from=builder /app/data /app/data
COPY --from=builder /app/image /app/image
COPY --from=builder /app/LICENSE /app/LICENSE

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

ENTRYPOINT ["javsp"]
# ConfZ CLI 覆寫：scanner.input_directory（舊版 -i 已移除）
CMD ["--oscanner.input_directory", "/video"]
