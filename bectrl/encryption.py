# encryption.py

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.backends import default_backend
import os
import hashlib

# --- 安全设置 ---
# 警告：在真实项目中，密钥不应该硬编码。但对于课程设计来说，这是最直接的方法。
# 密钥必须是16, 24, 或 32 字节长。我们用16字节 (AES-128)。
KEY = b'this_is_a_secret_key_12345678'  # 16字节

# 使用环境变量口令派生 32 字节密钥（AES-256），避免手动写错长度
SECRET_PASSPHRASE = os.environ.get("REMOTE_AES_PASSPHRASE", "default_remote_pass")
KEY = hashlib.sha256(SECRET_PASSPHRASE.encode()).digest() # 32 bytes

# 初始向量 (IV) 必须是16字节长。
IV = b'1234567890123456' # 16字节

# --- 加密/解密核心函数 ---

backend = default_backend()
cipher = Cipher(algorithms.AES(KEY), modes.CBC(IV), backend=backend)

def encrypt_data(data: bytes) -> bytes:
    """加密数据"""
    padder = padding.PKCS7(algorithms.AES.block_size).padder()
    padded_data = padder.update(data) + padder.finalize()
    encryptor = cipher.encryptor()
    ct = encryptor.update(padded_data) + encryptor.finalize()
    return ct

def decrypt_data(encrypted_data: bytes) -> bytes:
    """解密数据"""
    decryptor = cipher.decryptor()
    padded_data = decryptor.update(encrypted_data) + decryptor.finalize()
    unpadder = padding.PKCS7(algorithms.AES.block_size).unpadder()
    data = unpadder.update(padded_data) + unpadder.finalize()
    return data