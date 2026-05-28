# 🏃 Speedrun Timer — Group Edition

A desktop speedrun timer with real game data from speedrun.com, Firebase cloud sync, and private group leaderboards.

---

## Setup (5 minutes)

### Step 1 — Install Python packages
```bash
pip install requests firebase-admin
```

### Step 2 — Create a Firebase project (free)

1. Go to https://console.firebase.google.com
2. Click **"Add project"** → name it anything → click through
3. On the left sidebar click **"Firestore Database"** → **Create database** → choose **Test mode** → pick any region
4. On the left sidebar click ⚙️ **Project settings**
5. Scroll down to **"Your apps"** → click the **`</>`** (web) icon
6. Register the app (any nickname) → you'll see a config block like:

```js
const firebaseConfig = {
  apiKey: "AIza...",
  authDomain: "myproject.firebaseapp.com",
  projectId: "myproject",
  storageBucket: "myproject.appspot.com",
  messagingSenderId: "123456789",
  appId: "1:123:web:abc"
};
```

7. Copy those values into `firebase_config.py`

### Step 3 — Enable Email/Password Auth

1. Firebase console → **Authentication** → **Get started**
2. Click **Email/Password** → Enable it → Save

### Step 4 — Run!
```bash
python main.py
```

---

## How to use

### Timer
| Key | Action |
|-----|--------|
| `Space` | Start / Stop |
| `F1` | Record split |
| `F2` | Reset |

1. Click **CHANGE GAME** → search your game → pick category
2. Press **Space** to start
3. **F1** for splits during the run
4. **Space** to stop → run is saved automatically

### Groups
1. Log in (top-right)
2. Go to **Groups** tab
3. **Create** a group — you'll get a 6-character code + your password
4. Share the code + password with your friends
5. Friends click **Join** and enter the code + password
6. Click **Activate** on a group to post runs there
7. Switch to **Leaderboard → Group** to see everyone's times

---

## Files
```
speedrun_timer/
├── main.py            # GUI app
├── api.py             # speedrun.com API
├── db.py              # Firebase + local fallback
├── firebase_config.py # ← paste your keys here
├── requirements.txt
├── data/
│   └── runs.json      # local backup of your runs
└── README.md
```

## Notes
- Runs under 1 second are ignored
- Works offline too — saves locally to `data/runs.json`
- Group leaderboards show top 15 runs per game/category
- Your password is hashed before being stored
