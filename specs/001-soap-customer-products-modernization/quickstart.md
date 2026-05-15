# Quickstart — Customer Products Inquiry Demo

> **Premisa de modernización (Strangler Fig)**: la demo se conecta a una BD
> PostgreSQL existente. No se crea un schema nuevo ni se ejecuta DDL. El
> desarrollador debe proveer credenciales a una BD accesible que cumpla el
> contrato descrito en `docs/schema-asumido.md`.
>
> Para reproducir la demo completa sin una BD de producción real, ejecutar
> primero `docs/seed-demo.sql` contra cualquier instancia PostgreSQL local
> (ver paso 1b).

## Prerequisitos

- Docker Desktop / Docker Engine + Compose plugin (v2+)
- Python 3.12 (sólo para ejecutar tests localmente fuera de Docker)
- `git` — repositorio ya clonado
- **Acceso a una BD PostgreSQL** con el schema de `docs/schema-asumido.md`
  (productiva, de desarrollo, o local con el seed aplicado)

## 1a. Configurar conexión a BD existente

```bash
cp .env.example .env
# Completar las variables POSTGRES_* con las credenciales de la BD accesible
```

Variables de conexión a configurar en `.env`:

```dotenv
# Base de datos existente (completar con valores reales — sin defaults)
POSTGRES_HOST=<host-de-la-bd>
POSTGRES_PORT=5432
POSTGRES_DB=<nombre-de-la-base>
POSTGRES_USER=<usuario-solo-lectura>
POSTGRES_PASSWORD=<contraseña>
POSTGRES_SCHEMA=<schema-bancario>   # e.g. public, bancario, core

# Aplicación
APP_PORT=8000
LOG_LEVEL=INFO

# Auth demo (token estático — no usar en producción)
DEMO_AUTH_TOKEN=demo-token-local

# Timeouts del fan-out (milisegundos)
CORE_TIMEOUT_MS=800
GLOBAL_TIMEOUT_MS=1500

# OpenTelemetry
OTEL_SERVICE_NAME=banco-demo
OTEL_EXPORTER=console
```

> **Seguridad**: el usuario configurado debe tener sólo permisos `SELECT`
> sobre las tablas `customers` y `products` del schema indicado
> (Principio III — mínimo privilegio).

## 1b. Opcional: cargar datos de demo en PostgreSQL local

Si no tienes acceso a una BD con datos bancarios, puedes usar cualquier
instancia PostgreSQL local y cargar el seed de evaluación:

```bash
# Crear la BD (si no existe)
createdb bancademo_local

# Aplicar schema asumido + datos ficticios
psql -d bancademo_local -f docs/schema-asumido.md  # solo documentación
psql -d bancademo_local -f docs/seed-demo.sql       # schema + datos de demo

# Actualizar .env:
# POSTGRES_HOST=localhost
# POSTGRES_DB=bancademo_local
# POSTGRES_USER=<tu-usuario-local>
# POSTGRES_SCHEMA=public
```

## 2. Levantar el stack

```bash
docker compose up --build
```

Esto:
1. Construye la imagen Python 3.12 con todas las dependencias.
2. Inicia FastAPI en `http://localhost:8000` conectado a la BD configurada.

> La BD es externa — no se levanta un contenedor PostgreSQL. Si la conexión
> falla, FastAPI lanza error en el `lifespan` antes de aceptar requests.

**Primera vez**: el build tarda ~60s. Las siguientes usan la cache de Docker.

## 3. Verificar que el stack está listo

```bash
curl http://localhost:8000/health
# → {"status": "ok", "service": "banco-demo", "db": "connected"}
```

Si la BD no es accesible, el campo `"db"` mostrará `"error"` con el mensaje
de conexión para diagnóstico.

## 4. Explorar el contrato REST — Swagger UI

Abrir en el navegador: **http://localhost:8000/docs**

O descargar el OpenAPI generado:

```bash
curl http://localhost:8000/openapi.json > /tmp/openapi.json
```

## 5. Invocar el endpoint REST

```bash
# Reemplazar DocumentNumber con un valor existente en tu BD
curl -s -X POST http://localhost:8000/api/v1/customers/products/inquiry \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer demo-token-local" \
  -d '{
    "HeaderRequest": {
      "MessageId": "test-corr-id-001",
      "Channel": "QUICKSTART",
      "RequestDate": "2026-05-15T10:00:00Z"
    },
    "CustId": {
      "DocumentType": "CC",
      "DocumentNumber": "12345678"
    },
    "IncludeBalances": true
  }' | python3 -m json.tool
```

