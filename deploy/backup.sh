#!/usr/bin/env bash
# Backup diário do banco: pg_dump → age → rclone, com ping no Healthchecks.io.
# Executado pelo vocab-backup.service (usuário `deploy`). Runbook: deploy/README.md, seção 6.
# A retenção é feita pelas regras de lifecycle do bucket; este script não apaga nada no remote.
set -Eeuo pipefail
umask 077
# O docker compose lê o diretório atual, e o deploy não acessa /root (execução manual);
# por isso os caminhos do backup.env precisam ser absolutos
cd /

# shellcheck source=/dev/null
source "${BACKUP_ENV_FILE:-/opt/vocab/backup.env}"
: "${RCLONE_REMOTE:?defina RCLONE_REMOTE no backup.env}"
: "${AGE_RECIPIENTS_FILE:?defina AGE_RECIPIENTS_FILE no backup.env}"
HC_PING_URL="${HC_PING_URL:-}"
COMPOSE_FILE_PATH="${COMPOSE_FILE_PATH:-/opt/vocab/deploy/compose.prod.yaml}"
APP_ENV_FILE="${APP_ENV_FILE:-/opt/vocab/.env}"
WORK_DIR="${WORK_DIR:-/opt/vocab/backup/tmp}"
CURRENT_TAG_FILE="${CURRENT_TAG_FILE:-/opt/vocab/current_tag}"

# Falha no ping nunca derruba o backup: a ausência de ping já dispara o alerta
ping_hc() {
  [[ -n "$HC_PING_URL" ]] || return 0
  curl -fsS -m 10 --retry 3 -o /dev/null "${HC_PING_URL}$1" || true
}

tmp=""
on_exit() {
  local rc=$?
  [[ -n "$tmp" ]] && rm -rf "$tmp"
  if [[ $rc -ne 0 ]]; then
    echo "backup falhou (código $rc)" >&2
    ping_hc /fail
  fi
}
trap on_exit EXIT

# Lê uma chave do .env (sem `source`: o .env não é um script)
env_value() {
  grep -E "^$1=" "$APP_ENV_FILE" | tail -n1 | cut -d= -f2- | sed -E 's/[[:space:]]+#.*$//; s/^["'\'']//; s/["'\'']$//'
}
pg_user="$(env_value POSTGRES_USER)"
pg_db="$(env_value POSTGRES_DB)"
[[ -n "$pg_user" && -n "$pg_db" ]] || { echo "POSTGRES_USER/POSTGRES_DB ausentes em $APP_ENV_FILE" >&2; exit 1; }

# O compose.prod.yaml exige IMAGE_TAG só para interpolar as imagens da api/web; o db não a usa
if [[ -r "$CURRENT_TAG_FILE" ]]; then
  IMAGE_TAG="$(<"$CURRENT_TAG_FILE")"
  export IMAGE_TAG
fi
compose=(docker compose --env-file "$APP_ENV_FILE" -f "$COMPOSE_FILE_PATH")

ping_hc /start
mkdir -p "$WORK_DIR"
tmp="$(mktemp -d "$WORK_DIR/backup.XXXXXX")"

# Socket local do container: autenticação trust, sem senha
"${compose[@]}" exec -T db pg_dump -U "$pg_user" -Fc "$pg_db" >"$tmp/db.dump"
[[ -s "$tmp/db.dump" ]] || { echo "dump vazio" >&2; exit 1; }
"${compose[@]}" exec -T db pg_restore --list <"$tmp/db.dump" >/dev/null

age -R "$AGE_RECIPIENTS_FILE" -o "$tmp/db.dump.age" "$tmp/db.dump"
rm -f "$tmp/db.dump"

day="$(date -u +%F)"
rclone copyto "$tmp/db.dump.age" "$RCLONE_REMOTE/daily/$day.dump.age"
if [[ "$(date -u +%d)" == "01" ]]; then
  rclone copyto "$tmp/db.dump.age" "$RCLONE_REMOTE/monthly/$(date -u +%Y-%m).dump.age"
fi

echo "backup $day enviado para $RCLONE_REMOTE"
ping_hc ""
