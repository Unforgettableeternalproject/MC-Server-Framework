"""
CLI 指令介面

提供所有命令列指令
"""

import typer
import time
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import print as rprint
from pathlib import Path
from typing import Optional

# 暫時使用相對路徑，實際執行時會從 main.py 正確設定
# from ..core.scanner import ServerScanner
# from ..core.java_resolver import JavaResolver
# from..core.launcher import ServerLauncher
# from ..core.backup_manager import BackupManager
# from ..core.dns_manager import DNSManager
# from ..utils.yaml_loader import create_default_server_config
# from ..utils.fs import create_instance_directories

app = typer.Typer(
    help="Minecraft 伺服器管理框架 - 快速部署、管理和監控 Minecraft 伺服器",
    add_completion=False
)
console = Console()

# 公鑰抓取失敗時，自動重啟的最大次數
AUTH_MAX_RETRIES = 2

# restart 時，stop 與 start 之間的等待秒數（讓遊戲埠與隧道釋放）
RESTART_GRACE_SECONDS = 5

# 全域設定
SERVERS_ROOT = Path("servers")
CONFIG_ROOT = Path("config")


def get_scanner():
    """取得伺服器掃描器"""
    from ..core.scanner import ServerScanner
    return ServerScanner(SERVERS_ROOT)


def get_java_resolver():
    """取得 Java 解析器"""
    from ..core.java_resolver import JavaResolver
    return JavaResolver(CONFIG_ROOT / "java_registry.yml")


@app.command()
def setup(force: bool = typer.Option(False, "--force", "-f", help="強制重新初始化（覆蓋現有配置）")):
    """
    初始化框架（創建目錄結構和配置文件）
    
    首次使用時會自動執行，也可以手動執行以重置配置。
    
    範例:
        python -m app.main setup           # 初始化（如果尚未初始化）
        python -m app.main setup --force   # 強制重新初始化
    """
    from ..core.initializer import run_initialization
    
    if force:
        console.print("[yellow]⚠️  強制重新初始化將覆蓋配置文件模板[/yellow]")
        if not typer.confirm("確定要繼續嗎？", default=False):
            console.print("[dim]已取消[/dim]")
            return
    
    run_initialization(force=force)


@app.command()
def info():
    """顯示系統資訊和使用指南"""
    
    # 標題
    title = Text("MC Server Framework", style="bold cyan")
    subtitle = Text("Minecraft 伺服器管理框架 v0.1.0", style="dim")
    
    console.print()
    console.print(Panel.fit(
        title + "\n" + subtitle,
        border_style="cyan"
    ))
    
    # 系統簡介
    console.print("\n[bold]📋 系統簡介[/bold]")
    console.print("""
這是一個全功能的 Minecraft 伺服器管理框架，支援：
  • 多版本伺服器管理（Vanilla、Forge、Fabric 等）
  • 自動化部署和啟動
  • Java 版本管理
  • DNS 動態更新（支援 Cloudflare）
  • 隧道穿透（支援 PlayIt.gg，解決 CGNAT 問題）
  • RCON 遠端控制
  • 自動備份和還原
  • 實時日誌查看
""")
    
    # 快速入門
    console.print("\n[bold]🚀 快速入門[/bold]")
    
    quick_start = Table(show_header=True, header_style="bold magenta", box=None)
    quick_start.add_column("步驟", style="cyan", width=5)
    quick_start.add_column("命令", style="green", width=35)
    quick_start.add_column("說明", width=30)
    
    quick_start.add_row("0", "閱讀 GETTING_STARTED.txt", "詳細入門指南")
    quick_start.add_row("1", "scan", "掃描所有伺服器")
    quick_start.add_row("2", "list", "列出伺服器名稱")
    quick_start.add_row("3", "start <name>", "啟動伺服器")
    quick_start.add_row("4", "status <name>", "查看運行狀態")
    quick_start.add_row("5", "logs <name> --follow", "查看實時日誌")
    
    console.print(quick_start)
    
    # 主要指令分類
    console.print("\n[bold]📚 指令分類[/bold]\n")
    
    # 伺服器管理
    console.print("[cyan]● 伺服器管理[/cyan]")
    console.print("  start <name>         啟動伺服器")
    console.print("  stop <name>          停止伺服器")
    console.print("  restart <name>       重啟伺服器")
    console.print("  status <name>        查看狀態")
    console.print("  logs <name>          查看日誌")
    
    # RCON 控制台
    console.print("\n[cyan]● RCON 控制台[/cyan]")
    console.print("  console <name>       進入互動式控制台")
    console.print("  send <name> <cmd>    發送單個指令")
    
    # 隧道管理
    console.print("\n[cyan]● 隧道管理（穿透 CGNAT）[/cyan]")
    console.print("  tunnel status <name>   查看隧道狀態")
    console.print("  tunnel start <name>    啟動隧道")
    console.print("  tunnel stop <name>     停止隧道")
    console.print("  tunnel cleanup <name>  清理孤立隧道")
    console.print("  tunnel diagnose <name> 診斷隧道問題")
    
    # DNS 管理
    console.print("\n[cyan]● DNS 管理[/cyan]")
    console.print("  dns status <name>    查看 DNS 狀態")
    console.print("  dns update <name>    更新 DNS 記錄")
    console.print("  dns test <name>      測試 DNS 配置")
    console.print("  dns diagnose <name>  診斷 DNS 連接問題")
    
    # Java 管理
    console.print("\n[cyan]● Java 管理[/cyan]")
    console.print("  java list            列出所有 Java Profile")
    console.print("  java scan            掃描系統中的 Java")
    console.print("  java validate        驗證 Java 配置")
    
    # 備份管理
    console.print("\n[cyan]● 備份管理[/cyan]")
    console.print("  backup run <name>            立即備份")
    console.print("  backup list <name>           列出備份")
    console.print("  backup restore <name> [#]    還原備份（需先停止伺服器）")
    console.print("  backup status <name>         查看備份設定與排程狀態")
    console.print("  backup cleanup <name>        依保留策略清理舊備份")
    console.print("  backup schedule-start <name> 啟動排程守護")
    console.print("  backup schedule-stop <name>  停止排程守護")
    
    # 診斷工具
    console.print("\n[cyan]● 診斷工具[/cyan]")
    console.print("  check                系統診斷（檢查所有配置）")
    console.print("  diagnose <name>      網絡診斷")
    
    # 配置範例
    console.print("\n[bold]⚙️  配置文件[/bold]\n")
    console.print("  config/app.yml           全局配置（API keys、tunnel 路徑）")
    console.print("  config/java_registry.yml Java 版本配置")
    console.print("  servers/<name>/server.yml 伺服器配置")
    
    # 常見使用場景
    console.print("\n[bold]💡 常見使用場景[/bold]\n")
    
    console.print("[yellow]場景 0: 移植到新電腦後無法運行[/yellow]")
    console.print("  python -m app.main check  # 執行完整系統診斷")
    console.print()
    
    console.print("[yellow]場景 1: 首次啟動伺服器[/yellow]")
    console.print("  1. python -m app.main start dc")
    console.print("  2. python -m app.main logs dc --follow")
    console.print()
    
    console.print("[yellow]場景 2: 使用 RCON 管理伺服器[/yellow]")
    console.print("  python -m app.main console dc")
    console.print("  > op PlayerName")
    console.print("  > whitelist add PlayerName")
    console.print()
    
    console.print("[yellow]場景 3: 解決部分玩家無法連接[/yellow]")
    console.print("  1. python -m app.main dns diagnose dc")
    console.print("  2. 請玩家清除 DNS 緩存: ipconfig /flushdns")
    console.print("  3. 請玩家改用公共 DNS: 8.8.8.8")
    console.print()
    
    console.print("[yellow]場景 4: 伺服器從遊戲內關閉後清理隧道[/yellow]")
    console.print("  python -m app.main tunnel cleanup dc")
    console.print()
    
    # 幫助信息
    console.print("[bold]❓ 獲取幫助[/bold]\n")
    console.print("  python -m app.main --help           查看所有命令")
    console.print("  python -m app.main <command> --help 查看特定命令幫助")
    console.print()
    
    # 文檔鏈接
    console.print("[dim]詳細文檔: docs/ 目錄中的 Markdown 文件[/dim]")
    console.print()


