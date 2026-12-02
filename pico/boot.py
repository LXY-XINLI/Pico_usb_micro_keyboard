# ============================================================
# Raspberry Pi Pico / RP2040 —— CircuitPython 启动脚本
#
# 只做一件事：把 USB HID 配置成「键盘」。
# 这段必须放在 boot.py，不能放 code.py：
#   boot.py 在 USB 枚举之前执行，改完描述符后主机看到的就是键盘；
#   放 code.py 会在每次软重载时重新枚举，串口会闪断。
#
# 复制到 CIRCUITPY 根目录后，需要拔插一次 USB（或按 RST）生效。
# ============================================================

import usb_hid

# 只保留键盘，去掉默认的鼠标 / 多媒体键，避免主机多出无用设备。
# 如果以后想加音量键，把 usb_hid.Device.CONSUMER_CONTROL 也加进来。
usb_hid.enable(
    (
        usb_hid.Device.KEYBOARD,
    )
)
