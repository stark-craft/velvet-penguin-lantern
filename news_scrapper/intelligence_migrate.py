"""Offline migration and parity verification; no AI services or scheduler imports."""
import argparse
import json
from pathlib import Path

from news_scrapper.intelligence_store import IntelligenceStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("import", "audit", "activate", "health", "export"))
    parser.add_argument("--runtime", required=True, type=Path,
                        help="Actual NEWS_RUNTIME_DIR used by the backend")
    parser.add_argument("--destination", type=Path,
                        help="New, nonexistent directory for rollback export")
    args = parser.parse_args()
    history = args.runtime / "intelligence_store" / "unified" / "history"
    db_path = args.runtime / "intelligence_store" / "intelligence.db"
    if args.command in ("import", "audit", "activate") and not history.is_dir():
        parser.error("Unified history directory does not exist: "+str(history))
    if args.command != "import" and not db_path.is_file():
        parser.error("Intelligence database does not exist: "+str(db_path))
    store = IntelligenceStore(db_path)
    if args.command == "export":
        if args.destination is None or args.destination.exists():
            parser.error("--destination must name a new directory")
        report = store.export_json(args.destination)
        print(json.dumps({"export": report}, indent=2))
        return 0 if report["ok"] else 1
    if args.command == "activate":
        print(json.dumps({"activation": store.activate(history)}, indent=2))
        return 0
    if args.command == "health":
        health = store.health()
        print(json.dumps({"database": str(db_path), "health": health}, indent=2))
        return 0 if health["ok"] else 1
    if args.command == "import":
        report = store.sync_directory(history)
        print(json.dumps({"migration": report}, indent=2))
        if report["errors"]:
            return 1
    audit = store.audit(history)
    print(json.dumps({"database": str(db_path), "audit": audit}, indent=2))
    return 0 if audit["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
