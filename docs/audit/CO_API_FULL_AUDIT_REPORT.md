# Auditoría integral de CO-API, InfluxDB y servidor operativo

Fecha de medición: 2026-12-01 UTC. Servidor: `172.20.10.200`.

Este informe consolida las fases estática, de servicios HTTP y operativa local. Los informes anteriores se conservan como evidencia complementaria.

## 1. Resumen ejecutivo

El servidor está operativo en el sentido limitado de que los servicios HTTP principales responden y los siete contenedores observados están activos. InfluxDB está listo, persiste telemetría reciente y tiene 585.5 MiB de engine medido; FastAPI responde con un único worker; Grafana está saludable.

La plataforma no está suficientemente preparada como fuente central de verdad sin intervenciones prioritarias:

- no existen backups específicos de InfluxDB o Grafana demostrables, ni RPO/RTO documentados;
- el bucket de telemetría tiene retención indefinida;
- el ingestor está vivo pero no emite logs Docker y el código permite perder mensajes si InfluxDB rechaza una escritura;
- todos los contenedores carecen de límites de CPU/memoria y varios procesos corren como root/default;
- solo PostgreSQL tiene healthcheck; FastAPI e ingestor carecen de métricas funcionales, readiness y contadores extremo a extremo;
- PostgreSQL, InfluxDB, Grafana, FastAPI, frontends y nginx están publicados en todas las interfaces;
- la auditoría estática confirmó fallos de autorización y gestión de secretos que siguen vigentes.

No se observó saturación sostenida de CPU ni swap significativo. Hay presión puntual de memoria libre y espera de I/O que debe vigilarse, además de 65 GiB disponibles en `/`.

## 2. Alcance y metodología

Se leyeron los informes previos, `AGENTS.md`, la skill del proyecto y la implementación local. Se ejecutaron comandos de lectura directamente en el host: `/proc`, `free`, `df`, `ss`, `systemctl`, `sar`, Docker inspect/stats/logs/volumes, endpoints HTTP, APIs de metadatos InfluxDB/Grafana y consultas Flux acotadas.

No se modificaron servicios, contenedores, datos, retención ni configuraciones; no se instalaron herramientas; no se hizo carga o inyección de fallos; no se ejecutaron consultas históricas masivas; no se imprimieron variables de entorno, tokens, contraseñas ni payloads. Los errores producidos por un intento de `docker top` con formato inválido se excluyen del diagnóstico y se registran como ruido de auditoría.

## 3. Arquitectura actual efectiva

```mermaid
flowchart LR
  NET[Red 172.20.10.0/24] --> WEB[front_fx_dashboard :5173]
  NET --> NGINX[nginx_web :8080]
  NET --> API[fastapi :8000, 1 worker]
  NET --> PG[postgres-auth :5433]
  NET --> INF[influxdb :8086]
  NET --> GRAF[grafana :3000]
  MQTT[Broker MQTT configurado] --> ING[lorawan-ingestor, network host]
  ING --> INF
  ING --> SNAP[/runtime snapshot/]
  API --> PG
  API --> INF
  GRAF --> INF
```

Topología observada: 7 contenedores activos, múltiples redes Docker y puertos publicados en `0.0.0.0`/IPv6. El ingestor usa `network_mode=host`; FastAPI e InfluxDB están en `co-api_default`.

## 4. Inventario tecnológico

| Componente | Versión/imagen efectiva | Estado |
|---|---|---|
| Host | Ubuntu 24.04.4, kernel 6.8.0-147, 4 vCPU | Activo; uptime 21 días |
| Docker | Engine/client 29.2.1, overlayfs | Activo |
| Compose | v5.0.2 | Disponible |
| FastAPI | `co-api-fastapi:latest`, digest registrado; Uvicorn Python 3.11 | Activo, 1 worker |
| Ingestor | `co-api-lorawan-ingestor:latest`, digest registrado | Proceso activo |
| InfluxDB | OSS 2.8.0 | Health HTTP OK |
| PostgreSQL | `postgres:16-alpine` | Healthcheck healthy |
| Grafana | 12.3.3; imagen `latest` | Health OK |
| Frontend/nginx | `front_fx-front_fx:latest`, `nginx:1.27-alpine` | Activos |

