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

---

## Probar con SoapUI

### 1. Crear el proyecto

1. Abrir SoapUI → **File → New REST Project** (o **New SOAP Project**; da igual, usaremos Request manual)
2. En la URL inicial escribe: `http://localhost:8000/soap/legacy`
3. Haz clic en **OK**

### 2. Configurar la request

En el panel de la request:

| Campo | Valor |
|---|---|
| **Method** | `POST` |
| **Endpoint** | `http://localhost:8000` |
| **Path** | `/soap/legacy` |

**Headers** (pestaña *Headers*):

| Header | Valor |
|---|---|
| `Content-Type` | `text/xml; charset=utf-8` |
| `Authorization` | `Bearer demo-token-local` |

**Body** (pestaña *Body*, seleccionar modo *XML*):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope
  xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"
  xmlns:sch="http://demo.bank/services/customers/customerproductsinquiry/v1/schemas"
  xmlns:comm="http://demo.bank/common/v1/schemas">
  <soapenv:Header/>
  <soapenv:Body>
    <sch:getCustomerProductsInquiryRq>
      <sch:HeaderRequest>
        <comm:MessageId>demo-products-001</comm:MessageId>
        <comm:Channel>LEGACY_CHANNEL</comm:Channel>
        <comm:RequestDate>2026-05-15T10:00:00Z</comm:RequestDate>
      </sch:HeaderRequest>
      <sch:CustId>
        <sch:DocumentType>NIT</sch:DocumentType>
        <sch:DocumentNumber>9009000900</sch:DocumentNumber>
      </sch:CustId>
    </sch:getCustomerProductsInquiryRq>
  </soapenv:Body>
</soapenv:Envelope>
```

> Valores válidos para `DocumentType`: `CC`, `CE`, `NIT`, `PAS`

### 3. Respuesta esperada

La respuesta debe ser HTTP 200 con `Content-Type: text/xml` y estructura idéntica al servicio legado:

```xml
<?xml version='1.0' encoding='UTF-8'?>
<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">
  <SOAP-ENV:Header/>
  <SOAP-ENV:Body>
    <ns3:getCustomerProductsInquiryRs
        xmlns:ns2="http://demo.bank/common/v1/schemas"
        xmlns:ns3="http://demo.bank/services/customers/customerproductsinquiry/v1/schemas">
      <ns3:HeaderResponse>
        <ns2:MessageId>demo-products-001</ns2:MessageId>
        <ns2:ResponseDate>2026-05-15T17:33:52.169637+00:00</ns2:ResponseDate>
        <ns2:Status>
          <ns2:Code>OK</ns2:Code>
          <ns2:Description>Returned 3 product(s) for 9009000900</ns2:Description>
        </ns2:Status>
      </ns3:HeaderResponse>
      <ns3:Summary>
        <ns3:DocumentNumber>9009000900</ns3:DocumentNumber>
        <ns3:CustomerName>...</ns3:CustomerName>
        <ns3:Segment>...</ns3:Segment>
        <ns3:TotalProducts>3</ns3:TotalProducts>
        <ns3:ByType>...</ns3:ByType>
      </ns3:Summary>
      <ns3:Products>
        ...
      </ns3:Products>
    </ns3:getCustomerProductsInquiryRs>
  </SOAP-ENV:Body>
</SOAP-ENV:Envelope>
```

### 4. Filtros opcionales en el request SOAP

Agrega estos elementos dentro de `<sch:getCustomerProductsInquiryRq>` según necesites:

```xml
<!-- Solo tarjetas de crédito -->
<sch:ProductTypes>
  <sch:ProductType>CREDIT_CARD</sch:ProductType>
</sch:ProductTypes>

<!-- Solo productos activos (default: ALL) -->
<sch:ProductStatus>ACTIVE</sch:ProductStatus>

<!-- Sin incluir balances -->
<sch:IncludeBalances>false</sch:IncludeBalances>

<!-- Solo incluir moneda COP -->
<sch:Currency>COP</sch:Currency>