@app.command()
def scan():
    """掃描並顯示所有伺服器實例的配置資訊"""
    scanner = get_scanner()
    instances = scanner.scan_all()
    
    if not instances:
        console.print()
        console.print(Panel(
            "[yellow]未找到任何伺服器實例[/yellow]\n\n"
            "提示: 使用 'init <name>' 創建新的伺服器實例",
            title="[bold]伺服器掃描[/bold]",
            border_style="yellow"
        ))
        console.print()
        return
    
    console.print()
    console.print(f"[bold cyan]📦 找到 {len(instances)} 個伺服器實例[/bold cyan]\n")
    
    table = Table(show_header=True, header_style="bold magenta", box=None)
    table.add_column("名稱", style="cyan", no_wrap=True)
    table.add_column("顯示名稱", style="white")
    table.add_column("類型", style="blue")
    table.add_column("Java", style="yellow")
    table.add_column("🌐 DNS", justify="center")
    table.add_column("🔗 Tunnel", justify="center")
    table.add_column("🎮 RCON", justify="center")
    
    for config in instances:
        dns_icon = "✅" if config.dns.enabled else "⭕"
        tunnel_icon = "✅" if (hasattr(config, 'tunnel') and config.tunnel.enabled) else "⭕"
        rcon_icon = "✅" if (hasattr(config, 'rcon') and config.rcon.enabled) else "⭕"
        
        table.add_row(
            config.meta.name,
            config.meta.display_name,
            config.server.loader.capitalize(),
            config.java.profile,
            dns_icon,
            tunnel_icon,
            rcon_icon
        )
    
    console.print(table)
    console.print()
    console.print("[dim]提示: 使用 'status <name>' 查看詳細狀態[/dim]")
    console.print()


@app.command()
def list():
    """列出所有伺服器名稱（簡單清單格式）"""
    scanner = get_scanner()
    names = scanner.list_instances()
    
    if not names:
        console.print("[yellow]未找到任何伺服器[/yellow]")
        return
    
    console.print(f"\n[green]伺服器列表:[/green]")
    for name in names:
        console.print(f"  • {name}")


@app.command()
def init(server_name: str):
    """初始化新的伺服器實例，創建目錄結構和配置檔"""
    from ..utils.yaml_loader import create_default_server_config
    from ..utils.fs import create_instance_directories
    
    instance_path = SERVERS_ROOT / server_name
    
    if instance_path.exists():
        console.print(f"[red]錯誤: 伺服器 '{server_name}' 已存在[/red]")
        raise typer.Exit(1)
    
    console.print(f"建立伺服器實例: {server_name}")
    
    # 建立目錄結構
    if not create_instance_directories(instance_path):
        console.print("[red]建立目錄失敗[/red]")
        raise typer.Exit(1)
    
    # 建立預設設定檔
    if not create_default_server_config(server_name, instance_path):
        console.print("[red]建立設定檔失敗[/red]")
        raise typer.Exit(1)
    
    console.print(f"[green]✓ 伺服器實例已建立: {instance_path}[/green]")
    console.print(f"\n請將 server.jar 放到: {instance_path / 'server'}")
    console.print(f"然後編輯設定檔: {instance_path / 'server.yml'}")


def _load_config_or_exit(server_name: str):
    """找到實例並載入設定，失敗就直接結束

    start / restart 共用，兩邊的錯誤訊息保持一致。
    """
    from ..utils.yaml_loader import load_server_config

    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)

    if not instance_path:
        console.print()
        console.print(Panel(
            f"[red]找不到伺服器 '{server_name}'[/red]\n\n"
            "使用 'scan' 或 'list' 查看可用的伺服器",
            title="[bold red]錯誤[/bold red]",
            border_style="red"
        ))
        console.print()
        raise typer.Exit(1)

    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)

    return config


def _run_start_sequence(server_name, config, launcher, attach, no_auth_check):
    """啟動流程的共用主體：附加服務同步 → 啟動 → Mojang 公鑰守衛 → 結果回報

    🚨 restart 一定要走這裡，不可以直接呼叫 launcher.restart()。
       launcher 層的 restart 只有 stop + start，會**整個繞過公鑰守衛與附加服務同步**，
       重啟後很可能全場玩家被「Authentication servers are down」擋下卻沒有任何提示。
    """
    # 附加服務設定同步
    #
    # mod 只在啟動時讀自己的設定檔，所以這件事**必須在 launcher.start()
    # 之前**做完，否則這次啟動仍會沿用舊值。同步失敗不阻擋啟動：語音不通
    # 是缺陷，但不該因此讓整台伺服器起不來。
    if config.enabled_services:
        from ..core.service_manager import ServiceManager

        service_mgr = ServiceManager(config)
        for outcome in service_mgr.sync_all():
            if outcome['error']:
                console.print(
                    f"[yellow]⚠️  附加服務 '{outcome['name']}' 設定同步失敗: "
                    f"{outcome['error']}[/yellow]"
                )
            elif outcome['changed']:
                console.print(
                    f"[cyan]已同步附加服務 '{outcome['name']}' 的設定:[/cyan]"
                )
                for key, before, after in outcome['changed']:
                    console.print(f"  [dim]{key}:[/dim] {before} → [green]{after}[/green]")

        # 同步之後仍殘留的不一致（例如 port=-1 這種需要人為判斷的情況）
        for warning in service_mgr.check_all():
            console.print(f"[yellow]⚠️  {warning}[/yellow]")

    # 啟動伺服器
    if not attach:
        console.print()
        console.print(f"[bold cyan]🚀 啟動伺服器: {config.meta.display_name}[/bold cyan]")
        console.print()
    
    started = launcher.start(attach=attach)

    # ---- Mojang 公鑰守衛 ----
    # 伺服器啟動時會向 api.minecraftservices.com 取一次公鑰，這個請求是
    # 機率性失敗的（實測與載入輕重、GC 停頓、連線預熱都無關）。一旦失敗，
    # authlib **不會重試**，該台伺服器的驗證整場失效，所有玩家都會看到
    # 「Authentication servers are down」，只能重開。
    # 因此這裡不預測、只驗證：偵測到失敗就自動重啟。
    if started and not attach and not no_auth_check and config.is_minecraft:
        for attempt in range(1, AUTH_MAX_RETRIES + 1):
            console.print()
            console.print("[dim]等待載入完成，檢查 Mojang 公鑰抓取狀態...[/dim]")
            result = launcher.verify_auth_key()

            if result is True:
                console.print("[green]✓ Mojang 公鑰正常，玩家可以登入[/green]")
                break
            if result is None:
                console.print("[yellow]⚠️  載入逾時或進程已結束，無法判斷公鑰狀態（略過檢查）[/yellow]")
                break

            console.print(
                f"[yellow]⚠️  Mojang 公鑰抓取失敗（第 {attempt}/{AUTH_MAX_RETRIES} 次）[/yellow]"
            )
            console.print(
                "[yellow]   此狀態下所有玩家都會被「Authentication servers are down」擋下，"
                "正在自動重啟...[/yellow]"
            )
            launcher.stop()
            time.sleep(5)
            started = launcher.start(attach=False)
            if not started:
                console.print("[red]✗ 重啟失敗[/red]")
                break
        else:
            console.print(
                f"[red]✗ 重啟 {AUTH_MAX_RETRIES} 次後公鑰仍抓取失敗，"
                "玩家將無法登入，請檢查對外網路[/red]"
            )

    if started:
        if not attach:
            # console 指令走 RCON；橋接模式的伺服器只能用 send
            if config.launch.console_bridge:
                console_hint = f'送出指令: python -m app.main send {server_name} "<指令>"'
            else:
                console_hint = f"進入控制台: python -m app.main console {server_name}"
            console.print()
            console.print(Panel(
                f"[green]✅ 伺服器已成功啟動[/green]\n\n"
                f"PID: [cyan]{launcher.status.pid}[/cyan]\n"
                f"狀態: [green]{launcher.status.state.value}[/green]\n\n"
                f"[dim]查看日誌: python -m app.main logs {server_name} --follow[/dim]\n"
                f"[dim]{console_hint}[/dim]",
                title=f"[bold green]伺服器 {server_name} 運行中[/bold green]",
                border_style="green"
            ))
            console.print()
    else:
        console.print()
        console.print(Panel(
            "[red]啟動失敗，請檢查配置和日誌[/red]\n\n"
            f"[dim]查看日誌: python -m app.main logs {server_name}[/dim]",
            title="[bold red]錯誤[/bold red]",
            border_style="red"
        ))
        console.print()
        raise typer.Exit(1)


@app.command()
def start(
    server_name: str,
    attach: bool = typer.Option(False, "--attach", "-a", help="附加到終端，顯示即時日誌"),
    no_auth_check: bool = typer.Option(
        False, "--no-auth-check",
        help="略過 Mojang 公鑰檢查（預設會檢查，失敗時自動重啟）"
    )
):
    """啟動伺服器（自動配置 RCON 和隧道）

    範例:
        python -m app.main start dc              # 後台啟動
        python -m app.main start dc --attach     # 附加模式，顯示即時日誌
    """
    from ..core.launcher import ServerLauncher

    config = _load_config_or_exit(server_name)
    launcher = ServerLauncher(config, get_java_resolver())

    _run_start_sequence(server_name, config, launcher, attach, no_auth_check)


