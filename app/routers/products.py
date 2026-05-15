import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from lambda_products.business.models import StatusCode
from lambda_products.handler.products_handler import handle

router = APIRouter()

_HTTP_STATUS_MAP = {
    StatusCode.NOT_FOUND: 404,
    StatusCode.VALIDATION_ERROR: 400,
    StatusCode.SYSTEM_ERROR: 500,
    StatusCode.TIMEOUT: 500,
}


@router.post("/api/v1/customers/products/inquiry")
async def get_customer_products(request: Request):
    _check_auth(request)

    import json as _json
    try:
        body = await request.json()
    except (_json.JSONDecodeError, Exception):
        return JSONResponse(
            status_code=400,
            content={"error": "Body must be valid JSON", "code": "VALIDATION_ERROR"},
        )
    if not isinstance(body, dict):
        return JSONResponse(
            status_code=400,
            content={"error": "Body must be a JSON object", "code": "VALIDATION_ERROR"},
        )
    body["correlationId"] = getattr(request.state, "correlation_id", "")

    repo = getattr(request.app.state, "db_repo", None)
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, handle, body, repo)

    status_code_str = result.get("HeaderResponse", {}).get("Status", {}).get("Code", "SUCCESS")
    http_status = _HTTP_STATUS_MAP.get(status_code_str, 200)

    if http_status != 200:
        error_desc = result["HeaderResponse"]["Status"]["Description"]
        return JSONResponse(
            status_code=http_status,
            content={"error": error_desc, "code": status_code_str},
        )
    return result


def _check_auth(request: Request) -> None:
    from fastapi import HTTPException

    from app.config import get_settings

    auth_header = request.headers.get("Authorization", "")
    expected = f"Bearer {get_settings().demo_auth_token}"
    if auth_header != expected:
        raise HTTPException(
            status_code=401,
            detail={"error": "Token de autenticación requerido", "code": "UNAUTHORIZED"},
        )
