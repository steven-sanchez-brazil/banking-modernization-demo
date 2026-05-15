"""SOAP handler: validates XML, transforms to REST payload, calls Lambda 2, builds response."""
import asyncio

from lambda_soap_adapter.business.transformer import build_soap_response_dict, extract_query_request
from lambda_soap_adapter.service.xml_parser import build_soap_response, parse_soap_body
from lambda_soap_adapter.service.xml_validator import validate_soap_request


def _error_xml(correlation_id: str, code: str, description: str) -> str:
    resp = {
        "HeaderResponse": {
            "MessageId": correlation_id,
            "ResponseDate": "",
            "Status": {"Code": code, "Description": description},
        }
    }
    return build_soap_response(resp, {})


async def handle_soap(xml_bytes: bytes, correlation_id: str, repo=None) -> tuple[str, int]:
    """Validate → parse → transform → call Lambda 2 → build SOAP response. Always returns HTTP 200."""
    ok, error_msg = validate_soap_request(xml_bytes)
    if not ok:
        return _error_xml(correlation_id, "VALIDATION_ERROR", error_msg), 200

    soap_dict = parse_soap_body(xml_bytes)
    payload = extract_query_request(soap_dict)

    # MessageId from the SOAP request is the canonical correlation id to echo back
    soap_message_id = payload.get("HeaderRequest", {}).get("MessageId") or correlation_id
    payload["correlationId"] = soap_message_id

    from lambda_products.handler.products_handler import handle

    loop = asyncio.get_event_loop()
    lambda2_response = await loop.run_in_executor(None, handle, payload, repo)

    response_dict = build_soap_response_dict(lambda2_response, soap_message_id)
    xml_str = build_soap_response(response_dict, {})
    return xml_str, 200
