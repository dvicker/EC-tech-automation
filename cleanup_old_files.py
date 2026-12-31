#!/usr/bin/env python3
"""
Delete old files from a configurable set of folders.

Examples:
  # Preview only (nothing is deleted)
  ./cleanup_old_files.py --dry-run

  # Use a config file
  ./cleanup_old_files.py --config ~/obs_cleanup.json

  # Or pass everything on the command line
  ./cleanup_old_files.py --folder ~/Movies/OBS --folder /Volumes/Media/Streams \
      --days 30 --ext mkv --ext mp4

Config file format (JSON):
{
  "folders": ["~/Movies/OBS", "/Volumes/Media/Streams"],
  "days": 30,
  "extensions": ["mkv", "mp4", "mov", "flv"],
  "recursive": false,
  "remove_empty_dirs": false
}
Command-line options override values in the config file.
"""

import argparse
import json
import logging
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

DEFAULT_LOG = Path("~/Library/Logs/cleanup_old_files.log").expanduser()


def parse_args():
    p = argparse.ArgumentParser(description="Delete files older than N days.")
    p.add_argument("--config", type=Path, help="Path to JSON config file")
    p.add_argument("--folder", action="append", dest="folders",
                   help="Folder to clean (repeat for multiple)")
    p.add_argument("--days", type=float, help="Delete files older than this many days")
    p.add_argument("--ext", action="append", dest="extensions",
                   help="Only delete files with this extension (repeat for multiple). "
                        "Omit to match all files.")
    p.add_argument("--recursive", action="store_true", default=None,
                   help="Also look in subfolders")
    p.add_argument("--remove-empty-dirs", action="store_true", default=None,
                   help="Remove subfolders left empty (only with --recursive)")
    p.add_argument("--dry-run", action="store_true",
                   help="Show what would be deleted without deleting")
    p.add_argument("--log", type=Path, default=DEFAULT_LOG, help="Log file path")
    return p.parse_args()


def load_settings(args):
    cfg = {}
    if args.config:
        try:
            with open(args.config.expanduser()) as f:
                cfg = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            sys.exit(f"Error reading config {args.config}: {e}")

    settings = {
        "folders": args.folders or cfg.get("folders", []),
        "days": args.days if args.days is not None else cfg.get("days"),
        "extensions": args.extensions or cfg.get("extensions", []),
        "recursive": args.recursive if args.recursive is not None else cfg.get("recursive", False),
        "remove_empty_dirs": (args.remove_empty_dirs if args.remove_empty_dirs is not None
                              else cfg.get("remove_empty_dirs", False)),
    }

    if not settings["folders"]:
        sys.exit("Error: no folders specified (use --folder or a config file).")
    if settings["days"] is None:
        sys.exit("Error: file age not specified (use --days or a config file).")
    if settings["days"] < 0:
        sys.exit("Error: --days must be zero or greater.")

    settings["folders"] = [Path(f).expanduser() for f in settings["folders"]]
    settings["extensions"] = {e.lower().lstrip(".") for e in settings["extensions"]}
    return settings


def setup_logging(log_path):
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fh = RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=3)
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.addHandler(fh)
    root.addHandler(sh)


def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def clean_folder(folder, cutoff, extensions, recursive, remove_empty_dirs, dry_run):
    deleted = freed = errors = 0

    if not folder.is_dir():
        logging.warning("Skipping (not a folder): %s", folder)
        return deleted, freed, errors

    # Safety: never operate on filesystem root or the home directory itself
    if folder.resolve() in (Path("/"), Path.home().resolve()):
        logging.error("Refusing to clean %s", folder)
        return deleted, freed, errors

    iterator = folder.rglob("*") if recursive else folder.glob("*")
    for path in iterator:
        try:
            # Skip symlinks, directories, and hidden files (e.g. .DS_Store)
            if path.is_symlink() or not path.is_file() or path.name.startswith("."):
                continue
            if extensions and path.suffix.lower().lstrip(".") not in extensions:
                continue
            st = path.stat()
            if st.st_mtime >= cutoff:
                continue

            if dry_run:
                logging.info("[DRY RUN] Would delete %s (%s)", path, human(st.st_size))
            else:
                path.unlink()
                logging.info("Deleted %s (%s)", path, human(st.st_size))
            deleted += 1
            freed += st.st_size
        except OSError as e:
            logging.error("Could not process %s: %s", path, e)
            errors += 1

    if recursive and remove_empty_dirs and not dry_run:
        # Deepest folders first so parents empty out too
        for d in sorted((p for p in folder.rglob("*") if p.is_dir()),
                        key=lambda p: len(p.parts), reverse=True):
            try:
                d.rmdir()  # only succeeds if empty
                logging.info("Removed empty folder %s", d)
            except OSError:
                pass

    return deleted, freed, errors


def main():
    args = parse_args()
    setup_logging(args.log.expanduser())
    s = load_settings(args)

    cutoff = time.time() - s["days"] * 86400
    mode = "DRY RUN" if args.dry_run else "LIVE"
    logging.info("Starting cleanup (%s): older than %s days, folders=%s, ext=%s",
                 mode, s["days"], [str(f) for f in s["folders"]],
                 sorted(s["extensions"]) or "all")

    total_deleted = total_freed = total_errors = 0
    for folder in s["folders"]:
        d, f, e = clean_folder(folder, cutoff, s["extensions"], s["recursive"],
                               s["remove_empty_dirs"], args.dry_run)
        total_deleted += d
        total_freed += f
        total_errors += e

    verb = "would free" if args.dry_run else "freed"
    logging.info("Done: %d file(s), %s %s, %d error(s)",
                 total_deleted, verb, human(total_freed), total_errors)
    sys.exit(1 if total_errors else 0)


if __name__ == "__main__":
    main()
