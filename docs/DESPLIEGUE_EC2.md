# Despliegue en AWS EC2 (Fase 9)

## Arquitectura

```
PC del usuario (Windows/Ubuntu)                         AWS (Learner Lab, us-east-1)
┌───────────────────────────────┐   S3 (~70 MB)   ┌──────────────────────────────────────────────┐
│ python -m scripts.daily       │ ──────────────> │ EC2 t3.small, Ubuntu 24.04                   │
│  NBA API -> ETL -> modelos    │   --upload      │  nba-sync.timer (al arrancar y cada hora)    │
│  -> predicciones              │                 │   S3 -> models/, data/ -> PostgreSQL 16      │
└───────────────────────────────┘                 │  nba-api (uvicorn, 127.0.0.1:8000)           │
                                                  │  nba-dashboard (Streamlit, 127.0.0.1:8501)   │
       Navegador ── HTTP :80 ───────────────────> │  Nginx :80  /  -> 8501   /api/ -> 8000       │
                                                  └──────────────────────────────────────────────┘
```

- La NBA API bloquea las IPs de nube. Por eso la extracción, el ETL, el entrenamiento y las predicciones se
  hacen en el PC, y la EC2 solo sirve lo que baja de S3.
- La EC2 lee S3 con el rol de la instancia, **LabInstanceProfile**. No se guardan llaves de AWS en ella.
- Los puertos 8000, 8501 y 5432 escuchan solo en 127.0.0.1. Desde fuera solo están abiertos 22 (SSH) y 80
  (HTTP), ambos limitados a tu IP.

## Costos estimados

Precios bajo demanda en us-east-1, Linux. Son aproximados: verifícalos en la consola antes de crear recursos.

| Recurso | Precio | 4 h/día × 30 días | 24/7 durante 30 días |
|---|---|---|---|
| EC2 t3.small (2 vCPU, 2 GB) | ~0.0208 USD/h | ~2.50 USD | ~15.00 USD |
| IPv4 pública (solo con la instancia encendida) | ~0.005 USD/h | ~0.60 USD | ~3.60 USD |
| EBS gp3 de 20 GB (**se cobra aunque la instancia esté apagada**) | ~0.08 USD/GB-mes | ~1.60 USD | ~1.60 USD |
| S3 (~70 MB, pocas solicitudes) | ~0.023 USD/GB-mes | < 0.01 USD | < 0.01 USD |
| Transferencia de salida | 100 GB/mes gratis | 0 | 0 |
| **Total aproximado** | | **~4.70 USD/mes** | **~20 USD/mes** |

- Con el presupuesto de 40 USD, conviene encenderla solo para trabajar o presentar. El Learner Lab la apaga al
  terminar la sesión de 4 h y la vuelve a encender en la siguiente.
- **Medido en un contenedor Ubuntu 24.04:** la API ocupa ~0.7 GB, Streamlit ~0.2 GB y PostgreSQL ~0.1 GB.
  Una t3.micro (1 GB) no alcanza; la t3.small sí, con un swap de 2 GB por seguridad.
- No uses Elastic IP: se cobra mientras la instancia está apagada. La IP pública cambia al reiniciar.
- Saldo: panel del Learner Lab (*AWS Details*, *Budget*). Las alertas de facturación (AWS Budgets) normalmente
  no están permitidas en el Learner Lab; el panel del curso cumple esa función.

## Security Group

| Tipo | Puerto | Origen | Para qué |
|---|---|---|---|
| SSH | 22 | **Mi IP** (x.x.x.x/32) | Administración |
| HTTP | 80 | **Mi IP**, o 0.0.0.0/0 solo durante una presentación | Dashboard y API |

No abras 8000, 8501 ni 5432.

## Paso a paso

### 1. En el PC: subir modelos, datos y predicciones a S3

Requiere las credenciales vigentes del Learner Lab.

```
python -m scripts.daily --upload
```

Si ya corriste la rutina hoy y solo falta subir:

```
python -m scripts.daily --upload --only upload
```

### 2. Encender la instancia y conectarse

Consola de EC2 → *Instances* → *Start*. Anota la IP pública. Verifica que el rol (*IAM role*) sea
`LabInstanceProfile`: *Actions → Security → Modify IAM role*.

| Sistema | Comando |
|---|---|
| Windows (PowerShell) | `ssh -i C:\ruta\a\tu-llave.pem ubuntu@<IP>` |
| Ubuntu | `chmod 400 tu-llave.pem` y luego `ssh -i tu-llave.pem ubuntu@<IP>` |

### 3. Copiar el código (sin datos ni secretos) e instalar

`git archive` incluye solo archivos versionados, así que nunca lleva `.env`, `data/` ni `models/saved/`.
`-c core.autocrlf=false` es necesario en Windows: sin él los scripts salen con CRLF y fallan en Linux.

