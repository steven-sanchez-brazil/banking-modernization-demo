import asyncio
import json
from pathlib import Path
from typing import Optional

from lambda_products.business.interfaces import (
    CustomerNotFoundError,
    IProductRepository,
)

_FIXTURES_DIR = Path(__file__).parent.parent.parent / "tests" / "fixtures" / "products"

# Map document_number → fixture filename
_FIXTURE_MAP = {
    "12345678": "cc_12345678.json",
    "87654321": "cc_87654321.json",
    "99999999": "nit_99999999.json",
    "11111111": "ce_11111111.json",
    "55555555": "cc_55555555_empty.json",
}


class MockProductRepository(IProductRepository):
    def __init__(self, delay_s: float = 0.0):
        self._delay_s = delay_s

    async def get_customer_products(
        self,
        document_number: str,
        product_types: Optional[list[str]] = None,
        status: str = "ALL",
        include_pending: bool = False,
        include_balances: bool = True,
        currency: Optional[str] = None,
    ) -> dict:
        if self._delay_s:
            await asyncio.sleep(self._delay_s)

        filename = _FIXTURE_MAP.get(document_number)
        if filename is None:
            raise CustomerNotFoundError(f"No fixture for document_number={document_number}")

        fixture_path = _FIXTURES_DIR / filename
        data = json.loads(fixture_path.read_text())

        if not include_balances:
            balance_keys = {
                "credit_limit", "used_balance", "balance", "available_balance",
                "overdraft_limit", "outstanding_balance", "deposit_amount",
                "miles_balance", "miles_value_cop",
            }
            data["products"] = [
                {k: (None if k in balance_keys else v) for k, v in p.items()}
                for p in data.get("products", [])
            ]

        return data
