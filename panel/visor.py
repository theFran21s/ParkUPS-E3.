import argparse
import os
import socket
import threading
import time
from comun.protocolo import enviar_udp, recibir_udp


def suscribir_periodico(sock: socket.socket, addr: tuple[str, int], nombre: str, stop_event: threading.Event):
    while not stop_event.is_set():
        try:
            enviar_udp(sock, {"tipo": "SUSCRIBIR", "panel": nombre}, addr)
        except OSError:
            pass
        stop_event.wait(5.0)


def main():
    parser = argparse.ArgumentParser(description="Panel de Ocupación ParkUPS (UDP)")
    parser.add_argument("--host", required=True)
    parser.add_argument("--port-udp", type=int, default=5002)
    parser.add_argument("--nombre", default="PANEL-1")
    args = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", 0))
    sock.settimeout(1.0)
    srv_addr = (args.host, args.port_udp)

    stop_event = threading.Event()
    threading.Thread(target=suscribir_periodico, args=(sock, srv_addr, args.nombre, stop_event), daemon=True).start()

    ultimo_seq = 0
    recibidos = 0
    perdidos = 0
    descartados = 0

    print(f"[{args.nombre}] Suscribiendo a {args.host}:{args.port_udp}...")
    try:
        while True:
            try:
                msg, _ = recibir_udp(sock)
            except socket.timeout:
                continue

            if msg.get("tipo") != "ESTADO":
                continue

            seq = int(msg.get("seq", 0))
            if seq <= ultimo_seq:
                descartados += 1
                continue

            if ultimo_seq > 0 and seq > ultimo_seq + 1:
                perdidos += seq - ultimo_seq - 1

            ultimo_seq = seq
            recibidos += 1

            os.system("cls" if os.name == "nt" else "clear")
            print(f"=== PARKUPS - {args.nombre} | {msg.get('ts')} ===")
            print(f"SEQ actual: {ultimo_seq} | Recibidos: {recibidos} | Perdidos: {perdidos} | Atrasados descartados: {descartados}\n")
            print("ZONA   CAPACIDAD   OCUPADOS   LIBRES   ESTADO")
            print("-" * 48)
            for z, d in sorted(msg.get("zonas", {}).items()):
                est = "BLOQUEADA" if d["bloqueada"] else ("LLENA" if d["libres"] == 0 else "DISPONIBLE")
                print(f"{z:<6} {d['capacidad']:<11} {d['ocupados']:<10} {d['libres']:<8} {est}")

            print("\nGARITAS:")
            for g, est in sorted(msg.get("garitas", {}).items()):
                print(f"  - {g}: {est}")
    except KeyboardInterrupt:
        print(f"\n[{args.nombre}] Cerrado. Resumen -> recibidos={recibidos}, perdidos={perdidos}, descartados={descartados}")
    finally:
        stop_event.set()
        sock.close()


if __name__ == "__main__":
    main()
