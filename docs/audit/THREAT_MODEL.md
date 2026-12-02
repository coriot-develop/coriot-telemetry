# Modelo de amenazas

Fecha: 2026-12-01 UTC. Modelo basado en inspección estática; no confirma exposición en producción.

## Activos

| Activo | Confidencialidad | Integridad | Disponibilidad |
|---|---:|---:|---:|
| JWT, usuarios, roles y contraseñas hash | Alta | Alta | Media |
| Telemetría, payload crudo y ubicación de gateways | Alta | Alta | Alta |
| Tokens y credenciales PostgreSQL/InfluxDB/MQTT/Grafana | Crítica | Crítica | Alta |
| Snapshot de dispositivos activos | Media | Media | Media |
| API y pipeline MQTT | Media | Alta | Alta |

## Actores y superficies

- Cliente anónimo o autenticado: API `:8000`, OpenAPI/Swagger y endpoints de auth, devices, stakes y settings.
- Atacante de red: puertos publicados de PostgreSQL, InfluxDB, Grafana y API; ingestor con red host.
- Broker/ChirpStack y gateways: MQTT `application/+/device/+/event/up`.
- Operador o proceso comprometido: Compose, volúmenes, `.env` y snapshot.
- Cadena de suministro: imágenes Docker, PyPI, PostgreSQL, InfluxDB y Grafana.

## Límites de confianza

```mermaid
flowchart LR
  U[Cliente HTTP] -->|sin auth en varias rutas| API[FastAPI]
  A[Usuario autenticado] -->|Bearer JWT| API
  MQTT[Broker MQTT] -->|uplink JSON| ING[Ingestor]
  ING -->|token| INF[(InfluxDB)]
  API -->|token| INF
  API -->|credenciales| PG[(PostgreSQL auth)]
  ING -->|bind mount| SNAP[/runtime snapshot/]
  API --> SNAP
  OPS[Operador / Compose] --> SECRETS[.env y Compose]
```

## Amenazas y controles

| ID | Amenaza | Evidencia/control actual | Estado |
|---|---|---|---|
| T-01 | Auto-registro con rol administrativo | `app/api/v1/auth.py:20-29`; `UserCreate.roles`; `normalize_roles` | Confirmado; control insuficiente |
| T-02 | Lectura de telemetría de otro dispositivo/tenant | Rutas filtran por `device_name`/`dev_eui` sin usuario | Confirmado estáticamente |
| T-03 | Acceso a secretos o falsificación JWT | Secretos en `.env`/Compose; JWT configurable | Presencia confirmada; exposición externa no verificable |
| T-04 | DoS por exportaciones/rangos grandes | CSV sin límite; agregación en memoria; límite posterior a consulta | Riesgo confirmado por código |
| T-05 | Pérdida de uplinks ante fallo de InfluxDB | `services/lorawan-ingestor/app/main.py:61-68` continúa tras error | Confirmado por código |
| T-06 | Compromiso por red/configuración | Puertos publicados, host network, credenciales por defecto, `grafana:latest` | Configuración confirmada; exposición real no verificable |
| T-07 | Inyección Flux | Valores se serializan con `json.dumps`; campos son constantes | No confirmada en filtros revisados |
| T-08 | Payload MQTT malicioso/sobredimensionado | JSON sin límite visible; TLS/ACL no verificables | Riesgo potencial |

## Controles objetivo

1. Bootstrap administrativo fuera del registro público y autorización por tenant/recurso.
2. Secretos fuera del árbol/Compose, rotación y mínimo privilegio.
3. Rangos y exportaciones acotados, paginación, límites de body/MQTT y rate limit.
4. MQTT con TLS/ACL; esquema/tamaño, deduplicación y retry durable según RPO.
5. Red interna por defecto, solo proxy/API publicados, imágenes inmutables y usuario no root.
6. Auditoría de accesos, métricas de latencia/error y alertas de pérdida.

## Referencias

- [OWASP API Security Top 10 2023](https://api-security.owasp.org/editions/2023/en/0x11-t10/)
- [OWASP API1: Broken Object Level Authorization](https://api-security.owasp.org/editions/2023/en/0xa1-broken-object-level-authorization/)
- [Docker Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/)