@app.command()
def stop(server_name: str):
    """停止正在運行的伺服器（會自動停止隧道）
    
    範例:
        python -m app.main stop dc
    """
    from ..core.launcher import ServerLauncher
    from ..utils.yaml_loader import load_server_config
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print()
        console.print(Panel(
            f"[red]找不到伺服器 '{server_name}'[/red]",
            title="[bold red]錯誤[/bold red]",
            border_style="red"
        ))
        console.print()
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    java_resolver = get_java_resolver()
    launcher = ServerLauncher(config, java_resolver)
    
    console.print()
    console.print(f"[bold yellow]⏹️  停止伺服器: {config.meta.display_name}[/bold yellow]")
    console.print()
    
    if launcher.stop():
        console.print()
        console.print(Panel(
            "[green]✅ 伺服器已成功停止[/green]\n\n"
            "[dim]提示: 使用 'start' 命令重新啟動伺服器[/dim]",
            title=f"[bold green]伺服器 {server_name} 已停止[/bold green]",
            border_style="green"
        ))
        console.print()
    else:
        console.print()
        console.print(Panel(
            "[red]停止失敗，伺服器可能未在運行[/red]\n\n"
            f"[dim]檢查狀態: python -m app.main status {server_name}[/dim]",
            title="[bold red]錯誤[/bold red]",
            border_style="red"
        ))
        console.print()
        raise typer.Exit(1)


@app.command()
def logs(
    server_name: str,
    follow: bool = typer.Option(False, "--follow", "-f", help="跟隨即時日誌（類似 tail -f）"),
    lines: int = typer.Option(50, "--lines", "-n", help="顯示最後 N 行日誌")
):
    """查看伺服器日誌檔
    
    範例:
        python -m app.main logs dc              # 顯示最後 50 行
        python -m app.main logs dc --follow     # 即時追蹤日誌
        python -m app.main logs dc -n 100       # 顯示最後 100 行
    """
    from ..utils.yaml_loader import load_server_config
    from ..core.path_resolver import PathResolver
    import time
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    paths = PathResolver(config)
    log_file = paths.get_session_log()
    
    if not log_file.exists():
        console.print(f"[yellow]日誌檔案不存在: {log_file}[/yellow]")
        console.print("提示: 伺服器可能尚未啟動過")
        raise typer.Exit(1)
    
    try:
        if follow:
            # 即時跟隨模式
            console.print(f"[cyan]跟隨日誌: {log_file}[/cyan]")
            console.print(f"[dim]按 Ctrl+C 停止[/dim]\n")
            console.print("="*60)
            
            # 先顯示最後 N 行
            with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
                all_lines = f.readlines()
                for line in all_lines[-lines:]:
                    print(line, end='')
            
            # 然後跟隨新內容
            with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
                # 移到檔案末尾
                f.seek(0, 2)
                
                while True:
                    line = f.readline()
                    if line:
                        print(line, end='')
                    else:
                        time.sleep(0.1)
        else:
            # 顯示最後 N 行
            console.print(f"[cyan]日誌檔案: {log_file}[/cyan]")
            console.print(f"[dim]顯示最後 {lines} 行[/dim]\n")
            console.print("="*60)
            
            with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
                all_lines = f.readlines()
                for line in all_lines[-lines:]:
                    print(line, end='')
    
    except KeyboardInterrupt:
        console.print("\n\n" + "="*60)
        console.print("[yellow]已停止跟隨日誌[/yellow]")
    except Exception as e:
        console.print(f"[red]讀取日誌失敗: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def restart(
    server_name: str,
    attach: bool = typer.Option(False, "--attach", "-a", help="附加到終端，顯示即時日誌"),
    no_auth_check: bool = typer.Option(
        False, "--no-auth-check",
        help="略過 Mojang 公鑰檢查（預設會檢查，失敗時自動重啟）"
    )
):
    """重啟伺服器（停止後重新啟動，等同 stop + start）

    範例:
        python -m app.main restart dc
        python -m app.main restart dc --attach
    """
    from ..core.launcher import ServerLauncher

    config = _load_config_or_exit(server_name)
    launcher = ServerLauncher(config, get_java_resolver())

    console.print()
    console.print(f"[bold cyan]🔄 重啟伺服器: {config.meta.display_name}[/bold cyan]")
    console.print()

    if launcher.is_running():
        console.print(f"[bold yellow]⏹️  停止中...[/bold yellow]")
        if not launcher.stop():
            console.print()
            console.print(Panel(
                "[red]停止失敗，已中止重啟[/red]\n\n"
                "[dim]伺服器仍維持原狀，未被強制中斷。[/dim]\n"
                f"[dim]檢查狀態: python -m app.main status {server_name}[/dim]",
                title="[bold red]錯誤[/bold red]",
                border_style="red"
            ))
            console.print()
            raise typer.Exit(1)

        # 等遊戲埠與隧道真正釋放再起，否則新進程會綁不到 port。
        # 秒數與公鑰守衛的自動重啟一致（launcher.stop() 回傳只代表進程已結束）。
        console.print(f"[dim]等待 {RESTART_GRACE_SECONDS} 秒讓連接埠與隧道釋放...[/dim]")
        time.sleep(RESTART_GRACE_SECONDS)
    else:
        console.print("[dim]伺服器原本就沒有在運行，直接啟動。[/dim]")

    # 走與 start 完全相同的流程——公鑰守衛、附加服務同步一個都不能少
    _run_start_sequence(server_name, config, launcher, attach, no_auth_check)


@app.command()
def status(server_name: str):
    """查看伺服器運行狀態和 DNS 資訊
    
    範例:
        python -m app.main status dc
    """
    from ..core.launcher import ServerLauncher
    from ..core.dns_manager import DNSManager
    from ..utils.yaml_loader import load_server_config
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    # 取得狀態
    java_resolver = get_java_resolver()
    launcher = ServerLauncher(config, java_resolver)
    server_status = launcher.get_status()
    
    # 使用 Panel 顯示伺服器狀態
    from rich.tree import Tree
    
    # 狀態顏色
    # ⚠️ key 必須是小寫 —— ServerState 的值是 "running" / "stopped" 這類
    # 小寫字串（見 models/instance_status.py），用大寫會每次查表都 miss，
    # 結果狀態永遠不上色、圖示永遠退回 fallback。
    state_colors = {
        "unknown": "white",
        "stopped": "red",
        "starting": "yellow",
        "running": "green",
        "stopping": "yellow",
        "crashed": "red",
        "error": "red"
    }
    state_icons = {
        "unknown": "❔",
        "stopped": "⭕",
        "starting": "🔄",
        "running": "✅",
        "stopping": "🔄",
        "crashed": "💥",
        "error": "❌"
    }
    
    status_color = state_colors.get(server_status.state.value, "white")
    status_icon = state_icons.get(server_status.state.value, "●")
    
    # 創建狀態樹
    tree = Tree(f"[bold cyan]{config.meta.display_name}[/bold cyan] ({server_name})")
    
    # 伺服器狀態分支
    server_branch = tree.add(f"[bold]{status_icon} 伺服器狀態[/bold]")
    server_branch.add(f"狀態: [bold {status_color}]{server_status.state.value}[/bold {status_color}]")
    server_branch.add(f"PID: {server_status.pid if server_status.pid else 'N/A'}")
    server_branch.add(f"運行時間: {server_status.get_uptime_string()}")
    server_branch.add(f"Java: {config.java.profile}")
    
    # 網絡配置分支
    network_branch = tree.add("[bold]🌐 網絡配置[/bold]")
    
    # DNS 狀態
    if config.dns.enabled:
        from ..utils.yaml_loader import load_global_config
        dns_manager = DNSManager(config, load_global_config())
        dns_status = dns_manager.get_status()
        dns_sub = network_branch.add(f"DNS: [green]✓ 啟用[/green]")
        dns_sub.add(f"網域: {dns_status.domain}")
        dns_sub.add(f"當前 IP: {dns_status.current_ip if dns_status.current_ip else '未設定'}")
        dns_sub.add(f"狀態: {dns_status.get_status_text()}")
    else:
        network_branch.add("DNS: [dim]停用[/dim]")
    
    # 隧道狀態
    if hasattr(config, 'tunnel') and config.tunnel.enabled:
        from ..core.tunnel_manager import TunnelManager
        from ..utils.yaml_loader import load_global_config
        tunnel_mgr = TunnelManager(config, load_global_config())
        tunnel_status = tunnel_mgr.get_status()
        
        tunnel_running = tunnel_status.get('running', False)
        tunnel_sub = network_branch.add(f"隧道: {'[green]✓ 運行中[/green]' if tunnel_running else '[yellow]已停止[/yellow]'}")
        tunnel_sub.add(f"類型: {tunnel_status.get('type', 'N/A')}")
        if tunnel_status.get('address'):
            tunnel_sub.add(f"地址: {tunnel_status['address']}")
        if tunnel_status.get('orphaned'):
            tunnel_sub.add("[yellow]⚠️  孤立狀態（建議執行 cleanup）[/yellow]")
    else:
        network_branch.add("隧道: [dim]停用[/dim]")
    
    # RCON 狀態
    if hasattr(config, 'rcon') and config.rcon.enabled:
        network_branch.add(f"RCON: [green]✓ 啟用[/green] (端口: {config.rcon.port})")
    else:
        network_branch.add("RCON: [dim]停用[/dim]")

    # 附加服務（語音聊天等在伺服器進程內另開 port 的功能）
    if config.enabled_services:
        from ..core.service_manager import ServiceManager

        service_mgr = ServiceManager(config)
        server_running = server_status.state.value == "running"
        service_branch = tree.add("[bold]🎧 附加服務[/bold]")

        for info in service_mgr.get_status(check_listening=server_running):
            label = info['display_name'] or info['type']
            sub = service_branch.add(
                f"[cyan]{info['name']}[/cyan] [dim]({label})[/dim]"
            )
            sub.add(f"本機: {info['protocol'].upper()} {info['port']}")

            # listening 為 None 代表無法判斷（權限不足或伺服器沒跑），
            # 不可顯示成「未監聽」——那是完全不同的結論
            if info['listening'] is True:
                sub.add("監聽: [green]✓ 正在監聽[/green]")
            elif info['listening'] is False:
                sub.add("監聽: [red]✗ 沒有在監聽[/red]")
            elif server_running:
                sub.add("監聽: [dim]無法判斷（權限不足）[/dim]")

            if info['tunnel_enabled']:
                if info['player_endpoint']:
                    sub.add(f"玩家連線位址: [bold green]{info['player_endpoint']}[/bold green]")
                else:
                    sub.add("玩家連線位址: [red]隧道已啟用但未設定 tunnel.address[/red]")
            else:
                sub.add("隧道: [dim]停用（玩家需直連本機對外位址）[/dim]")

            for warning in info['warnings']:
                sub.add(f"[yellow]⚠️  {warning}[/yellow]")

    console.print()
    console.print(Panel(tree, title="[bold]伺服器資訊[/bold]", border_style="cyan"))
    console.print()


