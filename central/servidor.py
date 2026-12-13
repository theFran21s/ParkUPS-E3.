import argparse
import os
import random
import socket
import threading
import time
from datetime import datetime
import psycopg
from comun.protocolo import enviar_tcp, recibir_tcp, enviar_udp, recibir_udp


def obtener_dsn_db() -> str:
    host = os.getenv("DB_HOST", "db")
    port = os.getenv("DB_PORT", "5432")
    dbname = os.getenv("POSTGRES_DB", "parkups")
    user = os.getenv("POSTGRES_USER", "parkups_user")
    password = os.getenv("POSTGRES_PASSWORD", "parkups_secret_2026")
    return f"host={host} port={port} dbname={dbname} user={user} password={password}"


def guardar_evento_db(dsn: str, registro: dict, resultado: str, motivo: str | None = None) -> None:
    sql = """
    INSERT INTO eventos (garita, zona, movimiento, placa, resultado, motivo, timestamp_evento)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    """
    try:
        with psycopg.connect(dsn, connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    sql,
                    (
                        registro["garita"],
                        registro["zona"],
                        registro["mov"],
                        registro["placa"],
                        resultado,
                        motivo,
                        registro["ts"],
                    ),
                )
            conn.commit()
    except Exception as exc:
        print(f"[DB-ERROR] No se pudo guardar evento en PostgreSQL: {exc}")


def consultar_historial_db(dsn: str, limite: int) -> list[dict]:
    sql = """
    SELECT garita, zona, movimiento, placa, resultado, motivo, timestamp_evento
    FROM eventos
    ORDER BY id DESC
    LIMIT %s
    """
    try:
        with psycopg.connect(dsn, connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (limite,))
                filas = cur.fetchall()
        filas.reverse()
        return [
            {
                "garita": f[0],
                "zona": f[1],
                "mov": f[2],
                "placa": f[3],
                "resultado": f[4],
                "motivo": f[5],
                "ts": f[6],
            }
            for f in filas
        ]
    except Exception as exc:
        print(f"[DB-ERROR] No se pudo leer historial desde PostgreSQL: {exc}")
        return []


