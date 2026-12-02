# RP2040 / Pico USB 宏键盘

> 一块 Raspberry Pi Pico（RP2040）刷上 CircuitPython，插到电脑上就是一个 **9 键 USB 宏键盘**；
> 电脑端用 PyQt5 小窗口点按钮，Pico 负责在**你最后使用的那个窗口**里敲键。

| 项 | 值 |
|---|---|
| 主控 | Raspberry Pi Pico / RP2040（双核 Cortex-M0+，264 KB SRAM） |
| 板载 Flash | 标准版 2 MB；4 MB 兼容板同样可用（固件只占前 2 MB） |
| 固件 | CircuitPython **10.3.0**（`raspberry_pi_pico` 版 UF2） |
| HID 库 | `adafruit_hid`（来自 Adafruit CircuitPython Bundle 20260905） |
| 电脑端 | Windows 10/11 + Python 3.12 + PyQt5 5.15.2 + pyserial 3.5 |
| 通信 | USB 串口（CDC），115200（USB CDC 实际忽略波特率） |
| 主程序 | `host/macro_keyboard.py` |
| 测试程序 | `host/rp2040_gui.py`（10 秒延迟测试） |
| 宏配置 | `host/macros.json` |
| Pico 固件 | `pico/code.py` + `pico/boot.py` + `pico/lib/adafruit_hid/` |

---

## 目录

