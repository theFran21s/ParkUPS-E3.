# ParkUPS — Entregable 3

Sistema distribuido **ParkUPS** desplegado con Docker y Docker Compose: base de datos PostgreSQL (`db`), servidor central (`central`), garitas escalables (`garita`), visor (`panel`) y consola administrativa (`admin`).

## Levantar el sistema

```bash
cp .env.example .env
docker compose up -d --build
docker compose ps
docker compose up -d --scale garita=3
python -m admin.consola --host 127.0.0.1 --port 5001 CONSULTAR
python -m admin.consola --host 127.0.0.1 --port 5001 HISTORIAL 10
python -m panel.visor --host 127.0.0.1 --port 6000
docker compose down
```
## Integrantes
- Francesco Rivera
- Lissette Murillo