backup_app = typer.Typer()
app.add_typer(backup_app, name="backup", help="備份管理指令")


def _load_backup_manager(server_name: str):
    """載入指定伺服器的備份管理器與設定"""
    from ..core.launcher import ServerLauncher
    from ..core.backup_manager import BackupManager
    from ..utils.yaml_loader import load_server_config

    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)

    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)

    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)

    java_resolver = get_java_resolver()
    launcher = ServerLauncher(config, java_resolver)
    return config, BackupManager(config, launcher)


@backup_app.command("run")
def backup_run(
    server_name: str,
    force: bool = typer.Option(False, "--force", "-f", help="忽略 enabled / provider 設定強制備份")
):
    """執行一次備份"""
    _, backup_manager = _load_backup_manager(server_name)

    record = backup_manager.create_backup(force=force)

    if record is None:
        raise typer.Exit(1)

    if record.is_success():
        console.print(f"\n[green]✓ 備份完成: {record.backup_file.name}[/green]")
        console.print(f"大小: {record.get_size_mb():.2f} MB")
        console.print(f"耗時: {record.duration_seconds:.1f} 秒")
    else:
        console.print("\n[red]備份失敗[/red]")
        if record.error_message:
            console.print(f"錯誤: {record.error_message}")
        raise typer.Exit(1)


@backup_app.command("list")
def backup_list(server_name: str):
    """列出所有備份"""
    _, backup_manager = _load_backup_manager(server_name)

    backups = backup_manager.list_backups()

    if not backups:
        console.print(f"[yellow]{server_name} 目前沒有任何備份[/yellow]")
        console.print(f"[dim]執行 'backup run {server_name}' 建立第一份備份[/dim]")
    else:
        table = Table(title=f"{server_name} 的備份", show_lines=False)
        table.add_column("#", style="cyan", justify="right")
        table.add_column("檔案", style="white")
        table.add_column("建立時間", style="dim")
        table.add_column("大小", justify="right")
        table.add_column("天數", justify="right")

        total_mb = 0.0
        for index, backup_file in enumerate(backups, start=1):
            info = backup_manager.get_backup_info(backup_file)
            total_mb += info['size_mb']
            table.add_row(
                str(index),
                info['name'],
                info['created_at'].strftime("%Y-%m-%d %H:%M:%S"),
                f"{info['size_mb']:.2f} MB",
                str(info['age_days'])
            )

        console.print()
        console.print(table)
        console.print(f"[dim]共 {len(backups)} 份，合計 {total_mb:.2f} MB[/dim]")

    # 最近的備份紀錄（含失敗紀錄）
    history = backup_manager.read_history()[:5]
    if history:
        console.print("\n[bold]最近的備份紀錄[/bold]")
        for entry in history:
            status = entry.get('status')
            colour = "green" if status == "success" else "red"
            line = f"  [{colour}]{status}[/{colour}]  {entry.get('created_at')}  ({entry.get('trigger')})"
            if entry.get('error'):
                line += f"  [red]{entry['error']}[/red]"
            console.print(line)


@backup_app.command("restore")
def backup_restore(
    server_name: str,
    backup: Optional[str] = typer.Argument(None, help="備份編號或檔名（省略則使用最新一份）"),
    yes: bool = typer.Option(False, "--yes", "-y", help="略過確認提示"),
    no_safety_backup: bool = typer.Option(False, "--no-safety-backup", help="還原前不建立安全備份")
):
    """還原備份（伺服器必須先停止）"""
    from rich.prompt import Confirm
    from ..core.backup_scheduler import BackupScheduler

    config, backup_manager = _load_backup_manager(server_name)

    # 排程守護程序若在背景執行，可能在還原途中觸發備份，兩邊會互相踩到檔案
    scheduler = BackupScheduler(config)
    if scheduler.is_running():
        console.print("[red]錯誤: 備份排程守護程序正在執行，可能在還原途中觸發備份[/red]")
        console.print(f"[dim]請先執行 'backup schedule-stop {server_name}' 再還原[/dim]")
        raise typer.Exit(1)

    backup_file = backup_manager.resolve_backup(backup)
    if not backup_file:
        if backup:
            console.print(f"[red]錯誤: 找不到備份 '{backup}'[/red]")
        else:
            console.print(f"[red]錯誤: {server_name} 沒有任何備份[/red]")
        console.print(f"[dim]執行 'backup list {server_name}' 查看可用備份[/dim]")
        raise typer.Exit(1)

    info = backup_manager.get_backup_info(backup_file)
    console.print("\n[bold yellow]即將還原備份[/bold yellow]")
    console.print(f"  備份檔: {info['name']}")
    console.print(f"  建立於: {info['created_at']:%Y-%m-%d %H:%M:%S}（{info['age_days']} 天前）")
    console.print(f"  大小:   {info['size_mb']:.2f} MB")
    console.print(f"  目標:   {backup_manager.paths.get_server_root()}")
    console.print("\n[red]備份中包含的檔案將覆蓋伺服器目錄中的現有內容。[/red]")
    if not no_safety_backup:
        console.print("[dim]還原前會自動建立一份安全備份。[/dim]")

    if not yes:
        console.print()
        if not Confirm.ask("確定要還原嗎？", default=False):
            console.print("[yellow]已取消[/yellow]")
            raise typer.Exit(0)

    console.print()
    if backup_manager.restore_backup(backup_file, safety_backup=not no_safety_backup):
        console.print(f"\n[green]✓ 已還原 {info['name']}[/green]")
    else:
        console.print("\n[red]還原失敗[/red]")
        raise typer.Exit(1)


@backup_app.command("cleanup")
def backup_cleanup(server_name: str):
    """依保留策略清理舊備份"""
    config, backup_manager = _load_backup_manager(server_name)

    retention = config.backup.retention
    console.print(
        f"保留策略: 最新 {retention.keep_last} 份 / {retention.keep_days} 天內"
    )

    deleted = backup_manager.cleanup_old_backups()
    if deleted:
        console.print(f"[green]✓ 已刪除 {deleted} 份舊備份[/green]")
    else:
        console.print("[dim]沒有需要清理的備份[/dim]")


