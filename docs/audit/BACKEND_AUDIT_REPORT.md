# Auditoría integral de backend FastAPI

Fecha: 2026-12-01 UTC. Alcance: inspección local del código, Compose, Dockerfiles, dependencias, runtime y pruebas. No se modificó la aplicación ni se accedió a producción.

## 1. Resumen ejecutivo

La separación entre API, autenticación, consultas InfluxDB e ingestor MQTT es entendible y la transformación de uplinks tiene pruebas unitarias útiles. Sin embargo, el estado no es apto para una exposición confiable sin resolver P0/P1: hay secretos en artefactos del proyecto, registro público con roles suministrados por el cliente, telemetría sin autenticación/aislamiento, exposición de red amplia y pérdida silenciosa de uplinks cuando InfluxDB falla.

No se confirmó exposición desde Internet, estado de backups, TLS/ACL reales ni vulnerabilidades concretas de paquetes. Esos puntos requieren validación operativa aislada.

## 2. Alcance y metodología

Se revisaron `app/`, `services/lorawan-ingestor/`, `compose.yaml`, ambos Dockerfile, requirements, `.env` sin reproducir valores, snapshot y tests. Se usó `rg`, lectura con números de línea, compilación, validación sintáctica de Compose y documentación oficial. Se clasificó cada conclusión como confirmada, potencial o no verificable.

Verificaciones ejecutadas:

| Comando | Resultado |
|---|---|
| `python3 --version` | Python 3.12.3 |
| `python3 -m compileall -q app services/lorawan-ingestor/app tests services/lorawan-ingestor/tests` | Pasa |
| `docker compose -f compose.yaml config --quiet` | Pasa |
| `python3 -m pytest -q tests/test_geostake_angle.py` | No ejecutable: `pytest` no instalado |
| `cd services/lorawan-ingestor && python3 -m pytest -q tests` | No ejecutable: `pytest` no instalado |

No se instalaron dependencias ni se iniciaron servicios.

## 3. Inventario tecnológico

| Área | Evidencia | Observación |
|---|---|---|
| API | `app/main.py:10-33`, FastAPI/Uvicorn | Routers auth, devices, stakes, settings y webhooks |
| Auth | `app/auth/*`, PostgreSQL 16 | SQLAlchemy, bcrypt/passlib, JWT HS256 configurable |
| Telemetría | `app/db/influxdb.py:27-40` | InfluxDB 2.8, cliente por request |
| Ingestor | `services/lorawan-ingestor/app/main.py:22-78` | MQTT → puntos InfluxDB → snapshot |
| Visualización | `compose.yaml:86-98` | Grafana con tag mutable |
| Dependencias | `Dockerfile:8-18`; `services/lorawan-ingestor/requirements*.txt` | API sin pins; ingestor con pins, sin lockfile/SBOM |
| Estado local | `device_registry.py:22-89` | memoria + JSON compartido |

No se encontraron migraciones, CI/CD, proxy TLS, locks/hashes, métricas o tracing en el árbol inspeccionado. `app/db/chirpstack.py:8-21` es código no usado por los routers revisados.

## 4. Arquitectura actual

```mermaid
flowchart LR
  CS[ChirpStack / Broker MQTT] --> ING[lorawan-ingestor]
  ING -->|sensor_uplink, gateway_rx, uplink_raw| INF[(InfluxDB)]
  ING --> SNAP[/runtime/devices-activos.json/]
  C[Cliente] --> API[FastAPI :8000]
  API -->|Flux| INF
  API -->|usuarios/settings| PG[(PostgreSQL :5432)]
  G[Grafana :3000] --> INF
```

El ingestor usa `network_mode: host` (`compose.yaml:41`); API, bases y Grafana publican puertos (`compose.yaml:6-7,22-23,67-68,90-91`).

### Dependencias

