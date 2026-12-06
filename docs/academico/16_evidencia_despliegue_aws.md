# 16. Evidencia del despliegue en AWS

Despliegue realizado el 6 de diciembre de 2026 en AWS Academy Learner Lab (región us-east-1). La guía operativa
completa está en [`docs/DESPLIEGUE_EC2.md`](../DESPLIEGUE_EC2.md).

## 16.1 Recursos utilizados

| Recurso | Configuración |
|---|---|
| EC2 | m4.large (2 vCPU, 8 GB), Ubuntu 26.04 LTS, disco gp3 de 50 GB, rol `LabInstanceProfile` (acceso a S3 sin llaves) |
| S3 | Un bucket con los prefijos `models/`, `processed/`, `raw/` y `predictions/` (~70 MB en total) |
| Security Group | 80/tcp (HTTP) abierto para la presentación y 22/tcp (SSH). Los puertos 8000, 8501 y 5432 no se publican |
| Servicios no usados | RDS, SageMaker, Elastic IP, balanceadores y servicios administrados. Ninguno es necesario |

La instancia ya existía en la cuenta y la comparten otros proyectos académicos del usuario. La aplicación se
instaló en una carpeta propia (`~/nba-predict`), con su propia base (`nba_analytics`) en el PostgreSQL de la
instancia, sin modificar lo existente.

## 16.2 Instalación reproducible

```
# PC
git -c core.autocrlf=false archive -o nba_code.tar.gz HEAD
scp -i <llave.pem> nba_code.tar.gz ubuntu@<IP>:~
# EC2
mkdir -p ~/nba-predict && tar -xzf ~/nba_code.tar.gz -C ~/nba-predict
bash ~/nba-predict/deploy/setup_ec2.sh <bucket> us-east-1
```

El instalador (`deploy/setup_ec2.sh`) se probó antes en un contenedor `ubuntu:24.04` limpio y después en la EC2.
En Ubuntu 26.04, que solo trae Python 3.14, instala Python 3.12 con `uv` para usar exactamente las mismas
versiones del PC (scikit-learn 1.9.1). Salida en la EC2 (resumen):

```
Python 3.12.16
scikit-learn 1.9.1
.env listo (permisos 600; la contraseña no se muestra)
Found credentials from IAM Role: LabRole
models          7 bajados
processed       5 bajados
...
player_stats    306894 filas  (26.6s)
nginx: configuration file /etc/nginx/nginx.conf test is successful
{"status":"ok","database":true,"predictor":true,"data_as_of":"2026-12-05","season":"2026-27",...}
Dashboard: HTTP 200
0 fallas, 0 avisos.
```

## 16.3 Servicios y puertos en la EC2

```
$ systemctl is-active nba-api nba-dashboard nginx postgresql nba-sync.timer
active active active active active

$ sudo ss -ltn   (puertos del proyecto)
127.0.0.1:5432    PostgreSQL: solo local
127.0.0.1:8000    FastAPI: solo local
127.0.0.1:8501    Streamlit: solo local
0.0.0.0:80        Nginx: único puerto web publicado

$ systemctl list-timers nba-sync.timer
NEXT 08:05 UTC (cada hora y 2 min después de arrancar)  LAST 07:03 UTC
```

Desde internet, los puertos 8000, 8501 y 5432 no responden. `http://<IP>/` sirve el dashboard y
`http://<IP>/api/docs` la API.

## 16.4 Capturas desde internet

| | |
|---|---|
| Dashboard servido por Nginx en la EC2 | ![Dashboard en EC2](../img/01_dashboard.png) |
| Estado de la API (`/api/health`) | ![Health](../img/07_api_health.png) |
| Documentación de la API en la EC2 (`/api/docs`) | ![Swagger](../img/06_api_swagger.png) |

## 16.5 Operación y control de costos

- **Actualización.** El PC publica a S3 (`python -m scripts.daily --upload`). La EC2 sincroniza sola al
  arrancar y cada hora, bajando solo lo que cambió, y la API recarga los modelos sin reiniciarse.
- **Costo de esta configuración.** Aproximadamente 0.10 USD por hora encendida, más unos 4 USD al mes del
  disco de 50 GB, que se cobra aunque la instancia esté apagada. S3 cuesta menos de 0.01 USD al mes.
- **Control.**
  - La instancia se enciende solo para presentar y se apaga al terminar.
  - El Learner Lab la detiene al cerrar la sesión de 4 h.
  - Sin Elastic IP.
  - El saldo se revisa en el panel del Learner Lab.
- **Al terminar el proyecto.** Detener o terminar la instancia, borrar el volumen y los *snapshots*, y vaciar
  el bucket. Pasos detallados en `docs/DESPLIEGUE_EC2.md`.
