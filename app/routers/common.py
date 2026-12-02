"""Small helpers shared by routers."""
import re
from datetime import date, datetime

from fastapi import HTTPException


def coerce(value, annotation):
    """Convert JSON values to the column's python type (dates, numbers, bools)."""
    t = str(annotation)
    optional = "Optional" in t or "None" in t
    if value in ("", None) and (optional or "date" in t):
        return None
    if "datetime.date" in t and "datetime.datetime" not in t and isinstance(value, str):
        return date.fromisoformat(value[:10])
    if "float" in t:
        return float(value or 0)
    if "bool" in t:
        return value in (True, "true", "1", 1, "on")
    if re.search(r"\bint\b", t):
        return int(value)
    return value


def apply(obj, data: dict, exclude=("id", "created_at", "updated_at")):
    fields = type(obj).model_fields
    for k, v in data.items():
        if k in fields and k not in exclude:
            setattr(obj, k, coerce(v, fields[k].annotation))
    if hasattr(obj, "updated_at"):
        obj.updated_at = datetime.now()
    return obj


def get_or_404(session, model, id_):
    obj = session.get(model, id_)
    if not obj:
        raise HTTPException(404, f"{model.__name__} {id_} not found")
    return obj
