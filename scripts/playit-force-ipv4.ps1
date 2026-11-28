<#
.SYNOPSIS
    只讓 playit 走 IPv4，其他程式完全不受影響。

.DESCRIPTION
    背景：playit 沒有選擇 IP 版本的參數，而 Windows 預設優先 IPv6
    （前綴策略 ::/0 優先權 40 > ::ffff:0:0/96 的 35）。實測本機到 playit
    的路徑：

        IPv6  HiNet -> NTT 日本 58ms -> 跨太平洋 -> 152~159ms
        IPv4  HiNet -> PCCW          -> 60~90ms

    所有玩家的流量都共用 agent 這一條上游連線，走 IPv6 等於整條隊伍
    多繞一趟太平洋，且該路徑一有擾動就是全員同時斷線。

    本腳本建立「只作用在 playit 執行檔上」的輸出防火牆規則，封鎖
    IPv6 全域單播（2000::/3），逼 playit 退回 control.playit.gg 的 A 記錄。
    不改系統前綴策略，因此其他程式的 IPv6 一律照舊。

    ⚠ playit 1.0.10 起改為服務化架構：實際連往 edge 的是常駐服務
    playitd.exe，playit.exe 只是操作服務的 CLI。只綁 playit.exe 的規則
    會「建立成功、驗證通過」卻完全沒有作用在真正的進程上，因此本腳本
    對兩個執行檔各建一條規則（-Program 只接受單一路徑）。

    套用後會重啟 playitd 服務並檢查其實際連線是否為 IPv4；
    驗證失敗會自動移除規則。

.PARAMETER Remove
    移除規則，回到原本狀態。

.PARAMETER SkipVerify
    只建立規則，不重啟服務驗證（伺服器正在運行、不想中斷隧道時使用）。
    規則會在下次 playitd 重啟後生效。

.EXAMPLE
    # 以系統管理員身分執行
    powershell -ExecutionPolicy Bypass -File scripts\playit-force-ipv4.ps1
    powershell -ExecutionPolicy Bypass -File scripts\playit-force-ipv4.ps1 -SkipVerify
    powershell -ExecutionPolicy Bypass -File scripts\playit-force-ipv4.ps1 -Remove
#>

[CmdletBinding()]
param(
    [switch]$Remove,
    [switch]$SkipVerify,
    [string]$PlayitDir = 'C:\Program Files\playit_gg\bin'
)

$ErrorActionPreference = 'Stop'
$RulePrefix  = 'MCSF: playit force IPv4'
$IPv6Global  = '2000::/3'
$ServiceName = 'playitd'

# 需要封鎖 IPv6 的執行檔。playitd.exe 是實際連往 edge 的服務進程，
# playit.exe 是 CLI（舊版與手動模式下仍會自己連線），兩者都要涵蓋。
$Targets = @(
    @{ Exe = 'playitd.exe'; Rule = "$RulePrefix (daemon)" },
    @{ Exe = 'playit.exe';  Rule = "$RulePrefix (cli)" }
)

# ------------------------------------------------------------ 權限檢查
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error "需要系統管理員權限。請用『以系統管理員身分執行』開啟 PowerShell 後再執行。"
    exit 1
}

function Remove-Rules {
    $removed = 0
    foreach ($t in $Targets) {
        $existing = Get-NetFirewallRule -DisplayName $t.Rule -ErrorAction SilentlyContinue
        if ($existing) { $existing | Remove-NetFirewallRule; $removed++ }
    }
    # 相容：移除舊版單一規則名
    $legacy = Get-NetFirewallRule -DisplayName $RulePrefix -ErrorAction SilentlyContinue
    if ($legacy) { $legacy | Remove-NetFirewallRule; $removed++ }
    return $removed
}

function Get-PlayitdIPv6Connections {
    $proc = Get-Process -Name 'playitd' -ErrorAction SilentlyContinue
    if (-not $proc) { return $null }
    $conns = Get-NetTCPConnection -OwningProcess $proc.Id -State Established -ErrorAction SilentlyContinue
    if (-not $conns) { return @() }
    return @($conns | Where-Object { $_.RemoteAddress -match ':' })
}

