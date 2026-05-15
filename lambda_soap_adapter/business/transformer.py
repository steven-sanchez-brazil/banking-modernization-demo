"""Pure functions: extract REST payload from SOAP dict, build SOAP response dict."""
from typing import Any


def extract_query_request(soap_dict: dict) -> dict:
    """Extract a products handler-compatible dict from a parsed SOAP envelope."""
    envelope = soap_dict.get("soapenv:Envelope", soap_dict.get("Envelope", {}))
    body = envelope.get("soapenv:Body", envelope.get("Body", {}))

    rq = None
    for key, val in body.items():
        if "getCustomerProductsInquiryRq" in key:
            rq = val
            break
    if rq is None:
        rq = {}

    def _get(d: dict, *keys: str) -> Any:
        for k in keys:
            if k in d:
                return d[k]
        return None

    header_raw = _get(rq, "sch:HeaderRequest", "comm:HeaderRequest", "HeaderRequest") or {}
    cust_id_raw = _get(rq, "sch:CustId", "CustId") or {}

    return {
        "HeaderRequest": {
            "MessageId": _get(header_raw, "comm:MessageId", "MessageId"),
            "Channel": _get(header_raw, "comm:Channel", "Channel"),
            "RequestDate": _get(header_raw, "comm:RequestDate", "RequestDate"),
            "ConsumerApp": _get(header_raw, "comm:ConsumerApp", "ConsumerApp"),
        },
        "CustId": {
            "DocumentType": _get(cust_id_raw, "sch:DocumentType", "DocumentType"),
            "DocumentNumber": _get(cust_id_raw, "sch:DocumentNumber", "DocumentNumber"),
        },
        "CustomerType": _get(rq, "sch:CustomerType", "CustomerType"),
        "ProductTypes": _get(rq, "sch:ProductTypes", "ProductTypes") or [],
        "ProductStatus": _get(rq, "sch:ProductStatus", "ProductStatus"),
        "IncludePendingActivation": _get(rq, "sch:IncludePendingActivation", "IncludePendingActivation") or False,
        "IncludeBalances": _get(rq, "sch:IncludeBalances", "IncludeBalances") if _get(rq, "sch:IncludeBalances", "IncludeBalances") is not None else True,
        "Currency": _get(rq, "sch:Currency", "Currency"),
    }


def build_soap_response_dict(lambda2_response: dict, original_correlation_id: str) -> dict:
    """Build an XML-serializable dict from Lambda 2 response.

    Maps internal status codes to SOAP wire codes and preserves original
    SP product types (CREDIT_CARD, SAVINGS_ACCOUNT, LOYALTY_PROGRAM) as
    the legacy service returns them.
    """
    header = lambda2_response.get("HeaderResponse", {})
    internal_status = header.get("Status", {})
    summary = lambda2_response.get("Summary")
    products = lambda2_response.get("Products", [])

    # Map SUCCESS → OK with legacy description format; pass error codes through
    if internal_status.get("Code") == "SUCCESS":
        total = summary.get("TotalProducts", 0) if summary else 0
        doc = summary.get("DocumentNumber", "") if summary else ""
        soap_status = {
            "Code": "OK",
            "Description": f"Returned {total} product(s) for {doc}",
        }
    else:
        soap_status = internal_status

    result: dict = {
        "HeaderResponse": {
            "MessageId": original_correlation_id,
            "ResponseDate": header.get("ResponseDate", ""),
            "Status": soap_status,
        },
    }

    if summary:
        result["Summary"] = summary

    if products:
        result["Products"] = products

    return result
