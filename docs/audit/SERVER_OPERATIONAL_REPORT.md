# Auditoría operativa del servidor CO-API

Fecha: 2026-12-01 UTC. Servidor objetivo: `172.20.10.200`.

## Resumen ejecutivo

Se verificó conectividad de lectura hacia tres servicios HTTP: FastAPI, InfluxDB y Grafana. Los tres respondieron correctamente durante la ventana de auditoría. InfluxDB reportó OSS 2.8.0 y estado `ready for queries and writes`; Grafana reportó base de datos correcta y versión 12.3.3; FastAPI respondió mediante Uvicorn y expuso 14 rutas OpenAPI.

No se pudo obtener el estado interno del servidor, contenedores, ingestor MQTT, CPU, memoria, discos, firewall, backups ni logs porque SSH fue rechazado por autenticación. Por tanto, “funcionando correctamente” solo puede afirmarse para los endpoints probados, no para la plataforma completa.

## Evidencia operativa

| Verificación | Resultado observado |
|---|---|
| TCP `:8000` | Abierto |
| TCP `:8086` | Abierto |
| TCP `:3000` | Abierto |
| TCP `:5433` | Abierto desde el origen de auditoría |
| TCP `:1883` | Cerrado o inaccesible desde el origen |
| `GET /health` | HTTP 200, `{"status":"ok"}` |
| `GET /api/v1/webhooks/health` | HTTP 200 |
| InfluxDB `/health` | HTTP 200, `pass`, listo para consultas/escrituras |
| Grafana `/api/health` | HTTP 200, database `ok`, versión 12.3.3 |
| SSH | No verificable: `Permission denied (publickey,password)` |

## Estado de máquina y plataforma

No verificable sin acceso autenticado al host:

- sistema operativo, uptime, carga, CPU asignada/disponible, RAM y swap;
- particiones, filesystem, espacio y crecimiento;
- Docker/Compose efectivos, contenedores, reinicios, OOM, límites, volúmenes y logs;
- interfaces, rutas, firewall y servicios fuera de Docker.

La métrica pública de InfluxDB anuncia 4 CPUs para ese proceso, pero no debe interpretarse como CPU asignada al host.

## Contenedores y arquitectura real observable

Los puertos accesibles son consistentes con el `compose.yaml` local, pero no prueban que el despliegue remoto sea idéntico. La arquitectura lógica observada es:

```mermaid
flowchart LR
  C[Clientes] --> API[FastAPI :8000]
  API --> INF[(InfluxDB :8086)]
  API --> PG[(PostgreSQL publicado :5433)]
  G[Grafana :3000] --> INF
  MQTT[Broker MQTT :1883] -. inaccesible desde auditor .-> ING[Ingestor]
  ING --> INF
  ING --> SNAP[/runtime snapshot/]
```

No se puede confirmar qué contenedor ejecuta el ingestor ni si está reiniciando. No se encontraron evidencias operativas de OOM, rotación de logs o límites.

## FastAPI en ejecución

- Título: `CORIOT-API`; versión OpenAPI declarada: `1.0.0`.
- Servidor HTTP: Uvicorn.
- Rutas publicadas: 14.
- `GET /health`: 200 en aproximadamente 4 ms.
- `GET /api/v1/devices-activos`: 200 en aproximadamente 8 ms, respuesta de 11.772 bytes.
- `GET /api/v1/settings/device`: 200 en aproximadamente 20 ms sin bearer token.
- `GET /api/v1/auth/me`: 401 sin token.
- Consulta acotada a dispositivo inexistente (`-1m`, `limit=1`): 200 en aproximadamente 26 ms.
- `/metrics`, `/ready` y `/readiness`: 404.

La sonda confirma exposición efectiva de rutas de lectura que el informe estático había marcado como no autenticadas. No se ejecutaron exportaciones ni consultas históricas amplias.

## InfluxDB y Grafana

InfluxDB respondió con versión efectiva 2.8.0, estado `pass` y API de metadatos autorizada mediante el token ya configurado localmente. `/api/v2/orgs` y `/api/v2/buckets` sin token devuelven 401. `/metrics` está público y responde; contiene métricas internas de proceso, uptime, organizaciones, buckets y solicitudes HTTP.

Grafana responde salud y métricas públicas. No se autenticó contra la interfaz ni se inspeccionaron dashboards.

## Respuestas a preguntas operativas

1. **¿El servidor funciona correctamente?** Parcialmente demostrado: los tres servicios HTTP probados están disponibles; host, contenedores e ingestor no verificables.
2. **¿InfluxDB tiene errores?** No se observaron errores en health, metadatos ni consultas agregadas acotadas. No se pudieron inspeccionar logs ni historial de errores.
3. **¿Qué se almacena?** `sensor_uplink`, `gateway_rx` y `uplink_raw`; detalles en `INFLUXDB_AUDIT_REPORT.md`.
4. **¿Retención?** Bucket de usuario sin expiración; buckets de sistema con 3 y 7 días. Ver `DATA_RETENTION_REPORT.md`.
5. **¿Puede perderse telemetría?** Sí, por el camino de error estático del ingestor; evidencia y garantías están en `INGESTION_RELIABILITY_REPORT.md`.
6. **¿Hay recuperación?** Hay reconexión MQTT estática; no se verificó recuperación del proceso, buffer durable ni backup/restauración.
7. **¿Soporta múltiples aplicaciones?** InfluxDB separa por tags de aplicación, pero CO-API no demuestra autorización por aplicación/tenant ni contratos paginados.
8. **¿Cómo se supervisa?** Health HTTP de servicios y métricas públicas de InfluxDB/Grafana; no hay endpoint de métricas/ready en FastAPI y el ingestor no fue observable.
9. **¿Qué falta?** Métricas de recepción, persistencia, fallos, backlog, latencia, edad de datos, MQTT, recursos, backups y autorización.
10. **¿Qué priorizar?** Credenciales/perímetro, autorización por recurso, confiabilidad de escritura, retención/backup, observabilidad y acceso operativo autenticado.

## Hallazgos operativos

| ID | Severidad | Estado | Evidencia | Recomendación |
|---|---|---|---|---|
| OPS-001 | Alta | Confirmado | SSH rechazado; no hay evidencia de acceso operativo seguro disponible para el vigilante | Proveer acceso de solo lectura auditado o agente de métricas, sin Docker Socket ni secretos |
| OPS-002 | Alta | Confirmado | `:5433`, `:8086` y `:3000` accesibles desde el origen | Restringir exposición a redes autorizadas y publicar solo el proxy/API necesario |
| OPS-003 | Media | Confirmado | FastAPI no tiene `/metrics`, `/ready` o `/readiness` | Añadir instrumentación y readiness en una intervención posterior |
| OPS-004 | Media | No verificable | Sin acceso a host/contenedores/logs | Verificar reinicios, OOM, límites, rotación y backups con credenciales operativas |

