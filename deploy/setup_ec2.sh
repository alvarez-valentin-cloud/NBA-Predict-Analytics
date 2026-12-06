#!/usr/bin/env bash
# =====================================================================================================
# NBA Predict Analytics: instalación en EC2 (Ubuntu 24.04 o 26.04). Idempotente: se puede volver a ejecutar.
#
#   bash deploy/setup_ec2.sh <nombre-del-bucket> [region]
#
# Hace: paquetes (PostgreSQL, Nginx), Python 3.12 (el del PC; si el sistema no lo trae, con uv), swap si hay menos
# de 4 GB de RAM, entorno virtual, base de datos con
# contraseña aleatoria (se guarda en .env con permisos 600; nunca se imprime), descarga de S3 (rol de la
# instancia LabInstanceProfile, sin llaves), carga completa de PostgreSQL, servicios systemd y Nginx.
#
# Variables opcionales: SKIP_SYNC=1 (no bajar de S3; usar data/ y models/saved ya presentes),
#                       NO_SYSTEMD=1 (pruebas en contenedor: no instala ni arranca servicios).
# =====================================================================================================
set -euo pipefail

BUCKET="${1:?Uso: bash deploy/setup_ec2.sh <bucket> [region]}"
REGION="${2:-us-east-1}"
APP="$(cd "$(dirname "$0")/.." && pwd)"
RUN_USER="${SUDO_USER:-$(id -un)}"
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"
HAS_SYSTEMD=0; [ -d /run/systemd/system ] && [ "${NO_SYSTEMD:-0}" != "1" ] && HAS_SYSTEMD=1

step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
run_as() { local u="$1"; shift
            if [ "$(id -un)" = "$u" ]; then "$@"; elif [ "$(id -u)" -eq 0 ]; then runuser -u "$u" -- "$@"
            else sudo -u "$u" "$@"; fi; }
as_user() { run_as "$RUN_USER" "$@"; }
pg() { run_as postgres "$@"; }

cd "$APP"
[ -f requirements.txt ] && [ -d backend ] || { echo "Ejecuta desde el proyecto (no se encontró requirements.txt)"; exit 1; }

step "1/8 Paquetes del sistema"
export DEBIAN_FRONTEND=noninteractive
$SUDO apt-get update -qq
$SUDO apt-get install -y -qq python3-venv postgresql nginx curl ca-certificates >/dev/null
# Python 3.12, igual que en el PC donde se entrenan los modelos (los joblib dependen de las versiones)
if apt-cache show python3.12-venv >/dev/null 2>&1; then
    $SUDO apt-get install -y -qq python3.12 python3.12-venv >/dev/null
    PY_MODE=system
else
    PY_MODE=uv   # p. ej. Ubuntu 26.04 solo trae 3.14: uv instala un Python 3.12 independiente (sin tocar el del sistema)
fi
echo "Python 3.12 por: ${PY_MODE}"

step "2/8 Swap de 2 GB (solo si hay menos de 4 GB de RAM, p. ej. t3.small)"
MEM_MB=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
if [ "$HAS_SYSTEMD" = "1" ] && [ "$MEM_MB" -lt 4000 ] && ! swapon --show | grep -q /swapfile; then
    $SUDO fallocate -l 2G /swapfile && $SUDO chmod 600 /swapfile && $SUDO mkswap /swapfile >/dev/null
    $SUDO swapon /swapfile
    grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | $SUDO tee -a /etc/fstab >/dev/null
fi
swapon --show 2>/dev/null || true

step "3/8 Entorno virtual e instalación de requirements.txt"
if [ ! -x .venv/bin/python ]; then
    if [ "$PY_MODE" = "system" ]; then
        as_user python3.12 -m venv .venv
    else
        UVB="$APP/.uv-bootstrap"
        [ -x "$UVB/bin/uv" ] || { as_user python3 -m venv "$UVB" && as_user "$UVB/bin/pip" install -q uv; }
        as_user "$UVB/bin/uv" python install 3.12
        as_user "$UVB/bin/uv" venv --seed --python 3.12 .venv
    fi
fi
as_user .venv/bin/python --version
as_user .venv/bin/pip install -q --upgrade pip
as_user .venv/bin/pip install -q -r requirements.txt
as_user .venv/bin/python -c "import sklearn, fastapi, streamlit; print('scikit-learn', sklearn.__version__)"

