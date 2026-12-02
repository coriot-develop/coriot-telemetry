# CO-API

Backend IoT para recibir, transformar, almacenar y consultar telemetría LoRaWAN. Expone una API REST con FastAPI, consume uplinks desde ChirpStack mediante MQTT y persiste la telemetría en InfluxDB. PostgreSQL almacena autenticación y configuración del dispositivo.

## 1. Nombre del proyecto

**CO-API — Backend IoT para telemetría LoRaWAN**

## 2. Funcionalidades

- Autenticación de usuarios mediante JWT y roles.
- Consulta de dispositivos activos desde un snapshot compartido.
- Consulta de uplinks por nombre de dispositivo o `dev_eui`.
- Consulta del último uplink recibido.
- Exportación de telemetría a CSV y reportes mensuales XLSX.
- Cálculo de historial angular para dispositivos GeoStake.
- Actualización de la configuración del dispositivo del dashboard.
- Consumo de uplinks MQTT publicados por ChirpStack.
- Transformación y escritura en InfluxDB, con `uplink_raw` opcional.
- Visualización mediante Grafana.

## 3. Arquitectura

```mermaid
flowchart LR
    subgraph EXT[Fuera del servidor / dependencias externas]
        DEV[Dispositivo LoRaWAN]
        CS[ChirpStack]
        CLIENT[Cliente web o API]
    end

    subgraph COAPI[Servidor y proyecto CO-API]
        direction LR
        ING[lorawan-ingestor]
        API[FastAPI /api/v1]
        PG[(PostgreSQL)]
        INF[(InfluxDB 2.x)]
        GRA[Grafana]
        SNAP[runtime/devices-activos.json]

        ING -->|sensor_uplink / gateway_rx / uplink_raw| INF
        ING -->|snapshot| SNAP
        API -->|usuarios y configuración| PG
        API -->|telemetría y reportes| INF
        API --> SNAP
        INF --> GRA
    end

    DEV --> CS
    CS -->|MQTT uplink| ING
    CLIENT --> API
```

El límite **Servidor y proyecto CO-API** representa lo que pertenece a este repositorio y se despliega en el servidor del proyecto. El dispositivo LoRaWAN, ChirpStack y los clientes que consumen la API son componentes externos; se muestran fuera del límite para evitar interpretarlos como parte de CO-API.

Flujo principal: ChirpStack publica el uplink en MQTT; el ingestor valida el tópico, transforma el mensaje y escribe los puntos en InfluxDB; FastAPI consulta PostgreSQL, InfluxDB y el snapshot según el endpoint solicitado.

## 4. Tecnologías

- Python 3, FastAPI y Uvicorn.
- SQLAlchemy y PostgreSQL 16.
- InfluxDB 2.x e `influxdb-client`.
- MQTT mediante `paho-mqtt` y `asyncio-mqtt`.
- Docker Compose y Grafana.
- Nginx y frontend web en el entorno completo.
- Protocolos HTTP/REST, MQTT y Flux.

## 5. Requisitos

Se requiere Docker Engine con Docker Compose, Python 3 para ejecución local, un broker MQTT accesible por el ingestor, PostgreSQL, InfluxDB 2.x y volúmenes persistentes para los datos. El directorio `runtime/` debe ser accesible por la API y el ingestor.

## 6. Configuración

La plantilla está en [`.env.example`](.env.example). Para la API:

```bash
cp .env.example app/.env
```

Configure `DATABASE_URL_AUTH`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `INFLUXDB_URL`, `INFLUXDB_TOKEN`, `INFLUXDB_ORG`, `INFLUXDB_BUCKET`, `JWT_SECRET_KEY`, `JWT_ALGORITHM` y `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`. Para el ingestor configure también `MQTT_HOST`, `MQTT_PORT`, `MQTT_TOPIC`, `MQTT_USERNAME`, `MQTT_PASSWORD`, `MQTT_CLIENT_ID`, `LOG_LEVEL`, `WRITE_UPLINK_RAW` y `ACTIVE_DEVICES_SNAPSHOT_PATH`.

No almacene credenciales reales en Git, logs, documentación ni imágenes Docker. Use secretos independientes para cada entorno.

## 7. Instalación y despliegue

```bash
cp .env.example app/.env
# Editar app/.env y los parámetros del ingestor con valores del entorno
docker compose -f compose.yaml config --quiet
docker compose -f compose.yaml up -d --build
```

Comprobación básica:

```bash
curl http://localhost:8000/health
```

Para detener los contenedores sin eliminar volúmenes:

```bash
docker compose -f compose.yaml down
```

Ejecución local de la API:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Ejecución local del ingestor:

```bash
cd services/lorawan-ingestor
python -m app.main
```

Antes de actualizar producción, realice un respaldo verificado y documente el rollback.

## 8. Documentación técnica

Con la API activa:

- OpenAPI: `http://localhost:8000/openapi.json`
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- Health check: `GET /health`

El prefijo de rutas es `/api/v1`. Endpoints principales:

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/api/v1/auth/users` | Crear usuario |
| `POST` | `/api/v1/auth/login` | Obtener token JWT |
| `GET` | `/api/v1/auth/me` | Consultar usuario autenticado |
| `GET` | `/api/v1/devices-activos` | Obtener snapshot de dispositivos |
| `GET` | `/api/v1/devices/{device_name}/uplinks` | Consultar uplinks |
| `GET` | `/api/v1/devices/{device_name}/uplinks/latest` | Obtener el último uplink |
| `GET` | `/api/v1/devices/{device_name}/uplinks/export` | Exportar uplinks a CSV |
| `GET` | `/api/v1/devices/report` | Descargar reporte mensual XLSX |
| `GET` | `/api/v1/devices/by-dev-eui/{dev_eui}/uplinks` | Consultar uplinks por `dev_eui` |
| `GET` | `/api/v1/stakes/{device_name}/angle-history` | Historial angular GeoStake |
| `GET` | `/api/v1/settings/device` | Consultar configuración del dashboard |
| `PUT` | `/api/v1/settings/device` | Actualizar configuración; requiere rol `admin` |

### MQTT

El ingestor procesa tópicos con este patrón:

```text
application/{application_id}/device/{dev_eui}/event/up
```

Extrae `application_id` y `dev_eui` y transforma el payload uplink de ChirpStack.

### InfluxDB

Las mediciones principales son `sensor_uplink`, `gateway_rx` y `uplink_raw` (opcional). Las estructuras detalladas se documentan en `docs/` y `docs/audit/`.

## 9. Pruebas

```bash
python3 -m compileall -q app services/lorawan-ingestor/app tests services/lorawan-ingestor/tests
docker compose -f compose.yaml config --quiet
python3 -m pytest -q tests
cd services/lorawan-ingestor && python3 -m pytest -q tests
```

Las pruebas de integración deben usar servicios efímeros y nunca datos de producción sin autorización explícita.

## 10. Producción

La URL pública de producción no está definida en este repositorio. Debe documentarse aquí cuando exista una URL estable.

Antes de publicar, revise autenticación y autorización por recurso, secretos, backups, rollback, health checks, límites, retención y exposición de PostgreSQL, InfluxDB, MQTT y Grafana.

## 11. Autores y licencia

**Autores:** equipo responsable de CO-API; nombres oficiales por completar.

**Licencia:** no definida actualmente en el repositorio. La distribución y uso deben quedar sujetos a la licencia que establezca el propietario del código.
