"""
YAML 設定檔載入工具
"""

import yaml
from pathlib import Path
from typing import Any, Dict, Optional
from ..models.server_config import (
    ServerInstanceConfig, ServerMeta, ServerConfig, JavaConfig,
    LaunchConfig, DetectionConfig, WorldConfig, BackupConfig,
    DNSConfig, TunnelConfig, RCONConfig, FeaturesConfig, BackupHooks, BackupRetention, SRVRecordConfig,
    ServiceConfig, ServiceTunnelConfig
)
from ..models.java_profile import JavaRegistry, JavaProfile


def load_yaml(file_path: Path) -> Optional[Dict[str, Any]]:
    """
    載入 YAML 檔案
    
    Args:
        file_path: YAML 檔案路徑
    
    Returns:
        解析後的字典，失敗時回傳 None
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print(f"錯誤: 找不到檔案 {file_path}")
        return None
    except yaml.YAMLError as e:
        print(f"錯誤: 解析 YAML 失敗 - {e}")
        return None
    except Exception as e:
        print(f"錯誤: 讀取檔案失敗 - {e}")
        return None


def load_global_config(config_path: Path = Path("config/app.yml")) -> Optional[Dict[str, Any]]:
    """
    載入全域配置
    
    Args:
        config_path: app.yml 路徑
    
    Returns:
        全域配置字典
    """
    return load_yaml(config_path)


def save_yaml(data: Dict[str, Any], file_path: Path) -> bool:
    """
    儲存 YAML 檔案
    
    Args:
        data: 要儲存的資料
        file_path: 目標檔案路徑
    
    Returns:
        是否成功
    """
    try:
        # 確保目錄存在
        file_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(file_path, 'w', encoding='utf-8') as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False, indent=2)
        return True
    except Exception as e:
        print(f"錯誤: 儲存 YAML 失敗 - {e}")
        return False


def _parse_services(raw: Any, instance_name: str) -> list:
    """解析 server.yml 的 services 區塊

    刻意逐欄檢查而非直接 ``ServiceConfig(**item)`` 展開：附加服務的欄位
    是使用者手寫的，打錯一個字若只丟出 TypeError，最後只會顯示成
    「解析 server.yml 失敗」，完全看不出是哪個服務的哪個欄位有問題。

    Args:
        raw: services 區塊的原始資料（預期為 list）
        instance_name: 實例名稱，僅用於錯誤訊息

    Returns:
        ServiceConfig 清單；格式不對時回傳空清單並印出警告
    """
    if not raw:
        return []

    if not isinstance(raw, list):
        print(f"警告: {instance_name} 的 services 必須是清單，已忽略")
        return []

    valid_fields = {
        'name', 'type', 'enabled', 'protocol', 'port',
        'bind_address', 'description', 'config_file', 'sync_config', 'config'
    }
    tunnel_fields = {'enabled', 'address', 'port'}

    services = []

    for index, item in enumerate(raw):
        label = f"services[{index}]"

        if not isinstance(item, dict):
            print(f"警告: {instance_name} 的 {label} 不是物件，已忽略")
            continue

        item = dict(item)
        tunnel_raw = item.pop('tunnel', {}) or {}
        name = item.get('name') or label

        unknown = set(item) - valid_fields
        if unknown:
            print(
                f"警告: {instance_name} 的附加服務 '{name}' 有無法識別的欄位 "
                f"{sorted(unknown)}，已忽略這些欄位"
            )
            for key in unknown:
                item.pop(key)

        if not isinstance(tunnel_raw, dict):
            print(f"警告: {instance_name} 的附加服務 '{name}' 的 tunnel 不是物件，已忽略")
            tunnel_raw = {}
        else:
            tunnel_unknown = set(tunnel_raw) - tunnel_fields
            if tunnel_unknown:
                print(
                    f"警告: {instance_name} 的附加服務 '{name}' 的 tunnel 有無法識別的欄位 "
                    f"{sorted(tunnel_unknown)}，已忽略這些欄位"
                )
                tunnel_raw = {k: v for k, v in tunnel_raw.items() if k in tunnel_fields}

        try:
            item['tunnel'] = ServiceTunnelConfig(**tunnel_raw)
            services.append(ServiceConfig(**item))
        except TypeError as e:
            # 幾乎只會是缺少 name（唯一的必填欄位）
            print(f"警告: {instance_name} 的附加服務 '{name}' 設定無效，已忽略 - {e}")

    return services


def load_server_config(instance_path: Path) -> Optional[ServerInstanceConfig]:
    """
    載入伺服器實例設定
    
    Args:
        instance_path: 實例目錄路徑
    
    Returns:
        ServerInstanceConfig 物件，失敗時回傳 None
    """
    config_file = instance_path / "server.yml"
    
    if not config_file.exists():
        print(f"警告: {instance_path.name} 沒有 server.yml")
        return None
    
    data = load_yaml(config_file)
    if not data:
        return None
    
    try:
        # 解析各個區塊
        meta = ServerMeta(**data.get('meta', {}))
        server = ServerConfig(**data.get('server', {}))
        java = JavaConfig(**data.get('java', {}))
        launch = LaunchConfig(**data.get('launch', {}))
        detection = DetectionConfig(**data.get('detection', {}))
        world = WorldConfig(**data.get('world', {}))
        
        # 備份設定（較複雜）
        backup_data = data.get('backup', {})
        retention_data = backup_data.get('retention', {})
        hooks_data = backup_data.get('hooks', {})
        
        retention = BackupRetention(**retention_data)
        hooks = BackupHooks(**hooks_data)
        backup_data['retention'] = retention
        backup_data['hooks'] = hooks
        backup = BackupConfig(**backup_data)
        
        # DNS 設定
        dns_data = data.get('dns', {})
        srv_data = dns_data.get('srv_record', {})
        srv_record = SRVRecordConfig(**srv_data)
        dns_data['srv_record'] = srv_record
        dns = DNSConfig(**dns_data)
        
        # 隧道設定
        tunnel_data = data.get('tunnel', {})
        tunnel = TunnelConfig(**tunnel_data)
        
        # RCON 設定
        rcon_data = data.get('rcon', {})
        rcon = RCONConfig(**rcon_data)

        # 附加服務（語音聊天等在伺服器進程內另開 port 的功能）
        services = _parse_services(data.get('services'), instance_path.name)
        
        # 功能開關
        features = FeaturesConfig(**data.get('features', {}))
        
        # 建立完整設定
        config = ServerInstanceConfig(
            meta=meta,
            server=server,
            java=java,
            launch=launch,
            detection=detection,
            world=world,
            backup=backup,
            dns=dns,
            tunnel=tunnel,
            rcon=rcon,
            services=services,
            features=features,
            instance_path=instance_path
        )
        
        return config
    
    except Exception as e:
        print(f"錯誤: 解析 server.yml 失敗 - {e}")
        return None


def load_java_registry(config_path: Path) -> Optional[JavaRegistry]:
    """
    載入 Java Registry
    
    Args:
        config_path: java_registry.yml 的路徑
    
    Returns:
        JavaRegistry 物件，失敗時回傳 None
    """
    if not config_path.exists():
        print(f"警告: 找不到 {config_path}")
        return JavaRegistry(profiles={})
    
    data = load_yaml(config_path)
    if not data:
        return JavaRegistry(profiles={})
    
    try:
        profiles_data = data.get('profiles', {})
        profiles = {}
        
        for name, profile_data in profiles_data.items():
            profile = JavaProfile(
                name=name,
                path=profile_data.get('path', ''),
                version=profile_data.get('version', ''),
                description=profile_data.get('description', '')
            )
            profiles[name] = profile
        
        return JavaRegistry(profiles=profiles)
    
    except Exception as e:
        print(f"錯誤: 解析 Java Registry 失敗 - {e}")
        return JavaRegistry(profiles={})


def create_default_server_config(server_name: str, instance_path: Path) -> bool:
    """
    建立預設的 server.yml
    
    Args:
        server_name: 伺服器名稱
        instance_path: 實例目錄路徑
    
    Returns:
        是否成功
    """
    default_config = {
        'meta': {
            'name': server_name,
            'display_name': server_name.replace('_', ' ').title(),
            'description': 'Minecraft Server'
        },
        'server': {
            'root_dir': 'server',
            'startup_target': 'server.jar',
            'type': 'minecraft-java',
            'loader': 'auto',
            'working_dir': 'server'
        },
        'java': {
            'mode': 'profile',
            'profile': 'java21'
        },
        'launch': {
            'min_memory': '2G',
            'max_memory': '6G',
            'jvm_args': [],
            'server_args': ['nogui'],
            'prelaunch_hooks': [],
            'postlaunch_hooks': [],
            'stop_command': 'stop'
        },
        'detection': {
            'auto_detect_loader': True,
            'auto_detect_worlds': True,
            'auto_detect_mods': True
        },
        'world': {
            'mode': 'auto',
            'include': ['world*'],
            'exclude': []
        },
        'backup': {
            'enabled': True,
            # manual = 只在手動執行 'backup run' 時備份
            # scheduled = 隨伺服器啟動排程守護，依 schedule 自動備份
            'mode': 'manual',
            'provider': 'internal',
            # mode 為 scheduled 時必填
            # 支援 '30m' / '6h' / '1d' / 'daily@04:00' / 'hourly@:30' / cron '0 4 * * *'
            'schedule': None,
            # 排程備份時，自上次備份以來沒有玩家玩過就跳過
            # （依玩家存檔的 mtime 判斷；無法判斷時會照常備份）
            'skip_if_no_players': True,
            'retention': {
                'keep_last': 5,
                'keep_days': 14
            },
            'compression': 'zip',
            'include': [
                'world*', 'server.properties', 'ops.json',
                'whitelist.json', 'banned-players.json', 'banned-ips.json'
            ],
            'exclude': [
                'logs/**', 'crash-reports/**', 'libraries/**', 'mods/**'
            ],
            'hooks': {
                'before_backup': ['save-off', 'save-all'],
                'after_backup': ['save-on']
            }
        },
        'dns': {
            'enabled': False,
            'mode': 'cloudflare',
            'domain': '',
            'update_interval': 300,
            'srv_record': {
                'enabled': True,
                'priority': 0,
                'weight': 5
            },
            'config': {}
        },
        'features': {
            'allow_internal_backup': True,
            'allow_auto_restart': False,
            'allow_monitoring': True
        }
    }
    
    config_file = instance_path / "server.yml"
    return save_yaml(default_config, config_file)
