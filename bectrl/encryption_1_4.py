# encryption.py

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.backends import default_backend
import hashlib

class Encryptor:
    def __init__(self, passphrase: str):
        """
        使用用户提供的口令来初始化加密器。
        """
        # 使用 SHA-256 从任意长度的口令生成一个固定的32字节密钥 (用于AES-256)
        self.key = hashlib.sha256(passphrase.encode()).digest()
        # 初始向量 (IV) 必须是16字节长，保持固定
        self.iv = b'1234567890123456'
        
        backend = default_backend()
        self.cipher = Cipher(algorithms.AES(self.key), modes.CBC(self.iv), backend=backend)

    def encrypt_data(self, data: bytes) -> bytes:
        """加密数据"""
        padder = padding.PKCS7(algorithms.AES.block_size).padder()
        padded_data = padder.update(data) + padder.finalize()
        encryptor = self.cipher.encryptor()
        ct = encryptor.update(padded_data) + encryptor.finalize()
        return ct

    def decrypt_data(self, encrypted_data: bytes) -> bytes:
        """解密数据"""
        decryptor = self.cipher.decryptor()
        padded_data = decryptor.update(encrypted_data) + decryptor.finalize()
        unpadder = padding.PKCS7(algorithms.AES.block_size).unpadder()
        data = unpadder.update(padded_data) + unpadder.finalize()
        return data