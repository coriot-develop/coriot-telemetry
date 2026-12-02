# Auditoría de confiabilidad de ingestión

## Ciclo de vida observado

```mermaid
sequenceDiagram
  participant M as Broker MQTT
  participant C as MqttConsumer
  participant H as handle_message
  participant R as DeviceRegistry
  participant T as Transformer
  participant W as InfluxWriter
  participant I as InfluxDB
  M->>C: topic + JSON
  C->>C: decodifica, valida topic, agrega metadatos
  C->>H: payload
  H->>R: registra actividad y snapshot
  H->>T: construye sensor/gateway/raw points
  H->>W: POST line protocol
  W->>I: escritura HTTP
  I-->>W: status
  W-->>H: éxito o excepción
```

Evidencia: `services/lorawan-ingestor/app/mqtt_consumer.py:22-68`, `main.py:36-68`, `transformers/chirpstack.py:10-65` e `influx_writer.py:12-45`.

## Configuración y garantías

| Aspecto | Estado observado |
|---|---|
| Fuente | MQTT, tópico `application/+/device/+/event/up` |
| QoS | No especificado en `subscribe`; valor efectivo del cliente no verificable sin broker |
| Client ID | `lorawan-ingestor` por configuración local |
| Validación | JSON parseable y topic con regex; no hay schema ni límite de payload visible |
| Transformación | Un `sensor_uplink`, cero o más `gateway_rx`, opcional `uplink_raw` |
| Escritura | HTTP asíncrona, un POST por mensaje, todos los points del mensaje en un payload |
| Buffer/cola | No existe cola durable ni buffer persistente visible |
| Timeout/retry | No visible en `aiohttp.ClientSession.post`; MQTT reintenta conexión cada 5 s |
| Backoff | Intervalo fijo de 5 s, sin jitter visible |
| ACK de negocio | El handler retorna tras POST; no hay confirmación durable adicional |
| Idempotencia | No hay clave de deduplicación explícita; timestamps pueden repetir points |
| Backpressure | El consumidor espera al handler antes de procesar el siguiente mensaje |
| Snapshot | Memoria + escritura JSON no atómica dentro de `asyncio.Lock` |

## Escenarios de fallo

| Escenario | Comportamiento comprobable por código | Garantía |
|---|---|---|
| Influx no responde | POST lanza; `handle_message` registra excepción y continúa | Pérdida potencial confirmada; no durable |
| Influx rechaza | Igual que anterior para status >=400 | Pérdida potencial confirmada |
| MQTT se interrumpe | Sale del contexto, captura `MqttError`, espera 5 s y reconecta | Reconexión lógica; estado efectivo no probado |
| Reinicio del ingestor | Registry en memoria se pierde; snapshot existente no se carga | Actividad histórica del snapshot puede reiniciarse |
| OOM | Depende de runtime; no hay límites/estado verificable | No verificable |
| Disco lleno | Snapshot/Influx pueden fallar; no hay política de alerta visible | No verificable |
| Duplicados | No hay dedupe | Pueden persistirse duplicados |
| Fuera de orden | Se conserva timestamp del evento; no hay reordenamiento | Persistencia fuera de orden posible |
| Pendientes acumulados | No hay pendientes durables; el loop serializa | Mensajes pueden quedar en broker o perderse según QoS/ACK |

## Integridad observada

En las últimas 24 h se observaron 472 field points `sensor_uplink`, 130 `gateway_rx` y 144 `uplink_raw`. No son contadores comparables de uplinks recibidos/procesados/persistidos. No existen métricas del ingestor para construir un balance de extremo a extremo.

## Hallazgos

| ID | Severidad | Estado | Recomendación | Aceptación |
|---|---|---|---|---|
| ING-001 | Alta | Confirmado | Retry acotado, timeout, backoff y métrica de fallo; buffer durable si el RPO lo exige | Influx caído no produce pérdida fuera del RPO documentado |
| ING-002 | Alta | Confirmado | Contadores recibidos/procesados/escritos/rechazados/reintentados y latencia | Balance por ventana con alertas ante divergencia |
| ING-003 | Media | Confirmado | Validar esquema/tamaño y limitar payload MQTT | Mensajes inválidos se descartan con razón y métrica |
| ING-004 | Media | Confirmado | Idempotency key basada en aplicación, EUI, contador y tiempo | Reentrega no duplica telemetría semántica |
| ING-005 | Media | Riesgo potencial | Escritura atómica del snapshot y carga controlada al iniciar | Reinicio no corrompe ni reinicia silenciosamente el inventario |

No se provocaron fallos en producción. Las garantías de MQTT QoS, broker persistence, container limits y recuperación real quedan no verificables.

