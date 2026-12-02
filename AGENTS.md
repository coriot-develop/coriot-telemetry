# AGENTS.md

## Propósito

Backend IoT para uplinks LoRaWAN. `app/` contiene la API FastAPI y `services/lorawan-ingestor/` consume MQTT de ChirpStack y escribe telemetría en InfluxDB. PostgreSQL almacena autenticación y una configuración de dispositivo; `runtime/devices-activos.json` es un snapshot compartido.

## Arquitectura real

- API: `app/main.py`, FastAPI/Uvicorn, rutas bajo `/api/v1` y `/health`.
- Persistencia: PostgreSQL mediante SQLAlchemy (`app/db/auth.py`) e InfluxDB 2.x mediante `influxdb-client` (`app/db/influxdb.py`).
- Ingestor: MQTT → transformación ChirpStack → `sensor_uplink`, `gateway_rx` y opcionalmente `uplink_raw`; mantiene el snapshot JSON.
- Compose: PostgreSQL, InfluxDB, ingestor, FastAPI y Grafana. El ingestor usa `network_mode: host`.
- `app/db/chirpstack.py` no está conectado a los routers revisados.

## Estructura y contratos

- `app/api/v1`: handlers HTTP (`auth`, `devices`, `geostake`, `settings`, `webhooks`).
- `app/auth`, `app/models`, `app/schemas`: autenticación, modelos y contratos.
- `app/services` y `app/crud`: reportes, cálculo angular y consultas de GeoStake.
- `services/lorawan-ingestor/app`: configuración, consumidor MQTT, registro, escritor y transformadores.
- No cambiar rutas, nombres de campos JWT (`sub`, `user_id`, `roles`, `exp`, `iat`), mediciones Influx ni formatos CSV/XLSX sin actualizar consumidores y pruebas.

## Comandos verificados

```bash
python3 -m compileall -q app services/lorawan-ingestor/app tests services/lorawan-ingestor/tests
docker compose -f compose.yaml config --quiet
```

Las pruebas requieren `services/lorawan-ingestor/requirements-dev.txt`; en la auditoría `python3 -m pytest` no estuvo disponible. En entorno aislado:

```bash
python3 -m pytest -q tests
cd services/lorawan-ingestor && python3 -m pytest -q tests
```

## Reglas de seguridad y operación

- Nunca almacenar, imprimir ni commitear tokens, contraseñas, claves JWT o URLs con credenciales. Rotar cualquier secreto que aparezca en archivos o logs.
- Los endpoints de telemetría, reportes, snapshot y configuración deben tener autenticación y autorización por recurso/tenant antes de exponerse.
- Validar límites de rango, tamaño de respuesta, exportación y payload; usar timeouts explícitos y controlar retries/idempotencia.
- No usar `create_all` como migración de producción. Toda modificación de esquema debe ser una migración versionada y reversible, probada sobre una copia aislada.
- No cambiar producción, reiniciar servicios, tocar datos reales ni ejecutar carga sin autorización explícita.
- Mantener imágenes y dependencias versionadas; revisar vulnerabilidades y permisos del contenedor antes de publicar.

## Validación obligatoria antes de finalizar cambios

1. Revisar diff y confirmar que no contiene secretos ni cambios ajenos.
2. Compilar y ejecutar unitarias, rutas/contratos en entorno aislado.
3. Validar `docker compose config`, health/readiness y migraciones contra servicios efímeros.
4. Probar auth, autorización positiva/negativa, límites, errores de dependencias y concurrencia.
5. Documentar impacto, rollback, métricas y verificaciones pendientes.

## Criterios de aceptación de nuevas funcionalidades

- Contrato OpenAPI y esquemas de entrada/salida explícitos.
- Autorización y aislamiento de datos demostrados con pruebas negativas.
- Errores y códigos HTTP documentados; no filtrar excepciones internas.
- Consultas acotadas, paginables y con timeout; escrituras idempotentes cuando corresponda.
- Pruebas unitarias, integración/contrato y regresión relevantes, más observabilidad suficiente.
