FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1

RUN addgroup --system app && adduser --system --ingroup app app

COPY --chown=app:app comun/ ./comun/
COPY --chown=app:app garita/ ./garita/

USER app

CMD ["sh", "-c", "exec python -m garita.simulador --host ${CENTRAL_HOST:-central} --port-tcp ${PORT_TCP:-5000} --port-udp ${PORT_UDP:-6000} --garita ${GARITA_ID:-$HOSTNAME} --zona ${ZONA:-B} --tasa ${TASA:-20}"]
