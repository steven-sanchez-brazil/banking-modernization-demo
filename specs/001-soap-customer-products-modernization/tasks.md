---
description: "Tasks for Customer Products Inquiry — SOAP → REST Modernization"
---

# Tasks: Customer Products Inquiry — SOAP → REST Modernization

**Input**: Design documents from `specs/001-soap-customer-products-modernization/`
**Prerequisites**: plan.md ✅ | spec.md ✅ | research.md ✅ | data-model.md ✅ | contracts/ ✅

**Tests**: TDD obligatorio por Principio VIII de la constitución v1.1.0. Los tests
se escriben **ANTES** de cada implementación (Red → Green → Refactor).

**Organization**: Tareas agrupadas por User Story para implementación y prueba
independiente. Cada fase es un incremento verificable.

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: puede ejecutarse en paralelo (archivos distintos, sin dependencia de tarea incompleta)
- **[Story]**: User Story a la que pertenece la tarea (US1, US2, US3, US4)
- Paths relativos a la raíz del repositorio

## Path Conventions

```
lambda_soap_adapter/   Lambda 1: ACL SOAP↔JSON (handler/ business/ service/)
lambda_products/       Lambda 2: consulta de productos (handler/ business/ service/)
app/                   FastAPI servidor (config.py, main.py, middleware/, routers/)
docs/                  schema-asumido.md (contrato BD) + seed-demo.sql (OPCIONAL evaluadores)
tests/                 Mirror del código fuente (unit/ integration/ parity/ fixtures/)
```

> **Strangler Fig (ajuste 2026-05-15)**: la BD PostgreSQL es **externa y
> preexistente**. No se crea schema en docker-compose. T002, T003 y T005
> reflejan este cambio. Ver `docs/schema-asumido.md` para el contrato exacto.

---

## Phase 1: Setup (Infraestructura del proyecto)

**Purpose**: inicializar el proyecto Python, Docker y la estructura de directorios.

- [ ] T001 Create `pyproject.toml` con dependencias: `fastapi>=0.111`, `uvicorn[standard]`, `psycopg[binary,pool]>=3.1`, `lxml>=5.2`, `xmltodict>=0.13`, `structlog>=24.1`, `opentelemetry-sdk>=1.23`, `opentelemetry-instrumentation-fastapi`, `pydantic>=2.7`, `python-dotenv`; dev extras: `pytest>=8.1`, `pytest-cov>=5`, `pytest-asyncio>=0.23`, `httpx>=0.27`, `pytest-mock>=3.12`, `ruff`, `radon`
- [ ] T002 Create `docker-compose.yml` con **sólo** el servicio `app` (Python 3.12, puerto `${APP_PORT}`, monta código del proyecto, lee `.env`). Sin servicio `db` — la BD es externa. El `app` arranca FastAPI directamente; si la BD no es accesible en startup falla rápido con error en logs.
- [ ] T003 [P] Create `.env.example` con variables de conexión **sin valores reales** (BD externa): `POSTGRES_HOST=`, `POSTGRES_PORT=5432`, `POSTGRES_DB=`, `POSTGRES_USER=`, `POSTGRES_PASSWORD=`, `POSTGRES_SCHEMA=public`; y valores de app: `APP_PORT=8000`, `LOG_LEVEL=INFO`, `DEMO_AUTH_TOKEN=demo-token-local`, `CORE_TIMEOUT_MS=800`, `GLOBAL_TIMEOUT_MS=1500`, `OTEL_SERVICE_NAME=banco-demo`, `OTEL_EXPORTER=console`; incluir comentario: `# Ver docs/schema-asumido.md para el contrato de la BD`
- [ ] T004 [P] Create complete package directory structure with `__init__.py` files for: `lambda_soap_adapter/`, `lambda_soap_adapter/handler/`, `lambda_soap_adapter/business/`, `lambda_soap_adapter/service/`, `lambda_products/`, `lambda_products/handler/`, `lambda_products/business/`, `lambda_products/service/`, `app/`, `app/middleware/`, `app/routers/`, `tests/unit/lambda_soap_adapter/`, `tests/unit/lambda_products/`, `tests/integration/`, `tests/parity/`, `tests/fixtures/products/`; crear también directorio `docs/` (ya contiene `schema-asumido.md` y `seed-demo.sql` generados en planning)