Los digests, mounts, puertos, reinicios y límites están detallados en [SERVICE_INVENTORY.json](SERVICE_INVENTORY.json).

## 5. Diagnóstico de infraestructura

| Recurso | Medición |
|---|---|
| Load average | 0.26 / 0.14 / 0.10 |
| CPU | 4.6% idle y 7.3% I/O wait en snapshot de `top` |
| RAM | 7.7 GiB total; 202 MiB free; 5.1 GiB available |
| Swap | 3.8 GiB total; ~1 MiB usado |
| Root filesystem | 98 GiB, 29 GiB usados, 65 GiB libres, 31% |
| `/boot` | 2 GiB, 210 MiB usados, 12% |
| Uptime | 21 días, 18 h, 33 min |

Sysstat conserva datos diarios. Para el día muestreado, el promedio fue load 0.15/0.13/0.11 y CPU idle 96.92%; swap in/out promedio 0. No hay evidencia de saturación sostenida. La memoria disponible permaneció alrededor de 4.0–5.1 GiB en las muestras.

Interfaces relevantes: `ens18` en `172.20.10.200/24` y bridges Docker `172.18/16`, `172.21/16`, `172.22/16`. Puertos públicos observados: 22, 5433, 5173, 8000, 8080, 3000 y 8086. Firewall no pudo inspeccionarse por falta de root. Docker/containerd, cron, rsyslog, SSH, systemd-networkd/resolved y sysstat están activos fuera de Docker.

## 6. Estado de contenedores

Todos los 7 contenedores están `running`, con 0 reinicios y `OOMKilled=false`. Solo `postgres-auth` tiene healthcheck y aparece `healthy`; el resto no tiene healthcheck.

No hay límites de memoria, CPU quota ni PIDs configurados en los contenedores CO-API. El driver de logs es `json-file` sin opciones de rotación observadas. El ingestor corre como root en red host. FastAPI corre como root con bind mounts de `/code/app` y `/runtime`.

| Contenedor | CPU | Memoria | Block I/O acumulado | Observación |
|---|---:|---:|---:|---|
| FastAPI | 0.33% | 180.8 MiB | 92.3 MB read / 0 write | Uvicorn 1 worker |
| Ingestor | 0.03% | 61.5 MiB | 63.9 MB read / 7.69 GB write | sin logs Docker |
| InfluxDB | 0.24% | 401.8 MiB | 456 MB read / 3.18 GB write | sin límite |
| Grafana | 0.81% | 310 MiB | 582 MB read / 2.7 GB write | sin healthcheck |
| PostgreSQL | 0.01% | 48.8 MiB | 61.6 MB read / 614 kB write | healthy |

Block I/O es acumulado del contenedor y no equivale al tamaño actual de una base.

### Logs

| Servicio | Líneas 24 h | Líneas 7 d | Patrones de error 7 d | Interpretación |
|---|---:|---:|---:|---|
| FastAPI | 4.941 | 35.759 | 0 | acceso/log normal según patrón |
| Ingestor | 0 | 0 | 0 | proceso vivo sin stdout/stderr observable |
| InfluxDB | 273 | 1.751 | 44 | principalmente unauthorized/context canceled |
| Grafana | 342 | 2.394 | 21 | plugins opcionales/advisor |
| Frontend | 50 | 903 | 26 | scans automatizados a `.env`/PHP |
| PostgreSQL | 0 | 0 | 0 | sin líneas Docker observadas |

El daemon Docker registró fallos DNS puntuales hacia `grafana.com` y advertencias de decodificación de logs con bytes nulos. Los errores de inspección generados por la auditoría no forman parte del baseline.

## 7. Diagnóstico de InfluxDB

InfluxDB respondió HTTP 200, OSS 2.8.0 y `ready for queries and writes`. Dentro del contenedor:

| Elemento | Tamaño observado |
|---|---:|
| Engine total | 585.516.609 bytes (~559 MiB en `du`) |
| TSM | 492.667.342 bytes, 37 archivos |
| WAL | 18.818.517 bytes, 5 archivos |
| `influxd.bolt` | 262.144 bytes |
| Volumen Docker | 585.5 MB |
| Config volume | 434 B |

Métricas internas: uptime ~1.881 millones de segundos, 1.557 goroutines, 1 organización, 3 buckets, 2 usuarios y 7 tokens. Los nombres de métricas muestreados no expusieron contadores claros de errores de write/query; los logs sí registran accesos no autorizados y `context canceled`.

