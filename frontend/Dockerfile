# syntax=docker/dockerfile:1
FROM node:26.13.1-slim AS build
# Mesma versão do "packageManager" do package.json
RUN npm install -g pnpm@12.18.0
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
# Públicos (o DSN vai no JavaScript). O token é secret de build: nunca `ARG` nem `ENV`.
ARG VITE_SENTRY_DSN
ARG VITE_RELEASE
ARG SENTRY_ORG
ARG SENTRY_PROJECT
RUN --mount=type=secret,id=sentry_auth_token,env=SENTRY_AUTH_TOKEN \
    pnpm build && find dist -name '*.map' -delete

FROM caddy:2.11.9-alpine
LABEL org.opencontainers.image.source="https://github.com/sgabriel-santos/vocabulary-builder"
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
EXPOSE 80