```mermaid
flowchart TD
  main[app.main] --> routers[routers v1]
  routers --> auth[auth/service + dependencies]
  routers --> pg[db/auth]
  routers --> influx[db/influxdb]
  devices[devices.py] --> reports[device_reports]
  geostake[geostake.py] --> crud[crud/geostake]
  ingmain[ingestor main] --> mqtt[mqtt_consumer]
  ingmain --> transform[transformers/chirpstack]
  ingmain --> writer[influx_writer]
  ingmain --> registry[device_registry]
```

### Flujo principal

```mermaid
sequenceDiagram
  participant B as MQTT
  participant I as Ingestor
  participant F as InfluxDB
  participant A as API
  B->>I: JSON uplink
  I->>I: parse topic, registry, transform
  I->>F: write points
  A->>F: Flux query
  F-->>A: tables
  A-->>A: merge, sort, serialize/export
```

## 5. Inventario de endpoints

| Método | Ruta | Entrada/salida | Auth observada |
|---|---|---|---|
| GET | `/health` | JSON status | Ninguna |
| POST | `/api/v1/auth/users` | `UserCreate` → `UserRead` | Ninguna |
| POST | `/api/v1/auth/login` | `LoginRequest` → JWT | Ninguna |
| GET | `/api/v1/auth/me` | Bearer → `UserRead` | Usuario |
| GET | `/api/v1/devices-activos` | snapshot JSON | Ninguna |
| GET | `/api/v1/devices/report` | device/year/month/resolution → XLSX | Ninguna |
| GET | `/api/v1/devices/by-dev-eui/{dev_eui}/uplinks` | rango/limit → JSON | Ninguna |
| GET | `/api/v1/devices/by-dev-eui/{dev_eui}/uplinks/latest` | rango → JSON/404 | Ninguna |
| GET | `/api/v1/devices/{device_name}/uplinks` | rango/limit → JSON | Ninguna |
| GET | `/api/v1/devices/{device_name}/uplinks/export` | start/stop → CSV | Ninguna |
| GET | `/api/v1/devices/{device_name}/uplinks/latest` | rango → JSON/404 | Ninguna |
| GET | `/api/v1/stakes/{device_name}/angle-history` | rango/limit → modelo GeoStake | Ninguna |
| GET | `/api/v1/settings/device` | → `DeviceSettingRead` | Ninguna |
| PUT | `/api/v1/settings/device` | `DeviceSettingUpdate` → modelo | `admin` |
| GET | `/api/v1/webhooks/health` | JSON status | Ninguna |

Implementación: `app/api/v1/auth.py:20-58`, `devices.py:29-227`, `geostake.py:17-73`, `settings.py:31-48`, `webhooks.py:7-8`. Los schemas validan parte de auth/settings/geostake; la mayoría de respuestas devices no declara `response_model`. La OpenAPI se deriva del código y no hay pruebas de contrato que la contrasten.

## 6. Diagnóstico funcional

- La ruta de reportes acota mes y ofrece agregación diaria (`app/services/device_reports.py:44-133`); no se ejecutó contra InfluxDB.
- Las consultas de uplinks agrupan todos los registros, ordenan en Python y aplican `limit` después (`app/api/v1/devices.py:248-260`).
- El export CSV no recibe `limit` ni un rango máximo (`devices.py:136-206,338-379`).
- Los rangos temporales inválidos se convierten en `time(v: ...)` y pueden producir error del backend sin normalización (`devices.py:300-305`).
- El snapshot inválido devuelve lista vacía, lo cual evita error pero confunde “sin dispositivos” con “snapshot corrupto” (`devices.py:31-38`).
- `settings` crea el registro por defecto durante un GET (`settings.py:17-34`), lo que hace que una lectura tenga efecto de escritura.
- La actualización de settings sí exige `admin` (`settings.py:37-48`), pero el alta de usuarios permite roles arbitrarios.

## 7. Auditoría de seguridad

### Hallazgos confirmados

#### SEC-001 — Secretos operativos en archivos del proyecto

