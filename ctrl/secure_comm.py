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
from crypto_visualizer import CryptoVisualizer

_visualizer = CryptoVisualizer()   # 全局一个即可

#一个封装了加密和解密操作的类，使用 AES-256-GCM 算法。
class SecureConnection:
    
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
        self.last_nonce = None  # 添加这行：保存最后一次使用的 nonce

    def send(self, data: bytes):
        """
        加密数据并发送。
        数据包格式: [总长度(4字节)] + [Nonce(12字节)] + [加密数据]
        """
        nonce = os.urandom(12)  # GCM 模式需要一个不重复的 12 字节 Nonce
        self.last_nonce = nonce  # 保存 nonce 到实例变量
        
        encrypted_data = self.aesgcm.encrypt(nonce, data, None)
        
        packet_len = len(nonce) + len(encrypted_data)
        packet = struct.pack('>I', packet_len) + nonce + encrypted_data
        self.conn.sendall(packet)
        # === 加密可视化（发送侧） ===
        _visualizer.on_encrypt(
            plaintext_len=len(data),
            nonce=nonce,
            ciphertext_len=len(encrypted_data)
        )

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
    import time
    import socket
    
    print(f"[ECDH] 客户端密钥交换开始")
    print(f"[ECDH] PUBLIC_KEY_SIZE = {PUBLIC_KEY_SIZE}")
    
    # === 关键修改1: 不发送任何就绪信号 ===
    # 服务器期望的是直接开始ECDH交换
    
    # === 关键修改2: 设置合理的超时 ===
    original_timeout = conn.gettimeout()
    conn.settimeout(15)  # 15秒超时，给服务器足够时间响应
    
    # === 关键修改3: 直接开始接收服务器公钥 ===
    server_public_bytes = b''
    
    try:
        print(f"[ECDH] 等待接收服务器ECDH公钥...")
        
        # 循环接收直到收到完整的97字节
        while len(server_public_bytes) < PUBLIC_KEY_SIZE:
            needed = PUBLIC_KEY_SIZE - len(server_public_bytes)
            
            # 接收数据
            chunk = conn.recv(needed)
            
            if not chunk:
                # 收到空数据，连接可能已关闭
                print(f"[ECDH] ❌ 收到空数据，服务器可能已关闭连接")
                print(f"[ECDH] 已接收: {len(server_public_bytes)}/{PUBLIC_KEY_SIZE} 字节")
                
                if server_public_bytes:
                    print(f"[ECDH] 已接收的数据: {server_public_bytes.hex()[:64]}...")
                
                raise ConnectionError("服务器在发送公钥过程中关闭连接")
            
            server_public_bytes += chunk
            print(f"[ECDH] ✅ 收到 {len(chunk)} 字节，累计 {len(server_public_bytes)}/{PUBLIC_KEY_SIZE}")
            
            # 如果是第一次收到数据，检查格式
            if len(server_public_bytes) == len(chunk):
                first_byte = chunk[0]
                print(f"[ECDH] 首字节: 0x{first_byte:02x}")
                
                if first_byte != 0x04:
                    print(f"[ECDH] ⚠️  警告: 首字节不是 0x04 (未压缩点格式)")
                    # 但仍然继续，因为可能服务器实现不同
        
        print(f"[ECDH] ✅ 成功接收完整服务器公钥")
        print(f"[ECDH] 公钥摘要: {server_public_bytes[:16].hex()}...{server_public_bytes[-16:].hex()}")
        
    except socket.timeout:
        print(f"[ECDH] ❌ 接收服务器公钥超时 (15秒)")
        print(f"[ECDH] 已接收: {len(server_public_bytes)}/{PUBLIC_KEY_SIZE} 字节")
        conn.settimeout(original_timeout)
        raise ConnectionError("接收服务器公钥超时")
    except Exception as e:
        print(f"[ECDH] ❌ 接收异常: {e}")
        conn.settimeout(original_timeout)
        raise
    
    # === 关键修改4: 立即发送客户端公钥，不要延迟 ===
    try:
        # 2. 重建服务器公钥对象
        server_public_key = ec.EllipticCurvePublicKey.from_encoded_point(
            ec.SECP384R1(), server_public_bytes
        )
        print("[ECDH] ✅ 服务器公钥解析成功")
        
        # 3. 生成客户端密钥对
        private_key = ec.generate_private_key(ec.SECP384R1())
        public_key = private_key.public_key()
        
        # 4. 立即发送客户端公钥
        client_public_bytes = public_key.public_bytes(
            encoding=serialization.Encoding.X962,
            format=serialization.PublicFormat.UncompressedPoint
        )
        
        print(f"[ECDH] 发送客户端公钥 ({len(client_public_bytes)} 字节)...")
        conn.sendall(client_public_bytes)
        print("[ECDH] ✅ 客户端公钥发送完成")
        
        # 5. 计算共享密钥
        shared_key = private_key.exchange(ec.ECDH(), server_public_key)
        print(f"[ECDH] ✅ 共享密钥计算完成: {len(shared_key)} 字节")
        
        conn.settimeout(original_timeout)
        return shared_key
        
    except Exception as e:
        print(f"[ECDH] ❌ 处理公钥失败: {e}")
        conn.settimeout(original_timeout)
        raise ConnectionError(f"密钥交换失败: {e}")