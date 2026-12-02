# Auditoría técnica integral del backend FastAPI

Fecha de auditoría: 2026-12-01 UTC  
Alcance: inspección del workspace `/home/chirpstack/CO-API`, validaciones locales no destructivas y revisión de la configuración disponible. No se modificó código fuente ni configuración operativa, no se instalaron dependencias, no se reiniciaron servicios y no se ejecutaron pruebas de carga.

## 1. Resumen ejecutivo

El backend tiene una separación inicial razonable entre API, autenticación, consultas de InfluxDB y servicio ingestor MQTT. La transformación de uplinks cuenta con pruebas unitarias útiles y el Compose es sintácticamente válido.

La preparación para producción y escalamiento es **insuficiente sin correcciones P0/P1**. Los riesgos más importantes son:

- secretos y credenciales operativas almacenados en archivos del proyecto y Compose;
- alta de usuarios pública con roles controlados por el solicitante, lo que permite autoasignarse `admin`;
- endpoints de telemetría, configuración de lectura y salud sin autenticación ni control de tenant;
- exposición de puertos de bases de datos, Grafana y API, además de `network_mode: host` para el ingestor;
- pérdida potencial de uplinks cuando InfluxDB falla, porque la excepción se registra y el mensaje continúa su ciclo de consumo;
- estado local en memoria/JSON que se pierde al reiniciar y no es compatible de forma segura con réplicas;
- ausencia de migraciones, límites de recursos, health checks completos, métricas, trazas y pruebas de rutas.

No hay evidencia suficiente para afirmar la exposición real a Internet, la efectividad del firewall, el estado de backups, la configuración del broker MQTT/InfluxDB en ejecución ni los tiempos de respuesta. Esas conclusiones quedan explícitamente pendientes de validación operativa.

## 2. Alcance y metodología

Se revisaron los módulos de `app/`, `services/lorawan-ingestor/`, `compose.yaml`, ambos Dockerfile, archivos de dependencias, `.env`, snapshot de runtime, tests y documentación local. Se usó inspección de código y búsqueda estática de endpoints, dependencias, credenciales, excepciones, límites y configuración operacional.

Validaciones ejecutadas:

- `docker compose -f compose.yaml config --quiet`: **pasa**.
- `docker-compose -f compose.yaml config --quiet`: **pasa**.
- `python3 -m compileall -q app services/lorawan-ingestor/app tests services/lorawan-ingestor/tests`: **pasa**.
- `python3 -m pytest -q` en el ingestor: **no ejecutable**, porque `pytest` no está instalado; no se instalaron dependencias.
- No se pudieron ejecutar pruebas HTTP, integración con PostgreSQL/InfluxDB/MQTT, escaneo de dependencias ni pruebas de carga.

El workspace no contiene metadatos Git utilizables (`git status` devuelve que no es un repositorio); por tanto, no fue posible determinar si los secretos están versionados, revisar historial, ramas o controles CI/CD.

## 3. Inventario técnico

### Componentes

| Componente | Evidencia | Función |
|---|---|---|
| FastAPI/Uvicorn | `app/main.py:10-33`, `compose.yaml:60-84` | API HTTP bajo `/api/v1` y `/health` |
| PostgreSQL 16 | `compose.yaml:2-16`, `app/db/auth.py:10-29` | Usuarios, roles y configuración de dashboard |
| InfluxDB 2.8 | `compose.yaml:18-33`, `app/db/influxdb.py:9-40` | Telemetría y consultas Flux |
| Ingestor MQTT | `services/lorawan-ingestor/app/main.py:22-78` | Consume uplinks y escribe InfluxDB |
| Grafana `latest` | `compose.yaml:86-98` | Visualización |
| Snapshot JSON | `compose.yaml:53-56`, `app/api/v1/devices.py:25-38` | Lista de dispositivos activos |

### Dependencias y versiones

