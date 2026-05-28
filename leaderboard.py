import json
import os
from datetime import datetime

DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "runs.json")

def _load():
    if not os.path.exists(DATA_FILE):
        return {}
    with open(DATA_FILE, "r") as f:
        return json.load(f)

def _save(data):
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)

def save_run(game_name, category_name, total_ms, splits):
    """Save a completed run."""
    data = _load()
    key = f"{game_name}||{category_name}"
    if key not in data:
        data[key] = {"game": game_name, "category": category_name, "runs": []}
    run = {
        "time_ms": total_ms,
        "splits": splits,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    data[key]["runs"].append(run)
    # Sort runs by time (fastest first)
    data[key]["runs"].sort(key=lambda r: r["time_ms"])
    _save(data)

def get_leaderboard(game_name, category_name):
    """Get sorted leaderboard for a game/category."""
    data = _load()
    key = f"{game_name}||{category_name}"
    if key not in data:
        return []
    return data[key]["runs"]

def get_pb(game_name, category_name):
    """Get personal best time in ms, or None."""
    runs = get_leaderboard(game_name, category_name)
    if runs:
        return runs[0]["time_ms"]
    return None

def format_time(ms):
    """Format milliseconds into HH:MM:SS.mm"""
    if ms is None:
        return "--:--.---"
    total_seconds = ms // 1000
    millis = ms % 1000
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours > 0:
        return f"{hours}:{minutes:02}:{seconds:02}.{millis:03}"
    return f"{minutes:02}:{seconds:02}.{millis:03}"
