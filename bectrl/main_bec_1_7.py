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
import os
import tkinter as tk
from tkinter import simpledialog
session_password = None

#AUTH_PASSWORD = b"remote_control_123"

# 引入加密模块
from encryption import encrypt_data, decrypt_data

# 分块处理的核心参数 ---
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

def ctrl(conn,plat):
    # ... 此函数 ctrl(...) 的内容完全不变 ...
    '''
    读取并解密控制命令，并在本机还原操作
    '''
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
        keycodeMapping = getKeycodeMapping(plat)
        
        while True:
            header = conn.recv(4)
            if not header: break
            encrypted_len = struct.unpack('>I', header)[0]

            encrypted_cmd = b''
            while len(encrypted_cmd) < encrypted_len:
                encrypted_cmd += conn.recv(encrypted_len - len(encrypted_cmd))
            
            cmd = decrypt_data(encrypted_cmd)

            key = cmd[0]
            op = cmd[1]
            x = struct.unpack('>H', cmd[2:4])[0]
            y = struct.unpack('>H', cmd[4:6])[0]
            Op(key, op, x, y)
    except Exception as e:  
        print(f"控制线程中断: {e}")
        return

img = None

def handle(conn):
    global img
    
    sct = mss.mss()

    def send_encrypted_packet(connection, packet_type, data):
        """辅助函数：封装加密和发送的逻辑"""
        encrypted_data = encrypt_data(data)
        len_header = struct.pack(">BI", packet_type, len(encrypted_data))
        connection.sendall(len_header)
        connection.sendall(encrypted_data)

    # --- 发送第一帧完整图像 ---
    with lock:
        sct_img = sct.grab(sct.monitors[1])
        img = np.asarray(sct_img)[:, :, :3] 

    # --- 1. 修改点 ---
    # cv2.imencode 返回的是 (retval, numpy_array)
    _, imbyt_np = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, IMQUALITY])
    # 将 numpy_array 转换为 bytes
    imbyt = imbyt_np.tobytes()
    send_encrypted_packet(conn, 1, imbyt)

    # --- 进入循环，开始使用分块比较 ---
    while True:
        try:
            time.sleep(IDLE)
            
            sct_img = sct.grab(sct.monitors[1])
            imgnew = np.asarray(sct_img)[:, :, :3]
            
            height, width, _ = img.shape
            dirty_tiles = []

            for y in range(0, height, TILE_SIZE):
                for x in range(0, width, TILE_SIZE):
                    h = min(TILE_SIZE, height - y)
                    w = min(TILE_SIZE, width - x)
                    
                    tile_old = img[y:y+h, x:x+w]
                    tile_new = imgnew[y:y+h, x:x+w]
                    
                    if np.any(tile_old != tile_new):
                        dirty_tiles.append((x, y, tile_new))

            if not dirty_tiles:
                continue
                
            img = imgnew

            payload_data = []
            for x, y, tile_content in dirty_tiles:
                # --- 2. 修改点 ---
                _, encoded_tile_np = cv2.imencode(
                    ".jpg",
                    tile_content,
                    [cv2.IMWRITE_JPEG_QUALITY, TILE_QUALITY]
                )
                payload_data.append((x, y, encoded_tile_np.tobytes()))
            
            pickled_data = pickle.dumps(payload_data)

            # --- 3. 修改点 ---
            _, full_jpg_np = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, IMQUALITY])
            full_jpg = full_jpg_np.tobytes()

            if len(pickled_data) > len(full_jpg):
                send_encrypted_packet(conn, 1, full_jpg)
            else:
                send_encrypted_packet(conn, 2, pickled_data)
        except Exception as e:
            print(f"图像处理线程中断: {e}")
            break

def authenticate(conn, session_password):
    """
    返回 True 表示认证成功，False 表示失败
    """
    try:
        # 生成随机挑战
        nonce = os.urandom(16)
        conn.sendall(nonce)

        # 接收客户端加密响应
        header = conn.recv(4)
        if not header:
            return False
        length = struct.unpack(">I", header)[0]

        encrypted_resp = b''
        while len(encrypted_resp) < length:
            encrypted_resp += conn.recv(length - len(encrypted_resp))

        resp = decrypt_data(encrypted_resp)

        # 校验
        if resp == session_password + nonce:
            conn.sendall(b'OK')
            return True
        else:
            conn.sendall(b'NO')
            return False

    except Exception as e:
        print("认证异常:", e)
        return False

def prompt_password():
    root = tk.Tk()
    root.withdraw()  # 隐藏主窗口
    pw = simpledialog.askstring("设置本次连接密码", "请输入本次连接密码:", show="*")
    root.destroy()
    if pw is None:
        pw = ""  # 用户取消则密码为空
    return pw.encode()

while True:
    if session_password is None:
        # 只在第一次连接时弹窗设置密码
        session_password = prompt_password()
        
    print(f"密码设置成功！")
    conn, addr = soc.accept()
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    print(f"连接成功，来自: {addr}")
    
    plat = b''
    while len(plat) < 3:
        plat += conn.recv(3 - len(plat))
    print("Plat:", plat.decode())
    
    if not authenticate(conn, session_password):
        print("身份验证失败，断开连接")
        conn.close()
        continue

    print("身份验证成功")

    threading.Thread(target=handle, args=(conn,)).start()
    threading.Thread(target=ctrl, args=(conn, plat)).start()
