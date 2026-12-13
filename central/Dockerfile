FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir "psycopg[binary]"

RUN addgroup --system app && adduser --system --ingroup app app

COPY --chown=app:app comun/ ./comun/
COPY --chown=app:app central/ ./central/

USER app

CMD ["sh", "-c", "exec python -m central.servidor --host 0.0.0.0 --port-garitas ${PORT_TCP:-5000} --port-admin ${PORT_ADMIN:-5001} --port-udp ${PORT_UDP:-6000} --perdida ${PERDIDA:-0.0}"]
