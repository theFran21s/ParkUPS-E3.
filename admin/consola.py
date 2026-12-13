import argparse
import json
import socket
from comun.protocolo import enviar_tcp, recibir_tcp


def main():
    parser = argparse.ArgumentParser(description="Cliente de Administración ParkUPS (TCP)")
    parser.add_argument("--host", required=True)
    parser.add_argument("--port-admin", type=int, default=5001)
    args = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((args.host, args.port_admin))
    print(f"[ADMIN] Conectado a {args.host}:{args.port_admin}")
    print("Comandos: CONSULTAR [zona] | CAPACIDAD <zona> <n> | BLOQUEAR <zona> | DESBLOQUEAR <zona> | HISTORIAL <n> | SALIR")

    try:
        while True:
            linea = input("admin> ").strip()
            if not linea:
                continue
            partes = linea.split()
            cmd = partes[0].upper()
            if cmd == "SALIR":
                break

            payload = {"tipo": "ADMIN", "comando": cmd}
            if cmd == "CONSULTAR" and len(partes) > 1:
                payload["zona"] = partes[1].upper()
            elif cmd == "CAPACIDAD" and len(partes) == 3:
                payload["zona"] = partes[1].upper()
                payload["valor"] = int(partes[2])
            elif cmd in ("BLOQUEAR", "DESBLOQUEAR") and len(partes) == 2:
                payload["zona"] = partes[1].upper()
            elif cmd == "HISTORIAL":
                payload["valor"] = int(partes[1]) if len(partes) > 1 else 10

            enviar_tcp(sock, payload)
            resp = recibir_tcp(sock)
            print(json.dumps(resp, indent=2, ensure_ascii=False))
    except (KeyboardInterrupt, ConnectionError):
        print("\n[ADMIN] Sesión finalizada.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
