from app.database.collection_manager import initialize_collections
from app.database.index_manager import initialize_indexes


def main():
    initialize_collections()
    initialize_indexes()
    print("SDSearch collections and indexes are ready.")


if __name__ == "__main__":
    main()
