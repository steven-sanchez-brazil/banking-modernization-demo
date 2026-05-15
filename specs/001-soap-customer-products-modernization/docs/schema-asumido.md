# Schema Asumido — Contrato de la Stored Function

**Feature**: `001-soap-customer-products-modernization` | **Date**: 2026-05-15

> **Artefacto de validación DBA.** Este documento describe exactamente cómo
> `PostgresProductRepository` accede a la BD. El acceso es exclusivamente a
> través de la función almacenada `fn_get_customer_products()`. La Lambda
> **no lee tablas directamente** — el DBA debe garantizar que esta función
> existe y tiene la firma descrita aquí antes de cualquier despliegue.

## Variables de entorno requeridas

| Variable | Descripción |
|---|---|
| `POSTGRES_HOST` | Host del servidor PostgreSQL |
| `POSTGRES_PORT` | Puerto (típicamente `5432`) |
| `POSTGRES_DB` | Nombre de la base de datos |
| `POSTGRES_USER` | Usuario con permiso `EXECUTE` sobre `fn_get_customer_products` |
| `POSTGRES_PASSWORD` | Contraseña del usuario |
| `POSTGRES_SCHEMA` | Schema que contiene la función (e.g. `public`, `bancario`) |

> **Mínimo privilegio (Principio III)**: el usuario de la Lambda solo necesita
> `GRANT EXECUTE ON FUNCTION fn_get_customer_products(...) TO <usuario>;`
> No requiere `SELECT` sobre ninguna tabla individual.

---

## Firma de la función almacenada

```sql
CREATE OR REPLACE FUNCTION {schema}.fn_get_customer_products(
    p_document_number  VARCHAR,                 -- requerido: nº de documento del cliente
    p_product_types    TEXT[]   DEFAULT NULL,   -- NULL o array vacío = devuelve todos los tipos
    p_product_status   VARCHAR  DEFAULT 'ALL',  -- 'ALL' | 'ACTIVE' | 'BLOCKED' | 'INACTIVE' | 'PENDING_ACTIVATION'
    p_include_pending  BOOLEAN  DEFAULT FALSE,  -- solo aplica cuando p_product_status='ALL'
    p_include_balances BOOLEAN  DEFAULT TRUE,   -- FALSE → campos monetarios devueltos como null
    p_currency         VARCHAR  DEFAULT NULL    -- filtro case-insensitive; NULL = no filtrar
) RETURNS JSONB
LANGUAGE plpgsql
STABLE
AS $$
-- Implementación interna (opaca para la Lambda)
$$;
```

---

## Invocación desde la Lambda

```python
# lambda_products/service/postgres_repository.py
async with pool.connection() as conn:
    async with conn.cursor() as cur:
        await cur.execute(
            f"SELECT {schema}.fn_get_customer_products("
            "%s::varchar, %s::text[], %s::varchar, "
            "%s::boolean, %s::boolean, %s::varchar)",
            (
                document_number,        # p_document_number
                product_types or None,  # p_product_types (None → todos)
                status,                 # p_product_status ('ALL' por defecto)
                include_pending,        # p_include_pending
                include_balances,       # p_include_balances
                currency,               # p_currency (None = no filtrar)
            ),
        )
        row = await cur.fetchone()
        return row[0]   # psycopg3 deserializa JSONB → dict automáticamente
```

---

## Estructura del JSONB retornado

```json
{
  "documentNumber": "1019019019",
  "customerName":   "Marisol Ruiz",
  "segment":        "PREMIUM",
  "totalProducts":  6,
  "byType":         "CDT:1,CREDIT_CARD:2,LOYALTY_PROGRAM:1,SAVINGS_ACCOUNT:2",
  "products": [
    {
      "product_type":         "CREDIT_CARD",
      "product_id":           "CC-1111",
      "status":               "ACTIVE",
      "source_system":        "CORE_BANK",
      "currency":             "COP",
      "brand":                "VISA",
      "last4":                "1111",
      "credit_limit":         40000000.00,
      "used_balance":          5000000.00,
      "statement_date":       "2026-05-22",
      "linked_account":       null,
      "account_number":       null,
      "balance":              null,
      "available_balance":    null,
      "overdraft_limit":      null,
      "original_amount":      null,
      "outstanding_balance":  null,
      "installments_total":   null,
      "installments_paid":    null,
      "next_due_date":        null,
      "deposit_amount":       null,
      "annual_rate":          null,
      "opened_at":            null,
      "maturity_date":        null,
      "program_name":         null,
      "miles_balance":        null,
      "miles_value_cop":      null,
      "linked_card_last4":    null,
      "last_accrual_date":    null
    }
  ]
}
```

