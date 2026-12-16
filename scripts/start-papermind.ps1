<#
.SYNOPSIS
    PaperMind 一键启动（Windows / PowerShell 5.1）

.DESCRIPTION
    做五件事，每件都可单独跑：
      1. 确认 Docker Desktop 在跑（没跑就拉起来，并等引擎就绪）
      2. docker compose up -d 起 5 个容器
      3. 等 5 个容器变 healthy
      4. 自检四处结构，缺了就补跑幂等迁移（都在仓库 scripts\ 下）：
         · users 表            → migrate-users-1.1.0.sql（否则注册/登录 500）
         · chunks.reading_order → 就地 ALTER（否则双栏阅读顺序永远不落库，且不报错）
         · RC 四表 + papers.kb_id → migrate-rc-1.4.0.sql
         · chunk_block 子表    → migrate-rc-1.4.0.sql 第 8 节（契约 1.4.0 新增，#161 用）
         · weekly_report 表    → migrate-rc-1.4.0.sql 第 9 节（契约 1.4.3 补建，#154 周报落库用）
      5. 自检：8081 → backend 链路、端口收敛、对外探活

.EXAMPLE
    .\start-papermind.ps1
    默认：起服务 + 自检

.EXAMPLE
    .\start-papermind.ps1 -Build
    代码改了才需要：重建镜像后起服务

.EXAMPLE
    .\start-papermind.ps1 -Status
    只看状态，不动任何容器

.EXAMPLE
    .\start-papermind.ps1 -Down
    停容器，数据卷保留

.EXAMPLE
    .\start-papermind.ps1 -Logs
    跟后端日志（Ctrl+C 退出，不影响容器）
#>
[CmdletBinding()]
param(
    [switch] $Build,
    [switch] $Down,
    [switch] $Status,
    [switch] $Logs,
    [string] $Repo = '',
    [int]    $TimeoutSeconds = 300
)

$ErrorActionPreference = 'Continue'

# $PSScriptRoot 在 -File 调用时绑定参数阶段可能为空，放到脚本体里兜底。
if ([string]::IsNullOrWhiteSpace($Repo)) {
    if ($PSScriptRoot) { $Repo = Split-Path $PSScriptRoot -Parent }
    else { $Repo = (Get-Location).Path }
}

function Step($m) { Write-Host "🔄 $m" -ForegroundColor Cyan }
function Ok($m)   { Write-Host "✅ $m" -ForegroundColor Green }
function Warn($m) { Write-Host "⚠️  $m" -ForegroundColor Yellow }
function Err($m)  { Write-Host "❌ $m" -ForegroundColor Red }

# ---------------------------------------------------------------- 0. 前置检查
if (-not (Test-Path $Repo)) {
    Err "找不到项目目录：$Repo"
    Write-Host "   用 -Repo 指定 PaperMind 的实际路径" -ForegroundColor Gray
    exit 1
}
Set-Location $Repo
Ok "项目目录 $Repo"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Err "docker 命令不存在，请确认 Docker Desktop 已安装"
    exit 1
}

# ---------------------------------------------------------------- 1. 引擎
function Test-Engine {
    # 用 cmd 包一层：docker 往 stderr 写东西时不会把脚本打断
    cmd /c "docker info >nul 2>&1"
    return ($LASTEXITCODE -eq 0)
}

function Start-Engine {
    if (Test-Engine) { Ok 'Docker 引擎已在运行'; return $true }

    $exe = 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
    if (-not (Test-Path $exe)) {
        Err "没找到 Docker Desktop：$exe"
        return $false
    }

    Step 'Docker 引擎未运行，正在拉起 Docker Desktop（首次约 30-60 秒）'
    Start-Process $exe | Out-Null

    $waited = 0
    while ($waited -lt $TimeoutSeconds) {
        Start-Sleep -Seconds 5
        $waited += 5
        if (Test-Engine) { Ok "引擎就绪（等了 ${waited} 秒）"; return $true }
        Write-Host "   …等待引擎 ${waited}s" -ForegroundColor DarkGray
    }
    Err "等了 ${TimeoutSeconds} 秒引擎仍未就绪。手动开一下 Docker Desktop 再重试"
    return $false
}

# ---------------------------------------------------------------- -Status 分支
if ($Status) {
    Write-Host ''
    Step '容器状态'
    docker compose ps
    Write-Host ''
    Step '接口探活'
    foreach ($u in @('http://localhost:8081/', 'http://localhost:8081/api/papers')) {
        $code = (curl.exe -s -o NUL -w "%{http_code}" --max-time 10 $u)
        if ($code -eq '200') { Ok "$u  →  $code" } else { Warn "$u  →  $code" }
    }
    exit 0
}

# ---------------------------------------------------------------- -Logs 分支
if ($Logs) {
    Step '跟随后端日志（Ctrl+C 退出）'
    docker compose logs -f backend
    exit 0
}

if (-not (Start-Engine)) { exit 1 }

# ---------------------------------------------------------------- 2. 停
if ($Down) {
    Step '停止容器（数据卷保留，不会丢论文）'
    docker compose down
    Ok '已停止。下次启动直接跑本脚本即可'
    exit 0
}