Se observaron 3 measurements, 11 tag keys y 80 field keys. La cardinalidad de series en 30 días fue:

| Measurement | Series |
|---|---:|
| `sensor_uplink` | 62 |
| `gateway_rx` | 231 |
| `uplink_raw` | 62 |
| Total | 355 |

No se observa cardinalidad alta en la muestra actual, pero `device_name`, `dev_eui`, `application_id`, `tenant_name` y `gateway_id` deben seguirse.

## 8. Modelo lógico de almacenamiento de telemetría

```mermaid
flowchart TD
  U[Un uplink ChirpStack] --> S[sensor_uplink: 1 point]
  U --> G[gateway_rx: 0..N points]
  U --> R[uplink_raw: 0..1 point]
  S -->|tags app/device/eui/tenant/profile| Q[Consultas API/reportes]
  G -->|gateway_id + RSSI/SNR/ubicación| D[Diagnóstico radio]
  R -->|payload_json| A[Auditoría/reprocesamiento potencial]
```

Según el transformer local, `sensor_uplink` usa tags de aplicación, dispositivo, EUI, perfil, tenant y región; fields numéricos del objeto y metadatos. `gateway_rx` representa cada recepción por gateway. `uplink_raw` guarda el JSON completo como field string cuando está habilitado.

En las últimas 24 h se observaron 144 registros raw, 49 `dev_eui` únicos, 9 aplicaciones y 8 gateways. Los 472 `sensor_uplink` y 130 `gateway_rx` son field points agregados, no mensajes. No hay clave de deduplicación explícita en el transformer.

## 9. Políticas de retención

| Tipo de bucket | Retención | Shard group |
|---|---:|---:|
| Sistema | 3 días | 1 día |
| Sistema | 7 días | 1 día |
| Usuario/telemetría | indefinida (`0` segundos) | 7 días |

La antigüedad mínima no se midió para evitar un scan histórico. El último dato de cada measurement en una ventana de 30 días fue aproximadamente `2026-12-01 15:22:37 UTC`. La retención indefinida implica crecimiento no acotado; `/` está al 31%, pero no hay serie histórica de crecimiento ni backup/restore demostrado.

## 10. Integridad y confiabilidad de ingestión

```mermaid
sequenceDiagram
  participant B as MQTT
  participant C as Consumer
  participant H as Handler
  participant R as Registry
  participant T as Transformer
  participant W as InfluxWriter
  participant I as InfluxDB
  B->>C: mensaje topic + JSON
  C->>C: JSON decode + regex topic
  C->>H: payload enriquecido
  H->>R: memoria/snapshot
  H->>T: construye points
  H->>W: POST line protocol
  W->>I: write
  I-->>W: status HTTP
  W-->>H: retorna o lanza excepción
  H-->>C: retorna handler
  Note over H,I: Si write falla, se registra y continúa; no hay cola durable
```

El proceso real está activo desde el 9 de noviembre como `python -m app.main`, con red host, pero no tiene logs Docker observables en 7 días. La implementación local confirma topic, client ID y reconexión cada 5 segundos; QoS efectivo, ACK del broker, persistencia de sesión y estado del broker no fueron verificables.

La librería espera al handler antes de procesar el siguiente mensaje. Si el POST a InfluxDB falla, `main.py` captura la excepción y continúa. Existe, por tanto, una ventana confirmada por código de pérdida potencial y otra de duplicación ante reentrega.

## 11. Auditoría funcional de FastAPI

El proceso efectivo es `uvicorn app.main:app --host 0.0.0.0 --port 8000`, con un único worker. No hay `/metrics` ni readiness.

Se confirmaron en producción:

- `/openapi.json`: OpenAPI 3.1.0, 14 rutas;
- `/health`: HTTP 200;
- `/api/v1/auth/me` sin token: 401;
- `/api/v1/devices-activos` sin token: 200, 11.772 bytes;
- `/api/v1/settings/device` sin token: 200, 61 bytes;
- consulta acotada a dispositivo inexistente (`-1m`, `limit=1`): 200;
- `PUT /api/v1/settings/device` sin token: 401.

Esto confirma en vivo el hallazgo estático de rutas de lectura sin autenticación. No se ejercitaron exportaciones para evitar consumo innecesario.

