# Herramientas de solo lectura para vigilancia y LLM

## Principios

Las herramientas deben exponer operaciones predefinidas, devolver datos mínimos y aplicar límites. No se debe conceder acceso directo del LLM a terminal, Docker Socket, tokens administrativos, shell remoto ni consultas Flux arbitrarias.

## Contratos propuestos

| Operación | Entrada permitida | Fuente | Salida mínima | Permisos |
|---|---|---|---|---|
| `service_health` | servicio enumerado | HTTP health allowlist | estado, versión, timestamp | red de monitoreo |
| `api_inventory` | ninguno | OpenAPI local/endpoint | métodos y rutas, sin schemas sensibles | lectura pública controlada |
| `influx_summary` | ninguno | Influx metadata API | conteos de org/buckets/measurements, retention | token read-only |
| `retention_summary` | bucket enumerado | Influx buckets API | retention, shard duration, tamaño | token read-only |
| `device_activity` | device/EUI allowlist, ventana <=24 h | snapshot/API | count, last_seen, freshness | identidad de aplicación |
| `telemetry_latest` | device allowlist, fields allowlist, ventana <=24 h | endpoint específico | timestamp y campos permitidos | token read-only |
| `telemetry_aggregate` | dispositivo, ventana <=31 d, función allowlist | Flux predefinido | count/min/max/avg | token read-only |
| `ingestion_status` | ninguno | métricas del ingestor | received/written/errors/backlog | red de monitoreo |
| `storage_status` | ninguno | exporter/host agent | capacidad usada/libre | agente read-only |
| `backup_status` | ninguno | registro del job | última ejecución, edad, resultado | lectura de backup metadata |
| `alerts` | filtros enumerados | Alertmanager/vigilante | severidad, estado, timestamps | lectura |

## Límites obligatorios

- Allowlist de servicios, buckets, measurements, tags y fields.
- Ventana temporal máxima; rechazar `start=0` y consultas sin rango.
- Límite de filas, bytes, tiempo de ejecución y concurrencia.
- Sin `query`, URL, shell, path o comando suministrado libremente por el modelo.
- Redacción de tokens, URLs con credenciales, payload raw, nombres sensibles y datos personales.
- Auditoría de invocación, identidad del solicitante y motivo.
- Respuesta con estado `observado`, `no verificable` o `error`, sin inferir salud por ausencia de datos.

## Estado actual

FastAPI no ofrece `/metrics` ni readiness. InfluxDB y Grafana exponen métricas HTTP. La auditoría operativa no tuvo SSH, por lo que no recomienda envolver `docker` o `systemctl` directamente: debe existir un exporter o agente restringido.

## Fuentes efectivamente disponibles

Durante Fase 3 se comprobaron las siguientes fuentes sin modificar producción:

- Host local: `/proc`, `free`, `df`, `ss`, `systemctl`, `sar` y `journalctl`, sujeto a permisos.
- Docker local: `docker ps`, `inspect` sin variables de entorno, `stats`, `system df`, `logs --since`, `volume inspect` y `top` solo con formato seguro.
- FastAPI: `/health`, `/openapi.json` y sondas acotadas de rutas; no exportaciones ni rangos históricos amplios.
- InfluxDB: `/health`, `/metrics`, API de organizaciones/buckets con token read-only disponible en el entorno, metadata Flux y agregaciones de 24/30 días.
- Grafana: `/api/health`, `/api/datasources`, `/api/search` y endpoint de reglas; sin modificar dashboards.

## Contratos operativos adicionales

| Operación | Fuente | Resultado observado | Límite recomendado |
|---|---|---|---|
| `host_snapshot` | `/proc`, `df`, `sar` | vCPU, carga, RAM, swap, disco, tendencias | sin payloads; frecuencia >=30 s |
| `container_inventory` | Docker inspect/stats | estado, digest, reinicios, OOM, límites, CPU/RAM | excluir `Env`, secretos y comandos sensibles |
| `container_log_summary` | Docker logs | conteos por categoría y ventana | no devolver líneas completas por defecto |
| `influx_storage_summary` | `docker exec`/metadata | TSM, WAL, Bolt, shards/cardinality | no descargar series ni payloads |
| `telemetry_integrity` | Flux predefinido | raw records, dispositivos/apps/gateways únicos | ventanas <=24 h para actividad |
| `grafana_inventory` | API autenticada read-only | conteo de datasources/dashboards/alertas | no devolver URLs con credenciales |
| `backup_inventory` | filesystem/timers | rutas, tamaño, fecha, job | no abrir ni copiar dumps |

## Seguridad de la futura interfaz

El acceso de Fase 3 utilizó comandos locales y un token ya presente en el entorno, sin imprimirlo. Una futura API/MCP debe reemplazarlo por una identidad de servicio de solo lectura con scopes separados: `host:read`, `docker:read`, `influx:metadata`, `influx:aggregate`, `grafana:read` y `backup:metadata`. Debe registrar cada consulta, limitar concurrencia y devolver explícitamente `not_verified` cuando falte permiso.

