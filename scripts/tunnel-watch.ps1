<#
.SYNOPSIS
    監測 playit 隧道路徑品質，用於診斷「先延遲、再全員斷線」的問題。

.DESCRIPTION
    每秒記錄一次：
      - rtt_ms    到 playit 隧道端點的 RTT（逾時記為 -1）
      - api_conns playit 代理到 playit 雲端 API 的 TCP 連線數（穩態為 2）
      - players   playit 代理轉發給 Minecraft 的連線數（= 在線玩家連線數）
      - mc_conns  Minecraft 伺服器在遊戲埠上的連線數
      - peers     各玩家的 127.x 代理位址（可拿去 playitd.log 對出玩家名）

    集體斷線發生時，把這份 CSV 和同時間的 playitd.log 對照：

      - 斷線前數秒 RTT 飆高／逾時   -> 路徑（ISP／跨洋段）問題
      - RTT 平穩但 players 瞬間歸零 -> 對端（playit 邊緣）主動重置
      - players 緩降而 RTT 正常     -> 玩家各自離線，非事件
      - players 與 mc_conns 對不上  -> 有半開連線卡在其中一邊
      - api_conns 掉到 0            -> agent 與 playit 雲端失聯（弱訊號，見下）

    🚨 **無法**從 TCP 連線表判斷「隧道上游是否掉線」——playit 的資料面走 UDP。
       曾誤以為 `-> 69.9.190.2:43784` 是常駐上游，實測後證明那是
       playitd.log 裡的 claim_instructions.address，**每個玩家一條**，玩家一走就消失。
       只在有玩家時觀察就會得出「上游＝有玩家」的錯誤結論。

    ⚠️ playit 已服務化（playitd / playitd-service / playitd-tray），
       舊版抓 `playit.exe` 進程、以及從 runtime\playit.log 解析 tunnel_addr
       的做法都已失效，改由本檔的 server.yml 解析與 playitd* 進程比對取代。

.PARAMETER Instance
    要監測的 MCSF 實例名（servers\<name>）。省略時自動挑目前有 pid.txt 的那台。

.PARAMETER Target
    要量測的隧道端點。省略時從該實例 server.yml 的 tunnel.address 取得。

.PARAMETER McPort
    Minecraft 遊戲埠。省略時從該實例 server.properties 的 server-port 取得（預設 25565）。

.PARAMETER OutFile
    CSV 輸出路徑。省略時寫到 logs\tunnel-watch_<時間>.csv。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\tunnel-watch.ps1
    powershell -ExecutionPolicy Bypass -File scripts\tunnel-watch.ps1 -Instance dc
    powershell -ExecutionPolicy Bypass -File scripts\tunnel-watch.ps1 -Analyze logs\tunnel-watch_20260921.csv
#>

