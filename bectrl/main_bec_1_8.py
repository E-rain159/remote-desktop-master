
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
import zlib  # <--- 1. 添加 zlib 库
import os
import tkinter as tk
from tkinter import simpledialog

# --- 从我们新建的模块中导入加密功能 ---
from secure_comm import SecureConnection, server_key_exchange

# --- 核心参数 ---
TILE_SIZE = 64
IDLE = 0.01
SCROLL_NUM = 30
bufsize = 1024
host = ('0.0.0.0', 8081)
IMQUALITY = 20
TILE_QUALITY = 35
lock = threading.Lock()


def ctrl(secure_conn: SecureConnection, plat: bytes):
    '''读取控制命令，并在本机还原操作 (通过安全通道)'''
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
        base_len = 6
        while True:
            cmd = secure_conn.decrypt_and_read()
            if len(cmd) != base_len:
                print(f"收到的控制命令长度不正确: {len(cmd)}")
                continue

            key = cmd[0]
            op = cmd[1]
            x = struct.unpack('>H', cmd[2:4])[0]
            y = struct.unpack('>H', cmd[4:6])[0]
            Op(key, op, x, y)
    except Exception as e:
        print(f"控制线程中断: {e}")
        return


img = None


def handle(secure_conn: SecureConnection):
    global img
    sct = mss.mss()

    def send_packet(packet_type, data):
        """辅助函数：打包后通过 secure_conn 发送"""
        packet = struct.pack(">B", packet_type) + data
        secure_conn.send(packet)

    with lock:
        sct_img = sct.grab(sct.monitors[1])
        img = np.asarray(sct_img)[:, :, :3]

    _, imbyt = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, IMQUALITY])
    send_packet(1, imbyt.tobytes())  # 类型1: 全屏图像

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
                    tile_old = img[y:y + h, x:x + w]
                    tile_new = imgnew[y:y + h, x:x + w]
                    if np.any(tile_old != tile_new):
                       dirty_tiles.append((x, y, tile_new))
            if not dirty_tiles:
                continue

            img = imgnew
            payload_data = []
            for x, y, tile_content in dirty_tiles:
                _, encoded_tile = cv2.imencode(".jpg", tile_content, [cv2.IMWRITE_JPEG_QUALITY, TILE_QUALITY])
                payload_data.append((x, y, encoded_tile.tobytes()))

            pickled_data = pickle.dumps(payload_data)
            # <--- 2. 对 pickle 数据进行压缩 --->
            compressed_pickled_data = zlib.compress(pickled_data)
            
            _, full_jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, IMQUALITY])

            # <--- 3. 比较压缩后的大小，并发送压缩数据 --->
            if len(compressed_pickled_data) > len(full_jpg.tobytes()):
                send_packet(1, full_jpg.tobytes())
            else:
                # 发送类型为 2 的包，代表这是压缩过的差异图块数据
                send_packet(2, compressed_pickled_data)
        except Exception as e:
            print(f"图像处理线程中断: {e}")
            break


def authenticate(secure_conn: SecureConnection, password: str) -> bool:
    """进行简单的密码验证 (通过安全通道)"""
    try:
        client_pass_encrypted = secure_conn.decrypt_and_read()

        if client_pass_encrypted == password.encode():
            secure_conn.send(b'OK')
            return True
        else:
            secure_conn.send(b'FAIL')
            return False
    except Exception as e:
        print(f"认证异常: {e}")
        return False

def prompt_password():
    root = tk.Tk()
    root.withdraw()  # 隐藏主窗口
    pw = simpledialog.askstring("设置本次连接密码", "请输入本次连接密码:", show="*")
    root.destroy()
    if pw is None:
        pw = ""  # 用户取消则密码为空
    return pw

# --- 主程序入口 ---
if __name__ == "__main__":
    server_password = prompt_password()
    if not server_password:
        print("密码不能为空！")
        sys.exit(1)
    print(f"密码设置成功！")

    soc = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    soc.bind(host)
    soc.listen(1)
    print(f"被控端已在 {host[0]}:{host[1]} 启动，等待连接...")

    while True:
        conn, addr = soc.accept()
        print(f"收到来自 {addr} 的新连接...")

        try:
            # 1. 执行密钥交换，建立安全通道
            shared_secret = server_key_exchange(conn)
            print(f"与 {addr} 的密钥交换成功。")
            secure_conn = SecureConnection(conn, shared_secret)

            # 2. 在安全通道上进行身份验证
            if authenticate(secure_conn, server_password):
                print(f"来自 {addr} 的身份验证成功。")

                plat = secure_conn.decrypt_and_read()
                print("客户端平台:", plat.decode())

                threading.Thread(target=handle, args=(secure_conn,)).start()
                threading.Thread(target=ctrl, args=(secure_conn, plat)).start()
            else:
                print(f"来自 {addr} 的身份验证失败，断开连接。")
                conn.close()
        except Exception as e:
            print(f"处理新连接时出错: {e}")
            conn.close()