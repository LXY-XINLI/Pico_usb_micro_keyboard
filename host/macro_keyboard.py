import argparse
import ctypes
import json
import os
import queue
import sys
import threading
import time
from ctypes import wintypes

import serial
import serial.tools.list_ports

from PyQt5.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QWidget,
    QPushButton,
    QLabel,
    QGridLayout,
    QVBoxLayout,
    QMessageBox,
)

from PyQt5.QtCore import (
    Qt,
    QTimer,
)


# ============================================================
# Configuration
# ============================================================

# 串口优先级：--port 参数 > 环境变量 RP2040_PORT > 自动检测 > DEFAULT_PORT
DEFAULT_PORT = "COM6"
BAUDRATE = 115200

# 由 main() 决定；None 表示还没选好
COM_PORT = None

# 用户显式指定的端口（--port 或环境变量），重连时不再自动改
PORT_OVERRIDE = None

# 宏文件跟着脚本走，双击运行也不会找不到
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MACRO_FILE = os.path.join(BASE_DIR, "macros.json")

# 单条 TEXT 的最大字符数；长文本自动分块，避免超过 Pico 的行缓冲
TEXT_CHUNK_SIZE = 200


# ============================================================
# Serial port discovery
# ============================================================

def list_ports_text():
    """把当前串口列表整理成可读文本，报错时用。"""

    ports = sorted(
        serial.tools.list_ports.comports(),
        key=lambda item: item.device
    )

    if not ports:
        return "（没有检测到任何串口）"

    lines = []

    for port in ports:
        lines.append(
            "  {:<8} {}".format(
                port.device,
                port.description or ""
            )
        )

    return "\n".join(lines)


def resolve_port(preferred=None):
    """
    决定用哪个串口。

    优先级：命令行 --port > 环境变量 RP2040_PORT > 自动检测 > COM6
    自动检测认这三种特征：描述里有 RP2040 / CIRCUITPY / PICO，
    或者 USB VID 是 0x239A（Adafruit / Raspberry Pi）。
    """

    global PORT_OVERRIDE

    if preferred:

        PORT_OVERRIDE = preferred

        return preferred

    if PORT_OVERRIDE:

        return PORT_OVERRIDE

    env_port = os.environ.get(
        "RP2040_PORT",
        ""
    ).strip()

    if env_port:

        PORT_OVERRIDE = env_port

        return env_port

    for port in serial.tools.list_ports.comports():

        blob = " ".join(
            str(value)
            for value in (
                port.description,
                port.manufacturer,
                port.product,
                port.hwid,
            )
            if value
        ).upper()

        if (
            "RP2040" in blob
            or "CIRCUITPY" in blob
            or "PICO" in blob
            or port.vid == 0x239A
        ):
            return port.device

    return DEFAULT_PORT


# ============================================================
# Windows API
# ============================================================

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


# ============================================================
# Windows API definitions
# ============================================================

user32.GetForegroundWindow.restype = wintypes.HWND

user32.GetWindowTextW.argtypes = [
    wintypes.HWND,
    wintypes.LPWSTR,
    ctypes.c_int,
]

user32.GetWindowTextW.restype = ctypes.c_int

user32.IsWindow.argtypes = [
    wintypes.HWND
]

user32.IsWindow.restype = wintypes.BOOL

user32.IsWindowVisible.argtypes = [
    wintypes.HWND
]

user32.IsWindowVisible.restype = wintypes.BOOL

user32.ShowWindow.argtypes = [
    wintypes.HWND,
    ctypes.c_int
]

user32.ShowWindow.restype = wintypes.BOOL

user32.SetForegroundWindow.argtypes = [
    wintypes.HWND
]

user32.SetForegroundWindow.restype = wintypes.BOOL

user32.BringWindowToTop.argtypes = [
    wintypes.HWND
]

user32.BringWindowToTop.restype = wintypes.BOOL

user32.GetWindowThreadProcessId.argtypes = [
    wintypes.HWND,
    ctypes.POINTER(wintypes.DWORD)
]

user32.GetWindowThreadProcessId.restype = wintypes.DWORD

user32.AttachThreadInput.argtypes = [
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.BOOL
]

user32.AttachThreadInput.restype = wintypes.BOOL


# ShowWindow command
SW_RESTORE = 9


# ============================================================
# Get window title
# ============================================================

def get_window_title(hwnd):

    if not hwnd:
        return ""

    buffer = ctypes.create_unicode_buffer(512)

    length = user32.GetWindowTextW(
        hwnd,
        buffer,
        512
    )

    if length <= 0:
        return ""

    return buffer.value


