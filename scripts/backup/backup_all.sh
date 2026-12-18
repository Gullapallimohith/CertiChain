#!/usr/bin/env bash
set -euo pipefail

STAMP="${1:-$(date -u +%Y%m%dT%H%M%SZ)}"
OUT_DIR="./backups/${STAMP}"
mkdir -p "${OUT_DIR}"

POSTGRES_USER="${POSTGRES_USER:-certichain}"
POSTGRES_DB="${POSTGRES_DB:-certichain_db}"

echo "[1/3] Backing up PostgreSQL (${POSTGRES_DB}) to ${OUT_DIR}/certichain_db.dump ..."
docker exec certichain-postgres pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -Fc --no-owner --no-privileges > "${OUT_DIR}/certichain_db.dump"

echo "[2/3] Backing up private storage volume (certichain_storage) ..."
docker run --rm -v certichain_storage:/data:ro -v "$(pwd)/${OUT_DIR}:/backup" alpine:3.20 tar -czf /backup/storage_backup.tar.gz -C /data .

echo "[3/3] Backing up Anvil chaindata volume (certichain_chaindata) & deployment metadata ..."
docker run --rm -v certichain_chaindata:/chain:ro -v "$(pwd)/blockchain/deployments:/deployments:ro" -v "$(pwd)/${OUT_DIR}:/backup" alpine:3.20 sh -c "mkdir -p /tmp/b && cp -r /chain/. /tmp/b/ && mkdir -p /tmp/b/deployments && cp -r /deployments/. /tmp/b/deployments/ && tar -czf /backup/blockchain_backup.tar.gz -C /tmp/b ."

sha256sum "${OUT_DIR}/certichain_db.dump" "${OUT_DIR}/storage_backup.tar.gz" "${OUT_DIR}/blockchain_backup.tar.gz" > "${OUT_DIR}/SHA256SUMS"
echo "Backup completed cleanly in ${OUT_DIR}"
