import threading
import socket
import tkinter as tk
from tkinter import ttk, scrolledtext, filedialog, messagebox, simpledialog
import os
import getpass
import time

# Constants
BUFF = 1024
PORT = 5000
FILE = "!FILE"
DISCONNECT = "!DISCONNECT"
DOWNLOAD_PATH = f"C:/Users/{getpass.getuser()}/Downloads/"

class File:
    def __init__(self, file_socket, buff):
        self.file_socket = file_socket
        self.buff = buff
        self.path = ""

    def select_file(self, select_path=DOWNLOAD_PATH):
        root = tk.Tk()
        root.withdraw()
        path = filedialog.askopenfilename(title="選取檔案", initialdir=select_path, filetypes=[("所有檔案", "*.*")])
        return path

    def get_path(self):
        return self.path
    
    def send_file(self, file_path, progress_callback=None, message_callback=None):
        """
        傳送檔案，並通過回調函數更新進度
        """
        success = True
    
        if file_path == "":
            if message_callback:
                message_callback("未選擇檔案")
            return False
    
        if not os.path.isfile(file_path):
            if message_callback:
                message_callback("檔案不存在")
            return False
            
        try:
            file_size = os.stat(file_path).st_size
            file_basename = os.path.basename(file_path).split('.')[0]
            root, file_extension = os.path.splitext(file_path)
    
            # 發送檔案頭信息
            file_packet = f"File#{file_size}?{file_extension[1:]}!{file_basename}@"
            self.file_socket.send(file_packet.encode(encoding="utf-8"))
    
            # 等待一小段時間確保檔案頭被接收       
            time.sleep(0.1)
    
            # 發送檔案內容
            with open(file_path, "rb") as f:
                try:
                    start = 0
                    chunk_size = 8192  # 每次讀取的大小
                    last_progress = 0  # 上次報告的進度
    
                    while start < file_size:
                        byte = f.read(chunk_size)
                        if not byte:  # 檔案讀取完畢
                            break
                        
                        self.file_socket.send(byte)
                        start += len(byte)
    
                        # 計算當前進度
                        current_progress = (start / file_size) * 100
                        
                        # 每進度變化超過 1% 時報告一次
                        if (current_progress - last_progress >= 1):
                            last_progress = current_progress
                            
                            # 如果提供了進度回調函數，則調用它
                            if progress_callback:
                                progress_callback(current_progress)
    
                    success = True if start >= file_size else False
                    
                    # 如果提供了消息回調函數，則調用它
                    if message_callback:
                        message_callback("檔案傳輸成功" if success else "檔案傳輸不完整")
    
                except Exception as ex:
                    if message_callback:
                        message_callback(f"檔案路徑錯誤: {ex}")
                    success = False
    
                finally:
                    f.close()
    
        except Exception as e:
            if message_callback:
                message_callback(f"檔案傳輸錯誤: {e}")
            success = False
    
        return success

    def receive_file(self, progress_callback=None, message_callback=None):
        success = True
        try:
            data = self.file_socket.recv(self.buff)
            msg = data.decode(encoding="utf-8")
            if msg.startswith("File#"):   
                file_size, file_extension, file_basename = self._disassemble_package(msg)

                if message_callback:
                    message_callback(f"正在接收檔案: {file_basename}.{file_extension}")

                path = self._generate_unique_filename(file_basename, file_extension)
                self.path = path

                with open(path, 'wb') as f:
                    try:
                        start = 0
                        last_progress = 0

                        while start < file_size:
                            byte = self.file_socket.recv(self.buff)
                            if not byte:
                                success = False
                                break
                            
                            f.write(byte)
                            start += len(byte)
                            
                            # 更新進度
                            current_progress = (start / file_size) * 100
                            if (current_progress - last_progress >= 1):
                                last_progress = current_progress
                                if progress_callback:
                                    progress_callback(current_progress)

                        success = True
                        if message_callback:
                            message_callback(f"檔案接收成功: {os.path.basename(path)}")

                    except Exception as ex:
                        if message_callback:
                            message_callback(f"檔案接收錯誤: {ex}")
                        success = False

                    finally:
                        f.close()

            else:
                success = False
                if message_callback:
                    message_callback("無效的檔案頭接收")

        except UnicodeDecodeError:
            if message_callback:
                message_callback("接收到非文字資料，可能是檔案頭錯誤")
            success = False

        except Exception as e:
            if message_callback:
                message_callback(f"檔案接收錯誤: {e}")
            success = False

        return success

    def broadcast_file(self, path, clients, progress_callback=None, message_callback=None):
        success_count = 0
        total_clients = len(clients)

        for addr, (client_socket, nickname) in clients.items():
            try:
                if message_callback:
                    message_callback(f"正在發送檔案給 {nickname}...")
                file = File(client_socket, self.buff)
                if file.send_file(path, progress_callback=progress_callback):
                    success_count += 1
                    if message_callback:
                        message_callback(f"成功發送檔案給 {nickname}")
                else:
                    if message_callback:
                        message_callback(f"發送檔案給 {nickname} 失敗")
            except Exception as e:
                if message_callback:
                    message_callback(f"發送檔案給 {nickname} 錯誤: {e}")

        if message_callback:
            message_callback(f"檔案廣播完成: {success_count}/{total_clients} 成功")

    def _disassemble_package(self, pkg):
        """檔案解封包"""
        header = pkg[0:4]

        separation_1 = pkg.index('#')
        separation_2 = pkg.index('?')
        separation_3 = pkg.index('!')
        separation_end = pkg.index('@')

        if not header == "File":
            return None, None, None

        file_size = pkg[separation_1 + 1: separation_2]
        file_extension = pkg[separation_2 + 1: separation_3]
        file_basename = pkg[separation_3 + 1: separation_end]

        return int(file_size), file_extension, file_basename

    def _generate_unique_filename(self, name, ext):
        """不因重複檔名寫入錯誤"""
        file_num = 0
        new_path = f"{DOWNLOAD_PATH}{name}.{ext}"

        while os.path.isfile(new_path):
            file_num += 1
            new_path = f"{DOWNLOAD_PATH}{name}({file_num}).{ext}"

        return new_path


