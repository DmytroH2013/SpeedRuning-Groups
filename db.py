"""
Firebase Firestore database layer.
Falls back to local JSON if Firebase isn't configured yet.
"""
import json, os, hashlib, random, string, time
from datetime import datetime

LOCAL_FILE = os.path.join(os.path.dirname(__file__), "data", "runs.json")
_db = None          # Firestore client
_configured = False

# ── Init ──────────────────────────────────────────────────────────────────────

def init():
    global _db, _configured
    try:
        from firebase_config import FIREBASE_CONFIG
        if FIREBASE_CONFIG["apiKey"] == "YOUR_API_KEY":
            return False   # not configured yet
        import firebase_admin
        from firebase_admin import credentials, firestore as fs
        if not firebase_admin._apps:
            # Use a minimal credential for Firestore REST API via requests
            pass
        # We'll use the REST API directly (no service account needed)
        _configured = True
        return True
    except Exception as e:
        print(f"Firebase init skipped: {e}")
        return False

def is_configured():
    return _configured

# ── Firestore REST helpers ─────────────────────────────────────────────────────

def _api_key():
    from firebase_config import FIREBASE_CONFIG
    return FIREBASE_CONFIG["apiKey"]

def _project_id():
    from firebase_config import FIREBASE_CONFIG
    return FIREBASE_CONFIG["projectId"]

def _base():
    return f"https://firestore.googleapis.com/v1/projects/{_project_id()}/databases/(default)/documents"

def _req(method, path, body=None, token=None):
    import requests as req
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = _base() + path
    params = {"key": _api_key()}
    if method == "GET":
        r = req.get(url, headers=headers, params=params, timeout=10)
    elif method == "POST":
        r = req.post(url, headers=headers, params=params, json=body, timeout=10)
    elif method == "PATCH":
        r = req.patch(url, headers=headers, params=params, json=body, timeout=10)
    elif method == "DELETE":
        r = req.delete(url, headers=headers, params=params, timeout=10)
    r.raise_for_status()
    return r.json() if r.text else {}

def _fs_str(v):  return {"stringValue": str(v)}
def _fs_int(v):  return {"integerValue": str(int(v))}
def _fs_bool(v): return {"booleanValue": bool(v)}

def _val(field):
    if "stringValue"  in field: return field["stringValue"]
    if "integerValue" in field: return int(field["integerValue"])
    if "booleanValue" in field: return field["booleanValue"]
    if "arrayValue"   in field:
        return [_val(v) for v in field["arrayValue"].get("values", [])]
    return None

def _doc_to_dict(doc):
    return {k: _val(v) for k, v in doc.get("fields", {}).items()}

# ── Auth (email/password via Firebase REST Auth) ───────────────────────────────

AUTH_BASE = "https://identitytoolkit.googleapis.com/v1/accounts"

def sign_up(email, password, username):
    import requests as req
    r = req.post(f"{AUTH_BASE}:signUp", params={"key": _api_key()},
                 json={"email": email, "password": password, "returnSecureToken": True},
                 timeout=10)
    data = r.json()
    if "error" in data:
        raise Exception(data["error"]["message"])
    token  = data["idToken"]
    uid    = data["localId"]
    # Save username to Firestore
    _req("PATCH", f"/users/{uid}", body={"fields": {
        "username": _fs_str(username),
        "email":    _fs_str(email),
        "uid":      _fs_str(uid),
    }}, token=token)
    return {"uid": uid, "token": token, "username": username, "email": email}

def sign_in(email, password):
    import requests as req
    r = req.post(f"{AUTH_BASE}:signInWithPassword", params={"key": _api_key()},
                 json={"email": email, "password": password, "returnSecureToken": True},
                 timeout=10)
    data = r.json()
    if "error" in data:
        raise Exception(data["error"]["message"])
    token = data["idToken"]
    uid   = data["localId"]
    # Fetch username
    try:
        doc  = _req("GET", f"/users/{uid}", token=token)
        info = _doc_to_dict(doc)
        username = info.get("username", email.split("@")[0])
    except:
        username = email.split("@")[0]
    return {"uid": uid, "token": token, "username": username, "email": email}

# ── Groups ────────────────────────────────────────────────────────────────────

def _make_code():
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=6))

def _hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def create_group(name, password, user):
    code = _make_code()
    _req("PATCH", f"/groups/{code}", body={"fields": {
        "name":        _fs_str(name),
        "code":        _fs_str(code),
        "password":    _fs_str(_hash_pw(password)),
        "created_by":  _fs_str(user["uid"]),
        "created_at":  _fs_str(datetime.now().isoformat()),
    }}, token=user["token"])
    # Add creator as member
    join_group(code, password, user, _skip_check=True)
    return code