---

## Phase 2: Foundational (Prerequisitos de Domain y Fixtures)

**Purpose**: modelos de dominio, interfaz de repositorio y fixtures de test que TODAS
las user stories necesitan antes de poder implementarse.

**⚠ CRÍTICO**: ninguna US puede avanzar hasta que esta fase esté completa.

- [ ] T005 ~~`db/init.sql`~~ → **NO crear schema** (Strangler Fig: BD externa preexistente). En su lugar: (a) verificar que `docs/schema-asumido.md` describe el contrato completo de las tablas `customers` y `products` que el repositorio asume; (b) verificar que `docs/seed-demo.sql` contiene los 5 clientes ficticios (CC/12345678, CC/87654321, NIT/99999999, CE/11111111, CC/55555555) — **este script es solo apoyo para evaluadores, no runtime**; (c) crear `tests/fixtures/conftest_db.py` con fixture `test_db_connection` que lee `TEST_POSTGRES_*` env vars y salta el test si no están configuradas (`pytest.mark.skipif`)
- [ ] T006 [P] Create `lambda_products/business/models.py` — frozen dataclasses: `HeaderRequest(MessageId, Channel, RequestDate, ConsumerApp?)`, `CustId(DocumentType, DocumentNumber)`, `ProductsQueryRequest(HeaderRequest, CustId, CustomerType?, ProductTypes[], ProductStatus?, IncludePendingActivation, IncludeBalances, Currency?)`, `Product` (todos los campos del SP JSONB, opcionales por familia; `ProductType` enum: CREDIT_CARD|DEBIT_CARD|SAVINGS_ACCOUNT|CHECKING_ACCOUNT|LOAN|CDT|LOYALTY_PROGRAM; `Status` enum: ACTIVE|BLOCKED|INACTIVE|PENDING_ACTIVATION), `Status(Code, Description)` **sin** `DegradedCores` (PARTIAL_SUCCESS eliminado), `Summary(DocumentNumber, CustomerName, TotalProducts, Segment?, ByType?)`, `HeaderResponse(MessageId, ResponseDate, Status)`, `ProductsQueryResponse(HeaderResponse, Summary?, Products[])`
- [ ] T007 [P] Create `lambda_products/business/interfaces.py` — `IProductRepository(ABC)` con **un único método abstracto async**: `get_customer_products(document_number, product_types?, status, include_pending, include_balances, currency) -> dict`; incluir excepciones de dominio `CustomerNotFoundError(Exception)` (SQLSTATE P0002) y `ProductRepositoryError(Exception)` (cualquier otro error de BD)
- [ ] T008 [P] Create `lambda_soap_adapter/business/models.py` — dataclasses: `SoapEnvelope(correlation_id: str, raw_body_dict: dict)` y `TransformResult(success: bool, payload: dict | None, error_code: str | None, error_description: str | None)`
- [ ] T009 [P] Create `tests/conftest.py` — fixtures pytest: `test_client` (FastAPI TestClient via httpx), `mock_repo` (instancia de MockProductRepository inyectada por dependency override), `sample_request_dict` (dict JSON canónico para CC/12345678 sin filtros), `correlation_id_fixture` (UUID4 fijo para tests de log)
- [ ] T010 [P] Create `tests/fixtures/products/` — 5 archivos JSON con el **JSONB completo del SP** (estructura top-level: documentNumber, customerName, segment, totalProducts, byType, products[]): `cc_12345678.json` (CREDIT_CARD+SAVINGS_ACCOUNT+LOAN+LOYALTY_PROGRAM, 4 productos), `cc_87654321.json` (2×CREDIT_CARD+CHECKING_ACCOUNT+CDT, 4 productos), `nit_99999999.json` (CHECKING_ACCOUNT+LOAN, 2 productos), `ce_11111111.json` (DEBIT_CARD+SAVINGS_ACCOUNT, 2 productos), `cc_55555555_empty.json` (totalProducts=0, products=[])

