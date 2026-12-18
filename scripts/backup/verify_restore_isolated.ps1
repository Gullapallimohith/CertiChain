param(
    [Parameter(Mandatory=$true)]
    [string]$BackupDir
)
$ErrorActionPreference = "Stop"

$ResolvedBackup = (Resolve-Path $BackupDir).Path
$PgUser = if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "certichain" }
$TargetDb = "certichain_restore_verify"
$DumpFile = Join-Path $ResolvedBackup "certichain_db.dump"
if (-not (Test-Path $DumpFile)) { throw "Dump not found: $DumpFile" }

Write-Host "[1/4] Verifying backup artifact SHA256SUMS ..."
$SumsFile = Join-Path $ResolvedBackup "SHA256SUMS"
if (Test-Path $SumsFile) {
  Get-Content $SumsFile | ForEach-Object {
    if ($_ -match "^([a-f0-9]{64})\s+(.+)$") {
      $expected = $matches[1]
      $fname = $matches[2].Trim()
      $actual = (Get-FileHash -Algorithm SHA256 (Join-Path $ResolvedBackup $fname)).Hash.ToLower()
      if ($actual -ne $expected) { throw "Checksum mismatch for $fname" }
    }
  }
}

Write-Host "[2/4] Creating isolated restore database ($TargetDb) without touching active certichain_db ..."
docker exec certichain-postgres psql -U $PgUser -d postgres -c "DROP DATABASE IF EXISTS $TargetDb;"
docker exec certichain-postgres psql -U $PgUser -d postgres -c "CREATE DATABASE $TargetDb OWNER $PgUser;"

Write-Host "[3/4] Restoring PostgreSQL dump into $TargetDb ..."
docker cp $DumpFile certichain-postgres:/tmp/restore_verify.dump
docker exec certichain-postgres pg_restore -U $PgUser -d $TargetDb --no-owner --no-privileges /tmp/restore_verify.dump
docker exec certichain-postgres rm -f /tmp/restore_verify.dump

Write-Host "[4/4] Verifying restored rows & certificate PDF SHA-256 integrity ..."
$Counts = docker exec certichain-postgres psql -U $PgUser -d $TargetDb -At -c "SELECT (SELECT COUNT(*) FROM users) || ',' || (SELECT COUNT(*) FROM institutions) || ',' || (SELECT COUNT(*) FROM certificates) || ',' || (SELECT COUNT(*) FROM blockchain_transactions);"
Write-Host "RESTORED_COUNTS(users,institutions,certificates,txs)=$Counts"

$TempExtract = Join-Path $ResolvedBackup "_verify_tmp"
if (Test-Path $TempExtract) { Remove-Item -Recurse -Force $TempExtract }
New-Item -ItemType Directory -Force -Path $TempExtract | Out-Null
try {
  docker run --rm -v "${ResolvedBackup}:/backup:ro" -v "${TempExtract}:/out" alpine:3.20 sh -c "mkdir -p /out/storage /out/chain && tar -xzf /backup/storage_backup.tar.gz -C /out/storage && tar -xzf /backup/blockchain_backup.tar.gz -C /out/chain"
  $CertRows = docker exec certichain-postgres psql -U $PgUser -d $TargetDb -At -c "SELECT certificate_code, document_hash_sha256, pdf_storage_path FROM certificates WHERE pdf_storage_path IS NOT NULL AND pdf_storage_path != '' AND status != 'DRAFT';"
  $Checked = 0
  $Matched = 0
  foreach ($line in $CertRows) {
    if (-not $line) { continue }
    $parts = $line -split "\|"
    if ($parts.Length -eq 3) {
      $code = $parts[0]
      $expectedHash = $parts[1].ToLower()
      $relPath = $parts[2] -replace "/","\"
      $fullPdf = Join-Path $TempExtract "storage\$relPath"
      if (Test-Path $fullPdf) {
        $Checked++
        $actualHash = (Get-FileHash -Algorithm SHA256 $fullPdf).Hash.ToLower()
        if ($actualHash -ne $expectedHash) {
          throw "Restored PDF SHA-256 mismatch for $code ($actualHash != $expectedHash)"
        }
        $Matched++
      }
    }
  }
  $MetaPath = Join-Path $TempExtract "chain\deployments\latest.json"
  if (-not (Test-Path $MetaPath)) { throw "Missing deployments/latest.json in blockchain backup" }
  $StatePath = Join-Path $TempExtract "chain\anvil-state.json"
  $StateExists = Test-Path $StatePath
  Write-Host "PDF_INTEGRITY_VERIFIED: $Matched/$Checked files matched PostgreSQL SHA-256 hashes. ANVIL_STATE_PRESENT=$StateExists"
} finally {
  if (Test-Path $TempExtract) { Remove-Item -Recurse -Force $TempExtract }
}
