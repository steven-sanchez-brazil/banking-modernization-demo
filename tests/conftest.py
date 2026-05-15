import pytest
import uuid
from httpx import AsyncClient, ASGITransport


@pytest.fixture
async def test_client():
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.fixture
def correlation_id_fixture() -> str:
    return "f47ac10b-58cc-4372-a567-0e02b2c3d479"


@pytest.fixture
def sample_request_dict(correlation_id_fixture: str) -> dict:
    return {
        "HeaderRequest": {
            "MessageId": correlation_id_fixture,
            "Channel": "MOBILE",
            "RequestDate": "2026-05-15T10:00:00Z",
            "ConsumerApp": "BancaMovil",
        },
        "CustId": {
            "DocumentType": "CC",
            "DocumentNumber": "12345678",
        },
        "IncludeBalances": True,
        "IncludePendingActivation": False,
    }
