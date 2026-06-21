
import tkinter
import tkinter.messagebox
import tkinter.simpledialog
import struct
import socket
import numpy as np
from PIL import Image, ImageTk
import threading
import re
import cv2
import time
import sys
import platform
import pickle
import zlib  # <--- 1. 添加 zlib 库
import select
import binascii
import os
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# --- 从我们新建的模块中导入加密功能 ---
from secure_comm import SecureConnection, client_key_exchange
from crypto_visualizer import CryptoVisualizer
root = tkinter.Tk()
# 创建可视化对象（全局或在主循环里）
crypto_vis = CryptoVisualizer()

# --- 全局变量 ---
IDLE = 0.01
scale = 1
fixw, fixh = 0, 0
wscale = False
showcan = None
bufsize = 10240
th = None
soc = None
socks5 = None
img = None

PLAT = b''
if sys.platform == "win32":
    PLAT = b'win'
elif sys.platform == "darwin":
    PLAT = b'osx'
elif platform.system() == "Linux":
    PLAT = b'x11'


def SetSocket():
    global soc, host_en
    def byipv4(ip, port): return struct.pack(">BBBBBBBBH", 5, 1, 0, 1, ip[0], ip[1], ip[2], ip[3], port)
    def byhost(host, port):
        d = struct.pack(">BBBB", 5, 1, 0, 3); blen = len(host); d += struct.pack(">B", blen); d += host.encode(); d += struct.pack(">H", port)
        return d
    host = host_en.get()
    if not host: tkinter.messagebox.showinfo('提示', '主机地址设置错误！'); return
    hs = host.split(":");
    if len(hs) != 2: tkinter.messagebox.showinfo('提示', '主机地址格式错误！\n应为 IP地址:端口号'); return
    try:
        if socks5:
            ss = socks5.split(":");
            if len(ss) != 2: tkinter.messagebox.showinfo('提示', '代理设置错误！'); return
            soc = socket.socket(socket.AF_INET, socket.SOCK_STREAM); soc.connect((ss[0], int(ss[1]))); soc.sendall(struct.pack(">BB", 5, 0)); recv = soc.recv(2)
            soc.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if recv[1] != 0: tkinter.messagebox.showinfo('提示', '代理服务器回应错误！'); return
            if re.match(r'^\d+?\.\d+?\.\d+?\.\d+?:\d+$', host) is None: hand = byhost(hs[0], int(hs[1]))
            else: ip = [int(i) for i in hs[0].split(".")]; port = int(hs[1]); hand = byipv4(ip, port)
            soc.sendall(hand); rcv = b'';
            while len(rcv) != 10: rcv += soc.recv(10 - len(rcv))
            if rcv[1] != 0: tkinter.messagebox.showinfo('提示', '代理服务器回应错误！'); return
        else: soc = socket.socket(socket.AF_INET, socket.SOCK_STREAM); soc.connect((hs[0], int(hs[1])))
        soc.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception as e: tkinter.messagebox.showerror("连接错误", f"无法连接到服务器: {e}"); raise


def SetScale(x):
    global scale, wscale
    scale = float(x) / 100; wscale = True


def ShowProxy():
    global root
    def set_s5_addr():
        global socks5; socks5 = s5_en.get()
        if socks5 == "": socks5 = None
        pr.destroy()
    pr = tkinter.Toplevel(root); pr.title("代理设置"); s5v = tkinter.StringVar()
    s5_lab = tkinter.Label(pr, text="Socks5 主机:"); s5_en = tkinter.Entry(pr, show=None, font=('Arial', 14), textvariable=s5v)
    s5_btn = tkinter.Button(pr, text="确定", command=set_s5_addr)
    s5_lab.grid(row=0, column=0, padx=10, pady=10); s5_en.grid(row=0, column=1, padx=10, pady=10, ipadx=40)
    s5_btn.grid(row=1, columnspan=2, padx=10, pady=10); s5v.set("127.0.0.1:1082")


def ShowScreen():
    global showcan, th
    if showcan and showcan.winfo_exists():
        showcan.focus()
        return
    client_password = tkinter.simpledialog.askstring("需要身份验证", "请输入连接密码:", parent=root, show='*')
    if not client_password:
        return
    showcan = tkinter.Toplevel(root)
    showcan.title("正在连接...")
    showcan.protocol("WM_DELETE_WINDOW", on_showcan_close)
    th = threading.Thread(target=run, args=(client_password,))
    th.start()