# ---------------------------------------------------------------- 3. 起
if ($Build) {
    Step '重建镜像并启动（代码改动后才需要，约 2-5 分钟）'
    $upOut = docker compose up -d --build 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { Write-Host $upOut; Err '构建或启动失败，见上面输出'; exit 1 }
} else {
    Step '启动容器'
    # docker compose 会把进度写 stderr，直接输出会被 PS 5.1 当成 ErrorRecord 整段染红，先吞掉
    $upOut = docker compose up -d 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { Write-Host $upOut; Err '启动失败，见上面输出'; exit 1 }
}
Ok '容器已拉起'

# ---------------------------------------------------------------- 4. 等 healthy
Step '等待 5 个容器 healthy'
$want = @('papermind-postgres', 'papermind-redis', 'papermind-ai', 'papermind-backend', 'papermind-frontend')
$waited = 0
$allHealthy = $false
while ($waited -lt $TimeoutSeconds) {
    $lines = @(docker ps --format '{{.Names}}|{{.Status}}' 2>$null)
    $unhealthy = @()
    foreach ($n in $want) {
        $line = $lines | Where-Object { $_ -like "$n|*" } | Select-Object -First 1
        if (-not $line) { $unhealthy += "$n(未运行)"; continue }
        if ($line -notlike '*healthy*') { $unhealthy += $n }
    }
    if ($unhealthy.Count -eq 0) { $allHealthy = $true; break }
    Start-Sleep -Seconds 5
    $waited += 5
    if ($waited % 15 -eq 0) { Write-Host "   仍在等：$($unhealthy -join ', ')  (${waited}s)" -ForegroundColor DarkGray }
}

Write-Host ''
docker compose ps
Write-Host ''

if (-not $allHealthy) {
    Warn "等 ${TimeoutSeconds} 秒仍有容器未 healthy，最近日志："
    docker compose logs --tail 40 backend
    exit 1
}
Ok '5 个容器全部 healthy'

# ---------------------------------------------------------------- 5. 自检：nginx → backend 链路
# 血泪教训（2026-11-29 单栏回归走查）：nginx 的 proxy_pass 只在启动时解析一次并缓存 IP。
# 若 backend 容器在 frontend 之后重建，8081 会整站 502，而容器内直连 backend 却完全正常。
# 这里起完主动探一次，不通就重启 frontend 再探。
Step '自检 8081 → backend 链路（nginx 反代）'
$bad = 0
function Get-ApiCode {
    return (curl.exe -s -o NUL -w "%{http_code}" --max-time 10 'http://localhost:8081/api/papers')
}
$apiCode = Get-ApiCode
if ($apiCode -ne '200') {
    Warn "8081/api/papers 返回 $apiCode —— nginx 多半缓存了旧 backend IP，重启 frontend 后重试"
    docker compose restart frontend 2>&1 | Out-Null
    Start-Sleep -Seconds 8
    $apiCode = Get-ApiCode
}
if ($apiCode -eq '200') {
    Ok '8081 → backend 正常'
} else {
    Err "8081 → backend 仍不通（$apiCode），后端可能没起来，看日志：docker compose logs backend"
    $bad++
}

# ---------------------------------------------------------------- 6. 自检：users 表
# BUG-028 的教训：03-数据库表结构.sql 只在空数据目录时执行，
# 存量库必须单独跑一次迁移，否则注册/登录会 500。
Step '自检 users 表（多用户隔离的前置）'
$hasUsers = (docker compose exec -T postgres psql -U papermind -d papermind -tAc "select to_regclass('public.users') is not null;" 2>$null)
if ($hasUsers -match 't') {
    Ok 'users 表已存在，跳过迁移'
} else {
    Warn 'users 表不存在 → 补跑幂等迁移 scripts\migrate-users-1.1.0.sql'
    Get-Content (Join-Path $Repo 'scripts\migrate-users-1.1.0.sql') -Raw -Encoding UTF8 |
        docker compose exec -T postgres psql -U papermind -d papermind
    $hasUsers = (docker compose exec -T postgres psql -U papermind -d papermind -tAc "select to_regclass('public.users') is not null;" 2>$null)
    if ($hasUsers -match 't') { Ok '迁移完成，users 表已建' } else { Err '迁移失败，请手动检查'; exit 1 }
}

# ---------------------------------------------------------------- 6b. 自检：chunks.reading_order 列
# 2026-12-07 双栏走查发现的坑：这一列在契约 1.3.0 就写了，但实际库里一直缺，
# ai-service 检测到缺列只打 WARNING 就跳过（chunks.py:58–67），
# 结果双栏阅读顺序永远不落库、citations[].readingOrder 恒为 null，且没有任何报错。
Step '自检 chunks.reading_order 列（双栏阅读顺序的前置）'
$hasOrder = (docker compose exec -T postgres psql -U papermind -d papermind -tAc "select count(*) from information_schema.columns where table_name='chunks' and column_name='reading_order';" 2>$null)
if ("$hasOrder".Trim() -ne '0') {
    Ok 'chunks.reading_order 已在，跳过'
} else {
    Warn 'chunks.reading_order 缺失 → 补列（幂等 ALTER）'
    docker compose exec -T postgres psql -U papermind -d papermind -c "ALTER TABLE chunks ADD COLUMN IF NOT EXISTS reading_order INT;" 2>$null | Out-Null
    $hasOrder = (docker compose exec -T postgres psql -U papermind -d papermind -tAc "select count(*) from information_schema.columns where table_name='chunks' and column_name='reading_order';" 2>$null)
    if ("$hasOrder".Trim() -ne '0') {
        Ok '补列完成'
        Warn '注意：已解析的论文不会自动回填，需要重新解析才会写入 reading_order'
    } else { Err '补列失败，请手动检查'; exit 1 }
}