- Categoría: secretos/cadena de suministro. Evidencia: `app/.env` y `compose.yaml:25-30,45-50,74-78,93-94`; valores omitidos intencionalmente.
- Severidad: **crítica**. Impacto: acceso a bases/Grafana o falsificación JWT si se copian o versionan. Probabilidad: alta mientras permanezcan en artefactos.
- Verificación: presencia confirmada; historial Git y exposición externa no verificables (no hay `.git`).
- Recomendación: rotar/revocar, retirar del árbol e historial, usar secretos montados o gestor externo y mínimo privilegio. Esfuerzo medio; depende de operaciones.
- Aceptación: escaneo de árbol/artefactos sin secretos, credenciales antiguas rechazadas y acceso limitado por servicio.

#### SEC-002 — Registro público con asignación de roles

- Categoría: API5/propiedad. `UserCreate.roles` acepta lista (`app/schemas/auth.py:4-10`); `register_user` no autentica (`app/api/v1/auth.py:20-29`); `create_user` persiste roles normalizados (`app/auth/service.py:48-59`).
- Severidad: **crítica**. Un solicitante puede registrarse con `admin` y luego pasar el control de `settings`.
- Verificación: confirmada por flujo estático; no se ejecutó HTTP por falta de pytest/dependencias.
- Recomendación: ignorar roles del registro, bootstrap administrativo fuera de la ruta pública y prueba negativa.
- Aceptación: usuario anónimo nunca obtiene rol privilegiado; solo un proceso de bootstrap autorizado puede crear admin.

#### SEC-003 — Telemetría y configuración de lectura sin autenticación/aislamiento

- Categoría: API1/API5. Devices, reportes, GeoStake y `GET /settings/device` no dependen de `get_current_user` (`devices.py:29-227`, `geostake.py:27-32`, `settings.py:31-34`).
- Severidad: **alta**. Expone telemetría, nombres, EUI y posiblemente ubicación a cualquier cliente que conozca/enumere identificadores.
- Verificación: confirmada estáticamente; exposición de red no verificable.
- Recomendación: autenticar, autorizar por tenant/dispositivo y aplicar deny-by-default.
- Aceptación: pruebas anónimas devuelven 401; usuario de tenant A no puede leer B; admin solo accede según política explícita.

#### SEC-004 — Consumo de recursos sin límites operativos suficientes

- Categoría: API4. Export CSV sin límite; consultas acumulan y ordenan en memoria; reportes Excel materializan filas (`devices.py:136-206,248-260`; `device_reports.py:79-101`).
- Severidad: **alta**. Puede agotar CPU/memoria y bloquear capacidad del servicio.
- Verificación: confirmada por análisis estático; impacto cuantitativo requiere carga aislada.
- Recomendación: máximo de rango/filas, paginación/streaming controlado, filtros y límites en Flux, rate limit y timeouts.
- Aceptación: pruebas de rango excedido devuelven 422/413; memoria y p95 cumplen umbrales acordados.

#### SEC-005 — Exposición de red y configuración débil en Compose

- Categoría: configuración. Puertos publicados, `network_mode: host`, credenciales por defecto y `grafana/grafana:latest` (`compose.yaml:6-98`).
- Severidad: **alta**. Amplía superficie de ataque y dificulta reproducibilidad. Exposición real y firewall no verificables.
- Recomendación: redes internas, publicar solo proxy/API, TLS, eliminar defaults, pins por digest y usuario no root.
- Aceptación: escaneo de puertos del entorno muestra solo superficies necesarias; imágenes reproducibles y secretos fuera del YAML.

#### SEC-006 — Falta de controles visibles de rate limit, CORS/TLS, headers y auditoría

- Categoría: API2/API4/API8. No se observan middleware ni proxy en `app/main.py:10-33` ni Compose.
- Severidad: media/alta según perímetro. No se afirma que falten en un proxy externo.
- Recomendación: verificar y documentar perímetro; añadir controles donde no existan.
- Aceptación: evidencia de TLS, CORS allowlist, headers, rate limits y logs de seguridad en el despliegue real.