### Tipos de producto (`product_type`)

| Valor | Familia |
|---|---|
| `CREDIT_CARD` | Tarjeta de crédito |
| `DEBIT_CARD` | Tarjeta débito |
| `SAVINGS_ACCOUNT` | Cuenta de ahorros |
| `CHECKING_ACCOUNT` | Cuenta corriente |
| `LOAN` | Crédito |
| `CDT` | Certificado de Depósito a Término |
| `LOYALTY_PROGRAM` | Programa de lealtad / millas |

### Estados de producto (`status`)

`ACTIVE` | `BLOCKED` | `INACTIVE` | `PENDING_ACTIVATION`

### Campos que van en null según `p_include_balances=false`

La función ya los devuelve como null — la Lambda **no los enmascara de nuevo**:
`credit_limit`, `used_balance`, `balance`, `available_balance`, `overdraft_limit`,
`outstanding_balance`, `deposit_amount`, `miles_balance`, `miles_value_cop`.

---

## Contrato de errores

| Condición | SQLSTATE | Acción de la Lambda |
|---|---|---|
| Cliente no encontrado | `P0002` | Levantar `CustomerNotFoundError` → status `NOT_FOUND` |
| Cualquier otro error de BD | Otro | Levantar `ProductRepositoryError` → status `SYSTEM_ERROR` |

```python
# Manejo en postgres_repository.py
from psycopg.errors import RaiseException

try:
    ...await cur.execute(...)
    row = await cur.fetchone()
    return row[0]
except RaiseException as e:
    if e.sqlstate == "P0002":
        raise CustomerNotFoundError(str(e)) from e
    raise ProductRepositoryError(str(e)) from e
except Exception as e:
    raise ProductRepositoryError(str(e)) from e
```

---

## Reglas de filtrado (comportamiento del SP — no re-filtrar en la Lambda)

| Parámetro | Comportamiento |
|---|---|
| `p_product_types=NULL` o `{}` | Devuelve todos los tipos |
| `p_product_status='ALL'` + `p_include_pending=false` | Excluye `PENDING_ACTIVATION` |
| `p_product_status='ALL'` + `p_include_pending=true` | Incluye `PENDING_ACTIVATION` |
| `p_product_status='ACTIVE'` (cualquier valor distinto de `'ALL'`) | Match exacto |
| `p_currency='COP'` | Filtro case-insensitive; productos sin currency **no se descartan** |
| `p_currency=NULL` | No filtra por divisa |

> La Lambda NO re-filtra los resultados devueltos por el SP. El SP es la fuente de verdad del filtrado.

---

## Nota sobre `DocumentType`

El SP toma `p_document_number` (sin `document_type`). La Lambda valida
`DocumentType` a nivel de handler (VALIDATION_ERROR si el valor no está en
`[CC, CE, NIT, PAS]`), pero solo pasa `DocumentNumber` al repositorio.
Esto asume que los números de documento son únicos en la BD independientemente
del tipo — decisión del equipo de BD documentada como ADR implícito.

---

## Checklist DBA — pre-despliegue

| Item | Verificación |
|---|---|
| Función `{schema}.fn_get_customer_products` existe | ☐ |
| Firma tiene exactamente 6 parámetros con los tipos indicados | ☐ |
| Función retorna `JSONB` con las claves documentadas | ☐ |
| `RAISE EXCEPTION` con `SQLSTATE = 'P0002'` cuando cliente no existe | ☐ |
| Usuario configurado tiene `EXECUTE` sobre la función (no `SELECT` en tablas) | ☐ |
| `product_type` devuelve uno de los 7 valores documentados | ☐ |
| `status` devuelve uno de los 4 valores documentados | ☐ |
| Conectividad de red desde el host de la Lambda al servidor PostgreSQL | ☐ |
