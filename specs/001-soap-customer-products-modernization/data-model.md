# Data Model: Customer Products Inquiry

**Branch**: `001-soap-customer-products-modernization` | **Date**: 2026-05-15

> **Acceso vía stored function.** La Lambda 2 NO consulta tablas directamente.
> La fuente de datos es la función almacenada `fn_get_customer_products()` que
> la BD expone como contrato estable. El schema interno de las tablas es opaco.
>
> El contrato completo del SP (firma, parámetros, JSONB response, errores) está
> en `docs/schema-asumido.md` — ese es el artefacto que un DBA validaría antes
> de un despliegue real.

## 1. Contrato con la BD: Stored Function

La Lambda invoca una única función almacenada por request. No hay fan-out ni
consultas tabla-por-tabla.

```sql
-- Única llamada SQL por invocación
SELECT fn_get_customer_products(
    :doc_number ::varchar,
    :product_types::text[],     -- NULL o vacío = todos los tipos
    :status      ::varchar,     -- 'ALL' | 'ACTIVE' | 'BLOCKED' | 'INACTIVE' | 'PENDING_ACTIVATION'
    :pending     ::boolean,     -- incluir PENDING_ACTIVATION cuando status='ALL'
    :balances    ::boolean,     -- FALSE → SP devuelve importes en null
    :currency    ::varchar      -- NULL = no filtrar por divisa
);
```

**El SP devuelve JSONB** con la siguiente estructura (psycopg3 lo deserializa a `dict`
automáticamente):

```json
{
  "documentNumber": "1019019019",
  "customerName":   "Marisol Ruiz",
  "segment":        "PREMIUM",
  "totalProducts":  6,
  "byType":         "CDT:1,CREDIT_CARD:2,LOYALTY_PROGRAM:1,SAVINGS_ACCOUNT:2",
  "products": [
    {
      "product_type":  "CREDIT_CARD",
      "product_id":    "CC-1111",
      "status":        "ACTIVE",
      "source_system": "CORE_BANK",
      "currency":      "COP",
      "brand": "VISA", "last4": "1111",
      "credit_limit": 40000000.00, "used_balance": 5000000.00,
      "statement_date": "2026-05-22",
      "linked_account": null, "account_number": null,
      "balance": null, "available_balance": null, "overdraft_limit": null,
      "original_amount": null, "outstanding_balance": null,
      "installments_total": null, "installments_paid": null, "next_due_date": null,
      "deposit_amount": null, "annual_rate": null, "opened_at": null, "maturity_date": null,
      "program_name": null, "miles_balance": null, "miles_value_cop": null,
      "linked_card_last4": null, "last_accrual_date": null
    }
  ]
}
```

**Tipos de producto (fuente de verdad del SP)**:

| SP value | Familia |
|---|---|
| `CREDIT_CARD` | Tarjeta de crédito |
| `DEBIT_CARD` | Tarjeta débito |
| `SAVINGS_ACCOUNT` | Cuenta de ahorros |
| `CHECKING_ACCOUNT` | Cuenta corriente |
| `LOAN` | Crédito |
| `CDT` | Certificado a término |
| `LOYALTY_PROGRAM` | Programa de lealtad / millas |

**Estados de producto**: `ACTIVE`, `BLOCKED`, `INACTIVE`, `PENDING_ACTIVATION`

**Mapeo anticorrupción SOAP → SP**: el transformer de Lambda 1 convierte entre los
tipos del XSD legacy y los del SP:

| XSD (SOAP wire) | SP (interno) |
|---|---|
| `CARD` | `CREDIT_CARD` + `DEBIT_CARD` (ambos) |
| `ACCOUNT` | `SAVINGS_ACCOUNT` + `CHECKING_ACCOUNT` (ambos) |
| `MILES` | `LOYALTY_PROGRAM` |
| `LOAN`, `CDT` | `LOAN`, `CDT` (sin cambio) |

---

## 2. Entidades de Dominio (`lambda_products/business/models.py`)

