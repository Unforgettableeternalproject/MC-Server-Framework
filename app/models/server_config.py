"""
伺服器設定模型

對應 server.yml 的完整結構
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from pathlib import Path


@dataclass
class ServerMeta:
    """伺服器基本資訊"""
    name: str
    display_name: str = ""
    description: str = ""


@dataclass
class ServerConfig:
    """伺服器主要設定"""
    root_dir: str = "server"
    startup_target: str = "server.jar"
    type: str = "minecraft-java"
    loader: str = "auto"
    working_dir: str = "server"


@dataclass
class JavaConfig:
    """Java 設定"""
    mode: str = "profile"  # profile, auto, custom
    profile: str = "java21"
    custom_path: Optional[str] = None


@dataclass
class LaunchConfig:
    """啟動設定"""
    min_memory: str = "2G"
    max_memory: str = "6G"
    jvm_args: List[str] = field(default_factory=list)
    server_args: List[str] = field(default_factory=lambda: ["nogui"])
    prelaunch_hooks: List[str] = field(default_factory=list)
    postlaunch_hooks: List[str] = field(default_factory=list)
    stop_command: str = "stop"
    # 以常駐的橋接程序持有伺服器 stdin（給沒有 RCON 的伺服器，例如 Hytale）。
    # 啟用後 stop / send 會把指令寫進 runtime/console.in，由橋接轉送。
    console_bridge: bool = False


@dataclass
class DetectionConfig:
    """自動偵測設定"""
    auto_detect_loader: bool = True
    auto_detect_worlds: bool = True
    auto_detect_mods: bool = True


@dataclass
class WorldConfig:
    """世界設定"""
    mode: str = "auto"
    include: List[str] = field(default_factory=lambda: ["world*"])
    exclude: List[str] = field(default_factory=list)


@dataclass
class BackupHooks:
    """備份鉤子"""
    before_backup: List[str] = field(default_factory=lambda: ["save-off", "save-all"])
    after_backup: List[str] = field(default_factory=lambda: ["save-on"])


@dataclass
class BackupRetention:
    """備份保留策略"""
    keep_last: int = 5
    keep_days: int = 14


@dataclass
class BackupConfig:
    """備份設定"""
    enabled: bool = True
    mode: str = "manual"  # manual, scheduled, disabled
    provider: str = "internal"  # internal, external, disabled
    schedule: Optional[str] = None
    # 排程備份時，若自上次備份以來都沒有玩家玩過就跳過（避免無人時堆積重複備份）
    # 依據 world/playerdata 等玩家存檔的 mtime 判斷；無法判斷時一律照常備份
    skip_if_no_players: bool = True
    retention: BackupRetention = field(default_factory=BackupRetention)
    compression: str = "zip"
    include: List[str] = field(default_factory=lambda: [
        "world*", "server.properties", "ops.json",
        "whitelist.json", "banned-players.json", "banned-ips.json"
    ])
    exclude: List[str] = field(default_factory=lambda: [
        "logs/**", "crash-reports/**", "libraries/**", "mods/**"
    ])
    hooks: BackupHooks = field(default_factory=BackupHooks)


@dataclass
class SRVRecordConfig:
    """SRV 記錄設定"""
    enabled: bool = True
    priority: int = 0
    weight: int = 5
    port: int = 25565  # Minecraft 伺服器端口


@dataclass
class TunnelConfig:
    """隧道設定（用於穿透 CGNAT）"""
    enabled: bool = False
    type: str = "playit"  # playit, ngrok, cloudflared, zerotier
    executable_path: str = "playit.exe"  # 執行檔路徑
    address: Optional[str] = None  # 隧道地址（例如 xxx.playit.gg）
    auto_start: bool = True  # 是否隨伺服器自動啟動
    auto_stop: bool = True   # 是否隨伺服器自動停止
    config: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ServiceTunnelConfig:
    """附加服務的對外隧道資訊

    ⚠️ MCSF 不會建立隧道。playit 的隧道一律在網頁控制台建立
    （CLI 沒有隧道管理指令），這裡只記錄「對外位址」，用於
    顯示給玩家以及與 mod 設定檔做一致性比對。
    """
    enabled: bool = False
    address: Optional[str] = None  # 隧道主機名，例如 xxx.tun.ply.gg
    port: Optional[int] = None     # 隧道對外端口（與本機 port 通常不同）

    @property
    def endpoint(self) -> Optional[str]:
        """組出 host:port 形式的對外位址（缺少位址時回傳 None）"""
        if not self.address:
            return None
        if self.port:
            return f"{self.address}:{self.port}"
        return self.address


@dataclass
class ServiceConfig:
    """伺服器進程內的附加服務

    指的是由 mod 在 Minecraft 伺服器進程內「額外綁定一個 port」的功能，
    最典型的是語音聊天（Simple Voice Chat 綁 UDP 24454）。

    🔑 這類服務**不是獨立進程**，所以 MCSF 不負責啟動或停止它們——
    生命週期跟著 Minecraft 伺服器。MCSF 的職責只有三件：
      1. 宣告：把 port 與對外位址集中記錄在 server.yml
      2. 驗證：檢查 port 真的有在監聽、與 mod 設定檔是否一致
      3. 顯示：把玩家該用的連線位址整理出來
    """
    name: str
    type: str = "generic"          # simple-voice-chat, plasmo-voice, generic
    enabled: bool = True
    protocol: str = "udp"          # udp / tcp
    port: int = 0
    bind_address: str = ""         # 留空代表沿用 server.properties 的 server-ip
    description: str = ""
    # mod 設定檔路徑（相對於 server 根目錄），供一致性比對與同步使用。
    # 留空時對已知的 type 會套用內建預設路徑。
    config_file: Optional[str] = None
    # 是否讓 MCSF 以 server.yml 為單一真相，把設定寫回 mod 的設定檔。
    # 只對「已知類型」生效——未知類型沒有可靠的欄位對照，一律不寫入。
    # mod 只在啟動時讀設定檔，所以同步固定在伺服器啟動前執行。
    sync_config: bool = True
    tunnel: ServiceTunnelConfig = field(default_factory=ServiceTunnelConfig)
    config: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RCONConfig:
    """RCON（遠端控制台）設定"""
    enabled: bool = True  # 是否啟用 RCON
    host: str = "localhost"  # RCON 主機地址
    port: int = 25575  # RCON 端口
    password: str = ""  # RCON 密碼（如果為空，會自動生成）
    auto_configure: bool = True  # 是否在啟動時自動配置 server.properties


@dataclass
class DNSConfig:
    """DNS 設定"""
    enabled: bool = False
    mode: str = "cloudflare"  # cloudflare, duckdns, custom, disabled
    domain: str = ""
    server_port: int = 25565  # Minecraft 伺服器端口（用於 SRV 記錄）
    update_interval: int = 300  # 秒
    srv_record: SRVRecordConfig = field(default_factory=SRVRecordConfig)
    config: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FeaturesConfig:
    """功能開關"""
    allow_internal_backup: bool = True
    allow_auto_restart: bool = False
    allow_monitoring: bool = True


@dataclass
class ServerInstanceConfig:
    """完整的伺服器實例設定"""
    meta: ServerMeta
    server: ServerConfig
    java: JavaConfig
    launch: LaunchConfig
    detection: DetectionConfig = field(default_factory=DetectionConfig)
    world: WorldConfig = field(default_factory=WorldConfig)
    backup: BackupConfig = field(default_factory=BackupConfig)
    dns: DNSConfig = field(default_factory=DNSConfig)
    tunnel: TunnelConfig = field(default_factory=TunnelConfig)
    rcon: RCONConfig = field(default_factory=RCONConfig)
    # 伺服器進程內的附加服務（語音聊天等另開 port 的 mod 功能）
    services: List[ServiceConfig] = field(default_factory=list)
    features: FeaturesConfig = field(default_factory=FeaturesConfig)
    
    # 實例的實際路徑（由系統填充）
    instance_path: Optional[Path] = None

    @property
    def server_path(self) -> Optional[Path]:
        """取得伺服器工作目錄的完整路徑"""
        if self.instance_path:
            return self.instance_path / self.server.root_dir
        return None

    @property
    def runtime_path(self) -> Optional[Path]:
        """取得 runtime 目錄的完整路徑"""
        if self.instance_path:
            return self.instance_path / "runtime"
        return None

    @property
    def is_minecraft(self) -> bool:
        """是否為 Minecraft 伺服器（server.properties、Mojang 公鑰守衛等只對它有意義）"""
        return self.server.type.lower().startswith("minecraft")

    @property
    def enabled_services(self) -> List["ServiceConfig"]:
        """只取啟用中的附加服務"""
        return [s for s in self.services if s.enabled]

    @property
    def backup_path(self) -> Optional[Path]:
        """取得 backup 目錄的完整路徑"""
        if self.instance_path:
            return self.instance_path / "backups"
        return None

    def validate(self) -> tuple[bool, List[str]]:
        """
        驗證設定是否完整
        
        Returns:
            (是否有效, 錯誤訊息列表)
        """
        errors = []
        
        if not self.meta.name:
            errors.append("伺服器名稱不能為空")
        
        if not self.server.startup_target:
            errors.append("啟動目標不能為空")
        
        if self.java.mode == "profile" and not self.java.profile:
            errors.append("Java mode 為 profile 但未指定 profile")
        
        if self.java.mode == "custom" and not self.java.custom_path:
            errors.append("Java mode 為 custom 但未指定路徑")
        
        if self.dns.enabled and not self.dns.domain:
            errors.append("DNS 已啟用但未指定網域名稱")

        errors.extend(self._validate_services())

        return len(errors) == 0, errors

    def _validate_services(self) -> List[str]:
        """驗證附加服務設定

        除了各服務自身的欄位，還要檢查 port 不能互撞、也不能撞到
        Minecraft 與 RCON 已經佔用的 port——同協定同 port 會讓其中
        一方綁定失敗，而那個錯誤在 mod 的 log 裡往往很難看出來。
        """
        errors: List[str] = []
        seen: Dict[tuple, str] = {}

        # 已被框架本身佔用的 port（協定, port） -> 用途
        reserved: Dict[tuple, str] = {}
        if self.rcon.enabled:
            reserved[("tcp", self.rcon.port)] = "RCON"

        for index, svc in enumerate(self.services):
            label = svc.name or f"services[{index}]"

            if not svc.name:
                errors.append(f"附加服務 services[{index}] 未指定 name")

            protocol = (svc.protocol or "").lower()
            if protocol not in ("udp", "tcp"):
                errors.append(
                    f"附加服務 '{label}' 的 protocol 必須是 udp 或 tcp（目前: {svc.protocol}）"
                )

            if not isinstance(svc.port, int) or not (1 <= svc.port <= 65535):
                errors.append(
                    f"附加服務 '{label}' 的 port 必須在 1-65535 之間（目前: {svc.port}）"
                )
            elif protocol in ("udp", "tcp"):
                key = (protocol, svc.port)
                if key in seen:
                    errors.append(
                        f"附加服務 '{label}' 的 {protocol.upper()} port {svc.port} "
                        f"與 '{seen[key]}' 重複"
                    )
                else:
                    seen[key] = label
                if key in reserved:
                    errors.append(
                        f"附加服務 '{label}' 的 {protocol.upper()} port {svc.port} "
                        f"已被 {reserved[key]} 佔用"
                    )

            # 隧道啟用就必須有對外位址，否則玩家拿不到可用的連線資訊
            if svc.tunnel.enabled and not svc.tunnel.address:
                errors.append(
                    f"附加服務 '{label}' 的隧道已啟用但未指定 tunnel.address"
                )
            if svc.tunnel.port is not None and not (1 <= svc.tunnel.port <= 65535):
                errors.append(
                    f"附加服務 '{label}' 的 tunnel.port 必須在 1-65535 之間"
                    f"（目前: {svc.tunnel.port}）"
                )

        return errors
