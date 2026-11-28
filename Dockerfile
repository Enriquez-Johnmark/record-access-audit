# The public demo's image (audit.johnmark.tech). Built by GitHub Actions
# (.github/workflows/image.yml), never on the server.
FROM node:22-bookworm-slim AS web
ENV CI=true
RUN corepack enable
WORKDIR /app/web
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

FROM python:3.13-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
COPY --from=web /app/web/dist web/dist
RUN uv sync --frozen --no-dev
RUN useradd --system --uid 10001 app && chown -R app /app
USER app
ENV BIND_ADDR=0.0.0.0:3000 FHIR_URL=http://127.0.0.1:8080/fhir
EXPOSE 3000
ENTRYPOINT ["deploy/start.sh"]
