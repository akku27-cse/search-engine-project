from pymongo.errors import CollectionInvalid

from app.database.mongodb_client import database

COLLECTIONS = ("web_pages", "crawl_queue", "domains", "crawl_history", "search_logs")


def initialize_collections():
    db = database()
    existing = set(db.list_collection_names())
    for name in COLLECTIONS:
        if name not in existing:
            try:
                db.create_collection(name)
            except CollectionInvalid:
                if name not in db.list_collection_names():
                    raise
