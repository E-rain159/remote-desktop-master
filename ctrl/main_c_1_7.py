import tkinter
import tkinter.messagebox
import struct
import socket
import numpy as np
from PIL import Image, ImageTk
import threading
import re
from cv2 import cv2
import time
import sys
import platform
import pickle # 引入 pickle 用于处理瓦片数据
import os
from crypto_debug import CryptoVisualizer # 引入可视化模块

from tkinter import simpledialog

from encryption import encrypt_data, decrypt_data

import queue
import threading

root = tkinter.Tk()
# 全局队列，所有事件都放入这里，由线程发送
event_queue = queue.Queue(maxsize=1024)
last_mouse_event = None
mouse_lock = threading.Lock()  # 保护last_mouse_event


# 画面周期
IDLE = 0.03

# 放缩大小
scale = 1

# 原传输画面尺寸
fixw, fixh = 0, 0

# 放缩标志
wscale = False

# 屏幕显示画布
showcan = None

# socket缓冲区大小
bufsize = 10240

# 线程
th = None

# socket
soc = None

# socks5
socks5 = None

# 平台
PLAT = b''
if sys.platform == "win32":
    PLAT = b'win'
elif sys.platform == "darwin":
    PLAT = b'osx'
elif platform.system() == "Linux":
    PLAT = b'x11'

# --- 优化后的输入发送线程 ---
def input_sender(sock):
    """统一发送所有事件，包括鼠标移动"""
    global last_mouse_event
    while True:
        try:
            # 鼠标移动每30ms发送一次
            with mouse_lock:
                if last_mouse_event:
                    sx, sy = last_mouse_event
                    data = struct.pack('>BBHH', 4, 0, sx, sy)
                    encrypted_data = encrypt_data(data)
                    sock.sendall(encrypted_data)
                    last_mouse_event = None

            # 发送队列里的其他事件
            while not event_queue.empty():
                packet = event_queue.get()
                sock.sendall(packet)

            time.sleep(0.03)
        except Exception as e:
            print("输入发送线程异常:", e)
            break


# 初始化socket
def SetSocket():
    # ... 此函数内容不变 ...
    global soc, host_en

    def byipv4(ip, port):
        return struct.pack(">BBBBBBBBH", 5, 1, 0, 1, ip[0], ip[1], ip[2], ip[3], port)

    def byhost(host, port):
        d = struct.pack(">BBBB", 5, 1, 0, 3)
        blen = len(host)
        d += struct.pack(">B", blen)
        d += host.encode()
        d += struct.pack(">H", port)
        return d
    host = host_en.get()
    if host is None:
        tkinter.messagebox.showinfo('提示', 'Host设置错误！')
        return
    hs = host.split(":")
    if len(hs) != 2:
        tkinter.messagebox.showinfo('提示', 'Host设置错误！')
        return
    if socks5 is not None:
        ss = socks5.split(":")
        if len(ss) != 2:
            tkinter.messagebox.showinfo('提示', '代理设置错误！')
            return
        soc = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        soc.connect((ss[0], int(ss[1])))
        soc.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        soc.sendall(struct.pack(">BB", 5, 0))
        recv = soc.recv(2)
        if recv[1] != 0:
            tkinter.messagebox.showinfo('提示', '代理回应错误！')
            return
        if re.match(r'^\d+?\.\d+?\.\d+?\.\d+?:\d+$', host) is None:
            # host 域名访问
            hand = byhost(hs[0], int(hs[1]))
            soc.sendall(hand)
        else:
            # host ip访问
            ip = [int(i) for i in hs[0].split(".")]
            port = int(hs[1])
            hand = byipv4(ip, port)
            soc.sendall(hand)
        # 代理回应
        rcv = b''
        while len(rcv) != 10:
            rcv += soc.recv(10-len(rcv))
        if rcv[1] != 0:
            tkinter.messagebox.showinfo('提示', '代理回应错误！')
            return
    else:
        soc = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        soc.connect((hs[0], int(hs[1])))

def SetScale(x):
    global scale, wscale
    scale = float(x) / 100
    wscale = True


def ShowProxy():
    global root

    def set_s5_addr():
        global socks5
        socks5 = s5_en.get()
        if socks5 == "":
            socks5 = None
        pr.destroy()
    pr = tkinter.Toplevel(root)
    s5v = tkinter.StringVar()
    s5_lab = tkinter.Label(pr, text="Socks5 Host:")
    s5_en = tkinter.Entry(pr, show=None, font=('Arial', 14), textvariable=s5v)
    s5_btn = tkinter.Button(pr, text="OK", command=set_s5_addr)
    s5_lab.grid(row=0, column=0, padx=10, pady=10, ipadx=0, ipady=0)
    s5_en.grid(row=0, column=1, padx=10, pady=10, ipadx=40, ipady=0)
    s5_btn.grid(row=1, column=0, padx=10, pady=10, ipadx=30, ipady=0)
    s5v.set("127.0.0.1:88") #socks服务器 


