# Backend Skill

## Purpose

Use this skill when working on the CORIOT backend in this repository. The goal is to help an agent make changes that fit the existing FastAPI, InfluxDB, and LoRaWAN ingestion patterns without losing project context.

## Project Snapshot

This backend is not a single-process CRUD app. It currently consists of:

- A FastAPI API under `app/`
- A LoRaWAN ingestor under `services/lorawan-ingestor/`
- PostgreSQL for auth data
- InfluxDB for telemetry
- A runtime JSON snapshot of active devices at `/runtime/devices-activos.json`

The API serves reads over telemetry and auth operations. The ingestor is the component that listens to MQTT uplinks and writes time-series data.

## How To Work In This Project

### Follow the current layering

Observed structure in the codebase:

- Routes live in `app/api/v1`
- Database dependencies live in `app/db`
- Auth logic lives in `app/auth`
- Schemas live in `app/schemas`
- SQLAlchemy models live in `app/models`
- Cross-route business logic can live in `app/services`

When adding non-trivial route logic, prefer pushing query construction, transformation, or file-generation logic into `app/services` or another focused helper module instead of bloating the route function.

### Preserve current route style

Patterns present in the API:

- FastAPI dependencies are injected with `Depends`
- Query parameter validation is declared inline with `Query`
- Errors are translated to `HTTPException`
- Route modules are relatively small and direct

Stay close to that style. Avoid introducing a framework-within-the-framework or a large abstraction layer unless the repository clearly moves in that direction.

### Respect current data ownership

The current ownership split is:

- FastAPI reads telemetry from InfluxDB
- FastAPI reads the active-device snapshot from the runtime filesystem
- The ingestor writes telemetry into InfluxDB
- The ingestor owns the active-device snapshot updates
- PostgreSQL is currently for auth data, not telemetry

Do not move telemetry state into PostgreSQL unless the task explicitly requires an architectural change.

## Integration Rules Detected From Code

### InfluxDB query rules

The API currently queries the `sensor_uplink` measurement for device telemetry.

Important observed conventions:

- Filter by `device_name` for API telemetry lookups
- Use Flux for shaping results
- Prefer doing aggregation in Flux when possible
- Use `pivot` when the API needs tabular output
- Exclude transport or protocol metadata when building report-oriented outputs if the current code already excludes it

The report service currently excludes these fields from Excel output:

- `dr`
- `f_cnt`
- `f_port`
- `adr`
- `confirmed`
- `dev_addr`
- `frequency`

If you expand reporting, keep the distinction between sensor variables and transport metadata explicit.

### Snapshot rules

`/api/v1/devices-activos` depends on `/runtime/devices-activos.json`.

Current behavior:

- Missing file returns `{"devices": []}`
- Invalid JSON also returns `{"devices": []}`

If you change this area, preserve that tolerant behavior unless the task explicitly asks for stricter failure semantics.

### Auth rules

Current auth behavior includes:

- JWT bearer auth with OAuth2PasswordBearer
- JWT payload fields `sub`, `user_id`, `roles`, `exp`, and `iat`
- Roles stored as lowercase values in `user_roles`
- `require_roles()` exists for authorization checks

If you add protected endpoints, prefer using the existing auth dependency utilities instead of inventing a second auth path.

## Coding Practices That Fit This Repo

### Keep changes narrow

This codebase favors small modules over broad refactors. Prefer:

- one focused service for one concern
- explicit helpers over deep inheritance
- small route functions that delegate

### Be careful with import-time configuration

Several modules validate environment variables at import time. Examples include:

- `app/db/influxdb.py`
- `app/db/auth.py`
- `app/auth/security.py`

That means seemingly small import changes can affect app startup. When adding dependencies, avoid introducing optional imports that unexpectedly hard-fail the process unless that is intended.

### Preserve current response shapes

Existing endpoints return simple JSON shapes or file streams. Do not silently redesign response payloads for existing routes.

For example:

- uplink history returns `device_name`, `count`, and `uplinks`
- latest uplink returns a single record
- report generation returns streamed Excel

Backward compatibility matters for current API consumers.

### Match the transformer style in the ingestor

The transformer code shows these patterns:

- flatten only numeric values from decoded sensor payloads
- skip booleans in decoded `object` payload flattening
- convert gateway numeric values into stable numeric field types
- keep gateway reception data in a separate measurement

If you change telemetry normalization, preserve field naming stability unless the task explicitly calls for a schema change.

## Testing Guidance For This Repo

Observed tests are concentrated in `services/lorawan-ingestor/tests`.

When adding or changing behavior:

- add tests close to the affected module when practical
- prefer focused tests that assert concrete outputs, as existing transformer tests do
- for Influx-related behavior, test query/output shaping where possible instead of relying only on manual verification

The repository currently shows strong examples of direct output assertions, especially around line protocol generation. Follow that style when extending ingestor logic.

## Operational Notes

### Compose usage

`compose.yaml` is the more representative local deployment file for the current environment.

It currently includes:

- `postgres-auth`
- `influxdb`
- `lorawan-ingestor`
- `fastapi`
- `grafana`

There is also `docker-compose.yaml`, which uses `emqx`. Do not assume both files represent the same operational target.

### Dockerfile note

The root `Dockerfile` installs dependencies directly with `pip install --no-cache-dir ...` and copies `./app` into `/code/app`.

If you add a Python dependency needed at runtime by FastAPI, update the root `Dockerfile`.

## Guardrails

- Do not invent integrations that are not wired in the code.
- Do not assume the ChirpStack SQLAlchemy session in `app/db/chirpstack.py` is active in request handling.
- Do not break the existing `/api/v1/devices/report` raw mode while extending reporting.
- Do not change the runtime snapshot path contract without updating both the API and the ingestor.
- Do not replace the current auth flow unless explicitly asked.

## Good Default Workflow For Future Agents

1. Read `app/main.py` and the relevant route module first.
2. Check whether the behavior belongs in the route, `app/services`, `app/auth`, or the ingestor.
3. Verify the real data source before changing query logic.
4. Preserve current response formats unless the task explicitly requests a change.
5. Rebuild or restart `fastapi` with compose when runtime validation is needed.
