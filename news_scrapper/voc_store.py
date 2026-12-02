"""Durable, isolated VOC ticket storage. All SQL inputs are parameterized."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
try:
    import sqlite3
except ImportError:  # Portable builds without SQLite must not break unrelated workspaces.
    sqlite3 = None
import threading
import uuid
from contextlib import closing
from pathlib import Path

CATEGORIES = {
    "general": "General", "signal_quality": "News & signal quality",
    "for_you": "For You & personalization", "search": "Search",
    "research": "Research", "samsung_news": "Samsung News",
    "ux": "Design & usability", "performance": "Performance",
    "access": "Access & permissions", "analytics": "Analytics", "other": "Other",
}
KINDS = {"suggestion": "Suggestion", "bug": "Bug report", "question": "Question",
         "appreciation": "Appreciation", "other": "Other"}
STATUSES = {"open": "Submitted", "acknowledged": "Acknowledged",
            "in_progress": "In progress", "resolved": "Resolved"}
PRIORITIES = {"untriaged": "Untriaged", "low": "Low", "normal": "Normal",
              "high": "High", "urgent": "Urgent"}

class Conflict(Exception):
    pass


def now_utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds")


def owner_hash(principal):
    return hashlib.sha256(str(principal).encode("utf-8")).hexdigest()


def string(value, limit, *, required=False):
    if value is None:
        value = ""
    if not isinstance(value,str):
        raise ValueError("Expected text.")
    value = value.strip()
    if required and not value:
        raise ValueError("A required field is empty.")
    if len(value)>limit:
        raise ValueError(f"Text must be at most {limit} characters.")
    return value


def option(value, values, label):
    if not isinstance(value,str) or value not in values:
        raise ValueError(f"Invalid {label}.")
    return value


def rating_value(value):
    if value is None or value == "":
        return None
    if type(value) is int and 1<=value<=5:
        return value
    if isinstance(value,str) and value in {"1","2","3","4","5"}:
        return int(value)
    raise ValueError("Rating must be between 1 and 5.")


def normalize_submission(payload):
    if not isinstance(payload,dict):
        raise ValueError("Expected a feedback object.")
    message = string(payload.get("message"),2000,required=True)
    category = payload.get("category") or payload.get("focus") or payload.get("type") or "general"
    # Existing clients sometimes provide a free-form type; preserve the
    # message, map their unknown historical category to Other.
    if not isinstance(category,str) or category not in CATEGORIES:
        category = "other"
    kind = option(payload.get("kind") or "suggestion",KINDS,"feedback type")
    subject = string(payload.get("subject"),120) or message.splitlines()[0][:120]
    request_id = string(payload.get("request_id"),100)
    if request_id and len(request_id)<8:
        raise ValueError("Invalid request identifier.")
    page = string(payload.get("page") or payload.get("surface") or "voc",120)
    # Do not retain query strings, URL credentials or arbitrary URLs.
    page = page.split("?",1)[0].split("#",1)[0]
    if "://" in page or "@" in page:
        page = "voc"
    return {"subject":subject,"message":message,"category":category,"kind":kind,
            "rating":rating_value(payload.get("rating")),"request_id":request_id or None,"page":page}


SCHEMA = """
CREATE TABLE IF NOT EXISTS voc_migrations(name TEXT PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tickets(
 id TEXT PRIMARY KEY, owner_key TEXT, legacy_pseudonym TEXT NOT NULL DEFAULT '',
 request_id TEXT, request_hash TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 subject TEXT NOT NULL, message TEXT NOT NULL, category TEXT NOT NULL, kind TEXT NOT NULL,
 rating INTEGER CHECK(rating IS NULL OR rating BETWEEN 1 AND 5),
 page TEXT NOT NULL, viewer_label TEXT NOT NULL, label_source TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('open','acknowledged','in_progress','resolved')),
 priority TEXT NOT NULL CHECK(priority IN ('untriaged','low','normal','high','urgent')),
 assignee TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1,
 legacy INTEGER NOT NULL DEFAULT 0,
 UNIQUE(owner_key,request_id)
);
CREATE INDEX IF NOT EXISTS voc_owner_created ON tickets(owner_key,created_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS voc_legacy_owner ON tickets(legacy_pseudonym,created_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS voc_created ON tickets(created_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS voc_status_created ON tickets(status,created_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS voc_category_created ON tickets(category,created_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS voc_priority_created ON tickets(priority,created_at DESC,id DESC);
CREATE TABLE IF NOT EXISTS ticket_history(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id TEXT NOT NULL REFERENCES tickets(id),
 occurred_at TEXT NOT NULL, actor TEXT NOT NULL, old_status TEXT, new_status TEXT NOT NULL,
 changes_json TEXT NOT NULL, public_note TEXT NOT NULL DEFAULT '', internal_note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS voc_history_ticket ON ticket_history(ticket_id,seq DESC);
"""


def public_ticket(row, *, reviewer=False):
    keys = ("id","subject","message","category","kind","rating","page","created_at",
            "updated_at","status","version","legacy")
    result = {key:row[key] for key in keys}
    # Keep legacy callers' field names. Do not expose ownership keys.
    result.update(timestamp=row["created_at"],focus=row["category"],type=row["category"])
    if reviewer:
        result.update(priority=row["priority"],assignee=row["assignee"],
                      viewer_name=row["viewer_label"],viewer_label=row["viewer_label"],
                      label_source=row["label_source"])
    return result


class VocStore:
    def __init__(self,path,legacy_path=None):
        self.path=Path(path)
        self.legacy_path=Path(legacy_path) if legacy_path else None
        self.ready=False
        self._lock=threading.RLock()

    def _connect(self):
        if sqlite3 is None:
            raise RuntimeError("SQLite is unavailable in this Python runtime.")
        db=sqlite3.connect(str(self.path),timeout=3.0)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def initialize(self):
        with self._lock:
            if self.ready:
                return 0
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with closing(self._connect()) as db:
                if db.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower()!="wal":
                    raise RuntimeError("VOC requires SQLite WAL.")
                db.executescript(SCHEMA)
                # Serialize migration even if another process starts together.
                db.execute("BEGIN IMMEDIATE")
                try:
                    count=self._migrate(db)
                    db.commit()
                except Exception:
                    db.rollback()
                    raise
            self.ready=True
            return count

    def _migrate(self,db):
        if db.execute("SELECT 1 FROM voc_migrations WHERE name='legacy_json_v1'").fetchone():
            return 0
        rows=[]
        if self.legacy_path and self.legacy_path.exists():
            with self.legacy_path.open("r",encoding="utf-8-sig") as handle:
                rows=json.load(handle)
            if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows):
                raise ValueError("Legacy VOC JSON is not a list of feedback objects.")
        imported=0
        used=set()
        for index,row in enumerate(rows):
            # Preserve all surviving records, including unusual legacy values.
            # The original JSON is never modified or removed.
            def legacy_text(key,default="",limit=2000):
                return str(row.get(key) or default).strip()[:limit]
            rid=legacy_text("id",limit=160)
            if not rid or rid in used:
                rid="legacy-"+hashlib.sha256(json.dumps([index,row],sort_keys=True,default=str).encode()).hexdigest()[:32]
            used.add(rid)
            message=str(row.get("message") or "")
            subject=legacy_text("subject",limit=120) or (message.splitlines()[0][:120] if message else "Legacy feedback")
            category=legacy_text("category") or legacy_text("focus") or legacy_text("type","general")
            if category not in CATEGORIES:
                category="other"
            try:
                rating=rating_value(row.get("rating"))
            except ValueError:
                rating=None
            status=legacy_text("status","open")
            if status not in STATUSES:
                status="open"
            created=legacy_text("timestamp") or legacy_text("created_at") or now_utc()
            updated=legacy_text("updated_at") or created
            pseudo=str(row.get("viewer_pseudonym") or "").strip()
            if len(pseudo)!=16 or any(c not in "0123456789abcdef" for c in pseudo):
                pseudo=""
            label=legacy_text("viewer_name",limit=200) or legacy_text("name",limit=200) or ("Browser "+pseudo[:8] if pseudo else "Legacy viewer")
            if label=="anonymous":
                label="Legacy viewer"
            page=legacy_text("page","voc",120).split("?",1)[0].split("#",1)[0]
            if "://" in page or "@" in page:
                page="voc"
            db.execute("""INSERT INTO tickets(id,owner_key,legacy_pseudonym,created_at,updated_at,
                subject,message,category,kind,rating,page,viewer_label,label_source,status,priority,legacy)
                VALUES (?,NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                (rid,pseudo,created,updated,subject,message,category,"other",rating,page,label,
                 "legacy_unverified",status,"untriaged"))
            db.execute("""INSERT INTO ticket_history(ticket_id,occurred_at,actor,old_status,new_status,changes_json)
                VALUES (?,?,'legacy import',NULL,?,'{}')""",(rid,created,status))
            imported+=1
        db.execute("INSERT INTO voc_migrations VALUES ('legacy_json_v1',?)",(now_utc(),))
        return imported

    def _owner(self,principal):
        if not principal:
            raise ValueError("Signed browser identity is required.")
        hashed=owner_hash(principal)
        # Exact legacy pseudonym match only, never infer ownership from name/IP.
        return "(owner_key=? OR (owner_key IS NULL AND legacy_pseudonym=?))",(hashed,hashed[:16])

    def submit(self,principal,payload,label="",label_source="browser"):
        values=normalize_submission(payload)
        owner=owner_hash(principal) if principal else ""
        if not owner:
            raise ValueError("Signed browser identity is required.")
        request_id=values.pop("request_id")
        fingerprint=hashlib.sha256(json.dumps(values,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        self.initialize()
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if request_id:
                old=db.execute("SELECT * FROM tickets WHERE owner_key=? AND request_id=?",(owner,request_id)).fetchone()
                if old:
                    if old["request_hash"]!=fingerprint:
                        raise Conflict("This submission identifier was already used for different feedback.")
                    return public_ticket(old),False
            rid=str(uuid.uuid4())
            stamp=now_utc()
            label=str(label or "").strip()[:200] or "Browser "+owner[:8]
            db.execute("""INSERT INTO tickets(id,owner_key,request_id,request_hash,created_at,updated_at,
                subject,message,category,kind,rating,page,viewer_label,label_source,status,priority)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,'open','untriaged')""",
                (rid,owner,request_id,fingerprint,stamp,stamp,values["subject"],values["message"],
                 values["category"],values["kind"],values["rating"],values["page"],label,label_source))
            db.execute("""INSERT INTO ticket_history(ticket_id,occurred_at,actor,old_status,new_status,changes_json)
                VALUES (?,?,'submitter',NULL,'open','{}')""",(rid,stamp))
            return public_ticket(db.execute("SELECT * FROM tickets WHERE id=?",(rid,)).fetchone()),True

    def list(self,principal=None,*,reviewer=False,status="",category="",priority="",kind="",q="",limit=30,offset=0):
        self.initialize()
        clauses=[]
        args=[]
        if not reviewer:
            owner,params=self._owner(principal)
            clauses.append(owner)
            args.extend(params)
        scope=" WHERE "+" AND ".join(clauses) if clauses else ""
        scope_args=list(args)
        for name,value,allowed in (("status",status,STATUSES),("category",category,CATEGORIES),
                                   ("priority",priority,PRIORITIES),("kind",kind,KINDS)):
            if value:
                if name=="priority" and not reviewer:
                    raise ValueError("Invalid filter.")
                clauses.append(name+"=?")
                args.append(option(value,allowed,name))
        if q:
            needle=string(q,200)
            # Literal search, not wildcard injection.
            needle="%"+needle.replace("!","!!").replace("%","!%").replace("_","!_")+"%"
            columns=["id","subject","message"]+(["viewer_label","assignee"] if reviewer else [])
            clauses.append("("+" OR ".join(c+" LIKE ? ESCAPE '!'" for c in columns)+")")
            args.extend([needle]*len(columns))
        where=" WHERE "+" AND ".join(clauses) if clauses else ""
        limit=max(1,min(100,int(limit)))
        offset=max(0,int(offset))
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            # Counters cover the full authorized scope, not just the page.
            statuses={r[0]:r[1] for r in db.execute("SELECT status,COUNT(*) FROM tickets"+scope+" GROUP BY status",scope_args)}
            themes={r[0]:r[1] for r in db.execute("SELECT category,COUNT(*) FROM tickets"+scope+" GROUP BY category",scope_args)}
            total=db.execute("SELECT COUNT(*) FROM tickets"+where,args).fetchone()[0]
            rows=db.execute("SELECT * FROM tickets"+where+" ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?",[*args,limit,offset]).fetchall()
            items=[public_ticket(r,reviewer=reviewer) for r in rows]
            for item in items:
                item["message"]=item["message"][:500]
            result={"status":"success","items":items,
                    "total":total,"count":total,"limit":limit,"offset":offset,"statuses":statuses,
                    "themes":themes,"scope_total":sum(statuses.values())}
            if reviewer:
                average=db.execute("SELECT AVG(rating) FROM tickets"+scope,scope_args).fetchone()[0]
                result["average_rating"]=round(average,2) if average is not None else None
            return result

    def detail(self,rid,principal=None,*,reviewer=False):
        self.initialize()
        clause="id=?"
        args=[rid]
        if not reviewer:
            owner,params=self._owner(principal)
            clause+=" AND "+owner
            args.extend(params)
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            row=db.execute("SELECT * FROM tickets WHERE "+clause,args).fetchone()
            if row is None:
                raise LookupError("Feedback not found.")
            result=public_ticket(row,reviewer=reviewer)
            # Owner sees status history and public replies only, not internal
            # triage changes, reviewer identifiers, or private notes.
            extra="" if reviewer else " AND (old_status IS NULL OR old_status<>new_status OR public_note<>'')"
            history=db.execute("SELECT * FROM ticket_history WHERE ticket_id=?"+extra+" ORDER BY seq DESC LIMIT 100",(rid,)).fetchall()
            result["history"]=[]
            for h in history:
                entry={k:h[k] for k in ("occurred_at","old_status","new_status","public_note")}
                if reviewer:
                    entry.update(actor=h["actor"],changes=json.loads(h["changes_json"]),internal_note=h["internal_note"])
                result["history"].append(entry)
            return result

    def update(self,rid,payload,actor):
        if not isinstance(payload,dict):
            raise ValueError("Expected a review object.")
        values={}
        for field,allowed in (("status",STATUSES),("category",CATEGORIES),("priority",PRIORITIES),("kind",KINDS)):
            if field in payload:
                values[field]=option(payload[field],allowed,field)
        if "assignee" in payload:
            values["assignee"]=string(payload["assignee"],120)
        public_note=string(payload.get("public_note"),2000)
        internal_note=string(payload.get("internal_note"),2000)
        version=payload.get("version")
        if version is not None and (type(version) is not int or version<1):
            raise ValueError("Invalid ticket version.")
        self.initialize()
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM tickets WHERE id=?",(rid,)).fetchone()
            if row is None:
                raise LookupError("Feedback not found.")
            if version is not None and version!=row["version"]:
                raise Conflict("This feedback was updated by another reviewer. Refresh and try again.")
            changed={k:v for k,v in values.items() if row[k]!=v}
            if not changed and not public_note and not internal_note:
                return public_ticket(row,reviewer=True),False,False
            stamp=now_utc()
            assignments=[k+"=?" for k in changed]
            assignments.extend(["updated_at=?","version=version+1"])
            db.execute("UPDATE tickets SET "+",".join(assignments)+" WHERE id=?",[*changed.values(),stamp,rid])
            status=changed.get("status",row["status"])
            db.execute("""INSERT INTO ticket_history(ticket_id,occurred_at,actor,old_status,new_status,
                changes_json,public_note,internal_note) VALUES (?,?,?,?,?,?,?,?)""",
                (rid,stamp,str(actor)[:120],row["status"],status,
                 json.dumps({k:{"from":row[k],"to":v} for k,v in changed.items()},ensure_ascii=False),
                 public_note,internal_note))
            return public_ticket(db.execute("SELECT * FROM tickets WHERE id=?",(rid,)).fetchone(),reviewer=True),True,status!=row["status"]
