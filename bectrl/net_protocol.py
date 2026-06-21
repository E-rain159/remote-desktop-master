# protocol.py
import struct
from encryption import encrypt_data, decrypt_data

TYPE_CTRL = 1
TYPE_IMG_FULL = 2
TYPE_IMG_TILE = 3
TYPE_HEARTBEAT = 4

HEADER_FMT = ">BII"   # type(1) + seq(4) + len(4)
HEADER_SIZE = struct.calcsize(HEADER_FMT)

def send_packet(sock, pkt_type, seq, payload: bytes):
    encrypted = encrypt_data(payload)
    header = struct.pack(HEADER_FMT, pkt_type, seq, len(encrypted))
    sock.sendall(header)
    sock.sendall(encrypted)

def recv_packet(sock):
    header = b''
    while len(header) < HEADER_SIZE:
        chunk = sock.recv(HEADER_SIZE - len(header))
        if not chunk:
            raise ConnectionError("Socket closed")
        header += chunk

    pkt_type, seq, length = struct.unpack(HEADER_FMT, header)

    encrypted = b''
    while len(encrypted) < length:
        chunk = sock.recv(length - len(encrypted))
        if not chunk:
            raise ConnectionError("Socket closed")
        encrypted += chunk

    payload = decrypt_data(encrypted)
    return pkt_type, seq, payload
