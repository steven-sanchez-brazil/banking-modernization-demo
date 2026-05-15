# Implementation Plan: Customer Products Inquiry — SOAP → REST

**Branch**: `001-soap-customer-products-modernization` | **Date**: 2026-05-15 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/001-soap-customer-products-modernization/spec.md`

> **Principio Strangler Fig**: esta solución se conecta a la BD PostgreSQL
> existente — no la reemplaza ni crea un schema nuevo. Las queries son
> READ-ONLY. El legacy permanece intacto durante toda la transición.

## Summary

Modernizar la operación única `getCustomerProductsInquiry` del servicio
SOAP/OSB legacy hacia una arquitectura dual-protocolo:

- Endpoint REST: `POST /api/v1/customers/products/inquiry` (JSON PascalCase)
- Endpoint SOAP-compat: `POST /soap/legacy` (XML wire-format preservado)

Stack: Python 3.12 + FastAPI + psycopg3 (READ-ONLY sobre BD existente) +
structlog + OpenTelemetry. El fan-out paralelo por familia de producto usa
`asyncio.gather` con timeout individual (800ms demo) y global (1500ms demo).

**La BD no se crea**: la Lambda se conecta al schema bancario existente
(contrato documentado en `docs/schema-asumido.md`) y ejecuta únicamente
queries `SELECT`. No hay DDL. Las credenciales vienen exclusivamente de
variables de entorno.

## Technical Context

**Language/Version**: Python 3.12  
**Primary Dependencies**: FastAPI 0.111, psycopg[async] 3.x, structlog,
lxml, xmltodict, opentelemetry-sdk, opentelemetry-instrumentation-fastapi,
pytest, pytest-asyncio, pytest-cov  
**Storage**: PostgreSQL legacy existente — conexión READ-ONLY vía
`psycopg.AsyncConnectionPool`; credenciales 100% por variables de entorno;
schema documentado en `docs/schema-asumido.md`  
**Testing**: pytest + pytest-asyncio + pytest-cov; tests unitarios con
`MockProductRepository` (sin BD); tests de integración contra BD de test
externa (pytest-postgresql o instancia dedicada — no gestionada por la solución)  
**Target Platform**: Docker (sólo FastAPI) + host con Python 3.12  
**Project Type**: web-service (dual-protocol REST + SOAP-compat)  
**Performance Goals**: P95 ≤ 2s, P99 ≤ 4s (demo; SLA productivo por ADR)  
**Constraints**: READ-ONLY sobre BD existente; sin DDL; sin PostgreSQL en
docker-compose; autenticación demo por env var (`DEMO_AUTH_TOKEN`)

## Constitution Check

*Re-verificado post-ajuste "Strangler Fig" (2026-05-15).*

- [x] **I. Clean Architecture** [PASS]: Presentation → Domain → Data con
      dependencias unidireccionales. `postgres_repository.py` (Data) oculta
      psycopg3 detrás de `IProductRepository` (Domain). El motor de BD es
      intercambiable sin tocar Domain — evidencia directa del Principio I.
      Capa anticorrupción Lambda 1 → Lambda 2 presente. *Ajuste Strangler
      Fig*: el repositorio se conecta a BD existente; Domain no sabe si la
      BD es nueva o legacy.

- [x] **II. Errores tipados** [PASS]: Sin excepciones para flujo; la capa
      Data convierte excepciones de psycopg3 en `ProductRepositoryError`
      (resultado tipado). Códigos HTTP: 200/400/401/404/500. Estructura de
      error REST: `{ "error": str, "code": str }`.

- [x] **III. Seguridad bancaria** [PASS, NON-NEGOTIABLE]: Processor
      `MaskSensitiveFields` de structlog enmascara todos los campos del
      listado FR-012 como `"***"`. Credenciales de BD exclusivamente en
      env vars (`.env.example` sin valores reales). TLS en comunicaciones
      productivas. El repositorio ejecuta únicamente `SELECT` (mínimo
      privilegio sobre BD legacy).

- [x] **IV. Observabilidad** [PASS]: Logs JSON con `correlationId`,
      `timestamp`, `level`, `message`, `service`. `MessageId` SOAP
      propagado como `correlationId`. OTel `ConsoleSpanExporter` local;
      exportador intercambiable por config.

- [x] **V. Calidad de código** [PASS]: Cobertura ≥ 80% (pytest-cov);
      archivos ≤ 500 líneas; funciones ≤ 30 líneas; complejidad ≤ 15;
      duplicación ≤ 5%.

- [x] **VI. Testing** [PASS]: Tests unitarios para toda la capa
      `business/`; integración para `postgres_repository.py` contra BD de
      test externa; paridad SOAP↔REST con fixtures versionados. Mocking
      via `MockProductRepository`.

- [x] **VII. Documentación** [PASS]: OpenAPI 3.1 en `contracts/openapi.yaml`;
      README cubre setup/ejecución; `docs/schema-asumido.md` documenta
      contrato implícito con la BD existente (artefacto de validación DBA).

- [x] **VIII. TDD** [PASS, NON-NEGOTIABLE]: Orden Red → Green → Refactor
      explícito por User Story (ver sección TDD Order). Tests escritos y
      fallando antes de cada implementación. Tasks generados colocan tests
      antes de la implementación correspondiente.

Ningún gate en FAIL — no se requieren ADRs.

## Project Structure

### Documentation (this feature)

```text
specs/001-soap-customer-products-modernization/
├── plan.md              # Este archivo
├── spec.md              # Especificación funcional
├── research.md          # Decisiones técnicas
├── data-model.md        # Schema asumido + entidades de dominio
├── quickstart.md        # Guía de inicio rápido (actualizada: BD externa)
├── contracts/
│   └── openapi.yaml     # Contrato REST OpenAPI 3.1
├── docs/
│   ├── schema-asumido.md   # Tablas/columnas asumidas en BD existente
│   └── seed-demo.sql       # OPCIONAL: script seed para evaluadores
└── tasks.md             # Generado por /speckit-tasks
```

### Source Code (repository root)

```text
lambda_soap_adapter/
├── handler/
│   └── soap_handler.py         # FastAPI router: POST /soap/legacy
├── business/
│   ├── models.py               # SoapEnvelope, TransformResult
│   └── transformer.py          # XML↔JSON / JSON↔XML, lógica de transformación
└── service/
    ├── xml_validator.py        # Validación XSD con lxml
    └── xml_parser.py           # Parsing XML→dict con xmltodict

