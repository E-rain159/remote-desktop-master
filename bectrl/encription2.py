# encryption.py

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.backends import default_backend
import os
import hashlib

# --- 安全设置 ---
# 默认密钥（如果没有提供密钥参数时使用）
DEFAULT_SECRET_PASSPHRASE = os.environ.get("REMOTE_AES_PASSPHRASE", "default_remote_pass")
DEFAULT_KEY = hashlib.sha256(DEFAULT_SECRET_PASSPHRASE.encode()).digest()  # 32 bytes

# 默认初始向量 (IV) 必须是16字节长
DEFAULT_IV = b'1234567890123456'  # 16字节

backend = default_backend()

def encrypt_data(data: bytes, key: bytes = None) -> bytes:
    """加密数据
    
    Args:
        data: 要加密的字节数据
        key: 加密密钥（字节），如果不提供则使用默认密钥
    
    Returns:
        加密后的字节数据
    """
    # 如果没有提供密钥，使用默认密钥
    if key is None:
        key = DEFAULT_KEY
        iv = DEFAULT_IV
    else:
        # 从密钥派生IV（使用密钥的前16字节作为IV）
        key_hash = hashlib.sha256(key).digest()[:32]  # 确保32字节
        iv = hashlib.sha256(key_hash).digest()[:16]   # 从密钥哈希派生IV
    
    # 确保密钥是32字节（AES-256）
    if len(key) < 32:
        key = hashlib.sha256(key).digest()[:32]
    elif len(key) > 32:
        key = key[:32]
    
    # 创建加密器
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=backend)
    
    # 填充和加密
    padder = padding.PKCS7(algorithms.AES.block_size).padder()
    padded_data = padder.update(data) + padder.finalize()
    encryptor = cipher.encryptor()
    ct = encryptor.update(padded_data) + encryptor.finalize()
    return ct

def decrypt_data(encrypted_data: bytes, key: bytes = None) -> bytes:
    """解密数据
    
    Args:
        encrypted_data: 加密的字节数据
        key: 解密密钥（字节），如果不提供则使用默认密钥
    
    Returns:
        解密后的字节数据
    """
    # 如果没有提供密钥，使用默认密钥
    if key is None:
        key = DEFAULT_KEY
        iv = DEFAULT_IV
    else:
        # 从密钥派生IV（与加密时相同）
        key_hash = hashlib.sha256(key).digest()[:32]
        iv = hashlib.sha256(key_hash).digest()[:16]
    
    # 确保密钥是32字节（AES-256）
    if len(key) < 32:
        key = hashlib.sha256(key).digest()[:32]
    elif len(key) > 32:
        key = key[:32]
    
    # 创建解密器
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=backend)
    
    # 解密和去除填充
    decryptor = cipher.decryptor()
    padded_data = decryptor.update(encrypted_data) + decryptor.finalize()
    unpadder = padding.PKCS7(algorithms.AES.block_size).unpadder()
    
    try:
        data = unpadder.update(padded_data) + unpadder.finalize()
    except ValueError as e:
        raise ValueError(f"解密失败，可能是密钥错误: {e}")
    
    return data

def encrypt_with_password(data: bytes, password: str) -> bytes:
    """使用密码字符串加密数据（方便接口）
    
    Args:
        data: 要加密的字节数据
        password: 密码字符串
    
    Returns:
        加密后的字节数据
    """
    # 从密码派生密钥
    key = hashlib.sha256(password.encode()).digest()[:32]
    return encrypt_data(data, key)

def decrypt_with_password(encrypted_data: bytes, password: str) -> bytes:
    """使用密码字符串解密数据（方便接口）
    
    Args:
        encrypted_data: 加密的字节数据
        password: 密码字符串
    
    Returns:
        解密后的字节数据
    """
    # 从密码派生密钥
    key = hashlib.sha256(password.encode()).digest()[:32]
    return decrypt_data(encrypted_data, key)