**Checkpoint**: Foundation lista — todas las US pueden comenzar en paralelo.

---

## Phase 3: User Story 1 — Canal REST con paridad funcional (Priority: P1) 🎯 MVP

**Goal**: endpoint REST `POST /api/v1/customers/products/inquiry` que retorna el mismo
portafolio de productos que SOAP para el mismo input canónico.

**Independent Test**: llamada REST con CC/12345678 sin filtros retorna `TotalProducts=4`,
las mismas familias que el fixture `cc_12345678_all.json`, en `Status.Code = SUCCESS`.

### Tests para US1 (TDD — escribir ANTES de la implementación) ⚠

> **CICLO TDD: escribir estos tests, confirmar que FALLAN, luego implementar.**

- [ ] T011 [P] [US1] Write `tests/unit/lambda_products/test_products_service.py` — tests unitarios usando `MockProductRepository.get_customer_products()`: (a) resultado JSONB del SP se mapea a `ProductsQueryResponse` con `Summary` y `Products[]` correctos; (b) `CustomerNotFoundError` del repo → `Status.Code=NOT_FOUND` en respuesta; (c) timeout global (`asyncio.wait_for`) devuelve `Status.Code=TIMEOUT`; (d) filtros del request se pasan al repo sin modificación (no re-filtrar); todos deben FALLAR inicialmente
- [ ] T012 [P] [US1] Write `tests/unit/lambda_products/test_products_handler.py` — test de contrato: `handle(sample_request_dict)` retorna dict con `HeaderResponse.Status.Code = SUCCESS` y `Products` no vacío para doc 12345678; cliente inexistente retorna `NOT_FOUND`; `DocumentType` inválido retorna `VALIDATION_ERROR`; debe FALLAR inicialmente

### Implementación US1 (TDD Green)

