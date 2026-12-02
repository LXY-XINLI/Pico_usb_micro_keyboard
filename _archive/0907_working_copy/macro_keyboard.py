import sys
import json
import time
import ctypes
from ctypes import wintypes

import serial

from PyQt5.QtWidgets import (
    QApplication,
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

COM_PORT = "COM6"
BAUDRATE = 115200

MACRO_FILE = "macros.json"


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

def open_serial():

    try:

        ser = serial.Serial(
            port=COM_PORT,
            baudrate=BAUDRATE,
            timeout=1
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
            f"请确认 RP2040 Data CDC 是 {COM_PORT}"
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

            text = action.get(
                "text",
                ""
            )

            send_command(
                ser,
                f"TEXT|{text}"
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
        # Serial
        # ----------------------------------------------------

        self.ser = open_serial()

        # ----------------------------------------------------
        # UI
        # ----------------------------------------------------

        self.init_ui()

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

        if self.ser:

            serial_text = (
                f"串口：{COM_PORT}    ● 已连接"
            )

        else:

            serial_text = (
                f"串口：{COM_PORT}    × 未连接"
            )

        self.status_label = QLabel(
            serial_text
        )

        self.status_label.setAlignment(
            Qt.AlignCenter
        )

        main_layout.addWidget(
            self.status_label
        )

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

                self.ser.close()

            except Exception:
                pass

        event.accept()


# ============================================================
# Main
# ============================================================

def main():

    app = QApplication(
        sys.argv
    )

    window = MacroKeyboard()

    window.show()

    sys.exit(
        app.exec_()
    )


if __name__ == "__main__":

    main()