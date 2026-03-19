import json
import os
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask,
    flash,
    get_flashed_messages,
    redirect,
    render_template_string,
    request,
    session,
    url_for,
)
from flask_sqlalchemy import SQLAlchemy
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash
from zoneinfo import ZoneInfo


DEFAULT_TEMPLATES = {
    "Chest & Triceps": [
        "Barbell Bench Press",
        "Incline Dumbbell Press",
        "Chest Fly",
        "Cable Pushdown",
        "Overhead Tricep Extension",
    ],
    "Back & Biceps": [
        "Lat Pulldown",
        "Barbell Row",
        "Seated Cable Row",
        "Barbell Curl",
        "Hammer Curl",
    ],
    "Legs": [
        "Barbell Squat",
        "Romanian Deadlift",
        "Leg Press",
        "Leg Curl",
        "Calf Raise",
    ],
    "Shoulders": [
        "Overhead Press",
        "Lateral Raise",
        "Rear Delt Fly",
        "Upright Row",
    ],
    "Push": [
        "Bench Press",
        "Incline Press",
        "Shoulder Press",
        "Lateral Raise",
        "Tricep Pushdown",
    ],
    "Pull": [
        "Pull-Up",
        "Barbell Row",
        "Lat Pulldown",
        "Face Pull",
        "Dumbbell Curl",
    ],
    "Full Body": [
        "Squat",
        "Bench Press",
        "Row",
        "Overhead Press",
        "Romanian Deadlift",
    ],
}

ALLOWED_USERS = {
    "Josh.S": {"password": "josh2005", "display_name": "Josh"},
    "Harry.M": {"password": "harry2009", "display_name": "Harry"},
}

UK_TZ = ZoneInfo("Europe/London")


def now_uk():
    return datetime.now(UK_TZ)


def today_uk():
    return now_uk().date()


def normalize_database_url(raw_url):
    if raw_url and raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql://", 1)
    return raw_url


app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-change-me")
app.config["SQLALCHEMY_DATABASE_URI"] = normalize_database_url(
    os.getenv("DATABASE_URL", "sqlite:///gym_tracker_web.db")
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)

