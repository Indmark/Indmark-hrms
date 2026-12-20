"""
Saving and loading the in-memory store.

- data/hrms_store.json is always written (same format as the original Node server).
- When MONGODB_URI is set, MongoDB is the source of truth: the first run copies the current
  data in, later runs load from it. Only documents that changed are written.
- A save is scheduled shortly after every write request, plus every 15 seconds as a safety net.
"""
import asyncio
import json
import random
import string
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import settings
from app.db.store import COLLECTIONS, Collection, store

try:  # optional dependency, only needed with MONGODB_URI
    from pymongo import DeleteOne, MongoClient, ReplaceOne
except ImportError:  # pragma: no cover
    MongoClient = None  # type: ignore


class _State:
    def __init__(self) -> None:
        self.snapshot: Dict[str, str] = {}  # key -> JSON of what was last saved
        self.seq: Dict[str, int] = {}  # lists: key -> position used to restore order


_states: Dict[str, _State] = {c.name: _State() for c in COLLECTIONS}
_list_keys: Dict[int, str] = {}  # id(list item) -> stable key
_seq_counter = 0
_client: Optional[Any] = None
_db: Optional[Any] = None
_lock = asyncio.Lock()
_pending: Optional[asyncio.TimerHandle] = None


def _to_body(key: str, value: dict) -> dict:
    body = {k: v for k, v in value.items() if k != "_id"}
    if "_id" not in value:
        body["__noId"] = True
    elif value["_id"] != key:
        body["__origId"] = value["_id"]
    return {"_id": key, **body}


def _from_body(doc: dict) -> Tuple[str, dict, Optional[int]]:
    doc = dict(doc)
    key = str(doc.pop("_id"))
    orig = doc.pop("__origId", None)
    no_id = doc.pop("__noId", False)
    seq = doc.pop("__seq", None)
    value = doc if no_id else {"_id": orig if orig is not None else key, **doc}
    return key, value, seq


def _random_suffix(n: int) -> str:
    return "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(n))


def _entries(c: Collection) -> List[Tuple[str, dict]]:
    container = store.container(c.name)
    if c.kind == "map":
        return [(str(k), v) for k, v in container.items()]
    used, out = set(), []
    for item in container:
        key = str(item["_id"]) if item.get("_id") else _list_keys.get(id(item))
        if not key or key in used:
            key = str(item.get("_id") or f"auto_{_random_suffix(10)}")
            if key in used:
                key = f"{key}~{_random_suffix(6)}"
            _list_keys[id(item)] = key
        used.add(key)
        out.append((key, item))
    return out


def _dumps(body: dict) -> str:
    return json.dumps(body, ensure_ascii=False, sort_keys=False, default=str)


def _collect_changes() -> Tuple[Dict[str, list], Dict[str, list]]:
    """Runs on the event loop (no other request can change the store meanwhile)."""
    global _seq_counter
    mongo_ops: Dict[str, list] = {}
    file_data: Dict[str, list] = {}
    for c in COLLECTIONS:
        if not c.persisted:
            continue
        st = _states[c.name]
        entries = _entries(c)
        next_snapshot: Dict[str, str] = {}
        changed: List[Tuple[str, dict]] = []
        new_keys: List[str] = []
        for key, value in entries:
            body = _to_body(key, value)
            text = _dumps(body)
            next_snapshot[key] = text
            if c.kind == "list" and key not in st.seq:
                new_keys.append(key)
            if st.snapshot.get(key) != text:
                changed.append((key, body))
        if c.kind == "list" and new_keys:
            for key in (list(reversed(new_keys)) if c.newest_first else new_keys):
                _seq_counter += 1
                st.seq[key] = _seq_counter

        ops = []
        for key, body in changed:
            replacement = {**body, "__seq": st.seq.get(key)} if c.kind == "list" else body
            ops.append(("replace", key, replacement))
        for key in st.snapshot:
            if key not in next_snapshot:
                ops.append(("delete", key, None))
                st.seq.pop(key, None)
        if ops:
            mongo_ops[c.name] = ops
        st.snapshot = next_snapshot
        file_data[c.name] = [
            {"key": key, "value": value, **({"seq": st.seq[key]} if key in st.seq else {})} for key, value in entries
        ]
    return mongo_ops, file_data