class Server:
    def __init__(self, port, buff, message_callback=None):
        self.host = socket.gethostbyname(socket.gethostname())
        self.port = port
        self.buff = buff
        self.listen_control_bln = True
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind((self.host, self.port))
        self.clients = {}  # {client_address: (client_socket, nickname)}
        self.message_callback = message_callback

    def accept(self):
        """監聽連接"""
        self.server.listen()
        
        if self.message_callback:
            self.message_callback(f"Server is listening on {self.host}:{self.port}")
        
        try:
            while self.listen_control_bln:
                client_socket, client_address = self.server.accept()
                
                client_socket.send("請輸入您的暱稱:".encode('utf-8'))
                nickname = client_socket.recv(self.buff).decode('utf-8')
                
                self.clients[client_address] = (client_socket, nickname)
                
                if self.message_callback:
                    self.message_callback(f"{nickname} ({client_address[0]}) 已連線")
                
                # 廣播新用戶連線
                self.broadcast(f"{nickname} 已加入聊天室", exclude_address=client_address)
                
                # 建立新的子線程處理連線
                client_thread = threading.Thread(target=self.handle_client, args=(client_socket, client_address, nickname))
                client_thread.daemon = True
                client_thread.start()
        except Exception as e:
            if self.message_callback:
                self.message_callback(f"伺服器錯誤: {e}")
        finally:
            self.server.close()

    def handle_client(self, client_socket, client_address, nickname):
        """處理客戶端連線"""
        while self.listen_control_bln:
            try:
                data = client_socket.recv(self.buff)
                if not data:
                    break
                
                try:
                    msg = data.decode(encoding="utf-8")
                    
                    if msg == DISCONNECT:
                        break
                    elif msg == FILE:
                        if self.message_callback:
                            self.message_callback(f"{nickname} 正在傳送檔案...")
                        
                        file_obj = File(client_socket, self.buff)
                        success = file_obj.receive_file(
                            message_callback=self.message_callback
                        )
                        
                        if success:
                            self.broadcast(f"{nickname} 傳送了檔案: {os.path.basename(file_obj.get_path())}", exclude_address=None)
                    else:
                        formatted_msg = f"{nickname}: {msg}"
                        if self.message_callback:
                            self.message_callback(formatted_msg)
                        self.broadcast(formatted_msg, exclude_address=client_address)
                        
                except UnicodeDecodeError:
                    if self.message_callback:
                        self.message_callback(f"從 {nickname} 收到非文字資料")
                        
            except Exception as e:
                if self.message_callback:
                    self.message_callback(f"處理 {nickname} 連線時出錯: {e}")
                break
        
        # 客戶端斷開連線
        try:
            client_socket.close()
            if client_address in self.clients:
                del self.clients[client_address]
                if self.message_callback:
                    self.message_callback(f"{nickname} 已離開聊天室")
                self.broadcast(f"{nickname} 已離開聊天室")
        except:
            pass

    def broadcast(self, message, exclude_address=None):
        """向所有客戶端廣播訊息"""
        for addr, (client_socket, _) in list(self.clients.items()):
            if exclude_address is not None and addr == exclude_address:
                continue
            try:
                if isinstance(message, str):
                    client_socket.send(message.encode('utf-8'))
                else:
                    client_socket.send(message)
            except:
                pass