@backup_app.command("status")
def backup_status(server_name: str):
    """查看備份設定與排程狀態"""
    from ..core.backup_scheduler import BackupScheduler

    config, backup_manager = _load_backup_manager(server_name)
    scheduler = BackupScheduler(config)
    status = scheduler.get_status()

    console.print()
    console.print(f"[bold cyan]{server_name} 備份狀態[/bold cyan]\n")

    console.print("[bold]設定[/bold]")
    console.print(f"  啟用:     {'[green]是[/green]' if config.backup.enabled else '[dim]否[/dim]'}")
    console.print(f"  模式:     {config.backup.mode}")
    console.print(f"  提供者:   {config.backup.provider}")
    console.print(f"  排程:     {config.backup.schedule or '[dim](未設定)[/dim]'}")
    console.print(f"  壓縮:     {config.backup.compression}")
    console.print(
        f"  保留:     最新 {config.backup.retention.keep_last} 份 / "
        f"{config.backup.retention.keep_days} 天內"
    )

    skip_reason = backup_manager.get_skip_reason()
    if skip_reason:
        console.print(f"\n[yellow]⚠️  目前不會執行備份: {skip_reason}[/yellow]")

    console.print("\n[bold]排程[/bold]")
    mode_is_scheduled = str(config.backup.mode).lower() == "scheduled"

    if status['error']:
        console.print(f"  [red]設定錯誤: {status['error']}[/red]")
    elif not status['description']:
        console.print("  [dim]未設定排程（backup.mode 需為 scheduled 且填寫 schedule）[/dim]")
    elif not mode_is_scheduled:
        console.print(f"  規則:     {status['description']}")
        console.print(
            f"  [yellow]⚠️  schedule 已設定，但 backup.mode 是 '{config.backup.mode}'，"
            "排程不會啟動[/yellow]"
        )
        console.print("  [dim]將 backup.mode 改為 scheduled 才會生效[/dim]")
    else:
        console.print(f"  規則:     {status['description']}")
        if status['running']:
            console.print(f"  守護程序: [green]✓ 執行中[/green] (PID: {status['pid']})")
        else:
            console.print("  守護程序: [yellow]✗ 未執行[/yellow]")
        console.print(f"  下次備份: {status['next_run'] or '[dim]未知[/dim]'}")
        console.print(f"  上次執行: {status['last_run'] or '[dim]尚未執行[/dim]'}")
        if status['last_status']:
            colour = {"success": "green", "skipped": "yellow"}.get(status['last_status'], "red")
            line = f"  上次結果: [{colour}]{status['last_status']}[/{colour}]"
            if status['last_status'] == "skipped" and status.get('last_skip_reason'):
                line += f" [dim]({status['last_skip_reason']})[/dim]"
            console.print(line)
        console.print(f"  守護日誌: [dim]{status['log_file']}[/dim]")

    console.print("\n[bold]玩家活動[/bold]")
    if not status['skip_if_no_players']:
        console.print("  [dim]未啟用無人跳過（skip_if_no_players: false），排程一律備份[/dim]")
    else:
        report = scheduler.get_activity_report(backup_manager)

        online = report['online']
        if online is None:
            console.print("  目前在線: [dim]無法查詢（伺服器未執行或 RCON 不可用）[/dim]")
        else:
            console.print(f"  目前在線: {online} 人")

        last_activity = report['last_activity']
        console.print(
            f"  最後活動: {last_activity:%Y-%m-%d %H:%M:%S}" if last_activity
            else "  最後活動: [dim]找不到玩家存檔[/dim]"
        )
        reference = report['reference']
        console.print(
            f"  比較基準: {reference:%Y-%m-%d %H:%M:%S}（最新備份）" if reference
            else "  比較基準: [dim]尚無備份[/dim]"
        )

        should_run, reason = scheduler.should_run_now(backup_manager, report=report)
        if should_run:
            console.print(f"  下次排程: [green]會備份[/green] [dim]({reason})[/dim]")
        else:
            console.print(f"  下次排程: [yellow]會跳過[/yellow] [dim]({reason})[/dim]")

    backups = backup_manager.list_backups()
    console.print(f"\n[bold]備份檔[/bold]")
    if backups:
        newest = backup_manager.get_backup_info(backups[0])
        total_mb = sum(b.stat().st_size for b in backups) / (1024 * 1024)
        console.print(f"  數量:     {len(backups)} 份（合計 {total_mb:.2f} MB）")
        console.print(f"  最新:     {newest['name']} — {newest['created_at']:%Y-%m-%d %H:%M:%S}")
    else:
        console.print("  [yellow]尚無備份[/yellow]")
    console.print()


@backup_app.command("schedule-start")
def backup_schedule_start(server_name: str):
    """啟動備份排程守護程序"""
    from ..core.backup_scheduler import BackupScheduler

    config, _ = _load_backup_manager(server_name)
    scheduler = BackupScheduler(config)

    if str(config.backup.mode).lower() != "scheduled":
        console.print("[red]錯誤: backup.mode 不是 'scheduled'[/red]")
        console.print("[dim]請在 server.yml 中設定 backup.mode: scheduled 與 backup.schedule[/dim]")
        raise typer.Exit(1)

    if not config.backup.schedule:
        console.print("[red]錯誤: 未設定 backup.schedule[/red]")
        console.print("[dim]例如 schedule: \"6h\"、\"daily@04:00\" 或 \"0 4 * * *\"[/dim]")
        raise typer.Exit(1)

    if not scheduler.start():
        raise typer.Exit(1)


@backup_app.command("schedule-stop")
def backup_schedule_stop(server_name: str):
    """停止備份排程守護程序"""
    from ..core.backup_scheduler import BackupScheduler

    config, _ = _load_backup_manager(server_name)
    scheduler = BackupScheduler(config)

    if not scheduler.is_running():
        console.print("[yellow]備份排程並未執行[/yellow]")
        return

    if not scheduler.stop():
        raise typer.Exit(1)


@backup_app.command("daemon", hidden=True)
def backup_daemon(server_name: str):
    """（內部使用）在前景執行備份排程迴圈"""
    from ..core.backup_scheduler import BackupScheduler

    config, _ = _load_backup_manager(server_name)
    scheduler = BackupScheduler(config)
    raise typer.Exit(scheduler.run_forever())


@app.command()
def check():
    """系統診斷 - 檢查框架運行環境和配置
    
    檢查項目：
      • Python 版本和依賴套件
      • 目錄結構
      • 配置文件格式
      • Java 安裝和配置
      • 伺服器實例
      • PlayIt 隧道配置
      • 文件權限
    
    範例:
        python -m app.main check
    """
    from .system_check import run_diagnostics
    run_diagnostics()


@app.command()
def cleanup(server_name: str):
    """
    清理孤立的 PID 文件
    
    當伺服器或通道進程被強制終止（如使用 taskkill 或系統崩潰）時，
    PID 文件可能會殘留，導致框架誤認為進程仍在運行。
    此命令會清理這些孤立的 PID 文件，讓系統恢復正常狀態。
    
    使用場景:
        - 伺服器顯示 "運行中" 但實際沒有進程
        - 無法正常啟動伺服器（提示已在運行）
        - 強制終止進程後需要重置狀態
    
    範例:
        python -m app.main cleanup myserver
    """
    from ..utils.yaml_loader import load_server_config
    from rich.panel import Panel
    from pathlib import Path
    import psutil
    import json
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    runtime_path = instance_path / "runtime"
    server_pid_file = runtime_path / "server.pid"
    tunnel_pid_file = runtime_path / "playit.pid"
    
    cleaned = []
    orphaned = []
    running = []
    
    # 檢查伺服器 PID
    if server_pid_file.exists():
        try:
            with open(server_pid_file, 'r') as f:
                data = json.load(f)
                pid = data.get("pid")
                if pid:
                    try:
                        process = psutil.Process(pid)
                        if process.is_running():
                            running.append(("伺服器", pid))
                        else:
                            orphaned.append(("伺服器", pid, server_pid_file))
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        orphaned.append(("伺服器", pid, server_pid_file))
        except Exception as e:
            console.print(f"[yellow]警告: 無法讀取伺服器 PID 文件 - {e}[/yellow]")
    
    # 檢查通道 PID
    if tunnel_pid_file.exists():
        try:
            with open(tunnel_pid_file, 'r') as f:
                data = json.load(f)
                pid = data.get("pid")
                if pid:
                    try:
                        process = psutil.Process(pid)
                        if process.is_running():
                            running.append(("通道", pid))
                        else:
                            orphaned.append(("通道", pid, tunnel_pid_file))
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        orphaned.append(("通道", pid, tunnel_pid_file))
        except Exception as e:
            console.print(f"[yellow]警告: 無法讀取通道 PID 文件 - {e}[/yellow]")
    
    # 清理孤立的 PID 文件
    if orphaned:
        console.print(f"\n[yellow]發現 {len(orphaned)} 個孤立的 PID 文件:[/yellow]\n")
        for name, pid, pid_file in orphaned:
            console.print(f"  • {name} (PID: {pid}) - 進程不存在")
            try:
                pid_file.unlink()
                cleaned.append(name)
                console.print(f"    [green]✓ 已清理: {pid_file.name}[/green]")
            except Exception as e:
                console.print(f"    [red]✗ 清理失敗: {e}[/red]")
    
    # 顯示正在運行的進程
    if running:
        console.print(f"\n[blue]正在運行的進程:[/blue]\n")
        for name, pid in running:
            console.print(f"  • {name} (PID: {pid}) - 進程正常運行")
    
    # 總結
    if cleaned:
        console.print(Panel(
            f"[green]✓ 清理完成[/green]\n\n"
            f"已清理 {len(cleaned)} 個孤立的 PID 文件\n"
            f"現在可以正常啟動伺服器了",
            title=f"🧹 清理成功",
            border_style="green"
        ))
    elif orphaned:
        console.print(Panel(
            f"[red]✗ 部分清理失敗[/red]\n\n"
            f"請檢查檔案權限或手動刪除 PID 文件",
            title="⚠️  清理失敗",
            border_style="red"
        ))
    elif running:
        console.print(Panel(
            f"[blue]進程正在運行[/blue]\n\n"
            f"所有進程都正常運行中，無需清理\n"
            f"如需停止伺服器，請使用: stop {server_name}",
            title="ℹ️  無需清理",
            border_style="blue"
        ))
    else:
        console.print(Panel(
            f"[green]✓ 狀態正常[/green]\n\n"
            f"沒有發現孤立的 PID 文件",
            title="✓ 檢查完成",
            border_style="green"
        ))


