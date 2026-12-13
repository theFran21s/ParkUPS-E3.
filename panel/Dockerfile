FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1

RUN addgroup --system app && adduser --system --ingroup app app

COPY --chown=app:app comun/ ./comun/
COPY --chown=app:app panel/ ./panel/

USER app

CMD ["sh", "-c", "exec python -m panel.visor --host ${CENTRAL_HOST:-central} --port-udp ${PORT_UDP:-6000} --nombre ${PANEL_NOMBRE:-PANEL-1}"]