<!-- Incluir pendientes de activación -->
<sch:IncludePendingActivation>true</sch:IncludePendingActivation>
```

### 5. Casos de error

| Escenario | Resultado |
|---|---|
| Sin header `Authorization` | HTTP 401, XML con `Code: UNAUTHORIZED` |
| Token incorrecto | HTTP 401 |
| `DocumentType` inválido | HTTP 200, XML con `Code: VALIDATION_ERROR` |
| Cliente no encontrado | HTTP 200, XML con `Code: NOT_FOUND` |
| XML malformado | HTTP 200, XML con `Code: VALIDATION_ERROR` |

---

## Probar con REST (JSON)

### curl

```bash
curl -s -X POST http://localhost:8000/api/v1/customers/products/inquiry \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer demo-token-local" \
  -d '{
    "HeaderRequest": {
      "MessageId": "demo-rest-001",
      "Channel": "MOBILE",
      "RequestDate": "2026-05-15T10:00:00Z"
    },
    "CustId": {
      "DocumentType": "NIT",
      "DocumentNumber": "9009000900"
    },
    "IncludeBalances": true,
    "IncludePendingActivation": false
  }' | python3 -m json.tool
```

### Swagger UI

Abrir `http://localhost:8000/docs` en el navegador, hacer clic en **Authorize** e ingresar `Bearer demo-token-local`.

### Body completo (todos los campos)

```json
{
  "HeaderRequest": {
    "MessageId": "demo-rest-001",
    "Channel": "MOBILE",
    "RequestDate": "2026-05-15T10:00:00Z",
    "ConsumerApp": "app-movil"
  },
  "CustId": {
    "DocumentType": "CC",
    "DocumentNumber": "12345678"
  },
  "CustomerType": "NATURAL",
  "ProductTypes": ["CREDIT_CARD", "SAVINGS_ACCOUNT"],
  "ProductStatus": "ACTIVE",
  "IncludeBalances": true,
  "IncludePendingActivation": false,
  "Currency": "COP"
}
```

> `ProductTypes` vacío o ausente = devuelve todos los tipos.  
> `ProductStatus` valores válidos: `ACTIVE`, `BLOCKED`, `INACTIVE`, `PENDING_ACTIVATION`, `ALL` (default).

### Respuesta exitosa

```json
{
  "HeaderResponse": {
    "MessageId": "demo-rest-001",
    "ResponseDate": "2026-05-15T17:33:52.169637+00:00",
    "Status": {
      "Code": "SUCCESS",
      "Description": "Operación exitosa"
    }
  },
  "Summary": {
    "DocumentNumber": "12345678",
    "CustomerName": "Hernando Suarez",
    "TotalProducts": 4,
    "Segment": "PREMIUM",
    "ByType": "CREDIT_CARD:2,SAVINGS_ACCOUNT:2"
  },
  "Products": [
    {
      "ProductType": "CREDIT_CARD",
      "ProductId": "CC-1111",
      "Status": "ACTIVE",
      "SourceSystem": "CORE_BANK",
      "Currency": "COP",
      "Brand": "VISA",
      "Last4": "1111",
      "CreditLimit": 40000000.0,
      "UsedBalance": 5000000.0,
      "StatementDate": "2026-05-22"
    }
  ]
}
```

### Casos de error REST

| Escenario | HTTP | `Code` |
|---|---|---|
| Sin header `Authorization` | 401 | — |
| `DocumentType` inválido | 200 | `VALIDATION_ERROR` |
| `DocumentNumber` vacío | 200 | `VALIDATION_ERROR` |
| Cliente no encontrado | 200 | `NOT_FOUND` |
| BD no disponible / timeout | 200 | `SYSTEM_ERROR` / `TIMEOUT` |

### curl — verificar salud del servicio

```bash
curl -s http://localhost:8000/health | python3 -m json.tool
# {
#   "status": "ok",
#   "service": "banco-demo",
#   "db": "connected",          ← "mock" si no hay BD configurada
#   "repo": "PostgresProductRepository"
# }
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
