
import xmltodict
from lxml import etree

_SOAP_ENV_NS = "http://schemas.xmlsoap.org/soap/envelope/"
_SCH_NS = "http://demo.bank/services/customers/customerproductsinquiry/v1/schemas"
_COMM_NS = "http://demo.bank/common/v1/schemas"

_NS_MAP = {
    _SOAP_ENV_NS: "soapenv",
    _SCH_NS: "sch",
    _COMM_NS: "comm",
}

_SOAP = "{%s}" % _SOAP_ENV_NS
_SCH = "{%s}" % _SCH_NS
_COMM = "{%s}" % _COMM_NS

_MONETARY_FIELDS = frozenset({
    "CreditLimit", "UsedBalance", "Balance", "AvailableBalance",
    "OverdraftLimit", "OutstandingBalance", "DepositAmount", "MilesValueCop",
    "OriginalAmount",
})

_SUMMARY_ORDER = ("DocumentNumber", "CustomerName", "Segment", "TotalProducts", "ByType")


def parse_soap_body(xml_bytes: bytes) -> dict:
    """Parse SOAP envelope bytes → dict, stripping namespace prefixes."""
    parsed = xmltodict.parse(
        xml_bytes,
        namespaces=_NS_MAP,
        force_list=("sch:ProductTypes",),
    )
    return parsed


def _sub(parent, tag: str, text: str) -> None:
    el = etree.SubElement(parent, tag)
    el.text = text


def _money(val) -> str:
    try:
        return f"{float(val):.2f}"
    except (TypeError, ValueError):
        return str(val)


def build_soap_response(response_dict: dict, namespace_map: dict) -> str:
    """Wrap response_dict in a SOAP envelope matching legacy wire format exactly.

    Produces:
      SOAP-ENV: prefix on Envelope/Header/Body
      ns3: prefix for schema elements (getCustomerProductsInquiryRs and all children)
      ns2: prefix for common elements inside HeaderResponse
    """
    # Envelope declares only SOAP-ENV namespace
    envelope = etree.Element(f"{_SOAP}Envelope", nsmap={"SOAP-ENV": _SOAP_ENV_NS})
    etree.SubElement(envelope, f"{_SOAP}Header")
    body = etree.SubElement(envelope, f"{_SOAP}Body")

    # Response root declares both comm (ns2) and schema (ns3) namespaces
    rs = etree.SubElement(
        body,
        f"{_SCH}getCustomerProductsInquiryRs",
        nsmap={"ns2": _COMM_NS, "ns3": _SCH_NS},
    )

    # HeaderResponse uses ns3:, its children use ns2:
    header_data = response_dict.get("HeaderResponse", {})
    hr = etree.SubElement(rs, f"{_SCH}HeaderResponse")
    _sub(hr, f"{_COMM}MessageId", str(header_data.get("MessageId") or ""))
    _sub(hr, f"{_COMM}ResponseDate", str(header_data.get("ResponseDate") or ""))
    status_data = header_data.get("Status", {})
    st = etree.SubElement(hr, f"{_COMM}Status")
    _sub(st, f"{_COMM}Code", str(status_data.get("Code") or ""))
    _sub(st, f"{_COMM}Description", str(status_data.get("Description") or ""))

    # Summary in legacy field order, all ns3:
    summary = response_dict.get("Summary")
    if summary:
        s = etree.SubElement(rs, f"{_SCH}Summary")
        for key in _SUMMARY_ORDER:
            val = summary.get(key)
            if val is not None:
                _sub(s, f"{_SCH}{key}", str(val))

    # Products, all ns3:, monetary fields formatted to 2 decimal places
    products = response_dict.get("Products") or []
    if not isinstance(products, list):
        products = [products]
    for prod in products:
        pe = etree.SubElement(rs, f"{_SCH}Products")
        for key, val in prod.items():
            if val is None:
                continue
            text = _money(val) if key in _MONETARY_FIELDS else str(val)
            _sub(pe, f"{_SCH}{key}", text)

    return etree.tostring(
        envelope, pretty_print=True, xml_declaration=True, encoding="UTF-8"
    ).decode()
