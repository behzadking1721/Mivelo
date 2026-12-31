"""Create verified, point-in-time SQLite backups for Mivelo."""

import argparse
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def create_backup(database_path: Path, backup_directory: Path) -> Path:
    """Create an independent SQLite backup and verify its integrity."""
    source_path = Path(database_path).expanduser().resolve()
    destination_directory = Path(backup_directory).expanduser().resolve()

    if not source_path.is_file():
        raise FileNotFoundError(f"Database file does not exist: {source_path}")

    destination_directory.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination_path = destination_directory / f"mivelo-{timestamp}.sqlite3"
    if source_path == destination_path:
        raise ValueError("Backup destination must differ from the source database.")

    try:
        source = sqlite3.connect(source_path, timeout=30)
        try:
            destination = sqlite3.connect(destination_path)
            try:
                source.backup(destination)
                result = destination.execute("PRAGMA integrity_check").fetchone()
                if result is None or result[0] != "ok":
                    raise sqlite3.DatabaseError("Backup integrity check failed.")
            finally:
                destination.close()
        finally:
            source.close()
        try:
            destination_path.chmod(0o600)
        except OSError:
            # Windows ACLs, rather than POSIX mode bits, control file access.
            pass
        return destination_path
    except Exception:
        destination_path.unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a verified Mivelo SQLite backup.")
    parser.add_argument("--database", default="data/mivelo.db")
    parser.add_argument("--destination", default="backups")
    args = parser.parse_args()
    backup_path = create_backup(Path(args.database), Path(args.destination))
    print(f"Verified backup created: {backup_path}")


if __name__ == "__main__":
    main()
