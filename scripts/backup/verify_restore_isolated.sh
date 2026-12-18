#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:?Usage: $0 <backup_dir>}"
POSTGRES_USER="${POSTGRES_USER:-certichain}"
TARGET_DB="certichain_restore_verify"

echo "[1/4] Verifying checksums ..."
(cd "${BACKUP_DIR}" && sha256sum -c SHA256SUMS)

echo "[2/4] Creating isolated restore database ${TARGET_DB} ..."
docker exec certichain-postgres psql -U "${POSTGRES_USER}" -d postgres -c "DROP DATABASE IF EXISTS ${TARGET_DB};"
docker exec certichain-postgres psql -U "${POSTGRES_USER}" -d postgres -c "CREATE DATABASE ${TARGET_DB} OWNER ${POSTGRES_USER};"

echo "[3/4] Restoring PostgreSQL dump ..."
docker cp "${BACKUP_DIR}/certichain_db.dump" certichain-postgres:/tmp/restore_verify.dump
docker exec certichain-postgres pg_restore -U "${POSTGRES_USER}" -d "${TARGET_DB}" --no-owner --no-privileges /tmp/restore_verify.dump
docker exec certichain-postgres rm -f /tmp/restore_verify.dump

echo "[4/4] Verifying storage & blockchain archive extract ..."
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT
mkdir -p "${TMP_DIR}/storage" "${TMP_DIR}/chain"
tar -xzf "${BACKUP_DIR}/storage_backup.tar.gz" -C "${TMP_DIR}/storage"
tar -xzf "${BACKUP_DIR}/blockchain_backup.tar.gz" -C "${TMP_DIR}/chain"
test -f "${TMP_DIR}/chain/deployments/latest.json"
echo "Isolated restoration & archive verification completed cleanly."