- Python base: `3.11-slim` en ambos Dockerfile (`Dockerfile:1`, `services/lorawan-ingestor/Dockerfile:1`). El intérprete de auditoría local es Python 3.12.3.
- Ingestor: `asyncio-mqtt==0.16.2`, `aiohttp==3.11.14`, `influxdb-client==1.49.0`, `paho-mqtt==1.6.1` (`services/lorawan-ingestor/requirements.txt:1-4`).
- API: dependencias instaladas directamente y sin versión en `Dockerfile:8-18`.
- No existe lockfile, hashes de paquetes, SBOM ni pipeline visible para auditoría de vulnerabilidades.

### Variables de entorno y persistencia

La API exige `DATABASE_URL_AUTH`, `INFLUXDB_URL`, `INFLUXDB_TOKEN`, `INFLUXDB_ORG`, `INFLUXDB_BUCKET` y `JWT_SECRET_KEY` al importar módulos (`app/db/auth.py:10-18`, `app/db/influxdb.py:9-24`, `app/auth/security.py:11-16`). El ingestor valida sus variables de InfluxDB en `services/lorawan-ingestor/app/config.py:22-47`.

Se observan valores sensibles en `app/.env:1-12`, credenciales explícitas en `compose.yaml:25-30,45-50,74-78,93-94` y valores operativos en `.env.example`. Los valores no se reproducen en este informe.

Volúmenes declarados: PostgreSQL, InfluxDB, configuración de InfluxDB, Grafana y bind mount de `runtime`. La API monta también `./app` dentro del contenedor (`compose.yaml:69-71`).

### Arquitectura y flujo de datos

```text
ChirpStack/MQTT :1883
        |
        v
lorawan-ingestor --(sensor_uplink/gateway_rx/uplink_raw)--> InfluxDB :8086
        |                                                       ^
        +--> /runtime/devices-activos.json                     |
                                                               |
Cliente --> FastAPI :8000 -- consultas Flux -------------------+
             |       |
             |       +--> PostgreSQL auth :5432
             +--> Grafana :3000 (consulta visual)
```

El ingestor usa `network_mode: host` (`compose.yaml:41`); los demás servicios usan la red de Compose. La API no usa la sesión de `app/db/chirpstack.py`, que es una dependencia separada y aparentemente obsoleta (`app/db/chirpstack.py:8-21`).

## 4. Diagnóstico funcional y catálogo de endpoints

Estado “implementado” significa que existe un handler; estado “verificado” solo aplica a las validaciones ejecutadas arriba. No se pudo verificar comportamiento HTTP contra dependencias reales.

| Método y ruta | Entrada/salida | Auth/permisos observados | Dependencias | Estado |
|---|---|---|---|---|
| `GET /health` | sin entrada; JSON `status` | Ninguna | proceso | Implementado; solo verificación estática (`app/main.py:29-31`) |
| `POST /api/v1/auth/users` | `UserCreate`; `UserRead` | Ninguna | PostgreSQL, bcrypt | Implementado; no probado HTTP (`app/api/v1/auth.py:20-29`) |
| `POST /api/v1/auth/login` | `LoginRequest`; JWT | Ninguna | PostgreSQL, bcrypt | Implementado; no probado HTTP (`auth.py:32-53`) |
| `GET /api/v1/auth/me` | Bearer JWT; `UserRead` | Usuario autenticado | PostgreSQL | Implementado; no probado HTTP (`auth.py:56-58`) |
| `GET /api/v1/devices-activos` | sin entrada; snapshot JSON | Ninguna | filesystem | Implementado; solo inspección (`devices.py:29-38`) |
| `GET /api/v1/devices/report` | `device_name`, `year`, `month`, `resolution`; XLSX | Ninguna | InfluxDB, openpyxl | Implementado; query no ejecutada (`devices.py:40-71`) |
| `GET /api/v1/devices/by-dev-eui/{dev_eui}/uplinks` | rango y `limit`; JSON | Ninguna | InfluxDB | Implementado; query no ejecutada (`devices.py:74-92`) |
| `GET /api/v1/devices/by-dev-eui/{dev_eui}/uplinks/latest` | rango; JSON/404 | Ninguna | InfluxDB | Implementado; query no ejecutada (`devices.py:95-114`) |
| `GET /api/v1/devices/{device_name}/uplinks` | rango y `limit`; JSON | Ninguna | InfluxDB | Implementado; query no ejecutada (`devices.py:117-134`) |
| `GET /api/v1/devices/{device_name}/uplinks/export` | rango; CSV | Ninguna | InfluxDB | Implementado; query no ejecutada (`devices.py:136-206`) |
| `GET /api/v1/devices/{device_name}/uplinks/latest` | rango; JSON/404 | Ninguna | InfluxDB | Implementado; query no ejecutada (`devices.py:208-227`) |
| `GET /api/v1/stakes/{device_name}/angle-history` | rango y `limit`; modelo Pydantic | Ninguna | InfluxDB, cálculo angular | Implementado; cálculo unitario indirecto no ejecutado por falta de pytest (`geostake.py:17-73`) |
| `GET /api/v1/settings/device` | sin entrada; configuración | Ninguna | PostgreSQL | Implementado; no probado HTTP (`settings.py:31-34`) |
| `PUT /api/v1/settings/device` | `DeviceSettingUpdate`; configuración | `admin` | PostgreSQL | Implementado; no probado HTTP (`settings.py:37-48`) |
| `GET /api/v1/webhooks/health` | sin entrada; JSON `status` | Ninguna | proceso | Implementado; solo inspección (`webhooks.py:7-8`) |

