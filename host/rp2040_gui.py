import os
import sys
import serial
import serial.tools.list_ports

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QApplication,
    QWidget,
    QPushButton,
    QLabel,
    QVBoxLayout,
    QHBoxLayout,
)


# =========================
# RP2040 配置
# =========================

def resolve_port():
    """优先 RP2040_PORT 环境变量，其次自动检测，最后退回 COM6。"""

    env_port = os.environ.get("RP2040_PORT", "").strip()

    if env_port:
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

    return "COM6"


COM_PORT = resolve_port()
BAUDRATE = 115200

# 点击后等待 10 秒
DELAY_MS = 10000


# =========================
# RP2040 Controller
# =========================

class RP2040Controller:

    def __init__(self):
        self.ser = None

    def connect(self):
        try:
            self.ser = serial.Serial(
                COM_PORT,
                BAUDRATE,
                timeout=1
            )

            print(f"RP2040 connected: {COM_PORT}")
            return True

        except Exception as e:

            print("Connection failed:", e)
            print("Available ports:")

            for port in serial.tools.list_ports.comports():
                print(
                    " ",
                    port.device,
                    port.description
                )

            return False

    def send(self, command):

        if self.ser is None:
            return False

        try:
            self.ser.write(
                (command + "\n").encode("utf-8")
            )

            self.ser.flush()

            print("SEND:", command)

            return True

        except Exception as e:
            print("Send failed:", e)
            return False


# =========================
# Qt5 GUI
# =========================

class MainWindow(QWidget):

    def __init__(self):

        super().__init__()

        self.setWindowTitle(
            "RP2040 HID Controller - 10秒延迟测试"
        )

        self.resize(600, 300)

        self.controller = RP2040Controller()

        self.pending_command = None

        self.setup_ui()

        self.connect_device()

    # =========================
    # UI
    # =========================

    def setup_ui(self):

        layout = QVBoxLayout()

        title = QLabel(
            "RP2040 HID Controller"
        )

        title.setAlignment(
            Qt.AlignCenter
        )

        title.setStyleSheet(
            "font-size: 24px; font-weight: bold;"
        )

        layout.addWidget(title)

        buttons = QHBoxLayout()

        self.btn1 = QPushButton("1")
        self.btn2 = QPushButton("2")
        self.btn3 = QPushButton("3")

        for button in (
            self.btn1,
            self.btn2,
            self.btn3
        ):

            button.setMinimumHeight(100)

            button.setStyleSheet(
                "font-size: 36px;"
            )

        self.btn1.clicked.connect(
            lambda: self.schedule_send("1")
        )

        self.btn2.clicked.connect(
            lambda: self.schedule_send("2")
        )

        self.btn3.clicked.connect(
            lambda: self.schedule_send("3")
        )

        buttons.addWidget(self.btn1)
        buttons.addWidget(self.btn2)
        buttons.addWidget(self.btn3)

        layout.addLayout(buttons)

        self.status = QLabel(
            "状态：正在连接..."
        )

        self.status.setAlignment(
            Qt.AlignCenter
        )

        self.status.setStyleSheet(
            "font-size: 16px;"
        )

        layout.addWidget(self.status)

        self.setLayout(layout)

    # =========================
    # 连接 RP2040
    # =========================

    def connect_device(self):

        if self.controller.connect():

            self.status.setText(
                "状态：RP2040 已连接"
            )

        else:

            self.status.setText(
                "状态：连接失败"
            )

    # =========================
    # 点击按钮
    # =========================

    def schedule_send(self, command):

        # 记录命令
        self.pending_command = command

        print(
            f"CLICK: {command}"
        )

        print(
            "等待 10 秒后发送..."
        )

        self.status.setText(
            f"已点击 {command}，10 秒后发送"
        )

        # 暂时禁用三个按钮，避免重复点击
        self.btn1.setEnabled(False)
        self.btn2.setEnabled(False)
        self.btn3.setEnabled(False)

        # 10 秒后执行
        QTimer.singleShot(
            DELAY_MS,
            self.execute_pending
        )

    # =========================
    # 真正发送
    # =========================

    def execute_pending(self):

        command = self.pending_command

        if command is None:
            return

        print(
            f"10秒结束，发送: {command}"
        )

        success = self.controller.send(
            command
        )

        if success:

            self.status.setText(
                f"已发送：{command}"
            )

        else:

            self.status.setText(
                "发送失败"
            )

        # 恢复按钮
        self.btn1.setEnabled(True)
        self.btn2.setEnabled(True)
        self.btn3.setEnabled(True)

        self.pending_command = None


# =========================
# Main
# =========================

if __name__ == "__main__":

    app = QApplication(sys.argv)

    window = MainWindow()

    window.show()

    sys.exit(
        app.exec_()
    )