def _write(mongo_ops: Dict[str, list], file_data: Dict[str, list]) -> None:
    """Runs in a worker thread."""
    if _db is not None:
        for name, ops in mongo_ops.items():
            requests = [
                ReplaceOne({"_id": key}, body, upsert=True) if kind == "replace" else DeleteOne({"_id": key})
                for kind, key, body in ops
            ]
            _db[name].bulk_write(requests, ordered=False)
    try:
        settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = settings.data_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(file_data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        tmp.replace(settings.data_file)
    except OSError as exc:
        print(f"[fileStore] failed to save data: {exc}")


async def sync_now() -> None:
    async with _lock:
        mongo_ops, file_data = _collect_changes()
        try:
            await asyncio.to_thread(_write, mongo_ops, file_data)
        except Exception as exc:  # keep serving even if a save fails
            print(f"[mongo] sync failed: {exc!r}")


def schedule_sync(delay: float = 0.25) -> None:
    global _pending
    if _pending is not None:
        return
    loop = asyncio.get_running_loop()

    def fire() -> None:
        global _pending
        _pending = None
        loop.create_task(sync_now())

    _pending = loop.call_later(delay, fire)


def _apply_loaded(c: Collection, loaded: List[Tuple[str, dict, Optional[int]]]) -> None:
    global _seq_counter
    st = _states[c.name]
    st.snapshot, st.seq = {}, {}
    for _, _, seq in loaded:
        if isinstance(seq, int) and seq > _seq_counter:
            _seq_counter = seq
    if c.kind == "map":
        container = {}
        for key, value, _ in loaded:
            container[key] = value
            st.snapshot[key] = _dumps(_to_body(key, value))
        setattr(store, c.name, container)
    else:
        loaded = sorted(loaded, key=lambda x: (x[2] or 0), reverse=c.newest_first)
        items = []
        for key, value, seq in loaded:
            items.append(value)
            _list_keys[id(value)] = key
            st.snapshot[key] = _dumps(_to_body(key, value))
            if isinstance(seq, int):
                st.seq[key] = seq
        setattr(store, c.name, items)


def load_from_file() -> bool:
    path = settings.data_file
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"[fileStore] failed to load data: {exc}")
        return False
    for c in COLLECTIONS:
        items = data.get(c.name)
        if isinstance(items, list):
            _apply_loaded(c, [(str(i["key"]), i["value"], i.get("seq")) for i in items])
    print("[fileStore] Loaded data from local JSON file.")
    return True


def _load_from_mongo() -> None:
    for c in COLLECTIONS:
        docs = list(_db[c.name].find({}))
        if docs or c.name in _db.list_collection_names():
            _apply_loaded(c, [_from_body(d) for d in docs])


def connect(apply_migrations) -> None:
    """Loads saved data (file, then MongoDB if configured). Blocking; call at start-up."""
    global _client, _db
    store.load_seed()
    load_from_file()
    apply_migrations()

    if not settings.MONGODB_URI:
        print("[mongo] MONGODB_URI not set. Operating with local file persistence.")
        return
    if MongoClient is None:
        print("[mongo] pymongo is not installed. Operating with local file persistence.")
        return
    try:
        _client = MongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=5000)
        _client.admin.command("ping")
        _db = _client[settings.MONGODB_DB_NAME]
        if _db["_meta"].find_one({"_id": "seeded"}) is None:
            for st in _states.values():
                st.snapshot = {}  # force a full copy into MongoDB
            from app.core.utils import now_iso

            _db["_meta"].update_one({"_id": "seeded"}, {"$set": {"at": now_iso()}}, upsert=True)
            print(f'[mongo] First run - data will be saved to MongoDB ("{settings.MONGODB_DB_NAME}").')
        else:
            _load_from_mongo()
            apply_migrations()
            print(f'[mongo] Loaded existing data from MongoDB ("{settings.MONGODB_DB_NAME}").')
        try:
            _db["users"].create_index("email", unique=True, partialFilterExpression={"email": {"$type": "string"}})
            _db["employees"].create_index("workEmail")
            _db["documents"].create_index("employeeId")
            _db["notifications"].create_index("recipientUserId")
        except Exception as exc:
            print(f"[mongo] index creation skipped: {exc}")
    except Exception as exc:
        print(f"[mongo] WARNING: Could not connect to MongoDB. Operating with local file persistence: {exc}")
        _client, _db = None, None


async def close() -> None:
    global _client, _db, _pending
    if _pending is not None:
        _pending.cancel()
        _pending = None
    await sync_now()
    if _client is not None:
        _client.close()
    _client, _db = None, None
