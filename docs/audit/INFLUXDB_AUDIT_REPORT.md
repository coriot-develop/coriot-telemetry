# Auditoría operativa de InfluxDB

Fecha: 2026-12-01 UTC. Consultas limitadas a health, metadatos y agregaciones acotadas.

## Estado efectivo

| Elemento | Observación |
|---|---|
| Edición/versión | InfluxDB OSS 2.8.0 |
| Health | HTTP 200; `status=pass`; listo para queries/writes |
| API autenticada | Organizaciones y buckets accesibles con el token configurado; no se imprime |
| API sin autenticación | `/api/v2/orgs` y `/api/v2/buckets` devuelven 401 |
| Métricas | `/metrics` público; expone métricas internas y de solicitudes |
| Recursos host | No verificables por SSH |

## Organización lógica

La API de metadatos reportó una organización y tres buckets: dos de sistema y uno de usuario. El bucket de usuario corresponde al bucket de telemetría declarado en Compose; su nombre no se reproduce aquí para evitar divulgar información operativa innecesaria.

Se observaron tres measurements en el bucket de usuario:

- `sensor_uplink`: campos numéricos del objeto decodificado y metadatos del uplink.
- `gateway_rx`: recepción por gateway, RSSI/SNR, canal, CRC y ubicación cuando existe.
- `uplink_raw`: payload JSON crudo cuando `WRITE_UPLINK_RAW` está habilitado.

El esquema observado por metadatos contiene 11 tag keys y 80 field keys para el ámbito consultado. La implementación local usa como tags de `sensor_uplink`: `application_id`, `application_name`, `device_name`, `dev_eui`, `device_profile_name`, `tenant_name`, `region_config_id` y, para modulación, `code_rate`. Los fields incluyen variables del objeto, `dr`, `f_cnt`, `f_port`, `adr`, `confirmed`, `dev_addr`, `frequency` y parámetros de modulación.

## Actividad acotada

Consultas agregadas de los últimos 24 h, por field point, devolvieron:

| Measurement | Field points | Último timestamp observado en ventana de 30 días |
|---|---:|---|
| `sensor_uplink` | 472 | 2026-12-01 15:22:37 UTC aprox. |
| `gateway_rx` | 130 | 2026-12-01 15:22:37 UTC aprox. |
| `uplink_raw` | 144 | 2026-12-01 15:22:37 UTC aprox. |

Estos valores no son uplinks equivalentes: un uplink puede generar muchos fields y varios gateways. No permiten calcular pérdida sin contadores de mensajes.

## Cardinalidad y diseño

El esquema separa dimensiones de consulta frecuentes como tags y valores medidos como fields, lo que es razonable para las rutas actuales. Riesgos observables:

- `device_name`, `dev_eui`, `application_id`, `application_name`, `tenant_name` y `gateway_id` pueden crecer con el inventario; su cardinalidad real no se pudo consultar sin una extracción adicional de series.
- `uplink_raw` incrementa almacenamiento y no es necesario para todas las aplicaciones.
- Los nombres derivados del objeto pueden evolucionar sin contrato de esquema; no se observó control de versiones.
- No se midieron conflictos de tipo históricos ni series cardinality exacta.

## Consultas y rendimiento

Las consultas de API leen `sensor_uplink`, agrupan y ordenan en el proceso FastAPI. El límite de historial se aplica después de recuperar registros. Reportes y exportaciones pueden materializar grandes rangos. No se ejecutaron consultas grandes ni mediciones de CPU/memoria.

## Seguridad

- Health está disponible sin autenticación, comportamiento habitual para health checks.
- Metadatos API requieren token.
- `/metrics` está accesible sin autenticación y debe tratarse como superficie operativa; validar si el proxy lo restringe.
- El alcance efectivo del token no se pudo imprimir ni auditar por endpoint de permisos sin exponer información; debe verificarse con una cuenta de solo lectura y otra de escritura.
- TLS, bind address, usuarios, backups y permisos de volumen no verificables sin host/archivo de configuración efectivo.

## Hallazgos

| ID | Severidad | Estado | Evidencia | Criterio de aceptación |
|---|---|---|---|---|
| INF-001 | Alta | Confirmado | Bucket de usuario con `everySeconds=0` | Retención aprobada, almacenamiento monitorizado y política de borrado documentada |
| INF-002 | Media | Confirmado | `/metrics` público; `/api/v2/*` protegido | Métricas accesibles solo a red/identidad de monitoreo |
| INF-003 | Media | Riesgo potencial | 80 fields y crecimiento de tags; cardinalidad exacta no medida | Cardinalidad, series y tipos medidos periódicamente |
| INF-004 | Alta | No verificable | Sin logs/configuración de host | Errores de escritura/query y configuración efectiva consultables sin secretos |

