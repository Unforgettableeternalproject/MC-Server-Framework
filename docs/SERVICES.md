# 附加服務（Services）

處理「由 mod 在 Minecraft 伺服器進程內額外綁定一個 port」的功能。最典型的是
語音聊天——Simple Voice Chat 會在 MC 伺服器進程裡另外綁一個 **UDP 24454**，
獨立於遊戲本身的 TCP 25565。

## 先釐清一個常見誤解

**語音聊天不是另一個伺服器進程。** 它跑在 Minecraft 伺服器裡面，跟著一起啟動、
一起關閉。真正需要「另外開一個」的是**隧道**——因為語音走 UDP，而遊戲走 TCP，
兩者無法共用同一條隧道。

所以 MCSF **不啟動也不停止**附加服務，職責只有三件：

| 職責 | 做什麼 | 由誰觸發 |
|---|---|---|
| **驗證** | 宣告的 port 是否真的在監聽、隧道位址能否解析 | `service check` |
| **同步** | 以 `server.yml` 為單一真相，寫回 mod 自己的設定檔 | 伺服器啟動前自動、或 `service sync` |
| **顯示** | 整理玩家該用的連線位址 | `status`、`service list` |

## 設定格式

```yaml
services:
  - name: voicechat
    type: simple-voice-chat    # 已知類型才會做設定檔比對與同步
    enabled: true
    description: Simple Voice Chat 語音聊天
    protocol: udp              # udp / tcp
    port: 24454                # 本機綁定的 port
    bind_address: ''           # 留空 = 沿用 server.properties 的 server-ip
    sync_config: true          # 啟動前自動寫回 mod 設定檔
    # config_file: config/voicechat/voicechat-server.properties  # 覆寫預設路徑
    tunnel:
      enabled: true
      address: schmidt-chew.tun.ply.gg   # 隧道主機名
      port: 6601                         # 隧道對外 port（通常 ≠ 本機 port）
```

### 欄位說明

| 欄位 | 預設 | 說明 |
|---|---|---|
| `name` | **必填** | 服務識別名稱，顯示與訊息都用它 |
| `type` | `generic` | 已知類型見下表；其他值只檢查 port，不碰設定檔 |
| `enabled` | `true` | 停用的服務仍會被格式驗證（避免留下壞設定沒人發現） |
| `protocol` | `udp` | 只接受 `udp` / `tcp` |
| `port` | `0` | 1–65535，不可與其他服務或 RCON 同協定同號 |
| `bind_address` | `''` | 留空代表沿用 `server.properties` 的 `server-ip` |
| `sync_config` | `true` | 是否讓 MCSF 寫回 mod 設定檔；只對已知類型生效 |
| `config_file` | 依類型 | mod 設定檔路徑，相對於 server 根目錄 |
| `tunnel.enabled` | `false` | 啟用時 `tunnel.address` 為必填 |
| `tunnel.address` | `None` | 隧道主機名 |
| `tunnel.port` | `None` | 隧道對外 port；省略則只用主機名 |

### 已知類型

只收錄**實際確認過設定檔與欄位名**的類型。未收錄的類型一律當 `generic`
處理——只檢查 port 監聽，不做設定檔比對與同步。

> 🔑 這是刻意的設計。拿猜測的欄位名去比對會產生假警告，去寫入更可能改壞設定。
> 寧可少做一項檢查。

| type | 設定檔 | 同步的欄位 |
|---|---|---|
| `simple-voice-chat` | `config/voicechat/voicechat-server.properties` | `port`、`bind_address`、`voice_host` |

要新增類型，在 `app/core/service_manager.py` 的 `KNOWN_SERVICE_TYPES`
加一筆，並**先實際打開該 mod 的設定檔確認欄位名**。

## 指令

```bash
# 列出附加服務與玩家連線位址
python -m app.main service list dc

# 檢查：設定一致性、端口監聽、隧道位址解析
python -m app.main service check dc

# 同步設定到 mod 設定檔（先看會改什麼）
python -m app.main service sync dc --dry-run
python -m app.main service sync dc

# status 也會顯示附加服務
python -m app.main status dc
```