- [ ] T013 [P] [US1] Implement `lambda_products/service/mock_repository.py` — `MockProductRepository(IProductRepository)`: carga fixtures desde `tests/fixtures/products/*.json` (cada fixture es el JSONB dict completo del SP); `get_customer_products(document_number, ...)` busca fixture por `document_number` y retorna el dict; si no existe fixture, levanta `CustomerNotFoundError`; soporta `asyncio.sleep(delay)` configurable para simular timeout global en tests
- [ ] T014 [US1] Implement `lambda_products/business/products_service.py` — función async `query_products(request: ProductsQueryRequest, repo: IProductRepository) -> ProductsQueryResponse`: (a) validar `DocumentType` en handler antes de llegar aquí; (b) `asyncio.wait_for(repo.get_customer_products(doc_number, types, status, pending, balances, currency), timeout=GLOBAL_TIMEOUT_MS/1000)` → capturar `asyncio.TimeoutError` → `TIMEOUT`; (c) capturar `CustomerNotFoundError` → `NOT_FOUND`; (d) capturar `ProductRepositoryError` → `SYSTEM_ERROR`; (e) mapear JSONB dict → `ProductsQueryResponse`: construir `Summary` de claves top-level, construir `list[Product]` con mapeo snake_case→PascalCase; (f) NO re-filtrar — el SP ya filtró
- [ ] T015 [US1] Implement `lambda_products/handler/products_handler.py` — función sync `handle(event: dict) -> dict`: deserializar `event` → `ProductsQueryRequest`; llamar `asyncio.run(query_products(...))` (o await si contexto async); serializar `ProductsQueryResponse` → dict; capturar cualquier excepción no manejada → `SYSTEM_ERROR`
- [ ] T016 [P] [US1] Implement `lambda_products/service/postgres_repository.py` — `PostgresProductRepository(IProductRepository)`: recibe `AsyncConnectionPool`; `get_customer_products()` ejecuta **una única SQL**: `SELECT {schema}.fn_get_customer_products(%s::varchar,%s::text[],%s::varchar,%s::boolean,%s::boolean,%s::varchar)` y retorna `row[0]` (psycopg3 deserializa JSONB→dict); captura `psycopg.errors.RaiseException` con `sqlstate='P0002'` → `CustomerNotFoundError`; captura cualquier otro error de psycopg → `ProductRepositoryError`; nunca propaga excepciones de psycopg hacia Domain
- [ ] T017 [US1] Create `app/config.py` — `Settings(BaseSettings)` leyendo de env: `postgres_host`, `postgres_port`, `postgres_db`, `postgres_user`, `postgres_password`, `postgres_schema` (default `public`), `app_port`, `log_level`, `demo_auth_token`, `core_timeout_ms`, `global_timeout_ms`, `otel_service_name`, `otel_exporter`; instancia singleton `get_settings()` para uso como FastAPI dependency; el `conninfo` incluye `options="-c search_path={postgres_schema}"`
- [ ] T018 [P] [US1] Create `app/middleware/correlation.py` — `CorrelationMiddleware(BaseHTTPMiddleware)`: intenta extraer `X-Correlation-Id` header; si ausente, genera `uuid4()`; almacena en `request.state.correlation_id`; añade `X-Correlation-Id` a la respuesta
- [ ] T019 [P] [US1] Create `app/middleware/logging_setup.py` — configura `structlog` con processors: `add_log_level`, `add_correlation_id` (lee de contextvars o request.state), `MaskSensitiveFields` (sustituye valor de claves `DocumentNumber`, `AccountNumber`, `ProductId`, `Last4`, `LinkedAccount`, `LinkedCardLast4`, `CustomerName`, `StatementDate`, `NextDueDate`, `MaturityDate`, `OpenedAt`, `LastAccrualDate`, y todos los campos monetarios por `"***"`), `TimeStamper(fmt="iso")`, `JSONRenderer`; exponer `get_logger(service: str)`
- [ ] T020 [US1] Create `app/routers/products.py` — `POST /api/v1/customers/products/inquiry`: (a) verificar `Authorization: Bearer <DEMO_AUTH_TOKEN>` → 401 si falla; (b) parsear body JSON → dict; (c) añadir `correlationId` del `request.state` al payload; (d) llamar `lambda_products.handler.products_handler.handle(payload)`; (e) mapear `Status.Code` a HTTP: `NOT_FOUND`→404, `VALIDATION_ERROR`→400, `SYSTEM_ERROR`/`TIMEOUT`→500, resto→200; (f) retornar `{ "error", "code" }` en errores
- [ ] T021 [US1] Create `app/main.py` — FastAPI app con lifespan: startup crea `AsyncConnectionPool(conninfo=..., min_size=2, max_size=10)` y lo guarda en `app.state.db_pool`; shutdown cierra pool; añadir `CorrelationMiddleware`; llamar `logging_setup.configure()`; añadir `OTel ConsoleSpanExporter` (`FastAPIInstrumentor.instrument_app`); incluir routers `products` y `soap`; endpoint `GET /health` → `{"status":"ok","service":"banco-demo","db":"connected"}`; global exception handler → `{"error":"...", "code":"SYSTEM_ERROR"}` con HTTP 500
- [ ] T022 [US1] Verify US1 tests pass (`pytest tests/unit/lambda_products/ -v`); enforce file ≤ 300 lines (`wc -l`), function ≤ 20 lines; run `ruff check` + `radon cc -n B` (flag anything > B)

**Checkpoint**: US1 completo — REST endpoint funcional e independientemente testeable.

---

## Phase 4: User Story 2 — Compatibilidad SOAP wire-format (Priority: P2)

**Goal**: endpoint `POST /soap/legacy` que acepta y devuelve el wire-format XML original
(`getCustomerProductsInquiry`, namespace `http://demo.bank/...v1/definitions`) sin cambios.

**Independent Test**: envío del envelope SOAP de muestra del quickstart.md devuelve XML
con namespace original, `Status.Code=SUCCESS`, `MessageId` echo del request.

### Tests para US2 (TDD — escribir ANTES) ⚠

