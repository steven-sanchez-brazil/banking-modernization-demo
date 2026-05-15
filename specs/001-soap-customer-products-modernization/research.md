# Research: Customer Products Inquiry — SOAP → REST

**Branch**: `001-soap-customer-products-modernization` | **Date**: 2026-05-15

## 1. XML Processing Stack

**Decision**: lxml (validación XSD + parsing) + xmltodict (dict conversion)

**Rationale**: lxml es el único binding Python que expone `xmlschema.validate()` con
diagnósticos de error precisos necesarios para validar requests SOAP contra el XSD
antes de procesar. xmltodict complementa con conversión XML→dict idiomática que
preserva la estructura de elementos SOAP. La combinación separa responsabilidades:
lxml valida, xmltodict serializa/deserializa.

**Alternatives considered**:
- `xml.etree.ElementTree` (stdlib): no soporta validación XSD completa; descartado.
- `zeep` (cliente SOAP): orientado a consumo, no a servicio; innecesario para el
  lado servidor. Descartado.
- `spyne`: framework SOAP completo; excesivo para un demo; introduce acoplamiento
  de framework en Domain. Descartado (viola Principio I).

---

## 2. Fan-Out Paralelo con Timeouts

**Decision**: `asyncio.gather` con `asyncio.wait_for` por core; FastAPI async nativo

**Rationale**: FastAPI es ASGI nativo. Usar `asyncio.gather(*[asyncio.wait_for(core_query(), timeout=0.8) for core_query in cores])` permite fan-out a los 5 cores (familias de producto) en paralelo con timeout individual de 800ms y timeout global de 1500ms via `asyncio.wait_for` externo. Los cores que levanten `asyncio.TimeoutError` se marcan como `PARTIAL_SUCCESS` sin abortar el resto. Esta estructura es testeable con `pytest-asyncio` y no requiere threads.

**Alternatives considered**:
- `concurrent.futures.ThreadPoolExecutor`: compatible pero mezcla modelo de threads
  con async; mayor overhead de contexto. Descartado en favor de asyncio puro.
- `anyio` task groups: equivalente funcional pero añade dependencia extra; FastAPI
  ya incluye anyio transitivamente. Descartado por YAGNI.

---

## 3. Logging Estructurado

**Decision**: `structlog` con `JSONRenderer` + processor de enmascaramiento

**Rationale**: structlog provee un pipeline de processors componibles donde el
enmascaramiento de datos sensibles (FR-012) se implementa como un processor
`MaskSensitiveFields` que intercepta valores antes del render final. Los campos
`correlationId`, `timestamp`, `level`, `message`, `service` son obligatorios por
la constitución (Principio IV) y se configuran como campos bound por defecto.
python-json-logger tiene menos flexibilidad en el pipeline de transformación.

**Alternatives considered**:
- `python-json-logger`: simplifica setup pero no provee processors composables
  para enmascaramiento. Descartado.
- `loguru`: API más ergonómica pero pipeline de transformación menos flexible;
  menor adopción en ecosistema bancario enterprise. Descartado.

**Processor de enmascaramiento** — campos siempre enmascarados en logs:
`DocumentNumber`, `AccountNumber`, `ProductId`, `Last4`, `LinkedAccount`,
`LinkedCardLast4`, `CustomerName`, `StatementDate`, `NextDueDate`, `MaturityDate`,
`OpenedAt`, `LastAccrualDate`, importes monetarios (`Balance`, `CreditLimit`, etc.).
Formato: `"***"` (sin longitud que filtre información).

---

## 4. OpenTelemetry

**Decision**: `opentelemetry-sdk` + `ConsoleSpanExporter` en local

**Rationale**: El spec exige trazabilidad distribuida con OTel (Principio IV) pero
en modo demo el exportador es consola. `opentelemetry-instrumentation-fastapi`
instrumenta automáticamente las requests HTTP. Los spans se correlacionan con el
`correlationId` del negocio via `span.set_attribute("correlation.id", ...)`.
El exportador es intercambiable sin tocar el código (sólo config) — demostración
del Principio I aplicado a observabilidad.

**Alternatives considered**:
- Jaeger local (Docker): más fidelidad productiva pero añade dependencia al
  docker-compose; aumenta fricción del demo. Deferred — puede añadirse como
  `compose --profile otel`.
- Sin OTel (sólo structlog): no cumple Principio IV de la constitución. Descartado.

---

## 5. PostgreSQL Connection Pool

**Decision**: `psycopg.AsyncConnectionPool` gestionado en FastAPI `lifespan`,
conectado a BD PostgreSQL existente (legacy); acceso exclusivo vía stored function
`fn_get_customer_products()` — sin DDL, sin lectura directa de tablas.