@app.command()
def diagnose(server_name: str):
    """網路診斷工具 - 排查連接問題"""
    from ..utils.yaml_loader import load_server_config
    from .network_diag import diagnose_network
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    # 執行診斷
    domain = config.dns.domain if config.dns.enabled else "未設定"
    port = config.dns.server_port if config.dns.enabled else 25565
    
    if domain == "未設定":
        console.print("[yellow]⚠️  DNS 功能未啟用，將只測試端口狀態[/yellow]\n")
        domain = "localhost"
    
    diagnose_network(domain, port)


# DNS 相關指令
dns_app = typer.Typer()
app.add_typer(dns_app, name="dns", help="DNS 管理指令")


@dns_app.command("update")
def dns_update(server_name: str, force: bool = False):
    """更新 DNS 記錄"""
    from ..core.dns_manager import DNSManager
    from ..utils.yaml_loader import load_server_config, load_global_config
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    global_config = load_global_config()
    dns_manager = DNSManager(config, global_config)
    
    if not dns_manager.is_enabled():
        console.print("[yellow]DNS 功能未啟用[/yellow]")
        return
    
    console.print(f"更新 DNS: {config.dns.domain}")
    if dns_manager.update_dns(force=force):
        status = dns_manager.get_status()
        console.print(f"[green]✓ DNS 已更新[/green]")
        console.print(f"網域: {status.domain}")
        console.print(f"IP: {status.current_ip}")
    else:
        console.print("[red]DNS 更新失敗[/red]")
        raise typer.Exit(1)


@dns_app.command("status")
def dns_status_cmd(server_name: str):
    """查看 DNS 狀態"""
    from ..core.dns_manager import DNSManager
    from ..utils.yaml_loader import load_server_config, load_global_config
    from ..utils.time_utils import format_timestamp, get_time_ago_string
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    global_config = load_global_config()
    dns_manager = DNSManager(config, global_config)
    status = dns_manager.get_status()
    
    console.print(f"\n[bold]DNS 狀態: {server_name}[/bold]\n")
    console.print(f"啟用: {'是' if status.enabled else '否'}")
    console.print(f"網域: {status.domain}")
    console.print(f"當前 IP: {status.current_ip if status.current_ip else '未設定'}")
    console.print(f"最後更新: {get_time_ago_string(status.last_update)}")
    console.print(f"更新次數: {status.update_count}")
    console.print(f"錯誤次數: {status.error_count}")
    
    if status.last_error:
        console.print(f"[red]最後錯誤: {status.last_error}[/red]")


@dns_app.command("test")
def dns_test(server_name: str):
    """測試 DNS 連線和配置"""
    from ..core.dns_manager import DNSManager
    from ..utils.yaml_loader import load_server_config, load_global_config
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    global_config = load_global_config()
    dns_manager = DNSManager(config, global_config)
    
    console.print(f"\n[bold]DNS 連線測試: {server_name}[/bold]\n")
    
    result = dns_manager.test_connection()
    
    console.print(f"狀態: {'✓ 啟用' if result['enabled'] else '✗ 停用'}")
    console.print(f"模式: {result['mode']}")
    console.print(f"網域: {result['domain']}")
    console.print(f"當前 IP: {result['current_ip'] or '無法檢測'}")
    
    if result['mode'].lower() == 'cloudflare':
        api_token = config.dns.config.get('api_token', '')
        zone_id = config.dns.config.get('zone_id', '')
        console.print(f"\nCloudflare 配置:")
        console.print(f"  API Token: {'✓ 已設定 (' + api_token[:8] + '...' + api_token[-4:] + ')' if api_token else '✗ 未設定'}")
        console.print(f"  Zone ID: {'✓ 已設定 (' + zone_id[:8] + '...)' if zone_id else '✗ 未設定'}")
        console.print(f"  API 連線: {'✓ 成功' if result['api_test'] else '✗ 失敗'}")
        console.print(f"  SRV 記錄: {'✓ 啟用' if config.dns.srv_record.enabled else '✗ 停用'}")
    
    if result['errors']:
        console.print(f"\n[yellow]⚠️  發現問題:[/yellow]")
        for error in result['errors']:
            console.print(f"  • {error}")
    
    if result['success']:
        console.print(f"\n[green]✓ DNS 配置正確[/green]")
        console.print("提示: 使用 'dns update' 指令更新 DNS 記錄")
    else:
        console.print(f"\n[red]✗ DNS 配置有誤，請修正上方問題[/red]")
        raise typer.Exit(1)


@dns_app.command("diagnose")
def dns_diagnose_cmd(server_name: str):
    """診斷 DNS 連接問題（針對部分玩家無法連接的情況）"""
    from ..utils.yaml_loader import load_server_config
    from .dns_commands import diagnose_dns_issue
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    domain = config.dns.domain
    if not domain:
        console.print("[yellow]未設定網域名稱[/yellow]")
        raise typer.Exit(1)
    
    diagnose_dns_issue(server_name, domain)


# Java 相關指令
java_app = typer.Typer()
app.add_typer(java_app, name="java", help="Java 管理指令")


@java_app.command("list")
def java_list():
    """列出所有 Java Profiles"""
    java_resolver = get_java_resolver()
    profiles = java_resolver.list_profiles()
    
    if not profiles:
        console.print("[yellow]未找到任何 Java Profile[/yellow]")
        return
    
    console.print(f"\n[green]Java Profiles:[/green]\n")
    
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("名稱", style="cyan")
    table.add_column("版本")
    table.add_column("路徑")
    table.add_column("狀態", style="green")
    
    results = java_resolver.validate_all()
    
    for name in profiles:
        profile = java_resolver.get_profile(name)
        is_valid, error = results.get(name, (False, "未知"))
        status = "✓" if is_valid else "✗"
        
        table.add_row(
            name,
            profile.version,
            str(profile.path),
            status
        )
    
    console.print(table)


@java_app.command("validate")
def java_validate():
    """驗證所有 Java Profiles"""
    java_resolver = get_java_resolver()
    results = java_resolver.validate_all()
    
    console.print("\n[bold]驗證結果:[/bold]\n")
    
    valid_count = 0
    for name, (is_valid, error) in results.items():
        if is_valid:
            console.print(f"[green]✓ {name}[/green]")
            valid_count += 1
        else:
            console.print(f"[red]✗ {name}: {error}[/red]")
    
    console.print(f"\n有效: {valid_count} / {len(results)}")


# Tunnel 相關指令
# 附加服務相關指令
service_app = typer.Typer()
app.add_typer(service_app, name="service", help="附加服務管理指令（語音聊天等）")


def _load_service_manager(server_name: str):
    """載入指定伺服器的附加服務管理器與設定"""
    from ..core.service_manager import ServiceManager
    from ..utils.yaml_loader import load_server_config

    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)

    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)

    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)

    return ServiceManager(config), config


@service_app.command("list")
def service_list(server_name: str):
    """列出附加服務

    範例:
        python -m app.main service list dc
    """
    service_mgr, config = _load_service_manager(server_name)

    if not config.services:
        console.print()
        console.print(f"[dim]{server_name} 沒有設定任何附加服務[/dim]")
        console.print("[dim]在 server.yml 的 services 區塊新增即可[/dim]")
        console.print()
        return

    table = Table(title=f"附加服務: {server_name}")
    table.add_column("名稱", style="cyan")
    table.add_column("類型")
    table.add_column("狀態")
    table.add_column("本機端口")
    table.add_column("玩家連線位址")

    for svc in config.services:
        protocol = (svc.protocol or "").upper()

        if not svc.enabled:
            table.add_row(
                svc.name,
                svc.type,
                "[dim]停用[/dim]",
                f"{protocol} {svc.port}",
                "[dim]—[/dim]"
            )
            continue

        endpoint = service_mgr.get_player_endpoint(svc)
        if svc.tunnel.enabled:
            endpoint_text = endpoint or "[red]未設定 tunnel.address[/red]"
        else:
            endpoint_text = "[dim]直連（未走隧道）[/dim]"

        table.add_row(
            svc.name,
            svc.type,
            "[green]啟用[/green]",
            f"{protocol} {svc.port}",
            endpoint_text
        )

    console.print()
    console.print(table)
    console.print()