- [ ] T023 [P] [US2] Write `tests/unit/lambda_soap_adapter/test_xml_validator.py` — unit tests con lxml: (a) XML válido contra XSD → pass; (b) XML sin `<CustId>` → error con mensaje descriptivo; (c) XML malformado → error; todos deben FALLAR inicialmente
- [ ] T024 [P] [US2] Write `tests/unit/lambda_soap_adapter/test_transformer.py` — unit tests de funciones puras: (a) `extract_query_request(soap_dict)` extrae `MessageId` como `correlation_id`; extrae `DocumentType`/`DocumentNumber`; (b) `build_response_dict(lambda2_dict, correlation_id)` devuelve dict con `MessageId` echo; (c) round-trip: envelope XML → dict → XML contiene namespace original; (d) **mapeo de tipos SP→XSD**: `CREDIT_CARD`→`CARD`, `DEBIT_CARD`→`CARD`, `SAVINGS_ACCOUNT`→`ACCOUNT`, `CHECKING_ACCOUNT`→`ACCOUNT`, `LOYALTY_PROGRAM`→`MILES`, `LOAN`/`CDT` sin cambio; todos deben FALLAR inicialmente
- [ ] T025 [US2] Write `tests/integration/test_soap_adapter.py` — test de integración HTTP vía `TestClient`: POST `/soap/legacy` con envelope completo de muestra; verificar: Content-Type respuesta es `text/xml`; response XML valida contra XSD; `HeaderResponse/MessageId` eco del request; `Status/Code = SUCCESS`; al menos un `Product` en respuesta para CC/12345678; debe FALLAR inicialmente

### Implementación US2 (TDD Green)

- [ ] T026 [P] [US2] Implement `lambda_soap_adapter/service/xml_validator.py` — `validate_soap_request(xml_bytes: bytes) -> tuple[bool, str]`: carga `legacy-assets/xsd/CustomerProductsInquirySchema.xsd` y `CommonTypes.xsd`; crea `lxml.etree.XMLSchema`; parsea XML con `lxml.etree.fromstring`; valida; retorna `(True, "")` o `(False, error_message)` — nunca propaga excepción al caller
- [ ] T027 [US2] Implement `lambda_soap_adapter/service/xml_parser.py` — `parse_soap_body(xml_bytes: bytes) -> dict`: usa `xmltodict.parse` con `namespaces` mapping para simplificar keys; retorna dict del body SOAP. `build_soap_response(response_dict: dict, namespace_map: dict) -> str`: usa `xmltodict.unparse` preservando namespace original; asegura declaración XML `<?xml version="1.0" encoding="UTF-8"?>`
- [ ] T028 [US2] Implement `lambda_soap_adapter/business/transformer.py` — funciones puras sin imports de framework: `extract_query_request(soap_dict: dict) -> dict`: extrae `HeaderRequest` (MessageId, Channel, RequestDate, ConsumerApp), `CustId` (DocumentType, DocumentNumber), y filtros opcionales; retorna dict compatible con `lambda_products.handler.handle()`. `build_soap_response_dict(lambda2_response: dict, original_correlation_id: str) -> dict`: construye dict para serializar a XML con `HeaderResponse.MessageId = original_correlation_id`
- [ ] T029 [US2] Implement `lambda_soap_adapter/handler/soap_handler.py` — función `handle_soap(xml_bytes: bytes, correlation_id: str) -> tuple[str, int]`: (a) `xml_validator.validate_soap_request` → si falla, construir respuesta XML de error `VALIDATION_ERROR` con HTTP 200 (patrón OSB); (b) `xml_parser.parse_soap_body` → dict; (c) `transformer.extract_query_request` → payload dict; (d) añadir `correlationId` al payload; (e) llamar `lambda_products.handler.handle(payload)` → dict; (f) `transformer.build_soap_response_dict` → dict respuesta; (g) `xml_parser.build_soap_response` → XML string; retornar `(xml_string, 200)` siempre
- [ ] T030 [US2] Create `app/routers/soap.py` — `POST /soap/legacy`: (a) verificar `Authorization: Bearer <DEMO_AUTH_TOKEN>` → retornar XML de error 401 si falla (manteniendo Content-Type: text/xml); (b) leer body como bytes; (c) extraer `correlationId` de `request.state`; (d) llamar `soap_handler.handle_soap(body_bytes, correlation_id)` → `(xml_str, http_code)`; (e) retornar `Response(content=xml_str, media_type="text/xml", status_code=http_code)`
- [ ] T031 [US2] Verify US2 tests pass (`pytest tests/unit/lambda_soap_adapter/ tests/integration/ -v`); confirm SOAP namespace verbatim en response; run `ruff check` + `radon cc -n B`

