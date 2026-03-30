# =============================================================
# Stage 1: Dependencies
# =============================================================
FROM node:20-alpine AS deps

WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci

# =============================================================
# Stage 2: Build
# =============================================================
FROM node:20-alpine AS builder

WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .

# 빌드 시 환경변수 주입 (NEXT_PUBLIC_* 는 빌드타임에 번들링)
ARG NEXT_PUBLIC_FMS_WS_URL
ARG NEXT_PUBLIC_FMS_API_URL
ENV NEXT_PUBLIC_FMS_WS_URL=$NEXT_PUBLIC_FMS_WS_URL
ENV NEXT_PUBLIC_FMS_API_URL=$NEXT_PUBLIC_FMS_API_URL

RUN npm run build

# =============================================================
# Stage 3: Runtime
# =============================================================
FROM node:20-alpine AS runtime

WORKDIR /app

COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static

EXPOSE 3000

ENV HOSTNAME="0.0.0.0"
CMD ["node", "server.js"]
