from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List
from bson import ObjectId


def utc_now() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def serialize_doc(doc: Dict[str, Any] | None) -> Dict[str, Any] | None:
    """Convert MongoDB ObjectId fields into string representations."""
    if doc is None:
        return None
    out: Dict[str, Any] = {}
    for key, value in doc.items():
        if key == "_id":
            out["id"] = str(value)
        elif isinstance(value, ObjectId):
            out[key] = str(value)
        elif isinstance(value, dict):
            out[key] = serialize_doc(value)
        elif isinstance(value, list):
            out[key] = [
                serialize_doc(item) if isinstance(item, dict) else (str(item) if isinstance(item, ObjectId) else item)
                for item in value
            ]
        else:
            out[key] = value
    return out


def serialize_docs(docs: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Serialize an iterable of MongoDB documents."""
    return [serialized for d in docs if (serialized := serialize_doc(d)) is not None]
