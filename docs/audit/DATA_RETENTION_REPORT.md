# Retención y capacidad de datos

## Retención efectiva observada

La API de metadatos de InfluxDB devolvió tres buckets:

| Clase | Retención | Shard group | Estado |
|---|---:|---:|---|
| Sistema | 259.200 s (3 días) | 86.400 s (1 día) | Observada |
| Sistema | 604.800 s (7 días) | 86.400 s (1 día) | Observada |
| Usuario/telemetría | 0 s (sin expiración) | 604.800 s (7 días) | Observada |

El nombre del bucket de telemetría está declarado localmente en Compose, pero no se reproduce aquí. No se realizó una consulta `range(start: 0)` para determinar antigüedad mínima, por la restricción contra consultas históricas masivas.

## Antigüedad y crecimiento

- Último timestamp observado en ventana acotada de 30 días: aproximadamente `2026-12-01 15:22:37 UTC` para los tres measurements.
- No se determinó el primer timestamp disponible.
- No se pudo medir tamaño de shards, uso de disco, WAL, compaction ni crecimiento diario porque SSH fue rechazado.
- La retención indefinida implica crecimiento sin límite lógico; el riesgo operativo es alto si no existe política externa de capacidad o archivado.

## Mecanismos de eliminación y backups

La expiración de buckets de sistema es gestionada por InfluxDB. No se observó mecanismo de eliminación para el bucket de usuario. Backups, snapshots, cifrado, copias fuera del servidor y pruebas de restore no verificables.

## Hallazgos y criterios

| ID | Severidad | Estado | Recomendación | Criterio de aceptación |
|---|---|---|---|---|
| RET-001 | Alta | Confirmado | Aprobar retención por measurement/tenant y revisar si `uplink_raw` requiere indefinida | Política firmada y aplicada, con alerta de capacidad |
| RET-002 | Alta | No verificable | Medir disco, shards, WAL y crecimiento por día | Dashboard de capacidad y umbrales 70/85/95% |
| RET-003 | Crítica | No verificable | Probar backup y restore en entorno aislado | RPO/RTO demostrados y última ejecución registrada |
| RET-004 | Media | Confirmado | Documentar shard groups y relación con consultas | Consultas dentro del rango de retención y sin scans innecesarios |

## Recomendación de capacidad

No se estima capacidad máxima ni fecha de agotamiento: faltan tamaño actual, tasa sostenida, compaction, recursos y frecuencia real. La primera acción debe ser obtener esas métricas con permisos de solo lectura.

