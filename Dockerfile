FROM node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 AS store-build
ENV NEXT_TELEMETRY_DISABLED=1 CI=1
WORKDIR /web-store
COPY web-store/package.json web-store/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web-store/ ./
RUN npm run build && npm run build:internal --if-present
WORKDIR /src/web-homepage
COPY web-homepage/package.json web-homepage/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web-homepage/ ./
RUN npm run typecheck && npm run build

FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258 AS build
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt /app/requirements.txt
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY build.py manage.py /app/
COPY src /app/src
COPY assets /app/assets
COPY install /app/install
COPY backend /app/backend
COPY --from=store-build /web-store/out /app/web-store/out
COPY --from=store-build /web-store/out-internal /app/web-store/out-internal
COPY --from=store-build /src/web-homepage/out /app/web-homepage/out
RUN python build.py --release && SAGE_ENV=test /opt/venv/bin/python manage.py collectstatic --noinput

FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258 AS app
ENV PATH=/opt/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --gid 10001 sage && useradd --uid 10001 --gid sage --no-create-home sage && mkdir /app/media /app/store-files && chown sage:sage /app/media /app/store-files && chmod 700 /app/media /app/store-files
COPY --from=build /opt/venv /opt/venv
COPY --from=build /app/backend /app/backend
COPY --from=build /app/manage.py /app/manage.py
COPY --from=build /app/src/pages/billing-catalog.json /app/src/pages/billing-catalog.json
COPY drafts/restricted-deploy/docker-entrypoint.py drafts/restricted-deploy/docker-gunicorn.conf.py drafts/restricted-deploy/egress_proxy.py /app/deploy/
RUN chmod -R a+rX /app/backend /app/manage.py /app/src /app/deploy
USER 10001:10001
ENTRYPOINT ["python", "/app/deploy/docker-entrypoint.py"]
CMD ["gunicorn", "backend.wsgi:application", "--config", "/app/deploy/docker-gunicorn.conf.py"]

FROM nginx:1.28-alpine@sha256:a8b39bd9cf0f83869a2162827a0caf6137ddf759d50a171451b335cecc87d236 AS web
COPY --from=build /app/dist /srv/sage/dist
COPY --from=build /app/tmp/admin-static /srv/sage/static
COPY drafts/restricted-deploy/docker-nginx.conf /etc/nginx/nginx.conf
COPY --chmod=0555 drafts/restricted-deploy/sage-nginx-entrypoint.sh /usr/local/bin/sage-nginx-entrypoint
USER 101:101
ENTRYPOINT ["/usr/local/bin/sage-nginx-entrypoint"]
CMD ["-g", "daemon off;"]