Problemas funcionales identificados: la consulta de InfluxDB acumula todos los registros y aplica `limit` después de agrupar/ordenar (`devices.py:248-260`), el export CSV no tiene límite de rango (`devices.py:136-206`) y los parámetros temporales libres pueden provocar errores de consulta del backend sin una respuesta 4xx normalizada (`devices.py:300-305`).

## 5. Diagnóstico de arquitectura y calidad

Aspectos positivos: routers separados, servicios para reportes y cálculo angular, dependencias FastAPI explícitas, modelos de entrada parcial y uso de `run_in_threadpool` para llamadas síncronas a InfluxDB (`devices.py:249`, `device_reports.py:68`, `crud/geostake.py:30`).

Deuda y acoplamiento:

- Configuración y conexiones se crean al importar módulos (`app/db/*.py`, `app/auth/security.py`), dificultando tests, rotación dinámica y startup controlado.
- `create_all` se ejecuta en startup (`app/main.py:24-26`, `app/db/auth.py:29-33`) en lugar de migraciones versionadas.
- Las rutas consultan y transforman InfluxDB directamente; hay duplicación entre `devices.py` y `crud/geostake.py` para rangos, agrupación y consultas Flux.
- Muchos endpoints no declaran `response_model`, por lo que los contratos son menos estrictos (`devices.py:29-227`).
- `app/db/chirpstack.py`, varios directorios vacíos y la documentación local contienen referencias obsoletas o no conectadas; `.skills/backend/SKILL.md:174` menciona un `docker-compose.yaml` que no está presente.
- No se observan type checks, lint, CI, migraciones, repositorios ni capa de casos de uso efectiva.

## 6. Diagnóstico de seguridad

### Hallazgos

#### SEC-001 — Secretos operativos en archivos de proyecto

- Categoría: gestión de secretos / cadena de suministro.
- Evidencia: valores de contraseña, token, URL con credenciales y clave JWT en `app/.env:1-12`; valores equivalentes en `compose.yaml:25-30,45-50,74-78,93-94` y `services/lorawan-ingestor/.env.example:1-13`.
- Impacto: compromiso de PostgreSQL, InfluxDB, Grafana o falsificación de JWT si los archivos se copian, publican, respaldan o versionan.
- Severidad: **Crítica, P0**.
- Verificación: **confirmado por inspección estática**; exposición externa e historial Git pendientes porque no hay metadata Git.
- Recomendación: revocar/rotar inmediatamente todas las credenciales, retirarlas del árbol, usar un gestor de secretos o secretos de Compose, y escanear historial y artefactos.
- Esfuerzo: bajo/medio. Dependencias: coordinación operativa y ventanas de rotación.
- Criterio de aceptación: ningún secreto real en archivos versionables; tokens rotados; el despliegue obtiene secretos desde el mecanismo aprobado y el scan de secretos pasa.