class EstadoParkUPS:
    def __init__(self, perdida: float, timeout_garita: float, dsn_db: str):
        self.lock = threading.Lock()
        self.zonas = {
            "A": {"capacidad": 10, "ocupados": 0, "bloqueada": False},
            "B": {"capacidad": 15, "ocupados": 0, "bloqueada": False},
            "C": {"capacidad": 8, "ocupados": 0, "bloqueada": False},
        }
        self.vehiculos_dentro: dict[str, str] = {}
        self.historial: list[dict] = []
        self.garitas: dict[str, dict] = {}
        self.paneles: set[tuple[str, int]] = set()
        self.seq_estado = 0
        self.perdida = perdida
        self.timeout_garita = timeout_garita
        self.dsn_db = dsn_db

    def _snapshot_estado(self) -> dict:
        self.seq_estado += 1
        zonas_info = {}
        for z, d in self.zonas.items():
            zonas_info[z] = {
                "capacidad": d["capacidad"],
                "ocupados": d["ocupados"],
                "libres": d["capacidad"] - d["ocupados"],
                "bloqueada": d["bloqueada"],
            }
        garitas_info = {g: info["estado"] for g, info in self.garitas.items()}
        return {
            "tipo": "ESTADO",
            "seq": self.seq_estado,
            "ts": datetime.now().isoformat(timespec="seconds"),
            "zonas": zonas_info,
            "garitas": garitas_info,
        }

    def difundir_estado(self, udp_sock: socket.socket) -> None:
        with self.lock:
            msg = self._snapshot_estado()
            destinos = list(self.paneles)
        for addr in destinos:
            if self.perdida > 0 and random.random() < self.perdida:
                print(f"[UDP-DROP] Descartado ESTADO seq={msg['seq']} hacia {addr}")
                continue
            try:
                enviar_udp(udp_sock, msg, addr)
            except OSError:
                pass

    def procesar_evento(self, msg: dict, udp_sock: socket.socket) -> dict:
        garita = msg.get("garita", "DESCONOCIDA")
        zona = msg.get("zona", "").upper() or "?"
        mov = msg.get("mov", "").upper() or "?"
        placa = msg.get("placa", "").upper() or "?"
        ts = msg.get("ts") or datetime.now().isoformat(timespec="seconds")
        registro = {"garita": garita, "zona": zona, "mov": mov, "placa": placa, "ts": ts}

        with self.lock:
            if zona not in self.zonas:
                resp = {"tipo": "ERROR", "motivo": f"Zona inválida: {zona}"}
                guardar_evento_db(self.dsn_db, registro, "ERROR", resp["motivo"])
                return resp

            z = self.zonas[zona]
            libres = z["capacidad"] - z["ocupados"]

            if mov == "ENTRADA":
                if z["bloqueada"]:
                    resp = {"tipo": "NACK", "motivo": "ZONA_BLOQUEADA", "zona": zona, "libres": libres}
                    guardar_evento_db(self.dsn_db, registro, "NACK", resp["motivo"])
                    return resp
                if libres <= 0:
                    resp = {"tipo": "NACK", "motivo": "ZONA_LLENA", "zona": zona, "libres": 0}
                    guardar_evento_db(self.dsn_db, registro, "NACK", resp["motivo"])
                    return resp
                if placa in self.vehiculos_dentro:
                    resp = {"tipo": "NACK", "motivo": "VEHICULO_YA_DENTRO", "zona": zona, "libres": libres}
                    guardar_evento_db(self.dsn_db, registro, "NACK", resp["motivo"])
                    return resp
                z["ocupados"] += 1
                self.vehiculos_dentro[placa] = zona
                libres = z["capacidad"] - z["ocupados"]
            elif mov == "SALIDA":
                if placa not in self.vehiculos_dentro or self.vehiculos_dentro[placa] != zona:
                    resp = {"tipo": "NACK", "motivo": "SALIDA_SIN_ENTRADA", "zona": zona, "libres": libres}
                    guardar_evento_db(self.dsn_db, registro, "NACK", resp["motivo"])
                    return resp
                z["ocupados"] = max(0, z["ocupados"] - 1)
                del self.vehiculos_dentro[placa]
                libres = z["capacidad"] - z["ocupados"]
            else:
                resp = {"tipo": "ERROR", "motivo": f"Movimiento inválido: {mov}"}
                guardar_evento_db(self.dsn_db, registro, "ERROR", resp["motivo"])
                return resp

            self.historial.append(registro)
            resp = {"tipo": "ACK", "zona": zona, "mov": mov, "placa": placa, "libres": libres}

        guardar_evento_db(self.dsn_db, registro, "ACK", None)
        print(f"[EVENTO] {garita} | {mov} | placa={placa} | zona={zona} | libres={libres}")
        self.difundir_estado(udp_sock)
        return resp

    def procesar_admin(self, msg: dict, udp_sock: socket.socket) -> dict:
        cmd = msg.get("comando", "").upper()
        zona = msg.get("zona", "").upper()

        with self.lock:
            if cmd == "CONSULTAR":
                if zona:
                    if zona not in self.zonas:
                        return {"tipo": "ERROR", "motivo": "Zona no existe"}
                    d = self.zonas[zona]
                    data = {zona: {**d, "libres": d["capacidad"] - d["ocupados"]}}
                else:
                    data = {
                        z: {**d, "libres": d["capacidad"] - d["ocupados"]}
                        for z, d in self.zonas.items()
                    }
                return {"tipo": "ACK", "datos": data, "garitas": self.garitas}

            if cmd == "CAPACIDAD":
                if zona not in self.zonas:
                    return {"tipo": "ERROR", "motivo": "Zona no existe"}
                nueva = int(msg.get("valor", -1))
                ocupados = self.zonas[zona]["ocupados"]
                if nueva < ocupados:
                    return {"tipo": "NACK", "motivo": f"Capacidad ({nueva}) menor a ocupados ({ocupados})"}
                self.zonas[zona]["capacidad"] = nueva
                resp = {"tipo": "ACK", "motivo": f"Capacidad zona {zona} = {nueva}"}

            elif cmd in ("BLOQUEAR", "DESBLOQUEAR"):
                if zona not in self.zonas:
                    return {"tipo": "ERROR", "motivo": "Zona no existe"}
                self.zonas[zona]["bloqueada"] = cmd == "BLOQUEAR"
                estado_txt = "BLOQUEADA" if cmd == "BLOQUEAR" else "ACTIVA"
                resp = {"tipo": "ACK", "motivo": f"Zona {zona} {estado_txt}"}

            elif cmd == "HISTORIAL":
                n = max(1, int(msg.get("valor", 10)))
                eventos_db = consultar_historial_db(self.dsn_db, n)
                return {"tipo": "ACK", "eventos": eventos_db}

            else:
                return {"tipo": "ERROR", "motivo": f"Comando desconocido: {cmd}"}

        print(f"[ADMIN] {resp['motivo']}")
        self.difundir_estado(udp_sock)
        return resp


