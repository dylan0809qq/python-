import socket
import threading
import time
from file import File

DISCONNECT = "!DIST"  
SEND_SMG = "!MSG"  
TEST = "!TEST"  
FILE = "!FILE"  
doList = [DISCONNECT, SEND_SMG, TEST, FILE]  

class Client:
    control_bln = True  # 控制線程執行的變數

    def __init__(self, port, buff):
        """
        初始化客戶端類別，設定基本參數並建立接收和發送訊息的線程。
        port: 通訊使用的埠號
        buff: 緩衝區大小（每次接收或發送訊息的最大字節數）
        """
        self.port = port
        self.buff = buff
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)  # 創建 TCP socket
        self.th_receive = threading.Thread(target=self.receive_msg)  # 接收訊息的線程
        self.th_send = threading.Thread(target=self.client_input)  # 處理用戶輸入的線程

    def connect(self):
        """
        讓客戶端與伺服器建立連線，使用者需輸入伺服器的 IP 位址。
        """
        conn_address = input("Enter the server IP address: ")  # 提示使用者輸入伺服器 IP 位址
        try:
            conn_status = self.socket.connect_ex((conn_address, self.port))  # 嘗試連接伺服器
            if conn_status == 0:
                print(f"find the server : {conn_address}")
            else:
                print("can't find server to connect")
                return
        except Exception as connect_e:
            self.socket.close()  # 若連接失敗則關閉 socket
            print(connect_e)
            return

        self.socket_start()  # 啟動訊息接收與用戶輸入的線程

    def socket_start(self):
        """
        啟動接收訊息與用戶輸入的線程。
        """
        try:
            self.th_send.start()  # 啟動處理用戶輸入的線程
            self.th_receive.start()  # 啟動接收訊息的線程
        except Exception as th_error:
            print(th_error)

    def client_input(self):
        """
        處理使用者輸入，提供多種操作選擇（中斷連線、傳送訊息、測試訊息、傳送檔案）。
        """
        while self.control_bln:
            try:
                print("Choose move [!DIST, !MSG, !TEST, !FILE]")  # 提供使用者選擇的操作
                msg = input("What to do: ")
                while msg not in doList:
                    print("Wrong code，Try again [!DIST, !MSG, !TEST, !FILE]")
                    msg = input("What to do: ")

                if msg == DISCONNECT:
                    self.disconnect()  # 執行中斷連線
                    break
                elif msg == SEND_SMG:
                    message = input("Type your message: ")
                    self.send_msg(message)  # 傳送一般訊息
                    print("Message sent successfully.")
                elif msg == TEST:
                    self.send_msg("TEST CONNECTION")  # 傳送測試訊息
                    print("Test message sent.")
                elif msg == FILE:
                    self.send_msg(FILE)  # 傳送檔案指令，準備發送檔案
                    file = File(self.socket, self.buff)
                    file_path = file.select_file()  # 讓使用者選擇檔案
                    if file_path:
                        success = file.send_file(file_path)  # 傳送檔案
                        print("File sent successfully." if success else "File transmission failed.")
            except Exception as send_error:
                print("發送錯誤:", send_error)
                break

    def send_msg(self, msg):
        """
        傳送訊息給伺服器。
        msg: 要傳送的訊息內容
        """
        if self.control_bln:
            try:
                self.socket.send(msg.encode('utf-8'))
            except Exception as send_error:
                print("ERROR:", send_error)

    def receive_msg(self):
        """
        接收來自伺服器的訊息並處理相關邏輯。
        """
        while self.control_bln:
            try:
                data = self.socket.recv(self.buff)  # 接收伺服器訊息
                if data:
                    msg = data.decode(encoding="utf-8")
                    if msg == DISCONNECT:
                        print("server close")  # 若收到中斷連線指令，則結束連線
                        self.disconnect()
                        break
                    elif msg == FILE:
                        file = File(self.socket, self.buff)  # 準備接收檔案
                        success = file.receive_file()
                        print("File received successfully." if success else "File reception failed.")
                    print("receive from server:", msg)
            except Exception as receive_error:
                print("接收錯誤:", receive_error)
                break
        print("th_receive END")

    def disconnect(self):
        """
        中斷與伺服器的連線，並關閉 socket。
        """
        if self.socket is None:
            return
        self.send_msg(DISCONNECT)  # 傳送中斷指令給伺服器
        time.sleep(0.5)  # 等待 0.5 秒確保訊息送出
        self.control_bln = False
        self.socket.close()  # 關閉 socket
