# Especificación para vigilante centralizado

Fecha: 2026-12-01 UTC. Compatible conceptualmente con Prometheus mediante scraping HTTP; no se instaló ningún componente.

| Métrica | Fuente/método | Unidad/frecuencia | Disponibilidad actual | Alerta preliminar |
|---|---|---|---|---|
| `service_up` | HTTP `/health`, Influx `/health`, Grafana `/api/health` | 0/1, 15–30 s | Parcial: endpoints comprobados | 0 durante 2 sondeos |
| API request rate/errors/latency | FastAPI `/metrics` (faltante) o proxy | req/s, %, ms, 15 s | Faltante en API | 5xx >2%; p95 sobre SLO |
| Influx query/write errors | Influx `/metrics`, logs | count/s, 30 s | Métricas internas disponibles; logs no | incremento sostenido |
| Influx uptime | `influxdb_uptime_seconds` | s, 60 s | Disponible | caída/reset inesperado |
| Influx storage | host `df`, Docker volume, Influx metrics | bytes/%, 5 min | No verificable por SSH | 70/85/95% |
| Series cardinality | Influx metadata/CLI read-only | series, 15 min | No medida | crecimiento fuera de baseline |
| MQTT connectivity | ingestor metric/log o probe autorizado | 0/1, 30 s | No verificable; TCP 1883 inaccesible desde auditor | desconectado >60 s |
| Uplinks received | contador ingestor | messages/s, 15 s | Faltante | 0 durante ventana esperada |
| Uplinks written | contador ingestor/Influx | messages/s, 15 s | Faltante; solo field points observados | gap recibido-escrito |
| Write failures/retries | contador ingestor | count/s, 15 s | Faltante | cualquier incremento sostenido |
| Pending/backlog | cola o broker | messages, 30 s | Faltante | backlog creciente |
| Telemetry freshness | query agregada `max(_time)` acotada | seconds, 60 s | Se puede consultar; no endpoint dedicado | edad > umbral por dispositivo |
| Ingestion latency | timestamp recepción vs persistencia | ms, 30 s | Faltante | p95 sobre SLO |
| Container CPU/RAM/OOM/restarts | Docker/host exporter | %, bytes, count, 30 s | No verificable por SSH | >80%, OOM o reinicio |
| Backup last success/age | job/exporter de backups | timestamp/seconds, 5 min | No verificable | edad > RPO |

## Recomendación de exposición

Prometheus debe acceder a endpoints de métricas restringidos por red o autenticación. No exponer tokens, Docker Socket ni métricas de usuarios/agentes. Para InfluxDB y Grafana, restringir `/metrics` al vigilante; actualmente ambos endpoints respondieron públicamente desde el origen de auditoría.

## Umbrales

Los valores son iniciales, no SLO aprobados. Calibrar con baseline de siete días y definir por aplicación: frecuencia esperada de uplinks, RPO, RTO, p95 y capacidad de almacenamiento.

## Estado efectivo medido en Fase 3

| Indicador | Evidencia real | Estado |
|---|---|---|
| Host | Ubuntu 24.04.4, 4 vCPU, 7.7 GiB RAM, raíz 98 GiB/31%, uptime 21 días | Disponible localmente |
| CPU/carga | Load 0.26/0.14/0.10; sysstat promedio del día con 96.92% idle | Sin saturación sostenida observada |
| Memoria/swap | ~202 MiB libres instantáneos, ~5.1 GiB disponibles; swap ~1 MiB usado | Vigilar presión de memoria; sin swap sostenido |
| Contenedores | 7/7 activos, 0 reinicios, 0 OOMKilled | Disponible vía Docker local |
| Healthchecks | Solo PostgreSQL `healthy`; resto `none` | Instrumentación faltante |
| Influx storage | 585.5 MB de engine; 492.7 MB TSM; 18.8 MB WAL; 256 KiB Bolt | Medido dentro del contenedor |
| Influx cardinality | 355 series/30 días | Medida con query agregada |
| Ingestor | Proceso activo; 0 líneas Docker en 7 días | Estado vivo disponible; telemetría del proceso faltante |
| FastAPI | Uvicorn, 1 worker, `/health` 200; sin `/metrics`/readiness | Parcial |
| Grafana | Versión 12.3.3, health 200, 1 datasource, 1 dashboard, alert API 404 | Parcial |
| Backups | Dos SQL históricos; no backup Influx/Grafana específico observado | Insuficiente/no demostrable |

Los conteos de logs de InfluxDB y Grafana deben dividirse entre error funcional y ruido: Influx registró principalmente `unauthorized`/`context canceled`; Grafana repitió errores de plugins opcionales. El frontend recibió escaneos automatizados de rutas inexistentes. Los errores producidos por comandos de inspección Docker se excluyen del baseline.

## Arquitectura de monitoreo propuesta

```mermaid
flowchart LR
  NODE[Node/system exporter] --> PROM[Prometheus externo]
  DOCKER[Docker/agent read-only] --> PROM
  INF[Influx /metrics + metadata read-only] --> PROM
  API[FastAPI health/metrics] --> PROM
  ING[Ingestor counters/log exporter] --> PROM
  GRAF[Grafana health/metrics] --> PROM
  PROM --> ALERT[Alertmanager/vigilante]
```

En el estado actual solo InfluxDB y Grafana ofrecen métricas HTTP observables; host, Docker y backups requieren exporter/agente externo. FastAPI e ingestor requieren instrumentación adicional para métricas funcionales.

