import os
import sqlite3
from datetime import datetime, timezone
from functools import wraps

from flask import (
    Flask, g, redirect, render_template, request, session, url_for, flash
)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

DATABASE = os.environ.get("DATABASE", os.path.join(os.path.dirname(__file__), "cws.db"))
ADMIN_EMAILS = {
    e.strip().lower()
    for e in os.environ.get("ADMIN_EMAILS", "coltonsak@gmail.com").split(",")
    if e.strip()
}

# Brackets lock at first pitch: Friday, June 12, 2026, 2:00 PM ET (18:00 UTC)
LOCK_TIME = datetime(2026, 6, 12, 18, 0, 0, tzinfo=timezone.utc)

# 2026 Men's College World Series field (set after Super Regionals, June 2026)
TEAMS = {
    "west-virginia": {"name": "West Virginia", "seed": 16, "record": "45-15", "bracket": 1},
    "troy":           {"name": "Troy",          "seed": None, "record": "38-30", "bracket": 1},
    "north-carolina": {"name": "North Carolina", "seed": 5,   "record": "50-12-1", "bracket": 1},
    "ole-miss":       {"name": "Ole Miss",       "seed": None, "record": "41-21", "bracket": 1},
    "oklahoma":       {"name": "Oklahoma",       "seed": None, "record": "38-22", "bracket": 2},
    "alabama":        {"name": "Alabama",        "seed": 7,   "record": "42-19", "bracket": 2},
    "georgia":        {"name": "Georgia",        "seed": 3,   "record": "51-12", "bracket": 2},
    "texas":          {"name": "Texas",          "seed": 6,   "record": "45-13", "bracket": 2},
}

GAMES = {
    "g1": {"label": "Game 1 — Fri June 12, 2:00 PM ET", "teams": ["west-virginia", "troy"], "bracket": 1},
    "g2": {"label": "Game 2 — Fri June 12, 7:00 PM ET", "teams": ["north-carolina", "ole-miss"], "bracket": 1},
    "g3": {"label": "Game 3 — Sat June 13, 3:00 PM ET", "teams": ["oklahoma", "alabama"], "bracket": 2},
    "g4": {"label": "Game 4 — Sat June 13, 8:00 PM ET", "teams": ["georgia", "texas"], "bracket": 2},
}

BRACKET1 = [k for k, t in TEAMS.items() if t["bracket"] == 1]
BRACKET2 = [k for k, t in TEAMS.items() if t["bracket"] == 2]

# pick key -> (points, validator description)
POINTS = {
    "g1": 1, "g2": 1, "g3": 1, "g4": 1,
    "b1_winner": 3, "b2_winner": 3,
    "champion": 5,
}
MAX_POINTS = sum(POINTS.values())
PICK_KEYS = list(POINTS.keys())