@service_app.command("check")
def service_check(server_name: str):
    """檢查附加服務：設定一致性、端口監聽、隧道位址解析

    範例:
        python -m app.main service check dc
    """
    import socket

    service_mgr, config = _load_service_manager(server_name)

    if not config.enabled_services:
        console.print()
        console.print(f"[dim]{server_name} 沒有啟用中的附加服務[/dim]")
        console.print()
        return

    # 先跑 server.yml 自身的結構驗證（port 互撞、缺欄位這類問題）
    valid, errors = config.validate()
    config_errors = [e for e in errors if '附加服務' in e]

    console.print()
    console.print(f"[bold]附加服務檢查: {server_name}[/bold]")
    console.print()

    issues = 0

    if config_errors:
        console.print("[bold red]設定錯誤:[/bold red]")
        for error in config_errors:
            console.print(f"  [red]✗ {error}[/red]")
            issues += 1
        console.print()

    for info in service_mgr.get_status(check_listening=True):
        console.print(
            f"[bold cyan]{info['name']}[/bold cyan] [dim]({info['display_name']})[/dim]"
        )
        console.print(f"  本機: {info['protocol'].upper()} {info['port']}")

        if not info['known_type']:
            console.print(
                f"  [dim]類型 '{info['type']}' 不是內建已知類型，"
                f"略過設定檔比對與同步[/dim]"
            )

        # 端口監聽。listening 為 None 代表無法判斷，不可說成「沒監聽」
        if info['listening'] is True:
            console.print("  [green]✓ 端口正在監聽[/green]")
        elif info['listening'] is False:
            console.print(
                "  [yellow]○ 端口沒有在監聽[/yellow]"
                " [dim](伺服器未啟動時屬正常)[/dim]"
            )
        else:
            console.print("  [dim]端口監聽狀態無法判斷（權限不足）[/dim]")

        # 隧道位址解析
        if info['tunnel_enabled']:
            endpoint = info['tunnel_endpoint']
            if not endpoint:
                console.print("  [red]✗ 隧道已啟用但未設定 tunnel.address[/red]")
                issues += 1
            else:
                host = endpoint.split(':')[0]
                try:
                    addresses = sorted(
                        set(item[4][0] for item in socket.getaddrinfo(host, None))
                    )
                    console.print(
                        f"  [green]✓ 隧道位址可解析[/green] {host} → {', '.join(addresses)}"
                    )
                except socket.gaierror as e:
                    console.print(f"  [red]✗ 隧道位址無法解析: {host} ({e})[/red]")
                    issues += 1
                console.print(f"  玩家連線位址: [bold green]{endpoint}[/bold green]")

        # 設定檔一致性
        if info['warnings']:
            for warning in info['warnings']:
                console.print(f"  [yellow]⚠️  {warning}[/yellow]")
                issues += 1
        elif info['known_type']:
            console.print("  [green]✓ 設定檔與 server.yml 一致[/green]")

        console.print()

    if issues == 0:
        console.print("[bold green]✓ 全部檢查通過[/bold green]")
        console.print()
    else:
        console.print(f"[bold yellow]發現 {issues} 個問題[/bold yellow]")
        console.print(
            f"[dim]設定不一致可執行: python -m app.main service sync {server_name}[/dim]"
        )
        console.print()


@service_app.command("sync")
def service_sync(
    server_name: str,
    dry_run: bool = typer.Option(
        False, "--dry-run", "-n", help="只顯示會變更什麼，不實際寫入"
    )
):
    """把 server.yml 的設定同步到 mod 的設定檔

    mod 只在啟動時讀設定檔，所以對運行中的伺服器同步不會立即生效，
    需要重啟才會套用。

    範例:
        python -m app.main service sync dc --dry-run
        python -m app.main service sync dc
    """
    service_mgr, config = _load_service_manager(server_name)

    if not config.enabled_services:
        console.print()
        console.print(f"[dim]{server_name} 沒有啟用中的附加服務[/dim]")
        console.print()
        return

    results = service_mgr.sync_all(dry_run=dry_run)

    console.print()
    if not results:
        console.print(
            "[dim]沒有可同步的服務（未知類型或已關閉 sync_config）[/dim]"
        )
        console.print()
        return

    changed_total = 0
    for outcome in results:
        if outcome['error']:
            console.print(f"[red]✗ {outcome['name']}: {outcome['error']}[/red]")
            continue

        if not outcome['changed']:
            console.print(f"[green]✓ {outcome['name']}: 已是最新，無需變更[/green]")
            continue

        changed_total += len(outcome['changed'])
        verb = "將變更" if dry_run else "已變更"
        console.print(f"[cyan]{outcome['name']} {verb}:[/cyan]")
        console.print(f"  [dim]{outcome['config_file']}[/dim]")
        for key, before, after in outcome['changed']:
            console.print(f"  [dim]{key}:[/dim] {before} → [green]{after}[/green]")

    console.print()
    if changed_total and dry_run:
        console.print("[dim]這是 dry-run，未實際寫入。移除 --dry-run 才會套用[/dim]")
        console.print()
    elif changed_total:
        console.print("[dim]原始設定檔已備份為 <檔名>.mcsf.bak[/dim]")
        console.print("[yellow]⚠️  需要重啟伺服器才會生效[/yellow]")
        console.print()


tunnel_app = typer.Typer()
app.add_typer(tunnel_app, name="tunnel", help="隧道管理指令")


@tunnel_app.command("status")
def tunnel_status(server_name: str):
    """查看隧道狀態"""
    from ..core.tunnel_manager import TunnelManager
    from ..utils.yaml_loader import load_server_config, load_global_config
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    global_config = load_global_config()
    tunnel_mgr = TunnelManager(config, global_config)
    status = tunnel_mgr.get_status()
    
    console.print(f"\n[bold]隧道狀態: {server_name}[/bold]\n")
    console.print(f"啟用: {'是' if status['enabled'] else '否'}")
    
    if status['enabled']:
        console.print(f"類型: {status['type']}")
        console.print(f"隧道狀態: {'運行中' if status['running'] else '已停止'}")
        console.print(f"伺服器狀態: {'運行中' if status['server_running'] else '已停止'}")
        
        if status['running'] and status['pid']:
            console.print(f"PID: {status['pid']}")
        if status['address']:
            console.print(f"隧道地址: {status['address']}")
        
        # 檢查孤立狀態
        if status['orphaned']:
            console.print("\n[yellow]⚠️  警告: 隧道處於孤立狀態[/yellow]")
            console.print("[yellow]伺服器已停止但隧道仍在運行，建議執行清理:[/yellow]")
            console.print("[dim]python -m app.main tunnel cleanup " + server_name + "[/dim]")


@tunnel_app.command("start")
def tunnel_start(server_name: str):
    """手動啟動隧道"""
    from ..core.tunnel_manager import TunnelManager
    from ..utils.yaml_loader import load_server_config, load_global_config
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    global_config = load_global_config()
    tunnel_mgr = TunnelManager(config, global_config)
    
    # 啟動前先檢查並清理孤立的隧道
    if tunnel_mgr.check_and_cleanup(verbose=True):
        console.print("")
    
    if not tunnel_mgr.is_enabled():
        console.print("[yellow]隧道功能未啟用[/yellow]")
        console.print("請在 server.yml 中設定 tunnel.enabled: true")
        raise typer.Exit(1)
    
    console.print(f"啟動隧道: {server_name}")
    if tunnel_mgr.start():
        console.print("[green]✓ 隧道已啟動[/green]")
        status = tunnel_mgr.get_status()
        if status['address']:
            console.print(f"隧道地址: {status['address']}")
    else:
        console.print("[red]隧道啟動失敗[/red]")
        raise typer.Exit(1)


@tunnel_app.command("stop")
def tunnel_stop(server_name: str):
    """手動停止隧道"""
    from ..core.tunnel_manager import TunnelManager
    from ..utils.yaml_loader import load_server_config, load_global_config
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    global_config = load_global_config()
    tunnel_mgr = TunnelManager(config, global_config)
    
    console.print(f"停止隧道: {server_name}")
    if tunnel_mgr.stop():
        console.print("[green]✓ 隧道已停止[/green]")
    else:
        console.print("[yellow]隧道未運行或停止失敗[/yellow]")


@tunnel_app.command("cleanup")
def tunnel_cleanup(server_name: str):
    """清理孤立的隧道（伺服器已停止但隧道仍在運行）"""
    from ..core.tunnel_manager import TunnelManager
    from ..utils.yaml_loader import load_server_config, load_global_config
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    global_config = load_global_config()
    tunnel_mgr = TunnelManager(config, global_config)
    
    console.print(f"檢查隧道狀態: {server_name}")
    
    if tunnel_mgr.check_and_cleanup(verbose=True):
        console.print("[green]✓ 清理完成[/green]")
    else:
        console.print("[dim]無需清理（隧道未運行或伺服器仍在運行）[/dim]")


