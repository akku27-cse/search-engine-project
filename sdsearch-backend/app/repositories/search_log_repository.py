from datetime import timedelta

from app.config.application_settings import settings
from app.database.mongodb_client import database
from app.models.search_log_model import SearchLog


def append(record: SearchLog):
    database().search_logs.insert_one(
        {
            **record.model_dump(),
            "expires_at": record.executed_at + timedelta(days=settings().search_log_retention_days),
        }
    )


def summary():
    result = next(
        database().search_logs.aggregate(
            [
                {
                    "$group": {
                        "_id": None,
                        "total": {"$sum": 1},
                        "mean_ms": {"$avg": "$execution_time_ms"},
                    }
                }
            ]
        ),
        {},
    )
    return result.get("total", 0), result.get("mean_ms")