#### SEC-002 — Autoasignación de roles en el registro

- Categoría: autorización / OWASP API1 y API5.
- Evidencia: `UserCreate.roles` es entrada del cliente con valor por defecto (`app/schemas/auth.py:4-10`); `register_user` es público (`app/api/v1/auth.py:20-29`); `create_user` persiste `payload.roles` (`app/auth/service.py:48-59`).
- Impacto: un usuario puede solicitar el rol `admin` y luego usar endpoints protegidos por `require_roles("admin")`, incluyendo `PUT /api/v1/settings/device`.
- Severidad: **Alta, P0**.
- Verificación: **confirmado por inspección estática**; explotación HTTP no ejecutada.
- Recomendación: cerrar el registro público o permitirlo solo con invitación/administrador; ignorar roles enviados por el cliente y asignar un rol fijo seguro; crear el primer administrador mediante bootstrap controlado.
- Esfuerzo: bajo. Dependencias: política de onboarding.
- Criterio de aceptación: ningún registro público puede crear `admin`; una prueba de autorización demuestra 403 para usuario normal y 200 solo para administrador legítimo.

#### SEC-003 — Telemetría y configuración de lectura sin control de acceso

- Categoría: autenticación/autorización y aislamiento de datos.
- Evidencia: las rutas de `devices.py:29-227`, `geostake.py:17-73` y `settings.py:31-34` no declaran `Depends(get_current_user)` ni `require_roles`; solo la escritura en `settings.py:41` exige `admin`.
- Impacto: lectura no autorizada de ubicaciones de gateways, identificadores de dispositivos, datos de sensores y configuración; no existe control por tenant o recurso.
- Severidad: **Alta, P1** si el servicio es accesible fuera de una red confiable; media si está estrictamente aislado.
- Verificación: control de acceso ausente confirmado; exposición de red pendiente.
- Recomendación: definir matriz de permisos por endpoint y tenant, proteger telemetría y configuración, y evitar confiar en nombres de dispositivo aportados por el cliente.
- Esfuerzo: medio/alto. Dependencias: modelo de tenancy y consumidores actuales.
- Criterio de aceptación: tests de matriz 401/403/200 por rol, tenant y recurso.

#### SEC-004 — Servicios y administración expuestos por puertos host

- Categoría: configuración de infraestructura.
- Evidencia: `compose.yaml:6-7,22-23,67-68,90-91` publica PostgreSQL, InfluxDB, API y Grafana; `lorawan-ingestor` usa `network_mode: host` en línea 41; no se observan TLS, proxy, allowlists ni headers de seguridad.
- Impacto: superficie de ataque ampliada y posible acceso directo a bases de datos/administración.
- Severidad: **Alta, P1**; exposición efectiva pendiente de firewall/host.
- Recomendación: publicar solo el proxy/API necesario, eliminar `network_mode: host` salvo justificación, restringir bind addresses y segmentar redes. TLS y autenticación deben terminar en un punto controlado.
- Esfuerzo: medio. Dependencias: topología de despliegue.
- Criterio de aceptación: escaneo de puertos desde redes no confiables muestra solo los servicios autorizados y todas las conexiones administrativas están restringidas.

#### SEC-005 — MQTT sin TLS y configuración insegura por defecto

