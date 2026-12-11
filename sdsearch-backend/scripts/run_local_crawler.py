import argparse
import json

from app.config.logging_configuration import configure_logging
from app.crawler.crawler_runner import run_bounded


def main():
    parser = argparse.ArgumentParser(description="Run one bounded SDSearch crawl batch")
    parser.add_argument("--max-pages", type=int)
    parser.add_argument("--run-id")
    args = parser.parse_args()
    configure_logging()
    print(json.dumps(run_bounded(args.run_id, args.max_pages)))


if __name__ == "__main__":
    main()