# ============================================================
# Get current foreground window
# ============================================================

def get_foreground_window():

    return user32.GetForegroundWindow()


# ============================================================
# Get current process ID
# ============================================================

def get_window_process_id(hwnd):

    if not hwnd:
        return None

    pid = wintypes.DWORD()

    user32.GetWindowThreadProcessId(
        hwnd,
        ctypes.byref(pid)
    )

    return pid.value


# ============================================================
# Get current thread ID
# ============================================================

def get_window_thread_id(hwnd):

    if not hwnd:
        return None

    return user32.GetWindowThreadProcessId(
        hwnd,
        None
    )


# ============================================================
# Restore foreground window
# ============================================================

def restore_window(hwnd):

    if not hwnd:
        return False

    if not user32.IsWindow(hwnd):
        print("Target window no longer exists.")

        return False

    print(
        "Trying to restore target:",
        get_window_title(hwnd)
    )

    # --------------------------------------------------------
    # Restore if minimized
    # --------------------------------------------------------

    if not user32.IsWindowVisible(hwnd):

        user32.ShowWindow(
            hwnd,
            SW_RESTORE
        )

    # --------------------------------------------------------
    # First attempt
    # --------------------------------------------------------

    result = user32.SetForegroundWindow(
        hwnd
    )

    time.sleep(0.03)

    current = get_foreground_window()

    if current == hwnd:

        print(
            "Target restored successfully."
        )

        return True

    # --------------------------------------------------------
    # Second attempt
    #
    # Attach input queues temporarily
    # --------------------------------------------------------

    current = get_foreground_window()

    current_thread = get_window_thread_id(
        current
    )

    target_thread = get_window_thread_id(
        hwnd
    )

    print(
        "SetForegroundWindow did not fully restore target."
    )

    print(
        "Current thread:",
        current_thread
    )

    print(
        "Target thread:",
        target_thread
    )

    if (
        current_thread
        and target_thread
        and current_thread != target_thread
    ):

        attached = user32.AttachThreadInput(
            current_thread,
            target_thread,
            True
        )

        if attached:

            try:

                user32.BringWindowToTop(
                    hwnd
                )

                user32.SetForegroundWindow(
                    hwnd
                )

                time.sleep(0.05)

            finally:

                user32.AttachThreadInput(
                    current_thread,
                    target_thread,
                    False
                )

    # --------------------------------------------------------
    # Verify again
    # --------------------------------------------------------

    current = get_foreground_window()

    if current == hwnd:

        print(
            "Target restored successfully."
        )

        return True

    print(
        "WARNING: Could not restore target window."
    )

    print(
        "Current foreground:",
        get_window_title(current)
    )

    return False


# ============================================================
# Load macros
# ============================================================

def load_macros():

    try:

        with open(
            MACRO_FILE,
            "r",
            encoding="utf-8"
        ) as f:

            return json.load(f)

    except FileNotFoundError:

        QMessageBox.critical(
            None,
            "错误",
            f"找不到宏配置文件：\n{MACRO_FILE}"
        )

        return {}

    except json.JSONDecodeError as e:

        QMessageBox.critical(
            None,
            "错误",
            f"macros.json 格式错误：\n\n{e}"
        )

        return {}

    except Exception as e:

        QMessageBox.critical(
            None,
            "错误",
            f"读取 macros.json 失败：\n\n{e}"
        )

        return {}


# ============================================================
# Open serial
# ============================================================

def open_serial(port=None):

    global COM_PORT

    if port:
        COM_PORT = port

    if not COM_PORT:
        COM_PORT = resolve_port()

    try:

        ser = serial.Serial(
            port=COM_PORT,
            baudrate=BAUDRATE,
            timeout=0.2
        )

        print("=" * 60)
        print("RP2040 Macro Keyboard")
        print("=" * 60)
        print("Serial Port :", COM_PORT)
        print("Baudrate    :", BAUDRATE)
        print("Status      : CONNECTED")
        print("=" * 60)

        return ser

    except Exception as e:

        print("=" * 60)
        print("SERIAL CONNECTION ERROR")
        print("=" * 60)

        print(e)

        QMessageBox.critical(
            None,
            "串口连接失败",
            f"无法打开 {COM_PORT}\n\n"
            f"{e}\n\n"
            f"当前可用串口：\n{list_ports_text()}\n\n"
            "检查：\n"
            "  1. Pico 是否插好、是否被别的程序占用\n"
            "  2. 设备管理器里的端口号是否和这里一致\n"
            "  3. 可用 --port COMx 手动指定"
        )

        return None