- Categoría: seguridad de transporte.
- Evidencia: `compose.yaml:45-47` usa host/puerto MQTT 1883; `config.py:23-27` permite host y credenciales por defecto; `mqtt_consumer.py:30-36` crea el cliente sin TLS visible.
- Impacto: captura/manipulación de uplinks y suplantación del broker si la red no es confiable.
- Severidad: **Alta, P1**.
- Verificación: configuración estática confirmada; capacidades del broker pendientes.
- Recomendación: MQTT sobre TLS, verificación de certificado, credenciales obligatorias, ACL por topic y client ID único por instancia.
- Esfuerzo: medio. Dependencias: configuración de ChirpStack/broker.
- Criterio de aceptación: conexión sin TLS o sin ACL es rechazada y un test de integración valida certificado y topic autorizado.

#### SEC-006 — Documentación OpenAPI y health endpoints sin política explícita

- Categoría: exposición de superficie.
- Evidencia: `FastAPI(...)` no deshabilita docs (`app/main.py:10-14`); `/health` y `/api/v1/webhooks/health` son públicos (`main.py:29-31`, `webhooks.py:7-8`).
- Impacto: enumeración de contratos y exposición de disponibilidad; no es por sí solo una vulnerabilidad, pero aumenta superficie.
- Severidad: **Media, P2**.
- Verificación: confirmado estáticamente.
- Recomendación: decidir explícitamente si docs se publican solo en entornos internos; separar liveness de readiness y limitar detalles.
- Esfuerzo: bajo.
- Criterio de aceptación: política documentada y comprobada por entorno.

Otros controles no evidenciados: rate limiting, límites de body, CORS, CSRF cuando aplique, rotación/revocación de JWT, protección contra password spraying, headers de seguridad, auditoría y escaneo de dependencias.

## 7. Rendimiento y concurrencia

- Las consultas síncronas de InfluxDB se envían al threadpool (`devices.py:248-249`, `device_reports.py:68`, `crud/geostake.py:30`), lo que evita bloquear directamente el event loop, pero consume hilos y no tiene límites de rango/tiempo uniformes.
- `get_influxdb_client()` crea un cliente por request y lo cierra en la dependencia (`app/db/influxdb.py:27-40`); no hay pool/reutilización ni timeouts configurados.
- El límite de uplinks se aplica después de traer todas las filas (`devices.py:252-260`); el export no limita volumen. Esto permite consumo elevado de memoria y CPU.
- Excel se construye completo en memoria (`device_reports.py:79-101`); el snapshot se serializa completamente en cada uplink (`device_registry.py:83-89`).
- Escrituras Influx del ingestor no tienen retry/backoff ni timeout explícito (`influx_writer.py:26-42`); cualquier error se relanza y luego se traga en `main.py:61-68`.
- No hay métricas de p50/p95/p99 ni mediciones de throughput. No se inventan resultados.

Plan de rendimiento propuesto, fuera de producción: dataset sintético en Influx/DB aisladas; endpoints representativos con rangos 1 h/1 d/30 d; 1/10/50/100 RPS; medir p50/p95/p99, errores, bytes, memoria, CPU, threadpool, conexiones, cardinalidad y lag del ingestor. Criterios deben fijarse antes de probar; abortar ante error sostenido o saturación.

## 8. Escalabilidad y disponibilidad

El API es mayormente stateless salvo el snapshot compartido; el ingestor mantiene `devices` en memoria y escribe un único JSON (`device_registry.py:22-89`). Un reinicio pierde el contador y la lista hasta recibir nuevos uplinks. Dos réplicas pueden sobrescribir el snapshot y duplicar conteos. No hay coordinación distribuida, elección de líder ni idempotency key.

El ingestor usa un único proceso y un único client ID por defecto (`config.py:28`, `compose.yaml:35-43`). Escalarlo sin rediseño puede causar sesiones MQTT competidoras y efectos duplicados. La escritura de snapshot tampoco es atómica: escribe directamente el archivo en `device_registry.py:87-89`, por lo que una interrupción puede dejar JSON parcial.

Disponibilidad observada:

- solo existe un health check de PostgreSQL (`compose.yaml:12-16`);
- FastAPI depende de `service_started` para Influx, no de readiness (`compose.yaml:80-84`);
- no hay healthcheck del API, Influx, ingestor o Grafana;
- startup ejecuta `create_all`, operación bloqueante y no migrada (`main.py:24-26`);
- no hay estrategia documentada de backup/restore, rollback, migración ni continuidad.

