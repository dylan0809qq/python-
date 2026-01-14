import tkinter as tk
from tkinter import filedialog
import os
import getpass

OPEN = f"C:/Users/{getpass.getuser()}/Downloads/"

class File:
    def __init__(self, file_socket, buff):
        self.file_socket = file_socket
        self.buff = buff
        self.path = ""

    def select_file(self, select_path=OPEN):  # 選取檔案
        root = tk.Tk()
        path = filedialog.askopenfilename(title="選取檔案", initialdir=select_path, filetypes=[("所有檔案", "*.*")])
        root.destroy()

        return path

    def get_path(self):
        return self.path

    def send_file(self, file_path):  # 傳送檔案
        success = True
            
        if file_path == "":
            print("no file select")
            return False

        if not os.path.isfile(file_path):
            print("file not exist")
            return False

        file_size = os.stat(file_path).st_size
        file_basename = os.path.basename(file_path).split('.')[0]
        root, file_extension = os.path.splitext(file_path)

        file_packet = f"File#{file_size}?{file_extension[1:]}!{file_basename}@"
        self.file_socket.send(file_packet.encode(encoding="utf-8"))

        with open(file_path, "rb") as f:
            try:
                start = 0
                    
                while start < file_size:
                    byte = f.read(self.buff)
                    self.file_socket.send(byte)
                    start += len(byte)

                success = True
                print("file send success")

            except Exception as ex:
                print("file path error: ", ex)
                success = False

            finally:
                f.close()

        return success

    def receive_file(self):  # 接收檔案
        success = True
        data = self.file_socket.recv(self.buff)

        if data:
            msg = data.decode(encoding="utf-8")
            file_size, file_extension, file_basename = disassemble_package(msg)

            print("file_basename: ", file_basename)
            print("file_extension: ", file_extension)
            print("file_size: ", file_size)

            path = re_fileame(file_basename, file_extension)

            print("file_path: ", path)

            with open(path, 'wb') as f:
                try:
                    start = 0
            
                    while start < file_size:
                        byte = self.file_socket.recv(self.buff)
                        f.write(byte)
                        start += len(byte)

                    success = True

                except Exception as ex:
                    print("file receive error: ", ex)
                    success = False

                finally:
                    f.close()
    
        else:
            success = False

        return success


def disassemble_package(pkg):  # 檔案解封包
    header = pkg[0:4]

    separation_1 = pkg.index('#')
    separation_2 = pkg.index('?')
    separation_3 = pkg.index('!')
    separation_end = pkg.index('@')

    if not header == "File":
        print("header error")
        return

    file_size = pkg[separation_1 + 1: separation_2]
    file_extension = pkg[separation_2 + 1: separation_3]
    file_basename = pkg[separation_3 + 1: separation_end]

    return int(file_size), file_extension, file_basename


def re_fileame(name, ex):  # 不因重複檔名寫入錯誤
    file_num = 0
    new_path = f"{OPEN}{name}.{ex}"

    while os.path.isfile(new_path):
        file_num += 1
        new_path = f"{OPEN}{name}({file_num}).{ex}"
        print(new_path)

    return new_path


