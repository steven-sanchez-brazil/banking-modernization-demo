import os
import pytest


def _db_vars_configured() -> bool:
    required = ["TEST_POSTGRES_HOST", "TEST_POSTGRES_DB", "TEST_POSTGRES_USER", "TEST_POSTGRES_PASSWORD"]
    return all(os.environ.get(v) for v in required)


requires_test_db = pytest.mark.skipif(
    not _db_vars_configured(),
    reason="Integration DB not configured — set TEST_POSTGRES_HOST/DB/USER/PASSWORD to run",
)


@pytest.fixture
def test_db_conninfo() -> str:
    return (
        f"host={os.environ['TEST_POSTGRES_HOST']} "
        f"port={os.environ.get('TEST_POSTGRES_PORT', '5432')} "
        f"dbname={os.environ['TEST_POSTGRES_DB']} "
        f"user={os.environ['TEST_POSTGRES_USER']} "
        f"password={os.environ['TEST_POSTGRES_PASSWORD']} "
        f"options=-c search_path={os.environ.get('TEST_POSTGRES_SCHEMA', 'public')}"
    )
