# FILE: secure_comm.py

import os
import struct
import socket
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# 使用 SECP384R1 曲线，其未压缩公钥固定为 97 字节
# (1 byte for 0x04 uncompressed point indicator + 2 * 48 bytes for x, y coordinates)
PUBLIC_KEY_SIZE = 97

class SecureConnection:
    """
    一个封装了加密和解密操作的类，使用 AES-256-GCM 算法。
    """
    def __init__(self, conn: socket.socket, shared_key: bytes):
        self.conn = conn
        # 使用 HKDF 从 ECDH 共享密钥派生出用于 AES-GCM 的 32 字节 (256位) 密钥
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=b'remote-desktop-aes-gcm-key',
        )
        aes_key = hkdf.derive(shared_key)
        self.aesgcm = AESGCM(aes_key)

    def send(self, data: bytes):
        """
        加密数据并发送。
        数据包格式: [总长度(4字节)] + [Nonce(12字节)] + [加密数据]
        """
        nonce = os.urandom(12)  # GCM 模式需要一个不重复的 12 字节 Nonce
        encrypted_data = self.aesgcm.encrypt(nonce, data, None)
        packet_len = len(nonce) + len(encrypted_data)
        packet = struct.pack('>I', packet_len) + nonce + encrypted_data
        self.conn.sendall(packet)

    def decrypt_and_read(self) -> bytes:
        """
        读取数据包并解密。
        """
        # 1. 读取数据包总长度 (Nonce + 加密数据)
        len_header = self._recv_all(4)
        if not len_header:
            raise ConnectionError("连接已断开 (无法读取数据包长度)")
        total_len = struct.unpack('>I', len_header)[0]
        
        # 2. 读取整个数据包
        encrypted_packet = self._recv_all(total_len)
        if not encrypted_packet:
            raise ConnectionError("连接已断开 (无法读取数据包)")
            
        # 3. 分离 Nonce 和加密数据
        nonce = encrypted_packet[:12]
        encrypted_data = encrypted_packet[12:]
        
        # 4. 解密并返回原始数据
        decrypted_data = self.aesgcm.decrypt(nonce, encrypted_data, None)
        return decrypted_data

    def _recv_all(self, n: int) -> bytes:
        """一个辅助函数，确保从 socket 中接收到指定长度 n 的数据。"""
        data = b''
        while len(data) < n:
            packet = self.conn.recv(n - len(data))
            if not packet:
                return b'' # 返回空字节表示连接已关闭
            data += packet
        return data

def server_key_exchange(conn: socket.socket) -> bytes:
    """
    在服务器端执行 ECDH 密钥交换。
    返回共享密钥。
    """
    # 1. 生成服务器自己的私钥和公钥
    private_key = ec.generate_private_key(ec.SECP384R1())
    public_key = private_key.public_key()

    # 2. 将服务器的公钥序列化后发送给客户端
    server_public_bytes = public_key.public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint
    )
    conn.sendall(server_public_bytes)

    # 3. 接收客户端的公钥
    client_public_bytes = conn.recv(PUBLIC_KEY_SIZE)
    if not client_public_bytes:
        raise ConnectionError("客户端在密钥交换时断开连接")
    
    # 4. 从接收到的字节重建客户端的公钥
    client_public_key = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP384R1(), client_public_bytes
    )

    # 5. 计算并返回共享密钥
    shared_key = private_key.exchange(ec.ECDH(), client_public_key)
    return shared_key

def client_key_exchange(conn: socket.socket) -> bytes:
    """
    在客户端执行 ECDH 密钥交换。
    返回共享密钥。
    """
    # 1. 接收服务器的公钥
    server_public_bytes = conn.recv(PUBLIC_KEY_SIZE)
    if not server_public_bytes:
        raise ConnectionError("服务器在密钥交换时断开连接")
    
    # 2. 重建服务器公钥对象
    server_public_key = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP384R1(), server_public_bytes
    )

    # 3. 生成客户端自己的私钥和公钥
    private_key = ec.generate_private_key(ec.SECP384R1())
    public_key = private_key.public_key()
    
    # 4. 将客户端公钥发送给服务器
    client_public_bytes = public_key.public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint
    )
    conn.sendall(client_public_bytes)
    
    # 5. 计算并返回共享密钥
    shared_key = private_key.exchange(ec.ECDH(), server_public_key)
    return shared_key