En el PC, desde la raíz:

```
git -c core.autocrlf=false archive -o nba_code.tar.gz HEAD
scp -i <llave.pem> nba_code.tar.gz ubuntu@<IP>:~
```

En la EC2:

```
mkdir -p ~/nba-predict && tar -xzf ~/nba_code.tar.gz -C ~/nba-predict
bash ~/nba-predict/deploy/setup_ec2.sh <nombre-del-bucket> us-east-1
```

El instalador tarda unos 5 minutos y es idempotente: se puede repetir sin problema. Hace lo siguiente:

- instala Python 3.12, PostgreSQL 16 y Nginx;
- crea un swap de 2 GB y el entorno virtual con `requirements.txt`;
- crea la base con una contraseña aleatoria, guardada en `.env` con permisos 600;
- baja todo de S3 y hace la carga completa de la base (~15 s);
- instala los servicios systemd y Nginx, y termina con una verificación.

Abre en el navegador:

- Dashboard: `http://<IP>/`
- Documentación de la API: `http://<IP>/api/docs`

### 4. Actualizar el código después

En el PC: `git -c core.autocrlf=false archive -o nba_code.tar.gz HEAD` y luego `scp` como en el paso 3.

En la EC2:

```
tar -xzf ~/nba_code.tar.gz -C ~/nba-predict
bash ~/nba-predict/deploy/update_code.sh ~/nba_code.tar.gz
```

## Antes de cada presentación

1. **En el PC, con las credenciales del Learner Lab vigentes:** `python -m scripts.daily --upload`. Esto deja datos
   y predicciones del día en S3.
2. **Enciende la instancia** desde la consola de EC2 y anota la **IP pública nueva**: cambia cada vez que se
   enciende.
3. **Espera 3 o 4 minutos.** Los servicios arrancan solos y `nba-sync` baja lo nuevo de S3 a los 2 minutos.
4. **Comprueba** `http://<IP>/api/health`: debe decir `"status":"ok"` y un `data_as_of` reciente. Luego abre
   `http://<IP>/`.
5. **Al terminar, apaga la instancia** (*Instance state* → *Stop*).

## Operación diaria

1. En el PC: `python -m scripts.daily --upload`.
2. En la EC2 no hay que hacer nada. `nba-sync.timer` sincroniza 2 minutos después de encender y luego cada
   hora; solo baja lo que cambió, y la API recarga los modelos sola.
3. Para forzar una sincronización: `sudo systemctl start nba-sync.service`.

| Acción | Comando en la EC2 |
|---|---|
| Ver el estado | `systemctl status nba-api nba-dashboard nginx postgresql` y `systemctl list-timers nba-sync.timer` |
| Ver los registros | `journalctl -u nba-api -n 50`, `journalctl -u nba-sync -n 50` (o `-u nba-dashboard`) |
| Reiniciar | `sudo systemctl restart nba-api nba-dashboard` |
| Diagnóstico | `cd ~/nba-predict && .venv/bin/python -m scripts.doctor --max-age-days 7` |

## Apagar y eliminar recursos al terminar

- **Al terminar cada sesión:** consola de EC2 → *Instance state* → *Stop*. Mientras está apagada solo se cobra el
  disco (~1.60 USD/mes con 20 GB).
- **Al terminar el proyecto:**
  1. *Terminate* la instancia. Comprueba que el volumen EBS se borre (*Delete on termination*) o bórralo en
     *Volumes*.
  2. Borra los *snapshots* y las AMIs, si creaste alguno.
  3. Libera cualquier Elastic IP.
  4. Vacía y borra el bucket de S3, si ya no se necesita.
  5. Borra el Security Group del proyecto.

## Problemas frecuentes

| Síntoma | Solución |
|---|---|
| El navegador no abre `http://<IP>/` | La IP cambió al reiniciar, o el Security Group no permite tu IP actual en el puerto 80 |
| `502 Bad Gateway` | La API o el dashboard aún arrancan (~20 s) o fallaron: `journalctl -u nba-api -n 50` |
| `sync`: `AccessDenied` o `NoCredentialsError` | La instancia no tiene el rol `LabInstanceProfile` (paso 2) |
| `/api/health` con `predictor: false` | Faltan modelos en S3: súbelos desde el PC (paso 1) y fuerza la sincronización |
| Datos viejos en el dashboard | No se ejecutó `scripts.daily --upload` en el PC, o la caché de Streamlit (5 min) |
| La instancia va lenta | Revisa la memoria con `free -h`. La API usa ~0.7 GB; no uses una instancia de 1 GB |
| `ssh: Permission denied (publickey)` | Usuario `ubuntu` y la llave correcta. En Linux, la llave necesita `chmod 400` |