No se encontró inyección Flux confirmada: los filtros interpolados se serializan con `json.dumps` y el campo se escoge internamente (`devices.py:241-245`). Tampoco hay evidencia de SSRF o deserialización insegura en el alcance revisado.

## 8. Modelo de amenazas

Está desarrollado en [THREAT_MODEL.md](THREAT_MODEL.md), con activos, actores, límites de confianza, amenazas T-01…T-08 y controles objetivo.

## 9. Rendimiento y concurrencia

- Las llamadas síncronas a InfluxDB se desplazan a threadpool (`devices.py:248-249`, `device_reports.py:68`, `crud/geostake.py:30`), mitigando bloqueo directo del event loop.
- `create_all` en startup es síncrono y puede bloquear arranque (`main.py:24-26`, `db/auth.py:29-33`).
- Se crea/cierra un cliente Influx por request (`db/influxdb.py:27-40`); no hay timeout explícito visible.
- El ingestor usa una sesión aiohttp reutilizable, pero `post` no fija timeout ni retry (`influx_writer.py:19-42`).
- El registro protege el diccionario con `asyncio.Lock`, pero escribe JSON de forma no atómica (`device_registry.py:36-60,83-89`).
- No se puede inferir throughput, p95/p99, CPU, memoria o tamaño de pools sin medición. El protocolo aislado está en `IMPROVEMENT_ROADMAP.md`.

## 10. Escalabilidad

La API puede escalar verticalmente, pero horizontalmente tiene riesgos: snapshot y estado del registry son locales, `create_all` compite entre workers, no hay política de pool/limits ni control de duplicación del ingestor. PostgreSQL e InfluxDB son dependencias centrales. No se justifica introducir microservicios, Redis o Kubernetes con la evidencia actual; primero deben medirse límites y RPO.

## 11. Confiabilidad y resiliencia

#### REL-001 — pérdida silenciosa de uplinks ante fallo de InfluxDB

- `InfluxWriter` relanza errores (`influx_writer.py:32-42`), pero `handle_message` los registra y continúa (`services/lorawan-ingestor/app/main.py:61-68`).
- Severidad: **alta**; probabilidad media/alta si InfluxDB falla. Confirmado por código.
- Recomendación: timeout, backoff, métrica/alerta y buffer/cola durable si el RPO lo requiere; definir duplicados e idempotencia.
- Aceptación: prueba de Influx caído demuestra recuperación o pérdida dentro del RPO documentado, sin pérdida silenciosa.

Otros puntos: MQTT reconecta cada 5 segundos (`mqtt_consumer.py:22-47`), pero no hay jitter ni límite visible; no hay graceful shutdown explícito del consumidor; solo PostgreSQL tiene healthcheck (`compose.yaml:12-15`); no se observan backups/restores ni estrategia de rollback.

## 12. Calidad y deuda técnica

Fortalezas: routers separados, servicios para reportes/ángulos, validación parcial, tests de transformadores. Deuda: configuración y conexiones al importar (`db/*.py`, `auth/security.py`), `create_all`, duplicación de lógica Flux entre devices/GeoStake, respuestas sin modelos, `app/db/chirpstack.py` desconectado y ausencia de lint/type/CI. La complejidad está concentrada en `devices.py` (379 líneas); no se ejecutó una herramienta de complejidad.

## 13. Pruebas

Existen pruebas unitarias del ingestor (`services/lorawan-ingestor/tests`) y ángulos (`tests/test_geostake_angle.py`). Cubren transformación, registry, writer mockeado, MQTT mockeado y cálculo angular. Faltan pruebas de rutas HTTP, OpenAPI/contrato, auth/autz, DB real aislada, límites, errores de Influx/MQTT, concurrencia, reinicio, recuperación y exportaciones. No se ejecutaron por falta de `pytest`.

## 14. Infraestructura y DevSecOps

