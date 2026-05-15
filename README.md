# banco-demo — Customer Products Inquiry

Modernización del servicio SOAP `CustomerProductsInquiryService` como API REST,
manteniendo compatibilidad de wire-format XML para consumidores legacy (Strangler Fig).

## Arquitectura

```
┌─────────────────────────────────────────────┐
│  FastAPI app  (app/)                        │
│  POST /api/v1/customers/products/inquiry    │  ← canal REST
│  POST /soap/legacy                          │  ← canal SOAP (wire-format XML)
│  GET  /health                               │
└───────────────┬─────────────────────────────┘
                │
        ┌───────▼────────┐        ┌────────────────────────┐
        │ lambda_products │        │ lambda_soap_adapter    │
        │  handler/       │◄───────│  handler/soap_handler  │
        │  business/      │        │  business/transformer  │
        │  service/       │        │  service/xml_*         │
        └───────┬────────┘        └────────────────────────┘
                │
        ┌───────▼────────┐
        │ IProductRepository│
        │  MockProductRepository  (tests/demo)
        │  PostgresProductRepository (producción)
        └───────┬────────┘
                │
        ┌───────▼────────┐
        │  BD PostgreSQL  │  ← externa y preexistente
        │  fn_get_customer_products()
        └────────────────┘
```

**Principio Strangler Fig**: la BD PostgreSQL es externa y preexistente. El
servicio se conecta al legacy — no crea schema ni ejecuta DDL.

## Setup rápido

```bash
git clone <repo-url>
cd banco-demo
cp .env.example .env
# Completar las variables POSTGRES_* con las credenciales de la BD accesible
```

Variables requeridas en `.env` (ver `.env.example`):

| Variable | Descripción |
|---|---|
| `POSTGRES_HOST` | Host del servidor PostgreSQL |
| `POSTGRES_DB` | Nombre de la base de datos |
| `POSTGRES_USER` | Usuario con permiso `EXECUTE` sobre la función |
| `POSTGRES_PASSWORD` | Contraseña |
| `POSTGRES_SCHEMA` | Schema que contiene la función (default: `public`) |
| `DEMO_AUTH_TOKEN` | Token Bearer para autenticación (demo) |

### Opcional: datos de demo

Si no tienes acceso a una BD con datos bancarios, carga el seed incluido:

```bash
psql -d <tu-bd-local> -f docs/seed-demo.sql
```

Incluye 5 clientes ficticios: CC/12345678, CC/87654321, NIT/99999999,
CE/11111111, CC/55555555. Ver `docs/schema-asumido.md` para el contrato completo.

## Levantar el stack

```bash
docker compose up --build
```

El servicio arranca en `http://localhost:8000`. Si la BD no es accesible en
startup, falla rápido con error claro en logs.

## Endpoints

| Endpoint | Método | Descripción |
|---|---|---|
| `/api/v1/customers/products/inquiry` | POST | Consulta REST de productos |
| `/soap/legacy` | POST | Endpoint SOAP wire-format XML legacy |
| `/health` | GET | Health check |
| `/docs` | GET | Swagger UI (OpenAPI 3.1) |

Todos los endpoints requieren `Authorization: Bearer <DEMO_AUTH_TOKEN>`.

### Ejemplo REST

```bash
curl -s -X POST http://localhost:8000/api/v1/customers/products/inquiry \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer demo-token-local" \
  -d '{
    "HeaderRequest": {
      "MessageId": "test-001",
      "Channel": "MOBILE",
      "RequestDate": "2026-05-15T10:00:00Z"
    },
    "CustId": {
      "DocumentType": "CC",
      "DocumentNumber": "12345678"
    },
    "IncludeBalances": true,
    "IncludePendingActivation": false
  }' | python3 -m json.tool
```

### Ejemplo SOAP

```bash
curl -s -X POST http://localhost:8000/soap/legacy \
  -H "Content-Type: text/xml" \
  -H "Authorization: Bearer demo-token-local" \
  -d '<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope
  xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"
  xmlns:sch="http://demo.bank/services/customers/customerproductsinquiry/v1/schemas"
  xmlns:comm="http://demo.bank/common/v1/schemas">
  <soapenv:Header/>
  <soapenv:Body>
    <sch:getCustomerProductsInquiryRq>
      <sch:HeaderRequest>
        <comm:MessageId>test-soap-001</comm:MessageId>
        <comm:Channel>LEGACY_CHANNEL</comm:Channel>
        <comm:RequestDate>2026-05-15T10:00:00Z</comm:RequestDate>
      </sch:HeaderRequest>
      <sch:CustId>
        <sch:DocumentType>CC</sch:DocumentType>
        <sch:DocumentNumber>12345678</sch:DocumentNumber>
      </sch:CustId>
    </sch:getCustomerProductsInquiryRq>
  </soapenv:Body>
</soapenv:Envelope>'
```

## Tests

### Unitarios (sin BD — usan MockProductRepository)

```bash
# En el host
pip install -e ".[dev]"
pytest tests/unit/ -v

# En Docker
docker compose run --rm app pytest tests/unit/ -v
```

### Integración (requieren BD de test)

```bash
pytest tests/integration/ -v
```

### Paridad SOAP↔REST

```bash
pytest tests/parity/ -v
```

### Suite completa con cobertura

```bash
pytest --cov --cov-fail-under=80 --cov-report=term-missing
```

## Observabilidad

Los logs JSON estructurados aparecen en consola (`docker compose logs -f app`).
Los campos sensibles (`DocumentNumber`, `CustomerName`, balances, fechas de
vencimiento) aparecen siempre como `"***"`. Cada log incluye `correlationId`
propagado end-to-end desde el header HTTP o el `MessageId` SOAP.

Las trazas OTel se emiten a consola vía `ConsoleSpanExporter`.

## Sustituir MockRepository por adaptador real

El servicio implementa el patrón Repository (Principio I — inversión de dependencias).
Para conectar a PostgreSQL en producción, el `PostgresProductRepository` ya está
implementado en `lambda_products/service/postgres_repository.py`. Basta con que
`POSTGRES_*` vars apunten a la BD correcta: el lifespan de FastAPI crea el pool
automáticamente.

Para sustituir por otro sistema (REST, gRPC, SDK propio de un core bancario):
implementar `IProductRepository` de `lambda_products/business/interfaces.py` e
inyectarlo en `app/main.py`.

## Referencias

- `docs/schema-asumido.md` — contrato exacto de la stored function `fn_get_customer_products`
- `docs/seed-demo.sql` — datos ficticios para evaluadores
- `specs/001-soap-customer-products-modernization/contracts/openapi.yaml` — contrato OpenAPI 3.1
- `legacy-assets/xsd/` — XSD original del WSDL legacy
