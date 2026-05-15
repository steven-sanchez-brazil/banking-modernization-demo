from typing import Optional

from psycopg.errors import RaiseException
from psycopg_pool import AsyncConnectionPool

from lambda_products.business.interfaces import (
    CustomerNotFoundError,
    IProductRepository,
    ProductRepositoryError,
)


class PostgresProductRepository(IProductRepository):
    def __init__(self, pool: AsyncConnectionPool, schema: str = "public"):
        self._pool = pool
        self._schema = schema

    async def get_customer_products(
        self,
        document_number: str,
        product_types: Optional[list[str]] = None,
        status: str = "ALL",
        include_pending: bool = False,
        include_balances: bool = True,
        currency: Optional[str] = None,
    ) -> dict:
        sql = (
            f"SELECT {self._schema}.fn_get_customer_products("
            "%s::varchar, %s::text[], %s::varchar, "
            "%s::boolean, %s::boolean, %s::varchar)"
        )
        params = (
            document_number,
            product_types or None,
            status,
            include_pending,
            include_balances,
            currency,
        )
        try:
            async with self._pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(sql, params)
                    row = await cur.fetchone()
                    return row[0]
        except RaiseException as e:
            if e.sqlstate == "P0002":
                raise CustomerNotFoundError(str(e)) from e
            raise ProductRepositoryError(str(e)) from e
        except Exception as e:
            raise ProductRepositoryError(str(e)) from e