def on_showcan_close():
    global soc, showcan
    try:
        if soc:
            soc.close()
    except Exception as e:
        print(f"关闭socket时出错: {e}")
    finally:
        soc = None
        if showcan:
            showcan.destroy()
            showcan = None


# --- UI 控件定义 (不变) ---
val = tkinter.StringVar(); host_lab = tkinter.Label(root, text="主机:"); host_en = tkinter.Entry(root, show=None, font=('Arial', 14), textvariable=val)
sca_lab = tkinter.Label(root, text="缩放:"); sca = tkinter.Scale(root, from_=10, to=100, orient=tkinter.HORIZONTAL, length=100, showvalue=100, resolution=1, tickinterval=50, command=SetScale)
proxy_btn = tkinter.Button(root, text="代理", command=ShowProxy); show_btn = tkinter.Button(root, text="连接", command=ShowScreen)
host_lab.grid(row=0, column=0, padx=10, pady=10); host_en.grid(row=0, column=1, padx=10, pady=0, ipadx=40); sca_lab.grid(row=1, column=0, padx=10, pady=10)
sca.grid(row=1, column=1, padx=10, pady=0, ipadx=100); proxy_btn.grid(row=2, column=0, padx=10, pady=10, ipadx=30); show_btn.grid(row=2, column=1, padx=10, pady=10, ipadx=30)
sca.set(100); val.set('127.0.0.1:8081'); root.title("远程控制端")
last_send = time.time()


def BindEvents(canvas, secure_conn: SecureConnection, crypto_vis):
    global scale, last_send

    def EventDo(data, event_type="UNKNOWN"):
        try:
            # 发送数据
            secure_conn.send(data)

            # 获取上一次使用的 nonce（SecureConnection 内部可以保存）
            nonce = getattr(secure_conn, 'last_nonce', b'\x00'*12)
            # AES-GCM 密文长度 = 明文长度 + 16 (AuthTag)
            ciphertext_len = len(data) + 16

            # 调用可视化日志，显示操作类型
            crypto_vis.on_encrypt(
                plaintext_len=len(data),
                nonce=nonce,
                ciphertext_len=ciphertext_len,
                op_type=event_type
            )
        except Exception as e:
            print(f"发送事件时出错: {e}")

    # 左键
    def LeftDown(e):
        return EventDo(struct.pack('>BBHH', 1, 100, int(e.x/scale), int(e.y/scale)), "Mouse Left Down")
    def LeftUp(e):
        return EventDo(struct.pack('>BBHH', 1, 117, int(e.x/scale), int(e.y/scale)), "Mouse Left Up")
    canvas.bind("<1>", LeftDown)
    canvas.bind("<ButtonRelease-1>", LeftUp)

    # 右键
    def RightDown(e):
        return EventDo(struct.pack('>BBHH', 3, 100, int(e.x/scale), int(e.y/scale)), "Mouse Right Down")
    def RightUp(e):
        return EventDo(struct.pack('>BBHH', 3, 117, int(e.x/scale), int(e.y/scale)), "Mouse Right Up")
    canvas.bind("<3>", RightDown)
    canvas.bind("<ButtonRelease-3>", RightUp)

    # 滚轮
    if PLAT in (b'win', b'osx'):
        def Wheel(e):
            direction = 0 if e.delta < 0 else 1
            return EventDo(struct.pack('>BBHH', 2, direction, int(e.x/scale), int(e.y/scale)), f"Mouse Wheel {'Down' if direction==0 else 'Up'}")
        canvas.bind("<MouseWheel>", Wheel)
    elif PLAT == b'x11':
        def WheelDown(e):
            return EventDo(struct.pack('>BBHH', 2, 0, int(e.x/scale), int(e.y/scale)), "Mouse Wheel Down")
        def WheelUp(e):
            return EventDo(struct.pack('>BBHH', 2, 1, int(e.x/scale), int(e.y/scale)), "Mouse Wheel Up")
        canvas.bind("<Button-4>", WheelUp)
        canvas.bind("<Button-5>", WheelDown)

    # 鼠标移动
    def Move(e):
        global last_send
        cu = time.time()
        if cu - last_send > IDLE:
            last_send = cu
            sx, sy = int(e.x/scale), int(e.y/scale)
            return EventDo(struct.pack('>BBHH', 4, 0, sx, sy), "Mouse Move")
    canvas.bind("<Motion>", Move)

    # 键盘
    def KeyDown(e):
        return EventDo(struct.pack('>BBHH', e.keycode, 100, int(e.x/scale), int(e.y/scale)), f"Key Press {e.keysym}")
    def KeyUp(e):
        return EventDo(struct.pack('>BBHH', e.keycode, 117, int(e.x/scale), int(e.y/scale)), f"Key Release {e.keysym}")
    canvas.bind("<KeyPress>", KeyDown)
    canvas.bind("<KeyRelease>", KeyUp)


