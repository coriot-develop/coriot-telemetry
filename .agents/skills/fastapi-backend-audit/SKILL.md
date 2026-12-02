---
name: fastapi-backend-audit
description: Audita de forma segura un backend FastAPI con servicios IoT, bases de datos y Compose; genera evidencia, modelo de amenazas y roadmap sin modificar la aplicación.
---

# Auditoría de backend FastAPI

Usa esta skill cuando se solicite una auditoría técnica, de seguridad, rendimiento o resiliencia de este proyecto o de una variante equivalente.

## Límites

- Solo lectura sobre código, configuración y artefactos locales.
- No instalar dependencias, iniciar/reiniciar servicios, acceder a producción, cambiar bases de datos ni ejecutar carga.
- No mostrar secretos; al reportarlos, indicar archivo y líneas sin reproducir valores.
- Separar `confirmado`, `riesgo potencial` y `no verificable`.

## Procedimiento

1. Inventariar archivos con `rg --files`, entradas Docker/Compose, dependencias, puntos de entrada, routers, modelos, esquemas, jobs y almacenamiento.
2. Catalogar cada endpoint: método, ruta, entradas/salidas, validación, autenticación, autorización, dependencias, errores y pruebas.
3. Seguir los flujos MQTT/HTTP → transformación → almacenamiento → respuesta, identificando límites de confianza y estado compartido.
4. Revisar OWASP API Top 10/ASVS, autenticación JWT, BOLA/BFLA, secretos, inyección, SSRF, consumo de recursos, CORS/TLS, logs, imágenes y dependencias.
5. Revisar async/await, llamadas bloqueantes, límites/paginación, timeouts, pools, retries, idempotencia, carreras, shutdown y escalamiento horizontal.
6. Revisar tests y ejecutar solo compilación, lint/tests aislados disponibles y validación sintáctica de Compose. Registrar comandos, resultado y omisiones.
7. Contrastar recomendaciones con documentación oficial de FastAPI, Docker Compose, InfluxDB, Python y OWASP. No inferir producción desde archivos locales.

## Clasificación

- **Crítica**: compromiso probable, pérdida masiva de datos o control administrativo sin barrera efectiva.
- **Alta**: exposición importante, pérdida de datos, indisponibilidad o bypass de autorización con escenario plausible.
- **Media**: impacto acotado, degradación, deuda operacional o control incompleto.
- **Baja**: mejora defensiva o mantenibilidad con impacto limitado.
- **Informativa**: contexto, limitación o recomendación no urgente.

Cada hallazgo debe incluir ID, categoría, descripción, evidencia, archivo/líneas, severidad, impacto, probabilidad, estado, recomendación, esfuerzo, dependencias y aceptación.

## Entregables

Generar: `docs/audit/BACKEND_AUDIT_REPORT.md`, `docs/audit/THREAT_MODEL.md`, `docs/audit/IMPROVEMENT_ROADMAP.md`, `AGENTS.md` y este archivo. El informe debe incluir Mermaid, endpoints, seguridad, amenazas, rendimiento, resiliencia, pruebas, DevSecOps, matriz de hallazgos, arquitectura objetivo, plan, aceptación, limitaciones y madurez 0–5 o N/E.

## Comparación

En auditorías sucesivas conservar IDs estables, comparar severidad/estado/evidencia, marcar resueltos o regresiones y distinguir cambios de código de cambios de infraestructura no observables localmente.
