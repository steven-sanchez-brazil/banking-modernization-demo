from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ProductType(str, Enum):
    CREDIT_CARD = "CREDIT_CARD"
    DEBIT_CARD = "DEBIT_CARD"
    SAVINGS_ACCOUNT = "SAVINGS_ACCOUNT"
    CHECKING_ACCOUNT = "CHECKING_ACCOUNT"
    LOAN = "LOAN"
    CDT = "CDT"
    LOYALTY_PROGRAM = "LOYALTY_PROGRAM"


class ProductStatus(str, Enum):
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"
    INACTIVE = "INACTIVE"
    PENDING_ACTIVATION = "PENDING_ACTIVATION"


class StatusCode(str, Enum):
    SUCCESS = "SUCCESS"
    NOT_FOUND = "NOT_FOUND"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    SYSTEM_ERROR = "SYSTEM_ERROR"
    TIMEOUT = "TIMEOUT"


@dataclass(frozen=True)
class HeaderRequest:
    MessageId: str
    Channel: str
    RequestDate: str
    ConsumerApp: Optional[str] = None


@dataclass(frozen=True)
class CustId:
    DocumentType: str
    DocumentNumber: str


@dataclass(frozen=True)
class ProductsQueryRequest:
    HeaderRequest: HeaderRequest
    CustId: CustId
    CustomerType: Optional[str] = None
    ProductTypes: list = field(default_factory=list)
    ProductStatus: Optional[str] = None
    IncludePendingActivation: bool = False
    IncludeBalances: bool = True
    Currency: Optional[str] = None


@dataclass(frozen=True)
class Product:
    ProductType: str
    ProductId: str
    Status: str
    SourceSystem: str
    Currency: Optional[str] = None
    # Card fields
    Brand: Optional[str] = None
    Last4: Optional[str] = None
    CreditLimit: Optional[float] = None
    UsedBalance: Optional[float] = None
    StatementDate: Optional[str] = None
    LinkedAccount: Optional[str] = None
    # Account fields
    AccountNumber: Optional[str] = None
    Balance: Optional[float] = None
    AvailableBalance: Optional[float] = None
    OverdraftLimit: Optional[float] = None
    # Loan fields
    OriginalAmount: Optional[float] = None
    OutstandingBalance: Optional[float] = None
    InstallmentsTotal: Optional[int] = None
    InstallmentsPaid: Optional[int] = None
    NextDueDate: Optional[str] = None
    # CDT fields
    DepositAmount: Optional[float] = None
    AnnualRate: Optional[float] = None
    OpenedAt: Optional[str] = None
    MaturityDate: Optional[str] = None
    # Loyalty fields
    ProgramName: Optional[str] = None
    MilesBalance: Optional[int] = None
    MilesValueCop: Optional[float] = None
    LinkedCardLast4: Optional[str] = None
    LastAccrualDate: Optional[str] = None


@dataclass(frozen=True)
class Status:
    Code: str
    Description: str


@dataclass(frozen=True)
class Summary:
    DocumentNumber: str
    CustomerName: str
    TotalProducts: int
    Segment: Optional[str] = None
    ByType: Optional[str] = None


@dataclass(frozen=True)
class HeaderResponse:
    MessageId: str
    ResponseDate: str
    Status: Status


@dataclass(frozen=True)
class ProductsQueryResponse:
    HeaderResponse: HeaderResponse
    Summary: Optional[Summary] = None
    Products: list = field(default_factory=list)
