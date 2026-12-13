FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1

RUN addgroup --system app && adduser --system --ingroup app app

COPY --chown=app:app comun/ ./comun/
COPY --chown=app:app admin/ ./admin/

USER app

CMD ["sh", "-c", "exec python -m admin.consola --host ${CENTRAL_HOST:-central} --port-admin ${PORT_ADMIN:-5001}"]
