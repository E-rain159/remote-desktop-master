# Python Remote Desktop

一个基于 Python 的轻量级远程桌面控制项目，包含：

- `bectrl`：被控端，负责屏幕采集、图像传输和执行输入事件
- `ctrl`：控制端，负责连接远程主机、显示画面并发送鼠标键盘操作

当前目录中较新的版本入口为：

- 控制端：`ctrl/main_c_1_8.py`
- 被控端：`bectrl/main_bec_1_8.py`

## 功能特性

- 实时远程桌面画面查看
- 鼠标移动、左右键、滚轮事件转发
- 键盘事件转发
- 基于分块差异传输的屏幕更新
- 使用 `zlib` 压缩差异块数据
- 基于 ECDH + HKDF + AES-GCM 的加密通信
- 连接前设置会话密码，减少未授权接入
- 支持控制端配置 SOCKS5 代理

## 项目结构

```text
remote-desktop-master/
├─ bectrl/                 # 被控端
│  ├─ main_bec_1_8.py      # 被控端主程序
│  ├─ secure_comm.py       # 安全通信逻辑
│  ├─ net_protocol.py      # 网络协议相关代码
│  └─ ...
├─ ctrl/                   # 控制端
│  ├─ main_c_1_8.py        # 控制端主程序
│  ├─ secure_comm.py       # 安全通信逻辑
│  ├─ crypto_visualizer.py # 加密过程可视化
│  └─ ...
├─ requirements.txt
└─ README.md
```

## 运行环境

- Windows 环境优先
- Python 3.10 及以上

说明：

- 项目中使用了 `tkinter`、`pyautogui`、`mouse`、`mss`、`opencv-python`、`Pillow`、`numpy`、`cryptography`
- 现有 `requirements.txt` 未完全覆盖实际依赖，首次运行前建议手动补齐

## 安装依赖

先安装仓库中已有依赖：

```bash
pip install -r requirements.txt
```

再补充项目实际运行需要但 `requirements.txt` 尚未列出的依赖：

```bash
pip install mss cryptography
```

如果你使用的是较新的 Python 版本，个别包版本可能需要自行调整。

## 启动方式

### 1. 启动被控端

在被控端机器上运行：

```bash
python bectrl/main_bec_1_8.py
```

程序启动后会先弹出密码输入框，用于设置本次连接密码。随后默认监听：

```text
0.0.0.0:8081
```

### 2. 启动控制端

在控制端机器上运行：

```bash
python ctrl/main_c_1_8.py
```

默认连接地址为：

```text
127.0.0.1:8081
```

如果是跨机器连接，请将地址改为被控端主机的实际 IP 和端口。

点击“连接”后，输入刚才在被控端设置的密码，认证成功后即可看到远程桌面并开始控制。

## 工作流程

1. 被控端启动并监听 TCP 端口
2. 控制端建立连接
3. 双方完成 ECDH 密钥交换
4. 通过 HKDF 派生对称密钥
5. 后续数据通过 AES-GCM 加密传输
6. 被控端发送首帧全图，之后优先发送差异分块
7. 控制端将鼠标和键盘事件回传给被控端执行

## 注意事项

- 该项目更适合作为学习远程控制、屏幕传输和安全通信机制的示例工程
- 被控端会真实执行本地鼠标和键盘操作，请仅在可信环境中使用
- 若需要跨公网使用，建议配合端口映射、内网穿透或代理，并进一步完善认证、异常恢复和权限控制
- 部分历史文件为不同迭代版本，命名中带 `1_4`、`1_7`、`1_8` 等标记

## 已知问题

- `requirements.txt` 依赖不完整
- 仓库中存在历史版本文件，入口较多，初次阅读时容易混淆
- 项目当前没有自动化测试
- 默认监听地址和端口写死在代码中，需要手动修改

## 参考

- Rust 版本参考：<https://github.com/pysrc/diffscreen>
- 演示/讲解视频：
  - <https://www.bilibili.com/video/BV1Nk4y117f2/>
  - <https://www.bilibili.com/video/BV1oz4y1o7fx/>
  - <https://www.bilibili.com/video/BV1jA411J7Jj/>
  - <https://www.bilibili.com/video/BV1va4y1j7Q8/>
  - <https://www.bilibili.com/video/BV1e54y1y7eq/>

## License

本项目采用仓库内的 `LICENSE`。
