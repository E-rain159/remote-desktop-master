# FILE: crypto_visualizer.py

import binascii
import time

class CryptoVisualizer:
    def on_encrypt(self, plaintext_len, nonce, ciphertext_len):
        print(
            f"[ENC] 明文 {plaintext_len}B | "
            f"Nonce {binascii.hexlify(nonce).decode()} | "
            f"密文 {ciphertext_len}B"
        )

    def on_decrypt(self, nonce, ciphertext_len, success):
        status = "OK" if success else "FAIL"
        print(
            f"[DEC] Nonce {binascii.hexlify(nonce).decode()} | "
            f"密文 {ciphertext_len}B | "
            f"认证 {status}"
        )
