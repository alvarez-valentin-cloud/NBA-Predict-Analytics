#!/usr/bin/env bash
# Actualiza el código en la EC2 con un paquete generado en el PC (git archive) y reinicia los servicios.
# Los datos (data/, models/saved/) y .env no se tocan.
#
#   En el PC:   git -c core.autocrlf=false archive -o nba_code.tar.gz HEAD
#               scp -i <llave.pem> nba_code.tar.gz ubuntu@<IP>:~
#   En la EC2:  bash ~/NBA-Predict-Analytics/deploy/update_code.sh ~/nba_code.tar.gz
set -euo pipefail
PKG="${1:?Uso: bash deploy/update_code.sh <nba_code.tar.gz>}"
APP="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP"
tar -xzf "$PKG" -C "$APP"
.venv/bin/pip install -q -r requirements.txt
for unit in nba-api.service nba-dashboard.service nba-sync.service nba-sync.timer; do
    sed -e "s|__APP__|${APP}|g" -e "s|__USER__|$(id -un)|g" "deploy/systemd/${unit}" \
        | sudo tee "/etc/systemd/system/${unit}" >/dev/null
done
sudo cp deploy/nginx/nba.conf /etc/nginx/sites-available/nba.conf && sudo nginx -t && sudo systemctl reload nginx
sudo systemctl daemon-reload
sudo systemctl restart nba-api.service nba-dashboard.service
sleep 5
curl -s http://127.0.0.1/api/health; echo
