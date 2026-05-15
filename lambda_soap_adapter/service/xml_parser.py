
import xmltodict

_SOAP_ENV_NS = "http://schemas.xmlsoap.org/soap/envelope/"
_SCH_NS = "http://demo.bank/services/customers/customerproductsinquiry/v1/schemas"
_COMM_NS = "http://demo.bank/common/v1/schemas"

_NS_MAP = {
    _SOAP_ENV_NS: "soapenv",
    _SCH_NS: "sch",
    _COMM_NS: "comm",
}


def parse_soap_body(xml_bytes: bytes) -> dict:
    """Parse SOAP envelope bytes → dict, stripping namespace prefixes."""
    parsed = xmltodict.parse(
        xml_bytes,
        namespaces=_NS_MAP,
        force_list=("sch:ProductTypes",),
    )
    return parsed


def build_soap_response(response_dict: dict, namespace_map: dict) -> str:
    """Wrap response_dict in a SOAP envelope and serialize to XML string."""
    envelope = {
        "soapenv:Envelope": {
            "@xmlns:soapenv": _SOAP_ENV_NS,
            "@xmlns:sch": _SCH_NS,
            "@xmlns:comm": _COMM_NS,
            "soapenv:Header": None,
            "soapenv:Body": {
                "sch:getCustomerProductsInquiryRs": response_dict,
            },
        }
    }
    return xmltodict.unparse(envelope, pretty=True, full_document=True)
