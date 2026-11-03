# syntax=docker/dockerfile:1.7
# SSCC web image: React SPA served by unprivileged nginx, proxying /api and /health to the API.
# Build from the repository root:
#   docker build -f frontend/Dockerfile -t sscc-web .
# Runtime configuration:
#   SSCC_API_UPSTREAM  full URL of the API, e.g. http://api:8000 (compose) or https://<api internal fqdn> (Azure)

FROM node:22-alpine AS build
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime
# The official entrypoint renders /etc/nginx/templates/*.template with envsubst (defined variables only),
# so nginx's own $variables are left untouched.
COPY frontend/nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /src/dist /usr/share/nginx/html
ENV SSCC_API_UPSTREAM=http://api:8000 \
    NGINX_ENVSUBST_FILTER=^SSCC_
USER 101
EXPOSE 8080
