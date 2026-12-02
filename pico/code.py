# ============================================================
# RP2040 / Raspberry Pi Pico —— USB HID 宏键盘固件
#
# 运行环境：CircuitPython 10.x（本目录配套 10.3.0）
# 依赖库  ：lib/adafruit_hid/
#
# 工作方式
#   电脑端（host/macro_keyboard.py）通过 USB 串口按行发送命令，
#   本程序解析后调用 adafruit_hid 在「当前前台窗口」里敲键。
#
# 协议（一行一条，UTF-8，\n 结尾，| 分隔，命令不区分大小写）
#   KEY|A              敲一下 A
#   KEY|ENTER          敲一下回车（支持 ENTER/ESC/TAB/F1..F12/方向键等）
#   HOTKEY|CTRL+C      按住组合键再松开（CTRL/SHIFT/ALT/GUI）
#   TEXT|Hello         逐字输入一段 ASCII 文本
#   DELAY|500          等待 500 毫秒
#   RELEASE            松开所有按键（出错/退出时兜底）
#
# 每条命令处理完会回一行：
#   OK|KEY|A
#   ERR|unknown key: FOO
#
# 注意
#   - TEXT 只支持 ASCII。中文/emoji 无法用美式键盘布局输入，
#     会返回 ERR，不会乱敲。
#   - 协议按行解析，所以 TEXT 里不能有换行；需要换行请发 KEY|ENTER。
#   - 组合键里的字母请写单个字符（CTRL+C），不要写 CTRL+KEY_C。
# ============================================================

import sys
import time

import supervisor
import usb_hid

from adafruit_hid.keyboard import Keyboard
from adafruit_hid.keycode import Keycode
from adafruit_hid.keyboard_layout_us import KeyboardLayoutUS


# ============================================================
# HID 初始化
# ============================================================

keyboard = Keyboard(usb_hid.devices)

layout = KeyboardLayoutUS(keyboard)


# ============================================================
# 键名表
# ============================================================

MODIFIERS = {
    "CTRL": Keycode.CONTROL,
    "CONTROL": Keycode.CONTROL,
    "SHIFT": Keycode.SHIFT,
    "ALT": Keycode.ALT,
    "OPTION": Keycode.ALT,
    "GUI": Keycode.GUI,
    "WIN": Keycode.GUI,
    "WINDOWS": Keycode.GUI,
    "CMD": Keycode.GUI,
    "COMMAND": Keycode.GUI,
    "META": Keycode.GUI,
}

KEYS = {
    "ENTER": Keycode.ENTER,
    "RETURN": Keycode.ENTER,
    "ESC": Keycode.ESCAPE,
    "ESCAPE": Keycode.ESCAPE,
    "TAB": Keycode.TAB,
    "SPACE": Keycode.SPACEBAR,
    "SPACEBAR": Keycode.SPACEBAR,
    "BACKSPACE": Keycode.BACKSPACE,
    "BKSP": Keycode.BACKSPACE,
    "DELETE": Keycode.DELETE,
    "DEL": Keycode.DELETE,
    "INSERT": Keycode.INSERT,
    "INS": Keycode.INSERT,
    "HOME": Keycode.HOME,
    "END": Keycode.END,
    "PAGEUP": Keycode.PAGE_UP,
    "PAGE_UP": Keycode.PAGE_UP,
    "PAGEDOWN": Keycode.PAGE_DOWN,
    "PAGE_DOWN": Keycode.PAGE_DOWN,
    "UP": Keycode.UP_ARROW,
    "UPARROW": Keycode.UP_ARROW,
    "UP_ARROW": Keycode.UP_ARROW,
    "DOWN": Keycode.DOWN_ARROW,
    "DOWNARROW": Keycode.DOWN_ARROW,
    "DOWN_ARROW": Keycode.DOWN_ARROW,
    "LEFT": Keycode.LEFT_ARROW,
    "LEFTARROW": Keycode.LEFT_ARROW,
    "LEFT_ARROW": Keycode.LEFT_ARROW,
    "RIGHT": Keycode.RIGHT_ARROW,
    "RIGHTARROW": Keycode.RIGHT_ARROW,
    "RIGHT_ARROW": Keycode.RIGHT_ARROW,
    "CAPSLOCK": Keycode.CAPS_LOCK,
    "CAPS_LOCK": Keycode.CAPS_LOCK,
    "PRINTSCREEN": Keycode.PRINT_SCREEN,
    "PRINT_SCREEN": Keycode.PRINT_SCREEN,
    "PAUSE": Keycode.PAUSE,
    "SCROLLLOCK": Keycode.SCROLL_LOCK,
    "SCROLL_LOCK": Keycode.SCROLL_LOCK,
}

for _i in range(1, 13):
    KEYS["F%d" % _i] = getattr(Keycode, "F%d" % _i)


# 数字 / 字母的 Keycode，组合键里会用到
_DIGIT_NAMES = (
    "ZERO",
    "ONE",
    "TWO",
    "THREE",
    "FOUR",
    "FIVE",
    "SIX",
    "SEVEN",
    "EIGHT",
    "NINE",
)