def join_group(code, password, user, _skip_check=False):
    code = code.upper().strip()
    # Fetch group
    try:
        doc   = _req("GET", f"/groups/{code}", token=user["token"])
        group = _doc_to_dict(doc)
    except:
        raise Exception("Group not found. Check the code and try again.")
    if not _skip_check:
        if group.get("password") != _hash_pw(password):
            raise Exception("Wrong password.")
    # Add member
    _req("PATCH", f"/groups/{code}/members/{user['uid']}", body={"fields": {
        "uid":      _fs_str(user["uid"]),
        "username": _fs_str(user["username"]),
        "joined":   _fs_str(datetime.now().isoformat()),
    }}, token=user["token"])
    return group

def get_my_groups(user):
    import requests as req
    # Query member subcollections — simplest: list groups where user is a member
    # We store a reverse index under users/{uid}/groups/{code}
    try:
        r = _req("GET", f"/users/{user['uid']}/groups", token=user["token"])
        docs = r.get("documents", [])
        groups = []
        for doc in docs:
            d = _doc_to_dict(doc)
            groups.append(d)
        return groups
    except:
        return []

def save_member_group_ref(code, group_name, user):
    _req("PATCH", f"/users/{user['uid']}/groups/{code}", body={"fields": {
        "code": _fs_str(code),
        "name": _fs_str(group_name),
    }}, token=user["token"])

# ── Runs ──────────────────────────────────────────────────────────────────────

def save_run(game, category, total_ms, splits, user, group_code=None):
    now = datetime.now().isoformat()
    fields = {
        "game":       _fs_str(game),
        "category":   _fs_str(category),
        "time_ms":    _fs_int(total_ms),
        "date":       _fs_str(datetime.now().strftime("%Y-%m-%d %H:%M")),
        "username":   _fs_str(user["username"]),
        "uid":        _fs_str(user["uid"]),
    }
    # Personal run
    run_id = f"{int(time.time()*1000)}"
    _req("PATCH", f"/users/{user['uid']}/runs/{run_id}",
         body={"fields": fields}, token=user["token"])
    # Group run
    if group_code:
        _req("PATCH", f"/groups/{group_code}/runs/{run_id}",
             body={"fields": fields}, token=user["token"])
    # Also save locally
    _local_save(game, category, total_ms, user["username"])

def get_personal_runs(game, category, user):
    try:
        r = _req("GET", f"/users/{user['uid']}/runs", token=user["token"])
        docs = r.get("documents", [])
        runs = []
        for doc in docs:
            d = _doc_to_dict(doc)
            if d.get("game") == game and d.get("category") == category:
                runs.append(d)
        runs.sort(key=lambda x: x["time_ms"])
        return runs
    except:
        return _local_get(game, category)

def get_group_runs(game, category, group_code, user):
    try:
        r = _req("GET", f"/groups/{group_code}/runs", token=user["token"])
        docs = r.get("documents", [])
        runs = []
        for doc in docs:
            d = _doc_to_dict(doc)
            if d.get("game") == game and d.get("category") == category:
                runs.append(d)
        runs.sort(key=lambda x: x["time_ms"])
        return runs
    except:
        return []

# ── Local fallback ────────────────────────────────────────────────────────────

def _local_load():
    if not os.path.exists(LOCAL_FILE):
        return {}
    with open(LOCAL_FILE) as f:
        return json.load(f)

def _local_save_all(data):
    os.makedirs(os.path.dirname(LOCAL_FILE), exist_ok=True)
    with open(LOCAL_FILE, "w") as f:
        json.dump(data, f, indent=2)

def _local_save(game, category, total_ms, username="me"):
    data = _local_load()
    key  = f"{game}||{category}"
    if key not in data:
        data[key] = {"game": game, "category": category, "runs": []}
    data[key]["runs"].append({
        "time_ms":  total_ms,
        "username": username,
        "date":     datetime.now().strftime("%Y-%m-%d %H:%M")
    })
    data[key]["runs"].sort(key=lambda r: r["time_ms"])
    _local_save_all(data)

def _local_get(game, category):
    data = _local_load()
    key  = f"{game}||{category}"
    return data.get(key, {}).get("runs", [])

def format_time(ms):
    if ms is None: return "--:--.---"
    total_seconds = ms // 1000
    millis = ms % 1000
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours > 0:
        return f"{hours}:{minutes:02}:{seconds:02}.{millis:03}"
    return f"{minutes:02}:{seconds:02}.{millis:03}"