1. [这是什么](#1-这是什么)
2. [工作原理](#2-工作原理)
3. [目录结构](#3-目录结构)
4. [硬件与软件环境](#4-硬件与软件环境)
5. [快速开始](#5-快速开始)
6. [串口协议](#6-串口协议)
7. [macros.json 写法](#7-macrosjson-写法)
8. [使用说明](#8-使用说明)
9. [代码结构](#9-代码结构)
10. [已知限制](#10-已知限制)
11. [常见问题](#11-常见问题)
12. [版本沿革](#12-版本沿革)
13. [本次改动记录](#13-本次改动记录)

---

## 1. 这是什么

这是一个**分体式**的宏键盘：

```
┌──────────────────────────┐        USB 串口         ┌─────────────────────┐
│ Windows 电脑              │  KEY|CTRL+C 等文本命令   │ Raspberry Pi Pico   │
│ host/macro_keyboard.py   │ ──────────────────────> │ pico/code.py        │
│  · 9 个宏按钮             │                         │  · 解析命令          │
│  · 记住最后的目标窗口      │                         │  · 调用 adafruit_hid │
│  · 点击时把焦点切回去      │                         │  · 以 USB 键盘身份   │
└──────────────────────────┘                         │    敲键              │
                                                     └──────────┬──────────┘
                                                                │ USB HID
                                                                ▼
                                                     当前前台窗口（记事本/浏览器/…）
```

为什么这么拆：

- **宏放在电脑上**：改 `macros.json` 立即生效，不用重新给 Pico 烧固件；
- **Pico 只做 HID**：它不需要知道“复制”“粘贴”是什么，只负责按下 Ctrl+C；
- **窗口焦点由电脑端处理**：Pico 没法知道 Windows 当前是哪个窗口，这部分必须放主机侧。

这套代码最初在 2026-09-07 调通，原始版本完整保存在 `_archive/0907_working_copy/`。

> 注意：这个目录里原本**没有 Pico 端固件**（只有电脑端两个 .py 和 macros.json）。
> 本次按照电脑端实际发送的协议，补写了 `pico/code.py` 和 `pico/boot.py`。
> 如果你设备里已经有能用的固件，可以继续用，只要它认同一节里的协议即可。

---

## 2. 工作原理

### 2.1 电脑端

1. 启动后打开串口（默认自动找 RP2040 / CircuitPython，找不到退回 `COM6`）；
2. 每 50 ms 记录一次当前前台窗口，**忽略自己**（按 PID 判断），存为“最后目标窗口”；
3. 你点某个宏按钮时：
   - 把焦点切回最后目标窗口（`SetForegroundWindow`，失败时用 `AttachThreadInput` 兜底）；
   - 确认焦点真的切过去了；
   - 按 `macros.json` 里的动作逐条发送串口命令；
4. Pico 收到命令后通过 USB HID 敲键，键就落在目标窗口里。

### 2.2 Pico 端

`code.py` 是一个死循环：

```
读串口一个字符 → 攒到换行 → 按 | 拆命令 → 执行 → 回 OK|... 或 ERR|...
```

`boot.py` 只做一件事：把 USB 配置成键盘（`usb_hid.enable((KEYBOARD,))`）。
放在 `boot.py` 是为了在 USB 枚举前生效，避免每次软重载都闪断串口。

### 2.3 为什么需要“10 秒延迟测试”

`rp2040_gui.py` 是早期用来验证 HID 的：点 1/2/3 后等 10 秒才发送。
这 10 秒足够你手动把焦点切到记事本，用来确认“Pico 真的在敲键”，
排除窗口恢复逻辑的干扰。它不是日常使用的程序。

---

## 3. 目录结构

```
E:\coding\pico_rp2040\
├── README.md                          本文件
├── .gitignore
├── requirements.txt                   Python 依赖
├── run.bat                            启动宏键盘（双击）
├── run_test.bat                       启动 10 秒延迟测试
│
├── host\                             电脑端（Windows）
│   ├── macro_keyboard.py              主程序：9 键 GUI + 窗口恢复 + 串口
│   ├── rp2040_gui.py                  10 秒延迟测试
│   └── macros.json                    9 个宏的定义
│
├── pico\                             Pico 端（复制到 CIRCUITPY 根目录）
│   ├── boot.py                        配置 USB HID 为键盘
│   ├── code.py                        串口协议解析 + 敲键
│   └── lib\
│       └── adafruit_hid\              键盘/布局库（8 个 .mpy）
│
├── firmware\
│   ├── adafruit-circuitpython-raspberry_pi_pico-en_US-10.3.0.uf2
│   └── bundle-10.x-mpy-20260905\      完整 Adafruit 库包（参考用，可不复制）
│
└── _archive\
    └── 0907_working_copy\             2026-09-07 调通时的原始三个文件
        ├── macro_keyboard.py
        ├── rp2040_gui.py
        └── macros.json
```

> `firmware/bundle-10.x-mpy-20260905/` 有约 3900 个文件、约 40 MB，
> 只是官方库包备份。真正需要复制到 Pico 的只有 `pico/lib/adafruit_hid/`。

---

## 4. 硬件与软件环境

### 4.1 硬件

| 项 | 说明 |
|---|---|
| 开发板 | Raspberry Pi Pico 或兼容 RP2040 板（4 MB Flash 也可以） |
| USB 线 | **必须能传数据**，很多充电线只有电源 |
| 连接方式 | 直接插电脑 USB；不需要额外接线、不需要按键/矩阵 |
| 板载 LED | 本固件没用到（可自行加状态灯） |

Pico 在这里的身份是 **USB HID 键盘**，不是“读取物理按键的键盘”。
物理按键是电脑屏幕上的 9 个按钮（也可以用触摸屏/远程桌面点）。

### 4.2 软件

| 组件 | 版本 / 说明 |
|---|---|
| CircuitPython | 10.3.0（`firmware/` 里的 UF2） |
| Adafruit Bundle | 20260905（10.x，和 CircuitPython 10.x 匹配） |
| Python | 3.12.10（本机已装） |
| PyQt5 | 5.15.2（本机已装） |
| pyserial | 3.5（本机已装） |
| 操作系统 | Windows（窗口恢复用了 `user32.dll`，不能直接跑在 Linux/macOS） |

检查依赖：

```powershell
python -c "import serial, PyQt5; print(serial.__version__)"
```

缺的话：

```powershell
pip install -r requirements.txt
```

---

## 5. 快速开始

### 第 1 步：给 Pico 刷 CircuitPython

1. 按住 Pico 上的 **BOOTSEL** 再插 USB，电脑出现 `RPI-RP2` 盘；
2. 把 `firmware/adafruit-circuitpython-raspberry_pi_pico-en_US-10.3.0.uf2`
   拖进 `RPI-RP2`；
3. 板子自动重启，出现 `CIRCUITPY` 盘。

> 已经刷过 CircuitPython 10.x 的可以跳过。换固件大版本时建议一起换 `lib`。

### 第 2 步：复制 Pico 端文件

把 `pico/` 里的内容复制到 `CIRCUITPY` 根目录，最终应该是：

```
CIRCUITPY\
├── boot.py
├── code.py
└── lib\
    └── adafruit_hid\
        ├── __init__.mpy
        ├── keyboard.mpy
        ├── keycode.mpy
        ├── keyboard_layout_us.mpy
        └── ...
```

复制完**拔插一次 USB**（`boot.py` 只在硬启动时执行）。

### 第 3 步：确认 Pico 在跑

用 Arduino IDE 串口监视器、PuTTY 或 `python -m serial.tools.miniterm COM6 115200`
打开串口，按一下 Pico 的 RST，应该看到：

```
READY|RP2040 Macro Keyboard
```

手动发一行 `KEY|A`，串口回 `OK|KEY|A`，并且当前窗口里出现一个 `a`。

> 注意：串口同一时间只能被一个程序打开。确认完记得关掉监视器，否则主程序打不开。

### 第 4 步：启动电脑端

双击 `run.bat`，或者：

```powershell
cd host
python macro_keyboard.py
```

指定串口：

```powershell
python macro_keyboard.py --port COM6
```

列出串口：

```powershell
python macro_keyboard.py --list-ports
```

### 第 5 步：用

1. 先点一下你要输入的目标窗口（记事本、浏览器地址栏等）；
2. 再点 GUI 上的宏按钮；
3. GUI 会自动把焦点切回刚才那个窗口，然后 Pico 敲键。

第一次用建议先点“7 输入测试文字”，在记事本里看到
`Hello RP2040 Macro Keyboard!` 就说明整条链路通了。

---

## 6. 串口协议

**一行一条命令，UTF-8，`\n` 结尾，`|` 分隔。** 命令名不区分大小写。

| 命令 | 例子 | 作用 |
|---|---|---|
| `KEY|键名` | `KEY|ENTER` | 敲一下某个键 |
| `KEY|字符` | `KEY|A`、`KEY|1` | 敲一个字符（自动处理大小写/Shift） |
| `HOTKEY|组合` | `HOTKEY|CTRL+C` | 按住组合键再松开 |
| `TEXT|文本` | `TEXT|Hello` | 逐字输入 ASCII 文本 |
| `DELAY|毫秒` | `DELAY|500` | 等待（0–60000） |
| `RELEASE` | `RELEASE` | 松开所有按键（兜底） |
| `PING` | `PING` | 探活，回 `OK|PING` |

Pico 的回复：

```
OK|KEY|ENTER
ERR|unknown key: FOO
```

### 6.1 支持的键名

| 类别 | 可用名字 |
|---|---|
| 修饰键 | `CTRL` / `CONTROL`、`SHIFT`、`ALT` / `OPTION`、`GUI` / `WIN` / `CMD` / `META` |
| 编辑键 | `ENTER` / `RETURN`、`ESC` / `ESCAPE`、`TAB`、`SPACE` / `SPACEBAR`、`BACKSPACE` / `BKSP`、`DELETE` / `DEL`、`INSERT` / `INS` |
| 导航 | `HOME`、`END`、`PAGEUP` / `PAGE_UP`、`PAGEDOWN` / `PAGE_DOWN`、`UP` / `DOWN` / `LEFT` / `RIGHT`（也认 `UP_ARROW` 等） |
| 锁定/系统 | `CAPSLOCK`、`PRINTSCREEN`、`PAUSE`、`SCROLLLOCK` |
| 功能键 | `F1` … `F12` |
| 单字符 | 字母、数字、常见符号（`- = [ ] \ ; ' , . /` 和 Shift 符号 `! @ # $ % ^ & * ( ) _ + { } | : " ~ < > ?`） |

组合键里写单个字符即可：`HOTKEY|CTRL+SHIFT+ESC`、`HOTKEY|WIN+R`。

### 6.2 TEXT 的限制

`TEXT` 使用美式键盘布局逐字输入，**只支持可打印 ASCII（32–126）**：

- ✅ `Hello, world!`、`https://example.com`
- ❌ 中文、emoji、换行、Tab

中文会返回 `ERR|TEXT only supports printable ASCII`，不会乱敲。
需要换行就发 `KEY|ENTER`（电脑端会自动把多行文本拆开）。
单行超过 200 字符时，电脑端会自动拆成多条 `TEXT`，不用手动处理。

---

## 7. macros.json 写法

顶层是 `"1"` 到 `"9"` 九个键，每个键有 `name` 和 `actions`：

```json
{
    "4": {
        "name": "复制",
        "actions": [
            {
                "action": "HOTKEY",
                "keys": ["CTRL", "C"]
            }
        ]
    }
}
```

### 7.1 动作类型

| `action` | 字段 | 说明 |
|---|---|---|
| `KEY` | `key` | 敲一个键，如 `"ENTER"`、`"A"`、`"F5"` |
| `HOTKEY` | `keys`（数组） | 组合键，如 `["CTRL", "SHIFT", "ESC"]` |
| `TEXT` | `text` | 输入 ASCII 文本；多行会自动拆成多次输入 + 回车 |
| `DELAY` | `ms` | 等待毫秒数 |

一个宏可以按顺序放多个动作，例如“打开运行框 → 等 300 ms → 输入 cmd → 回车”：

```json
{
    "9": {
        "name": "打开 CMD",
        "actions": [
            { "action": "HOTKEY", "keys": ["WIN", "R"] },
            { "action": "DELAY", "ms": 300 },
            { "action": "TEXT", "text": "cmd" },
            { "action": "KEY", "key": "ENTER" }
        ]
    }
}
```

### 7.2 当前默认的 9 个键

| 键 | 名称 | 动作 |
|---|---|---|
| 1 | 数字 1 | `KEY|1` |
| 2 | 数字 2 | `KEY|2` |
| 3 | 数字 3 | `KEY|3` |
| 4 | 复制 | `CTRL+C` |
| 5 | 粘贴 | `CTRL+V` |
| 6 | Alt Tab | `ALT+TAB` |
| 7 | 输入测试文字 | `TEXT|Hello RP2040 Macro Keyboard!` |
| 8 | 回车 | `KEY|ENTER` |
| 9 | ESC | `KEY|ESC` |

改完保存，**不用重启程序**？——当前版本是在启动时读取 `macros.json` 的，
改完请关掉 GUI 再开一次（或后续自行加“重新加载”按钮）。

---

## 8. 使用说明

### 8.1 目标窗口是怎么记住的

- 程序每 50 ms 调一次 `GetForegroundWindow()`；
- 如果前台窗口属于自己（按 PID 判断），忽略；
- 否则记为“最后目标窗口”，显示在窗口标题下面；
- 点宏按钮时恢复这个窗口，恢复失败会弹提示，**不会**把按键发到错误的地方。

### 8.2 界面上的两个辅助按钮

| 按钮 | 作用 |
|---|---|
| 重新连接串口 | Pico 拔插过、串口换了，点一下重新打开 |
| 松开所有按键 | 发 `RELEASE`，防止 Ctrl/Shift 卡住 |

窗口底部 `Pico：...` 会显示 Pico 最近一条回复（`OK|...` / `ERR|...`）。

### 8.3 10 秒延迟测试

```powershell
cd host
python rp2040_gui.py
```

点 1/2/3 后，界面提示“10 秒后发送”；这 10 秒内把焦点切到记事本，
时间到就会看到字符。用来单独验证 Pico 固件和串口，不涉及窗口恢复。

测试程序也认 `RP2040_PORT` 环境变量，端口不是 COM6 时先设置它。

### 8.4 命令行参数

| 参数 | 作用 |
|---|---|
| `--port COM6` | 指定串口 |
| `--list-ports` | 列出串口后退出 |

也支持环境变量：

```powershell
$env:RP2040_PORT = "COM6"
python macro_keyboard.py
```

优先级：`--port` > `RP2040_PORT` > 自动检测 > `COM6`。

---

## 9. 代码结构

### 9.1 `host/macro_keyboard.py`

| 区块 | 作用 |
|---|---|
| 串口发现 | `list_ports_text()`、`resolve_port()` |
| Windows API | `get_window_title()`、`get_foreground_window()`、`restore_window()` |
| 宏加载 | `load_macros()`，路径相对脚本，双击也不会找不到 |
| 串口 | `open_serial()`、`send_command()`、后台读线程 |
| 宏执行 | `execute_macro()`：KEY / HOTKEY / TEXT / DELAY |
| GUI | `MacroKeyboard`：9 个按钮、目标窗口、重连、松键 |
| 焦点监控 | `monitor_foreground()`，50 ms 一次 |

### 9.2 `pico/code.py`

| 区块 | 作用 |
|---|---|
| HID 初始化 | `Keyboard` + `KeyboardLayoutUS` |
| 键名表 | `KEYS`、`MODIFIERS`、符号表 |
| 命令 | `do_key()`、`do_hotkey()`、`do_text()`、`do_delay()` |
| 主循环 | 非阻塞读串口，攒行，分发，回 OK/ERR |

### 9.3 数据流

```
点击按钮
  → restore_window(目标 HWND)
  → 验证前台窗口
  → send_command("HOTKEY|CTRL+C")
  → USB CDC
  → Pico: handle() → keyboard.press(CONTROL, C) → release_all()
  → Windows 收到 HID 按键
```

---

## 10. 已知限制

- **只支持 Windows**：窗口恢复依赖 `user32.dll`；Pico 端本身跨平台。
- **TEXT 只支持 ASCII**：中文/emoji 无法用美式键盘布局输入。
- **需要美式键盘布局**：符号映射按 US Layout 写死；系统是其他布局时符号可能不对。
- **没有宏编辑器**：改 `macros.json` 要手动编辑并重启程序。
- **没有鉴权**：任何能打开这个 COM 口的程序都能让 Pico 敲键；只在自己电脑上用。
- **单实例**：同一个串口不能被两个程序同时打开。
- **UAC / 安全桌面**：Windows 在 UAC 弹窗、锁屏、部分全屏游戏里会阻止焦点切换，宏可能不生效。
- **窗口恢复不是 100%**：Windows 前台锁（ForegroundLockTimeout）可能拒绝切换；代码会验证并提示，不会盲发。
- **没有板载按键**：9 个键是屏幕按钮，不是物理键盘。
- **没有 RGB/OLED 状态**：Pico 端没接外设。

---

## 11. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 设备管理器里没有 COM 口 | 线是充电线 / 没刷 CircuitPython / BOOTSEL 模式 | 换数据线；确认出现 `CIRCUITPY` 盘；BOOTSEL 模式下只有 `RPI-RP2` 盘没有串口 |
| `串口连接失败`，提示被占用 | 串口监视器/另一个 GUI 还开着 | 关掉 Arduino 串口监视器、PuTTY、Thonny 等 |
| 提示 `无法打开 COM6`，但设备在 COM7 | 端口号变了 | `python macro_keyboard.py --list-ports` 看实际端口，或 `--port COM7` |
| 打开串口后 Pico 没反应 | `code.py` 没复制 / 库缺失 | 看串口有没有 `READY|`；没有就检查 `CIRCUITPY\code.py` 和 `lib\adafruit_hid` |
| 报 `ModuleNotFoundError: adafruit_hid` | 只复制了 code.py，没复制 lib | 把 `pico/lib/adafruit_hid` 整个目录复制到 `CIRCUITPY/lib/` |
| 能收到 `OK` 但窗口没字 | 焦点不在目标窗口 / 目标窗口是管理员权限 | 先手动点目标窗口；对管理员窗口，GUI 也以管理员运行再试 |
| 点击后焦点没切回去 | Windows 前台锁 / UAC | 再点一次；或把目标窗口手动切到前台后立即点宏 |
| 输入的中文变成问号/乱码 | TEXT 只支持 ASCII | 中文改用输入法手动输入；或把中文放进剪贴板再 `CTRL+V` |
| 符号不对（比如 `@` 变成 `"`） | 系统键盘布局不是 US | Windows 设置里加“英语（美国）”，切换到美式布局 |
| 按了 Ctrl 之后一直粘住 | 程序异常退出，没发 `RELEASE` | 点界面“松开所有按键”，或重新插拔 Pico |
| `macros.json 格式错误` | JSON 少了逗号/括号 | 用 VSCode 打开看红色波浪线；或先备份再改 |
| 改了 `macros.json` 不生效 | 程序启动时只读一次 | 关掉 GUI 重新打开 |
| 改了 `boot.py` 不生效 | `boot.py` 只在硬启动执行 | 拔插 USB 或按 RST |
| 双击 `run.bat` 一闪而过 | Python 不在 PATH / 依赖没装 | 在命令行里运行看报错；`pip install -r requirements.txt` |
| 10 秒测试能打字，主程序不能 | 窗口恢复失败 | 看控制台 `FOREGROUND VERIFICATION FAILED`；换普通窗口（记事本）测试 |

### 调试顺序

1. 串口监视器发 `PING`，有 `OK|PING` → Pico 固件正常；
2. 发 `KEY|A`，记事本里出现 `a` → HID 正常；
3. 跑 `rp2040_gui.py`，10 秒后能打字 → 串口链路正常；
4. 跑 `macro_keyboard.py`，看控制台的 `TARGET WINDOW:` 和 `FOREGROUND OK:` → 窗口恢复正常；
5. 还不行，看 `Pico：ERR|...` 的具体报错。

---

## 12. 版本沿革

| 版本 | 时间 | 内容 |
|---|---|---|
| v1.0 | 2026-09-07 | 调通版：`macro_keyboard.py` + `rp2040_gui.py` + `macros.json`；Pico 端固件不在目录里 |
| **v1.1** | 2026-12-02 | 本次整理：目录分层、补写 Pico 固件、串口自动检测、后台读回复、多行 TEXT、松键兜底、README |

原始 v1.0 三个文件完整保存在 `_archive/0907_working_copy/`，未修改。

---

## 13. 本次改动记录

**2026-12-02**

整理前：`E:\coding\pico_rp2040\` 根目录下散落着 3 个文件、1 个 UF2、1 个 40 MB 的库包，
还有一个 `0907实验成功的一个` 备份目录；没有 README，Pico 端固件缺失，
串口写死 `COM6`，主程序里还有阻塞式 `time.sleep`。

本次做了：

| 类别 | 内容 |
|---|---|
| 结构 | 分成 `host/`（电脑端）、`pico/`（固件）、`firmware/`（UF2 + 库包）、`_archive/`（原始备份） |
| 固件 | 补写 `pico/boot.py`、`pico/code.py`，实现 `KEY/HOTKEY/TEXT/DELAY/RELEASE/PING` 协议，回 `OK/ERR` |
| 依赖 | 把 `adafruit_hid` 从 40 MB 库包里抽到 `pico/lib/`，复制即可用 |
| 串口 | 自动检测 RP2040 / CircuitPython / VID `0x239A`，支持 `--port` 和 `RP2040_PORT` |
| 稳定性 | 后台线程读 Pico 回复；界面显示最近一条 `OK/ERR`；退出/重连时发 `RELEASE` |
| 交互 | 新增“重新连接串口”“松开所有按键”按钮；窗口底部显示 Pico 的 OK/ERR 回复 |
| 文本 | `TEXT` 支持多行（自动拆成 `TEXT` + `KEY|ENTER`）和长文本分块（200 字符/条），并明确只支持 ASCII |
| 路径 | `macros.json` 改为相对脚本定位，双击/换工作目录也能找到 |
| 工具 | `run.bat`、`run_test.bat`、`requirements.txt`、`.gitignore` |
| 文档 | 本 README |

验证情况：

- `python -m py_compile` 通过（4 个 .py 文件语法无误）；
- `macro_keyboard.py` 可在离屏 Qt 下正常 import，`macros.json` 路径解析正确；
- 本机当前**没有连接 Pico**（只有 COM1/COM9，没有 RP2040 串口），
  所以烧录、HID 实际敲键、窗口恢复**未做硬件验证**；
- Pico 端代码按电脑端实际协议编写，首次使用请按第 5 节从 `PING` / `KEY|A` 开始验证。

> 安全提醒：`macros.json` 里不要放密码等敏感文本；这个宏键盘没有鉴权，
> 任何能打开串口的本机程序都可以让 Pico 敲键。