## 9. Observabilidad

Hay logs de texto básicos en el ingestor (`main.py:15-19`, `mqtt_consumer.py:25-68`, `influx_writer.py:39-42`) con timestamps y algunos identificadores. No se observan logs estructurados, request ID, correlación, métricas Prometheus, tracing, auditoría de login/cambios administrativos ni alertas. Los logs pueden incluir `dev_eui`, nombres de dispositivos, topics y textos de error de dependencias.

Diagnóstico operativo: **insuficiente** para demostrar latencia, pérdida de uplinks, estado de dependencias, saturación o comportamiento por tenant.

## 10. Infraestructura y despliegue

Hallazgos principales:

- imágenes con tags mutables (`grafana/grafana:latest`) y dependencias API sin pin (`Dockerfile:8-18`);
- contenedores sin `USER` no root visible y sin límites de CPU/memoria/PIDs;
- bind mount del código `./app` en el contenedor de API, no ideal para una imagen reproducible (`compose.yaml:69-70`);
- no hay migraciones ni comandos de release;
- `depends_on` no garantiza readiness de Influx ni MQTT;
- no existe CI/CD visible, firma de imágenes, SBOM, lockfile ni verificación de hashes;
- `.env` y el ejemplo tienen permisos `664`, por lo que no son privados frente a todos los usuarios del grupo del sistema.

## 11. Estrategia de pruebas

La cobertura existente está concentrada en el ingestor: transformación de line protocol, gateways, payload raw, resumen de dispositivo, registry, writer y consumer. No hay tests FastAPI visibles.

Pruebas faltantes prioritarias:

| Prioridad | Prueba | Criterio de aceptación |
|---|---|---|
| P0 | Registro con `roles=["admin"]` | rechazado/ignorado; nunca crea admin |
| P0 | Secret scan y verificación de rotación | cero secretos reales en árbol/artefactos |
| P1 | Matriz auth por endpoint/rol/tenant | 401/403/200 según política |
| P1 | TestClient de todos los routers | contratos, códigos, validación y errores estables |
| P1 | Influx caído/lento | timeout controlado, 502/503, sin bloqueo ni fuga de cliente |
| P1 | Escritura Influx fallida | retry/backoff o cola durable; no pérdida silenciosa |
| P1 | Snapshot truncado/concurrente | lectura segura y escritura atómica |
| P2 | Rangos inválidos y export grande | 4xx y límites; memoria acotada |
| P2 | JWT expirado, algoritmo inválido, usuario desactivado | rechazo consistente |
| P2 | PostgreSQL duplicado concurrente | 409 estable, sin 500 por carrera |
| P2 | MQTT TLS/ACL y reconexión | certificado verificado, backoff y client ID único |
| P2 | Contract/OpenAPI | esquema publicado coincide con respuestas |
| P3 | carga y soak en entorno aislado | umbrales p50/p95/p99 y error definidos |
| P3 | backup/restore y rollback | RPO/RTO demostrados en simulación |

## 12. Matriz consolidada de hallazgos

| ID | Severidad | Prioridad | Estado |
|---|---|---|---|
| SEC-001 secretos en archivos | Crítica | P0 | Confirmado estático |
| SEC-002 autoasignación de roles | Alta | P0 | Confirmado estático |
| SEC-003 telemetría sin auth/tenant | Alta condicional | P1 | Ausencia confirmada; exposición pendiente |
| SEC-004 puertos y host network | Alta | P1 | Configuración confirmada; exposición pendiente |
| SEC-005 MQTT sin TLS visible | Alta | P1 | Configuración confirmada |
| REL-001 pérdida silenciosa al fallar Influx | Alta | P1 | Confirmado por flujo de excepciones |
| REL-002 snapshot local no atómico/no distribuido | Alta | P1 | Confirmado estático |
| REL-003 readiness, migraciones y backups ausentes | Alta | P1 | Ausencia en workspace; operación pendiente |
| PERF-001 consultas/export sin límite de rango efectivo | Alta | P1 | Confirmado estático |
| SUP-001 dependencias/imágenes no reproducibles | Media | P2 | Confirmado estático |
| OBS-001 métricas/tracing/correlación ausentes | Media | P2 | No evidenciados |
| QA-001 ausencia de pruebas HTTP/integración | Media | P2 | Confirmado por inventario |
| SEC-006 docs/health policy no explícita | Media | P2 | Confirmado estático |