# ---------------------------------------------------------------- database

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS picks (
            user_id INTEGER PRIMARY KEY REFERENCES users(id),
            g1 TEXT, g2 TEXT, g3 TEXT, g4 TEXT,
            b1_winner TEXT, b2_winner TEXT, champion TEXT,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS results (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )
    db.commit()
    db.close()


# ---------------------------------------------------------------- helpers

def now_utc():
    return datetime.now(timezone.utc)


def picks_locked():
    return now_utc() >= LOCK_TIME


def current_user():
    uid = session.get("user_id")
    if uid is None:
        return None
    return get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()


def is_admin(user):
    return user is not None and user["email"].lower() in ADMIN_EMAILS


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("user_id") is None:
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def get_results():
    rows = get_db().execute("SELECT key, value FROM results").fetchall()
    return {r["key"]: r["value"] for r in rows}


def score_picks(picks, results):
    """Return (points, correct, decided) for a picks row against actual results."""
    points = correct = decided = 0
    for key in PICK_KEYS:
        actual = results.get(key)
        if not actual:
            continue
        decided += 1
        if picks and picks[key] == actual:
            points += POINTS[key]
            correct += 1
    return points, correct, decided


def leaderboard_rows():
    db = get_db()
    results = get_results()
    rows = db.execute(
        """SELECT u.id, u.name, u.email, p.g1, p.g2, p.g3, p.g4,
                  p.b1_winner, p.b2_winner, p.champion
           FROM users u LEFT JOIN picks p ON p.user_id = u.id"""
    ).fetchall()
    decided_points = sum(POINTS[k] for k in PICK_KEYS if results.get(k))
    board = []
    for r in rows:
        has_picks = r["g1"] is not None
        points, correct, decided = score_picks(r if has_picks else None, results)
        accuracy = (correct / decided * 100) if decided else None
        board.append({
            "name": r["name"],
            "has_picks": has_picks,
            "points": points,
            "correct": correct,
            "decided": decided,
            "accuracy": accuracy,
        })
    board.sort(key=lambda b: (-b["points"], -(b["accuracy"] or 0), b["name"].lower()))
    rank = 0
    prev = None
    for i, b in enumerate(board, start=1):
        key = (b["points"], b["accuracy"])
        if key != prev:
            rank = i
            prev = key
        b["rank"] = rank
    return board, decided_points


# ---------------------------------------------------------------- routes

@app.context_processor
def inject_globals():
    return {
        "TEAMS": TEAMS,
        "GAMES": GAMES,
        "BRACKET1": BRACKET1,
        "BRACKET2": BRACKET2,
        "POINTS": POINTS,
        "MAX_POINTS": MAX_POINTS,
        "user": current_user(),
        "locked": picks_locked(),
        "lock_time": LOCK_TIME,
        "is_admin_user": is_admin(current_user()),
    }


@app.route("/")
def index():
    results = get_results()
    board, _ = leaderboard_rows()
    return render_template("index.html", results=results, top=board[:5])


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("Name, email, and a password of at least 6 characters are required.")
            return render_template("register.html")
        db = get_db()
        try:
            cur = db.execute(
                "INSERT INTO users (email, name, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (email, name, generate_password_hash(password), now_utc().isoformat()),
            )
            db.commit()
        except sqlite3.IntegrityError:
            flash("An account with that email already exists.")
            return render_template("register.html")
        session["user_id"] = cur.lastrowid
        return redirect(url_for("bracket"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        row = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if row is None or not check_password_hash(row["password_hash"], password):
            flash("Invalid email or password.")
            return render_template("login.html")
        session["user_id"] = row["id"]
        return redirect(request.args.get("next") or url_for("bracket"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/bracket", methods=["GET", "POST"])
@login_required
def bracket():
    db = get_db()
    uid = session["user_id"]
    if request.method == "POST":
        if picks_locked():
            flash("Brackets are locked — first pitch has been thrown!")
            return redirect(url_for("bracket"))
        picks = {k: request.form.get(k, "") for k in PICK_KEYS}
        errors = []
        for gk, game in GAMES.items():
            if picks[gk] not in game["teams"]:
                errors.append(f"Pick a winner for {game['label'].split(' — ')[0]}.")
        if picks["b1_winner"] not in BRACKET1:
            errors.append("Pick a Bracket 1 winner.")
        if picks["b2_winner"] not in BRACKET2:
            errors.append("Pick a Bracket 2 winner.")
        if picks["champion"] not in (picks["b1_winner"], picks["b2_winner"]):
            errors.append("Your champion must be one of your two bracket winners.")
        if errors:
            for e in errors:
                flash(e)
            return render_template("bracket.html", picks=picks, results=get_results())
        db.execute(
            """INSERT INTO picks (user_id, g1, g2, g3, g4, b1_winner, b2_winner, champion, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                 g1=excluded.g1, g2=excluded.g2, g3=excluded.g3, g4=excluded.g4,
                 b1_winner=excluded.b1_winner, b2_winner=excluded.b2_winner,
                 champion=excluded.champion, updated_at=excluded.updated_at""",
            (uid, *(picks[k] for k in PICK_KEYS), now_utc().isoformat()),
        )
        db.commit()
        flash("Bracket saved! You can edit it until first pitch.")
        return redirect(url_for("bracket"))

    row = db.execute("SELECT * FROM picks WHERE user_id = ?", (uid,)).fetchone()
    picks = {k: row[k] for k in PICK_KEYS} if row else {k: "" for k in PICK_KEYS}
    return render_template("bracket.html", picks=picks, results=get_results())


@app.route("/leaderboard")
def leaderboard():
    board, decided_points = leaderboard_rows()
    return render_template("leaderboard.html", board=board, decided_points=decided_points)


@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    if not is_admin(current_user()):
        flash("Admin access only.")
        return redirect(url_for("index"))
    db = get_db()
    if request.method == "POST":
        for key in PICK_KEYS:
            value = request.form.get(key, "")
            if value:
                valid = (
                    value in GAMES[key]["teams"] if key in GAMES
                    else value in BRACKET1 if key == "b1_winner"
                    else value in BRACKET2 if key == "b2_winner"
                    else value in TEAMS
                )
                if valid:
                    db.execute(
                        "INSERT INTO results (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, value),
                    )
            else:
                db.execute("DELETE FROM results WHERE key = ?", (key,))
        db.commit()
        flash("Results updated. Leaderboard rescored.")
        return redirect(url_for("admin"))
    return render_template("admin.html", results=get_results())


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
