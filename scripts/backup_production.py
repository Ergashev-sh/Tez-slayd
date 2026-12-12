"""Create a verified, private backup of the live Tez Slayd application.

This script is intended to run on the Alwaysdata host immediately before a
production deployment. It never changes the source database: SQLite's online
backup API creates a consistent snapshot in a restricted backup directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EXCLUDED_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", "logs"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


def _env_value(env_file: Path, name: str) -> str | None:
    value = os.environ.get(name)
    if value:
        return value.strip().strip("\"'")

    if not env_file.is_file():
        return None
    for line in env_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("export "):
            stripped = stripped[7:].lstrip()
        key, separator, raw = stripped.partition("=")
        if separator and key.strip() == name:
            return raw.strip().strip("\"'").strip()
    return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _source_commit(app_dir: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(app_dir), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _sqlite_snapshot(source_path: Path, target_path: Path) -> dict[str, Any]:
    if not source_path.is_file():
        raise FileNotFoundError(f"Production SQLite database not found: {source_path}")

    source = sqlite3.connect(str(source_path), timeout=30)
    target = sqlite3.connect(str(target_path), timeout=30)
    try:
        source.execute("PRAGMA busy_timeout=30000")
        source.execute("PRAGMA query_only=ON")
        source.backup(target, pages=256, sleep=0.1)
        integrity = target.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError(f"SQLite backup integrity check failed: {integrity!r}")

        tables = [
            row[0]
            for row in target.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        row_counts = {}
        for table in tables:
            quoted = '"' + table.replace('"', '""') + '"'
            row_counts[table] = int(
                target.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
            )
        target.commit()
        return {
            "integrity_check": "ok",
            "table_count": len(tables),
            "tables": row_counts,
        }
    finally:
        target.close()
        source.close()


def _archive_application(app_dir: Path, database_path: Path, archive_path: Path) -> int:
    file_count = 0
    excluded_database_files = {
        database_path.resolve(),
        Path(str(database_path) + "-wal").resolve(),
        Path(str(database_path) + "-shm").resolve(),
    }
    with tarfile.open(archive_path, mode="w:gz", compresslevel=6) as archive:
        for current, directories, files in os.walk(app_dir, followlinks=False):
            current_path = Path(current)
            directories[:] = sorted(
                name for name in directories
                if name not in EXCLUDED_DIRS and not (current_path / name).is_symlink()
            )
            for name in sorted(directories):
                path = current_path / name
                archive.add(path, arcname=path.relative_to(app_dir).as_posix(), recursive=False)
            for name in sorted(files):
                path = current_path / name
                if path.is_symlink() or path.resolve() in excluded_database_files or path.suffix.lower() in EXCLUDED_SUFFIXES:
                    continue
                archive.add(path, arcname=path.relative_to(app_dir).as_posix(), recursive=False)
                file_count += 1
    return file_count


def _sqlite_table_counts(database_path: Path) -> dict[str, int]:
    connection = sqlite3.connect(str(database_path), timeout=30)
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError("Restored SQLite snapshot failed integrity_check.")
        tables = [
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        counts = {}
        for table in tables:
            quoted = '"' + table.replace('"', '""') + '"'
            counts[table] = int(connection.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0])
        return counts
    finally:
        connection.close()


def _verify_restore(database_backup: Path, archive_path: Path, expected_database: dict[str, Any]) -> dict[str, Any]:
    """Restore both artifacts into a temporary directory and verify their contents."""
    with tempfile.TemporaryDirectory(prefix="tez-slayd-restore-verify-") as temporary:
        restore_root = Path(temporary)
        restored_database = restore_root / "database-restored.sqlite3"
        shutil.copy2(database_backup, restored_database)
        restored_counts = _sqlite_table_counts(restored_database)
        if restored_counts != expected_database.get("tables", {}):
            raise RuntimeError("Restored SQLite table/row counts do not match the snapshot manifest.")
        application_root = restore_root / "application"
        application_root.mkdir(mode=0o700)
        with tarfile.open(archive_path, mode="r:gz") as archive:
            members = archive.getmembers()
            if not members:
                raise RuntimeError("Application archive contains no entries.")
            for member in members:
                member_path = Path(member.name)
                if member_path.is_absolute() or ".." in member_path.parts:
                    raise RuntimeError("Application archive contains an unsafe path.")
                if member.issym() or member.islnk() or member.isdev():
                    raise RuntimeError("Application archive contains an unsupported special entry.")
            archive.extractall(path=application_root, members=members, filter="data")
        restored_env = application_root / ".env"
        if not restored_env.is_file() or not restored_env.stat().st_size:
            raise RuntimeError("Restored application archive is missing readable .env configuration.")
        restored_files = sum(1 for path in application_root.rglob("*") if path.is_file())
        if not restored_files:
            raise RuntimeError("Restored application archive contains no readable files.")
        return {
            "sqlite_integrity_check": "ok",
            "sqlite_tables_match": True,
            "sqlite_table_count": len(restored_counts),
            "sqlite_rows_total": sum(restored_counts.values()),
            "application_archive_readable": True,
            "application_files_restored": restored_files,
            "temporary_restore": True,
        }


def create_backup(app_dir: Path, backup_root: Path) -> Path:
    app_dir = app_dir.resolve()
    backup_root = backup_root.expanduser().resolve()
    env_file = app_dir / ".env"
    if not env_file.is_file():
        raise FileNotFoundError("Production .env file is missing; backup aborted.")

    configured_path = _env_value(env_file, "DATABASE_PATH") or "data/tez_slayd.sqlite3"
    database_path = Path(configured_path).expanduser()
    if not database_path.is_absolute():
        database_path = app_dir / database_path
    database_path = database_path.resolve()
    if not database_path.is_file():
        raise FileNotFoundError(
            f"Configured production database does not exist: {database_path}"
        )

    backup_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(backup_root, 0o700)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir = backup_root / f"backup-{timestamp}-{os.getpid()}"
    backup_dir.mkdir(mode=0o700)
    os.chmod(backup_dir, 0o700)

    try:
        database_backup = backup_dir / "database.sqlite3"
        database_report = _sqlite_snapshot(database_path, database_backup)
        archive_path = backup_dir / "application-files.tar.gz"
        file_count = _archive_application(app_dir, database_path, archive_path)

        if not archive_path.is_file() or not archive_path.stat().st_size:
            raise RuntimeError("Application backup archive is empty or unreadable.")
        restore_report = _verify_restore(database_backup, archive_path, database_report)

        os.chmod(database_backup, 0o600)
        os.chmod(archive_path, 0o600)
        manifest = {
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_commit": _source_commit(app_dir),
            "database_source": str(database_path),
            "database_snapshot": "database.sqlite3",
            "database_sha256": _sha256(database_backup),
            "database": database_report,
            "application_archive": "application-files.tar.gz",
            "application_archive_sha256": _sha256(archive_path),
            "application_files": file_count,
            "restore_test": restore_report,
        }
        manifest_path = backup_dir / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.chmod(manifest_path, 0o600)
        return backup_dir
    except Exception:
        shutil.rmtree(backup_dir, ignore_errors=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Back up Tez Slayd before deployment.")
    parser.add_argument("--app", required=True, type=Path)
    parser.add_argument("--backup-root", required=True, type=Path)
    args = parser.parse_args()
    backup_dir = create_backup(args.app, args.backup_root)
    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    print("PRODUCTION_BACKUP_VERIFIED")
    print(f"Backup directory: {backup_dir}")
    print(json.dumps(manifest, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
