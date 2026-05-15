from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class SoapEnvelope:
    correlation_id: str
    raw_body_dict: dict


@dataclass(frozen=True)
class TransformResult:
    success: bool
    payload: Optional[dict] = None
    error_code: Optional[str] = None
    error_description: Optional[str] = None
