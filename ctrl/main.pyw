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

root = tkinter.Tk()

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
    # ... 此函数内容不变 ...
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
            if recv[1] != 0: tkinter.messagebox.showinfo('提示', '代理服务器回应错误！'); return
            if re.match(r'^\d+?\.\d+?\.\d+?\.\d+?:\d+$', host) is None: hand = byhost(hs[0], int(hs[1]))
            else: ip = [int(i) for i in hs[0].split(".")]; port = int(hs[1]); hand = byipv4(ip, port)
            soc.sendall(hand); rcv = b'';
            while len(rcv) != 10: rcv += soc.recv(10 - len(rcv))
            if rcv[1] != 0: tkinter.messagebox.showinfo('提示', '代理服务器回应错误！'); return
        else: soc = socket.socket(socket.AF_INET, socket.SOCK_STREAM); soc.connect((hs[0], int(hs[1])))
    except Exception as e: tkinter.messagebox.showerror("连接错误", f"无法连接到服务器: {e}"); raise

def SetScale(x):
    # ... 此函数内容不变 ...
    global scale, wscale
    scale = float(x) / 100; wscale = True

def ShowProxy():
    # ... 此函数内容不变 ...
    global root
    def set_s5_addr():
        global socks5; socks5 = s5_en.get()
        if socks5 == "": socks5 = None
        pr.destroy()
    pr = tkinter.Toplevel(root); pr.title("代理设置"); s5v = tkinter.StringVar()
    s5_lab = tkinter.Label(pr, text="Socks5 主机:"); s5_en = tkinter.Entry(pr, show=None, font=('Arial', 14), textvariable=s5v)
    s5_btn = tkinter.Button(pr, text="确定", command=set_s5_addr)
    s5_lab.grid(row=0, column=0, padx=10, pady=10); s5_en.grid(row=0, column=1, padx=10, pady=10, ipadx=40)
    s5_btn.grid(row=1, columnspan=2, padx=10, pady=10); s5v.set("127.0.0.1:1080")

# --- 1. 修改 ShowScreen 函数以处理 UI 交互 ---
def ShowScreen():
    global showcan, th
    
    # 确保只能打开一个远程窗口
    if showcan and showcan.winfo_exists():
        showcan.focus()
        return

    # 步骤 1: (主线程) 弹出密码框获取密码
    client_password = tkinter.simpledialog.askstring("需要身份验证", "请输入连接密码:", parent=root, show='*')
    
    # 如果用户取消或未输入，则不执行任何操作
    if not client_password:
        return

    # 步骤 2: (主线程) 创建远程窗口的“容器”
    showcan = tkinter.Toplevel(root)
    showcan.title("正在连接...")
    showcan.protocol("WM_DELETE_WINDOW", on_showcan_close) # 绑定关闭事件

    # 步骤 3: (主线程) 将获取到的密码作为参数，启动后台线程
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
sca.set(100); val.set('172.20.10.3:8081'); root.title("远程控制端")
last_send = time.time()

