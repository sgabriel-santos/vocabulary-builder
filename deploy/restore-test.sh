#!/usr/bin/env bash
# Restore de teste de um backup, na máquina local, em um Postgres descartável.
#   deploy/restore-test.sh <arquivo.dump.age> <identidade-age>
# Imprime as contagens das tabelas principais e a revisão do Alembic. Runbook: deploy/README.md, seção 6.
set -Eeuo pipefail
umask 077

readonly IMAGE=postgres:18.7-alpine
readonly DB=restore_test

[[ $# -eq 2 ]] || { echo "uso: $0 <arquivo.dump.age> <identidade-age>" >&2; exit 2; }
backup_file="$1"
identity="$2"
[[ -r "$backup_file" ]] || { echo "arquivo não encontrado: $backup_file" >&2; exit 2; }
[[ -r "$identity" ]] || { echo "identidade não encontrada: $identity" >&2; exit 2; }

container="vocab-restore-test-$$"
tmp="$(mktemp -d)"
cleanup() {
  docker rm -f "$container" >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
trap cleanup EXIT

echo "==> descriptografando"
age -d -i "$identity" -o "$tmp/db.dump" "$backup_file"

echo "==> subindo $IMAGE descartável ($container)"
# Container efêmero, sem porta publicada: trust dispensa gerar senha
docker run -d --name "$container" -e POSTGRES_DB="$DB" -e POSTGRES_HOST_AUTH_METHOD=trust "$IMAGE" >/dev/null
# Via TCP: durante a inicialização do container, o servidor temporário só escuta no socket
for _ in $(seq 1 30); do
  docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -d "$DB" >/dev/null 2>&1 && break
  sleep 1
done
docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -d "$DB" >/dev/null

echo "==> restaurando"
docker exec -i "$container" pg_restore --no-owner --exit-on-error -U postgres -d "$DB" <"$tmp/db.dump"

echo "==> conferência"
docker exec "$container" psql -U postgres -d "$DB" -v ON_ERROR_STOP=1 -c "
  SELECT 'users' AS tabela, count(*) AS linhas FROM users
  UNION ALL SELECT 'terms', count(*) FROM terms
  UNION ALL SELECT 'occurrences', count(*) FROM occurrences;" \
  -c "SELECT version_num AS alembic_version FROM alembic_version;"

echo "==> restore de teste concluído"
