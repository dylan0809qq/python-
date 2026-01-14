import socket  
import threading 
import time  
from file import File  
import os

# 定義指令常數，用於控制伺服器與客戶端的通訊
DISCONNECT = "!DIST"  # 斷開連線指令
SEND_MSG = "!MSG"  # 發送訊息指令
BACK = "!BACK"  # (未使用)
FILE = "!FILE"  # 傳輸檔案指令
doList = [DISCONNECT, SEND_MSG, BACK, FILE]  # 可執行指令列表

class Server:
    def __init__(self, port, buff, limit=5):
        """
        初始化伺服器，設定監聽的 IP、Port 及緩衝區大小
        :param port: 伺服器監聽的端口
        :param buff: 緩衝區大小 (影響接收數據的字節數)
        :param limit: 允許的最大連線數，預設為 5
        """
        self.bind_port = port
        self.buff = buff
        self.clients = []  # 用於存儲所有已連接的客戶端 socket
        self.listen_control_bln = True  # 用於控制伺服器是否繼續運行
        self.bind_ip = socket.gethostbyname(socket.gethostname())  # 取得本機 IP
        self.address = (self.bind_ip, self.bind_port)  # 組成監聽地址
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)  # 創建 TCP Socket
        self.server.bind(self.address)  # 綁定 IP 與 Port
        self.server.listen(limit)  # 設定最大連線數
        self.received_files = {}  # 存儲收到的檔案，格式為 {客戶端地址: 檔案路徑}
        print("[*] Listening on %s:%d " % self.address)
        
        # 啟動伺服器端輸入線程，允許伺服器管理員手動輸入指令
        self.server_input_thread = threading.Thread(target=self.server_input)
        self.server_input_thread.start()
    
    def accept(self):
        """
        監聽並接受新的客戶端連線，為每個客戶端啟動接收訊息的執行緒
        """
        print("Server is listening...")
        while self.listen_control_bln:
            try:
                # 接受新的客戶端連線
                new_conn_socket, address = self.server.accept()
                new_conn_socket.send("connect success".encode('utf-8'))  # 傳送成功連線訊息
                self.clients.append(new_conn_socket)  # 將新連線加入客戶端列表
                print(f"{address} connected successfully!")
                
                # 為新客戶端啟動獨立執行緒處理訊息接收
                th_receive = threading.Thread(target=self.receive_msg, args=(new_conn_socket, address))
                th_receive.start()
            except Exception as connect_e:
                print(connect_e)
                print("server close")
                self.listen_control_bln = False
                break
    
    def broadcast(self, sender, msg):
        """
        廣播訊息給所有已連接的客戶端，排除發送者
        :param sender: 發送訊息的客戶端 (None 表示來自伺服器)
        :param msg: 要發送的訊息
        """
        for client in self.clients:
            if client != sender:  # 避免回傳給發送者
                try:
                    client.send(msg.encode('utf-8'))  # 發送訊息
                except:
                    self.clients.remove(client)  # 移除失效的客戶端
    
    def receive_msg(self, client, address):
        """
        接收客戶端發送的訊息，並根據指令執行相應操作
        :param client: 客戶端的 socket 物件
        :param address: 客戶端的位址
        """
        print(f"{address} -> connected!")
        while True:
            try:
                data = client.recv(self.buff)  # 接收客戶端數據
                if data:
                    msg = data.decode(encoding="utf-8")  # 解碼為字串
                    if msg == DISCONNECT:
                        self.client_close(client, address)  # 客戶端請求斷線
                        break
                    elif msg == FILE:
                        # 開始接收檔案
                        file = File(client, self.buff)
                        success = file.receive_file()
                        file_path = file.get_path()
                        
                        # 等待檔案寫入完成
                        time.sleep(1)
                        
                        if success and file_path and os.path.exists(file_path):
                            print(f"File received successfully. Stored at {file_path}")
                            self.received_files[address] = file_path  # 記錄檔案路徑
                            
                            # 廣播給其他客戶端
                            self.broadcast(client, FILE)
                            for other_client in self.clients:
                                if other_client != client:
                                    try:
                                        print(f"Forwarding file to {other_client}")
                                        other_client.send(FILE.encode('utf-8'))
                                        file_transfer = File(other_client, self.buff)
                                        file_transfer.send_file(file_path)
                                        print(f"File successfully forwarded to {other_client}")
                                    except Exception as e:
                                        print(f"檔案發送錯誤: {e}")
                                        self.clients.remove(other_client)
                        else:
                            print(f"檔案接收成功，但找不到檔案 {file_path}，無法轉發。")
                    else:
                        print(f"Received from {address}: {msg}")
                        self.broadcast(client, msg)  # 廣播一般訊息
            except Exception as receive_error:
                print("接收錯誤:", receive_error)
                break
    
    def server_input(self):
        """
        允許伺服器端手動輸入指令來控制伺服器或發送訊息
        """
        while True:
            print("選擇操作: [!MSG, !FILE, !DIST]")
            action = input("輸入指令: ")
            if action == SEND_MSG:
                msg = input("輸入訊息: ")
                self.broadcast(None, msg)  # 廣播伺服器訊息
            elif action == FILE:
                file_path = File(self.server, self.buff).select_file()  # 選擇檔案
                if file_path:
                    self.broadcast(None, FILE)  # 通知所有客戶端即將傳輸檔案
                    for client in self.clients:
                        try:
                            file = File(client, self.buff)
                            file.send_file(file_path)  # 傳送檔案
                        except Exception as e:
                            print(f"檔案發送錯誤: {e}")
                            self.clients.remove(client)
                    print("File broadcast complete.")
            elif action == DISCONNECT:
                self.disconnect()
                break
    
    def client_close(self, client, address):
        """
        關閉指定的客戶端連線
        :param client: 要關閉的客戶端 socket
        :param address: 客戶端的位址
        """
        if client in self.clients:
            self.clients.remove(client)  # 從客戶端列表移除
        print(f"{address} : disconnect")
        client.close()  # 關閉 socket 連線
    
    def disconnect(self):
        """
        關閉伺服器並斷開所有客戶端連線
        """
        print("server 關閉")
        for client in self.clients:
            client.close()  # 關閉所有客戶端連線
        self.clients.clear()  # 清空客戶端列表
        self.server.close()  # 關閉伺服器
        self.listen_control_bln = False  # 停止監聽
