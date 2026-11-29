FROM python:3.14.8-slim-bookworm AS build
WORKDIR /opt/nutmegs
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN --mount=type=secret,id=build_ca,target=/etc/ssl/certs/ca-certificates.crt \
    python -m pip install --no-cache-dir uv==0.12.23
COPY pyproject.toml uv.lock .python-version ./
ARG PROFILE=web
RUN --mount=type=secret,id=build_ca,target=/etc/ssl/certs/ca-certificates.crt \
    export UV_SYSTEM_CERTS=true; \
    case "$PROFILE" in \
      web) uv sync --locked --no-dev ;; \
      worker) uv sync --locked --only-group jobs ;; \
      *) exit 2 ;; \
    esac

FROM python:3.14.8-slim-bookworm
WORKDIR /opt/nutmegs
ENV PATH="/opt/nutmegs/.venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.production
COPY --from=build /opt/nutmegs/.venv ./.venv
COPY . ./
RUN chmod -R a+rX api config domains integrations nutmegs && chmod 644 manage.py
ARG PROFILE=web
ENV GREENFIELD_IMAGE_ROLE=${PROFILE}
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "config.runtime"]