**Checkpoint**: US1 + US2 completos — ambos protocolos funcionales e independientemente testeables.

---

## Phase 5: User Story 3 — Filtros y enriquecimiento selectivo (Priority: P3)

**Goal**: los filtros opcionales (`ProductTypes`, `ProductStatus`, `IncludeBalances`,
`IncludePendingActivation`, `Currency`) son honrados por ambos endpoints.

**Independent Test**: request con `ProductTypes=["CARD"]` devuelve sólo tarjetas;
`IncludeBalances=false` omite campos monetarios.

### Tests para US3 (TDD — escribir ANTES) ⚠

- [ ] T032 [P] [US3] Extend `tests/unit/lambda_products/test_products_service.py` — agregar escenarios de filtro: (a) `ProductTypes=["CARD"]` → sólo productos CARD en respuesta; (b) `IncludeBalances=false` → `CreditLimit`, `Balance`, `UsedBalance`, `OutstandingBalance`, `DepositAmount` ausentes en cada producto; (c) `ProductStatus="ACTIVE"` → no devuelve productos INACTIVE/CANCELLED; (d) `IncludePendingActivation=true` + `ProductStatus="ACTIVE"` → incluye PENDING_ACTIVATION; (e) `Currency="USD"` con producto COP → producto incluido con `Currency="COP"` (no excluido); deben FALLAR hasta que T033 esté implementado

### Implementación US3 (TDD Green)

- [ ] T033 [US3] Extend `lambda_products/business/products_service.py` — aplicar filtros antes del fan-out y en la agregación: (a) si `ProductTypes` no vacío, sólo crear coroutines para esas familias; (b) pasar `status_filter=ProductStatus` a `repo.get_products_by_type`; (c) pasar `include_pending=IncludePendingActivation`; (d) si `IncludeBalances=false`, crear copia de cada `Product` con campos monetarios como `None` (`CreditLimit`, `UsedBalance`, `Balance`, `AvailableBalance`, `OverdraftLimit`, `OutstandingBalance`, `DepositAmount`, `MilesValueCop`); (e) `Currency` no filtra — preservar `product.Currency` original siempre
- [ ] T034 [US3] Verify US3 filter tests pass; run `pytest tests/unit/lambda_products/ -v --tb=short`; check `products_service.py` ≤ 300 líneas

**Checkpoint**: los tres endpoints (REST + SOAP + filtros) funcionan independientemente.

---

## Phase 6: User Story 4 — Trazabilidad end-to-end (Priority: P3)

**Goal**: toda invocación (REST o SOAP) emite logs JSON con `correlationId` propagado;
datos sensibles enmascarados; OTel spans correlacionados.

**Independent Test**: log de una invocación contiene `correlationId`, `timestamp`, `level`,
`message`, `service`; campos sensibles aparecen como `"***"`.

### Tests para US4 (TDD — escribir ANTES) ⚠

- [ ] T035 [P] [US4] Write `tests/unit/test_observability.py` — unit tests de `logging_setup.py`: (a) un log entry producido por `get_logger("test-service")` contiene las claves `correlationId`, `timestamp`, `level`, `message`, `service`; (b) log con `DocumentNumber="12345678"` produce `DocumentNumber="***"`; (c) log con `ProductId="PROD-001"` produce `ProductId="***"`; (d) log con `Balance=1500000` produce `Balance="***"`; deben FALLAR inicialmente