## 12. Seguridad

| ID | Severidad | Evidencia | Estado operativo |
|---|---|---|---|
| SEC-001 | Crítica | Secretos en `.env`/Compose | Siguen declarados; valores no impresos |
| SEC-002 | Crítica | Registro acepta `roles` | Riesgo confirmado por código |
| SEC-003 | Alta | GET devices/settings 200 anónimo | Confirmado por medición |
| SEC-004 | Alta | Export/consultas materializan rangos | Confirmado por código |
| SEC-005 | Alta | Sockets publicados en todas las interfaces | Confirmado por host |
| OPS-005 | Alta | 0 límites y json-file sin rotación | Confirmado por Docker inspect |
| OPS-006 | Media | `/metrics` Influx/Grafana accesibles | Confirmado por HTTP |

El frontend devolvió HTML estático de 482 bytes para `/joomla/.env`, sin marcadores de secretos; `/assets/.env` y rutas PHP devolvieron 404. Esto reduce, pero no elimina, el riesgo de exposición.

El modelo completo de activos, actores, límites y amenazas está en [THREAT_MODEL.md](THREAT_MODEL.md).

## 13. Rendimiento y escalabilidad

El host no muestra saturación histórica sostenida y los consumos instantáneos son moderados. El riesgo es la ausencia de límites y observabilidad: un worker FastAPI, consultas que agrupan/ordenan en memoria, export CSV sin límite, ingestor sin cola durable, sin límites de contenedor y logs sin rotación.

Escalar horizontalmente no resuelve el estado local del snapshot ni la política de autorización. No se justifica introducir Redis, Kubernetes, microservicios o una cola solo por estos datos; primero deben implementarse métricas, límites y pruebas aisladas.

## 14. Dependencias y errores operativos

Grafana 12.3.3 responde health 200, tiene 1 datasource y 1 dashboard; la API de reglas consultada devolvió 404. Sus logs repiten errores diarios de plugin Amazon Prometheus ausente y advisor no encontrado. InfluxDB registró 44 patrones de error en 7 días, principalmente `unauthorized` y `context canceled`. El frontend recibió escaneos automatizados de rutas `.env`/PHP inexistentes.

No se observó evidencia directa de escritura Influx rechazada ni de fallos de decodificación MQTT. La ausencia de logs del ingestor impide demostrarlo.

## 15. Backups y recuperación

Se encontraron dos SQL en `/home/chirpstack/CORIOT-LAB`, de marzo de 2026, con modo 0664 y tamaños de ~232–235 KiB. No se observó backup específico de InfluxDB, Grafana o volúmenes CO-API, ni job cron/systemd dedicado. Los timers observados son del sistema (`dpkg-db-backup`, `logrotate`, `sysstat`, etc.).

No existe RPO/RTO documentado o demostrado. No se ejecutó restore.

| Fallo | Pérdida probable sin intervención |
|---|---|
| InfluxDB | writes en vuelo/rechazadas y datos no respaldados |
| Ingestor | mensaje en tránsito; registry/snapshot en memoria |
| Almacenamiento | telemetría y configuración no respaldadas |
| Eliminación de bucket | pérdida lógica sin restore demostrado |
| Pérdida completa de VM | pérdida potencial de Influx, Grafana, PostgreSQL y runtime |

## 16. Matriz consolidada de hallazgos

