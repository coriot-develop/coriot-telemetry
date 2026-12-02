# Roadmap de mejora

Orden propuesto por reducción de riesgo, preservando los contratos actuales.

## P0 — antes de exposición adicional

| Iniciativa | Resultado aceptable | Dependencias |
|---|---|---|
| Rotar y retirar secretos | Ningún secreto operativo en archivos, historial o logs; tokens revocados | Operaciones, gestor de secretos |
| Cerrar autorización | Registro público solo crea usuario normal; telemetría/reportes/snapshot requieren identidad y autorización por recurso/tenant | Modelo de tenant/dispositivo |
| Reducir exposición | Bases, InfluxDB y Grafana no publicados; TLS/ACL MQTT; red host eliminada o justificada | Red/proxy |

## P1 — confiabilidad y datos

| Iniciativa | Resultado aceptable |
|---|---|
| Política de escritura | Timeout, retry con backoff acotado, métricas y estrategia de duplicados; RPO documentado |
| Migraciones | Esquema PostgreSQL versionado; `create_all` fuera de producción; rollback probado |
| Health/readiness | Liveness barato y readiness de dependencias; Compose supervisa cada servicio |
| Límites | Rango máximo, paginación, exportación acotada, límite MQTT/body y errores consistentes |

## P2 — mantenibilidad y rendimiento medido

| Iniciativa | Resultado aceptable |
|---|---|
| Contratos y pruebas | `response_model` en rutas, pruebas HTTP de auth/autz/errores, integración aislada y contrato OpenAPI |
| Consultas | Filtrado/limitación en Flux, timeouts de cliente, medición p50/p95/p99 y memoria |
| Configuración | Settings tipados en startup/lifespan, dependencias fijadas con hashes/SBOM y CI de lint/type/security |
| Snapshot y réplicas | Escritura atómica o fuente durable; prueba con dos workers y reinicio sin corrupción |

## P3 — evolución condicionada por evidencia

Añadir caché, cola durable, pool ajustado o más workers solo si las métricas muestran cuello de botella o el RPO/RTO lo exige. Mantener un monolito modular mientras no exista una razón operativa para separar servicios.

## Protocolo de rendimiento aislado

Usar datos sintéticos y servicios efímeros. Medir por endpoint y tamaño de rango: throughput, p50/p95/p99, 4xx/5xx/timeouts, CPU, RSS, conexiones PostgreSQL/InfluxDB y backlog MQTT. Ejecutar baseline, carga sostenida y ráfaga con uno y varios workers; fijar criterios antes de medir. Nunca usar producción.

## Referencias oficiales

- [FastAPI deployment concepts](https://fastapi.tiangolo.com/deployment/concepts/)
- [Docker Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/)
- [InfluxDB Python client](https://docs.influxdata.com/influxdb/v2/api-guide/client-libraries/python/)
