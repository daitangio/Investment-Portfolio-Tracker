"""Deduplication key for imported transactions."""
import hashlib


def scoped_import_hash(account_id: str, row_hash: str) -> str:
    """Bind a row hash to its account: import_hash is unique across all accounts."""
    return hashlib.sha256(f"{account_id}|{row_hash}".encode()).hexdigest()