| ID | Severidad/prioridad | Evidencia | Impacto | Recomendación | Criterio de aceptación |
|---|---|---|---|---|---|
| SEC-001 | Crítica/P0 | Secretos en `.env`/Compose | Compromiso de servicios/JWT | Rotar, retirar y usar gestor de secretos | Escaneo limpio y credenciales antiguas revocadas |
| SEC-002 | Crítica/P0 | Registro acepta `roles` | Escalamiento a admin | Bootstrap seguro y roles server-side | Registro nunca crea privilegios |
| SEC-003 | Alta/P0 | GET devices/settings 200 anónimo | Exposición BOLA/datos | Auth y tenant/device policy | Tests negativos 401/403 |
| OPS-005 | Alta/P0 | 0 límites, json-file sin rotación | OOM/disco lleno | Límites y rotación | Políticas visibles y alertas |
| ING-001 | Alta/P1 | Excepción de write se traga | Pérdida de uplinks | Retry/backoff/buffer/RPO | Recuperación dentro de RPO |
| RET-001 | Alta/P1 | Bucket user expire=0 | Crecimiento indefinido | Retención aprobada/alertas | Capacidad y borrado controlados |
| BAK-001 | Crítica/P1 | No backup Influx/Grafana observado | RPO/RTO indefinidos | Backups y restore probado | Restore periódico exitoso |
| OBS-001 | Alta/P1 | Ingestor sin logs, API sin metrics | Detección tardía | Counters, metrics, readiness | Vigilante alerta en minutos |
| INF-003 | Media/P2 | 355 series/30d, 231 gateway | Crecimiento cardinalidad | Baseline por app/measurement | Cardinalidad monitorizada |
| GRAF-001 | Media/P2 | 21 errores plugins/7d | Observabilidad incompleta | Corregir/deshabilitar plugins | Sin errores repetitivos |
| OPS-007 | Media/P2 | Puertos 5433/8086/3000/8000 abiertos | Superficie de ataque | Red interna/proxy | Solo puertos necesarios |

## 17. Plan de intervención

1. **P0:** rotar secretos, cerrar endpoints anónimos, eliminar roles del registro, restringir puertos y revisar firewall.
2. **P1 datos:** backup/restore de InfluxDB, Grafana y PostgreSQL; decidir retención de `uplink_raw`; establecer RPO/RTO.
3. **P1 ingestión:** timeout, retries acotados, métricas de recepción/escritura, deduplicación y buffer según RPO.
4. **P1 operación:** límites de contenedores, rotación de logs, healthchecks y readiness.
5. **P2 observabilidad:** métricas FastAPI/ingestor, dashboard operativo y alertas de freshness/backlog/cardinality/storage.
6. **P2 rendimiento:** límites de rango/export, filtros Flux y pruebas aisladas p50/p95/p99.
7. **P3 evolución:** escalar workers/caché/cola solo con evidencia de cuello de botella.

## 18. Arquitectura objetivo

```mermaid
flowchart LR
  CLIENT[Aplicaciones CORIOT/GeoStack/LIA] --> PROXY[Proxy TLS + auth + rate limit]
  PROXY --> API[FastAPI con policy por tenant/device]
  API --> PG[(PostgreSQL migrado y respaldado)]
  API --> INF[(InfluxDB privado con retención aprobada)]
  MQTT[MQTT TLS/ACL] --> ING[Ingestor no-root con counters]
  ING --> Q[Buffer durable opcional según RPO]
  Q --> INF
  NODE[Host/Docker exporter] --> MON[Prometheus externo]
  API --> MON
  ING --> MON
  INF --> MON
  GRAF[Grafana operativo] --> MON
  MON --> ALERT[Vigilante/Alertmanager]
```

El diseño conserva el monolito modular y añade aislamiento, persistencia y observabilidad. No requiere microservicios por ahora.

## 19. Especificación del vigilante

Usar [MONITORING_SPEC.md](MONITORING_SPEC.md). Sin modificar código pueden recopilarse health HTTP, `/metrics` de Influx/Grafana, Docker inspect/stats, `/proc`, sysstat, filesystem, cardinalidad y agregados Flux acotados. Requieren instrumentación: uplinks recibidos/procesados/escritos, retries, descartes, backlog, latencia, readiness de FastAPI, p95/p99 y backup success.

```mermaid
flowchart LR
  NODE[Node/system exporter] --> PROM[Prometheus externo]
  DOCKER[Docker/agent read-only] --> PROM
  INF[Influx metrics/metadata] --> PROM
  API[FastAPI health/metrics] --> PROM
  ING[Ingestor counters] --> PROM
  PROM --> ALERT[Alertmanager/vigilante]
```

## 20. Herramientas de consulta para LLM

Usar [READ_ONLY_TOOLS.md](READ_ONLY_TOOLS.md). Las operaciones deben ser allowlisted, acotadas por tiempo/filas/bytes, con scopes read-only y sin shell, Docker Socket, tokens administrativos o Flux arbitrario. Las fuentes efectivas de Fase 3 y los contratos propuestos están documentados allí.

## 21. Limitaciones

