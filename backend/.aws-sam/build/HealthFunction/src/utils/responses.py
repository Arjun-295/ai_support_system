from typing import Any


def success_response(data: Any = None, *, status_code: int = 200) -> dict:
    return {"statusCode": status_code, "body": {"success": True, "data": data}}


def error_response(error: Exception, *, status_code: int | None = None) -> dict:
    code = getattr(error, "code", "INTERNAL_ERROR")
    resolved_status = status_code or getattr(error, "status_code", 500)
    message = getattr(error, "message", str(error))
    details = getattr(error, "details", None)
    body = {"success": False, "error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return {"statusCode": resolved_status, "body": body}