**Rationale**: psycopg 3 nativo async con `AsyncConnectionPool` es el patrón
recomendado para FastAPI: el pool se inicializa en `lifespan` y se cierra en
shutdown. Mínimo 2, máximo 10 conexiones. El pool se inyecta via `app.state.db_pool`.
**La BD no se crea**: credenciales 100% por variables de entorno. El acceso a
la BD es siempre a través de `fn_get_customer_products()` — una única función
que el equipo DBA expone como contrato estable. La Lambda nunca accede a tablas
directamente, lo que cumple el Principio I (desacoplamiento del schema interno).

**Strangler Fig + mínimo privilegio (Principio III)**: el usuario de BD solo necesita
permisos `EXECUTE` sobre `fn_get_customer_products()`. No requiere `SELECT` sobre
ninguna tabla individual — el SP es el punto de acceso.

**Alternatives considered**:
- `asyncpg`: más rápido pero sin soporte `psycopg` v3. Descartado (DRY).
- `SQLAlchemy 2.x async`: ORM innecesario; YAGNI. Descartado.
- Conexión por request (sin pool): no tolerable. Descartado.
- Crear BD en docker-compose: viola Strangler Fig. Descartado.

---

## 6. Patrón Stored Function — Única Llamada SQL por Invocación

**Decision**: `PostgresProductRepository` ejecuta **una única llamada**
`SELECT fn_get_customer_products(...)` que devuelve el portafolio completo
como JSONB; no hay fan-out, no hay consulta tabla-por-tabla.

**Rationale**: La BD expone una función almacenada `fn_get_customer_products()`
que actúa como fachada del esquema bancario. Consultar las tablas individuales
(`credit_cards`, `savings_accounts`, `cdts`, etc.) directamente violaría el
contrato de integración acordado con el equipo de BD y acoplaría la Lambda al
schema interno. La función encapsula la lógica de agregación, filtraje y
enmascaramiento de balances — la Lambda nunca replica esa lógica.

```python
# Invocación en postgres_repository.py
async with pool.connection() as conn:
    async with conn.cursor() as cur:
        await cur.execute(
            "SELECT fn_get_customer_products(%s::varchar,%s::text[],"
            "%s::varchar,%s::boolean,%s::boolean,%s::varchar)",
            (doc_number, types_or_none, status, include_pending,
             include_balances, currency),
        )
        row = await cur.fetchone()
        return row[0]  # dict (psycopg3 mapea JSONB → dict automáticamente)
```

**Contrato de errores del SP**: `SQLSTATE = 'P0002'` → `CustomerNotFoundError`
(dominio); cualquier otro error de BD → `ProductRepositoryError` (infraestructura).

**Sin fan-out**: el SP es la fachada; la concurrencia es interna al motor PostgreSQL.
El `asyncio.gather` de la versión anterior se elimina. El timeout global
(`GLOBAL_TIMEOUT_MS=1500ms`) se aplica con `asyncio.wait_for` sobre la
única llamada al repositorio. `PARTIAL_SUCCESS` ya no aplica como concepto de
orquestación de la Lambda (el SP devuelve todo o lanza excepción).

**Reglas de filtrado**: los parámetros del SP (`p_product_types`, `p_product_status`,
`p_include_pending`, `p_include_balances`, `p_currency`) mapean directamente a los
filtros del request REST. La Lambda NO re-filtra los resultados devueltos.

**Tipos de producto del SP** (fuente de verdad):
`CREDIT_CARD`, `DEBIT_CARD`, `SAVINGS_ACCOUNT`, `CHECKING_ACCOUNT`, `LOAN`,
`CDT`, `LOYALTY_PROGRAM`.

**Anticorrupción SOAP**: el transformer en Lambda 1 mapea los tipos del SP a los
tipos del XSD legacy cuando construye la respuesta XML:
`CREDIT_CARD/DEBIT_CARD → CARD`, `SAVINGS_ACCOUNT/CHECKING_ACCOUNT → ACCOUNT`,
`LOYALTY_PROGRAM → MILES`. Los tipos REST usan los del SP directamente.

**Nota sobre `DocumentType`**: el SP solo toma `p_document_number` (no `document_type`).
La Lambda valida `DocumentType` a nivel de handler (VALIDATION_ERROR si no soportado),
pero pasa solo `DocumentNumber` al repositorio. Se documenta como decisión consciente.