# ============================================================
# Send command
# ============================================================

def send_command(ser, command):

    if ser is None:
        return False

    try:

        data = command + "\n"

        print(
            "SEND:",
            repr(data)
        )

        ser.write(
            data.encode("utf-8")
        )

        ser.flush()

        return True

    except Exception as e:

        print(
            "SERIAL SEND ERROR:",
            e
        )

        return False


# ============================================================
# Execute macro
# ============================================================

def execute_macro(ser, macro):

    if ser is None:
        return

    actions = macro.get(
        "actions",
        []
    )

    for action in actions:

        action_type = action.get(
            "action",
            ""
        ).upper()

        # ----------------------------------------------------
        # KEY
        # ----------------------------------------------------

        if action_type == "KEY":

            key = action.get(
                "key",
                ""
            )

            if key:

                send_command(
                    ser,
                    f"KEY|{key}"
                )

        # ----------------------------------------------------
        # HOTKEY
        # ----------------------------------------------------

        elif action_type == "HOTKEY":

            keys = action.get(
                "keys",
                []
            )

            if keys:

                keys_text = "+".join(
                    str(k).upper()
                    for k in keys
                )

                send_command(
                    ser,
                    f"HOTKEY|{keys_text}"
                )

        # ----------------------------------------------------
        # TEXT
        # ----------------------------------------------------

        elif action_type == "TEXT":

            text = str(
                action.get(
                    "text",
                    ""
                )
            )

            # 协议按行解析，TEXT 里不能带换行；
            # 多行文本拆成 TEXT + KEY|ENTER。
            lines = (
                text.replace("\r\n", "\n")
                .replace("\r", "\n")
                .split("\n")
            )

            for index, line in enumerate(lines):

                if index > 0:

                    send_command(
                        ser,
                        "KEY|ENTER"
                    )

                if line:

                    for start in range(
                        0,
                        len(line),
                        TEXT_CHUNK_SIZE
                    ):

                        send_command(
                            ser,
                            "TEXT|" + line[
                                start:start + TEXT_CHUNK_SIZE
                            ]
                        )

        # ----------------------------------------------------
        # DELAY
        # ----------------------------------------------------

        elif action_type == "DELAY":

            ms = action.get(
                "ms",
                0
            )

            send_command(
                ser,
                f"DELAY|{ms}"
            )

        else:

            print(
                "UNKNOWN ACTION:",
                action_type
            )


# ============================================================
# Main Window
# ============================================================