lambda_products/
├── handler/
│   └── products_handler.py     # FastAPI router: POST /api/v1/customers/products/inquiry
├── business/
│   ├── models.py               # Dataclasses PascalCase (espejo XSD)
│   ├── interfaces.py           # IProductRepository ABC
│   └── products_service.py     # Llama SP vía repo; map JSONB→ProductsQueryResponse
└── service/
    ├── mock_repository.py      # MockProductRepository (tests unitarios)
    └── postgres_repository.py  # PostgresProductRepository — READ-ONLY sobre BD existente

app/
├── main.py                     # FastAPI lifespan, pool init, OTel, structlog
├── config.py                   # Toda la config desde env vars (BD, auth, timeouts)
├── middleware/
│   ├── auth.py                 # Validación Bearer token demo
│   └── correlation.py          # Inyección/propagación de correlation-id
└── routers/
    ├── rest_router.py          # Monta products_handler
    └── soap_router.py          # Monta soap_handler

docs/
├── schema-asumido.md           # Contrato implícito con la BD existente
└── seed-demo.sql               # OPCIONAL — apoyo para evaluadores, no es runtime

tests/
├── unit/
│   ├── test_products_service.py    # SP call, timeout, JSONB→domain mapping
│   └── test_transformer.py         # XML↔JSON transformación
├── integration/
│   └── test_postgres_repository.py # Requiere BD de test (no gestionada por solución)
├── parity/
│   └── test_soap_rest_parity.py    # Paridad SOAP↔REST con fixtures
└── fixtures/
    ├── products/
    │   ├── cc_12345678.json         # JSONB completo: CREDIT_CARD+SAVINGS_ACCOUNT+LOAN+LOYALTY_PROGRAM
    │   ├── cc_87654321.json         # JSONB completo: 2×CREDIT_CARD+CHECKING_ACCOUNT+CDT
    │   ├── nit_99999999.json        # JSONB completo: CHECKING_ACCOUNT+LOAN
    │   ├── ce_11111111.json         # JSONB completo: DEBIT_CARD+SAVINGS_ACCOUNT
    │   └── cc_55555555_empty.json   # JSONB: totalProducts=0, products=[]
    └── soap/
        └── sample_envelope.xml