def ShowScreen():
    # ... 此函数内容不变 ...
    global showcan, root, soc, th, wscale, USER_PASSWORD
    # 弹窗输入密码
    USER_PASSWORD = PromptPassword()
    if USER_PASSWORD is None:
        return  # 用户取消，直接退出
    if showcan is None:
        wscale = True
        showcan = tkinter.Toplevel(root)
        th = threading.Thread(target=run)
        th.start()
    else:
        soc.close()
        showcan.destroy()

# --- UI 控件定义 (不变) ---
val = tkinter.StringVar()
host_lab = tkinter.Label(root, text="Host:")
host_en = tkinter.Entry(root, show=None, font=('Arial', 14), textvariable=val)
sca_lab = tkinter.Label(root, text="Scale:")
sca = tkinter.Scale(root, from_=10, to=100, orient=tkinter.HORIZONTAL, length=100,
                    showvalue=100, resolution=0.1, tickinterval=50, command=SetScale)
proxy_btn = tkinter.Button(root, text="Proxy", command=ShowProxy)
show_btn = tkinter.Button(root, text="Show", command=ShowScreen)
host_lab.grid(row=0, column=0, padx=10, pady=10, ipadx=0, ipady=0)
host_en.grid(row=0, column=1, padx=0, pady=0, ipadx=40, ipady=0)
sca_lab.grid(row=1, column=0, padx=10, pady=10, ipadx=0, ipady=0)
sca.grid(row=1, column=1, padx=0, pady=0, ipadx=100, ipady=0)
proxy_btn.grid(row=2, column=0, padx=0, pady=10, ipadx=30, ipady=0)
show_btn.grid(row=2, column=1, padx=0, pady=10, ipadx=30, ipady=0)
sca.set(100)
val.set('172.25.178.255:8080') # 客户端IP

last_send = time.time()

# --- 2. 修改 BindEvents 以集成加密发送 ---
def BindEvents(canvas):
    """绑定鼠标和键盘事件"""
    global last_mouse_event
    crypto_vis = CryptoVisualizer(root, width=256, height=256)
    def EventDo(data):
        """放入队列，由 input_sender 线程发送"""
        try:
            encrypted_data = encrypt_data(data)
            crypto_vis.update(data, encrypted_data)
            header = struct.pack('>I', len(encrypted_data))
            soc.sendall(header)
            # 再发送加密数据
            soc.sendall(encrypted_data)
        except Exception as e:
            print(f"Send event error: {e}")

    # 鼠标左键
    def LeftDown(e):
        return EventDo(struct.pack('>BBHH', 1, 100, int(e.x/scale), int(e.y/scale)))
    def LeftUp(e):
        return EventDo(struct.pack('>BBHH', 1, 117, int(e.x/scale), int(e.y/scale)))
    canvas.bind("<Button-1>", LeftDown)
    canvas.bind("<ButtonRelease-1>", LeftUp)

    # 鼠标右键
    def RightDown(e):
        return EventDo(struct.pack('>BBHH', 3, 100, int(e.x/scale), int(e.y/scale)))
    def RightUp(e):
        return EventDo(struct.pack('>BBHH', 3, 117, int(e.x/scale), int(e.y/scale)))
    canvas.bind("<Button-3>", RightDown)
    canvas.bind("<ButtonRelease-3>", RightUp)

    # 鼠标滚轮
    if PLAT == b'win' or PLAT == b'osx':
        def Wheel(e):
            val = 0 if e.delta < 0 else 1
            return EventDo(struct.pack('>BBHH', 2, val, int(e.x/scale), int(e.y/scale)))
        canvas.bind("<MouseWheel>", Wheel)
    elif PLAT == b'x11':
        canvas.bind("<Button-4>", lambda e: EventDo(struct.pack('>BBHH', 2, 1, int(e.x/scale), int(e.y/scale))))
        canvas.bind("<Button-5>", lambda e: EventDo(struct.pack('>BBHH', 2, 0, int(e.x/scale), int(e.y/scale))))

    # 鼠标移动
    def Move(e):
        global last_mouse_event
        with mouse_lock:
            last_mouse_event = (int(e.x/scale), int(e.y/scale))
    canvas.bind("<Motion>", Move)

    # 键盘事件
    def KeyDown(e):
        return EventDo(struct.pack('>BBHH', e.keycode, 100, int(e.x/scale), int(e.y/scale)))
    def KeyUp(e):
        return EventDo(struct.pack('>BBHH', e.keycode, 117, int(e.x/scale), int(e.y/scale)))
    canvas.bind("<KeyPress>", KeyDown)
    canvas.bind("<KeyRelease>", KeyUp)

    # 确保Canvas获取焦点
    canvas.focus_set()
    canvas.bind("<Enter>", lambda e: canvas.focus_set())