def BindEvents(canvas):
    # ... 此函数内容完全不变 ...
    global soc, scale
    def EventDo(data):
        try:
            soc.sendall(data)
        except Exception as e: print(f"发送事件时出错: {e}")
    def LeftDown(e): return EventDo(struct.pack('>BBHH', 1, 100, int(e.x/scale), int(e.y/scale)))
    def LeftUp(e): return EventDo(struct.pack('>BBHH', 1, 117, int(e.x/scale), int(e.y/scale)))
    canvas.bind(sequence="<1>", func=LeftDown); canvas.bind(sequence="<ButtonRelease-1>", func=LeftUp)
    def RightDown(e): return EventDo(struct.pack('>BBHH', 3, 100, int(e.x/scale), int(e.y/scale)))
    def RightUp(e): return EventDo(struct.pack('>BBHH', 3, 117, int(e.x/scale), int(e.y/scale)))
    canvas.bind(sequence="<3>", func=RightDown); canvas.bind(sequence="<ButtonRelease-3>", func=RightUp)
    if PLAT == b'win' or PLAT == 'osx':
        def Wheel(e):
            if e.delta < 0: return EventDo(struct.pack('>BBHH', 2, 0, int(e.x/scale), int(e.y/scale)))
            else: return EventDo(struct.pack('>BBHH', 2, 1, int(e.x/scale), int(e.y/scale)))
        canvas.bind(sequence="<MouseWheel>", func=Wheel)
    elif PLAT == b'x11':
        def WheelDown(e): return EventDo(struct.pack('>BBHH', 2, 0, int(e.x/scale), int(e.y/scale)))
        def WheelUp(e): return EventDo(struct.pack('>BBHH', 2, 1, int(e.x/scale), int(e.y/scale)))
        canvas.bind(sequence="<Button-4>", func=WheelUp); canvas.bind(sequence="<Button-5>", func=WheelDown)
    def Move(e):
        global last_send; cu = time.time()
        if cu - last_send > IDLE: last_send = cu; sx, sy = int(e.x/scale), int(e.y/scale); return EventDo(struct.pack('>BBHH', 4, 0, sx, sy))
    canvas.bind(sequence="<Motion>", func=Move)
    def KeyDown(e): return EventDo(struct.pack('>BBHH', e.keycode, 100, int(e.x/scale), int(e.y/scale)))
    def KeyUp(e): return EventDo(struct.pack('>BBHH', e.keycode, 117, int(e.x/scale), int(e.y/scale)))
    canvas.bind(sequence="<KeyPress>", func=KeyDown); canvas.bind(sequence="<KeyRelease>", func=KeyUp)

# --- 2. 修改 run 函数以接收密码参数 ---
def run(client_password):
    global wscale, fixh, fixw, soc, showcan, img
    try:
        SetSocket()

        pass_bytes = client_password.encode()
        header = struct.pack('>I', len(pass_bytes))
        soc.sendall(header)
        soc.sendall(pass_bytes)
        
        response = soc.recv(2)
        if response != b'OK':
            tkinter.messagebox.showerror("连接失败", "密码错误或服务器拒绝连接。")
            on_showcan_close() # 认证失败，关闭窗口
            return

        soc.sendall(PLAT)
        
        showcan.title("远程桌面") # 认证成功后，更新窗口标题

        def recv_packet():
            # ... 此函数内容不变 ...
            header = b'';
            while len(header) < 5:
                chunk = soc.recv(5 - len(header));
                if not chunk: raise ConnectionError("连接丢失")
                header += chunk
            packet_type, length = struct.unpack(">BI", header)
            
            data = b'';
            while len(data) < length:
                chunk = soc.recv(min(length - len(data), bufsize));
                if not chunk: raise ConnectionError("连接丢失")
                data += chunk
            return packet_type, data

        imtype, imb = recv_packet()
        data = np.frombuffer(imb, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        h, w, _ = img.shape; fixh, fixw = h, w
        
        imsh = cv2.cvtColor(img, cv2.COLOR_BGR2RGB); imi = Image.fromarray(imsh); imgTK = ImageTk.PhotoImage(image=imi)
        cv = tkinter.Canvas(showcan, width=w, height=h, bg="white"); cv.focus_set()
        
        BindEvents(cv)
        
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
                tiles_data = pickle.loads(imb)
                for x_tile, y_tile, encoded_tile in tiles_data:
                    tile_data = np.frombuffer(encoded_tile, dtype=np.uint8); tile_img = cv2.imdecode(tile_data, cv2.IMREAD_COLOR)
                    
                    h_tile, w_tile, _ = tile_img.shape
                    img[y_tile:y_tile+h_tile, x_tile:x_tile+w_tile] = tile_img
            
            imt = cv2.resize(img, (w_s, h_s)); imsh = cv2.cvtColor(imt, cv2.COLOR_BGR2RGB); imi = Image.fromarray(imsh); imgTK.paste(imi)

    except Exception as e:
        print(f"主循环出错: {e}")
        on_showcan_close() # 出现任何错误都确保关闭窗口
        if "目标计算机积极拒绝" in str(e):
             tkinter.messagebox.showerror("连接失败", "目标计算机积极拒绝连接。\n请检查IP地址和端口号是否正确，以及被控端程序是否已运行。")

root.mainloop()