## 13. Arquitectura objetivo propuesta

Mantener el monolito API y el ingestor separados, sin introducir microservicios por defecto:

```text
Proxy TLS/WAF/rate limit
          |
     FastAPI API (réplicas stateless)
       |             |
  Auth PostgreSQL   InfluxDB (solo red interna)
          ^             ^
          |             |
  migraciones     ingestor MQTT con TLS
                         |
                 cola/retry durable solo si el RPO lo exige
```

Cambios arquitectónicos mínimos: configuración tipada por startup/lifespan, migraciones Alembic o equivalente, repositorios/servicios para consultas, autorización por tenant/recurso, límites de rango, clientes con timeout y retry controlado, health/readiness separados, snapshot atómico o lectura desde una fuente durable, y observabilidad estándar. Una cola durable solo debe incorporarse si las pruebas demuestran que la pérdida temporal de uplinks no es aceptable.

## 14. Plan incremental de intervención

### Fase P0 — Contención inmediata

1. Rotar todos los secretos y revisar dónde fueron copiados.
2. Cerrar o corregir el alta pública y eliminar la aceptación de roles desde el cliente.
3. Confirmar perímetro de red y bloquear accesos directos a PostgreSQL, InfluxDB y Grafana.
4. Congelar cambios de esquema manuales mientras se define migración.

### Fase P1 — Riesgo operativo y exposición

1. Aplicar autenticación/autorización y aislamiento de tenant a telemetría y settings.
2. Configurar TLS/ACL MQTT, timeouts, retry/backoff y política explícita de pérdida/duplicado.
3. Añadir límites máximos de rango, paginación/consulta limitada en Influx y export seguro.
4. Añadir readiness, healthchecks por dependencia, graceful shutdown y migraciones.
5. Hacer snapshot atómico y diseñar recuperación/idempotencia del ingestor.

### Fase P2 — Calidad y operación

1. Pin de dependencias/imágenes, lockfile, hashes, SBOM y escaneo CI.
2. Tests HTTP, integración, seguridad, contratos y fallos.
3. Logs estructurados, request ID, métricas, trazas y alertas.
4. Ejecutar como usuario no root y definir límites de recursos.

### Fase P3 — Escalamiento medido

1. Benchmark controlado y pruebas de soak.
2. Ajustar pool, workers y cardinalidad basándose en mediciones.
3. Validar backup/restore, rollback y RPO/RTO.
4. Solo después evaluar cola durable, cache o componentes adicionales.

## 15. Propuesta de `AGENTS.md`

