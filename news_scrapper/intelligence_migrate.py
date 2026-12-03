"""Offline migration and parity verification; no AI services or scheduler imports."""
import argparse
import json
from pathlib import Path

from news_scrapper.intelligence_store import IntelligenceStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("import", "audit"))
    parser.add_argument("--runtime", required=True, type=Path,
                        help="Actual NEWS_RUNTIME_DIR used by the backend")
    args = parser.parse_args()
    history = args.runtime / "intelligence_store" / "unified" / "history"
    db_path = args.runtime / "intelligence_store" / "intelligence.db"
    if not history.is_dir():
        parser.error("Unified history directory does not exist: "+str(history))
    if args.command == "audit" and not db_path.is_file():
        parser.error("Intelligence database does not exist: "+str(db_path))
    store = IntelligenceStore(db_path)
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