```python
# PascalCase — espejo fiel del XSD (A11)
# El repositorio convierte snake_case del JSONB a PascalCase del dominio

@dataclass(frozen=True)
class HeaderRequest:
    MessageId: str
    Channel: str
    RequestDate: str          # ISO-8601
    ConsumerApp: str | None = None

@dataclass(frozen=True)
class CustId:
    DocumentType: str         # CC | CE | NIT | PAS — validado en handler
    DocumentNumber: str       # enmascarar en logs; único parámetro que va al SP

@dataclass(frozen=True)
class ProductsQueryRequest:
    HeaderRequest: HeaderRequest
    CustId: CustId
    CustomerType: str | None = None
    ProductTypes: list[str] = field(default_factory=list)  # vacío = todos
    ProductStatus: str | None = None                       # None → 'ALL' en SP
    IncludePendingActivation: bool = False
    IncludeBalances: bool = True
    Currency: str | None = None   # preferencia de display; None en SP = no filtrar

@dataclass(frozen=True)
class Product:
    ProductType: str     # CREDIT_CARD|DEBIT_CARD|SAVINGS_ACCOUNT|CHECKING_ACCOUNT|LOAN|CDT|LOYALTY_PROGRAM
    ProductId: str       # enmascarar en logs
    Status: str          # ACTIVE|BLOCKED|INACTIVE|PENDING_ACTIVATION
    SourceSystem: str
    Currency: str | None = None
    # CREDIT_CARD / DEBIT_CARD
    Brand: str | None = None
    Last4: str | None = None          # enmascarar
    CreditLimit: float | None = None  # null si IncludeBalances=False
    UsedBalance: float | None = None  # null si IncludeBalances=False
    StatementDate: str | None = None  # enmascarar
    LinkedAccount: str | None = None  # enmascarar
    # SAVINGS_ACCOUNT / CHECKING_ACCOUNT
    AccountNumber: str | None = None  # enmascarar
    Balance: float | None = None      # null si IncludeBalances=False
    AvailableBalance: float | None = None
    OverdraftLimit: float | None = None
    # LOAN
    OriginalAmount: float | None = None
    OutstandingBalance: float | None = None
    InstallmentsTotal: int | None = None
    InstallmentsPaid: int | None = None
    NextDueDate: str | None = None    # enmascarar
    # CDT
    DepositAmount: float | None = None
    AnnualRate: float | None = None
    OpenedAt: str | None = None       # enmascarar
    MaturityDate: str | None = None   # enmascarar
    # LOYALTY_PROGRAM
    ProgramName: str | None = None
    MilesBalance: int | None = None
    MilesValueCop: float | None = None
    LinkedCardLast4: str | None = None  # enmascarar
    LastAccrualDate: str | None = None  # enmascarar

@dataclass
class Status:
    Code: str    # SUCCESS | NOT_FOUND | VALIDATION_ERROR | SYSTEM_ERROR | TIMEOUT
    Description: str

@dataclass
class Summary:
    DocumentNumber: str   # enmascarar
    CustomerName: str     # enmascarar
    TotalProducts: int
    Segment: str | None = None
    ByType: str | None = None  # e.g. "CREDIT_CARD:2,SAVINGS_ACCOUNT:1"

@dataclass
class ProductsQueryResponse:
    HeaderResponse: HeaderResponse
    Summary: Summary | None = None
    Products: list[Product] = field(default_factory=list)
```

> **Nota `PARTIAL_SUCCESS`**: con el SP como fachada, ya no hay fan-out de cores
> individuales que puedan degradarse de forma parcial. El SP devuelve todo o
> lanza excepción. `PARTIAL_SUCCESS` se elimina del dominio; el código de status
> queda como `SUCCESS | NOT_FOUND | VALIDATION_ERROR | SYSTEM_ERROR | TIMEOUT`.

---

## 3. Interfaz de Repositorio (`lambda_products/business/interfaces.py`)