class MacroKeyboard(QWidget):

    def __init__(self):

        super().__init__()

        self.setWindowTitle(
            "RP2040 9-Key Macro Keyboard"
        )

        self.resize(
            500,
            550
        )

        # ----------------------------------------------------
        # Our own HWND
        # ----------------------------------------------------

        self.qt_hwnd = int(
            self.winId()
        )

        print(
            "Qt HWND:",
            hex(self.qt_hwnd)
        )

        # ----------------------------------------------------
        # Last target window
        # ----------------------------------------------------

        self.last_target_hwnd = None

        # ----------------------------------------------------
        # Load macros
        # ----------------------------------------------------

        self.macros = load_macros()

        # ----------------------------------------------------
        # Serial receive queue
        # ----------------------------------------------------

        self.rx_queue = queue.Queue()

        self.ser = open_serial()

        # ----------------------------------------------------
        # UI
        # ----------------------------------------------------

        self.init_ui()

        self.start_reader()

        self.rx_timer = QTimer(
            self
        )

        self.rx_timer.timeout.connect(
            self.poll_serial
        )

        self.rx_timer.start(
            100
        )

        # ----------------------------------------------------
        # Foreground monitor
        # ----------------------------------------------------

        self.foreground_timer = QTimer(
            self
        )

        self.foreground_timer.timeout.connect(
            self.monitor_foreground
        )

        self.foreground_timer.start(
            50
        )


    # ========================================================
    # Serial
    # ========================================================

    def start_reader(self):
        """后台读 Pico 的 OK/ERR 回复，不阻塞界面。"""

        ser = self.ser

        if ser is None:
            return

        def read_loop():

            while self.ser is ser:

                try:

                    raw = ser.readline()

                except Exception as error:

                    if self.ser is ser:

                        self.rx_queue.put(
                            f"!读取失败: {error}"
                        )

                    return

                if not raw:
                    continue

                text = raw.decode(
                    "utf-8",
                    "replace"
                ).strip()

                if text:

                    self.rx_queue.put(
                        text
                    )

        threading.Thread(
            target=read_loop,
            daemon=True
        ).start()


    def poll_serial(self):
        """把后台线程收到的行搬到界面（Qt 只允许主线程改控件）。"""

        last = None

        while True:

            try:

                last = self.rx_queue.get_nowait()

            except queue.Empty:

                break

            print(
                "RECV:",
                last
            )

        if (
            last is not None
            and self.rx_label is not None
        ):

            self.rx_label.setText(
                "Pico：" + last[:70]
            )


    def update_serial_status(self):

        if self.ser:

            text = (
                f"串口：{COM_PORT}    ● 已连接"
            )

        else:

            text = (
                f"串口：{COM_PORT or '未选择'}    × 未连接"
            )

        self.status_label.setText(
            text
        )


    def reconnect(self):

        global COM_PORT

        if self.ser:

            try:

                self.ser.close()

            except Exception:

                pass

            self.ser = None

        # 清掉旧端口，让 open_serial 重新检测；
        # 如果用户用 --port / RP2040_PORT 指定过，resolve_port 会尊重它。
        COM_PORT = None

        self.ser = open_serial()

        self.update_serial_status()

        if self.ser:

            self.start_reader()


    def release_all(self):

        if self.ser:

            send_command(
                self.ser,
                "RELEASE"
            )


    # ========================================================
    # UI
    # ========================================================

    def init_ui(self):

        main_layout = QVBoxLayout()

        # ----------------------------------------------------
        # Title
        # ----------------------------------------------------

        title = QLabel(
            "RP2040 9-Key Macro Keyboard"
        )

        title.setAlignment(
            Qt.AlignCenter
        )

        title.setStyleSheet(
            """
            QLabel {
                font-size: 20px;
                font-weight: bold;
                padding: 10px;
            }
            """
        )

        main_layout.addWidget(
            title
        )

        # ----------------------------------------------------
        # Serial status
        # ----------------------------------------------------

        self.status_label = QLabel()

        self.status_label.setAlignment(
            Qt.AlignCenter
        )

        main_layout.addWidget(
            self.status_label
        )

        # ----------------------------------------------------
        # Pico reply + serial buttons
        # ----------------------------------------------------

        self.rx_label = QLabel(
            "Pico：—"
        )

        self.rx_label.setAlignment(
            Qt.AlignCenter
        )

        self.rx_label.setStyleSheet(
            "color: #666; font-size: 12px;"
        )

        main_layout.addWidget(
            self.rx_label
        )

        button_row = QHBoxLayout()

        self.reconnect_button = QPushButton(
            "重新连接串口"
        )

        self.reconnect_button.clicked.connect(
            self.reconnect
        )

        self.release_button = QPushButton(
            "松开所有按键"
        )

        self.release_button.clicked.connect(
            self.release_all
        )

        button_row.addWidget(
            self.reconnect_button
        )

        button_row.addWidget(
            self.release_button
        )

        main_layout.addLayout(
            button_row
        )

        self.update_serial_status()

        # ----------------------------------------------------
        # Target window
        # ----------------------------------------------------

        self.target_label = QLabel(
            "目标窗口：等待中..."
        )

        self.target_label.setAlignment(
            Qt.AlignCenter
        )

        self.target_label.setStyleSheet(
            """
            QLabel {
                font-size: 14px;
                padding: 6px;
            }
            """
        )

        main_layout.addWidget(
            self.target_label
        )

        # ----------------------------------------------------
        # Grid
        # ----------------------------------------------------

        grid = QGridLayout()

        grid.setSpacing(
            10
        )

        for index in range(1, 10):

            macro_id = str(index)

            macro = self.macros.get(
                macro_id,
                {
                    "name": f"按键 {macro_id}",
                    "actions": []
                }
            )

            name = macro.get(
                "name",
                f"按键 {macro_id}"
            )

            button = QPushButton(
                f"{macro_id}\n{name}"
            )

            button.setMinimumSize(
                140,
                105
            )

            button.setStyleSheet(
                """
                QPushButton {
                    font-size: 17px;
                    font-weight: bold;
                }

                QPushButton:hover {
                    font-size: 18px;
                }

                QPushButton:pressed {
                    padding-top: 3px;
                    padding-left: 3px;
                }
                """
            )

            button.clicked.connect(
                lambda checked=False,
                mid=macro_id:
                self.on_macro_clicked(mid)
            )

            row = (
                index - 1
            ) // 3

            col = (
                index - 1
            ) % 3

            grid.addWidget(
                button,
                row,
                col
            )

        main_layout.addLayout(
            grid
        )

        # ----------------------------------------------------
        # Info
        # ----------------------------------------------------

        info = QLabel(
            "点击宏按钮后，会自动恢复最后使用的目标窗口"
        )

        info.setAlignment(
            Qt.AlignCenter
        )

        main_layout.addWidget(
            info
        )

        self.setLayout(
            main_layout
        )


    # ========================================================
    # Monitor foreground
    # ========================================================

    def monitor_foreground(self):

        hwnd = get_foreground_window()

        if not hwnd:
            return

        # ----------------------------------------------------
        # Ignore our own Qt window
        # ----------------------------------------------------

        if hwnd == self.qt_hwnd:

            return

        # ----------------------------------------------------
        # Ignore child windows belonging to our process
        # ----------------------------------------------------

        our_pid = kernel32.GetCurrentProcessId()

        foreground_pid = get_window_process_id(
            hwnd
        )

        if foreground_pid == our_pid:

            return

        # ----------------------------------------------------
        # Save as target
        # ----------------------------------------------------

        if hwnd != self.last_target_hwnd:

            self.last_target_hwnd = hwnd

            title = get_window_title(
                hwnd
            )

            if not title:

                title = "(无标题)"

            print(
                "TARGET WINDOW:",
                hex(hwnd),
                title
            )

            self.target_label.setText(
                f"目标窗口：{title}"
            )


    # ========================================================
    # Macro clicked
    # ========================================================

    def on_macro_clicked(
        self,
        macro_id
    ):

        print()
        print("=" * 60)
        print(
            f"MACRO {macro_id} PRESSED"
        )
        print("=" * 60)

        # ----------------------------------------------------
        # Check target
        # ----------------------------------------------------

        if not self.last_target_hwnd:

            QMessageBox.warning(
                self,
                "没有目标窗口",
                "还没有记录到目标窗口。\n\n"
                "请先点击记事本或浏览器，"
                "然后再点击宏按钮。"
            )

            return

        target = self.last_target_hwnd

        target_title = get_window_title(
            target
        )

        print(
            "TARGET:",
            target_title
        )

        # ----------------------------------------------------
        # Restore target
        # ----------------------------------------------------

        restored = restore_window(
            target
        )

        if not restored:

            QMessageBox.warning(
                self,
                "恢复目标窗口失败",
                "Windows 没有允许恢复目标窗口。\n\n"
                f"目标：{target_title}\n\n"
                "宏没有发送。"
            )

            return

        # ----------------------------------------------------
        # IMPORTANT
        #
        # Give Windows a short moment to finish activation
        # before HID input starts.
        # ----------------------------------------------------

        time.sleep(
            0.08
        )

        # ----------------------------------------------------
        # Verify again
        # ----------------------------------------------------

        current = get_foreground_window()

        if current != target:

            print(
                "FOREGROUND VERIFICATION FAILED"
            )

            print(
                "Expected:",
                target_title
            )

            print(
                "Actual:",
                get_window_title(current)
            )

            return

        print(
            "FOREGROUND OK:",
            target_title
        )

        # ----------------------------------------------------
        # Get macro
        # ----------------------------------------------------

        macro = self.macros.get(
            macro_id
        )

        if not macro:

            print(
                "Macro not found:",
                macro_id
            )

            return

        # ----------------------------------------------------
        # Send
        # ----------------------------------------------------

        execute_macro(
            self.ser,
            macro
        )

        print(
            "MACRO SENT."
        )


    # ========================================================
    # Close
    # ========================================================

    def closeEvent(
        self,
        event
    ):

        print(
            "Closing macro keyboard..."
        )

        if self.ser:

            try:

                # 先松开所有键，避免异常退出时修饰键卡住
                send_command(
                    self.ser,
                    "RELEASE"
                )

                self.ser.close()

            except Exception:
                pass

        event.accept()


# ============================================================
# Main
# ============================================================

def main():

    global COM_PORT

    parser = argparse.ArgumentParser(
        description="RP2040 9-key macro keyboard (Windows host)"
    )

    parser.add_argument(
        "--port",
        help="串口，例如 COM6；不填则自动检测"
    )

    parser.add_argument(
        "--list-ports",
        action="store_true",
        help="列出当前串口后退出"
    )

    args, _ = parser.parse_known_args()

    if args.list_ports:

        print(
            list_ports_text()
        )

        return

    COM_PORT = resolve_port(
        args.port
    )

    print(
        "Using serial port:",
        COM_PORT
    )

    app = QApplication(
        [sys.argv[0]]
    )

    window = MacroKeyboard()

    window.show()

    sys.exit(
        app.exec_()
    )


if __name__ == "__main__":

    main()