class Client:
    def __init__(self, port, buff):
        self.host = socket.gethostbyname(socket.gethostname())
        self.port = port
        self.buff = buff
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.nickname = ""
        self.control_bln = True
        
    def connect(self, server_ip, nickname_callback=None, message_callback=None):
        """連接到服務器"""
        try:
            conn_status = self.socket.connect_ex((server_ip, self.port))
            if conn_status == 0:
                if message_callback:
                    message_callback(f"已連線到伺服器: {server_ip}")
                
                # 接收暱稱提示
                nickname_prompt = self.socket.recv(self.buff).decode('utf-8')
                
                if nickname_callback:
                    self.nickname = nickname_callback(nickname_prompt)
                    if not self.nickname:
                        self.socket.close()
                        if message_callback:
                            message_callback("連線已取消")
                        return False
                
                self.socket.send(self.nickname.encode('utf-8'))
                return True
            else:
                if message_callback:
                    message_callback("無法連線到伺服器")
                return False
        except Exception as e:
            if message_callback:
                message_callback(f"連線錯誤: {e}")
            return False
    
    def receive_msg(self, message_callback=None, file_progress_callback=None):
        """接收訊息"""
        while self.control_bln:
            try:
                data = self.socket.recv(self.buff)
                if not data:
                    break
                
                try:
                    msg = data.decode(encoding="utf-8")
                    
                    if msg == DISCONNECT:
                        if message_callback:
                            message_callback("伺服器已關閉連線")
                        self.disconnect()
                        break
                    
                    elif msg == FILE:
                        if message_callback:
                            message_callback("正在接收檔案...")
                        
                        file_obj = File(self.socket, self.buff)
                        success = file_obj.receive_file(
                            progress_callback=file_progress_callback,
                            message_callback=message_callback
                        )
                        
                    else:
                        if message_callback:
                            message_callback(msg)
                            
                except UnicodeDecodeError:
                    if message_callback:
                        message_callback("接收到非文字資料，可能是檔案傳輸出錯")
                        
            except Exception as e:
                if self.control_bln and message_callback:
                    message_callback(f"接收錯誤: {str(e)}")
                break
    
    def send_msg(self, message):
        """發送訊息"""
        try:
            self.socket.send(message.encode('utf-8'))
            return True
        except Exception as e:
            return False
    
    def disconnect(self):
        """斷開連線"""
        self.control_bln = False
        try:
            self.socket.close()
        except:
            pass


class ModernChatApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Modern Chat Application")
        self.root.geometry("800x600")
        self.root.minsize(600, 400)
        
        # 設置樣式
        self.style = ttk.Style()
        self.style.configure("TFrame", background="#f0f0f0")
        self.style.configure("TButton", background="#4a7abc", font=("Arial", 10))
        self.style.configure("TLabel", background="#f0f0f0", font=("Arial", 10))
        self.style.configure("Header.TLabel", background="#4a7abc", foreground="white", font=("Arial", 12, "bold"))
        self.style.configure("Status.TLabel", foreground="#666666", font=("Arial", 9))
        self.style.configure("Connected.Status.TLabel", foreground="#008800", font=("Arial", 9))
        self.style.configure("Disconnected.Status.TLabel", foreground="#cc0000", font=("Arial", 9))
        
        # 主框架
        self.main_frame = ttk.Frame(self.root)
        self.main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 左側區域 - 聊天和輸入
        self.left_frame = ttk.Frame(self.main_frame)
        self.left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        # 聊天顯示區域
        self.chat_frame = ttk.Frame(self.left_frame)
        self.chat_frame.pack(fill=tk.BOTH, expand=True)
        
        self.chat_header = ttk.Label(self.chat_frame, text="聊天室", style="Header.TLabel")
        self.chat_header.pack(fill=tk.X, ipady=5)
        
        self.chat_display = scrolledtext.ScrolledText(self.chat_frame, wrap=tk.WORD, bg="white", font=("Arial", 11))
        self.chat_display.pack(fill=tk.BOTH, expand=True, pady=5)
        self.chat_display.config(state='disabled')
        
        # 輸入區域
        self.input_frame = ttk.Frame(self.left_frame)
        self.input_frame.pack(fill=tk.X, pady=5)
        
        self.input_text = ttk.Entry(self.input_frame, font=("Arial", 11))
        self.input_text.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        self.input_text.bind("<Return>", lambda e: self.send_message())
        
        self.send_button = ttk.Button(self.input_frame, text="發送", command=self.send_message)
        self.send_button.pack(side=tk.RIGHT)
        
        # 右側區域 - 控制面板
        self.right_frame = ttk.Frame(self.main_frame, width=200)
        self.right_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))
        
        # 連線狀態
        self.status_frame = ttk.Frame(self.right_frame)
        self.status_frame.pack(fill=tk.X, pady=5)
        
        self.status_label = ttk.Label(self.status_frame, text="狀態:", style="Status.TLabel")
        self.status_label.pack(side=tk.LEFT)
        
        self.status_value = ttk.Label(self.status_frame, text="未連線", style="Disconnected.Status.TLabel")
        self.status_value.pack(side=tk.LEFT, padx=(5, 0))
        
        # 按鈕組
        
        self.buttons_frame = ttk.Frame(self.right_frame)
        self.buttons_frame.pack(fill=tk.X, pady=10)
        
        self.server_button = ttk.Button(self.buttons_frame, text="建立伺服器", command=self.start_server)
        self.server_button.pack(fill=tk.X, pady=2)
        
        self.connect_button = ttk.Button(self.buttons_frame, text="連線到伺服器", command=self.connect_to_server)
        self.connect_button.pack(fill=tk.X, pady=2)
        
        self.disconnect_button = ttk.Button(self.buttons_frame, text="斷開連線", command=self.disconnect)
        self.disconnect_button.pack(fill=tk.X, pady=2)
        
        self.file_button = ttk.Button(self.buttons_frame, text="發送檔案", command=self.send_file)
        self.file_button.pack(fill=tk.X, pady=2)
        
        # 用戶列表框架
        self.users_frame = ttk.Frame(self.right_frame)
        self.users_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        
        self.users_label = ttk.Label(self.users_frame, text="線上使用者", style="Header.TLabel")
        self.users_label.pack(fill=tk.X, ipady=5)
        
        self.users_list = ttk.Treeview(self.users_frame, columns=("nickname",), show="headings", height=10)
        self.users_list.heading("nickname", text="暱稱")
        self.users_list.pack(fill=tk.BOTH, expand=True)
        
        # 檔案傳輸進度條
        self.progress_frame = ttk.Frame(self.right_frame)
        self.progress_frame.pack(fill=tk.X, pady=10)
        
        self.progress_label = ttk.Label(self.progress_frame, text="檔案傳輸進度", style="Status.TLabel")
        self.progress_label.pack(fill=tk.X)
        
        self.progress_bar = ttk.Progressbar(self.progress_frame, orient="horizontal", length=180, mode="determinate")
        self.progress_bar.pack(fill=tk.X, pady=5)
        
        # 底部狀態列
        self.footer_frame = ttk.Frame(self.root)
        self.footer_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.connection_info = ttk.Label(self.footer_frame, text="未連線", style="Status.TLabel")
        self.connection_info.pack(side=tk.LEFT)
        
        self.version_info = ttk.Label(self.footer_frame, text="Chat App v2.0", style="Status.TLabel")
        self.version_info.pack(side=tk.RIGHT)
        
        # 變數初始化
        self.client = None
        self.server = None
        self.update_users_list()

    def append_message(self, message):
        self.chat_display.config(state='normal')
        self.chat_display.insert(tk.END, message + "\n")
        self.chat_display.config(state='disabled')
        self.chat_display.see(tk.END)

    def start_server(self):
        """啟動伺服器模式"""
        if self.server:
            messagebox.showwarning("警告", "伺服器已經在運行中")
            return
            
        try:
            self.server = Server(PORT, BUFF, message_callback=self.append_message)
            
            #啟動伺服器線程
            threading.Thread(target=self.server.accept, daemon=True).start()
            
            #更新界面
            self.update_status("伺服器模式", True)
            self.connection_info.config(text=f"伺服器正在監聽: {self.server.host}:{PORT}")
            self.connect_button.config(state="disabled")
            
            #定期更新用戶列表
            self.update_users_list()
            self.root.after(1000, self.update_server_users)
            
        except Exception as e:
            messagebox.showerror("錯誤", f"啟動伺服器失敗: {e}")

    def update_server_users(self):
        """更新伺服器用戶列表"""
        if self.server:
            self.update_users_list()
            self.root.after(1000, self.update_server_users)

    def connect_to_server(self):
        """連接到伺服器"""
        if self.client:
            messagebox.showwarning("警告", "已經連線到伺服器")
            return
            
        try:
            self.client = Client(PORT, BUFF)
            
            #獲取伺服器IP
            server_ip = simpledialog.askstring("連線", "請輸入伺服器IP:", parent=self.root, 
                                             initialvalue=self.client.host)
            if not server_ip:
                self.client = None
                return
                
            #定義暱稱回調
            def nickname_callback(prompt):
                return simpledialog.askstring("暱稱", prompt, parent=self.root)
              
            #連接到伺服器
            if self.client.connect(server_ip, 
                                nickname_callback=nickname_callback, 
                                message_callback=self.append_message):
                
                #更新界面
                self.update_status(f"已連線 ({self.client.nickname})", True)
                self.connection_info.config(text=f"已連線到: {server_ip}:{PORT}")
                self.server_button.config(state="disabled")
                
                #啟動消息接收線程
                threading.Thread(target=self.client.receive_msg, 
                              args=(self.append_message, self.update_progress),
                              daemon=True).start()
            else:
                self.client = None
                
        except Exception as e:
            messagebox.showerror("錯誤", f"連線失敗: {e}")
            self.client = None

    def disconnect(self):
        """斷開連線"""
        if not self.client and not self.server:
            messagebox.showwarning("警告", "尚未連線")
            return
            
        try:
            if self.client:
                self.client.disconnect()
                self.client = None
                
            if self.server:
                #通知所有客戶端伺服器關閉
                for addr, (client_socket, _) in list(self.server.clients.items()):
                    try:
                        client_socket.send(DISCONNECT.encode('utf-8'))
                        client_socket.close()
                    except:
                        pass
                        
                self.server.listen_control_bln = False
                self.server.server.close()
                self.server = None
                
            #更新界面
            self.update_status("未連線", False)
            self.connection_info.config(text="未連線")
            self.server_button.config(state="normal")
            self.connect_button.config(state="normal")
            self.update_users_list()
            self.append_message("已斷開連線")
            
        except Exception as e:
            messagebox.showerror("錯誤", f"斷開連線失敗: {e}")

    def send_message(self):
        """發送訊息"""
        if not self.client and not self.server:
            messagebox.showwarning("警告", "尚未連線")
            return
            
        msg = self.input_text.get().strip()
        if not msg:
            return
            
        try:
            if self.client:
                self.client.send_msg(msg)
                self.append_message(f"你: {msg}")
            elif self.server:
                self.server.broadcast(f"伺服器: {msg}")
                self.append_message(f"伺服器: {msg}")
                
            self.input_text.delete(0, tk.END)
            
        except Exception as e:
            messagebox.showerror("錯誤", f"發送訊息失敗: {e}")

    def send_file(self):
        """發送檔案"""
        if not self.client and not self.server:
            messagebox.showwarning("警告", "尚未連線")
            return
            
        file_path = filedialog.askopenfilename(title="選擇檔案")
        if not file_path:
            return
            
        try:
            file_name = os.path.basename(file_path)
            
            if self.client:  #客戶端模式
                #告知伺服器準備接收檔案
                self.client.socket.send(FILE.encode('utf-8'))
                time.sleep(0.1)
                
                # 建立File物件並發送檔案
                file_obj = File(self.client.socket, BUFF)
                success = file_obj.send_file(
                    file_path, 
                    progress_callback=self.update_progress,
                    message_callback=self.append_message
                )
                
            elif self.server:  # 伺服器模式
                if not self.server.clients:
                    messagebox.showwarning("警告", "沒有連線的客戶端")
                    return
                    
                # 向所有客戶端發送檔案標記
                self.server.broadcast(FILE)
                time.sleep(0.1)
                
                # 向每個客戶端發送檔案
                file_obj = File(None, BUFF)
                threading.Thread(
                    target=file_obj.broadcast_file,
                    args=(file_path, self.server.clients, self.update_progress, self.append_message),
                    daemon=True
                ).start()
                
        except Exception as e:
            messagebox.showerror("錯誤", f"發送檔案失敗: {e}")

    def update_progress(self, value):
        """更新進度條"""
        self.progress_bar["value"] = value
        self.root.update_idletasks()

    def update_status(self, status_text, connected):
        """更新連線狀態"""
        if connected:
            self.status_value.config(text=status_text, style="Connected.Status.TLabel")
        else:
            self.status_value.config(text=status_text, style="Disconnected.Status.TLabel")

    def update_users_list(self):
        """更新用戶列表"""
        # 清空列表
        for item in self.users_list.get_children():
            self.users_list.delete(item)
            
        # 如果是伺服器模式，添加連線的客戶端
        if self.server:
            for addr, (_, nickname) in self.server.clients.items():
                self.users_list.insert("", "end", values=(nickname,))
        elif self.client:
            # 客戶端模式下，只顯示自己的暱稱
            self.users_list.insert("", "end", values=(self.client.nickname,))


if __name__ == "__main__":
    root = tk.Tk()
    app = ModernChatApp(root)
    root.mainloop()