```markdown
# AGENTS.md

## Propósito
Backend IoT con FastAPI, PostgreSQL para autenticación, InfluxDB para telemetría y un ingestor MQTT para uplinks LoRaWAN. No hay frontend en este repositorio.

## Arquitectura
- API: `app/`, rutas bajo `/api/v1`.
- Ingestor: `services/lorawan-ingestor/`.
- Persistencia: PostgreSQL auth, InfluxDB telemetry, runtime snapshot solo como vista derivada.
- Compose representativo: `compose.yaml`.

## Desarrollo
- Leer la ruta afectada, su servicio y sus dependencias antes de editar.
- Mantener routers delgados; mover consultas y transformación a servicios.
- Mantener contratos existentes salvo cambio explícito y documentado.
- Toda entrada externa requiere esquema, límites y validación temporal.

## Seguridad
- Nunca guardar secretos en código, `.env`, ejemplos, logs, imágenes o commits.
- Rotar secretos expuestos y usar el mecanismo de secretos del despliegue.
- El registro nunca acepta roles privilegiados desde el cliente.
- Todo endpoint de datos exige autenticación y autorización por recurso/tenant.
- MQTT e InfluxDB usan TLS, ACL y timeouts en producción.

## Datos y esquema
- Las tablas se cambian mediante migraciones versionadas; no usar `create_all` como migración de producción.
- Validar compatibilidad de campos Flux y preservar nombres de mediciones.
- Escrituras de ingestor deben tener política explícita de retry, duplicados y pérdida.

## Pruebas obligatorias
- Unitarias para reglas puras.
- API/contrato para cada endpoint y códigos 401/403/404/422/5xx.
- Integración aislada con PostgreSQL, InfluxDB y MQTT.
- Seguridad, concurrencia, límites de rango y recuperación ante fallos.
- No ejecutar carga contra producción.

## Producción
- No reiniciar, migrar, borrar datos ni cambiar secretos sin autorización y plan de rollback.
- Verificar readiness, backups, logs, métricas y alertas antes de desplegar.
- Ejecutar contenedores no root, con imágenes y dependencias fijadas.

## Criterios de aceptación
Código, tests, contrato OpenAPI, seguridad, observabilidad y plan de rollback revisados; evidencia de validación adjunta; ningún secreto divulgado.
```

## 16. Propuesta de `SKILL.md`

```markdown
# Backend FastAPI CORIOT

## Descripción
Mantener de forma segura la API FastAPI y el ingestor LoRaWAN/MQTT sin romper contratos, persistencia ni operación.

## Activación
Usar cuando se solicite modificar rutas, auth, consultas InfluxDB, modelos SQLAlchemy, transformación MQTT, Compose, observabilidad o pruebas del backend.

## Inspección
1. Leer `AGENTS.md`, `app/main.py` y el módulo afectado.
2. Identificar propietario de datos: PostgreSQL, InfluxDB o snapshot.
3. Revisar auth, límites, errores, concurrencia, logs y compatibilidad.
4. Buscar secretos, dependencias y cambios de esquema.
5. Definir pruebas y rollback antes de editar.

## Implementación
1. Aplicar el cambio en la capa correcta: router, servicio, auth, db o ingestor.
2. Mantener response shapes y nombres de campos salvo autorización explícita.
3. Añadir validación, autorización, timeout y manejo de errores.
4. Añadir o actualizar tests cercanos al cambio.
5. No introducir componentes distribuidos sin evidencia de necesidad.

## Validaciones obligatorias
- Compilación y lint/type check disponibles.
- Tests unitarios y API afectados.
- Compose/configuración válida sin imprimir secretos.
- Revisión de logs, timeouts, límites y permisos.
- Verificación de migración y rollback si cambia el esquema.

## Restricciones
No instalar dependencias, tocar producción, reiniciar servicios, ejecutar carga destructiva ni exponer secretos sin autorización expresa.

## Resultado
Informar cambios, archivos/líneas, pruebas ejecutadas y no ejecutadas, riesgos, compatibilidad, migración, rollback y criterios de aceptación pendientes.
```

## 17. Limitaciones y evaluación final

No se verificaron servicios vivos, DNS, firewall, TLS, credenciales, permisos del broker, retención de InfluxDB, backups, tráfico real, latencias, consumo, concurrencia ni exposición externa. Tampoco se pudieron ejecutar tests porque el entorno carece de `pytest` y la instalación estaba prohibida.

Evaluación final: el backend está **funcionalmente encaminado pero no preparado para declararse listo para producción o escalamiento horizontal** con la evidencia disponible. Puede continuar en un entorno controlado únicamente después de contener secretos y autorización, restringir la superficie de red y establecer una política de recuperación de uplinks. La certificación de producción requiere repetir la auditoría con acceso de solo lectura al entorno desplegado, métricas, inventario de imágenes/dependencias, pruebas de integración y un plan probado de backup/restore y rollback.
