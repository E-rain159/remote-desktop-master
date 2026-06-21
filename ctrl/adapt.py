# proxy_adapter.py
import socket
import threading
import time
import select

class ProxyAdapter:
    def __init__(self, listen_port=1082, target_host='127.0.0.1', target_port=8081):
        self.listen_port = listen_port
        self.target_host = target_host
        self.target_port = target_port
        
    def handle_client(self, client_sock):
        """处理客户端连接"""
        server_sock = None
        
        try:
            print(f"[适配器] 新客户端连接")
            
            # === 关键部分：模拟SOCKS5代理 ===
            # 1. 接收客户端的SOCKS5握手
            print(f"[适配器] 等待SOCKS5握手...")
            handshake = client_sock.recv(1024)
            print(f"[适配器] 收到握手: {handshake.hex()[:20]}...")
            
            # 2. 响应SOCKS5握手（无认证）
            client_sock.sendall(b'\x05\x00')
            print(f"[适配器] 发送SOCKS5响应")
            
            # 3. 接收连接请求
            request = client_sock.recv(1024)
            if len(request) < 10:
                print(f"[适配器] 请求格式错误")
                return
                
            # 解析请求
            ver, cmd, _, atyp = request[:4]
            
            if cmd != 1:  # 只支持CONNECT
                print(f"[适配器] 不支持的命令: {cmd}")
                client_sock.sendall(b'\x05\x07\x00\x01\x00\x00\x00\x00\x00\x00')
                return
            
            # 4. 连接到目标服务器
            print(f"[适配器] 连接到目标服务器 {self.target_host}:{self.target_port}...")
            server_sock = socket.socket()
            server_sock.settimeout(10)
            server_sock.connect((self.target_host, self.target_port))
            print(f"[适配器] ✅ 服务器连接成功")
            
            # 5. 发送成功响应给客户端
            client_sock.sendall(b'\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00')
            print(f"[适配器] 发送连接成功响应")
            
            # === 关键：给服务器时间发送ECDH公钥 ===
            print(f"[适配器] 等待服务器可能发送的数据...")
            time.sleep(0.5)  # 给服务器0.5秒时间
            
            # 检查服务器是否发送了数据
            server_sock.setblocking(False)
            ready = select.select([server_sock], [], [], 0.1)
            
            server_data = b''
            if ready[0]:
                # 服务器已经发送了数据
                while True:
                    try:
                        chunk = server_sock.recv(4096)
                        if chunk:
                            server_data += chunk
                            print(f"[适配器] 从服务器接收: {len(chunk)} 字节")
                        else:
                            break
                    except:
                        break
                
                if server_data:
                    print(f"[适配器] 服务器发送了 {len(server_data)} 字节数据")
                    print(f"[适配器] 数据首字节: 0x{server_data[0]:02x}")
                    
                    # 立即转发给客户端
                    client_sock.sendall(server_data)
                    print(f"[适配器] ✅ 已转发服务器数据到客户端")
            
            server_sock.setblocking(True)
            
            # 6. 开始双向数据转发
            print(f"[适配器] 开始双向数据转发...")
            self.forward_data(client_sock, server_sock)
            
        except Exception as e:
            print(f"[适配器] 错误: {e}")
            import traceback
            traceback.print_exc()
        finally:
            try:
                if server_sock:
                    server_sock.close()
                client_sock.close()
                print(f"[适配器] 连接关闭")
            except:
                pass
    
    def forward_data(self, client, server):
        """双向数据转发"""
        import select
        
        timeout = 60  # 60秒超时
        last_activity = time.time()
        
        try:
            while True:
                # 设置超时检查
                remaining = timeout - (time.time() - last_activity)
                if remaining <= 0:
                    print(f"[适配器] 连接超时")
                    break
                
                # 监控两个socket
                readable, _, _ = select.select([client, server], [], [], 1.0)
                
                if readable:
                    last_activity = time.time()
                    
                    for sock in readable:
                        try:
                            if sock is client:
                                # 客户端 -> 服务器
                                data = client.recv(4096)
                                if data:
                                    print(f"[适配器] 客户端→服务器: {len(data)} 字节")
                                    server.sendall(data)
                                else:
                                    print(f"[适配器] 客户端关闭连接")
                                    return
                            else:
                                # 服务器 -> 客户端
                                data = server.recv(4096)
                                if data:
                                    print(f"[适配器] 服务器→客户端: {len(data)} 字节")
                                    client.sendall(data)
                                else:
                                    print(f"[适配器] 服务器关闭连接")
                                    return
                        except Exception as e:
                            print(f"[适配器] 转发错误: {e}")
                            return
                else:
                    # 没有数据，检查超时
                    if time.time() - last_activity > timeout:
                        print(f"[适配器] 连接空闲超时")
                        break
                        
        except Exception as e:
            print(f"[适配器] 转发循环错误: {e}")
    
    def start(self):
        server = socket.socket()
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(('127.0.0.1', self.listen_port))
        server.listen(5)
        
        print(f"[适配器] ╔══════════════════════════════════════╗")
        print(f"[适配器] ║     代理适配器已启动                ║")
        print(f"[适配器] ╠══════════════════════════════════════╣")
        print(f"[适配器] ║ 监听端口: 127.0.0.1:{self.listen_port}       ║")
        print(f"[适配器] ║ 目标服务器: {self.target_host}:{self.target_port} ║")
        print(f"[适配器] ╚══════════════════════════════════════╝")
        print(f"[适配器] 等待客户端连接...")
        
        try:
            while True:
                client, addr = server.accept()
                print(f"[适配器] 新连接来自: {addr}")
                thread = threading.Thread(target=self.handle_client, args=(client,))
                thread.daemon = True
                thread.start()
        except KeyboardInterrupt:
            print(f"\n[适配器] 正在关闭...")
        finally:
            server.close()

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='代理适配器')
    parser.add_argument('--port', type=int, default=1082, help='监听端口 (默认: 1082)')
    parser.add_argument('--target', default='127.0.0.1', help='目标服务器地址')
    parser.add_argument('--target-port', type=int, default=8081, help='目标服务器端口')
    
    args = parser.parse_args()
    
    adapter = ProxyAdapter(
        listen_port=args.port,
        target_host=args.target,
        target_port=args.target_port
    )
    
    adapter.start()

if __name__ == "__main__":
    main()