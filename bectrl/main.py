import struct
import socket
import cv2
import numpy as np
import threading
import time
import pyautogui as ag
import mouse
from _keyboard import getKeycodeMapping
import mss
import mss.tools
import pickle
import sys

# 引入加密模块
from encription2 import encrypt_data, decrypt_data

# 服务器认证密钥 - 需要与控制端一致
SERVER_AUTH_KEY = "your_secure_password_here_1234567890"  # 请修改为强密码

# 分块处理的核心参数
TILE_SIZE = 64

# 画面周期
IDLE = 0.05

# 鼠标滚轮灵敏度
SCROLL_NUM = 30
bufsize = 1024

host = ('0.0.0.0', 8080)
soc = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
soc.bind(host)
soc.listen(1)

# 压缩比
IMQUALITY = 30
TILE_QUALITY = 50

lock = threading.Lock()

def handle_authentication(conn):
    """
    处理客户端身份验证
    返回：True验证成功，False验证失败
    """
    try:
        # 接收认证请求
        auth_request = conn.recv(1)
        if auth_request != b'\xff':  # 255 = 认证请求
            print("无效的认证请求")
            return False
        
        # 接收认证数据长度
        length_header = b''
        while len(length_header) < 4:
            chunk = conn.recv(4 - len(length_header))
            if not chunk:
                print("连接中断")
                return False
            length_header += chunk
        
        key_length = struct.unpack('>I', length_header)[0]
        
        # 接收加密的密钥
        encrypted_key = b''
        while len(encrypted_key) < key_length:
            chunk = conn.recv(min(key_length - len(encrypted_key), bufsize))
            if not chunk:
                print("连接中断")
                return False
            encrypted_key += chunk
        
        try:
            # 尝试使用服务器密钥解密
            decrypted_key = decrypt_data(encrypted_key, SERVER_AUTH_KEY)
            
            # 验证密钥
            if decrypted_key.decode() == SERVER_AUTH_KEY:
                print("身份验证成功")
                # 发送验证成功响应
                conn.send(b'\x01')
                return True
            else:
                print("身份验证失败：密钥不匹配")
                conn.send(b'\x00')
                return False
                
        except Exception as e:
            print(f"解密失败: {e}")
            conn.send(b'\x00')
            return False
            
    except Exception as e:
        print(f"认证过程出错: {e}")
        return False

def ctrl(conn, auth_key):
    """
    读取并解密控制命令，并在本机还原操作
    使用 auth_key 进行解密
    """
    keycodeMapping = {}
    
    def Op(key, op, ox, oy):
        if key == 4:
            mouse.move(ox, oy)
        elif key == 1:
            if op == 100:
                ag.mouseDown(button=ag.LEFT)
            elif op == 117:
                ag.mouseUp(button=ag.LEFT)
        elif key == 2:
            if op == 0:
                ag.scroll(-SCROLL_NUM)
            else:
                ag.scroll(SCROLL_NUM)
        elif key == 3:
            if op == 100:
                ag.mouseDown(button=ag.RIGHT)
            elif op == 117:
                ag.mouseUp(button=ag.RIGHT)
        else:
            k = keycodeMapping.get(key)
            if k is not None:
                if op == 100:
                    ag.keyDown(k)
                elif op == 117:
                    ag.keyUp(k)
    
    try:
        # 等待客户端发送平台信息
        plat = b''
        while len(plat) < 3:
            chunk = conn.recv(3 - len(plat))
            if not chunk:
                return
            plat += chunk
        
        print("客户端平台:", plat.decode())
        keycodeMapping = getKeycodeMapping(plat)
        
        while True:
            # 接收数据包头部
            header = b''
            while len(header) < 4:
                chunk = conn.recv(4 - len(header))
                if not chunk:
                    return
                header += chunk
            
            encrypted_len = struct.unpack('>I', header)[0]

            # 接收加密数据
            encrypted_cmd = b''
            while len(encrypted_cmd) < encrypted_len:
                chunk = conn.recv(min(encrypted_len - len(encrypted_cmd), bufsize))
                if not chunk:
                    return
                encrypted_cmd += chunk
            
            # 使用共享密钥解密
            cmd = decrypt_data(encrypted_cmd, auth_key)

            key = cmd[0]
            op = cmd[1]
            x = struct.unpack('>H', cmd[2:4])[0]
            y = struct.unpack('>H', cmd[4:6])[0]
            Op(key, op, x, y)
            
    except Exception as e:
        print(f"控制线程中断: {e}")
        return

img = None

def send_encrypted_packet(connection, packet_type, data, auth_key):
    """
    封装加密和发送的逻辑
    使用 auth_key 进行加密
    """
    try:
        encrypted_data = encrypt_data(data, auth_key)
        len_header = struct.pack(">BI", packet_type, len(encrypted_data))
        connection.sendall(len_header)
        connection.sendall(encrypted_data)
        return True
    except Exception as e:
        print(f"发送加密数据包失败: {e}")
        return False

