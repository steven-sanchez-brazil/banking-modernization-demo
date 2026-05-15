from pathlib import Path
from typing import Tuple

from lxml import etree

_XSD_DIR = Path(__file__).parent.parent.parent / "legacy-assets" / "xsd"
_SCHEMA_PATH = _XSD_DIR / "CustomerProductsInquirySchema.xsd"

_schema: etree.XMLSchema | None = None


def _get_schema() -> etree.XMLSchema:
    global _schema
    if _schema is None:
        doc = etree.parse(str(_SCHEMA_PATH))
        _schema = etree.XMLSchema(doc)
    return _schema


def validate_soap_request(xml_bytes: bytes) -> Tuple[bool, str]:
    """Validate xml_bytes against the WSDL XSD. Never raises; returns (ok, error_msg)."""
    try:
        root = etree.fromstring(xml_bytes)
        body = root.find("{http://schemas.xmlsoap.org/soap/envelope/}Body")
        if body is None or len(body) == 0:
            return False, "SOAP Body is missing or empty"

        rq_elem = body[0]
        schema = _get_schema()
        schema.validate(rq_elem)
        errors = schema.error_log
        if errors:
            return False, "; ".join(str(e) for e in errors)
        return True, ""
    except etree.XMLSyntaxError as e:
        return False, f"Malformed XML: {e}"
    except Exception as e:
        return False, f"Validation error: {e}"