def run(client_password: str):
    global wscale, fixh, fixw, soc, showcan, img
    try:
        SetSocket()

        # 1. 执行密钥交换，建立安全通道
        shared_secret = client_key_exchange(soc)
        print("密钥交换成功。")
        secure_conn = SecureConnection(soc, shared_secret)

        # 2. 在安全通道上发送密码进行认证
        secure_conn.send(client_password.encode())

        response = secure_conn.decrypt_and_read()
        if response != b'OK':
            tkinter.messagebox.showerror("连接失败", "密码错误或服务器拒绝连接。")
            on_showcan_close()
            return

        # 3. 发送平台信息
        secure_conn.send(PLAT)

        showcan.title("远程桌面")

        def recv_packet():
            decrypted_data = secure_conn.decrypt_and_read()
            packet_type = decrypted_data[0]
            data = decrypted_data[1:]
            return packet_type, data

        imtype, imb = recv_packet()
        data = np.frombuffer(imb, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        h, w, _ = img.shape; fixh, fixw = h, w

        imsh = cv2.cvtColor(img, cv2.COLOR_BGR2RGB); imi = Image.fromarray(imsh); imgTK = ImageTk.PhotoImage(image=imi)
        cv = tkinter.Canvas(showcan, width=w, height=h, bg="white"); cv.focus_set()

        BindEvents(cv, secure_conn, crypto_vis)

        cv.pack(); cv.create_image(0, 0, anchor=tkinter.NW, image=imgTK)

        h_s, w_s = int(h * scale), int(w * scale)
        cv.config(width=w_s, height=h_s)

        while True:
            if not showcan or not showcan.winfo_exists():
                break

            if wscale:
                h_s, w_s = int(fixh * scale), int(w * scale)
                cv.config(width=w_s, height=h_s); wscale = False

            imtype, imb = recv_packet()

            if imtype == 1:
                data = np.frombuffer(imb, dtype=np.uint8); img = cv2.imdecode(data, cv2.IMREAD_COLOR)
            elif imtype == 2:
                # <--- 2. 先解压，再用 pickle 解析 --->
                decompressed_data = zlib.decompress(imb)
                tiles_data = pickle.loads(decompressed_data)
                
                for x_tile, y_tile, encoded_tile in tiles_data:
                    tile_data = np.frombuffer(encoded_tile, dtype=np.uint8); tile_img = cv2.imdecode(tile_data, cv2.IMREAD_COLOR)

                    h_tile, w_tile, _ = tile_img.shape
                    if y_tile + h_tile <= img.shape[0] and x_tile + w_tile <= img.shape[1]:
                        img[y_tile:y_tile + h_tile, x_tile:x_tile + w_tile] = tile_img

            imt = cv2.resize(img, (w_s, h_s)); imsh = cv2.cvtColor(imt, cv2.COLOR_BGR2RGB); imi = Image.fromarray(imsh); imgTK.paste(imi)

    except Exception as e:
        print(f"主循环出错: {e}")
        on_showcan_close()
        if "目标计算机积极拒绝" in str(e):
            tkinter.messagebox.showerror("连接失败", "目标计算机积极拒绝连接。\n请检查IP地址和端口号是否正确，以及被控端程序是否已运行。")
        elif isinstance(e, ConnectionError):
            tkinter.messagebox.showerror("连接中断", f"与服务器的连接已断开: {e}")

root.mainloop()