# ---------------------------------------------------------------- 6c. 自检：RC 结构（#111 地基）
# 2026-12-16 补：同一段迁移里还有 chunk_block（契约 1.4.0 冻结时新增、#161 用）、
# papers.kb_id 列和 weekly_report（1.4.3 补建，/api/weekly 落库用）；
# 只查四表会漏掉这几项（「代码在、库里没有」的老坑）。
$rcQ = "select to_regclass('public.knowledge_base') is not null and to_regclass('public.reading_event') is not null and to_regclass('public.qa_record') is not null and to_regclass('public.explain_record') is not null and to_regclass('public.chunk_block') is not null and to_regclass('public.weekly_report') is not null and exists (select 1 from information_schema.columns where table_name='papers' and column_name='kb_id');"
Step '自检 RC 结构（四表 + papers.kb_id + chunk_block + weekly_report）'
$rc = (docker compose exec -T postgres psql -U papermind -d papermind -tAc $rcQ 2>$null)
if ($rc -match 't') {
    Ok 'RC 结构已在（四表 + kb_id + chunk_block + weekly_report），跳过迁移'
} else {
    Warn 'RC 结构不完整（四表 / papers.kb_id / chunk_block / weekly_report）→ 补跑幂等迁移 scripts\migrate-rc-1.4.0.sql'
    Get-Content (Join-Path $Repo 'scripts\migrate-rc-1.4.0.sql') -Raw -Encoding UTF8 |
        docker compose exec -T postgres psql -U papermind -d papermind
    $rc = (docker compose exec -T postgres psql -U papermind -d papermind -tAc $rcQ 2>$null)
    if ($rc -match 't') { Ok '迁移完成，RC 结构已建（含 weekly_report）' } else { Err '迁移失败，请手动检查'; exit 1 }
}

# ---------------------------------------------------------------- 7. 安全自检：端口收敛
# 1.3.5 起只对外发布 8081；8080 / 8000 / 5432 / 6379 均不再映射到宿主机。
Step '安全自检：对外端口是否只剩 8081'
$ports = @(docker ps --format '{{.Names}}|{{.Ports}}' 2>$null)
$leaked = @()
foreach ($p in $ports) {
    $name = $p.Split('|')[0]
    $pstr = $p.Split('|')[1]
    if ($name -ne 'papermind-frontend' -and $pstr -match '0\.0\.0\.0:') { $leaked += $name }
}
if ($leaked.Count -eq 0) { Ok '只有 frontend 对外暴露' }
else { Warn ("以下服务仍对外发布端口，演示前应收掉：" + ($leaked -join ', ')); $bad++ }

# ---------------------------------------------------------------- 8. 自检：对外入口探活
# 只走 8081。不要再 curl localhost:8080 —— 那个端口已经不对外了。
Step '对外入口探活（一律走 8081）'
foreach ($u in @('http://localhost:8081/', 'http://localhost:8081/api/papers')) {
    $code = (curl.exe -s -o NUL -w "%{http_code}" --max-time 15 $u)
    if ($code -eq '200') { Ok "$u  →  $code" } else { Warn "$u  →  $code"; $bad++ }
}

Write-Host ''
Write-Host '============================================================' -ForegroundColor Cyan
if ($bad -eq 0) { Write-Host ' PaperMind 已就绪' -ForegroundColor Green }
else            { Write-Host " PaperMind 起来了，但有 $bad 个接口探活失败（见上）" -ForegroundColor Yellow }
Write-Host '============================================================' -ForegroundColor Cyan
Write-Host '  阅读页    http://localhost:8081'
Write-Host '  接口入口  http://localhost:8081/api   （经 nginx 反代到 backend）'
Write-Host '  端口口径  只有 8081 对外；8080 / 8000 / 5432 / 6379 均不映射宿主机'
Write-Host ''
Write-Host '  登录说明  当前 AUTH_ENFORCE=false，未带令牌按 legacy 用户处理'
Write-Host '            要试真实登录：注册后带浏览器令牌访问，或临时注入 AUTH_ENFORCE=true'
Write-Host ''
Write-Host '  看日志    .\start-papermind.cmd -Logs'
Write-Host '  看状态    .\start-papermind.cmd -Status'
Write-Host '  重建镜像  .\start-papermind.cmd -Build'
Write-Host '  停止      .\start-papermind.cmd -Down'
Write-Host '------------------------------------------------------------'
exit 0