docker-compose.yml              # Sólo servicio `app` (FastAPI) — sin PostgreSQL
.env.example                    # Variables de BD sin valores (BD existente)
pyproject.toml                  # Dependencias + config pytest/coverage
README.md
legacy-assets/                  # Read-only: WSDL + XSD fuente de verdad
```

**Nota sobre docker-compose.yml**: el servicio `app` monta el código y
arranca FastAPI. No hay servicio `db` — la BD es externa. El desarrollador
configura las credenciales en `.env` antes de `docker compose up`.

## TDD Implementation Order

### User Story 1 — REST endpoint (P1) — Fase MVP

```
RED   → tests/unit/lambda_products/test_products_service.py
           - test_sp_result_maps_to_products_query_response()
           - test_customer_not_found_raises_not_found_status()
           - test_global_timeout_returns_timeout_status()
           - test_filter_product_types_forwarded_to_repo()
RED   → tests/integration/test_postgres_repository.py
           - test_sp_returns_products_for_existing_customer()
           - test_sp_raises_customer_not_found_for_p0002()
           - test_sp_respects_include_balances_false()

GREEN → lambda_products/service/mock_repository.py
          (get_customer_products() retorna fixture JSONB dict completo)
GREEN → lambda_products/service/postgres_repository.py
          (ÚNICA SQL: SELECT fn_get_customer_products(...); P0002→CustomerNotFoundError)
GREEN → lambda_products/business/products_service.py
          (single await repo.get_customer_products(); map dict→ProductsQueryResponse)
GREEN → lambda_products/handler/products_handler.py
GREEN → app/config.py, app/middleware/, app/routers/, app/main.py

REFACTOR → revisar coverage, mapeo JSONB→dominio, longitud funciones
```

### User Story 2 — SOAP-compat endpoint (P2)

```
RED   → tests/unit/lambda_soap_adapter/test_transformer.py
           - test_valid_soap_envelope_parsed()
           - test_xsd_validation_rejects_invalid_xml()
           - test_sp_types_mapped_to_xsd_types_in_response()
             (CREDIT_CARD→CARD, SAVINGS_ACCOUNT→ACCOUNT, LOYALTY_PROGRAM→MILES)
RED   → tests/integration/test_soap_legacy_endpoint.py
           - test_soap_endpoint_returns_http_200_always()

GREEN → lambda_soap_adapter/service/xml_validator.py
GREEN → lambda_soap_adapter/service/xml_parser.py
GREEN → lambda_soap_adapter/business/transformer.py
          (incluye mapeo SP types → XSD types en respuesta XML)
GREEN → lambda_soap_adapter/handler/soap_handler.py
GREEN → app/routers/soap_router.py

REFACTOR → revisar transformación, cobertura XSD, mapeo de tipos
```

### User Story 3 — Filtros (P3)

```
RED   → extender test_products_service.py con:
           - test_filter_product_types_passed_as_text_array_to_repo()
           - test_status_filter_forwarded_to_repo()
           - test_include_balances_false_forwarded_to_repo()
           NOTE: el SP hace el filtrado; la Lambda solo pasa parámetros

GREEN → products_service.py: validar y mapear filtros del request al SP

VERIFY → cobertura + test de acceptance con fixture cc_12345678
```

### User Story 4 — Trazabilidad (P3)

```
RED   → tests/unit/test_correlation.py
           - test_correlation_id_generated_if_missing()
           - test_correlation_id_propagated_to_logs()

GREEN → app/middleware/correlation.py
GREEN → structlog bound-fields en products_service.py y transformer.py

VERIFY → tests/parity/test_soap_rest_parity.py (correlator end-to-end)
```

### Fase N — Polish

```
tests/parity/test_soap_rest_parity.py → cobertura completa 5 familias
README.md → setup, ejecución, estructura, notas de demo
pytest --cov --cov-fail-under=80
Smoke test: curl /health + REST + SOAP contra BD de test
OpenAPI alineado con implementación real
```

## Complexity Tracking

> No hay violations — ningún gate del Constitution Check en FAIL.

No se requieren ADRs para esta feature.
