from fastapi import APIRouter, Request
from fastapi.responses import Response as FastAPIResponse

router = APIRouter()

_UNAUTHORIZED_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
    "<soapenv:Body>"
    "<sch:getCustomerProductsInquiryRs"
    ' xmlns:sch="http://demo.bank/services/customers/customerproductsinquiry/v1/schemas">'
    "<HeaderResponse><Status><Code>UNAUTHORIZED</Code>"
    "<Description>Missing or invalid Authorization header</Description>"
    "</Status></HeaderResponse>"
    "</sch:getCustomerProductsInquiryRs>"
    "</soapenv:Body>"
    "</soapenv:Envelope>"
)


@router.post("/soap/legacy")
async def soap_legacy(request: Request):
    from app.config import get_settings

    settings = get_settings()
    auth = request.headers.get("Authorization", "")
    if auth != f"Bearer {settings.demo_auth_token}":
        return FastAPIResponse(
            content=_UNAUTHORIZED_XML,
            media_type="text/xml",
            status_code=401,
        )

    body_bytes = await request.body()
    correlation_id = request.state.correlation_id
    repo = getattr(request.app.state, "db_repo", None)

    from lambda_soap_adapter.handler.soap_handler import handle_soap

    xml_str, http_code = await handle_soap(body_bytes, correlation_id, repo=repo)
    return FastAPIResponse(content=xml_str, media_type="text/xml", status_code=http_code)