@tunnel_app.command("diagnose")
def tunnel_diagnose(server_name: str):
    """診斷隧道連接問題"""
    from ..core.tunnel_manager import TunnelManager
    from ..utils.yaml_loader import load_server_config, load_global_config
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    global_config = load_global_config()
    tunnel_mgr = TunnelManager(config, global_config)
    status = tunnel_mgr.get_status()
    
    console.print(f"\n[bold cyan]隧道連接診斷: {server_name}[/bold cyan]\n")
    console.print("="*60)
    
    # 檢查基本狀態
    console.print("\n[bold]1. 基本狀態檢查[/bold]")
    console.print(f"隧道啟用: {'✓' if status['enabled'] else '✗'}")
    console.print(f"隧道運行: {'✓' if status['running'] else '✗'}")
    console.print(f"伺服器運行: {'✓' if status['server_running'] else '✗'}")
    
    if status['orphaned']:
        console.print("[yellow]⚠️  警告: 隧道處於孤立狀態（伺服器已停止）[/yellow]")
    
    # 連接重置問題診斷
    console.print("\n[bold]2. Connection Reset 問題診斷[/bold]")
    console.print("\n如果玩家遇到 'Internal Exception: Connection Reset' 錯誤，")
    console.print("可能的原因和解決方案：\n")
    
    console.print("[cyan]原因 1: 伺服器實際已關閉但隧道仍在運行[/cyan]")
    if status['orphaned']:
        console.print("  [yellow]✗ 檢測到此問題！[/yellow]")
        console.print(f"  解決方案: 執行 'python -m app.main tunnel cleanup {server_name}'")
    else:
        console.print("  [green]✓ 無此問題[/green]")
    
    console.print("\n[cyan]原因 2: 網絡不穩定或 ISP 限制[/cyan]")
    console.print("  • 某些 ISP 可能會限制或重置長時間的 TCP 連接")
    console.print("  • 移動網絡（4G/5G）可能不穩定")
    console.print("  解決方案:")
    console.print("    - 玩家可以嘗試使用 VPN")
    console.print("    - 玩家可以嘗試切換網絡（如從移動網絡切換到 Wi-Fi）")
    console.print("    - 檢查防火牆或路由器設置")
    
    console.print("\n[cyan]原因 3: PlayIt 隧道節點問題[/cyan]")
    console.print("  • PlayIt 的某些節點可能與特定地區的玩家連接不佳")
    console.print("  解決方案:")
    console.print("    - 重新啟動隧道可能會分配到不同的節點")
    console.print("    - 考慮升級到 PlayIt 付費版以獲得更穩定的節點")
    
    console.print("\n[cyan]原因 4: Minecraft 版本或 Mod 不匹配[/cyan]")
    console.print("  • 玩家的遊戲版本與伺服器不一致")
    console.print("  • 玩家缺少必要的 Mod")
    console.print("  解決方案:")
    console.print(f"    - 確認伺服器版本: {config.meta.display_name}")
    console.print("    - 確保玩家安裝了相同版本的 Forge 和所有 Mod")
    
    console.print("\n[cyan]原因 5: server.properties 配置問題[/cyan]")
    console.print("  • max-players 已滿")
    console.print("  • 玩家被 ban")
    console.print("  • online-mode 設置問題")
    console.print("  解決方案: 檢查 server.properties 和白名單設置")
    
    console.print("\n[bold]3. 建議的檢查步驟[/bold]\n")
    console.print("1. 確認伺服器正在運行")
    console.print("2. 檢查伺服器日誌是否有錯誤訊息")
    console.print("3. 請能連接的玩家和不能連接的玩家比較:")
    console.print("   - 使用的網絡環境（家庭寬帶 vs 移動網絡）")
    console.print("   - 所在地區")
    console.print("   - 遊戲版本和 Mod 清單")
    console.print("4. 如果問題持續，可以嘗試重啟隧道:")
    console.print(f"   python -m app.main tunnel stop {server_name}")
    console.print(f"   python -m app.main tunnel start {server_name}")
    
    console.print("\n" + "="*60)


@app.command("console")
def server_console(server_name: str):
    """連接到伺服器 RCON 控制台（互動模式）"""
    from ..core.rcon_manager import RCONManager, RCONError, get_rcon_config_from_properties
    from ..utils.yaml_loader import load_server_config
    from ..core.path_resolver import PathResolver
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    # 檢查 RCON 是否啟用
    if not config.rcon.enabled:
        console.print("[yellow]RCON 功能未啟用[/yellow]")
        console.print("請在 server.yml 中設定 rcon.enabled: true")
        raise typer.Exit(1)
    
    # 從 server.properties 讀取實際配置
    path_resolver = PathResolver(config)
    properties_file = path_resolver.get_server_root() / "server.properties"
    
    if not properties_file.exists():
        console.print("[red]server.properties 不存在，請先啟動伺服器一次[/red]")
        raise typer.Exit(1)
    
    rcon_config = get_rcon_config_from_properties(properties_file)
    if not rcon_config or not rcon_config['enabled']:
        console.print("[red]RCON 在 server.properties 中未啟用[/red]")
        console.print("請執行一次 'start' 命令以自動配置 RCON")
        raise typer.Exit(1)
    
    # 使用實際配置
    password = config.rcon.password or rcon_config['password']
    if not password:
        console.print("[red]RCON 密碼未設定[/red]")
        raise typer.Exit(1)
    
    console.print(f"\n[bold cyan]連接到 {server_name} RCON 控制台...[/bold cyan]")
    console.print(f"主機: {config.rcon.host}:{rcon_config['port']}\n")
    
    try:
        rcon = RCONManager(
            host=config.rcon.host,
            port=rcon_config['port'],
            password=password
        )
        
        rcon.connect()
        console.print("[green]✓ 已連接[/green]")
        console.print("\n輸入指令（不需要前綴 /），輸入 'exit' 或 'quit' 離開\n")
        
        while True:
            try:
                # 讀取用戶輸入
                command = input("> ").strip()
                
                if not command:
                    continue
                
                if command.lower() in ['exit', 'quit']:
                    break
                
                # 發送命令
                response = rcon.send_command(command)
                if response:
                    console.print(f"[dim]{response}[/dim]")
                
            except KeyboardInterrupt:
                console.print("\n")
                break
            except EOFError:
                break
        
        rcon.disconnect()
        console.print("[yellow]已斷開連接[/yellow]")
        
    except RCONError as e:
        console.print(f"[red]RCON 錯誤: {e}[/red]")
        console.print("\n可能的原因:")
        console.print("  1. 伺服器未運行")
        console.print("  2. RCON 密碼錯誤")
        console.print("  3. RCON 端口被占用")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[red]未預期的錯誤: {e}[/red]")
        raise typer.Exit(1)


@app.command("send")
def server_send(
    server_name: str,
    command: str = typer.Argument(..., help="要執行的指令（不需要前綴 /）")
):
    """發送單個指令到伺服器（RCON；console_bridge 模式則寫入主控台）

    範例:
        python -m app.main send dc "list"
        python -m app.main send hytale "/who"
    """
    from ..core.rcon_manager import RCONManager, RCONError, get_rcon_config_from_properties
    from ..utils.yaml_loader import load_server_config
    from ..core.path_resolver import PathResolver
    
    scanner = get_scanner()
    instance_path = scanner.find_instance(server_name)
    
    if not instance_path:
        console.print(f"[red]錯誤: 找不到伺服器 '{server_name}'[/red]")
        raise typer.Exit(1)
    
    config = load_server_config(instance_path)
    if not config:
        console.print("[red]無法載入伺服器設定[/red]")
        raise typer.Exit(1)
    
    # 主控台橋接模式：沒有 RCON 回應可讀，結果要看日誌
    if config.launch.console_bridge:
        from ..core.launcher import ServerLauncher

        launcher = ServerLauncher(config, get_java_resolver())
        if not launcher.is_running():
            console.print(f"[yellow]伺服器 {server_name} 未運行[/yellow]")
            raise typer.Exit(1)
        if not launcher.send_console_command(command):
            console.print("[red]指令送出失敗[/red]")
            raise typer.Exit(1)
        console.print(f"[green]✓ 已送出:[/green] {command}")
        console.print(f"[dim]查看回應: python -m app.main logs {server_name} -n 20[/dim]")
        return
    
    # 檢查 RCON 是否啟用
    if not config.rcon.enabled:
        console.print("[yellow]RCON 功能未啟用[/yellow]")
        raise typer.Exit(1)
    
    # 從 server.properties 讀取實際配置
    path_resolver = PathResolver(config)
    properties_file = path_resolver.get_server_root() / "server.properties"
    
    if not properties_file.exists():
        console.print("[red]server.properties 不存在[/red]")
        raise typer.Exit(1)
    
    rcon_config = get_rcon_config_from_properties(properties_file)
    if not rcon_config or not rcon_config['enabled']:
        console.print("[red]RCON 未啟用[/red]")
        raise typer.Exit(1)
    
    password = config.rcon.password or rcon_config['password']
    if not password:
        console.print("[red]RCON 密碼未設定[/red]")
        raise typer.Exit(1)
    
    try:
        with RCONManager(config.rcon.host, rcon_config['port'], password) as rcon:
            response = rcon.send_command(command)
            if response:
                console.print(response)
            else:
                console.print("[dim]（無回應）[/dim]")
                
    except RCONError as e:
        console.print(f"[red]RCON 錯誤: {e}[/red]")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[red]錯誤: {e}[/red]")
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
