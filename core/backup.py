"""Backup and restore for the built-in SQLite database."""
import sqlite3
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.db import connection

APPS = ("accounts", "core", "inventory", "sales")
REQUIRED_TABLES = {"accounts_user", "core_shopsettings", "inventory_product", "sales_sale", "django_migrations"}
KEEP = 20  # automatic backups kept in the backups folder


class BackupError(Exception):
    """A backup or restore could not be done; the message is safe to show the owner."""


def backup_dir():
    path = Path(settings.DATA_DIR) / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path():
    if connection.vendor != "sqlite":
        raise BackupError(
            "Backup here only works with the built-in SQLite database. "
            "If you use MySQL, back it up with your MySQL tools."
        )
    return Path(connection.settings_dict["NAME"])


def timestamp_name(prefix="sis-backup"):
    return f"{prefix}-{datetime.now():%Y%m%d-%H%M%S}.sqlite3"


def make_backup(destination):
    """Write a consistent copy of the live database, even while it is in use."""
    source = sqlite3.connect(str(db_path()))
    target = sqlite3.connect(str(destination))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    return Path(destination)


def _prune(prefix):
    files = sorted(backup_dir().glob(f"{prefix}-*.sqlite3"), reverse=True)
    for old in files[KEEP:]:
        old.unlink(missing_ok=True)


def save_backup_to_folder():
    path = make_backup(backup_dir() / timestamp_name())
    _prune("sis-backup")
    return path


def list_backups():
    files = sorted(backup_dir().glob("*.sqlite3"), reverse=True)
    return [{"name": f.name, "size_kb": max(1, f.stat().st_size // 1024)} for f in files]


def _live_migrations():
    with connection.cursor() as cursor:
        placeholders = ",".join(["%s"] * len(APPS))
        cursor.execute(
            f"SELECT app, name FROM django_migrations WHERE app IN ({placeholders})", list(APPS)
        )
        return set(cursor.fetchall())


def validate_backup(path):
    """Raise BackupError unless `path` is a healthy backup of this system."""
    path = Path(path)
    with open(path, "rb") as handle:
        if handle.read(16) != b"SQLite format 3\x00":
            raise BackupError("That file is not a backup made by this system.")
    try:
        conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("That backup file is damaged.")
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not REQUIRED_TABLES <= tables:
                raise BackupError("That file is not a backup made by this system.")
            marks = ",".join("?" * len(APPS))
            applied = set(conn.execute(
                f"SELECT app, name FROM django_migrations WHERE app IN ({marks})", APPS
            ).fetchall())
        finally:
            conn.close()
    except sqlite3.DatabaseError:
        raise BackupError("That file is not a readable backup.")
    if applied - _live_migrations():
        raise BackupError("That backup was made by a newer version of the system and cannot be restored here.")


def restore_backup(uploaded_path):
    """Replace the live data with an uploaded backup, after saving a safety copy."""
    validate_backup(uploaded_path)
    target_path = db_path()
    safety = make_backup(backup_dir() / timestamp_name("pre-restore"))
    _prune("pre-restore")
    connection.close()
    source = sqlite3.connect(str(uploaded_path))
    target = sqlite3.connect(str(target_path))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    connection.close()
    # A backup from an older version may need newer database changes.
    call_command("migrate", verbosity=0, interactive=False)
    return safety
