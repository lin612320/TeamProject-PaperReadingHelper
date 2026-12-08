# scripts/restore.ps1 —— 还原数据库与上传文件（#94）
# 用法：.\scripts\restore.ps1 <备份时间戳>
# 例如：.\scripts\restore.ps1 20261201-195942

# 接收时间戳参数（必须传，不传会报错）
param(
    [Parameter(Mandatory=$true)]
    [string]$Timestamp
)

# 仓库根目录 + compose 路径
$Root = Split-Path -Parent $PSScriptRoot
$compose = Join-Path $Root "docker-compose.yml"

# 根据时间戳，找到对应的两个备份文件
$BackupDir = Join-Path $Root "backups"
$dbFile = Join-Path $BackupDir "db-$Timestamp.sql"
$uploadsFile = Join-Path $BackupDir "uploads-$Timestamp.tar.gz"

# 还原数据库：先清空 public schema（含重建 vector 扩展），再导入 .sql
cmd /c "docker compose -f ""$compose"" exec -T postgres psql -U papermind -d papermind -c ""DROP SCHEMA public CASCADE; CREATE SCHEMA public; CREATE EXTENSION IF NOT EXISTS vector;"" "
cmd /c "docker compose -f ""$compose"" exec -T postgres psql -U papermind -d papermind < ""$dbFile"""

# 还原上传文件：把 tar.gz 解包回 /app/uploads
cmd /c "docker compose -f ""$compose"" exec -T backend tar xzf - -C /app/uploads < ""$uploadsFile"""

# 打印完成
Write-Host "还原完成"