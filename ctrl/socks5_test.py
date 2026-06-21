# check_server.py
import socket
import sys

def check_server_alive():
    host = "172.25.178.255"
    port = 8081
    
    print(f"检查服务器 {host}:{port}...")
    
    # 1. 先ping测试（Windows）
    print("\n[1] Ping测试...")
    import os
    response = os.system(f"ping -n 1 {host}")
    if response == 0:
        print("✅ 服务器可达")
    else:
        print("❌ 服务器不可达")
        return False
    
    # 2. 端口扫描
    print("\n[2] 端口扫描...")
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3)
        result = sock.connect_ex((host, port))
        
        if result == 0:
            print(f"✅ 端口 {port} 开放")
            
            # 尝试读取一些数据
            try:
                data = sock.recv(1024)
                if data:
                    print(f"   收到数据: {data[:50]}...")
                else:
                    print("   端口开放但无数据")
            except:
                print("   端口开放但无法读取数据")
                
            return True
        else:
            print(f"❌ 端口 {port} 关闭 (错误代码: {result})")
            print("可能原因:")
            print("  - 被控端程序未运行")
            print("  - 防火墙阻止")
            print("  - 监听端口不是8081")
            
            # 测试常见端口
            common_ports = [8080, 8082, 8088, 8888, 3389, 5900]
            print(f"\n[3] 测试其他常见端口: {common_ports}")
            
            for p in common_ports:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(1)
                if sock.connect_ex((host, p)) == 0:
                    print(f"   ✅ 端口 {p} 开放！")
                    sock.close()
                    return True
                sock.close()
            
            return False
            
    except Exception as e:
        print(f"❌ 检查失败: {e}")
        return False
    finally:
        try:
            sock.close()
        except:
            pass

if __name__ == "__main__":
    if check_server_alive():
        print("\n🎉 服务器在线，请检查被控端程序是否运行")
    else:
        print("\n❌ 服务器不在线或端口未开放")
    
    input("\n按回车键退出...")