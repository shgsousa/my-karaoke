from karaoke_pipeline import DatabaseManager, StorageManager, DATABASE_PATH, VAULT_PATH

def get_db():
    return DatabaseManager(DATABASE_PATH)

def get_storage():
    return StorageManager(VAULT_PATH)