## 走隧道時的關鍵：對外位址

這是最容易漏、而且漏了就是「語音完全不通」的一項。

Simple Voice Chat 的 `voice_host` 是**告訴客戶端該連哪裡**。留空時客戶端會
自己推測——用 Minecraft 伺服器的位址加上語音 port。

**走隧道時這個推測一定錯**，因為隧道的 UDP 對外位址與遊戲那條完全不同：

```
遊戲   TCP  jakarta-wisconsin.tun.ply.gg:25565   → 147.185.221.213
語音   UDP  schmidt-chew.tun.ply.gg:6601         → 147.185.221.214
```

`sync_config: true` 時 MCSF 會在啟動前自動把 `tunnel` 的位址寫進 `voice_host`，
所以**只要維護 `server.yml` 一處即可**。

## 同步的行為細節

- **逐行改寫，不整檔重寫。** mod 設定檔裡的註解是作者寫的說明（例如 Simple
  Voice Chat 對 `port=-1` 的警告），整檔重寫會全部抹掉。同步只改目標那一行，
  註解、空行、換行風格（CRLF/LF）全部保留。
- **只改真正不同的鍵。** 沒有差異時完全不動檔案，也不會產生備份——避免每次
  啟動都無謂寫入磁碟或刷掉上一份備份。
- **改動前備份。** 原檔存為 `<檔名>.mcsf.bak`。
- **只同步能從 `server.yml` 明確推導的欄位。** 隧道停用時不碰 `voice_host`，
  因為那時沒有足以填入的資訊，留給使用者自行處理。
- 🚨 **mod 只在啟動時讀設定檔。** 對運行中的伺服器同步**不會立即生效**，
  必須重啟。這也是為什麼自動同步安排在 `launcher.start()` **之前**。
- 同步失敗不阻擋啟動。語音不通是缺陷，但不該因此讓整台伺服器起不來。

## 驗證會抓出什麼

`service check` 與啟動時的自動檢查涵蓋：

- `server.yml` 自身的結構問題：port 超出範圍、同協定 port 互撞、撞到 RCON、
  protocol 非法、隧道啟用卻沒填 `address`
- port 宣告與 mod 設定檔不一致
- `port=-1`（Simple Voice Chat 用它表示沿用 MC 伺服器的 port，官方明確不建議，
  會與 server query 的 UDP 撞車）
- 隧道啟用但 `voice_host` 是空的，或與 `server.yml` 不一致
- 隧道**停用**但 mod 仍設著 `voice_host`（玩家會被導向一個過期位址）
- 隧道主機名無法解析
- port 是否真的在監聽

### ⚠️ 「無法判斷」不等於「沒有監聽」

查詢連線表需要權限，`psutil` 可能丟 `AccessDenied`。這種情況一律回報
「無法判斷」而非「沒有監聽」——後者是完全不同的結論，混為一談會讓人去追一個
不存在的問題。

## 新增一個語音服務的完整流程

1. **確認 mod 用哪個 port。** 打開它的設定檔看，不要憑印象。
   Simple Voice Chat 在 `config/voicechat/voicechat-server.properties`。
2. **在隧道服務商的控制台建立對應協定的隧道。** playit 的 CLI 沒有隧道管理
   指令（只有 `start`/`stop`/`status`/`claim`），必須走網頁控制台。語音要
   **UDP** 隧道，指向本機的語音 port。
3. **把拿到的對外位址填進 `server.yml` 的 `tunnel`。**
4. **`service check`** 確認沒有問題。
5. **`service sync --dry-run`** 看會改什麼，再實際套用（或直接啟動，會自動同步）。
6. **重啟伺服器**讓 mod 讀到新設定。
7. 請玩家實際測一次語音——設定一致不代表 UDP 路徑真的通。

## 相關

- `app/models/server_config.py` — `ServiceConfig` / `ServiceTunnelConfig` 與驗證
- `app/core/service_manager.py` — 驗證、同步、狀態彙整、已知類型表
- `app/utils/yaml_loader.py` — `_parse_services()`，逐欄檢查以產生可讀的錯誤
- `templates/default_server.yml` — 新實例的註解範例