Con el seed de demo cargado: respuesta esperada `Status.Code = "SUCCESS"`,
4 productos (CARD, ACCOUNT, LOAN, MILES) para `CC/12345678`.

## 6. Invocar el endpoint SOAP-compatible

```bash
curl -s -X POST http://localhost:8000/soap/legacy \
  -H "Content-Type: text/xml; charset=utf-8" \
  -H "SOAPAction: getCustomerProductsInquiry" \
  -H "Authorization: Bearer demo-token-local" \
  -d '<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope
  xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"
  xmlns:sch="http://demo.bank/services/customers/customerproductsinquiry/v1/schemas"
  xmlns:comm="http://demo.bank/common/v1/schemas">
  <soapenv:Header/>
  <soapenv:Body>
    <sch:getCustomerProductsInquiryRq>
      <comm:HeaderRequest>
        <comm:MessageId>test-corr-id-soap-001</comm:MessageId>
        <comm:Channel>LEGACY_CHANNEL</comm:Channel>
        <comm:RequestDate>2026-05-15T10:00:00Z</comm:RequestDate>
      </comm:HeaderRequest>
      <sch:CustId>
        <sch:DocumentType>CC</sch:DocumentType>
        <sch:DocumentNumber>12345678</sch:DocumentNumber>
      </sch:CustId>
    </sch:getCustomerProductsInquiryRq>
  </soapenv:Body>
</soapenv:Envelope>'
```

Respuesta esperada: XML con namespace original y `Status.Code = SUCCESS`.

## 7. Ejecutar tests

### Tests unitarios (sin BD — usan MockProductRepository)

```bash
# Desde Docker
docker compose run --rm app pytest tests/unit/ -v

# Desde el host (requiere Python 3.12)
pip install -e ".[dev]"
pytest tests/unit/ -v
```

### Tests de integración (requieren BD de test)

Los tests de integración necesitan una BD PostgreSQL accesible con el schema
de `docs/schema-asumido.md` y los datos de `docs/seed-demo.sql`. Configurar
las variables de entorno antes de ejecutar:

```bash
# Opción A: misma BD del .env (si es de desarrollo)
pytest tests/integration/ -v

# Opción B: BD de test separada con variables explícitas
TEST_POSTGRES_HOST=localhost TEST_POSTGRES_DB=bancademo_test \
  pytest tests/integration/ -v

# Opción C: pytest-postgresql (instancia temporal gestionada por pytest)
# Requiere PostgreSQL instalado localmente
pytest tests/integration/ --postgresql-host=localhost -v
```

### Cobertura completa (unitarios + integración + paridad)

```bash
pytest --cov --cov-fail-under=80 --cov-report=term-missing
```

## 8. Verificar observabilidad

Los logs estructurados JSON aparecen en la consola del contenedor `app`:

```bash
docker compose logs -f app
```

Ejemplo de log (campos sensibles enmascarados):

```json
{
  "timestamp": "2026-05-15T10:00:00.123Z",
  "level": "INFO",
  "service": "banco-demo",
  "correlationId": "test-corr-id-001",
  "message": "products_inquiry completed",
  "documentType": "CC",
  "documentNumber": "***",
  "totalProducts": 4,
  "cores": ["CORE_CARDS", "CORE_ACCOUNTS", "CORE_CREDIT", "LOYALTY"],
  "duration_ms": 45
}
```

Las trazas OTel se emiten a consola con el exportador `ConsoleSpanExporter`.

## 9. Parar el stack

```bash
docker compose down    # detener y eliminar el contenedor app
```

> No hay volumen de PostgreSQL que eliminar — la BD es externa.

## Notas sobre el demo

- **BD externa**: la demo se conecta a PostgreSQL existente, no la crea.
  Si la BD no es accesible en el arranque, el servicio falla rápido con
  error claro en logs (no silenciosamente).
- **Autenticación**: el token `demo-token-local` es estático. No usar en producción.
- **SLA**: los valores de timeout (800ms/1500ms) son ilustrativos para el demo.
- **Datos**: el script `docs/seed-demo.sql` contiene datos ficticios para
  evaluación — no son datos bancarios reales.
- **TLS**: no aplica en local. En producción es obligatorio (Principio III).
- **Cores reales**: en el demo, `PostgresProductRepository` consulta la BD
  existente por `product_type`. En producción, cada `IProductRepository`
  apuntaría a un sistema bancario distinto (REST/gRPC/SDK propio de cada core).
- **Schema contrato**: ver `docs/schema-asumido.md` para las tablas y columnas
  exactas que el repositorio espera encontrar en la BD conectada.
