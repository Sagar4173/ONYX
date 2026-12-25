FROM node:22-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json ./

RUN npm ci --no-audit --no-fund

COPY . .

# Production build configuration. Defaults match the same-origin nginx
# deployment, so existing callers that pass no build arguments are unchanged.
ARG VITE_API_URL=/api
ARG VITE_WS_URL=
ARG VITE_APP_NAME="ONYX Security Intelligence Platform"
ARG VITE_ENVIRONMENT=production
ENV VITE_API_URL=$VITE_API_URL \
    VITE_WS_URL=$VITE_WS_URL \
    VITE_APP_NAME=$VITE_APP_NAME \
    VITE_ENVIRONMENT=$VITE_ENVIRONMENT

RUN npm run build

FROM nginx:1.27-alpine AS runner

COPY --from=builder --chown=nginx:nginx /app/dist /usr/share/nginx/html

COPY --chown=nginx:nginx nginx.conf /etc/nginx/conf.d/default.conf

RUN touch /var/run/nginx.pid && \
    chown -R nginx:nginx /var/cache/nginx /etc/nginx/conf.d /var/run/nginx.pid

USER nginx

EXPOSE 80

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD wget -qO- http://127.0.0.1/health >/dev/null 2>&1 || exit 1

CMD ["nginx", "-g", "daemon off;"]