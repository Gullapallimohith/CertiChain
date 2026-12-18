param(
    [string]$Stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
)
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$OutDir = Join-Path $Root "backups\$Stamp"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$PgUser = if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "certichain" }
$PgDb = if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "certichain_db" }

Write-Host "[1/3] Backing up PostgreSQL ($PgDb) to $OutDir\certichain_db.dump ..."
$dumpPath = Join-Path $OutDir "certichain_db.dump"
cmd /c "docker exec certichain-postgres pg_dump -U $PgUser -d $PgDb -Fc --no-owner --no-privileges > `"$dumpPath`""
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed" }

Write-Host "[2/3] Backing up certichain_storage volume ..."
docker run --rm -v certichain_storage:/data:ro -v "${OutDir}:/backup" alpine:3.20 tar -czf /backup/storage_backup.tar.gz -C /data .
if ($LASTEXITCODE -ne 0) { throw "storage backup failed" }

Write-Host "[3/3] Backing up certichain_chaindata & blockchain deployments ..."
$DeployDir = Join-Path $Root "blockchain\deployments"
docker run --rm -v certichain_chaindata:/chain:ro -v "${DeployDir}:/deployments:ro" -v "${OutDir}:/backup" alpine:3.20 sh -c "mkdir -p /tmp/b/deployments && cp -r /chain/. /tmp/b/ && cp -r /deployments/. /tmp/b/deployments/ && tar -czf /backup/blockchain_backup.tar.gz -C /tmp/b ."
if ($LASTEXITCODE -ne 0) { throw "blockchain backup failed" }

Get-FileHash -Algorithm SHA256 "$OutDir\certichain_db.dump","$OutDir\storage_backup.tar.gz","$OutDir\blockchain_backup.tar.gz" |
  ForEach-Object { "$($_.Hash.ToLower())  $([System.IO.Path]::GetFileName($_.Path))" } |
  Set-Content (Join-Path $OutDir "SHA256SUMS")

Write-Host "Backup complete: $OutDir"
