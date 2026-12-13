import json
import struct
import socket

HEADER_FMT = "!I"
HEADER_SIZE = struct.calcsize(HEADER_FMT)


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Conexión cerrada por el par remoto")
        buf.extend(chunk)
    return bytes(buf)


def enviar_tcp(sock: socket.socket, payload: dict) -> None:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    sock.sendall(struct.pack(HEADER_FMT, len(raw)) + raw)


def recibir_tcp(sock: socket.socket) -> dict:
    header = _recv_exact(sock, HEADER_SIZE)
    (length,) = struct.unpack(HEADER_FMT, header)
    raw = _recv_exact(sock, length)
    return json.loads(raw.decode("utf-8"))


def enviar_udp(sock: socket.socket, payload: dict, addr: tuple[str, int]) -> None:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    sock.sendto(raw, addr)


def recibir_udp(sock: socket.socket, bufsize: int = 4096) -> tuple[dict, tuple[str, int]]:
    raw, addr = sock.recvfrom(bufsize)
    return json.loads(raw.decode("utf-8")), addr
