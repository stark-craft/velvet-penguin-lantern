"""Nine clearly labelled DEV-only leaderboard fixtures. --remove deletes them."""
import argparse
from pathlib import Path
import sqlite3
import time
from dotenv import dotenv_values

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root", type=Path, default=Path(r"C:\scrappyV3"))
parser.add_argument("--remove", action="store_true")
args = parser.parse_args()
config = dotenv_values(args.root / ".env")
if not (config.get("NEWSSCRAPPER_ENV") == "development"
        and config.get("TECHAXIS_IDENTITY_MODE") == "knox_development"
        and str(config.get("DISCOVERY_HUNT_DEV_REPLAY", "")).lower() == "true"):
    raise SystemExit("This script only operates with the existing DEV Knox replay configuration.")
runtime = Path(config.get("NEWSSCRAPPER_RUNTIME_DIR") or args.root / "news_scrapper/runtime")
database = runtime / "discovery_hunt/discovery_hunt_dev.db"
if not database.is_file():
    raise SystemExit("Open the DEV hunt once to initialize its separate database, then run this script.")
ids = [f"discovery.demo.{number:02}" for number in range(1, 10)]
with sqlite3.connect(database.as_uri() + "?mode=rw", uri=True) as db:
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("BEGIN IMMEDIATE")
    for employee in ids:
        db.execute("DELETE FROM participants WHERE knox_id=?", (employee,))
    if not args.remove:
        now = int(time.time() * 1000)
        for number, employee in enumerate(ids, 1):
            duration = 60000 + number * 30000
            db.execute("""INSERT INTO participants
                (knox_id,status,offered_at,started_at,ended_at,step,revision)
                VALUES(?,'completed',?,?,?,?,1)""",
                (employee, now-900000, now-600000, now-600000+duration, 5))
print("Nine DEV demo explorers removed." if args.remove else "Nine DEV demo explorers added. Real participant progress unchanged.")