step "4/8 PostgreSQL: usuario y base"
if [ "$HAS_SYSTEMD" = "1" ]; then $SUDO systemctl enable --now postgresql >/dev/null 2>&1
else $SUDO pg_ctlcluster "$(ls /etc/postgresql | sort -V | tail -1)" main start 2>/dev/null || true; fi
touch .env && chmod 600 .env && chown "$RUN_USER" .env
if ! grep -q '^DATABASE_URL=' .env; then
    PW="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
    if pg psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='nba'" | grep -q 1; then
        pg psql -q -c "ALTER ROLE nba WITH LOGIN PASSWORD '$PW'"
    else
        pg psql -q -c "CREATE ROLE nba WITH LOGIN PASSWORD '$PW'"
    fi
    echo "DATABASE_URL=postgresql+psycopg://nba:${PW}@127.0.0.1:5432/nba_analytics" >> .env
    unset PW
fi
pg psql -tAc "SELECT 1 FROM pg_database WHERE datname='nba_analytics'" | grep -q 1 \
    || pg createdb -O nba nba_analytics
grep -q '^S3_BUCKET=' .env  && sed -i "s|^S3_BUCKET=.*|S3_BUCKET=${BUCKET}|" .env  || echo "S3_BUCKET=${BUCKET}" >> .env
grep -q '^AWS_REGION=' .env && sed -i "s|^AWS_REGION=.*|AWS_REGION=${REGION}|" .env || echo "AWS_REGION=${REGION}" >> .env
echo ".env listo (permisos 600; la contraseña no se muestra)"

step "5/8 Datos y modelos desde S3"
if [ "${SKIP_SYNC:-0}" = "1" ]; then echo "SKIP_SYNC=1: se usan los archivos presentes"
else as_user .venv/bin/python -m scripts.sync_from_s3 --no-db; fi
for f in models/saved/game_model.joblib models/saved/player_models.joblib data/processed/player_games.parquet; do
    [ -f "$f" ] || { echo "Falta $f. ¿Subiste desde el PC con: python -m scripts.daily --upload ?"; exit 1; }
done

step "6/8 Carga completa de PostgreSQL"
as_user .venv/bin/python -m backend.database.loader --create --full

if [ "$HAS_SYSTEMD" = "1" ]; then
    step "7/8 Servicios systemd"
    for unit in nba-api.service nba-dashboard.service nba-sync.service nba-sync.timer; do
        sed -e "s|__APP__|${APP}|g" -e "s|__USER__|${RUN_USER}|g" "deploy/systemd/${unit}" \
            | $SUDO tee "/etc/systemd/system/${unit}" >/dev/null
    done
    $SUDO systemctl daemon-reload
    $SUDO systemctl enable --now nba-api.service nba-dashboard.service nba-sync.timer
    $SUDO systemctl restart nba-api.service nba-dashboard.service

    step "8/8 Nginx"
    $SUDO cp deploy/nginx/nba.conf /etc/nginx/sites-available/nba.conf
    $SUDO ln -sf /etc/nginx/sites-available/nba.conf /etc/nginx/sites-enabled/nba.conf
    $SUDO rm -f /etc/nginx/sites-enabled/default
    $SUDO nginx -t
    $SUDO systemctl enable nginx >/dev/null 2>&1
    $SUDO systemctl reload-or-restart nginx

    step "Verificación"
    for i in $(seq 1 60); do curl -sf http://127.0.0.1/api/health >/dev/null && break; sleep 2; done
    curl -s http://127.0.0.1/api/health; echo
    curl -s -o /dev/null -w "Dashboard: HTTP %{http_code}\n" http://127.0.0.1/
    as_user .venv/bin/python -m scripts.doctor --api http://127.0.0.1:8000 --max-age-days 7 || true
    IP="$(curl -s -m 3 -H "X-aws-ec2-metadata-token: $(curl -s -m 3 -X PUT http://169.254.169.254/latest/api/token \
          -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')" http://169.254.169.254/latest/meta-data/public-ipv4 || true)"
    echo -e "\nListo. Dashboard: http://${IP:-<IP-pública>}/   API: http://${IP:-<IP-pública>}/api/docs"
else
    step "7-8/8 Sin systemd (contenedor de prueba): servicios y Nginx no se instalan"
    $SUDO nginx -t -c /etc/nginx/nginx.conf >/dev/null 2>&1 || true
fi