- La auditoría se ejecutó localmente como usuario `chirpstack`; firewall requirió root.
- No se instalaron dependencias ni exporters.
- No se provocaron fallos, reinicios, carga ni restore.
- No se imprimieron secretos ni payloads.
- Los conteos de logs son heurísticos; deben validarse con métricas estructuradas.
- El ingestor no tiene logs Docker, por lo que no es posible demostrar su tasa de recepción o errores.
- No se midieron tendencias de crecimiento suficientes para proyectar agotamiento.
- No se verificó la recuperabilidad de los SQL ni la existencia de snapshots externos.
- El `docker top` mal formateado de la auditoría generó eventos de error del daemon; se excluyeron de los errores de servicio.

## 22. Respuestas de cierre

1. **Estado real:** host y 7 contenedores activos; PostgreSQL healthy; Influx/FastAPI/Grafana responden; ingestor vivo; faltan healthchecks para la mayoría.
2. **Saturación:** no hay saturación sostenida; load/CPU históricos son bajos, con presión puntual de memoria libre e I/O wait.
3. **Almacenamiento InfluxDB:** 585.5 MB de engine, 492.7 MB TSM, 18.8 MB WAL y 256 KiB Bolt.
4. **Cada uplink:** un `sensor_uplink`, 0..N `gateway_rx` y opcionalmente un `uplink_raw`.
5. **Pérdida observada:** no se probó pérdida real, pero la pérdida potencial por error de escritura está confirmada por código.
6. **Condiciones de pérdida:** rechazo/timeout de Influx, reinicio del ingestor, almacenamiento lleno, ausencia de ACK durable y reentrega sin dedupe.
7. **Recuperación:** reconexión MQTT fija; no hay buffer durable ni restore probado.
8. **Retención:** telemetría indefinida; buckets de sistema 3 y 7 días.
9. **Riesgo de indefinida:** agotamiento de disco, compaction/WAL crecientes y consultas más costosas.
10. **Consumidores múltiples:** tags separan aplicaciones, pero faltan autorización por tenant, paginación, rate limits y contratos maduros.
11. **Monitoreo disponible:** health HTTP, Influx/Grafana metrics, Docker, sysstat, filesystem y queries agregadas.
12. **Instrumentación faltante:** métricas del ingestor, FastAPI, freshness, backlog, latencia, backups y errores de escritura.
13. **Prioridad:** P0 secretos/autorización/perímetro; P1 backups/retención/ingestión/límites; P2 observabilidad y rendimiento.
14. **No verificable:** firewall completo, backups recuperables, QoS/ACK MQTT efectivo, logs del ingestor, crecimiento histórico suficiente y RPO/RTO.

## 23. Anexo de evidencias y comandos

```text
free -h; swapon --show; df -hT; lsblk; findmnt -D
ip -brief address; ip route; ss -lntup; systemctl list-units
docker version; docker compose version; docker info
docker ps -a; docker inspect (sin Config.Env); docker stats --no-stream
docker system df -v; docker volume inspect; docker logs --since 24h/168h
docker exec influxdb du/find (solo lectura)
curl FastAPI /health /openapi.json y sondas acotadas
curl Influx /health /metrics; API metadata; Flux schema/cardinality/agregados
curl Grafana /api/health /api/datasources /api/search /api/alertmanager/...
sar -q/-u/-r/-W/-d -f /var/log/sysstat/sa01
journalctl -u docker --since '7 days ago'
find backup candidates y timers/cron
```

Evidencias complementarias: [BACKEND_AUDIT_REPORT.md](BACKEND_AUDIT_REPORT.md), [THREAT_MODEL.md](THREAT_MODEL.md), [IMPROVEMENT_ROADMAP.md](IMPROVEMENT_ROADMAP.md), [SERVER_OPERATIONAL_REPORT.md](SERVER_OPERATIONAL_REPORT.md), [INFLUXDB_AUDIT_REPORT.md](INFLUXDB_AUDIT_REPORT.md), [INGESTION_RELIABILITY_REPORT.md](INGESTION_RELIABILITY_REPORT.md), [DATA_RETENTION_REPORT.md](DATA_RETENTION_REPORT.md), [MONITORING_SPEC.md](MONITORING_SPEC.md), [READ_ONLY_TOOLS.md](READ_ONLY_TOOLS.md) y [SERVICE_INVENTORY.json](SERVICE_INVENTORY.json).