# ------------------------------------------------------------ 移除模式
if ($Remove) {
    $n = Remove-Rules
    if ($n -gt 0) { Write-Output "已移除 $n 條規則，playit 恢復預設（優先 IPv6）。" }
    else { Write-Output "找不到規則『$RulePrefix』，無需移除。" }
    exit 0
}

# ------------------------------------------------------------ 前置檢查
foreach ($t in $Targets) {
    $path = Join-Path $PlayitDir $t.Exe
    if (-not (Test-Path $path)) { Write-Error "找不到執行檔: $path"; exit 1 }
}

if (-not (Get-Service -Name $ServiceName -ErrorAction SilentlyContinue)) {
    Write-Error "找不到服務『$ServiceName』。playit 可能未以服務模式安裝。"
    exit 1
}

Remove-Rules | Out-Null

# ------------------------------------------------------------ 建立規則
Write-Output "建立防火牆規則（僅作用於 playit 執行檔）..."
foreach ($t in $Targets) {
    $path = Join-Path $PlayitDir $t.Exe
    New-NetFirewallRule -DisplayName $t.Rule `
        -Description "MCSF: 封鎖 $($t.Exe) 的 IPv6 輸出，使其改走延遲較低的 IPv4 隧道路徑。不影響其他程式。" `
        -Direction Outbound -Program $path -RemoteAddress $IPv6Global `
        -Action Block -Profile Any -Enabled True | Out-Null

    # 安全檢查：確認範圍沒有被展開成「Any」（那會封鎖 playit 的所有連線）
    $filter = Get-NetFirewallRule -DisplayName $t.Rule | Get-NetFirewallAddressFilter
    $remote = @($filter.RemoteAddress)
    if ($remote -contains 'Any' -or $remote.Count -eq 0) {
        Remove-Rules | Out-Null
        Write-Error "規則範圍被展開成 'Any'（會封鎖 playit 全部連線），已自動移除。請改用系統前綴策略方案。"
        exit 1
    }
    Write-Output "  $($t.Exe): 範圍 $($remote -join ', ')"
}

if ($SkipVerify) {
    Write-Output ""
    Write-Output "已建立規則（未驗證）。下次 playitd 服務重啟後生效。"
    Write-Output "要立即生效： Restart-Service $ServiceName"
    exit 0
}

# ------------------------------------------------------------ 實際驗證
Write-Output ""
Write-Output "重啟 $ServiceName 服務並驗證是否改走 IPv4（約 30 秒）..."
Write-Output "⚠ 重啟期間隧道會短暫中斷。"

Restart-Service -Name $ServiceName -Force

$ok = $false
$sawAny = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    $v6 = Get-PlayitdIPv6Connections
    if ($null -eq $v6) { continue }          # 服務還沒起來
    $proc = Get-Process -Name 'playitd' -ErrorAction SilentlyContinue
    $all = @(Get-NetTCPConnection -OwningProcess $proc.Id -State Established -ErrorAction SilentlyContinue)
    if ($all.Count -eq 0) { continue }        # 還沒建立上游連線
    $sawAny = $true
    if ($v6.Count -eq 0) { $ok = $true; break }
}

Write-Output ""
if ($ok) {
    $proc = Get-Process -Name 'playitd' -ErrorAction SilentlyContinue
    $conns = @(Get-NetTCPConnection -OwningProcess $proc.Id -State Established -ErrorAction SilentlyContinue)
    Write-Output "成功。playitd 現在走 IPv4："
    foreach ($c in ($conns | Select-Object -First 5)) {
        Write-Output "  $($c.LocalAddress) -> $($c.RemoteAddress):$($c.RemotePort)"
    }
    Write-Output ""
    Write-Output "規則已保留。要還原請執行： -Remove"
} elseif ($sawAny) {
    $v6 = Get-PlayitdIPv6Connections
    Remove-Rules | Out-Null
    Write-Output "playitd 仍有 IPv6 連線（$($v6.Count) 條），規則未生效，已自動移除。"
    Write-Output "請改用系統前綴策略方案（netsh interface ipv6 set prefixpolicy）。"
    exit 1
} else {
    Remove-Rules | Out-Null
    Write-Output "playitd 在 30 秒內未能建立任何上游連線，規則已自動移除（已還原）。"
    Write-Output "請檢查： playit status"
    exit 1
}
