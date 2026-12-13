import argparse
import random
import socket
import string
import threading
import time
from datetime import datetime
from comun.protocolo import enviar_tcp, recibir_tcp, enviar_udp


def generar_placa() -> str:
    letras = "".join(random.choices(string.ascii_uppercase, k=3))
    numeros = f"{random.randint(0, 9999):04d}"
    return f"{letras}-{numeros}"


def bucle_latidos(host: str, port_udp: int, garita: str, zona: str, intervalo: float, stop_event: threading.Event):
    udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    while not stop_event.is_set():
        msg = {
            "tipo": "LATIDO",
            "garita": garita,
            "zona": zona,
            "ts": datetime.now().isoformat(timespec="seconds"),
        }
        try:
            enviar_udp(udp_sock, msg, (host, port_udp))
        except OSError as e:
            print(f"[{garita}] Error enviando LATIDO UDP: {e}")
        stop_event.wait(intervalo)
    udp_sock.close()


def conectar_con_reintentos(host: str, port_tcp: int, garita: str, max_intentos: int = 5) -> socket.socket:
    espera = 1.0
    for intento in range(1, max_intentos + 1):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.connect((host, port_tcp))
            print(f"[{garita}] Conectado por TCP a {host}:{port_tcp}")
            return sock
        except OSError as e:
            print(f"[{garita}] Intento TCP {intento}/{max_intentos} fallido ({e}). Reintentando en {espera:.1f}s...")
            time.sleep(espera)
            espera = min(espera * 2, 8.0)
    raise ConnectionError(f"[{garita}] No se pudo conectar a {host}:{port_tcp}")


def main():
    parser = argparse.ArgumentParser(description="Nodo Garita ParkUPS")
    parser.add_argument("--host", required=True)
    parser.add_argument("--port-tcp", type=int, default=5000)
    parser.add_argument("--port-udp", type=int, default=5002)
    parser.add_argument("--garita", required=True)
    parser.add_argument("--zona", required=True)
    parser.add_argument("--tasa", type=float, default=12.0, help="Eventos por minuto")
    parser.add_argument("--latido", type=float, default=2.0, help="Intervalo de latido UDP (s)")
    parser.add_argument("--modo-llenado", action="store_true", help="Solo envía ENTRADA para probar NACK ZONA_LLENA")
    args = parser.parse_args()

    stop_event = threading.Event()
    threading.Thread(
        target=bucle_latidos,
        args=(args.host, args.port_udp, args.garita, args.zona.upper(), args.latido, stop_event),
        daemon=True,
    ).start()

    placas_activas: list[str] = []
    intervalo_eventos = 60.0 / max(args.tasa, 0.5)
    sock = None

    try:
        while True:
            if sock is None:
                sock = conectar_con_reintentos(args.host, args.port_tcp, args.garita)

            if args.modo_llenado or not placas_activas or random.random() < 0.65:
                mov = "ENTRADA"
                placa = generar_placa()
            else:
                mov = "SALIDA"
                placa = random.choice(placas_activas)

            evento = {
                "tipo": "EVENTO",
                "garita": args.garita,
                "zona": args.zona.upper(),
                "mov": mov,
                "placa": placa,
                "ts": datetime.now().isoformat(timespec="seconds"),
            }

            try:
                enviar_tcp(sock, evento)
                resp = recibir_tcp(sock)
                print(f"[{args.garita}] {mov} {placa} -> {resp}")
                if resp.get("tipo") == "ACK":
                    if mov == "ENTRADA":
                        placas_activas.append(placa)
                    else:
                        placas_activas.remove(placa)
            except (ConnectionError, OSError) as e:
                print(f"[{args.garita}] Conexión TCP perdida ({e}). Reconectando...")
                sock.close()
                sock = None
                continue

            time.sleep(intervalo_eventos)
    except KeyboardInterrupt:
        print(f"\n[{args.garita}] Garita detenida.")
    finally:
        stop_event.set()
        if sock:
            sock.close()


if __name__ == "__main__":
    main()
