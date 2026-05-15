import logging
from typing import Optional

from psycopg.errors import RaiseException
from psycopg_pool import AsyncConnectionPool

from lambda_products.business.interfaces import (
    CustomerNotFoundError,
    IProductRepository,
    ProductRepositoryError,
)

_log = logging.getLogger(__name__)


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
        sql = f"SELECT {self._schema}.fn_get_customer_products(%s, %s, %s, %s, %s, %s)"
        params = (
            document_number,
            product_types or None,
            status,
            include_pending,
            include_balances,
            currency,
        )
        _log.info(
            "pg_repo_call schema=%s doc=%s types=%s status=%s pending=%s balances=%s currency=%s",
            self._schema, document_number, product_types, status,
            include_pending, include_balances, currency,
        )
        try:
            async with self._pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(sql, params)
                    row = await cur.fetchone()
                    if row is None:
                        _log.warning("pg_repo_no_row doc=%s", document_number)
                        raise CustomerNotFoundError(f"No row returned for {document_number}")
                    _log.info("pg_repo_ok doc=%s keys=%s", document_number, list(row[0].keys()) if row[0] else None)
                    return row[0]
        except CustomerNotFoundError:
            raise
        except RaiseException as e:
            _log.error("pg_repo_raise_exception sqlstate=%s msg=%s", e.sqlstate, str(e))
            if e.sqlstate == "P0002":
                raise CustomerNotFoundError(str(e)) from e
            raise ProductRepositoryError(str(e)) from e
        except Exception as e:
            _log.error("pg_repo_exception type=%s msg=%s", type(e).__name__, str(e))
            raise ProductRepositoryError(str(e)) from e
