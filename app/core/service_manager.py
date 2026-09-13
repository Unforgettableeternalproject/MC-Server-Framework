"""
附加服務管理器

處理「由 mod 在 Minecraft 伺服器進程內額外綁定一個 port」的功能，
最典型的是語音聊天（Simple Voice Chat 綁 UDP 24454）。

🔑 這類服務不是獨立進程，生命週期跟著 Minecraft 伺服器，所以本模組
**不啟動也不停止任何東西**，職責有四件：

  1. 驗證：宣告的 port 是否真的在監聽
  2. 比對：server.yml 的宣告與 mod 自己的設定檔是否一致
  3. 同步：以 server.yml 為單一真相，把設定寫回 mod 的設定檔
  4. 顯示：整理出玩家實際該用的連線位址

⚠️ 隧道由 playit 網頁控制台建立（playit CLI 沒有隧道管理指令），
本模組只讀取 server.yml 記錄的對外位址，不會去建立或修改隧道。

⚠️ mod 只在啟動時讀設定檔，所以同步必須在伺服器啟動**之前**做；
對運行中的伺服器改檔案不會生效。
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import psutil

from ..models.server_config import ServerInstanceConfig, ServiceConfig


# 已知服務類型的設定檔位置與欄位對照
#
# 只收錄「實際確認過設定檔與欄位名」的類型。未收錄的類型一律當成
# generic 處理——只檢查 port 監聽，不做設定檔比對與同步。寧可少做一項
# 檢查，也不要拿猜測的欄位名去比對或寫入，那會產生假警告甚至改壞設定。
KNOWN_SERVICE_TYPES: Dict[str, Dict[str, Any]] = {
    'simple-voice-chat': {
        'display_name': 'Simple Voice Chat',
        'config_file': 'config/voicechat/voicechat-server.properties',
        'format': 'properties',
        'default_port': 24454,
        'default_protocol': 'udp',
        # server.yml 的概念欄位 -> mod 設定檔的鍵名
        'field_map': {
            'port': 'port',
            'bind_address': 'bind_address',
            'tunnel_endpoint': 'voice_host',
        },
        'endpoint_hint': (
            "voice_host 空白時客戶端會自行推測語音位址（用 Minecraft 伺服器的位址 "
            "加上語音 port），走隧道時一定會推測錯誤"
        ),
    },
}

# 同步時原始設定檔的備份後綴
BACKUP_SUFFIX = '.mcsf.bak'


def _read_properties(path: Path) -> Optional[Dict[str, str]]:
    """讀取 .properties 檔

    Returns:
        鍵值字典；檔案不存在或讀取失敗時回傳 None
    """
    try:
        if not path.exists():
            return None

        result: Dict[str, str] = {}
        with open(path, 'r', encoding='utf-8') as f:
            for line in f:
                stripped = line.strip()
                if not stripped or stripped.startswith('#') or stripped.startswith('!'):
                    continue
                if '=' not in stripped:
                    continue
                key, _, value = stripped.partition('=')
                result[key.strip()] = value.strip()
        return result
    except OSError:
        return None


def _write_properties(path: Path, updates: Dict[str, str]) -> Tuple[bool, Optional[str]]:
    """就地更新 .properties 的指定鍵

    刻意逐行改寫而不是整檔重寫：這些設定檔裡的註解是 mod 作者寫的說明
    （例如 Simple Voice Chat 對 port=-1 的警告），整檔重寫會把它們全部
    抹掉，之後沒人看得懂那些欄位的意義。

    Args:
        path: 設定檔路徑
        updates: 要寫入的鍵值（值一律轉成字串）

    Returns:
        (是否成功, 錯誤訊息)
    """
    try:
        original = path.read_text(encoding='utf-8')
    except OSError as e:
        return False, f"讀取失敗: {e}"

    # 保留原本的換行風格，避免整檔 diff
    newline = '\r\n' if '\r\n' in original else '\n'
    lines = original.splitlines()

    remaining = dict(updates)
    output: List[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith('#') and not stripped.startswith('!') and '=' in stripped:
            key = stripped.partition('=')[0].strip()
            if key in remaining:
                output.append(f"{key}={remaining.pop(key)}")
                continue
        output.append(line)

    # 原檔沒有的鍵補在最後
    for key, value in remaining.items():
        output.append(f"{key}={value}")

    try:
        # 先備份原檔，改壞了還能還原
        backup = path.with_name(path.name + BACKUP_SUFFIX)
        backup.write_text(original, encoding='utf-8', newline='')

        path.write_text(newline.join(output) + newline, encoding='utf-8', newline='')
        return True, None
    except OSError as e:
        return False, f"寫入失敗: {e}"


class ServiceManager:
    """附加服務的驗證、同步與資訊彙整"""

    def __init__(self, config: ServerInstanceConfig):
        """
        Args:
            config: 伺服器實例設定
        """
        self.config = config

    # ------------------------------------------------------------------
    # 服務清單
    # ------------------------------------------------------------------

    def is_enabled(self) -> bool:
        """是否有任何啟用中的附加服務"""
        return len(self.config.enabled_services) > 0

    def get_type_spec(self, service: ServiceConfig) -> Dict[str, Any]:
        """取得服務類型的內建規格（未知類型回傳空字典）"""
        return KNOWN_SERVICE_TYPES.get(service.type, {})

    def get_config_file_path(self, service: ServiceConfig) -> Optional[Path]:
        """取得該服務的 mod 設定檔完整路徑

        優先使用 server.yml 明寫的 config_file，其次套用已知類型的預設路徑。
        兩者都沒有時回傳 None（代表不做設定檔比對與同步）。
        """
        server_path = self.config.server_path
        if not server_path:
            return None

        relative = service.config_file or self.get_type_spec(service).get('config_file')
        if not relative:
            return None

        return server_path / relative

    # ------------------------------------------------------------------
    # port 監聽偵測
    # ------------------------------------------------------------------

    def _get_listening_ports(self, protocol: str) -> Optional[set]:
        """取得目前正在監聽的 port 集合

        Returns:
            port 集合；無權限或查詢失敗時回傳 None。
            ⚠️ None 代表「無法判斷」，與「沒有監聽」是不同的結論，
            呼叫端不可把它當成失敗。
        """
        kind = 'udp' if protocol == 'udp' else 'tcp'
        try:
            connections = psutil.net_connections(kind=kind)
        except (psutil.AccessDenied, PermissionError, OSError):
            return None

        ports = set()
        for conn in connections:
            if not conn.laddr:
                continue
            # UDP 沒有連線狀態，有本地位址就算在監聽
            if kind == 'tcp' and conn.status != psutil.CONN_LISTEN:
                continue
            ports.add(conn.laddr.port)
        return ports

    # ------------------------------------------------------------------
    # 狀態彙整
    # ------------------------------------------------------------------

    def get_status(self, check_listening: bool = True) -> List[Dict[str, Any]]:
        """取得所有啟用中附加服務的狀態

        Args:
            check_listening: 是否偵測 port 監聽狀態（伺服器未運行時沒必要）

        Returns:
            每個服務一個字典，含 listening / warnings / endpoint 等資訊
        """
        results: List[Dict[str, Any]] = []

        # 同一協定只查一次，避免逐服務重複掃描整張連線表
        listening_cache: Dict[str, Optional[set]] = {}

        for service in self.config.enabled_services:
            protocol = (service.protocol or 'udp').lower()

            listening: Optional[bool] = None
            if check_listening:
                if protocol not in listening_cache:
                    listening_cache[protocol] = self._get_listening_ports(protocol)
                ports = listening_cache[protocol]
                listening = (service.port in ports) if ports is not None else None

            spec = self.get_type_spec(service)

            results.append({
                'name': service.name,
                'type': service.type,
                'display_name': spec.get('display_name', service.type),
                'known_type': bool(spec),
                'protocol': protocol,
                'port': service.port,
                'bind_address': service.bind_address,
                'description': service.description,
                'listening': listening,
                'tunnel_enabled': service.tunnel.enabled,
                'tunnel_endpoint': service.tunnel.endpoint,
                'player_endpoint': self.get_player_endpoint(service),
                'sync_config': service.sync_config,
                'config_file': str(self.get_config_file_path(service) or ''),
                'warnings': self.check_service(service),
            })

        return results

    def get_player_endpoint(self, service: ServiceConfig) -> Optional[str]:
        """取得玩家實際該用的連線位址

        走隧道時是隧道的對外位址；沒走隧道則無法從設定推斷對外位址
        （那取決於 DNS 或當下的公網 IP），回傳 None 由呼叫端決定顯示方式。
        """
        if service.tunnel.enabled:
            return service.tunnel.endpoint
        return None

    # ------------------------------------------------------------------
    # 一致性比對
    # ------------------------------------------------------------------

    def _get_desired_values(self, service: ServiceConfig) -> Dict[str, str]:
        """算出 mod 設定檔「應該」長什麼樣（鍵名已對應到 mod 的鍵）

        只包含能從 server.yml 明確推導的欄位。隧道停用時不碰對外位址欄位，
        因為那時 server.yml 沒有足以填入的資訊，寧可留給使用者自己處理。
        """
        spec = self.get_type_spec(service)
        field_map = spec.get('field_map', {})
        desired: Dict[str, str] = {}

        if 'port' in field_map:
            desired[field_map['port']] = str(service.port)

        if 'bind_address' in field_map:
            desired[field_map['bind_address']] = service.bind_address or ''

        endpoint_key = field_map.get('tunnel_endpoint')
        if endpoint_key and service.tunnel.enabled and service.tunnel.endpoint:
            desired[endpoint_key] = service.tunnel.endpoint

        return desired

    def check_service(self, service: ServiceConfig) -> List[str]:
        """比對單一服務的 server.yml 宣告與 mod 設定檔

        Returns:
            警告訊息清單（空清單代表一致或無從比對）
        """
        warnings: List[str] = []

        spec = self.get_type_spec(service)
        config_path = self.get_config_file_path(service)

        # 未知類型或沒有設定檔可比對 —— 不是錯誤，只是少一項檢查
        if not config_path or spec.get('format') != 'properties':
            return warnings

        props = _read_properties(config_path)
        if props is None:
            warnings.append(
                f"找不到或無法讀取設定檔（預期路徑: {config_path}）"
            )
            return warnings

        field_map = spec.get('field_map', {})

        # 1) port 一致性
        port_key = field_map.get('port')
        if port_key and port_key in props:
            raw = props[port_key]
            try:
                mod_port = int(raw)
            except ValueError:
                warnings.append(f"{config_path.name} 的 {port_key} 不是數字: {raw!r}")
            else:
                # Simple Voice Chat 用 -1 表示沿用 Minecraft 伺服器的 port，
                # 官方註解明確不建議（會與 server query 的 UDP 撞車而可能當機）
                if mod_port == -1:
                    warnings.append(
                        f"{config_path.name} 的 {port_key}=-1（沿用 Minecraft 伺服器 port），"
                        f"官方不建議這樣設定；server.yml 宣告的是 {service.port}"
                    )
                elif mod_port != service.port:
                    warnings.append(
                        f"port 不一致: server.yml 宣告 {service.port}，"
                        f"但 {config_path.name} 是 {mod_port}"
                    )

        # 2) bind_address 一致性（兩邊都留空是正常狀態，不必提醒）
        bind_key = field_map.get('bind_address')
        if bind_key and bind_key in props:
            mod_bind = props[bind_key]
            if (mod_bind or '') != (service.bind_address or ''):
                warnings.append(
                    f"bind_address 不一致: server.yml 是 {service.bind_address or '（空）'}，"
                    f"但 {config_path.name} 是 {mod_bind or '（空）'}"
                )

        # 3) 對外位址 —— 走隧道時這一項最關鍵，漏填語音就是不通
        endpoint_key = field_map.get('tunnel_endpoint')
        if endpoint_key:
            mod_endpoint = props.get(endpoint_key, '')
            expected = service.tunnel.endpoint

            if service.tunnel.enabled and expected:
                if not mod_endpoint:
                    hint = spec.get('endpoint_hint', '')
                    warnings.append(
                        f"{config_path.name} 的 {endpoint_key} 是空的，應填 {expected}"
                        + (f"（{hint}）" if hint else "")
                    )
                elif mod_endpoint != expected:
                    warnings.append(
                        f"{endpoint_key} 不一致: server.yml 的隧道是 {expected}，"
                        f"但 {config_path.name} 是 {mod_endpoint}"
                    )
            elif not service.tunnel.enabled and mod_endpoint:
                warnings.append(
                    f"{config_path.name} 設了 {endpoint_key}={mod_endpoint}，"
                    f"但 server.yml 的隧道是停用的——玩家仍會被導向這個位址"
                )

        return warnings

    def check_all(self) -> List[str]:
        """比對所有啟用中的服務

        Returns:
            警告訊息清單，每則前面標上服務名稱
        """
        warnings: List[str] = []
        for service in self.config.enabled_services:
            for message in self.check_service(service):
                warnings.append(f"[{service.name}] {message}")
        return warnings

    # ------------------------------------------------------------------
    # 同步（以 server.yml 為單一真相寫回 mod 設定檔）
    # ------------------------------------------------------------------

    def sync_service(
        self, service: ServiceConfig, dry_run: bool = False
    ) -> Dict[str, Any]:
        """把 server.yml 的宣告同步到 mod 設定檔

        只改真正不同的鍵，沒有差異時完全不動檔案（也不會產生備份），
        這樣每次啟動不會無謂地寫入磁碟或刷掉上一份備份。

        Args:
            service: 要同步的服務
            dry_run: 只計算差異不實際寫入

        Returns:
            {
                'name': 服務名稱,
                'applicable': 是否支援同步,
                'changed': 實際變更的項目清單 [(鍵, 舊值, 新值)],
                'error': 錯誤訊息或 None,
                'config_file': 設定檔路徑,
            }
        """
        result: Dict[str, Any] = {
            'name': service.name,
            'applicable': False,
            'changed': [],
            'error': None,
            'config_file': None,
        }

        if not service.sync_config:
            return result

        spec = self.get_type_spec(service)
        config_path = self.get_config_file_path(service)

        # 未知類型沒有可靠的欄位對照，不做寫入
        if not config_path or spec.get('format') != 'properties' or not spec.get('field_map'):
            return result

        result['applicable'] = True
        result['config_file'] = str(config_path)

        props = _read_properties(config_path)
        if props is None:
            result['error'] = f"找不到或無法讀取設定檔: {config_path}"
            return result

        desired = self._get_desired_values(service)

        updates: Dict[str, str] = {}
        for key, value in desired.items():
            current = props.get(key)
            if current is None or current != value:
                updates[key] = value
                result['changed'].append((key, current if current is not None else '（缺少）', value))

        if not updates or dry_run:
            return result

        ok, error = _write_properties(config_path, updates)
        if not ok:
            result['error'] = error
            result['changed'] = []

        return result

    def sync_all(self, dry_run: bool = False) -> List[Dict[str, Any]]:
        """同步所有啟用中且開啟 sync_config 的服務

        Args:
            dry_run: 只計算差異不實際寫入

        Returns:
            每個可同步服務一筆結果（不支援同步的服務不列入）
        """
        results = []
        for service in self.config.enabled_services:
            outcome = self.sync_service(service, dry_run=dry_run)
            if outcome['applicable'] or outcome['error']:
                results.append(outcome)
        return results