```python
from abc import ABC, abstractmethod
from .models import Product

class CustomerNotFoundError(Exception):
    """SQLSTATE P0002 del SP — cliente no existe en la BD."""
    pass

class ProductRepositoryError(Exception):
    """Error de infraestructura de BD (cualquier error distinto de P0002)."""
    pass

class IProductRepository(ABC):
    """Contrato de acceso a datos. La implementación productiva invoca el SP
    fn_get_customer_products(); la implementación de test usa MockProductRepository.
    Domain no sabe cuál está activa.
    """

    @abstractmethod
    async def get_customer_products(
        self,
        document_number: str,
        product_types: list[str] | None = None,  # None = todos
        status: str = "ALL",                      # 'ALL'|'ACTIVE'|'BLOCKED'|'INACTIVE'|'PENDING_ACTIVATION'
        include_pending: bool = False,
        include_balances: bool = True,
        currency: str | None = None,
    ) -> dict:
        """Invoca fn_get_customer_products() y retorna el JSONB como dict.

        Raises:
            CustomerNotFoundError: SQLSTATE P0002 — cliente inexistente.
            ProductRepositoryError: cualquier otro error de BD.
        """
```

---

## 4. Mapeo JSONB → Dominio (`postgres_repository.py`)

El SP devuelve claves en `snake_case`; el dominio usa `PascalCase` (A11).
La conversión ocurre en la capa Data — Domain nunca ve snake_case.

| JSONB key (SP) | Dominio (PascalCase) |
|---|---|
| `document_number` | no aplica — ya estaba en el request |
| `customer_name` | `Summary.CustomerName` |
| `total_products` | `Summary.TotalProducts` |
| `by_type` | `Summary.ByType` |
| `product_type` | `Product.ProductType` |
| `product_id` | `Product.ProductId` |
| `source_system` | `Product.SourceSystem` |
| `last4` | `Product.Last4` |
| `linked_card_last4` | `Product.LinkedCardLast4` |
| todos los demás | PascalCase del XSD equivalente |

---

## 5. Modelo SOAP (Lambda 1 — `lambda_soap_adapter/business/models.py`)

```python
@dataclass(frozen=True)
class SoapEnvelope:
    correlation_id: str       # de HeaderRequest.MessageId
    raw_body_dict: dict       # dict deserializado por xmltodict

@dataclass
class TransformResult:
    success: bool
    payload: dict | None = None
    error_code: str | None = None
    error_description: str | None = None
```

---

## 6. Códigos de Status (contrato REST)

| Código | Significado | HTTP |
|---|---|---|
| `SUCCESS` | Operación exitosa | 200 |
| `NOT_FOUND` | Cliente no existe (SP lanza P0002) | 404 |
| `VALIDATION_ERROR` | Request malformado / DocumentType inválido | 400 |
| `SYSTEM_ERROR` | Error de BD u otro error técnico | 500 |
| `TIMEOUT` | SP excedió `GLOBAL_TIMEOUT_MS` | 500 |

> **Nota SOAP**: el endpoint SOAP-compat retorna **siempre HTTP 200** (patrón OSB),
> con el código en `HeaderResponse.Status.Code` (A6 del spec).

---

## 7. Escenarios de Test (fixtures — `tests/fixtures/products/`)

Cada fixture es un **JSONB dict completo** tal como lo devuelve el SP.
`MockProductRepository.get_customer_products(doc_number, ...)` carga el
fixture correspondiente y retorna el dict directamente.

| Fixture | Doc | Descripción |
|---|---|---|
| `cc_12345678.json` | 12345678 | CREDIT_CARD + SAVINGS_ACCOUNT + LOAN + LOYALTY_PROGRAM (4) |
| `cc_87654321.json` | 87654321 | 2×CREDIT_CARD + CHECKING_ACCOUNT + CDT (4) |
| `nit_99999999.json` | 99999999 | CHECKING_ACCOUNT + LOAN (2) |
| `ce_11111111.json` | 11111111 | DEBIT_CARD + SAVINGS_ACCOUNT (2) |
| `cc_55555555_empty.json` | 55555555 | `totalProducts: 0`, `products: []` |