**Nota sobre tests de integración**: `test_postgres_repository.py` requiere la función
`fn_get_customer_products()` disponible en una BD de test. `docs/seed-demo.sql`
incluye la definición del SP + datos ficticios. `MockProductRepository` retorna un
fixture JSONB completo (un dict por `document_number`) sin conexión a BD.

**Alternatives considered**:
- Fan-out multi-tabla (patrón anterior): mayor control granular pero acopla la Lambda
  al schema interno de BD. Descartado cuando se conoció la existencia del SP.
- Stubs HTTP con WireMock: simula red pero no es relevante cuando el contrato es el SP.
  Deferred.

---

## 7. Endpoint REST — Método HTTP y Ruta

**Decision**: `POST /api/v1/customers/products/inquiry` con body JSON PascalCase

**Rationale**: `DocumentNumber` es PII sensible (Principio III); colocarlo en la URL
expone el dato en access logs del servidor y en el `Referer` header de proxies.
`POST` con body mantiene el identificador fuera de logs de infraestructura. La ruta
`/inquiry` clarifica que es una operación de consulta, no creación, y se alinea con
la semántica de la operación SOAP original (`getCustomerProductsInquiry`).
Los campos de body usan PascalCase verbatim del XSD (clarificación Q4 sesión
2026-05-15).

**Alternatives considered**:
- `GET /api/v1/customers/{documentType}/{documentNumber}/products`: semánticamente
  REST puro pero expone PII en URL. Descartado (violación Principio III).
- `GET /api/v1/customers/products?DocumentType=CC&DocumentNumber=...`: query params
  también exponen PII en access logs. Descartado.

---

## 8. docker-compose — Solo FastAPI, Sin PostgreSQL

**Decision**: `docker-compose.yml` define únicamente el servicio `app` (FastAPI);
no hay servicio `db` ni scripts de inicialización de schema.

**Rationale**: Principio Strangler Fig — la BD es una fuente de datos existente que
no pertenece al ciclo de vida de la nueva aplicación. Incluir PostgreSQL en
docker-compose implicaría crear un schema nuevo y datos ficticios, contradiciendo
la premisa de modernización (conectarse al legacy, no reemplazarlo). El `.env.example`
expone los nombres de variables de conexión sin valores para que el desarrollador
apunte a su BD accesible. Para ejecutar la demo end-to-end sin BD externa, el
evaluador puede usar el script `docs/seed-demo.sql` contra su propia instancia local.

**Alternatives considered**:
- docker-compose con servicio `db` y `init.sql`: más conveniente para un demo
  aislado pero falsea la premisa de modernización (crea datos, no consume legacy).
  Descartado — la demo debe ilustrar la conexión a BD existente.
- pytest-postgresql en docker-compose: podría usarse para CI, pero añade complejidad
  al compose y está fuera del alcance del demo runtime. Deferred a CI config.

---

## 9. Arquitectura Objetivo Cloud (FUERA DEL ALCANCE DEL DEMO)

> Esta sección es referencia informativa. No se genera código para nada de lo
> que sigue.

En producción, el mismo código Python se desplegaría como:

```
Internet
  └── API Gateway (AWS) ──────────────────────────────────────────────┐
        ├── POST /api/v1/customers/products/inquiry → Lambda 2         │
        └── POST /soap/legacy                      → Lambda 1          │
                                                                       │
Lambda 1 (SOAP Adapter)                                                │
  └── invoca Lambda 2 vía AWS SDK (boto3 invoke) en lugar de llamada  │
      Python directa                                                   │
                                                                       │
Lambda 2 (Products)                                                    │
  └── IProductRepository implementaciones productivas:                 │
      ├── CoreCuentas   → cliente REST/gRPC al Core de Cuentas (Oracle)│
      ├── CoreTarjetas  → cliente REST al Core de Tarjetas             │
      ├── CoreCredito   → cliente REST al Core de Crédito              │
      ├── CoreCDT       → cliente REST al Core de Inversiones          │
      └── CoreLealtad   → cliente REST al Programa de Millas           │
                                                                       │
Observabilidad:                                                        │
  └── OTel → AWS X-Ray / Datadog (exportador cambiado en config)      │
                                                                       │
Secretos:   AWS Secrets Manager (motor de BD → Oracle, credenciales)  │
Logging:    CloudWatch Logs (estructurado JSON, retención 7 años)     │
IaC:        Terraform / AWS SAM (ADR pendiente por equipo de platform) │
```

La capa Domain (`business/`) de ambas lambdas **no cambia** entre el demo y
producción. Sólo las implementaciones en `service/` se intercambian — ésta es la
evidencia central del Principio I de la constitución.
