import argparse

from app.database.collection_manager import initialize_collections
from app.database.index_manager import initialize_indexes
from app.repositories.index_revision_repository import recover_offline


def main():
    parser = argparse.ArgumentParser(description="Initialize SDSearch collections and indexes")
    parser.add_argument(
        "--recover-cache-writers",
        action="store_true",
        help="Clear interrupted revision writers after quiescing API and crawler writes",
    )
    args = parser.parse_args()
    initialize_collections()
    initialize_indexes()
    if args.recover_cache_writers:
        recover_offline()
    print("SDSearch collections and indexes are ready.")


if __name__ == "__main__":
    main()