### Implementación US4 (TDD Green)

- [ ] T036 [US4] Ensure `correlationId` propagated throughout: (a) `app/middleware/correlation.py` guarda `correlation_id` en `contextvars.ContextVar` además de `request.state`; (b) `logging_setup.MaskSensitiveFields` processor lee el contextvar y añade `correlationId` a cada log entry; (c) `lambda_products/handler/products_handler.py` incluye `correlationId` en el dict de respuesta; (d) `lambda_soap_adapter/handler/soap_handler.py` pasa `correlationId` en el payload dict a Lambda 2
- [ ] T037 [US4] Add OTel instrumentation in `app/main.py` — `TracerProvider` con `ConsoleSpanExporter`; `FastAPIInstrumentor.instrument_app(app, tracer_provider=...)`; en `products_service.py` añadir span `query_products` con atributo `correlation.id`; en `soap_handler.py` añadir span `soap_inquiry`; OTel es no-bloqueante (try/except en setup no interrumpe el app)
- [ ] T038 [US4] Verify US4 tests pass (`pytest tests/unit/test_observability.py -v`); ejecutar una request de prueba y confirmar en consola que el log JSON contiene `correlationId` y campos sensibles enmascarados

**Checkpoint**: observabilidad completa — toda invocación trazable end-to-end.

---

## Phase N: Polish & Cross-Cutting Concerns

**Purpose**: paridad SOAP↔REST verificada, documentación final, cobertura validada.

- [ ] T039 [P] Write `tests/parity/test_soap_rest_parity.py` — test de paridad completo: (a) llamar POST `/soap/legacy` con CC/12345678 sin filtros → parsear XML respuesta; (b) llamar POST `/api/v1/customers/products/inquiry` con mismo input → parsear JSON; (c) verificar `TotalProducts` igual en ambas respuestas; (d) verificar mismo conjunto de `ProductId` (sort ambos arreglos); (e) verificar mismo `ProductType` por cada producto; (f) ningún `ProductId` duplicado en ninguna respuesta
- [ ] T040 [P] Write `README.md` — secciones: propósito del demo y arquitectura (2 lambdas + FastAPI + BD PostgreSQL existente); principio Strangler Fig: la BD es externa, la Lambda se conecta al legacy; setup (`git clone`, `cp .env.example .env`, completar credenciales de BD, `docker compose up`); opcional: cargar seed con `docs/seed-demo.sql`; endpoints disponibles (REST + SOAP + Swagger UI + /health); ejecución de tests (unitarios sin BD, integración con BD de test); cómo substituir `mock_repository` por adaptador real (evidencia del Principio I); referencia a `docs/schema-asumido.md` para DBA
- [ ] T041 Run full test suite: `pytest --cov --cov-fail-under=80 --cov-report=term-missing`; si cobertura < 80% en algún módulo de `business/`, agregar tests unitarios faltantes en el módulo correspondiente
- [ ] T042 [P] Configurar `.env` con credenciales de BD de test (o cargar `docs/seed-demo.sql` en BD local), correr `docker compose up --build` y ejecutar smoke tests del `quickstart.md`: curl `/health` (verificar `"db":"connected"`), curl REST con CC/12345678, curl SOAP con envelope de muestra; verificar que los tres retornan respuestas válidas y los logs muestran `correlationId` y campos sensibles como `"***"` en consola
- [ ] T043 [P] Verify OpenAPI contract alignment: `curl http://localhost:8000/openapi.json` y comparar contra `specs/001-soap-customer-products-modernization/contracts/openapi.yaml`; actualizar `openapi.yaml` si hay diferencias menores (nuevos campos, ejemplos); confirmar que `/docs` carga sin errores

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias — iniciar inmediatamente
- **Foundational (Phase 2)**: depende de Phase 1 — **bloquea todas las US**
- **US1 (Phase 3)**: depende de Foundational — bloquea US2 (SOAP handler llama Lambda 2)
- **US2 (Phase 4)**: depende de US1 (products_handler debe existir para ser llamado)
- **US3 (Phase 5)**: depende de US1 (extiende products_service.py)
- **US4 (Phase 6)**: depende de US1 (extiende middleware y service existentes)
- **Polish (Phase N)**: depende de US1 + US2 (paridad test), US3 (filtros documentados), US4 (OTel up)

