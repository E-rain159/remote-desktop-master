# crypto_visualizer.py

import binascii

class CryptoVisualizer:
    def on_encrypt(self, plaintext_len, nonce, ciphertext_len, op_type="UNKNOWN", enc_time_ms=None):
        if op_type == "UNKNOWN" and plaintext_len == 6:
            return  # 不显示 UNKNOWN 事件
        
        tag_len = 16  # AES-GCM 固定 16B
        pure_cipher_len = ciphertext_len - tag_len
        print(f"[ENC][{op_type}]")
        print(f"  Plaintext : {plaintext_len} B")
        print(f"  Nonce     : {binascii.hexlify(nonce).decode()} (12B)")
        print("  AES-GCM   :")
        print(f"    Cipher  : {pure_cipher_len} B")
        print(f"    AuthTag : {tag_len} B")
        print(f"    Total   : {ciphertext_len} B")
        if enc_time_ms is not None:
            print(f"  EncTime   : {enc_time_ms:.3f} ms")

    def on_decrypt(self, nonce, ciphertext_len, success, op_type="UNKNOWN", dec_time_ms=None):
        status = "OK" if success else "FAIL"
        print(f"[DEC][{op_type}]")
        print(f"  Nonce     : {binascii.hexlify(nonce).decode()}")
        print(f"  CipherLen : {ciphertext_len} B")
        print(f"  AuthCheck : {status}")
        if dec_time_ms is not None:
            print(f"  DecTime   : {dec_time_ms:.3f} ms")
