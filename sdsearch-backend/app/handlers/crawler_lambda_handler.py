from app.config.logging_configuration import configure_logging
from app.crawler.crawler_runner import run_bounded


def handler(event, context):
    configure_logging()
    return run_bounded(
        event.get("id", context.aws_request_id),
        event.get("max_pages"),
        context.get_remaining_time_in_millis() / 1000,
    )
