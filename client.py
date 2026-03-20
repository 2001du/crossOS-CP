#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CrossOS Copy - 跨平台复制粘贴工具
支持 Windows 与 Linux 系统间的剪贴板同步

使用方式：
1. Linux -> Windows：Linux端连接Windows端
2. Windows -> Linux：Windows端复制，Linux端接收
"""

import socket
import threading
import json
import base64
import time
import sys
import os
from datetime import datetime

try:
    import pyperclip
except ImportError:
    print("错误: 请安装 pyperclip 库 (pip install pyperclip)")
    sys.exit(1)

try:
    import tkinter as tk
    from tkinter import scrolledtext, font as tkfont, Checkbutton, BooleanVar
except ImportError:
    print("错误: 请安装 tkinter 库")
    sys.exit(1)

try:
    import pyautogui
    PYAUTOGUI_AVAILABLE = True
except ImportError:
    PYAUTOGUI_AVAILABLE = False

SERVER_PORT = 8888

CONFIG_FILE = "crossos_config.json"


class CrossOSClient:
    """跨平台复制粘贴客户端"""
    
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("CrossOS Copy")
        self.root.geometry("700x550")
        self.root.resizable(True, True)
        self.root.minsize(600, 500)
        
        self.server_socket = None
        self.client_socket = None
        self.connections = []
        self.running = True
        
        self.auto_paste = True
        self.delay_time = 5
        self.local_ip = self.get_local_ip()
        
        self.last_clipboard = ""
        self.is_sending = False
        
        self.lock = threading.Lock()
        
        self.history = []
        self.load_history()
        
        self.setup_gui()
        self.start_server()
        self.start_clipboard_monitor()
        
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind('<Control-q>', lambda e: self.on_close())
        
        self.root.mainloop()
    
    def load_history(self):
        """加载历史连接"""
        try:
            if os.path.exists(CONFIG_FILE):
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.history = data.get('history', [])
        except Exception:
            self.history = []
    
    def save_history(self):
        """保存历史连接"""
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump({'history': self.history[:20]}, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    
    def add_to_history(self, ip, note=""):
        """添加到历史记录"""
        for item in self.history:
            if item['ip'] == ip:
                if note:
                    item['note'] = note
                self.history.remove(item)
                break
        self.history.insert(0, {'ip': ip, 'note': note})
        self.history = self.history[:20]
        self.save_history()
    
    def get_connected_ips(self):
        """获取当前已连接的IP列表"""
        connected = []
        with self.lock:
            for conn in self.connections[:]:
                try:
                    peer_ip = conn.getpeername()[0]
                    connected.append(peer_ip)
                except Exception:
                    pass
        return connected
    
    def get_local_ip(self):
        """获取本机IP地址"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"
    
    def setup_gui(self):
        """设置GUI界面"""
        self.root.configure(bg="#ffffff")
        
        custom_font = tkfont.Font(family="Consolas", size=10)
        bold_font = tkfont.Font(family="Consolas", size=10, weight="bold")
        
        main_frame = tk.Frame(self.root, bg="#ffffff")
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        top_frame = tk.Frame(main_frame, bg="#ffffff")
        top_frame.pack(fill=tk.X, pady=(0, 5))
        
        self.status_label = tk.Label(
            top_frame,
            text=f"本机IP: {self.local_ip}  |  端口: {SERVER_PORT}",
            font=custom_font,
            bg="#ffffff",
            fg="#333333",
            anchor="w"
        )
        self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        self.output_text = scrolledtext.ScrolledText(
            main_frame,
            wrap=tk.WORD,
            font=custom_font,
            bg="#ffffff",
            fg="#000000",
            insertbackground="#000000",
            relief=tk.SOLID,
            borderwidth=1,
            state=tk.DISABLED
        )
        self.output_text.pack(fill=tk.BOTH, expand=True, pady=(0, 5))
        self.output_text.tag_config("sender", foreground="#0066cc")
        self.output_text.tag_config("receiver", foreground="#008800")
        self.output_text.tag_config("system", foreground="#666666")
        self.output_text.tag_config("command", foreground="#cc6600")
        self.output_text.tag_config("connected", foreground="#008800")
        self.output_text.tag_config("disconnected", foreground="#cc0000")
        
        self.input_frame = tk.Frame(main_frame, bg="#ffffff", height=45)
        self.input_frame.pack(fill=tk.X)
        self.input_frame.pack_propagate(False)
        
        self.input_label = tk.Label(
            self.input_frame,
            text=">",
            font=bold_font,
            bg="#ffffff",
            fg="#333333",
            width=2
        )
        self.input_label.pack(side=tk.LEFT, padx=(5, 0))
        
        self.input_entry = tk.Entry(
            self.input_frame,
            font=custom_font,
            bg="#ffffff",
            fg="#000000",
            insertbackground="#000000",
            relief=tk.SOLID,
            borderwidth=1
        )
        self.input_entry.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=8)
        self.input_entry.bind('<Return>', self.handle_command)
        self.input_entry.focus_set()
        
        self.append_output("[系统] CrossOS Copy 已启动", "system")
        self.append_output(f"[系统] 本机IP: {self.local_ip}", "system")
        self.append_output(f"[系统] 监听端口: {SERVER_PORT}", "system")
        self.append_output("[系统] 使用 /help 查看命令", "system")
    
    def show_history_dialog(self):
        """显示历史连接弹窗"""
        if not self.history:
            self.append_output("[系统] 没有历史连接记录", "system")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("历史连接")
        dialog.geometry("400x350")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.attributes('-topmost', True)
        
        dialog.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() - 400) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - 350) // 2
        dialog.geometry(f"400x350+{x}+{y}")
        
        custom_font = tkfont.Font(family="Consolas", size=10)
        bold_font = tkfont.Font(family="Consolas", size=10, weight="bold")
        
        main_frame = tk.Frame(dialog, bg="#ffffff", padx=10, pady=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        tk.Label(
            main_frame,
            text="勾选需要连接的IP，点击确定生效",
            font=custom_font,
            bg="#ffffff",
            fg="#666666"
        ).pack(anchor="w", pady=(0, 10))
        
        canvas_frame = tk.Frame(main_frame, bg="#ffffff")
        canvas_frame.pack(fill=tk.BOTH, expand=True)
        
        checkbox_vars = []
        connected_ips = self.get_connected_ips()
        
        for item in self.history:
            var = BooleanVar(value=item['ip'] in connected_ips)
            checkbox_vars.append((item['ip'], var, item.get('note', '')))
            
            display_text = item['ip']
            if item.get('note'):
                display_text = f"{item['ip']} ({item['note']})"
            if item['ip'] in connected_ips:
                display_text += " (已连接)"
            
            cb = Checkbutton(
                canvas_frame,
                text=display_text,
                variable=var,
                font=custom_font,
                bg="#ffffff",
                anchor="w",
                padx=5,
                pady=2
            )
            cb.pack(fill=tk.X)
        
        btn_frame = tk.Frame(main_frame, bg="#ffffff")
        btn_frame.pack(fill=tk.X, pady=(10, 0))
        
        def on_confirm():
            for ip, var, note in checkbox_vars:
                should_be_connected = var.get()
                is_currently_connected = ip in self.get_connected_ips()
                
                if should_be_connected and not is_currently_connected:
                    self.append_output(f"[系统] 正在连接到 {ip}...", "system")
                    connect_thread = threading.Thread(
                        target=self._connect_to_peer_thread,
                        args=(ip, note),
                        daemon=True
                    )
                    connect_thread.start()
                elif not should_be_connected and is_currently_connected:
                    self.disconnect_ip(ip)
            
            dialog.destroy()
        
        tk.Button(
            btn_frame,
            text="确定",
            font=bold_font,
            width=10,
            command=on_confirm,
            bg="#e0e0e0",
            activebackground="#c0c0c0"
        ).pack(side=tk.LEFT, padx=5)
        
        tk.Button(
            btn_frame,
            text="取消",
            font=bold_font,
            width=10,
            command=dialog.destroy,
            bg="#e0e0e0",
            activebackground="#c0c0c0"
        ).pack(side=tk.LEFT, padx=5)
        
        dialog.wait_window()
    
    def disconnect_ip(self, ip):
        """断开指定IP的连接"""
        with self.lock:
            for conn in self.connections[:]:
                try:
                    peer_ip = conn.getpeername()[0]
                    if peer_ip == ip:
                        conn.close()
                        self.connections.remove(conn)
                        self.append_output(f"[已断开] {ip}", "disconnected")
                except Exception:
                    pass
        self.update_connected_display()
    
    def append_output(self, message, tag=None):
        """添加内容到输出框"""
        self.output_text.config(state=tk.NORMAL)
        self.output_text.insert(tk.END, f"{message}\n", tag)
        self.output_text.see(tk.END)
        self.output_text.config(state=tk.DISABLED)
    
    def update_connected_display(self):
        """更新连接显示"""
        self.update_status_label()
    
    def update_status_label(self):
        """更新状态标签"""
        text = f"本机IP: {self.local_ip}  |  端口: {SERVER_PORT}"
        self.status_label.config(text=text)
    
    def start_server(self):
        """启动TCP服务端"""
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind(('0.0.0.0', SERVER_PORT))
            self.server_socket.listen(5)
            self.server_socket.settimeout(1.0)
            
            accept_thread = threading.Thread(target=self.accept_connections, daemon=True)
            accept_thread.start()
        except Exception as e:
            self.append_output(f"[错误] 服务端启动失败: {e}", "system")
    
    def accept_connections(self):
        """接受客户端连接"""
        while self.running:
            try:
                client_socket, address = self.server_socket.accept()
                with self.lock:
                    self.connections.append(client_socket)
                
                self.append_output(f"[已连接] {address[0]}", "connected")
                self.add_to_history(address[0])
                self.update_connected_display()
                
                recv_thread = threading.Thread(
                    target=self.receive_data,
                    args=(client_socket,),
                    daemon=True
                )
                recv_thread.start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    self.append_output(f"[错误] 接受连接失败: {e}", "system")
    
    def receive_data(self, client_socket):
        """接收数据"""
        buffer = ""
        peer_ip = "未知"
        
        try:
            peer_ip = client_socket.getpeername()[0]
        except Exception:
            pass
        
        while self.running:
            try:
                data = client_socket.recv(4096)
                if not data:
                    break
                
                buffer += data.decode('utf-8')
                
                while '\n' in buffer:
                    line, buffer = buffer.split('\n', 1)
                    if line.strip():
                        self.process_received_data(line, peer_ip)
            except Exception:
                break
        
        with self.lock:
            if client_socket in self.connections:
                self.connections.remove(client_socket)
        
        self.append_output(f"[已断开] {peer_ip}", "disconnected")
        self.update_connected_display()
        client_socket.close()
    
    def process_received_data(self, data_str, peer_ip):
        """处理接收到的数据"""
        try:
            message = json.loads(data_str)
            msg_type = message.get('type', '')
            
            if msg_type == 'clipboard':
                content = message.get('content', '')
                sender_ip = message.get('sender_ip', peer_ip)
                
                try:
                    content = base64.b64decode(content).decode('utf-8')
                except Exception:
                    pass
                
                short_content = content[:50] + "..." if len(content) > 50 else content
                self.append_output(f"接收 [{sender_ip}]: {short_content}", "receiver")
                
                if self.auto_paste:
                    delay_thread = threading.Thread(
                        target=self.delayed_paste,
                        args=(content,),
                        daemon=True
                    )
                    delay_thread.start()
                else:
                    try:
                        pyperclip.copy(content)
                        self.append_output("[提示] 内容已复制，请使用Ctrl+V粘贴", "system")
                    except Exception:
                        self.append_output("[错误] 复制到剪贴板失败", "system")
                        
        except json.JSONDecodeError:
            pass
    
    def delayed_paste(self, content):
        """延迟粘贴"""
        self.append_output(f"[系统] {self.delay_time}秒后自动输入...", "system")
        time.sleep(self.delay_time)
        self.simulate_keyboard(content)
    
    def simulate_keyboard(self, text):
        """模拟键盘输入"""
        if sys.platform.startswith('linux'):
            if PYAUTOGUI_AVAILABLE:
                try:
                    pyautogui.write(text, interval=0.01)
                    self.append_output("[系统] 自动输入完成", "system")
                    return
                except Exception as e:
                    self.append_output(f"[警告] pyautogui失败: {e}", "system")
            
            self.append_output("[系统] 尝试使用xdotool...", "system")
            self.linux_xdotool_type(text)
            self.append_output("[系统] 自动输入完成", "system")
            
        elif sys.platform == 'win32':
            try:
                import win32clipboard
                import win32con
                
                win32clipboard.OpenClipboard()
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
                win32clipboard.CloseClipboard()
                
                self.append_output("[提示] 内容已复制，请使用Ctrl+V粘贴", "system")
            except ImportError:
                try:
                    pyperclip.copy(text)
                    self.append_output("[提示] 内容已复制，请使用Ctrl+V粘贴", "system")
                except Exception:
                    self.append_output("[错误] 复制到剪贴板失败", "system")
    
    def linux_xdotool_type(self, text):
        """Linux下使用xdotool输入"""
        chars_to_type = []
        
        for char in text:
            if ord(char) < 128:
                chars_to_type.append(char)
            else:
                if chars_to_type:
                    self.xdotool_type_string(''.join(chars_to_type))
                    chars_to_type = []
                self.xdotool_type_unicode(char)
        
        if chars_to_type:
            self.xdotool_type_string(''.join(chars_to_type))
    
    def xdotool_type_string(self, text):
        """xdotool输入普通字符串"""
        if not text:
            return
        escaped = text.replace('\\', '\\\\').replace('"', '\\"').replace("'", "\\'").replace('$', '\\$').replace('`', '\\`')
        os.system(f'xdotool type -- "{escaped}" 2>/dev/null')
    
    def xdotool_type_unicode(self, char):
        """xdotool输入Unicode字符"""
        hex_val = hex(ord(char))
        os.system(f'xdotool key U{hex_val[2:]} 2>/dev/null')
    
    def start_clipboard_monitor(self):
        """启动剪贴板监控"""
        try:
            self.last_clipboard = pyperclip.paste()
        except Exception:
            self.last_clipboard = ""
        
        monitor_thread = threading.Thread(target=self.monitor_clipboard, daemon=True)
        monitor_thread.start()
    
    def monitor_clipboard(self):
        """监控剪贴板变化"""
        while self.running:
            try:
                if self.is_sending:
                    time.sleep(0.1)
                    continue
                
                current = pyperclip.paste()
                if current and current != self.last_clipboard:
                    self.last_clipboard = current
                    self.send_clipboard(current)
            except Exception:
                pass
            time.sleep(0.5)
    
    def send_clipboard(self, content):
        """发送剪贴板内容到已连接的设备"""
        with self.lock:
            if not self.connections:
                return
        
        self.is_sending = True
        
        try:
            message = {
                "type": "clipboard",
                "timestamp": datetime.now().strftime("%H:%M:%S"),
                "content": base64.b64encode(content.encode('utf-8')).decode('ascii'),
                "sender_ip": self.local_ip,
                "auto_paste": self.auto_paste
            }
            
            data_str = json.dumps(message) + "\n"
            
            short_content = content[:50] + "..." if len(content) > 50 else content
            
            send_count = 0
            with self.lock:
                for conn in self.connections[:]:
                    try:
                        conn.sendall(data_str.encode('utf-8'))
                        send_count += 1
                    except Exception:
                        pass
            
            if send_count > 0:
                self.append_output(f"发送: {short_content}", "sender")
            
        finally:
            time.sleep(0.1)
            self.is_sending = False
    
    def handle_command(self, event=None):
        """处理命令输入"""
        cmd = self.input_entry.get().strip()
        self.input_entry.delete(0, tk.END)
        
        if not cmd:
            return
        
        self.append_output(f"> {cmd}", "command")
        
        if cmd.startswith('/start'):
            self.auto_paste = True
            self.append_output("[系统] 自动粘贴已开启", "system")
            self.update_status_label()
            
        elif cmd.startswith('/stop'):
            self.auto_paste = False
            self.append_output("[系统] 自动粘贴已关闭，请使用Ctrl+V手动粘贴", "system")
            self.update_status_label()
            
        elif cmd.startswith('/delay'):
            parts = cmd.split()
            if len(parts) >= 2:
                try:
                    delay = int(parts[1])
                    if delay > 0:
                        self.delay_time = delay
                        self.append_output(f"[系统] 延迟时间已设置为 {delay} 秒", "system")
                        self.update_status_label()
                    else:
                        self.append_output("[错误] 延迟时间必须大于0", "system")
                except ValueError:
                    self.append_output("[错误] 请输入有效的数字", "system")
            else:
                self.append_output("[系统] 用法: /delay <秒数>", "system")
                
        elif cmd == '/clear':
            self.output_text.config(state=tk.NORMAL)
            self.output_text.delete(1.0, tk.END)
            self.output_text.config(state=tk.DISABLED)
            self.append_output("[系统] 输出框已清空", "system")
            
        elif cmd == '/status':
            self.show_status()
            
        elif cmd == '/help':
            self.show_help()
            
        elif cmd.startswith('/connect '):
            parts = cmd.split(maxsplit=1)
            if len(parts) >= 2:
                args = parts[1].strip()
                ip = args.split()[0] if ' ' in args else args
                note = ' '.join(args.split()[1:]) if ' ' in args else ""
                self.connect_to_peer(ip, note)
            else:
                self.append_output("[系统] 用法: /connect <IP> [备注]", "system")
            
        elif cmd == '/disconnect':
            self.disconnect_all()
            
        elif cmd == '/history':
            self.show_history_dialog()
            
        else:
            self.append_output(f"[错误] 未知命令: {cmd}", "system")
            self.append_output("[提示] 输入 /help 查看命令列表", "system")
    
    def connect_to_peer(self, ip, note=""):
        """主动连接到指定IP"""
        if not self.validate_ip(ip):
            self.append_output("[错误] 无效的IP地址", "system")
            return
        
        self.append_output(f"[系统] 正在连接到 {ip}...", "system")
        
        connect_thread = threading.Thread(
            target=self._connect_to_peer_thread,
            args=(ip, note),
            daemon=True
        )
        connect_thread.start()
    
    def _connect_to_peer_thread(self, ip, note=""):
        """连接线程"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10)
            sock.connect((ip, SERVER_PORT))
            sock.settimeout(None)
            
            with self.lock:
                self.connections.append(sock)
            
            self.append_output(f"[已连接] {ip}" + (f" ({note})" if note else ""), "connected")
            self.add_to_history(ip, note)
            self.update_connected_display()
            
            recv_thread = threading.Thread(
                target=self.receive_data,
                args=(sock,),
                daemon=True
            )
            recv_thread.start()
            
        except socket.timeout:
            self.append_output(f"[错误] 连接 {ip} 超时", "system")
        except Exception as e:
            self.append_output(f"[错误] 连接失败: {e}", "system")
    
    def disconnect_all(self):
        """断开所有连接"""
        count = 0
        with self.lock:
            for conn in self.connections[:]:
                try:
                    conn.close()
                    count += 1
                except Exception:
                    pass
            self.connections.clear()
        
        if count > 0:
            self.append_output(f"[系统] 已断开 {count} 个连接", "system")
        else:
            self.append_output("[系统] 没有活动的连接", "system")
        
        self.update_connected_display()
    
    def validate_ip(self, ip):
        """验证IP地址格式"""
        parts = ip.split('.')
        if len(parts) != 4:
            return False
        try:
            return all(0 <= int(part) <= 255 for part in parts)
        except ValueError:
            return False
    
    def show_status(self):
        """显示状态信息"""
        connected_list = self.get_connected_ips()
        
        connected = ", ".join(connected_list) if connected_list else "无"
        status = f"""═══════════════════════════════════════
  CrossOS Copy 状态信息
═══════════════════════════════════════
  本机IP:      {self.local_ip}
  监听端口:    {SERVER_PORT}
  
  已连接:      {connected}
  自动粘贴:    {"已开启" if self.auto_paste else "已关闭"}
  延迟时间:    {self.delay_time} 秒
═══════════════════════════════════════"""
        self.append_output(status, "system")
    
    def show_help(self):
        """显示帮助信息"""
        help_text = """═══════════════════════════════════════
  CrossOS Copy 命令帮助
═══════════════════════════════════════

  /start              - 开启自动粘贴(默认)
  /stop               - 关闭自动粘贴
  /delay <秒数>       - 设置延迟时间
  /clear              - 清除输出框
  /status             - 显示当前状态
  /help               - 显示此帮助
  /connect <IP> [备注] - 连接到指定IP
  /disconnect         - 断开所有连接
  /history            - 打开历史连接管理窗口

  /connect 192.168.1.100 虚拟机
  /connect 192.168.1.101 工作电脑

═══════════════════════════════════════
  快捷键:
  Ctrl+Q        - 退出程序
═══════════════════════════════════════"""
        self.append_output(help_text, "system")
    
    def on_close(self):
        """关闭窗口"""
        self.running = False
        
        with self.lock:
            for conn in self.connections:
                try:
                    conn.close()
                except Exception:
                    pass
            self.connections.clear()
        
        if self.server_socket:
            try:
                self.server_socket.close()
            except Exception:
                pass
        
        if self.client_socket:
            try:
                self.client_socket.close()
            except Exception:
                pass
        
        self.root.destroy()


if __name__ == "__main__":
    CrossOSClient()
