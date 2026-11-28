"""
伺服器啟動器

負責啟動、停止和管理 Minecraft 伺服器程序
"""

from pathlib import Path
from typing import Optional, List
import os
import subprocess
import sys
import time
from datetime import datetime
import json

from ..models.server_config import ServerInstanceConfig
from ..models.instance_status import InstanceStatus, ServerState
from ..core.path_resolver import PathResolver
from ..core.java_resolver import JavaResolver
from ..utils.process import (
    start_process, send_command, is_process_running, kill_process, kill_process_tree
)
import re


class ServerLauncher:
    """伺服器啟動器"""
    
    def __init__(self, config: ServerInstanceConfig, java_resolver: JavaResolver):
        """
        初始化啟動器
        
        Args:
            config: 伺服器設定
            java_resolver: Java 解析器
        """
        self.config = config
        self.java_resolver = java_resolver
        self.paths = PathResolver(config)
        self.process: Optional[subprocess.Popen] = None
        self.status = InstanceStatus(server_name=config.meta.name)
    
    def _check_server_properties(self) -> dict:
        """
        檢查 server.properties 配置
        
        Returns:
            配置信息字典
        """
        result = {
            'exists': False,
            'server_ip': None,
            'server_port': None,
            'online_mode': None,
            'max_players': None,
            'motd': None,
            'warnings': []
        }
        
        props_file = self.paths.get_server_properties()
        if not props_file.exists():
            result['warnings'].append('server.properties 不存在（首次啟動會自動生成）')
            return result
        
        result['exists'] = True
        
        try:
            with open(props_file, 'r', encoding='utf-8') as f:
                content = f.read()
                
                # 解析關鍵設定
                for line in content.split('\n'):
                    line = line.strip()
                    if line.startswith('#') or '=' not in line:
                        continue
                    
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.strip()
                    
                    if key == 'server-ip':
                        result['server_ip'] = value if value else '(all interfaces)'
                    elif key == 'server-port':
                        result['server_port'] = value
                    elif key == 'online-mode':
                        result['online_mode'] = value
                    elif key == 'max-players':
                        result['max_players'] = value
                    elif key == 'motd':
                        result['motd'] = value
                
                # 檢查警告
                if result['server_ip'] and result['server_ip'] not in ['(all interfaces)', '0.0.0.0', '']:
                    if result['server_ip'].startswith('127.') or result['server_ip'] == 'localhost':
                        result['warnings'].append(f"server-ip 設定為 {result['server_ip']}，將無法從外部連接")
                        result['warnings'].append('建議設定為 0.0.0.0 或留空以接受外部連接')
                
                if result['server_port'] and result['server_port'] != str(self.config.dns.server_port):
                    result['warnings'].append(f"server.properties 中的端口 ({result['server_port']}) 與 server.yml 設定 ({self.config.dns.server_port}) 不一致")
        
        except Exception as e:
            result['warnings'].append(f'讀取 server.properties 失敗: {e}')
        
        return result
    
    def build_command(self) -> Optional[List[str]]:
        """
        建立啟動指令
        
        Returns:
            指令列表，失敗時回傳 None
        """
        # 解析 Java 路徑
        java_path = self.java_resolver.resolve_java_path(self.config.java.profile)
        if not java_path:
            print(f"錯誤: 無法解析 Java profile '{self.config.java.profile}'")
            return None
        
        self._java_path = java_path

        if self._is_script_target():
            # 啟動腳本模式：交給伺服器自帶的腳本（例如 Hytale 的 start.bat
            # 會處理自動更新與 exit code 8 重啟）。Java 透過環境變數注入，
            # 記憶體等 JVM 參數由腳本自己讀取，min/max_memory 不套用。
            # 一律用絕對路徑：環境有 NoDefaultCurrentDirectoryInExePath=1 時，
            # cmd 不會在工作目錄裡找 start.bat
            target = str(self.paths.get_startup_jar().resolve())
            if sys.platform == 'win32':
                command = ['cmd', '/c', target]
            else:
                command = ['sh', target]
            command.extend(self.config.launch.server_args)
            return command

        # 建立指令
        command = [str(java_path)]
        
        # 檢查是否為 Forge 特殊啟動模式（1.17+ 新版 Forge）
        is_forge_special = (
            self.config.server.loader.lower() == "forge" and 
            (self.config.server.startup_target == "FORGE_SPECIAL" or 
             any("@libraries" in arg for arg in self.config.launch.jvm_args))
        )
        
        if is_forge_special:
            # Forge 1.17+ 特殊啟動方式
            # 不添加 -Xms/-Xmx，因為它們在 @user_jvm_args.txt 中
            print("偵測到 Forge 1.17+ 啟動模式")
            
            # 添加所有 JVM 參數（包含 @user_jvm_args.txt 和 @win_args.txt）
            command.extend(self.config.launch.jvm_args)
            
            # 添加伺服器參數（如 nogui）
            command.extend(self.config.launch.server_args)
        else:
            # 傳統啟動方式（-jar）
            # 記憶體設定
            command.append(f"-Xms{self.config.launch.min_memory}")
            command.append(f"-Xmx{self.config.launch.max_memory}")
            
            # JVM 參數
            command.extend(self.config.launch.jvm_args)
            
            # JAR 檔案
            command.extend(["-jar", self.config.server.startup_target])
            
            # 伺服器參數
            command.extend(self.config.launch.server_args)
        
        return command
    
    def _is_script_target(self) -> bool:
        """啟動目標是否為腳本（.bat / .cmd / .sh）而非 jar"""
        return self.config.server.startup_target.lower().endswith(('.bat', '.cmd', '.sh'))

    def _build_env(self) -> Optional[dict]:
        """
        建立子程序環境變數

        只有啟動腳本模式需要：把 JAVA_HOME 與 PATH 指向 java profile，
        讓腳本裡的 `java` 用到正確版本（系統 PATH 上的 java 可能是別的版本）。
        jar 模式直接以絕對路徑呼叫 java，沿用目前環境即可。
        """
        java_path = getattr(self, '_java_path', None)
        if not self._is_script_target() or not java_path:
            return None
        env = os.environ.copy()
        java_bin = Path(java_path).parent
        env['JAVA_HOME'] = str(java_bin.parent)
        env['PATH'] = str(java_bin) + os.pathsep + env.get('PATH', '')
        return env

    def _start_with_bridge(self, command: List[str], log_file: Path,
                           env: Optional[dict]) -> Optional[subprocess.Popen]:
        """
        透過主控台橋接程序啟動伺服器（console_bridge 模式）

        橋接程序常駐並持有伺服器 stdin，之後的 stop / send 即使在另一次
        CLI 呼叫中，也能把指令寫進 runtime/console.in 送進主控台。
        """
        from .console_bridge import build_bridge_command

        bridge_cmd = build_bridge_command(
            self.paths.get_console_inbox().resolve(),
            self.paths.get_server_root().resolve(),
            command
        )
        creation_flags = 0
        if sys.platform == 'win32':
            # 獨立的程序群組：CLI 終端的 Ctrl+C 不會連帶打斷伺服器
            creation_flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP

        try:
            log = open(log_file, 'w', encoding='utf-8')
            process = subprocess.Popen(
                bridge_cmd,
                # -m app.main 需要在專案根目錄下執行
                cwd=str(Path(__file__).resolve().parents[2]),
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                env=env,
                creationflags=creation_flags
            )
        except Exception as e:
            print(f"錯誤: 啟動主控台橋接失敗 - {e}")
            return None

        # 參數錯誤之類的問題會讓橋接立刻結束，這裡先攔下來
        time.sleep(1)
        if process.poll() is not None:
            print(f"錯誤: 主控台橋接立即結束（結束碼 {process.returncode}），請查看 {log_file}")
            return None
        return process

    def send_console_command(self, command: str) -> bool:
        """
        送一行指令到伺服器主控台（不經 RCON）

        console_bridge 模式寫入收件檔，由橋接轉送；否則只能用本次
        啟動時持有的 Popen stdin（CLI 重新呼叫後就沒有了）。
        """
        if self.config.launch.console_bridge:
            inbox = self.paths.get_console_inbox()
            if not inbox.exists():
                print(f"⚠️  找不到主控台收件檔: {inbox}")
                return False
            with open(inbox, 'ab') as f:
                f.write((command + '\n').encode('utf-8'))
            return True
        if self.process:
            return send_command(self.process, command)
        return False

    # 掛鉤指令的逾時上限（秒）。掛鉤是輔助性質，不該讓伺服器無限期等下去。
    HOOK_TIMEOUT = 60

    # 公鑰守衛：等待載入完成的上限與輪詢間隔（秒）
    AUTH_VERIFY_TIMEOUT = 240
    AUTH_VERIFY_INTERVAL = 5

    # authlib 抓取 Mojang 公鑰失敗時，會在日誌留下這行
    AUTH_KEY_FAILURE_MARKER = 'Failed to request yggdrasil public key'

    def _run_hooks(self, hooks: List[str], phase: str) -> None:
        """
        執行啟動前／後的掛鉤指令

        每個掛鉤是一行 shell 指令，在伺服器根目錄下執行。

        掛鉤失敗（非零結束碼、逾時、例外）一律只印警告，**不會中斷啟動**——
        它們是輔助性質，不該因為一個掛鉤出錯就讓整台伺服器起不來。

        Args:
            hooks: 指令清單
            phase: 階段名稱，用於訊息顯示（「啟動前」／「啟動後」）
        """
        # 過濾空字串，避免設定檔裡的空行觸發一次空指令
        commands = [h for h in (hooks or []) if h and h.strip()]
        if not commands:
            return

        print()
        print('=' * 60)
        print('執行{}掛鉤 ({} 個)'.format(phase, len(commands)))
        print('=' * 60)

        for index, hook in enumerate(commands, 1):
            print('[{}/{}] {}'.format(index, len(commands), hook))
            try:
                result = subprocess.run(
                    hook,
                    shell=True,
                    cwd=str(self.paths.get_server_root()),
                    capture_output=True,
                    text=True,
                    encoding='utf-8',
                    errors='replace',
                    timeout=self.HOOK_TIMEOUT
                )
                output = (result.stdout or '').strip()
                if output:
                    # 只印前幾行，避免掛鉤輸出洗版
                    for line in output.splitlines()[:5]:
                        print('    {}'.format(line))
                if result.returncode == 0:
                    print('  ✓ 完成')
                else:
                    print('  ⚠️  結束碼 {}（不影響啟動）'.format(result.returncode))
                    error = (result.stderr or '').strip()
                    if error:
                        print('    {}'.format(error.splitlines()[0]))
            except subprocess.TimeoutExpired:
                print('  ⚠️  超過 {} 秒未結束，已放棄（不影響啟動）'.format(self.HOOK_TIMEOUT))
            except Exception as e:
                print('  ⚠️  執行失敗: {}（不影響啟動）'.format(e))

        print('=' * 60)
        print()

    def _snapshot_log_offsets(self) -> None:
        """
        記錄啟動前各日誌檔的大小

        公鑰守衛只能判讀「本次啟動之後」寫入的內容。啟動初期 latest.log
        可能還是上一輪的檔案，若上一輪失敗過，直接整檔搜尋會讀到舊的失敗
        標記，導致無限重啟。
        """
        self._log_offsets = {}
        for path in self._auth_log_paths():
            try:
                self._log_offsets[path] = path.stat().st_size
            except Exception:
                self._log_offsets[path] = 0

    def _auth_log_paths(self) -> List:
        """公鑰守衛會檢查的日誌檔"""
        logs_dir = self.paths.get_server_root() / 'logs'
        return [logs_dir / 'latest.log', logs_dir / 'debug.log']

    def _read_log_since_start(self, path, limit: int = 2000000) -> str:
        """
        讀取本次啟動之後新增的日誌內容

        若檔案比啟動前更小，代表 log4j 已經輪替過（Forge 每次啟動都會把
        舊的 latest.log 壓成 .log.gz 再開新檔），此時整檔都是新的。
        """
        try:
            size = path.stat().st_size
        except Exception:
            return ''

        offset = getattr(self, '_log_offsets', {}).get(path, 0)
        if size < offset:
            # 已輪替，整檔都是本輪的內容
            offset = 0
        if size <= offset:
            return ''

        # 上限保護：只取最後一段，避免把數 MB 的 debug.log 整個讀進記憶體
        start = max(offset, size - limit)
        try:
            with open(path, 'rb') as f:
                f.seek(start)
                return f.read().decode('utf-8', errors='replace')
        except Exception:
            return ''

    def verify_auth_key(self, timeout: Optional[int] = None) -> Optional[bool]:
        """
        等待伺服器載入完成，確認 Mojang 公鑰是否成功抓取

        伺服器啟動時會向 api.minecraftservices.com/publickeys 取一次公鑰。
        這個請求若逾時，authlib 會拋 AuthenticationUnavailableException，
        而且 **authlib 不會重試**——之後每個玩家登入都會被
        「Authentication servers are down」擋下，直到伺服器重開。

        實測這個請求是機率性失敗（與載入輕重、GC 停頓、連線預熱都無關），
        所以這裡不預測、只驗證：載入完成後檢查日誌有沒有留下失敗痕跡。

        Returns:
            True  = 公鑰正常
            False = 確定抓取失敗，需要重啟
            None  = 逾時仍無法判斷（從寬處理，不觸發重啟）
        """
        timeout = timeout or self.AUTH_VERIFY_TIMEOUT

        waited = 0
        while waited < timeout:
            # 進程若已死，沒有繼續等的意義
            if not self.is_running():
                return None

            loaded = False
            for log_path in self._auth_log_paths():
                if not log_path.exists():
                    continue
                content = self._read_log_since_start(log_path)
                if self.AUTH_KEY_FAILURE_MARKER in content:
                    return False
                if 'Done (' in content:
                    loaded = True

            # 載入完成且所有日誌都沒有失敗痕跡 → 這一輪是好的
            if loaded:
                return True

            time.sleep(self.AUTH_VERIFY_INTERVAL)
            waited += self.AUTH_VERIFY_INTERVAL

        return None

    def start(self, attach: bool = False) -> bool:
        """
        啟動伺服器
        
        Args:
            attach: 是否附加到終端（顯示即時日誌）
        
        Returns:
            是否成功
        """
        # 檢查是否已在運行
        if self.is_running():
            print(f"伺服器 {self.config.meta.name} 已在運行")
            return False
        
        # 驗證路徑
        is_valid, errors = self.paths.validate_paths()
        if not is_valid:
            print(f"路徑驗證失敗:")
            for error in errors:
                print(f"  - {error}")
            return False
        
        # 確保目錄存在
        self.paths.ensure_directories()
        
        # 記錄日誌現有大小，供公鑰守衛只判讀本輪內容
        self._snapshot_log_offsets()
        
        # 啟動前掛鉤
        self._run_hooks(self.config.launch.prelaunch_hooks, "啟動前")
        
        # 建立指令
        command = self.build_command()
        if not command:
            return False
        
        # 準備日誌檔案
        log_file = self.paths.get_session_log() if not attach else None
        
        print(f"啟動指令: {' '.join(command)}")
        print(f"工作目錄: {self.paths.get_server_root()}")
        
        # 檢查 server.properties 配置
        print("\n" + "="*60)
        print("伺服器網絡配置檢查")
        print("="*60)
        
        props_info = self._check_server_properties()
        if not self.config.is_minecraft:
            print(f"伺服器類型: {self.config.server.type}（略過 server.properties 檢查）")
        elif props_info['exists']:
            print(f"server-ip: {props_info['server_ip'] or '(未設定，默認 all interfaces)'}")
            print(f"server-port: {props_info['server_port'] or '25565'}")
            print(f"online-mode: {props_info['online_mode']}")
            print(f"max-players: {props_info['max_players']}")
            
            if props_info['warnings']:
                print("\n⚠️  配置警告:")
                for warning in props_info['warnings']:
                    print(f"  • {warning}")
            else:
                print("\n✓ 網絡配置正確，可接受外部連接")
        else:
            print("server.properties 不存在（首次啟動會自動生成）")
        
        print("="*60 + "\n")
        
        # DNS 連線測試（如果啟用）
        if self.config.dns.enabled:
            from ..core.dns_manager import DNSManager
            from ..utils.yaml_loader import load_global_config
            
            print("\n" + "="*60)
            print("DNS 連線測試")
            print("="*60)
            
            global_config = load_global_config()
            dns_mgr = DNSManager(self.config, global_config)
            test_result = dns_mgr.test_connection()
            
            print(f"狀態: {'✓ 啟用' if test_result['enabled'] else '✗ 停用'}")
            print(f"模式: {test_result['mode']}")
            print(f"網域: {test_result['domain']}")
            print(f"當前 IP: {test_result['current_ip'] or '無法檢測'}")
            print(f"伺服器端口: {self.config.dns.server_port}")
            
            if test_result['mode'].lower() == 'cloudflare':
                api_token = self.config.dns.config.get('api_token', '')
                zone_id = self.config.dns.config.get('zone_id', '')
                print(f"API Token: {'✓ 已設定 (' + api_token[:8] + '...' + api_token[-4:] + ')' if api_token else '✗ 未設定'}")
                print(f"Zone ID: {'✓ 已設定 (' + zone_id[:8] + '...)' if zone_id else '✗ 未設定'}")
                print(f"SRV 記錄: {'✓ 啟用' if self.config.dns.srv_record.enabled else '✗ 停用'}")
            
            if test_result['errors']:
                print("\n⚠️  發現問題:")
                for error in test_result['errors']:
                    print(f"  • {error}")
            
            if test_result['success']:
                print("\n✓ DNS 配置正確，將執行更新...")
                if dns_mgr.update_dns(force=True):
                    print(f"✓ DNS 更新成功: {test_result['domain']} -> {test_result['current_ip']}")
                    print(f"\n🌐 玩家連接方式:")
                    print(f"  直接連接: {test_result['domain']}")
                    if self.config.dns.srv_record.enabled:
                        print(f"  (SRV 記錄已啟用，玩家可以直接使用域名，無需輸入端口)")
                    else:
                        port = props_info.get('server_port', '25565')
                        if port != '25565':
                            print(f"  非標準端口: {test_result['domain']}:{port}")
                    print(f"  或使用 IP: {test_result['current_ip']}:{props_info.get('server_port', '25565')}")
                else:
                    print("✗ DNS 更新失敗，請檢查上方錯誤訊息")
            else:
                print("\n✗ DNS 配置有誤，請修正後重試")
            
            print("="*60 + "\n")
        
        # RCON 自動配置（如果啟用）
        if hasattr(self.config, 'rcon') and self.config.rcon.enabled and self.config.rcon.auto_configure:
            from ..core.rcon_manager import enable_rcon_in_properties
            
            print("\n" + "="*60)
            print("RCON 遠端控制台配置")
            print("="*60)
            
            properties_file = self.paths.get_server_root() / "server.properties"
            if properties_file.exists():
                try:
                    enable_rcon_in_properties(
                        properties_file,
                        password=self.config.rcon.password,
                        port=self.config.rcon.port
                    )
                    print(f"✓ RCON 已啟用")
                    print(f"  主機: {self.config.rcon.host}")
                    print(f"  端口: {self.config.rcon.port}")
                    if self.config.rcon.password:
                        print(f"  密碼: {'*' * len(self.config.rcon.password)}")
                    else:
                        print(f"  密碼: (自動生成)")
                    print(f"\n💡 使用 'console' 命令進入伺服器控制台")
                    print(f"   或使用 'send' 命令發送單個指令")
                except Exception as e:
                    print(f"⚠️  RCON 配置失敗: {e}")
            else:
                print("server.properties 尚未生成，RCON 將在首次啟動後配置")
            
            print("="*60 + "\n")
        
        if attach:
            print(f"[附加模式] 伺服器日誌將顯示在下方，按 Ctrl+C 可停止伺服器\n")
            print("="*60)
        
        # 啟動程序
        env = self._build_env()
        if self.config.launch.console_bridge and not attach:
            self.process = self._start_with_bridge(command, log_file, env)
        else:
            self.process = start_process(
                command=command,
                cwd=self.paths.get_server_root(),
                stdout_file=log_file,
                attach=attach,
                env=env
            )
        
        if not self.process:
            self.status.update_state(ServerState.ERROR, "無法啟動程序")
            return False
        
        # 儲存 PID
        pid = self.process.pid
        self._save_pid(pid)
        
        # 更新狀態
        self.status.pid = pid
        self.status.update_state(ServerState.STARTING)

        # 啟動後掛鉤
        self._run_hooks(self.config.launch.postlaunch_hooks, "啟動後")

        # 啟動備份排程（如果設定為 scheduled）
        self._start_backup_scheduler()

        if not attach:
            print(f"伺服器已啟動 (PID: {pid})")
            print(f"日誌檔案: {log_file}")
            self.status.update_state(ServerState.RUNNING)
            
            # 啟動隧道（如果啟用且設為自動啟動）
            if (hasattr(self.config, 'tunnel') and 
                self.config.tunnel.enabled and 
                self.config.tunnel.auto_start):
                print("\n" + "="*60)
                print("啟動隧道服務")
                print("="*60)
                
                from ..core.tunnel_manager import TunnelManager
                from ..utils.yaml_loader import load_global_config
                
                global_config = load_global_config()
                tunnel_mgr = TunnelManager(self.config, global_config)
                
                # 先檢查並清理可能存在的孤立隧道
                if tunnel_mgr.check_and_cleanup(verbose=False):
                    print("已清理舊的隧道連接")
                
                if tunnel_mgr.start():
                    tunnel_status = tunnel_mgr.get_status()
                    print(f"✓ 隧道已啟動")
                    if tunnel_status.get('address'):
                        print(f"隧道地址: {tunnel_status['address']}")
                    print("="*60 + "\n")
                else:
                    print("⚠️  隧道啟動失敗（伺服器仍在運行）")
                    print("="*60 + "\n")
        else:
            # 附加模式：等待程序結束
            try:
                self.process.wait()
            except KeyboardInterrupt:
                print("\n\n" + "="*60)
                print("偵測到 Ctrl+C，正在停止伺服器...")
                self.stop()
            finally:
                print(f"\n伺服器已停止")
        
        return True
    
    def stop(self, timeout: int = 30) -> bool:
        """
        停止伺服器（優雅關機）
        
        使用以下策略：
        1. 優先嘗試透過 RCON 發送 stop 命令（如果已啟用）
        2. 如果 RCON 不可用，嘗試透過 stdin 發送命令
        3. 等待伺服器正常關閉（保存數據）
        4. 如果超時，最後才使用強制終止
        
        Args:
            timeout: 逾時秒數
        
        Returns:
            是否成功
        """
        if not self.is_running():
            print(f"伺服器 {self.config.meta.name} 未運行")
            return False
        
        self.status.update_state(ServerState.STOPPING)

        # 停止備份排程
        self._stop_backup_scheduler()

        # 停止隧道（如果啟用且設為自動停止）
        if (hasattr(self.config, 'tunnel') and 
            self.config.tunnel.enabled and 
            self.config.tunnel.auto_stop):
            print("\n" + "="*60)
            print("停止隧道服務")
            print("="*60)
            
            from ..core.tunnel_manager import TunnelManager
            from ..utils.yaml_loader import load_global_config
            
            global_config = load_global_config()
            tunnel_mgr = TunnelManager(self.config, global_config)
            
            if tunnel_mgr.stop():
                print("✓ 隧道已停止")
            else:
                print("⚠️  隧道停止失敗")
            print("="*60 + "\n")
        
        # 嘗試優雅關機
        graceful_stop_success = False
        
        # 策略 1: 嘗試透過 RCON 發送 stop 命令
        if hasattr(self.config, 'rcon') and self.config.rcon.enabled:
            graceful_stop_success = self._try_rcon_stop()
        
        # 策略 2: 如果 RCON 失敗或不可用，嘗試透過 stdin 發送命令
        if not graceful_stop_success and (self.process or self.config.launch.console_bridge):
            graceful_stop_success = self._try_stdin_stop()
        
        # 等待程序結束
        if graceful_stop_success:
            print(f"等待伺服器保存數據並關閉（最多 {timeout} 秒）...")
            try:
                # 等待進程結束
                if self.process:
                    self.process.wait(timeout=timeout)
                else:
                    # 如果沒有 process 物件，透過 PID 檢查進程狀態
                    import time
                    start_time = time.time()
                    while time.time() - start_time < timeout:
                        if not is_process_running(self.status.pid):
                            break
                        time.sleep(0.5)
                    else:
                        raise subprocess.TimeoutExpired(None, timeout)
                
                self.status.update_state(ServerState.STOPPED)
                self._remove_pid()
                print("✓ 伺服器已正常停止（數據已保存）")
                return True
            except subprocess.TimeoutExpired:
                print(f"⚠️  警告: 伺服器未在 {timeout} 秒內停止")
        
        # 策略 3: 強制終止（作為最後手段）
        print("嘗試強制終止進程...")
        if self.status.pid:
            # 經過橋接或啟動腳本時，真正的 java 在子孫程序裡，要整棵殺掉
            wrapped = self.config.launch.console_bridge or self._is_script_target()
            killed = (kill_process_tree(self.status.pid) if wrapped
                      else kill_process(self.status.pid, force=True))
            if killed:
                self.status.update_state(ServerState.STOPPED)
                self._remove_pid()
                print("⚠️  伺服器已強制停止（可能有數據未保存）")
                return True
        
        self.status.update_state(ServerState.ERROR, "無法停止伺服器")
        return False
    
    def _start_backup_scheduler(self):
        """啟動備份排程守護程序（僅在 backup.mode 為 scheduled 時）"""
        backup_config = getattr(self.config, 'backup', None)
        if not backup_config or not backup_config.enabled:
            return
        if str(backup_config.mode).lower() != "scheduled":
            return

        from ..core.backup_scheduler import BackupScheduler

        print("\n" + "=" * 60)
        print("備份排程")
        print("=" * 60)

        scheduler = BackupScheduler(self.config)
        if not backup_config.schedule:
            print("⚠️  backup.mode 為 scheduled 但未設定 backup.schedule，排程未啟動")
        elif scheduler.start():
            status = scheduler.get_status()
            if status.get('next_run'):
                print(f"下次備份時間: {status['next_run']}")
        print("=" * 60 + "\n")

    def _stop_backup_scheduler(self):
        """停止備份排程守護程序"""
        try:
            from ..core.backup_scheduler import BackupScheduler

            scheduler = BackupScheduler(self.config)
            if scheduler.is_running():
                scheduler.stop()
        except Exception as e:
            print(f"⚠️  備份排程停止失敗: {e}")

    def _try_rcon_stop(self) -> bool:
        """
        嘗試透過 RCON 發送 stop 命令
        
        Returns:
            是否成功發送命令
        """
        try:
            from ..core.rcon_manager import RCONManager, RCONError, get_rcon_config_from_properties
            
            # 先從 server.properties 讀取 RCON 配置（可能包含自動生成的密碼）
            properties_file = self.paths.get_server_properties()
            rcon_config = None
            
            if properties_file.exists():
                rcon_config = get_rcon_config_from_properties(properties_file)
            
            # 如果 server.properties 中有配置且已啟用，優先使用
            if rcon_config and rcon_config['enabled'] and rcon_config['password']:
                host = self.config.rcon.host
                port = rcon_config['port']
                password = rcon_config['password']
            else:
                # 使用配置文件中的設定
                host = self.config.rcon.host
                port = self.config.rcon.port
                password = self.config.rcon.password
            
            if not password:
                print("⚠️  RCON 密碼未設定，跳過 RCON 關機方式")
                return False
            
            print(f"嘗試透過 RCON 發送 stop 命令 ({host}:{port})...")
            
            # 建立 RCON 連接並發送 stop 命令
            rcon = RCONManager(host=host, port=port, password=password)
            rcon.connect(timeout=3.0)
            
            # 發送 stop 命令（Minecraft 接受不帶 / 的命令）
            response = rcon.send_command("stop")
            rcon.disconnect()
            
            print(f"✓ RCON stop 命令已發送")
            if response:
                print(f"  伺服器回應: {response}")
            return True
            
        except RCONError as e:
            print(f"⚠️  RCON 發送失敗: {e}")
            return False
        except Exception as e:
            print(f"⚠️  RCON 發送失敗: {e}")
            return False
    
    def _try_stdin_stop(self) -> bool:
        """
        嘗試透過 stdin 發送 stop 命令
        
        Returns:
            是否成功發送命令
        """
        try:
            stop_cmd = self.config.launch.stop_command
            print(f"嘗試透過 stdin 發送停止指令: {stop_cmd}")
            
            if self.send_console_command(stop_cmd):
                print(f"✓ stdin stop 命令已發送")
                return True
            else:
                print(f"⚠️  stdin 發送失敗")
                return False
        except Exception as e:
            print(f"⚠️  stdin 發送失敗: {e}")
            return False
    
    def restart(self) -> bool:
        """
        重啟伺服器（低階版本：只有 stop + start）

        ⚠️ CLI 不要用這個。它**不做 Mojang 公鑰守衛、也不做附加服務設定同步**，
           重啟後可能整場驗證失效卻毫無提示。CLI 請用 commands.py 的 restart 指令
           （走 _run_start_sequence）。這裡保留給不需要那些檢查的程式化呼叫。

        Returns:
            是否成功
        """
        print(f"重啟伺服器 {self.config.meta.name}")
        
        if self.is_running():
            if not self.stop():
                return False
        
        return self.start()
    
    def is_running(self) -> bool:
        """
        檢查伺服器是否正在運行
        
        Returns:
            是否運行中
        """
        # 從 PID 檔案讀取
        pid = self._load_pid()
        if pid:
            if is_process_running(pid):
                self.status.pid = pid
                self.status.update_state(ServerState.RUNNING)
                return True
            else:
                # 清理孤立的 PID 檔案（進程已死但檔案還在）
                self._remove_pid()
        
        self.status.update_state(ServerState.STOPPED)
        return False
    
    def get_status(self) -> InstanceStatus:
        """
        取得伺服器狀態
        
        Returns:
            實例狀態
        """
        # 更新運行狀態
        self.is_running()
        
        # 更新路徑資訊
        self.status.instance_path = self.config.instance_path
        
        return self.status
    
    def _save_pid(self, pid: int):
        """儲存 PID 到檔案"""
        pid_file = self.paths.get_pid_file()
        try:
            data = {
                "pid": pid,
                "started_at": datetime.now().isoformat(),
                "server_name": self.config.meta.name
            }
            with open(pid_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"警告: 無法儲存 PID - {e}")
    
    def _load_pid(self) -> Optional[int]:
        """從檔案載入 PID"""
        pid_file = self.paths.get_pid_file()
        if not pid_file.exists():
            return None
        
        try:
            with open(pid_file, 'r') as f:
                data = json.load(f)
                return data.get("pid")
        except Exception:
            return None
    
    def _remove_pid(self):
        """移除 PID 檔案"""
        pid_file = self.paths.get_pid_file()
        try:
            if pid_file.exists():
                pid_file.unlink()
        except Exception as e:
            print(f"警告: 無法移除 PID 檔案 - {e}")
