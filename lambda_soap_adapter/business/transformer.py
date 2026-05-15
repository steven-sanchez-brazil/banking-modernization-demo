"""Pure functions: extract REST payload from SOAP dict, build SOAP response dict."""
from typing import Any

# SP product_type → XSD ProductType mapping (anticorruption layer)
_SP_TO_XSD_TYPE = {
    "CREDIT_CARD": "CARD",
    "DEBIT_CARD": "CARD",
    "SAVINGS_ACCOUNT": "ACCOUNT",
    "CHECKING_ACCOUNT": "ACCOUNT",
    "LOYALTY_PROGRAM": "MILES",
    # LOAN and CDT pass through unchanged
}


def extract_query_request(soap_dict: dict) -> dict:
    """Extract a products handler-compatible dict from a parsed SOAP envelope."""
    envelope = soap_dict.get("soapenv:Envelope", soap_dict.get("Envelope", {}))
    body = envelope.get("soapenv:Body", envelope.get("Body", {}))

    # The request element may appear under various namespace prefixes after parsing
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
    """Build an XML-serializable dict from Lambda 2 response, mapping SP types to XSD types."""
    header = lambda2_response.get("HeaderResponse", {})
    result: dict = {
        "HeaderResponse": {
            "MessageId": original_correlation_id,
            "ResponseDate": header.get("ResponseDate", ""),
            "Status": header.get("Status", {}),
        },
    }

    summary = lambda2_response.get("Summary")
    if summary:
        result["Summary"] = summary

    products = lambda2_response.get("Products", [])
    if products:
        mapped_products = []
        for p in products:
            product_copy = dict(p)
            sp_type = product_copy.get("ProductType", "")
            product_copy["ProductType"] = _SP_TO_XSD_TYPE.get(sp_type, sp_type)
            mapped_products.append(product_copy)
        result["Products"] = mapped_products

    return result
