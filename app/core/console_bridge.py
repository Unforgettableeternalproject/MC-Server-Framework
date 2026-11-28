"""
主控台橋接程序

給「沒有 RCON」的伺服器（例如 Hytale）用的 stdin 中繼。

MCSF 的 CLI 每次呼叫都是獨立的進程：start 結束後，持有伺服器 stdin 的
Popen 物件就跟著消失，之後的 stop / send 再也送不了指令進去。Minecraft
靠 RCON 繞過這個問題；沒有 RCON 的伺服器則改由這支橋接程序常駐：

    launcher ──(啟動)──▶ console_bridge ──(stdin PIPE)──▶ 伺服器進程
    stop / send ──(附加一行)──▶ runtime/console.in ──(橋接轉送)──┘

- 橋接程序的生命週期與伺服器相同：伺服器結束，橋接也以相同結束碼結束
- 伺服器的 stdout/stderr 直接繼承橋接程序的（由 launcher 導向 session.log）
- 只轉送「完整的一行」，寫到一半的內容會留到下一輪再讀

呼叫方式（由 launcher 組出，不需手動執行）：
    python -m app.main __console-bridge <inbox> <cwd> -- <command...>
"""

import subprocess
import sys
import time
from pathlib import Path
from typing import List

# 檢查 inbox 新內容的間隔（秒）
POLL_INTERVAL = 0.3

# app.main 用來辨識橋接模式的保留子指令
BRIDGE_SUBCOMMAND = "__console-bridge"


def build_bridge_command(inbox: Path, cwd: Path, command: List[str]) -> List[str]:
    """組出啟動橋接程序的指令（區分原始碼執行與 PyInstaller 打包）"""
    if getattr(sys, "frozen", False):
        prefix = [sys.executable, BRIDGE_SUBCOMMAND]
    else:
        prefix = [sys.executable, "-m", "app.main", BRIDGE_SUBCOMMAND]
    return prefix + [str(inbox), str(cwd), "--"] + list(command)


def run_bridge(argv: List[str]) -> int:
    """
    橋接主迴圈

    Args:
        argv: [inbox, cwd, "--", command...]

    Returns:
        伺服器進程的結束碼
    """
    if len(argv) < 4 or argv[2] != "--":
        print("用法: __console-bridge <inbox> <cwd> -- <command...>", file=sys.stderr)
        return 2

    inbox = Path(argv[0])
    cwd = Path(argv[1])
    command = argv[3:]

    # 每次啟動都從空的 inbox 開始，避免把上一輪殘留的指令（例如 /stop）重送一次
    inbox.parent.mkdir(parents=True, exist_ok=True)
    inbox.write_bytes(b"")

    creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    process = subprocess.Popen(
        command,
        cwd=str(cwd),
        stdin=subprocess.PIPE,
        creationflags=creation_flags,
    )

    with open(inbox, "rb") as reader:
        pending = b""
        while process.poll() is None:
            chunk = reader.read()
            if not chunk:
                time.sleep(POLL_INTERVAL)
                continue

            pending += chunk
            *lines, pending = pending.split(b"\n")
            for line in lines:
                try:
                    process.stdin.write(line.rstrip(b"\r") + b"\n")
                    process.stdin.flush()
                except OSError:
                    # 伺服器正在結束、stdin 已關閉，下一輪 poll() 會收尾
                    break

    return process.returncode
