# scripts/backup.ps1 —— 备份数据库与上传文件（#93）
# 不备份 hf-cache：2.2GB 向量模型可重新下载，备份它纯属浪费空间（#93 验收第 2 条）

# 仓库根目录（scripts 的上一级）
$Root = Split-Path -Parent $PSScriptRoot

# 备份放哪个目录
$BackupDir = Join-Path $Root "backups"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

# 时间戳，用来给备份文件命名
$ts = Get-Date -Format "yyyyMMdd-HHmmss"

# 先拼出完整路径（下面用 cmd /c 重定向，避免 PowerShell 的 > 把输出转成 UTF-16 损坏备份）
$compose = Join-Path $Root "docker-compose.yml"
$dbOut = Join-Path $BackupDir "db-$ts.sql"
$uploadsOut = Join-Path $BackupDir "uploads-$ts.tar.gz"

# ① 备份 PostgreSQL 数据
cmd /c "docker compose -f ""$compose"" exec -T postgres pg_dump -U papermind -d papermind > ""$dbOut"""

# ② 备份上传文件（uploads 卷挂在 backend 容器的 /app/uploads）
cmd /c "docker compose -f ""$compose"" exec -T backend tar czf - -C /app/uploads . > ""$uploadsOut"""

# 打印完成提示
Write-Host "备份完成："
Write-Host "  数据库   → $(Join-Path $BackupDir "db-$ts.sql")"
Write-Host "  上传文件 → $(Join-Path $BackupDir "uploads-$ts.tar.gz")"