Compose es válido, pero no hay límites de CPU/memoria, readiness completo, TLS/proxy, migraciones, backups documentados, CI/CD, SBOM, hashes ni escaneo visible. Dockerfiles copian código y la API instala dependencias sin pins (`Dockerfile:8-18`). El `runtime` es bind mount compartido y el snapshot no tiene escritura atómica.

## 15. Matriz de hallazgos

| ID | Categoría | Severidad | Verificación | Esfuerzo |
|---|---|---|---|---|
| SEC-001 | Secretos | Crítica | Confirmada estática | Medio |
| SEC-002 | Auth/roles | Crítica | Confirmada estática | Bajo/medio |
| SEC-003 | Autorización/BOLA | Alta | Confirmada estática | Medio/alto |
| SEC-004 | Recursos/DoS | Alta | Confirmada estática; impacto por medir | Medio |
| SEC-005 | Configuración/red | Alta | Configuración confirmada | Medio |
| SEC-006 | Perímetro | Media/alta | Proxy real no verificable | Medio |
| REL-001 | Pérdida de datos | Alta | Confirmada por código | Medio/alto |
| ARCH-001 | Migraciones/startup | Media | Confirmada estática | Medio |
| OPS-001 | Observabilidad/DR | Media | Ausencia en repo; producción no verificable | Medio/alto |
| QA-001 | Cobertura | Media | Confirmada por inventario/pytest ausente | Medio |

## 16. Arquitectura objetivo

```mermaid
flowchart LR
  P[Proxy TLS + rate limit] --> API[FastAPI modular]
  API --> AUTH[Auth + policy por tenant/device]
  API --> PG[(PostgreSQL migrado)]
  API --> INF[(InfluxDB privado)]
  BROKER[MQTT TLS/ACL] --> ING[Ingestor con retry y métricas]
  ING --> INF
  ING --> BUF[(Buffer durable opcional por RPO)]
  OBS[Logs estructurados + métricas + trazas] --- API
  OBS --- ING
```

La evolución mínima mantiene el monolito y añade controles, límites, migraciones, observabilidad y persistencia segura del snapshot. El buffer solo se incorpora si el RPO demuestra necesidad.

## 17. Plan de intervención priorizado

Seguir [IMPROVEMENT_ROADMAP.md](IMPROVEMENT_ROADMAP.md): P0 secretos/autorización/perímetro; P1 resiliencia/migraciones/health/límites; P2 contratos/pruebas/medición; P3 optimizaciones condicionadas por evidencia.

## 18. Criterios de aceptación

- Cero secretos en código, archivos, imágenes, logs y artefactos; rotación comprobada.
- Anónimo recibe 401 en datos; tenant cruzado recibe 403/404; roles no son autoasignables.
- Rangos/exportaciones excedidos se rechazan; queries tienen límite/timeout y p95/memoria medidos.
- Fallos de Influx/MQTT tienen recuperación y RPO/RTO documentados.
- Migraciones, health/readiness, rollback, pruebas HTTP/contrato y escaneo de dependencias pasan en entorno efímero.

## 19. Limitaciones

No se pudo verificar Internet/firewall, despliegue real, historial Git, secretos efectivos, TLS/ACL, backups, cargas, índices/retención Influx, configuración de workers, CORS del proxy ni vulnerabilidades de dependencias. No se accedió a servicios ni se modificó estado.

## 20. Conclusiones

El sistema tiene una base funcional y modular inicial, pero los controles de autorización, secretos, perímetro y entrega confiable de telemetría son prioritarios. No implementar mejoras hasta aprobar este diagnóstico; la secuencia P0→P1 reduce los riesgos más graves sin introducir complejidad distribuida prematura.

### Fuentes oficiales consultadas

- [OWASP API Security Top 10 2023](https://api-security.owasp.org/editions/2023/en/0x11-t10/)
- [FastAPI deployment concepts](https://fastapi.tiangolo.com/deployment/concepts/)
- [Docker Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/)
- [InfluxDB Python client](https://docs.influxdata.com/influxdb/v2/api-guide/client-libraries/python/)