db = SQLAlchemy(app)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    display_name = db.Column(db.String(80), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    workout_sessions = db.relationship(
        "WorkoutSession",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="desc(WorkoutSession.workout_date), desc(WorkoutSession.updated_at)",
    )


class WorkoutTemplate(db.Model):
    __tablename__ = "workout_templates"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    exercises = db.relationship(
        "TemplateExercise",
        back_populates="template",
        cascade="all, delete-orphan",
        order_by="TemplateExercise.position",
    )


class TemplateExercise(db.Model):
    __tablename__ = "template_exercises"

    id = db.Column(db.Integer, primary_key=True)
    template_id = db.Column(db.Integer, db.ForeignKey("workout_templates.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    position = db.Column(db.Integer, nullable=False, default=0)

    template = db.relationship("WorkoutTemplate", back_populates="exercises")


class WorkoutSession(db.Model):
    __tablename__ = "workout_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    workout_date = db.Column(db.Date, nullable=False)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    user = db.relationship("User", back_populates="workout_sessions")
    exercises = db.relationship(
        "Exercise",
        back_populates="workout_session",
        cascade="all, delete-orphan",
        order_by="Exercise.position",
    )


class Exercise(db.Model):
    __tablename__ = "exercises"

    id = db.Column(db.Integer, primary_key=True)
    workout_session_id = db.Column(
        db.Integer, db.ForeignKey("workout_sessions.id"), nullable=False
    )
    name = db.Column(db.String(120), nullable=False)
    position = db.Column(db.Integer, nullable=False, default=0)

    workout_session = db.relationship("WorkoutSession", back_populates="exercises")
    sets = db.relationship(
        "WorkoutSet",
        back_populates="exercise",
        cascade="all, delete-orphan",
        order_by="WorkoutSet.set_number",
    )


class WorkoutSet(db.Model):
    __tablename__ = "workout_sets"

    id = db.Column(db.Integer, primary_key=True)
    exercise_id = db.Column(db.Integer, db.ForeignKey("exercises.id"), nullable=False)
    set_number = db.Column(db.Integer, nullable=False)
    weight = db.Column(db.Float, nullable=False, default=0)
    reps = db.Column(db.Integer, nullable=False, default=0)

    exercise = db.relationship("Exercise", back_populates="sets")


class AppSetting(db.Model):
    __tablename__ = "app_settings"

    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, nullable=True)


def get_setting(key, default=None):
    setting = db.session.get(AppSetting, key)
    return setting.value if setting else default


def set_setting(key, value):
    setting = db.session.get(AppSetting, key)
    if setting:
        setting.value = value
    else:
        db.session.add(AppSetting(key=key, value=value))
    db.session.commit()


def seed_users():
    for username, details in ALLOWED_USERS.items():
        user = User.query.filter_by(username=username).first()
        if not user:
            user = User(
                username=username,
                display_name=details["display_name"],
                password_hash=generate_password_hash(details["password"]),
            )
            db.session.add(user)
        else:
            user.display_name = details["display_name"]
            if not check_password_hash(user.password_hash, details["password"]):
                user.password_hash = generate_password_hash(details["password"])
    db.session.commit()


def seed_templates():
    for title, exercise_names in DEFAULT_TEMPLATES.items():
        template = WorkoutTemplate.query.filter_by(title=title).first()
        if not template:
            template = WorkoutTemplate(title=title)
            db.session.add(template)
            db.session.flush()
        if not template.exercises:
            for index, exercise_name in enumerate(exercise_names):
                db.session.add(
                    TemplateExercise(
                        template=template,
                        name=exercise_name,
                        position=index,
                    )
                )
    db.session.commit()


with app.app_context():
    db.create_all()
    seed_users()
    seed_templates()
    if get_setting("test_mode", None) is None:
        set_setting("test_mode", "0")


def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, user_id)


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped


def format_date(value):
    return value.strftime("%d %b %Y")


def format_date_input(value):
    return value.strftime("%Y-%m-%d")


def format_weight(value):
    rounded = round(float(value), 1)
    if rounded.is_integer():
        return str(int(rounded))
    return f"{rounded:.1f}"


def parse_date(value):
    return datetime.strptime(value, "%Y-%m-%d").date()


def get_test_mode():
    return get_setting("test_mode", "0") == "1"


def get_template_map():
    templates = WorkoutTemplate.query.order_by(WorkoutTemplate.title.asc()).all()
    return {
        template.title: [exercise.name for exercise in template.exercises]
        for template in templates
    }


def get_template_objects():
    return WorkoutTemplate.query.order_by(WorkoutTemplate.title.asc()).all()


def serialize_workout_session(workout_session):
    return {
        "id": str(workout_session.id),
        "title": workout_session.title,
        "date": workout_session.workout_date.isoformat(),
        "saved_at": workout_session.updated_at.isoformat(timespec="seconds"),
        "notes": workout_session.notes or "",
        "is_demo": False,
        "exercises": [
            {
                "name": exercise.name,
                "sets": [
                    {
                        "weight": format_weight(workout_set.weight),
                        "reps": str(workout_set.reps),
                    }
                    for workout_set in exercise.sets
                ],
            }
            for exercise in workout_session.exercises
        ],
    }


def generate_demo_sessions(user_name):
    templates = get_template_map()
    strength_multiplier = 1.0 if user_name == "Josh" else 0.82
    user_trend_bias = 1.0 if user_name == "Josh" else 0.9
    user_wave_shift = 0 if user_name == "Josh" else 1
    user_set_spread = 2.5 if user_name == "Josh" else 3.0
    sessions = []

    for day_index, day_title in enumerate(DEFAULT_TEMPLATES.keys()):
        exercises = templates.get(day_title, DEFAULT_TEMPLATES[day_title])
        for session_index in range(10):
            date_value = today_uk() - timedelta(days=((9 - session_index) * 7 + day_index))
            exercise_entries = []
            for exercise_index, exercise_name in enumerate(exercises):
                name_seed = sum(ord(character) for character in exercise_name)
                base_weight = 18 + (name_seed % 42) + day_index * 2 + exercise_index
                trend_step = 1.4 + ((name_seed + exercise_index) % 5) * 0.35
                trend = session_index * trend_step * user_trend_bias
                fluctuation = (
                    ((session_index + exercise_index + day_index + user_wave_shift) % 3) - 1
                ) * 2.5
                user_variance = (
                    (((session_index * 2) + exercise_index + day_index + user_wave_shift) % 4) - 1.5
                ) * 1.1
                center_weight = max(5.0, (base_weight + trend + fluctuation) * strength_multiplier)
                center_weight = max(5.0, round(center_weight + user_variance, 1))
                set_weights = [
                    max(5.0, round(center_weight - user_set_spread, 1)),
                    max(5.0, round(center_weight, 1)),
                    max(5.0, round(center_weight + user_set_spread, 1)),
                ]
                exercise_entries.append(
                    {
                        "name": exercise_name,
                        "sets": [{"weight": str(weight), "reps": "10"} for weight in set_weights],
                    }
                )

            sessions.append(
                {
                    "id": f"demo-{user_name.lower()}-{day_index}-{session_index}",
                    "title": day_title,
                    "date": date_value.isoformat(),
                    "saved_at": datetime.combine(date_value, datetime.min.time())
                    .replace(hour=12)
                    .isoformat(timespec="seconds"),
                    "notes": "Demo test data",
                    "is_demo": True,
                    "exercises": exercise_entries,
                }
            )

    return sorted(sessions, key=lambda item: (item["date"], item["saved_at"]), reverse=True)


def get_all_user_sessions(user):
    real_sessions = [serialize_workout_session(item) for item in user.workout_sessions]
    if get_test_mode():
        real_sessions.extend(generate_demo_sessions(user.display_name))
    return sorted(real_sessions, key=lambda item: (item["date"], item["saved_at"]), reverse=True)


def get_session_for_user(user, session_id):
    if str(session_id).startswith("demo-"):
        for demo_session in generate_demo_sessions(user.display_name):
            if demo_session["id"] == session_id:
                return demo_session
        return None

    workout_session = WorkoutSession.query.filter_by(id=session_id, user_id=user.id).first()
    return serialize_workout_session(workout_session) if workout_session else None


def get_last_exercise_map(user):
    latest = {}
    sessions = get_all_user_sessions(user)
    for workout in sessions:
        for exercise in workout["exercises"]:
            name = exercise["name"]
            if name in latest:
                continue
            parts = [
                f"{item['weight']}kg x {item['reps']}"
                for item in exercise.get("sets", [])
                if item.get("weight") or item.get("reps")
            ]
            latest[name] = ", ".join(parts) if parts else "No previous data"
    return latest


def validate_workout_payload(payload):
    try:
        raw_exercises = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ValueError("Workout data is invalid.") from exc

    if not isinstance(raw_exercises, list) or not raw_exercises:
        raise ValueError("Add at least one exercise.")

    cleaned = []
    for exercise_index, exercise in enumerate(raw_exercises):
        name = str(exercise.get("name", "")).strip()
        if not name:
            raise ValueError(f"Exercise {exercise_index + 1} needs a name.")
        raw_sets = exercise.get("sets", [])
        if not isinstance(raw_sets, list) or not raw_sets:
            raise ValueError(f"{name} needs at least one set.")
        cleaned_sets = []
        for set_index, raw_set in enumerate(raw_sets):
            weight_text = str(raw_set.get("weight", "")).strip()
            reps_text = str(raw_set.get("reps", "")).strip()
            if not weight_text or not reps_text:
                raise ValueError(f"{name} set {set_index + 1} needs weight and reps.")
            try:
                weight = float(weight_text)
                reps = int(reps_text)
            except ValueError as exc:
                raise ValueError(f"{name} set {set_index + 1} must be numeric.") from exc
            cleaned_sets.append({"weight": weight, "reps": reps})
        cleaned.append({"name": name, "sets": cleaned_sets})
    return cleaned


def apply_session_payload(workout_session, cleaned_exercises, title, workout_date, notes):
    workout_session.title = title
    workout_session.workout_date = workout_date
    workout_session.notes = notes

    for existing_exercise in list(workout_session.exercises):
        db.session.delete(existing_exercise)
    db.session.flush()

    for exercise_index, exercise_data in enumerate(cleaned_exercises):
        exercise = Exercise(
            workout_session=workout_session,
            name=exercise_data["name"],
            position=exercise_index,
        )
        db.session.add(exercise)
        db.session.flush()
        for set_index, set_data in enumerate(exercise_data["sets"], start=1):
            db.session.add(
                WorkoutSet(
                    exercise=exercise,
                    set_number=set_index,
                    weight=set_data["weight"],
                    reps=set_data["reps"],
                )
            )


def get_all_day_titles():
    titles = set(get_template_map().keys())
    for user in User.query.all():
        for workout in get_all_user_sessions(user):
            if workout["title"]:
                titles.add(workout["title"])
    return sorted(titles)


def get_exercises_for_day(day_title):
    exercises = []
    seen = set()
    for name in get_template_map().get(day_title, []):
        if name not in seen:
            exercises.append(name)
            seen.add(name)

    for user in User.query.all():
        for workout in get_all_user_sessions(user):
            if workout["title"] != day_title:
                continue
            for exercise in workout["exercises"]:
                name = exercise["name"]
                if name not in seen:
                    exercises.append(name)
                    seen.add(name)
    return exercises


def get_dates_for_day(day_title, users):
    dates = set()
    for user in users:
        for workout in get_all_user_sessions(user):
            if workout["title"] == day_title:
                dates.add(workout["date"])
    return sorted(dates, reverse=True)


def calculate_weighted_average(exercise):
    total_weighted = 0.0
    total_reps = 0.0
    plain_weights = []
    for item in exercise.get("sets", []):
        try:
            weight = float(item.get("weight", 0))
            reps = int(item.get("reps", 0))
        except ValueError:
            continue
        plain_weights.append(weight)
        total_weighted += weight * reps
        total_reps += reps
    if total_reps > 0:
        return round(total_weighted / total_reps, 2)
    if plain_weights:
        return round(sum(plain_weights) / len(plain_weights), 2)
    return None


def aggregate_points(points):
    grouped = {}
    for point_date, value in points:
        grouped.setdefault(point_date, []).append(value)
    return sorted(
        (point_date, round(sum(values) / len(values), 2))
        for point_date, values in grouped.items()
    )


def collect_series_for_users(day_title, selected_exercises, users):
    series = {}
    for exercise_name in selected_exercises:
        for user in users:
            points = []
            for workout in sorted(
                get_all_user_sessions(user),
                key=lambda item: (item["date"], item["saved_at"]),
            ):
                if workout["title"] != day_title:
                    continue
                point_date = workout["date"]
                for exercise in workout["exercises"]:
                    if exercise["name"] != exercise_name:
                        continue
                    metric = calculate_weighted_average(exercise)
                    if metric is not None:
                        points.append((point_date, metric))
                    break
            if points:
                series[f"{exercise_name} - {user.display_name}"] = aggregate_points(points)
    return series


def build_session_percentage_series(series):
    output = {}
    for label, points in series.items():
        previous = None
        deltas = []
        for point_date, value in points:
            if previous is None:
                deltas.append((point_date, 0.0))
            elif previous != 0:
                deltas.append((point_date, round(((value - previous) / previous) * 100, 2)))
            previous = value
        if deltas:
            output[label] = deltas
    return output


def build_relative_progress_series(series):
    output = {}
    for label, points in series.items():
        if not points or points[0][1] == 0:
            continue
        baseline = points[0][1]
        output[label] = [
            (point_date, round(((value - baseline) / baseline) * 100, 2))
            for point_date, value in points
        ]
    return output


def build_chart_datasets(series, compare_mode):
    if not series:
        return {"labels": [], "datasets": []}

    labels = sorted({point_date for points in series.values() for point_date, _ in points})
    palette = [
        ("#0f766e", "#5eead4"),
        ("#2563eb", "#93c5fd"),
        ("#db2777", "#f9a8d4"),
        ("#ea580c", "#fdba74"),
        ("#7c3aed", "#c4b5fd"),
        ("#16a34a", "#86efac"),
    ]

    datasets = []
    exercise_colors = {}
    for dataset_index, label in enumerate(series.keys()):
        exercise_name = label.split(" - ")[0]
        if exercise_name not in exercise_colors:
            exercise_colors[exercise_name] = palette[len(exercise_colors) % len(palette)]
        primary, secondary = exercise_colors[exercise_name]
        is_secondary = compare_mode and "Harry" in label
        color = secondary if is_secondary else primary
        point_lookup = {point_date: value for point_date, value in series[label]}
        datasets.append(
            {
                "label": label,
                "data": [point_lookup.get(item) for item in labels],
                "borderColor": color,
                "backgroundColor": color,
                "pointRadius": 4,
                "pointHoverRadius": 5,
                "borderDash": [6, 4] if is_secondary else [],
                "tension": 0.3,
            }
        )

    return {"labels": labels, "datasets": datasets}


def build_selected_date_chart(day_title, selected_exercises, users, selected_date):
    if not day_title or not selected_exercises or not selected_date:
        return None

    compare_mode = len(users) > 1
    palette = [
        ("#0f766e", "#5eead4"),
        ("#2563eb", "#93c5fd"),
        ("#db2777", "#f9a8d4"),
        ("#ea580c", "#fdba74"),
        ("#7c3aed", "#c4b5fd"),
        ("#16a34a", "#86efac"),
    ]

    datasets = []
    for user_index, user in enumerate(users):
        values = []
        for exercise_name in selected_exercises:
            metric = None
            matching_sessions = [
                workout
                for workout in sorted(
                    get_all_user_sessions(user),
                    key=lambda item: (item["date"], item["saved_at"]),
                    reverse=True,
                )
                if workout["title"] == day_title and workout["date"] == selected_date
            ]
            for workout in matching_sessions:
                for exercise in workout["exercises"]:
                    if exercise["name"] == exercise_name:
                        metric = calculate_weighted_average(exercise)
                        break
                if metric is not None:
                    break
            values.append(metric)

        if any(value is not None for value in values):
            primary, secondary = palette[user_index % len(palette)]
            color = primary if not compare_mode or user.display_name == "Josh" else secondary
            datasets.append(
                {
                    "label": user.display_name,
                    "data": values,
                    "borderColor": color,
                    "backgroundColor": color,
                }
            )

    if not datasets:
        return None

    return {
        "labels": selected_exercises,
        "datasets": datasets,
    }


def latest_session_summary(user):
    sessions = get_all_user_sessions(user)
    if not sessions:
        return "No workouts saved yet. Start a new session to see your data sync across devices."
    latest = sessions[0]
    return (
        f"Latest session: {format_date(parse_date(latest['date']))} - {latest['title']}. "
        f"{len(latest['exercises'])} exercises logged."
    )


BASE_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ title }} - Gym Tracker</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
  <style>
    :root {
      --bg: #eef4f8;
      --panel: #ffffff;
      --panel-soft: #f8fbff;
      --ink: #0f172a;
      --muted: #59667a;
      --line: #d5e0ea;
      --primary: #0f766e;
      --primary-dark: #115e59;
      --secondary: #dbeafe;
      --danger-bg: #ffe4e6;
      --danger-text: #be123c;
      --shadow: 0 14px 34px rgba(15, 23, 42, 0.06);
      --radius: 20px;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: var(--ink);
      background: linear-gradient(180deg, #f6fbff 0%, var(--bg) 100%);
    }
    a { color: inherit; text-decoration: none; }
    .shell {
      max-width: 1180px;
      margin: 0 auto;
      padding: 20px 14px 40px;
    }
    .topbar, .nav, .button-row, .inline-row, .session-actions {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 12px;
    }
    .topbar {
      justify-content: space-between;
      margin-bottom: 18px;
    }
    .nav-left {
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }
    .history-buttons {
      display: flex;
      gap: 8px;
      margin-right: 6px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
      font-weight: 700;
    }
    .brand-circle {
      width: 42px;
      height: 42px;
      border-radius: 50%;
      border: 2px solid #d0dae5;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      background: white;
      color: #94a3b8;
      font-size: 20px;
    }
    .panel {
      background: var(--panel);
      border: 1px solid rgba(213, 224, 234, 0.9);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
      padding: 22px;
      margin-bottom: 18px;
    }
    .soft-panel {
      background: var(--panel-soft);
    }
    .hero {
      display: grid;
      grid-template-columns: 1.4fr 1fr;
      gap: 18px;
    }
    .hero-art {
      min-height: 180px;
      border-radius: 18px;
      background:
        radial-gradient(circle at top right, #dbeafe 0%, #dbeafe 18%, transparent 19%),
        radial-gradient(circle at bottom left, #ccfbf1 0%, #ccfbf1 17%, transparent 18%),
        linear-gradient(135deg, #f8fbff 0%, #eef8ff 100%);
      position: relative;
      overflow: hidden;
    }
    .hero-art::before {
      content: "";
      position: absolute;
      left: 18%;
      right: 18%;
      top: 50%;
      transform: translateY(-50%);
      height: 8px;
      border-radius: 999px;
      background: #0f172a;
    }
    .hero-art::after {
      content: "";
      position: absolute;
      top: 50%;
      left: 14%;
      width: 18px;
      height: 78px;
      transform: translateY(-50%);
      background: #1d4ed8;
      box-shadow: 24px 0 0 #0f766e, calc(100% - 60px) 0 0 #0f766e, calc(100% - 84px) 0 0 #1d4ed8;
    }
    h1, h2, h3, h4, p { margin: 0; }
    h1 { font-size: 2rem; margin-bottom: 8px; }
    h2 { font-size: 1.35rem; margin-bottom: 8px; }
    h3 { font-size: 1.02rem; margin-bottom: 8px; }
    .muted { color: var(--muted); }
    .stats {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
      margin-top: 18px;
    }
    .stat {
      border-radius: 16px;
      padding: 14px;
      background: var(--panel-soft);
      border: 1px solid #e2ebf5;
    }
    .button, button {
      appearance: none;
      border: none;
      border-radius: 14px;
      padding: 12px 16px;
      font: inherit;
      font-weight: 700;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      min-height: 46px;
    }
    .button-primary { background: var(--primary); color: white; }
    .button-primary:hover { background: var(--primary-dark); }
    .button-secondary { background: var(--secondary); color: var(--ink); }
    .button-ghost { background: white; color: #2563eb; border: 1px solid var(--line); }
    .button-danger { background: var(--danger-bg); color: var(--danger-text); }
    .button-small {
      min-height: 38px;
      padding: 8px 12px;
      font-size: 0.92rem;
    }
    label { display: block; font-weight: 700; margin-bottom: 8px; }
    input, select, textarea {
      width: 100%;
      border: 1px solid #c8d4df;
      border-radius: 14px;
      padding: 12px 14px;
      font: inherit;
      background: white;
      color: var(--ink);
    }
    textarea { min-height: 120px; resize: vertical; }
    .grid-2 {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 18px;
    }
    .grid-3 {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 16px;
    }
    .preset-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
      margin-top: 14px;
    }
    .preset-link {
      display: block;
      padding: 16px;
      border-radius: 16px;
      border: 1px solid #dce7f2;
      background: #f8fbff;
      font-weight: 700;
    }
    .preset-link:hover {
      background: #eff6ff;
    }
    .date-controls {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 10px;
    }
    .flash-list {
      display: grid;
      gap: 10px;
      margin-bottom: 16px;
    }
    .flash {
      padding: 12px 14px;
      border-radius: 14px;
      background: #fff7ed;
      border: 1px solid #fdba74;
      color: #9a3412;
      font-weight: 600;
    }
    .list {
      display: grid;
      gap: 12px;
    }
    .list-item {
      padding: 16px;
      border: 1px solid var(--line);
      border-radius: 16px;
      background: #fbfdff;
    }
    .exercise-card {
      border: 1px solid #dce7f2;
      border-radius: 16px;
      padding: 16px;
      margin-bottom: 14px;
      background: var(--panel-soft);
    }
    .sets-table {
      width: 100%;
      border-collapse: collapse;
      margin-top: 12px;
    }
    .sets-table th, .sets-table td {
      text-align: left;
      padding: 8px 6px;
      vertical-align: top;
    }
    .sets-table th {
      color: var(--muted);
      font-size: 0.92rem;
    }
    .pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 12px;
      border-radius: 999px;
      background: #e0f2fe;
      color: #075985;
      font-weight: 700;
      font-size: 0.92rem;
    }
    .empty {
      padding: 22px;
      border-radius: 16px;
      background: var(--panel-soft);
      border: 1px dashed #c8d4df;
      color: var(--muted);
    }
    .template-grid {
      display: grid;
      gap: 16px;
    }
    .template-exercise-row {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 10px;
      align-items: center;
      padding: 10px 0;
      border-top: 1px solid #edf2f7;
    }
    .filter-grid {
      display: grid;
      grid-template-columns: 280px 1fr;
      gap: 20px;
      align-items: start;
    }
    .checkbox-list {
      display: grid;
      gap: 8px;
      max-height: 240px;
      overflow: auto;
      padding-right: 6px;
    }
    .checkbox-item {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 10px 12px;
      border-radius: 14px;
      background: var(--panel-soft);
      border: 1px solid #e2ebf5;
    }
    .checkbox-item input {
      width: auto;
      margin: 0;
    }
    .chart-card canvas {
      width: 100% !important;
      height: 340px !important;
    }
    .login-card {
      max-width: 460px;
      margin: 7vh auto 0;
    }
    @media (max-width: 900px) {
      .hero,
      .grid-2,
      .grid-3,
      .preset-grid,
      .filter-grid,
      .stats {
        grid-template-columns: 1fr;
      }
      .topbar {
        gap: 16px;
        align-items: flex-start;
      }
      .nav {
        width: 100%;
      }
      .nav .button,
      .nav button {
        flex: 1 1 calc(50% - 12px);
      }
    }
    @media (max-width: 640px) {
      .shell {
        padding: 14px 12px 28px;
      }
      .panel {
        padding: 18px;
      }
      h1 {
        font-size: 1.7rem;
      }
      .nav .button,
      .nav button {
        flex: 1 1 100%;
      }
    }
  </style>
</head>
<body>
  <main class="shell">
    {% if logged_in %}
      <div class="topbar">
        <div class="nav-left">
          <div class="history-buttons">
            <button class="button button-secondary button-small" type="button" onclick="window.history.back()">←</button>
            <button class="button button-secondary button-small" type="button" onclick="window.history.forward()">→</button>
          </div>
          <div class="brand">
            <span class="brand-circle">👤</span>
            <div>
              <div>{{ current_user.display_name }}</div>
              <div class="muted" style="font-size: 0.92rem;">{{ current_user.username }}</div>
            </div>
          </div>
        </div>
        <div class="nav">
          <a class="button button-ghost" href="{{ url_for('dashboard') }}">Home</a>
          <a class="button button-ghost" href="{{ url_for('new_session') }}">Start New Session</a>
          <a class="button button-ghost" href="{{ url_for('history') }}">History</a>
          <a class="button button-ghost" href="{{ url_for('templates_page') }}">Templates</a>
          <a class="button button-ghost" href="{{ url_for('compare_page') }}">Compare</a>
          <a class="button button-ghost" href="{{ url_for('data_page') }}">Data</a>
          <form method="post" action="{{ url_for('toggle_test_mode') }}">
            <button class="{{ 'button-primary' if test_mode else 'button-secondary' }}" type="submit">
              Test Mode: {{ 'On' if test_mode else 'Off' }}
            </button>
          </form>
          <a class="button button-danger" href="{{ url_for('logout') }}">Log out</a>
        </div>
      </div>
    {% endif %}

    {% if flashes %}
      <div class="flash-list">
        {% for message in flashes %}
          <div class="flash">{{ message }}</div>
        {% endfor %}
      </div>
    {% endif %}

    {{ body_html }}
  </main>
</body>
</html>
"""


def render_page(title, body_template, **context):
    body_html = render_template_string(body_template, **context)
    return render_template_string(
        BASE_TEMPLATE,
        title=title,
        body_html=Markup(body_html),
        current_user=current_user(),
        logged_in=current_user() is not None,
        flashes=get_flashed_messages(),
        test_mode=get_test_mode(),
    )


LOGIN_TEMPLATE = """
<section class="panel login-card">
  <h1>Gym Login</h1>
  <p class="muted" style="margin-bottom: 18px;">Sign in on your phone or computer and keep your workouts synced across devices.</p>
  <form method="post" class="list">
    <div>
      <label for="username">Username</label>
      <input id="username" name="username" value="{{ username or '' }}" required>
    </div>
    <div>
      <label for="password">Password</label>
      <input id="password" name="password" type="password" required>
    </div>
    <label class="checkbox-item" style="margin: 0;">
      <input type="checkbox" name="remember_device" value="1">
      <span>Remember this device</span>
    </label>
    <div class="button-row">
      <button class="button-primary" type="submit">Log In</button>
    </div>
    <p class="muted" style="font-size: 0.95rem;">Use Josh.S / josh2005 or Harry.M / harry2009.</p>
  </form>
</section>
"""


SIGNUP_TEMPLATE = """
<section class="panel login-card">
  <h1>Create Account</h1>
  <p class="muted" style="margin-bottom: 18px;">This app keeps two starter accounts for now so the shared gym app stays simple.</p>
  <form method="post" class="list">
    <div>
      <label for="username">Username</label>
      <select id="username" name="username" required>
        <option value="">Choose an account</option>
        {% for username in allowed_usernames %}
          <option value="{{ username }}">{{ username }}</option>
        {% endfor %}
      </select>
    </div>
    <div>
      <label for="password">Password</label>
      <input id="password" name="password" type="password" required>
    </div>
    <div class="button-row">
      <button class="button-primary" type="submit">Create Account</button>
      <a class="button button-ghost" href="{{ url_for('login') }}">Back to login</a>
    </div>
  </form>
</section>
"""


DASHBOARD_TEMPLATE = """
<section class="panel hero">
  <div>
    <p class="muted" style="font-weight: 700; letter-spacing: 0.02em;">Gym</p>
    <h1>Welcome {{ user.display_name }}</h1>
    <p class="muted">{{ today_text }}</p>
    <p class="muted" style="margin-top: 16px;">Keep today simple, log cleanly, and move with intent.</p>
    <div class="button-row" style="margin-top: 20px;">
      <a class="button button-primary" href="{{ url_for('new_session') }}">Start New Session</a>
      <a class="button button-secondary" href="{{ url_for('history') }}">History</a>
      <a class="button button-secondary" href="{{ url_for('templates_page') }}">Templates</a>
      <a class="button button-secondary" href="{{ url_for('compare_page') }}">Compare</a>
      <a class="button button-secondary" href="{{ url_for('data_page') }}">Data</a>
    </div>
    <div class="stats">
      <div class="stat">
        <div class="muted">Saved sessions</div>
        <h3 style="margin-top: 6px;">{{ session_count }}</h3>
      </div>
      <div class="stat">
        <div class="muted">Templates</div>
        <h3 style="margin-top: 6px;">{{ template_count }}</h3>
      </div>
      <div class="stat">
        <div class="muted">Latest split</div>
        <h3 style="margin-top: 6px;">{{ latest_title }}</h3>
      </div>
    </div>
  </div>
  <div class="hero-art"></div>
</section>

<section class="panel">
  <h2>Quick Overview</h2>
  <p class="muted">{{ summary }}</p>
</section>

<section class="grid-2">
  <div class="panel">
    <h3>Small wins</h3>
    <p class="muted">Duplicate your last set for faster logging, then adjust only the part that changed.</p>
  </div>
  <div class="panel">
    <h3>Momentum</h3>
    <p class="muted">{{ momentum_text }}</p>
  </div>
</section>
"""


START_SESSION_TEMPLATE = """
<section class="panel">
  <h1>Start New Session</h1>
  <p class="muted" style="margin-bottom: 18px;">Choose a workout day preset or create a custom title before you start logging.</p>

  <div class="panel soft-panel" style="margin-bottom: 18px;">
    <h2>Presets</h2>
    <p class="muted">Tap a template to start quickly.</p>
    <div class="preset-grid">
      {% for title in template_titles %}
        <a class="preset-link" href="{{ url_for('new_session', day=title) }}">{{ title }}</a>
      {% endfor %}
    </div>
  </div>

  <div class="panel soft-panel">
    <h2>Custom Day</h2>
    <p class="muted" style="margin-bottom: 14px;">Create your own workout title for today.</p>
    <form method="get" class="grid-2">
      <input type="hidden" name="mode" value="editor">
      <div>
        <label for="custom_day">Workout title</label>
        <input id="custom_day" name="custom_title" placeholder="e.g. Legs & Shoulders" required>
      </div>
      <div style="display: flex; align-items: end;">
        <button class="button button-primary" type="submit">Start Custom Session</button>
      </div>
    </form>
  </div>
</section>
"""


SESSION_FORM_TEMPLATE = """
<section class="panel">
  <h1>{{ page_title }}</h1>
  <p class="muted" style="margin-bottom: 18px;">Choose a workout day, adjust the date, and log every set in one place.</p>

  <form method="post" id="session-form">
    <div class="grid-2">
      <div>
        <label for="preset_title">Workout day</label>
        <select id="preset_title" name="preset_title">
          <option value="">Select a template</option>
          {% for title in template_titles %}
            <option value="{{ title }}" {% if selected_template == title %}selected{% endif %}>{{ title }}</option>
          {% endfor %}
        </select>
      </div>
      <div>
        <label for="custom_title">Custom title (optional)</label>
        <input id="custom_title" name="custom_title" value="{{ custom_title }}" placeholder="e.g. Legs & Shoulders">
      </div>
    </div>

    <div class="grid-2" style="margin-top: 18px;">
      <div>
        <label for="workout_date">Workout date</label>
        <input id="workout_date" name="workout_date" type="date" value="{{ workout_date }}" required>
        <div class="date-controls">
          <button class="button button-ghost button-small" type="button" onclick="shiftWorkoutDate(-1)">← Day</button>
          <button class="button button-ghost button-small" type="button" onclick="setWorkoutDateToday()">Today</button>
          <button class="button button-ghost button-small" type="button" onclick="shiftWorkoutDate(1)">Day →</button>
        </div>
      </div>
      <div>
        <label for="notes">Notes</label>
        <textarea id="notes" name="notes" placeholder="Optional session notes">{{ notes }}</textarea>
      </div>
    </div>

    <section class="panel soft-panel" style="margin-top: 18px;">
      <div class="inline-row" style="justify-content: space-between; margin-bottom: 12px;">
        <div>
          <h2 style="margin-bottom: 4px;">Exercises</h2>
          <p class="muted">Fast to use mid-workout, with duplicate-set support and previous-session context.</p>
        </div>
        <div class="button-row">
          <button type="button" class="button button-ghost" id="load-template-button">Load Template</button>
          <button type="button" class="button button-secondary" id="add-exercise-button">Add Exercise</button>
        </div>
      </div>
      <div id="exercise-list"></div>
    </section>

    <input type="hidden" id="payload" name="payload">
    <input type="hidden" id="submit_action" name="submit_action" value="save">
    <div class="session-actions" style="margin-top: 20px;">
      <button class="button button-secondary" type="submit" onclick="document.getElementById('submit_action').value='save'">Save Session</button>
      <button class="button button-primary" type="submit" onclick="document.getElementById('submit_action').value='finish'">Finish Workout</button>
      <a class="button button-ghost" href="{{ url_for('dashboard') }}">Cancel</a>
    </div>
  </form>
</section>

<script>
const templateMap = {{ templates_json|safe }};
const lastSessionMap = {{ last_session_json|safe }};
const exerciseList = document.getElementById("exercise-list");
const payloadInput = document.getElementById("payload");
const presetTitle = document.getElementById("preset_title");
const customTitle = document.getElementById("custom_title");
const workoutDateInput = document.getElementById("workout_date");
let exercises = {{ existing_exercises_json|safe }};

function safeText(value) {
  return String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

function numberOnlyInput(value, allowDecimal = false) {
  const pattern = allowDecimal ? /[^0-9.]/g : /[^0-9]/g;
  let cleaned = value.replace(pattern, "");
  if (allowDecimal) {
    const parts = cleaned.split(".");
    if (parts.length > 2) {
      cleaned = parts[0] + "." + parts.slice(1).join("");
    }
  }
  return cleaned;
}

function createSet(setData = {weight: "", reps: ""}) {
  return {
    weight: String(setData.weight ?? ""),
    reps: String(setData.reps ?? ""),
  };
}

function currentWorkoutTitle() {
  return customTitle.value.trim() || presetTitle.value;
}

function shiftWorkoutDate(days) {
  const current = workoutDateInput.value ? new Date(`${workoutDateInput.value}T12:00:00`) : new Date();
  current.setDate(current.getDate() + days);
  workoutDateInput.value = current.toISOString().slice(0, 10);
}

function setWorkoutDateToday() {
  workoutDateInput.value = "{{ today_input }}";
}

function loadTemplateExercises() {
  const title = presetTitle.value;
  const names = templateMap[title] || [];
  exercises = names.map(name => ({
    name,
    sets: [createSet()],
  }));
  renderExercises();
}

function addExercise(name = "", sets = null) {
  exercises.push({
    name: name || `Exercise ${exercises.length + 1}`,
    sets: sets && sets.length ? sets.map(createSet) : [createSet()],
  });
  renderExercises();
}

function removeExercise(exerciseIndex) {
  exercises.splice(exerciseIndex, 1);
  renderExercises();
}

function addSet(exerciseIndex) {
  exercises[exerciseIndex].sets.push(createSet());
  renderExercises();
}

function duplicateSet(exerciseIndex) {
  const rows = exercises[exerciseIndex].sets;
  const previous = rows.length ? rows[rows.length - 1] : createSet();
  rows.push(createSet(previous));
  renderExercises();
}

function removeSet(exerciseIndex, setIndex) {
  if (exercises[exerciseIndex].sets.length === 1) {
    exercises[exerciseIndex].sets[0] = createSet();
  } else {
    exercises[exerciseIndex].sets.splice(setIndex, 1);
  }
  renderExercises();
}

function updateExerciseName(exerciseIndex, value) {
  exercises[exerciseIndex].name = value;
}

function updateSetValue(exerciseIndex, setIndex, field, value) {
  exercises[exerciseIndex].sets[setIndex][field] = value;
}

function renderExercises() {
  if (!exercises.length) {
    exerciseList.innerHTML = `<div class="empty">No exercises yet. Load a template or add one manually.</div>`;
    return;
  }

  exerciseList.innerHTML = exercises.map((exercise, exerciseIndex) => {
    const lastSessionText = lastSessionMap[exercise.name] || "No previous data";
    return `
      <div class="exercise-card">
        <div class="inline-row" style="justify-content: space-between;">
          <div style="flex: 1 1 280px;">
            <label>Exercise name</label>
            <input value="${safeText(exercise.name)}" oninput="updateExerciseName(${exerciseIndex}, this.value)">
          </div>
          <div class="button-row" style="padding-top: 30px;">
            <button type="button" class="button button-ghost button-small" onclick="removeExercise(${exerciseIndex})">Remove Exercise</button>
          </div>
        </div>
        <p class="muted" style="margin-top: 10px;">Last session: ${safeText(lastSessionText)}</p>
        <table class="sets-table">
          <thead>
            <tr>
              <th>Set</th>
              <th>Weight (kg)</th>
              <th>Reps</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            ${exercise.sets.map((setItem, setIndex) => `
              <tr>
                <td>${setIndex + 1}</td>
                <td><input value="${safeText(setItem.weight)}" inputmode="decimal"
                      oninput="this.value = numberOnlyInput(this.value, true); updateSetValue(${exerciseIndex}, ${setIndex}, 'weight', this.value)"></td>
                <td><input value="${safeText(setItem.reps)}" inputmode="numeric"
                      oninput="this.value = numberOnlyInput(this.value, false); updateSetValue(${exerciseIndex}, ${setIndex}, 'reps', this.value)"></td>
                <td><button type="button" class="button button-ghost button-small" onclick="removeSet(${exerciseIndex}, ${setIndex})">Remove</button></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
        <div class="button-row" style="margin-top: 12px;">
          <button type="button" class="button button-secondary button-small" onclick="addSet(${exerciseIndex})">Add Blank Set</button>
          <button type="button" class="button button-ghost button-small" onclick="duplicateSet(${exerciseIndex})">Duplicate Last Set</button>
        </div>
      </div>
    `;
  }).join("");
}

document.getElementById("load-template-button").addEventListener("click", loadTemplateExercises);
document.getElementById("add-exercise-button").addEventListener("click", () => addExercise());
document.getElementById("session-form").addEventListener("submit", function(event) {
  if (!currentWorkoutTitle()) {
    event.preventDefault();
    alert("Choose a workout day or enter a custom title.");
    return;
  }
  if (!exercises.length) {
    event.preventDefault();
    alert("Add at least one exercise.");
    return;
  }
  payloadInput.value = JSON.stringify(exercises);
});

renderExercises();
</script>
"""


HISTORY_TEMPLATE = """
<section class="panel">
  <h1>History</h1>
  <p class="muted" style="margin-bottom: 18px;">Review your previous sessions by date. Demo sessions appear here when test mode is on.</p>
  {% if sessions %}
    <div class="list">
      {% for workout in sessions %}
        <div class="list-item">
          <div class="inline-row" style="justify-content: space-between;">
            <div>
              <h3>{{ workout.title }}</h3>
              <p class="muted">{{ workout.display_date }}</p>
            </div>
            <div class="inline-row">
              {% if workout.is_demo %}
                <span class="pill">Demo data</span>
              {% endif %}
              <span class="pill">{{ workout.exercise_count }} exercises</span>
              <a class="button button-ghost button-small" href="{{ url_for('session_detail', session_id=workout.id) }}">View</a>
              {% if not workout.is_demo %}
                <a class="button button-secondary button-small" href="{{ url_for('edit_session', session_id=workout.id) }}">Edit Workout</a>
              {% endif %}
            </div>
          </div>
        </div>
      {% endfor %}
    </div>
  {% else %}
    <div class="empty">No workouts saved yet.</div>
  {% endif %}
</section>
"""


SESSION_DETAIL_TEMPLATE = """
<section class="panel">
  <div class="inline-row" style="justify-content: space-between; margin-bottom: 14px;">
    <div>
      <h1>{{ workout.title }}</h1>
      <p class="muted">{{ workout.display_date }}</p>
    </div>
    <div class="button-row">
      {% if not workout.is_demo %}
        <a class="button button-secondary" href="{{ url_for('edit_session', session_id=workout.id) }}">Edit</a>
        <form method="post" action="{{ url_for('delete_session', session_id=workout.id) }}" onsubmit="return confirm('Delete this workout?');">
          <button class="button button-danger" type="submit">Delete</button>
        </form>
      {% else %}
        <span class="pill">Demo data</span>
      {% endif %}
    </div>
  </div>

  {% for exercise in workout.exercises %}
    <div class="exercise-card">
      <h3>{{ exercise.name }}</h3>
      <table class="sets-table">
        <thead>
          <tr>
            <th>Set</th>
            <th>Weight</th>
            <th>Reps</th>
          </tr>
        </thead>
        <tbody>
          {% for set_item in exercise.sets %}
            <tr>
              <td>{{ loop.index }}</td>
              <td>{{ set_item.weight }}kg</td>
              <td>{{ set_item.reps }}</td>
            </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  {% endfor %}

  {% if workout.notes %}
    <div class="panel soft-panel" style="margin-top: 18px;">
      <h3>Notes</h3>
      <p class="muted">{{ workout.notes }}</p>
    </div>
  {% endif %}
</section>
"""


TEMPLATES_TEMPLATE = """
<section class="panel">
  <div class="inline-row" style="justify-content: space-between;">
    <div>
      <h1>Templates</h1>
      <p class="muted">Workout days and exercises are shared across all users.</p>
    </div>
  </div>

  <form method="post" class="panel soft-panel" style="margin-top: 18px;">
    <input type="hidden" name="scroll_position" class="scroll-position-field">
    <input type="hidden" name="action" value="add_day">
    <div class="grid-2">
      <div>
        <label for="new_day_title">Add workout day</label>
        <input id="new_day_title" name="title" placeholder="e.g. Arms">
      </div>
      <div style="display: flex; align-items: end;">
        <button class="button button-primary" type="submit">Add Day</button>
      </div>
    </div>
  </form>

  <div class="template-grid">
    {% for template in templates %}
      <div class="panel">
        <div class="inline-row" style="justify-content: space-between; margin-bottom: 14px;">
          <div>
            <h2>{{ template.title }}</h2>
            <p class="muted">{{ template.exercises|length }} exercises</p>
          </div>
          <div class="button-row">
            <form method="post">
              <input type="hidden" name="scroll_position" class="scroll-position-field">
              <input type="hidden" name="action" value="delete_day">
              <input type="hidden" name="template_id" value="{{ template.id }}">
              <button class="button button-danger button-small" type="submit" onclick="return confirm('Delete this workout day?');">Delete Day</button>
            </form>
          </div>
        </div>

        <form method="post" class="grid-2" style="margin-bottom: 14px;">
          <input type="hidden" name="scroll_position" class="scroll-position-field">
          <input type="hidden" name="action" value="rename_day">
          <input type="hidden" name="template_id" value="{{ template.id }}">
          <div>
            <label>Rename day</label>
            <input name="title" value="{{ template.title }}">
          </div>
          <div style="display: flex; align-items: end;">
            <button class="button button-secondary" type="submit">Save Day Name</button>
          </div>
        </form>

        {% for exercise in template.exercises %}
          <div class="template-exercise-row">
            <form method="post" class="inline-row" style="flex: 1 1 auto;">
              <input type="hidden" name="scroll_position" class="scroll-position-field">
              <input type="hidden" name="action" value="rename_exercise">
              <input type="hidden" name="template_id" value="{{ template.id }}">
              <input type="hidden" name="exercise_id" value="{{ exercise.id }}">
              <input name="name" value="{{ exercise.name }}">
              <button class="button button-secondary button-small" type="submit">Rename</button>
            </form>
            <div class="button-row">
              <form method="post">
                <input type="hidden" name="scroll_position" class="scroll-position-field">
                <input type="hidden" name="action" value="move_exercise">
                <input type="hidden" name="template_id" value="{{ template.id }}">
                <input type="hidden" name="exercise_id" value="{{ exercise.id }}">
                <input type="hidden" name="direction" value="up">
                <button class="button button-ghost button-small" type="submit">Up</button>
              </form>
              <form method="post">
                <input type="hidden" name="scroll_position" class="scroll-position-field">
                <input type="hidden" name="action" value="move_exercise">
                <input type="hidden" name="template_id" value="{{ template.id }}">
                <input type="hidden" name="exercise_id" value="{{ exercise.id }}">
                <input type="hidden" name="direction" value="down">
                <button class="button button-ghost button-small" type="submit">Down</button>
              </form>
              <form method="post">
                <input type="hidden" name="scroll_position" class="scroll-position-field">
                <input type="hidden" name="action" value="delete_exercise">
                <input type="hidden" name="template_id" value="{{ template.id }}">
                <input type="hidden" name="exercise_id" value="{{ exercise.id }}">
                <button class="button button-danger button-small" type="submit">Delete</button>
              </form>
            </div>
          </div>
        {% endfor %}

        <form method="post" class="grid-2" style="margin-top: 14px;">
          <input type="hidden" name="scroll_position" class="scroll-position-field">
          <input type="hidden" name="action" value="add_exercise">
          <input type="hidden" name="template_id" value="{{ template.id }}">
          <div>
            <label>Add exercise</label>
            <input name="name" placeholder="Exercise name">
          </div>
          <div style="display: flex; align-items: end;">
            <button class="button button-primary" type="submit">Add Exercise</button>
          </div>
        </form>
      </div>
    {% endfor %}
  </div>
</section>

<script>
  const templateForms = document.querySelectorAll("form[method='post']");
  templateForms.forEach(form => {
    form.addEventListener("submit", function() {
      const currentScroll = String(window.scrollY || 0);
      form.querySelectorAll(".scroll-position-field").forEach(field => {
        field.value = currentScroll;
      });
      sessionStorage.setItem("templatesScrollPosition", currentScroll);
    });
  });
  window.addEventListener("load", function() {
    const saved = sessionStorage.getItem("templatesScrollPosition") || {{ scroll_position|tojson }};
    if (saved !== null && saved !== "") {
      window.scrollTo({ top: Number(saved), left: 0, behavior: "auto" });
      sessionStorage.removeItem("templatesScrollPosition");
    }
  });
</script>
"""


CHARTS_TEMPLATE = """
<section class="panel">
  <h1>{{ page_title }}</h1>
  <p class="muted">{{ subtitle }}</p>
</section>

<section class="panel">
  <form method="get" class="filter-grid" id="chart-filter-form">
    <div>
      <label for="workout_day">Workout day</label>
      <select id="workout_day" name="day" onchange="this.form.submit()">
        <option value="">Select a workout day</option>
        {% for title in day_titles %}
          <option value="{{ title }}" {% if selected_day == title %}selected{% endif %}>{{ title }}</option>
        {% endfor %}
      </select>
      <div class="button-row" style="margin-top: 16px;">
        <button class="button button-primary" type="submit">Apply Filters</button>
        <a class="button button-ghost" href="{{ clear_url }}">Clear</a>
      </div>
      <div style="margin-top: 16px;">
        <label for="selected_date">Selected date</label>
        <select id="selected_date" name="selected_date">
          <option value="">Choose a logged date</option>
          {% for date_value in date_options %}
            <option value="{{ date_value }}" {% if date_value == selected_date %}selected{% endif %}>{{ date_labels[date_value] }}</option>
          {% endfor %}
        </select>
      </div>
    </div>

    <div>
      <label>Exercises</label>
      {% if exercise_options %}
        <div class="button-row" style="margin-bottom: 12px;">
          <button class="button button-secondary button-small" type="button" id="select-all-exercises">Select All</button>
        </div>
      {% endif %}
      <div class="checkbox-list">
        {% if exercise_options %}
          {% for name in exercise_options %}
            <label class="checkbox-item">
              <input type="checkbox" name="exercises" value="{{ name }}" {% if name in selected_exercises %}checked{% endif %}>
              <span>{{ name }}</span>
            </label>
          {% endfor %}
        {% else %}
          <div class="empty">Select a workout day first.</div>
        {% endif %}
      </div>
    </div>
  </form>
</section>

{% if chart_cards %}
  {% for chart in chart_cards %}
    <section class="panel chart-card">
      <h2>{{ chart.title }}</h2>
      <p class="muted" style="margin-bottom: 10px;">{{ chart.subtitle }}</p>
      <canvas id="{{ chart.id }}"></canvas>
    </section>
  {% endfor %}
{% else %}
  <section class="panel">
    <div class="empty">
      {% if no_data_notice %}
        No recorded sessions were found for the selected exercise view yet. Record those exercises each session to start seeing progress here.
      {% else %}
        Choose a workout day and at least one exercise to see the graphs.
      {% endif %}
    </div>
  </section>
{% endif %}

<script>
  const chartCards = {{ chart_cards_json|safe }};
  const chartFilterForm = document.getElementById("chart-filter-form");
  const selectAllExercisesButton = document.getElementById("select-all-exercises");

  if (selectAllExercisesButton && chartFilterForm) {
    selectAllExercisesButton.addEventListener("click", function() {
      chartFilterForm.querySelectorAll('input[name="exercises"]').forEach(input => {
        input.checked = true;
      });
      chartFilterForm.requestSubmit();
    });
  }

  chartCards.forEach(card => {
    const element = document.getElementById(card.id);
    new Chart(element, {
      type: card.type,
      data: card.data,
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "nearest", intersect: false },
        plugins: {
          legend: {
            display: true,
            labels: { boxWidth: 18, usePointStyle: true }
          }
        },
        scales: {
          y: {
            ticks: {
              callback: function(value) {
                return card.suffix === "%" ? `${value}%` : `${value}kg`;
              }
            }
          }
        }
      }
    });
  });
</script>
"""


def render_chart_page(page_title, subtitle, day, selected_exercises, users, clear_endpoint, selected_date):
    chart_cards = []
    no_data_notice = False
    date_options = get_dates_for_day(day, users) if day else []
    date_labels = {item: format_date(parse_date(item)) for item in date_options}
    if day and selected_exercises:
        raw_series = collect_series_for_users(day, selected_exercises, users)
        percentage_series = build_session_percentage_series(raw_series)
        relative_series = build_relative_progress_series(raw_series)
        selected_date_data = build_selected_date_chart(day, selected_exercises, users, selected_date)

        chart_specs = [
            (
                "selected-date-bar",
                "bar",
                "Selected Session Snapshot",
                "Bar chart of rep-weighted average weight for the selected logged date.",
                selected_date_data,
                "kg",
            ),
            (
                "weighted-line",
                "line",
                "Weighted Average Weight",
                "Line chart of rep-weighted average weight by date.",
                raw_series,
                "kg",
            ),
            (
                "weighted-bar",
                "bar",
                "Weighted Average Weight",
                "Bar chart of rep-weighted average weight by date.",
                raw_series,
                "kg",
            ),
            (
                "change-line",
                "line",
                "Session-on-Session Change",
                "Line chart of percentage change versus the previous recorded session.",
                percentage_series,
                "%",
            ),
            (
                "change-bar",
                "bar",
                "Session-on-Session Change",
                "Bar chart of percentage change versus the previous recorded session.",
                percentage_series,
                "%",
            ),
            (
                "relative-line",
                "line",
                "Relative Progress",
                "Line chart of percentage change from the first recorded session.",
                relative_series,
                "%",
            ),
        ]

        compare_mode = len(users) > 1
        for index, (chart_id, chart_type, title, chart_subtitle, series, suffix) in enumerate(chart_specs):
            if chart_id == "selected-date-bar":
                data = series
            else:
                data = build_chart_datasets(series, compare_mode=compare_mode)
            if data and data["datasets"]:
                chart_cards.append(
                    {
                        "id": f"{chart_id}-{index}",
                        "type": chart_type,
                        "title": title,
                        "subtitle": chart_subtitle,
                        "data": data,
                        "suffix": suffix,
                    }
                )
        if not chart_cards:
            no_data_notice = True

    return render_page(
        page_title,
        CHARTS_TEMPLATE,
        page_title=page_title,
        subtitle=subtitle,
        day_titles=get_all_day_titles(),
        selected_day=day,
        selected_date=selected_date,
        date_options=date_options,
        date_labels=date_labels,
        exercise_options=get_exercises_for_day(day) if day else [],
        selected_exercises=selected_exercises,
        chart_cards=chart_cards,
        chart_cards_json=json.dumps(chart_cards),
        no_data_notice=no_data_notice,
        clear_url=url_for(clear_endpoint),
    )


@app.route("/")
def index():
    if current_user():
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember_device"))

        user = User.query.filter_by(username=username).first()
        if not user or not check_password_hash(user.password_hash, password):
            flash("Incorrect username or password.")
            return render_page("Login", LOGIN_TEMPLATE, username=username)

        session.clear()
        session["user_id"] = user.id
        session.permanent = remember
        return redirect(url_for("dashboard"))

    return render_page("Login", LOGIN_TEMPLATE, username="")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user():
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if username not in ALLOWED_USERS:
            flash("Only Josh.S and Harry.M are enabled in this version.")
            return redirect(url_for("signup"))

        existing = User.query.filter_by(username=username).first()
        if existing:
            flash("That account already exists. Log in instead.")
            return redirect(url_for("login"))

        db.session.add(
            User(
                username=username,
                display_name=ALLOWED_USERS[username]["display_name"],
                password_hash=generate_password_hash(password),
            )
        )
        db.session.commit()
        flash("Account created. You can log in now.")
        return redirect(url_for("login"))

    return render_page(
        "Sign Up",
        SIGNUP_TEMPLATE,
        allowed_usernames=sorted(ALLOWED_USERS.keys()),
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/toggle-test-mode", methods=["POST"])
@login_required
def toggle_test_mode():
    set_setting("test_mode", "0" if get_test_mode() else "1")
    flash(f"Test mode turned {'on' if get_test_mode() else 'off'}.")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    sessions = get_all_user_sessions(user)
    latest = sessions[0] if sessions else None
    momentum_text = "No workouts saved yet. Start your first session and build momentum."
    if latest:
        momentum_text = (
            f"Your last workout logged {len(latest['exercises'])} exercises. "
            "Keep the streak moving with another focused session."
        )
    return render_page(
        "Dashboard",
        DASHBOARD_TEMPLATE,
        user=user,
        today_text=format_date(today_uk()),
        session_count=len(sessions),
        template_count=len(get_template_map()),
        latest_title=latest["title"] if latest else "Ready to start",
        summary=latest_session_summary(user),
        momentum_text=momentum_text,
    )


@app.route("/compare")
@login_required
def compare_page():
    selected_day = request.args.get("day", "").strip()
    selected_exercises = request.args.getlist("exercises")
    selected_date = request.args.get("selected_date", "").strip()
    users = User.query.filter(User.username.in_(ALLOWED_USERS.keys())).all()
    users = sorted(users, key=lambda item: item.display_name)
    return render_chart_page(
        "Compare",
        "Compare rep-weighted average load, session changes, and normalized progress across both users.",
        selected_day,
        selected_exercises,
        users,
        "compare_page",
        selected_date,
    )


@app.route("/data")
@login_required
def data_page():
    selected_day = request.args.get("day", "").strip()
    selected_exercises = request.args.getlist("exercises")
    selected_date = request.args.get("selected_date", "").strip()
    return render_chart_page(
        "Data",
        f"Explore rep-weighted load, session changes, and normalized progress for {current_user().display_name}.",
        selected_day,
        selected_exercises,
        [current_user()],
        "data_page",
        selected_date,
    )


@app.route("/session/new", methods=["GET", "POST"])
@login_required
def new_session():
    user = current_user()
    if request.method == "POST":
        preset_title = request.form.get("preset_title", "").strip()
        custom_title = request.form.get("custom_title", "").strip()
        title = custom_title or preset_title
        date_raw = request.form.get("workout_date", "").strip()
        notes = request.form.get("notes", "").strip()

        if not title:
            flash("Choose a workout day or enter a custom title.")
            return redirect(url_for("new_session"))

        try:
            workout_date = parse_date(date_raw)
        except ValueError:
            flash("Choose a valid workout date.")
            return redirect(url_for("new_session"))

        try:
            cleaned_exercises = validate_workout_payload(request.form.get("payload", "[]"))
        except ValueError as exc:
            flash(str(exc))
            return redirect(url_for("new_session"))

        workout_session = WorkoutSession(user=user, title=title, workout_date=workout_date, notes=notes)
        db.session.add(workout_session)
        db.session.flush()
        apply_session_payload(workout_session, cleaned_exercises, title, workout_date, notes)
        db.session.commit()
        submit_action = request.form.get("submit_action", "save")
        flash("Workout saved." if submit_action == "save" else "Workout finished.")
        return redirect(
            url_for("session_detail", session_id=workout_session.id)
            if submit_action == "save"
            else url_for("history")
        )

    selected_day = request.args.get("day", "").strip()
    custom_title = request.args.get("custom_title", "").strip()
    editor_mode = request.args.get("mode") == "editor" or bool(selected_day or custom_title)
    if not editor_mode:
        return render_page(
            "Start New Session",
            START_SESSION_TEMPLATE,
            template_titles=sorted(get_template_map().keys()),
        )

    initial_exercises = []
    source_names = get_template_map().get(selected_day, [])
    if custom_title and custom_title in get_template_map():
        source_names = get_template_map()[custom_title]
        selected_day = custom_title
        custom_title = ""
    if source_names:
        initial_exercises = [{"name": name, "sets": [{"weight": "", "reps": ""}]} for name in source_names]
    return render_page(
        "Start New Session",
        SESSION_FORM_TEMPLATE,
        page_title="Start New Session",
        template_titles=sorted(get_template_map().keys()),
        selected_template=selected_day,
        custom_title=custom_title,
        workout_date=format_date_input(today_uk()),
        notes="",
        today_input=format_date_input(today_uk()),
        existing_exercises_json=json.dumps(initial_exercises),
        templates_json=json.dumps(get_template_map()),
        last_session_json=json.dumps(get_last_exercise_map(user)),
    )


@app.route("/session/<session_id>/edit", methods=["GET", "POST"])
@login_required
def edit_session(session_id):
    user = current_user()
    if str(session_id).startswith("demo-"):
        flash("Demo sessions cannot be edited.")
        return redirect(url_for("session_detail", session_id=session_id))

    workout_session = WorkoutSession.query.filter_by(
        id=session_id, user_id=user.id
    ).first_or_404()

    if request.method == "POST":
        preset_title = request.form.get("preset_title", "").strip()
        custom_title = request.form.get("custom_title", "").strip()
        title = custom_title or preset_title
        date_raw = request.form.get("workout_date", "").strip()
        notes = request.form.get("notes", "").strip()

        if not title:
            flash("Choose a workout day or enter a custom title.")
            return redirect(url_for("edit_session", session_id=session_id))

        try:
            workout_date = parse_date(date_raw)
        except ValueError:
            flash("Choose a valid workout date.")
            return redirect(url_for("edit_session", session_id=session_id))

        try:
            cleaned_exercises = validate_workout_payload(request.form.get("payload", "[]"))
        except ValueError as exc:
            flash(str(exc))
            return redirect(url_for("edit_session", session_id=session_id))

        apply_session_payload(workout_session, cleaned_exercises, title, workout_date, notes)
        db.session.commit()
        submit_action = request.form.get("submit_action", "save")
        flash("Workout updated." if submit_action == "save" else "Workout finished.")
        return redirect(
            url_for("session_detail", session_id=session_id)
            if submit_action == "save"
            else url_for("history")
        )

    serialized = serialize_workout_session(workout_session)
    return render_page(
        "Edit Workout",
        SESSION_FORM_TEMPLATE,
        page_title="Edit Workout",
        template_titles=sorted(get_template_map().keys()),
        selected_template=workout_session.title if workout_session.title in get_template_map() else "",
        custom_title="" if workout_session.title in get_template_map() else workout_session.title,
        workout_date=format_date_input(workout_session.workout_date),
        notes=workout_session.notes or "",
        today_input=format_date_input(today_uk()),
        existing_exercises_json=json.dumps(serialized["exercises"]),
        templates_json=json.dumps(get_template_map()),
        last_session_json=json.dumps(get_last_exercise_map(user)),
    )


@app.route("/history")
@login_required
def history():
    sessions = []
    for workout in get_all_user_sessions(current_user()):
        sessions.append(
            {
                "id": workout["id"],
                "title": workout["title"],
                "display_date": format_date(parse_date(workout["date"])),
                "exercise_count": len(workout["exercises"]),
                "is_demo": workout.get("is_demo", False),
            }
        )
    return render_page("History", HISTORY_TEMPLATE, sessions=sessions)


@app.route("/session/<session_id>")
@login_required
def session_detail(session_id):
    workout = get_session_for_user(current_user(), session_id)
    if not workout:
        flash("Workout not found.")
        return redirect(url_for("history"))
    workout["display_date"] = format_date(parse_date(workout["date"]))
    return render_page("Workout Detail", SESSION_DETAIL_TEMPLATE, workout=workout)


@app.route("/session/<session_id>/delete", methods=["POST"])
@login_required
def delete_session(session_id):
    if str(session_id).startswith("demo-"):
        flash("Demo sessions cannot be deleted.")
        return redirect(url_for("history"))

    workout_session = WorkoutSession.query.filter_by(
        id=session_id, user_id=current_user().id
    ).first_or_404()
    db.session.delete(workout_session)
    db.session.commit()
    flash("Workout deleted.")
    return redirect(url_for("history"))


@app.route("/templates", methods=["GET", "POST"])
@login_required
def templates_page():
    scroll_position = request.args.get("scroll", "")
    if request.method == "POST":
        action = request.form.get("action", "")
        template_id = request.form.get("template_id", type=int)
        exercise_id = request.form.get("exercise_id", type=int)
        scroll_position = request.form.get("scroll_position", "")

        if action == "add_day":
            title = request.form.get("title", "").strip()
            if not title:
                flash("Enter a workout day name.")
            elif WorkoutTemplate.query.filter_by(title=title).first():
                flash("That workout day already exists.")
            else:
                db.session.add(WorkoutTemplate(title=title))
                db.session.commit()
                flash("Workout day added.")

        elif action == "rename_day":
            title = request.form.get("title", "").strip()
            template = db.session.get(WorkoutTemplate, template_id)
            if not template or not title:
                flash("Enter a valid workout day name.")
            elif WorkoutTemplate.query.filter(WorkoutTemplate.title == title, WorkoutTemplate.id != template.id).first():
                flash("That workout day name already exists.")
            else:
                template.title = title
                db.session.commit()
                flash("Workout day renamed.")

        elif action == "delete_day":
            template = db.session.get(WorkoutTemplate, template_id)
            if template:
                db.session.delete(template)
                db.session.commit()
                flash("Workout day deleted.")

        elif action == "add_exercise":
            template = db.session.get(WorkoutTemplate, template_id)
            name = request.form.get("name", "").strip()
            if template and name:
                position = len(template.exercises)
                db.session.add(TemplateExercise(template=template, name=name, position=position))
                db.session.commit()
                flash("Exercise added.")
            else:
                flash("Enter an exercise name.")

        elif action == "rename_exercise":
            exercise = db.session.get(TemplateExercise, exercise_id)
            name = request.form.get("name", "").strip()
            if exercise and name:
                exercise.name = name
                db.session.commit()
                flash("Exercise renamed.")
            else:
                flash("Enter a valid exercise name.")

        elif action == "delete_exercise":
            exercise = db.session.get(TemplateExercise, exercise_id)
            if exercise:
                template = exercise.template
                db.session.delete(exercise)
                db.session.flush()
                for index, item in enumerate(template.exercises):
                    item.position = index
                db.session.commit()
                flash("Exercise deleted.")

        elif action == "move_exercise":
            exercise = db.session.get(TemplateExercise, exercise_id)
            direction = request.form.get("direction", "")
            if exercise:
                template = exercise.template
                exercises = list(template.exercises)
                current_index = exercises.index(exercise)
                new_index = current_index - 1 if direction == "up" else current_index + 1
                if 0 <= new_index < len(exercises):
                    exercises[current_index], exercises[new_index] = exercises[new_index], exercises[current_index]
                    for index, item in enumerate(exercises):
                        item.position = index
                    db.session.commit()
                    flash("Exercise moved.")

        return redirect(url_for("templates_page", scroll=scroll_position))

    return render_page(
        "Templates",
        TEMPLATES_TEMPLATE,
        templates=get_template_objects(),
        scroll_position=scroll_position,
    )


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5001"))
    app.run(debug=True, port=port)