def atender_cliente_tcp(conn: socket.socket, addr: tuple[str, int], estado: EstadoParkUPS, udp_sock: socket.socket, modo: str):
    try:
        while True:
            msg = recibir_tcp(conn)
            if modo == "GARITA":
                if msg.get("tipo") != "EVENTO":
                    resp = {"tipo": "ERROR", "motivo": "Se esperaba EVENTO"}
                else:
                    resp = estado.procesar_evento(msg, udp_sock)
            else:
                resp = estado.procesar_admin(msg, udp_sock)
            enviar_tcp(conn, resp)
    except (ConnectionError, OSError):
        pass
    finally:
        conn.close()


def escuchar_tcp(host: str, port: int, estado: EstadoParkUPS, udp_sock: socket.socket, modo: str):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen()
    print(f"[TCP-{modo}] Escuchando en {host}:{port}")
    while True:
        conn, addr = srv.accept()
        threading.Thread(
            target=atender_cliente_tcp,
            args=(conn, addr, estado, udp_sock, modo),
            daemon=True,
        ).start()


def escuchar_udp(udp_sock: socket.socket, estado: EstadoParkUPS):
    while True:
        try:
            msg, addr = recibir_udp(udp_sock)
        except OSError:
            break
        tipo = msg.get("tipo")
        if tipo == "LATIDO":
            gid = msg.get("garita", "DESCONOCIDA")
            zona = msg.get("zona", "?")
            cambio = False
            with estado.lock:
                prev = estado.garitas.get(gid)
                if prev is None or prev["estado"] != "ACTIVA":
                    cambio = True
                estado.garitas[gid] = {"zona": zona, "ultimo_ts": time.time(), "estado": "ACTIVA"}
            if cambio:
                print(f"[LATIDO] Garita {gid} (zona {zona}) -> ACTIVA")
                estado.difundir_estado(udp_sock)

        elif tipo == "SUSCRIBIR":
            with estado.lock:
                estado.paneles.add(addr)
            print(f"[PANEL] Suscrito {addr}")
            estado.difundir_estado(udp_sock)


def vigilar_garitas(estado: EstadoParkUPS, udp_sock: socket.socket):
    while True:
        time.sleep(1.0)
        ahora = time.time()
        cambio = False
        with estado.lock:
            for gid, info in estado.garitas.items():
                if info["estado"] == "ACTIVA" and (ahora - info["ultimo_ts"]) > estado.timeout_garita:
                    info["estado"] = "INACTIVA"
                    cambio = True
                    print(f"[ALERTA] Garita {gid} marcada como INACTIVA")
        if cambio:
            estado.difundir_estado(udp_sock)


def main():
    parser = argparse.ArgumentParser(description="Servidor Central ParkUPS")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port-garitas", type=int, default=5000)
    parser.add_argument("--port-admin", type=int, default=5001)
    parser.add_argument("--port-udp", type=int, default=5002)
    parser.add_argument("--perdida", type=float, default=0.0, help="Probabilidad de pérdida UDP [0..1]")
    parser.add_argument("--timeout-garita", type=float, default=6.0, help="Segundos sin latido para INACTIVA")
    args = parser.parse_args()

    dsn_db = obtener_dsn_db()
    estado = EstadoParkUPS(perdida=args.perdida, timeout_garita=args.timeout_garita, dsn_db=dsn_db)
    udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp_sock.bind((args.host, args.port_udp))
    print(f"[UDP] Escuchando en {args.host}:{args.port_udp} | perdida={args.perdida}")

    threading.Thread(target=escuchar_tcp, args=(args.host, args.port_garitas, estado, udp_sock, "GARITA"), daemon=True).start()
    threading.Thread(target=escuchar_tcp, args=(args.host, args.port_admin, estado, udp_sock, "ADMIN"), daemon=True).start()
    threading.Thread(target=escuchar_udp, args=(udp_sock, estado), daemon=True).start()
    threading.Thread(target=vigilar_garitas, args=(estado, udp_sock), daemon=True).start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[CENTRAL] Servidor detenido.")


if __name__ == "__main__":
    main()