def PromptPassword():
    """弹出密码输入框，让用户输入被控端指定密码"""
    pw = tkinter.simpledialog.askstring("身份验证", "请输入远程主机密码:", show="*")
    if pw is None or pw == "":
        tkinter.messagebox.showwarning("提示", "未输入密码，无法连接")
        return None
    return pw.encode()  # 转成 bytes


def do_authentication(timeout=5):
    """
    返回 True 表示认证成功
    """
    global USER_PASSWORD
    if USER_PASSWORD is None:
        return False

    try:
        soc.settimeout(timeout)
        # 1. 接收挑战
        nonce = b''
        while len(nonce) < 16:
            chunk = soc.recv(16 - len(nonce))
            if not chunk: return False
            nonce += chunk
        soc.settimeout(None)

        # 2. 构造响应
        resp = USER_PASSWORD + nonce
        encrypted_resp = encrypt_data(resp)

        soc.sendall(struct.pack(">I", len(encrypted_resp)))
        soc.sendall(encrypted_resp)

        # 3. 接收结果
        result = soc.recv(2)
        return result == b'OK'

    except Exception as e:
        print("认证失败:", e)
        return False
    
# --- 3. 重构 run 函数以集成加密接收和瓦片处理 ---
# ------------------ run 改为非阻塞 ------------------
def run():
    global showcan, img, fixh, fixw

    SetSocket()
    soc.sendall(PLAT)

    # 启动统一事件发送线程
    threading.Thread(target=input_sender, args=(soc,), daemon=True).start()

    if not do_authentication():
        tkinter.messagebox.showerror("错误", "身份验证失败")
        soc.close()
        return

    def recv_encrypted_packet():
        """辅助函数：接收并解密一个数据包"""
        # 接收5字节头部 (类型+加密后长度)
        header = b''
        while len(header) < 5:
            chunk = soc.recv(5 - len(header))
            if not chunk: raise ConnectionError("Connection lost while receiving header")
            header += chunk
        packet_type, encrypted_len = struct.unpack(">BI", header)

        # 根据长度接收完整的加密数据
        encrypted_data = b''
        while len(encrypted_data) < encrypted_len:
            chunk = soc.recv(min(encrypted_len - len(encrypted_data), bufsize))
            if not chunk: raise ConnectionError("Connection lost while receiving data")
            encrypted_data += chunk
        
        # 解密并返回类型和解密后的数据
        return packet_type, decrypt_data(encrypted_data)

    # 接收第一帧
    def recv_first_frame():
        imtype, imb = recv_encrypted_packet()
        data = np.frombuffer(imb, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        return img

    img = recv_first_frame()
    fixh, fixw = img.shape[:2]

    # 创建Canvas
    imsh = cv2.cvtColor(img, cv2.COLOR_BGR2RGBA)
    imi = Image.fromarray(imsh)
    imgTK = ImageTk.PhotoImage(image=imi)
    cv = tkinter.Canvas(showcan, width=fixw, height=fixh, bg="white")
    cv.focus_set()
    BindEvents(cv)
    cv.pack()
    img_item = cv.create_image(0, 0, anchor=tkinter.NW, image=imgTK)
    cv.image = imgTK  # 保持引用

    w, h = int(fixw*scale), int(fixh*scale)
    cv.config(width=w, height=h)

    # ------------------ 接收线程 ------------------
    def recv_loop():
        global img
        while True:
            try:
                imtype, imb = recv_encrypted_packet()
                if imtype == 1:
                    data = np.frombuffer(imb, dtype=np.uint8)
                    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
                elif imtype == 2:
                    tiles_data = pickle.loads(imb)
                    for x_tile, y_tile, encoded_tile in tiles_data:
                        tile_data = np.frombuffer(encoded_tile, dtype=np.uint8)
                        tile_img = cv2.imdecode(tile_data, cv2.IMREAD_UNCHANGED)
                        h_tile, w_tile = tile_img.shape[:2]
                        img[y_tile:y_tile+h_tile, x_tile:x_tile+w_tile] = tile_img
            except Exception as e:
                print("recv_loop error:", e)
                break

    threading.Thread(target=recv_loop, daemon=True).start()

    # ------------------ UI刷新 ------------------
    def update_canvas():
        nonlocal cv, img_item, cv, w, h
        if img is not None:
            imt = cv2.resize(img, (w, h))
            imsh = cv2.cvtColor(imt, cv2.COLOR_BGR2RGBA)
            imi = Image.fromarray(imsh)
            new_imgTK = ImageTk.PhotoImage(image=imi)
            cv.itemconfig(img_item, image=new_imgTK)
            cv.image = new_imgTK
        showcan.after(33, update_canvas)  # 30fps刷新

    update_canvas()

        
root.mainloop()