# 需要按 Shift 的符号
SHIFTED_SYMBOLS = {
    "!": "ONE",
    "@": "TWO",
    "#": "THREE",
    "$": "FOUR",
    "%": "FIVE",
    "^": "SIX",
    "&": "SEVEN",
    "*": "EIGHT",
    "(": "NINE",
    ")": "ZERO",
    "_": "MINUS",
    "+": "EQUALS",
    "{": "LEFT_BRACKET",
    "}": "RIGHT_BRACKET",
    "|": "BACKSLASH",
    ":": "SEMICOLON",
    '"': "QUOTE",
    "~": "GRAVE_ACCENT",
    "<": "COMMA",
    ">": "PERIOD",
    "?": "FORWARD_SLASH",
}

# 不需要 Shift 的符号
PLAIN_SYMBOLS = {
    "-": "MINUS",
    "=": "EQUALS",
    "[": "LEFT_BRACKET",
    "]": "RIGHT_BRACKET",
    "\\": "BACKSLASH",
    ";": "SEMICOLON",
    "'": "QUOTE",
    "`": "GRAVE_ACCENT",
    ",": "COMMA",
    ".": "PERIOD",
    "/": "FORWARD_SLASH",
}


# ============================================================
# 字符 → Keycode
# ============================================================

def char_keycode(char, shift_letters=True):
    """返回 (keycode, 是否需要 Shift)；无法映射时返回 (None, False)。

    组合键里的字母默认不按 Shift（CTRL+C 不是 CTRL+SHIFT+C），
    所以 do_hotkey 会传 shift_letters=False。
    """

    if len(char) != 1:
        return (None, False)

    if "a" <= char <= "z":
        return (getattr(Keycode, char.upper()), False)

    if "A" <= char <= "Z":
        return (getattr(Keycode, char), shift_letters)

    if "0" <= char <= "9":
        return (getattr(Keycode, _DIGIT_NAMES[int(char)]), False)

    if char in SHIFTED_SYMBOLS:
        return (getattr(Keycode, SHIFTED_SYMBOLS[char]), True)

    if char in PLAIN_SYMBOLS:
        return (getattr(Keycode, PLAIN_SYMBOLS[char]), False)

    return (None, False)


# ============================================================
# 命令实现
# ============================================================

def do_key(name):
    name = name.strip()

    if not name:
        raise ValueError("empty key")

    upper = name.upper()

    if upper in KEYS:
        keyboard.press(KEYS[upper])
        keyboard.release_all()
        return

    if len(name) == 1:
        # 单字符统一交给 layout，自动处理大小写和 Shift
        layout.write(name)
        return

    raise ValueError("unknown key: %s" % name)


def do_hotkey(combo):
    parts = [p.strip() for p in combo.split("+") if p.strip()]

    if not parts:
        raise ValueError("empty hotkey")

    codes = []
    need_shift = False

    for part in parts:
        upper = part.upper()

        if upper in MODIFIERS:
            codes.append(MODIFIERS[upper])
            continue

        if upper in KEYS:
            codes.append(KEYS[upper])
            continue

        code, shifted = char_keycode(
            part,
            shift_letters=False
        )

        if code is None:
            raise ValueError("unknown key: %s" % part)

        codes.append(code)
        need_shift = need_shift or shifted

    if need_shift and Keycode.SHIFT not in codes:
        codes.insert(0, Keycode.SHIFT)

    keyboard.press(*codes)
    time.sleep(0.02)
    keyboard.release_all()


def do_text(text):
    # 美式键盘布局只能敲 ASCII
    for char in text:
        if ord(char) > 126 or ord(char) < 32:
            raise ValueError("TEXT only supports printable ASCII")

    layout.write(text)


def do_delay(text):
    try:
        ms = int(text.strip())
    except ValueError:
        raise ValueError("bad delay: %s" % text)

    if ms < 0:
        ms = 0

    if ms > 60000:
        ms = 60000

    time.sleep(ms / 1000.0)


# ============================================================
# 命令分发
# ============================================================

def handle(line):
    if "|" in line:
        command, argument = line.split("|", 1)
    else:
        command, argument = line, ""

    command = command.strip().upper()

    if command == "KEY":
        do_key(argument)

    elif command == "HOTKEY":
        do_hotkey(argument)

    elif command == "TEXT":
        do_text(argument)

    elif command == "DELAY":
        do_delay(argument)

    elif command == "RELEASE":
        keyboard.release_all()

    elif command in ("PING", "HELLO"):
        # 用来确认固件活着
        pass

    else:
        raise ValueError("unknown command: %s" % command)


# ============================================================
# 主循环
# ============================================================

def main():
    # 开机先松开所有键，避免上一次异常退出留下按住的键
    keyboard.release_all()

    print("READY|RP2040 Macro Keyboard")

    buffer = ""

    while True:
        if not supervisor.runtime.serial_bytes_available:
            time.sleep(0.001)
            continue

        char = sys.stdin.read(1)

        if char == "\r":
            continue

        if char != "\n":
            buffer += char

            # 防止没有换行的垃圾数据把内存吃满
            if len(buffer) > 512:
                buffer = ""
                print("ERR|line too long")

            continue

        line = buffer
        buffer = ""

        if not line.strip():
            continue

        try:
            handle(line)
            print("OK|" + line)

        except Exception as error:
            # 任何异常都先松键，避免修饰键卡住
            keyboard.release_all()
            print("ERR|" + str(error))


main()