[CmdletBinding()]
param(
    [string]$Instance = '',
    [string]$Target = '',
    [int]$McPort = 0,
    [string]$OutFile = '',
    [int]$IntervalMs = 1000,
    [int]$TimeoutMs = 1000,
    [string]$Analyze = ''
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

# playit 服務化後的進程名。playitd 才是實際跑資料面的那個，
# service/tray 一併納入以防日後改名，多抓不會有副作用。
$PlayitProcNames = @('playitd', 'playitd-service', 'playitd-tray', 'playit')

# ---------------------------------------------------------------- 分析模式
if ($Analyze) {
    if (-not (Test-Path $Analyze)) { throw "找不到檔案: $Analyze" }
    $rows = Import-Csv $Analyze
    if (-not $rows) { throw "檔案沒有資料" }

    $ok = $rows | Where-Object { [int]$_.rtt_ms -ge 0 }
    $lost = @($rows | Where-Object { [int]$_.rtt_ms -lt 0 })
    $rtts = $ok | ForEach-Object { [int]$_.rtt_ms }
    $sorted = $rtts | Sort-Object
    $median = if ($sorted.Count) { $sorted[[int]($sorted.Count / 2)] } else { 0 }

    Write-Output "樣本數      : $($rows.Count)"
    Write-Output "封包遺失    : $($lost.Count)  ($([math]::Round(100.0 * $lost.Count / $rows.Count, 2))%)"
    if ($sorted.Count) {
        Write-Output "RTT 中位數  : $median ms   最小 $($sorted[0]) ms   最大 $($sorted[-1]) ms"
    }
    $apiDown = @($rows | Where-Object { [int]$_.api_conns -eq 0 })
    Write-Output "API 失聯    : $($apiDown.Count) 秒  (弱訊號 — 隧道上游走 UDP，TCP 表看不到)"

    # 找出異常時段：逾時、RTT 超過中位數兩倍、上游掉線、玩家連線驟降、兩端對不上
    Write-Output "`n=== 可疑時段 ==="
    $prev = $null
    $flagged = 0
    foreach ($r in $rows) {
        $rtt = [int]$r.rtt_ms
        $reasons = @()
        if ($rtt -lt 0) { $reasons += 'TIMEOUT' }
        elseif ($median -gt 0 -and $rtt -gt $median * 2) { $reasons += "RTT ${rtt}ms" }

        if ($prev -and [int]$prev.api_conns -gt 0 -and [int]$r.api_conns -eq 0) {
            $reasons += 'playit API 失聯'
        }
        if ($prev -and [int]$prev.players -ge 2 -and [int]$r.players -eq 0) {
            $reasons += "玩家連線 $($prev.players) -> 0"
        }
        if ([int]$r.players -ne [int]$r.mc_conns) {
            $reasons += "半開連線 players=$($r.players) mc=$($r.mc_conns)"
        }

        if ($reasons.Count) {
            Write-Output ("  {0}  {1}   {2}" -f $r.time, ($reasons -join ' | '), $r.peers)
            $flagged++
            if ($flagged -ge 200) { Write-Output '  ...(截斷)'; break }
        }
        $prev = $r
    }
    if ($flagged -eq 0) { Write-Output '  無 — 路徑全程穩定' }
    return
}

# ------------------------------------------------------------ 解析監測對象
# 沒指定實例時，挑「有 runtime\pid.txt」的那台（代表伺服器正在跑）；
# 都沒有就退而求其次取 runtime 最新的一台。
if (-not $Instance) {
    $cands = @(Get-ChildItem (Join-Path $root 'servers') -Directory -ErrorAction SilentlyContinue |
               Sort-Object LastWriteTime -Descending)
    foreach ($c in $cands) {
        if (Test-Path (Join-Path $c.FullName 'runtime\pid.txt')) { $Instance = $c.Name; break }
    }
    if (-not $Instance -and $cands.Count) { $Instance = $cands[0].Name }
}
if (-not $Instance) { throw "找不到任何實例（servers\ 底下是空的）。請用 -Instance 指定。" }

$instDir = Join-Path $root "servers\$Instance"
if (-not (Test-Path $instDir)) { throw "找不到實例: $instDir" }

# 隧道端點：以 server.yml 的 tunnel.address 為單一真相
# （playit 服務化後 runtime\playit.log 只剩「service is already running」，沒有 tunnel_addr 可解析）
if (-not $Target) {
    $yml = Join-Path $instDir 'server.yml'
    if (Test-Path $yml) {
        $inTunnel = $false
        foreach ($line in (Get-Content $yml -Encoding UTF8)) {
            if ($line -match '^tunnel:') { $inTunnel = $true; continue }
            if ($inTunnel -and $line -match '^\S') { break }   # 離開 tunnel 區塊
            if ($inTunnel -and $line -match '^\s+address:\s*(\S+)\s*$') {
                $Target = $matches[1].Trim("'", '"')
                break
            }
        }
    }
}
if (-not $Target) {
    throw "無法從 servers\$Instance\server.yml 取得 tunnel.address。請用 -Target 指定。"
}

# 遊戲埠：server.properties 為準
if ($McPort -le 0) {
    $props = Join-Path $instDir 'server\server.properties'
    if (Test-Path $props) {
        $m = Select-String -Path $props -Pattern '^server-port=(\d+)' -List
        if ($m) { $McPort = [int]$m.Matches[0].Groups[1].Value }
    }
}
if ($McPort -le 0) { $McPort = 25565 }

if (-not $OutFile) {
    $dir = Join-Path $root 'logs'
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
    $OutFile = Join-Path $dir ("tunnel-watch_{0:yyyyMMdd_HHmmss}.csv" -f (Get-Date))
}

# 端點先解析成 IP，之後每輪重用；ICMP 不通時改用 TCP 連線耗時當 RTT
$targetIp = $Target
try {
    $resolved = [System.Net.Dns]::GetHostAddresses($Target) |
                Where-Object { $_.AddressFamily -eq 'InterNetwork' } |
                Select-Object -First 1
    if ($resolved) { $targetIp = $resolved.IPAddressToString }
} catch { }

Write-Output "實例    : $Instance"
Write-Output "隧道端點: $Target ($targetIp)"
Write-Output "遊戲埠  : $McPort"
Write-Output "輸出    : $OutFile"
Write-Output "按 Ctrl+C 停止`n"

'time,rtt_ms,api_conns,players,mc_conns,peers' | Out-File -FilePath $OutFile -Encoding utf8

$ping = New-Object System.Net.NetworkInformation.Ping
$buffer = New-Object byte[] 32

while ($true) {
    $t0 = Get-Date

    # ---- RTT：先試 ICMP，被過濾時退回 TCP 連線耗時
    $rtt = -1
    try {
        $reply = $ping.Send($targetIp, $TimeoutMs, $buffer)
        if ($reply.Status -eq 'Success') { $rtt = [int]$reply.RoundtripTime }
    } catch { $rtt = -1 }
    if ($rtt -lt 0) {
        try {
            $sw = [System.Diagnostics.Stopwatch]::StartNew()
            $tcp = New-Object System.Net.Sockets.TcpClient
            $ar = $tcp.BeginConnect($targetIp, $McPort, $null, $null)
            if ($ar.AsyncWaitHandle.WaitOne($TimeoutMs, $false) -and $tcp.Connected) {
                $rtt = [int]$sw.ElapsedMilliseconds
            }
            $tcp.Close()
        } catch { }
    }

    # ---- 連線狀態
    # playit 的資料面長這樣（實測）：
    #   127.<x>:<port> -> 127.0.0.1:25565   每個玩家一條，來源是 playit 配發的假 IP
    #   192.168.x.x:<port> -> <playit 雲端>  上游控制連線，掉了就是全員斷線
    #   192.168.x.x:<port> -> <CDN>:443      API 呼叫，噪音，要排除
    # 📌 舊版把「RemoteAddress 是 127.0.0.1」當噪音排掉，正好把玩家連線全濾光了。
    $apiConns = 0; $players = 0; $mcConns = 0; $peers = ''
    try {
        $playitPids = @(Get-Process -Name $PlayitProcNames -ErrorAction SilentlyContinue |
                        Select-Object -Expand Id)
        $javaPids   = @(Get-Process -Name 'java', 'javaw' -ErrorAction SilentlyContinue |
                        Select-Object -Expand Id)
        $conns = @(Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue)

        $pc = @($conns | Where-Object { $playitPids -contains $_.OwningProcess })

        $fwd = @($pc | Where-Object {
            $_.RemotePort -eq $McPort -and
            ($_.RemoteAddress -like '127.*' -or $_.RemoteAddress -eq '::1')
        })
        $players = $fwd.Count
        $peers = (($fwd | Group-Object LocalAddress |
                   ForEach-Object { "$($_.Name)x$($_.Count)" }) -join ' ')

        # 🚨 playit 的資料面上游走 UDP，TCP 表裡看不到，**無法**從 TCP 判斷隧道是否掉線。
        #    這裡只數到 playit 雲端 API 的 TCP 連線（:443）：agent 與雲端完全失聯時會掉到 0，
        #    算是弱訊號，不要當成「隧道活著」的證明。
        #    ⚠️ 別把 `-> 69.9.190.2:43784` 當常駐上游 —— 那是 playitd.log 裡的
        #       claim_instructions.address，**每個玩家一條**，玩家一走就消失。
        $apiConns = @($pc | Where-Object {
            $_.RemoteAddress -notlike '127.*' -and $_.RemoteAddress -ne '::1' -and
            $_.RemotePort -eq 443
        }).Count

        $mcConns = @($conns | Where-Object {
            $javaPids -contains $_.OwningProcess -and $_.LocalPort -eq $McPort
        }).Count
    } catch { }

    '{0:yyyy-MM-dd HH:mm:ss},{1},{2},{3},{4},"{5}"' -f $t0, $rtt, $apiConns, $players, $mcConns, $peers |
        Out-File -FilePath $OutFile -Encoding utf8 -Append

    $elapsed = ((Get-Date) - $t0).TotalMilliseconds
    $sleep = $IntervalMs - $elapsed
    if ($sleep -gt 0) { Start-Sleep -Milliseconds ([int]$sleep) }
}