### User Story Dependencies

- **US1 (P1)**: puede comenzar tras Foundational — es el MVP completo
- **US2 (P2)**: puede comenzar tras US1 (necesita que `lambda_products.handler.handle` exista)
- **US3 (P3)**: puede comenzar tras US1 (extiende products_service sin tocar US2)
- **US4 (P3)**: puede comenzar en paralelo con US2 y US3 (extiende middleware y service)

### Within Each User Story

1. Tests escritos y ejecutados → confirmar que FALLAN (TDD Red)
2. Implementación mínima para que pasen (TDD Green)
3. Refactor: métricas (≤300 líneas, ≤20 por función), ruff, radon
4. Suite verde antes de avanzar a la siguiente US

### Parallel Opportunities

Dentro de la fase Foundational: T005, T006, T007, T008, T009, T010 pueden ejecutarse en paralelo (archivos distintos).

Dentro de US1 Green: T013, T016, T017, T018, T019 pueden ejecutarse en paralelo.

Dentro de US2 Red: T023, T024 pueden ejecutarse en paralelo. T025 espera T023+T024.

Dentro de US2 Green: T026 puede ejecutarse en paralelo con T028.

---

## Parallel Example: User Story 1 (Green phase)

```bash
# Lanzar en paralelo — archivos distintos, sin dependencias entre ellos:
Task: "Implement lambda_products/service/mock_repository.py"       # T013
Task: "Implement lambda_products/service/postgres_repository.py"   # T016
Task: "Create app/config.py"                                       # T017
Task: "Create app/middleware/correlation.py"                       # T018
Task: "Create app/middleware/logging_setup.py"                     # T019

# Luego, en secuencia (dependen de mock_repository y config):
Task: "Implement lambda_products/business/products_service.py"     # T014
Task: "Implement lambda_products/handler/products_handler.py"      # T015
Task: "Create app/routers/products.py"                             # T020
Task: "Create app/main.py"                                         # T021
```

---

## Implementation Strategy

### MVP (User Story 1 Only)

1. Completar Phase 1: Setup
2. Completar Phase 2: Foundational (CRÍTICO — bloquea todo)
3. Completar Phase 3: US1 — REST endpoint (TDD: Red → Green → Refactor)
4. **PARAR y VALIDAR**: `curl POST /api/v1/customers/products/inquiry` con CC/12345678
5. Confirmar `TotalProducts=4`, `Status.Code=SUCCESS`, datos sensibles en `***` en logs
6. El demo es entregable como MVP para el canal REST

### Incremental Delivery

1. Setup + Foundational → base lista
2. **US1** → REST endpoint funcional (MVP demo REST)
3. **US2** → SOAP endpoint funcional (demo de backward compatibility)
4. **US3** → filtros funcionando en ambos endpoints
5. **US4** → trazabilidad completa en todos los endpoints
6. **Polish** → paridad verificada, README, cobertura ≥ 80%

---

## Notes

- `[P]` = archivos distintos, sin dependencias de tarea incompleta — ejecutar en paralelo
- Cada US debe ser completamente funcional y testeable antes de avanzar
- TDD es obligatorio (Principio VIII constitución v1.1.0): tests deben FALLAR antes de implementar
- Nunca exponer datos sensibles en texto plano: `DocumentNumber`, `ProductId`, `Last4`,
  `AccountNumber`, `LinkedAccount`, `LinkedCardLast4`, `CustomerName`, fechas de vencimiento,
  importes monetarios → siempre `"***"` en logs
- `lambda_products/business/` nunca importa `psycopg`, `lxml`, `xmltodict`, `fastapi`
- `lambda_soap_adapter/business/` nunca importa `lxml`, `fastapi` (sólo `dataclasses`)
- Commit tras cada tarea o grupo lógico completado
