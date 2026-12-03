"""Local employee directory. No search history, recipient or message persistence."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import threading
import time
import unicodedata

KNOX_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
MAX_RESULTS = 20


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def read_workbook(path):
    from openpyxl import load_workbook
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if "Sheet1" not in workbook.sheetnames:
            raise ValueError("Missing Sheet1")
        rows = iter(workbook["Sheet1"].values)
        headers = next(rows, ())
        names = [normalize(value) for value in headers]
        if names.count("name") != 1 or names.count("id") != 1:
            raise ValueError("Expected exactly one Name and one ID column")
        ni, ii = names.index("name"), names.index("id")
        employees = {}
        duplicates = 0
        for row_no, row in enumerate(rows, 2):
            name = row[ni] if ni < len(row) else None
            ident = row[ii] if ii < len(row) else None
            if name is None and ident is None:
                continue
            if not isinstance(name, str) or not isinstance(ident, str):
                raise ValueError(f"Invalid text record at row {row_no}")
            name, ident = name.strip(), ident.strip()
            if not name or len(name) > 250 or not KNOX_ID.fullmatch(ident):
                raise ValueError(f"Invalid name or Knox ID at row {row_no}")
            if any(unicodedata.category(ch).startswith("C") for ch in name):
                raise ValueError(f"Invalid name at row {row_no}")
            key = ident.casefold()
            if key in employees:
                if normalize(employees[key][0]) != normalize(name):
                    raise ValueError(f"Conflicting duplicate Knox ID at row {row_no}")
                duplicates += 1
                continue
            employees[key] = (name, ident)
        if not employees:
            raise ValueError("Empty directory; refusing replacement")
        return list(employees.values()), duplicates
    finally:
        workbook.close()


class EmployeeDirectory:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self._revision = None
        self._rows = ()

    def _connect(self):
        db = sqlite3.connect(str(self.path), timeout=5)
        db.execute("PRAGMA busy_timeout=5000")
        return db

    def import_workbook(self, path):
        employees, duplicates = read_workbook(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock, closing(self._connect()) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS employees (
                knox_id TEXT PRIMARY KEY COLLATE NOCASE, display_name TEXT NOT NULL,
                normalized_name TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS directory_metadata (
                id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL,
                imported_at INTEGER NOT NULL, employee_count INTEGER NOT NULL)""")
            db.execute("DELETE FROM employees")
            db.executemany("INSERT INTO employees VALUES(?,?,?)",
                           [(ident, name, normalize(name)) for name, ident in employees])
            db.execute("""INSERT INTO directory_metadata VALUES(1,1,?,?)
                ON CONFLICT(id) DO UPDATE SET revision=revision+1,
                imported_at=excluded.imported_at, employee_count=excluded.employee_count""",
                (int(time.time()),len(employees)))
            self._revision = None
        return {"employees":len(employees),"duplicates_skipped":duplicates}

    def _snapshot(self):
        if not self.path.is_file():
            raise FileNotFoundError("Employee directory not imported")
        with self.lock, closing(self._connect()) as db, db:
            db.execute("BEGIN")
            revision = db.execute("SELECT revision,imported_at,employee_count FROM directory_metadata WHERE id=1").fetchone()
            if not revision:
                raise RuntimeError("Directory not initialized")
            stamp = tuple(revision)
            if self._revision != stamp:
                rows = db.execute("SELECT display_name,knox_id,normalized_name FROM employees").fetchall()
                self._rows = tuple((name,ident,norm,ident.casefold(),
                    tuple(re.findall(r"\w+",norm)),tuple(re.split(r"[._-]",ident.casefold())))
                    for name,ident,norm in rows)
                self._revision = stamp
            return self._rows

    def search(self, query, limit=MAX_RESULTS):
        query = normalize(query)
        if len(query)<2 or len(query)>100:
            return []
        terms = query.split()
        matches = []
        for name,ident,norm,fold_id,name_tokens,id_tokens in self._snapshot():
            tokens = name_tokens + id_tokens
            if not all(term in norm or term in fold_id for term in terms):
                # Support abbreviated multiword prefixes across name tokens.
                if not all(any(token.startswith(term) for token in tokens) for term in terms):
                    continue
            rank = (0 if query == fold_id else 1 if query == norm else
                    2 if norm.startswith(query) or fold_id.startswith(query) else
                    3 if all(any(token.startswith(term) for token in tokens) for term in terms) else 4)
            matches.append((rank,norm,fold_id,name,ident))
        matches.sort()
        return [{"name":row[3],"id":row[4]} for row in matches[:max(1,min(int(limit),MAX_RESULTS))]]


def main():
    import argparse
    import json
    parser = argparse.ArgumentParser(description="Import local employee directory (no network)")
    parser.add_argument("--excel",type=Path,required=True)
    parser.add_argument("--runtime",type=Path,required=True)
    args=parser.parse_args()
    try:
        result=EmployeeDirectory(args.runtime/"employee_directory.db").import_workbook(args.excel)
    except Exception as error:
        # Validation errors we raise include row numbers only. Avoid echoing
        # arbitrary spreadsheet/library exception text containing employee data.
        message = str(error) if isinstance(error, ValueError) and str(error).startswith(
            ("Missing Sheet1","Expected exactly","Invalid text record at row","Invalid name or Knox ID at row",
             "Invalid name at row","Conflicting duplicate Knox ID at row","Empty directory")
        ) else type(error).__name__
        parser.exit(1, f"Directory import failed: {message}\n")
    print(json.dumps(result,indent=2))


if __name__ == "__main__":
    main()
