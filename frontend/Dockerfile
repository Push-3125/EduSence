# ==============================================================================
# Multi-stage Dockerfile for EduSense Vue 3 Frontend (Node 22 + Nginx Alpine)
# ==============================================================================

# Stage 1: Install dependencies and build production bundle
FROM node:22-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --legacy-peer-deps

COPY . .

# Leave VITE_API_BASE_URL empty by default so browser requests use same-origin /api/v1/* via Nginx proxy
ARG VITE_API_BASE_URL=""
ARG VITE_USE_MOCK=false
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
ENV VITE_USE_MOCK=${VITE_USE_MOCK}

RUN npm run build

# Stage 2: Serve static Vue 3 SPA assets with Nginx
FROM nginx:alpine AS runner

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:80/ || exit 1

CMD ["nginx", "-g", "daemon off;"]