def handle(conn, auth_key):
    """
    处理图像传输，使用 auth_key 进行加密
    """
    global img
    
    sct = mss.mss()

    # --- 发送第一帧完整图像 ---
    with lock:
        try:
            sct_img = sct.grab(sct.monitors[1])
            img = cv2.cvtColor(np.asarray(sct_img), cv2.COLOR_BGR2RGBA)
        except Exception as e:
            print(f"截图失败: {e}")
            return

    # 发送第一帧
    try:
        _, imbyt_np = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, IMQUALITY])
        imbyt = imbyt_np.tobytes()
        if not send_encrypted_packet(conn, 1, imbyt, auth_key):
            print("发送第一帧失败")
            return
    except Exception as e:
        print(f"发送第一帧失败: {e}")
        return

    # --- 进入循环，开始使用分块比较 ---
    while True:
        try:
            time.sleep(IDLE)
            
            sct_img = sct.grab(sct.monitors[1])
            imgnew = cv2.cvtColor(np.asarray(sct_img), cv2.COLOR_BGR2RGBA)
            
            height, width, _ = img.shape
            dirty_tiles = []

            for y in range(0, height, TILE_SIZE):
                for x in range(0, width, TILE_SIZE):
                    h = min(TILE_SIZE, height - y)
                    w = min(TILE_SIZE, width - x)
                    
                    tile_old = img[y:y+h, x:x+w]
                    tile_new = imgnew[y:y+h, x:x+w]
                    
                    if not np.array_equal(tile_old, tile_new):
                        dirty_tiles.append((x, y, tile_new))

            if not dirty_tiles:
                continue
                
            img = imgnew

            payload_data = []
            for x, y, tile_content in dirty_tiles:
                _, encoded_tile_np = cv2.imencode(".png", tile_content)
                payload_data.append((x, y, encoded_tile_np.tobytes()))
            
            pickled_data = pickle.dumps(payload_data)

            _, full_jpg_np = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, IMQUALITY])
            full_jpg = full_jpg_np.tobytes()

            # 选择更小的数据包发送
            if len(pickled_data) > len(full_jpg):
                if not send_encrypted_packet(conn, 1, full_jpg, auth_key):
                    break
            else:
                if not send_encrypted_packet(conn, 2, pickled_data, auth_key):
                    break
                    
        except Exception as e:
            print(f"图像处理线程中断: {e}")
            break

def client_handler(conn, addr):
    """
    处理单个客户端连接
    """
    print(f"处理来自 {addr} 的连接")
    
    # 1. 进行身份验证
    if not handle_authentication(conn):
        print(f"客户端 {addr} 身份验证失败")
        conn.close()
        return
    
    print(f"客户端 {addr} 身份验证成功")
    
    # 2. 启动控制线程和图像传输线程
    ctrl_thread = threading.Thread(target=ctrl, args=(conn, SERVER_AUTH_KEY))
    handle_thread = threading.Thread(target=handle, args=(conn, SERVER_AUTH_KEY))
    
    ctrl_thread.daemon = True
    handle_thread.daemon = True
    
    ctrl_thread.start()
    handle_thread.start()
    
    # 等待线程结束
    try:
        ctrl_thread.join()
        handle_thread.join()
    except KeyboardInterrupt:
        pass
    finally:
        conn.close()
        print(f"连接 {addr} 已关闭")

# 主服务器循环
def run_server():
    """
    运行服务器主循环
    """
    print(f"远程控制服务器启动，监听端口 {host[1]}")
    print(f"认证密钥: {SERVER_AUTH_KEY[:10]}... (截断显示)")
    
    while True:
        try:
            print("等待客户端连接...")
            conn, addr = soc.accept()
            print(f"收到来自 {addr} 的连接请求")
            
            # 为每个客户端创建独立的处理线程
            client_thread = threading.Thread(target=client_handler, args=(conn, addr))
            client_thread.daemon = True
            client_thread.start()
            
        except KeyboardInterrupt:
            print("\n服务器正在关闭...")
            break
        except Exception as e:
            print(f"接受连接时出错: {e}")
            continue

if __name__ == "__main__":
    # 检查必要的模块
    try:
        from encryption import encrypt_data, decrypt_data
    except ImportError:
        print("错误: 未找到 encryption 模块")
        print("请确保 encryption.py 文件存在于当前目录")
        sys.exit(1)
    
    # 如果密钥是默认的，提示用户修改
    if SERVER_AUTH_KEY == "your_secure_password_here_1234567890":
        print("警告: 您正在使用默认认证密钥，这非常不安全！")
        print("请修改 SERVER_AUTH_KEY 为强密码")
        response = input("是否继续使用默认密钥？(y/n): ")
        if response.lower() != 'y':
            print("请在代码中修改 SERVER_AUTH_KEY 后重新运行")
            sys.exit(1)
    
    try:
        run_server()
    except KeyboardInterrupt:
        print("\n服务器已停止")
    finally:
        soc.close()