# 向后兼容的辅助函数
def encrypt_data_compat(data: bytes) -> bytes:
    """向后兼容的函数（无密钥参数）"""
    return encrypt_data(data, None)

def decrypt_data_compat(encrypted_data: bytes) -> bytes:
    """向后兼容的函数（无密钥参数）"""
    return decrypt_data(encrypted_data, None)

# 测试函数
def test_encryption():
    """测试加密解密功能"""
    print("=== 测试加密模块 ===")
    
    # 测试1：使用默认密钥
    print("\n1. 测试默认密钥:")
    test_data = b"Hello, this is a test message!"
    print(f"原始数据: {test_data[:30]}...")
    
    encrypted = encrypt_data(test_data)
    print(f"加密后: {encrypted[:30]}...")
    
    decrypted = decrypt_data(encrypted)
    print(f"解密后: {decrypted[:30]}...")
    
    if test_data == decrypted:
        print("✓ 默认密钥测试成功!")
    else:
        print("✗ 默认密钥测试失败!")
        return False
    
    # 测试2：使用自定义密钥
    print("\n2. 测试自定义密钥:")
    password = "my_secure_password_123"
    print(f"使用密码: {password}")
    
    encrypted = encrypt_with_password(test_data, password)
    print(f"加密后: {encrypted[:30]}...")
    
    decrypted = decrypt_with_password(encrypted, password)
    print(f"解密后: {decrypted[:30]}...")
    
    if test_data == decrypted:
        print("✓ 自定义密钥测试成功!")
    else:
        print("✗ 自定义密钥测试失败!")
        return False
    
    # 测试3：测试错误密钥
    print("\n3. 测试错误密钥:")
    try:
        wrong_decrypted = decrypt_with_password(encrypted, "wrong_password")
        print("✗ 错误密钥应该抛出异常但通过了!")
        return False
    except ValueError as e:
        print(f"✓ 错误密钥正确抛出异常: {e}")
    
    # 测试4：测试不同长度的密钥
    print("\n4. 测试不同长度的密钥:")
    short_key = b"short"
    long_key = b"this_is_a_very_long_key_that_is_longer_than_32_bytes"
    
    encrypted_short = encrypt_data(test_data, short_key)
    decrypted_short = decrypt_data(encrypted_short, short_key)
    
    encrypted_long = encrypt_data(test_data, long_key)
    decrypted_long = decrypt_data(encrypted_long, long_key)
    
    if test_data == decrypted_short and test_data == decrypted_long:
        print("✓ 不同长度密钥测试成功!")
    else:
        print("✗ 不同长度密钥测试失败!")
        return False
    
    print("\n=== 所有测试通过! ===")
    return True

# 性能测试
def performance_test():
    """性能测试"""
    import time
    
    print("\n=== 性能测试 ===")
    test_data = b"A" * 1024 * 1024  # 1MB数据
    password = "test_password"
    
    start = time.time()
    encrypted = encrypt_with_password(test_data, password)
    encrypt_time = time.time() - start
    
    start = time.time()
    decrypted = decrypt_with_password(encrypted, password)
    decrypt_time = time.time() - start
    
    print(f"数据大小: {len(test_data) / 1024 / 1024:.2f} MB")
    print(f"加密时间: {encrypt_time:.3f} 秒 ({len(test_data) / encrypt_time / 1024 / 1024:.2f} MB/s)")
    print(f"解密时间: {decrypt_time:.3f} 秒 ({len(test_data) / decrypt_time / 1024 / 1024:.2f} MB/s)")
    
    if test_data == decrypted:
        print("✓ 性能测试通过!")
    else:
        print("✗ 性能测试失败!")

if __name__ == "__main__":
    # 运行测试
    if test_encryption():
        # 运行性能测试（可选）
        performance_test()
        
        print("\n" + "="*50)
        print("重要提示:")
        print("1. 在真实环境中，请设置 REMOTE_AES_PASSPHRASE 环境变量")
        print("2. 使用强密码（至少16位，包含大小写字母、数字和特殊字符）")
        print("3. 定期更换密钥")
        print("="*50)