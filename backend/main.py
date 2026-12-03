import json

from src.config import get_settings
from src.utils.logging import configure_logging


def health_handler(event, context):
    settings = get_settings()
    configure_logging(settings.log_level)
    return {
        "statusCode": 200,
        "headers": {"content-type": "application/json"},
        "body": json.dumps({
            "success": True,
            "data": {
                "status": "ok",
                "environment": settings.environment,
            },
        }),
    }
