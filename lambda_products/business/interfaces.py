from abc import ABC, abstractmethod
from typing import Optional


class CustomerNotFoundError(Exception):
    """Raised when SP returns SQLSTATE P0002 — customer not in DB."""


class ProductRepositoryError(Exception):
    """Raised for any other DB or infrastructure error."""


class IProductRepository(ABC):
    @abstractmethod
    async def get_customer_products(
        self,
        document_number: str,
        product_types: Optional[list[str]] = None,
        status: str = "ALL",
        include_pending: bool = False,
        include_balances: bool = True,
        currency: Optional[str] = None,
    ) -> dict:
        """Call fn_get_customer_products and return the JSONB as a dict.

        Raises CustomerNotFoundError when SQLSTATE is P0002.
        Raises ProductRepositoryError for any other DB error.
        """
