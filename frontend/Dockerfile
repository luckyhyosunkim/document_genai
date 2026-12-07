FROM node:24-bookworm-slim AS build
WORKDIR /app

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN corepack enable && pnpm install --frozen-lockfile

COPY tsconfig*.json vite.config.ts index.html ./
COPY public ./public
COPY src ./src

ARG VITE_API_BASE_URL
ARG VITE_SUPABASE_URL
# Supabase's anon key is public and ships in the browser bundle.
ARG VITE_SUPABASE_ANON_KEY
RUN : "${VITE_API_BASE_URL:?VITE_API_BASE_URL is required}" \
      "${VITE_SUPABASE_URL:?VITE_SUPABASE_URL is required}" \
      "${VITE_SUPABASE_ANON_KEY:?VITE_SUPABASE_ANON_KEY is required}" \
    && pnpm build

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
