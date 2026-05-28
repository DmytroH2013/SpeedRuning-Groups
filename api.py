import requests

BASE_URL = "https://www.speedrun.com/api/v1"

def search_games(query):
    """Search for games by name, returns list of (id, name) tuples."""
    try:
        response = requests.get(f"{BASE_URL}/games", params={
            "name": query,
            "max": 10,
            "embed": "categories"
        }, timeout=10)
        response.raise_for_status()
        data = response.json()["data"]
        games = []
        for game in data:
            game_id = game["id"]
            game_name = game["names"]["international"]
            categories = []
            if "categories" in game and "data" in game["categories"]:
                for cat in game["categories"]["data"]:
                    if cat["type"] == "per-game":  # only full-game categories
                        categories.append({
                            "id": cat["id"],
                            "name": cat["name"]
                        })
            games.append({
                "id": game_id,
                "name": game_name,
                "categories": categories
            })
        return games
    except Exception as e:
        print(f"API error: {e}")
        return []

def get_categories(game_id):
    """Get categories for a specific game."""
    try:
        response = requests.get(f"{BASE_URL}/games/{game_id}/categories", timeout=10)
        response.raise_for_status()
        data = response.json()["data"]
        return [
            {"id": cat["id"], "name": cat["name"]}
            for cat in data if cat["type"] == "per-game"
        ]
    except Exception as e:
        print(f"API error: {e}")
        return []
