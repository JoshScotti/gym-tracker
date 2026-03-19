import json
from pathlib import Path

from app import (
    Exercise,
    TemplateExercise,
    User,
    WorkoutSession,
    WorkoutSet,
    WorkoutTemplate,
    app,
    db,
    parse_date,
)


LEGACY_FILE = Path(__file__).with_name("gym_data.json")


def session_signature(title, workout_date, notes, exercises):
    normalized_exercises = []
    for exercise in exercises:
        normalized_exercises.append(
            (
                exercise["name"].strip(),
                tuple(
                    (
                        str(item.get("weight", "")).strip(),
                        str(item.get("reps", "")).strip(),
                    )
                    for item in exercise.get("sets", [])
                ),
            )
        )
    return (
        title.strip(),
        workout_date.isoformat(),
        (notes or "").strip(),
        tuple(normalized_exercises),
    )


def existing_signatures(user):
    signatures = set()
    for workout in user.workout_sessions:
        exercises = []
        for exercise in workout.exercises:
            exercises.append(
                {
                    "name": exercise.name,
                    "sets": [
                        {"weight": str(workout_set.weight), "reps": str(workout_set.reps)}
                        for workout_set in exercise.sets
                    ],
                }
            )
        signatures.add(
            session_signature(
                workout.title,
                workout.workout_date,
                workout.notes or "",
                exercises,
            )
        )
    return signatures


def upsert_templates(template_map):
    for title, exercise_names in template_map.items():
        template = WorkoutTemplate.query.filter_by(title=title).first()
        if not template:
            template = WorkoutTemplate(title=title)
            db.session.add(template)
            db.session.flush()

        existing_names = [exercise.name for exercise in sorted(template.exercises, key=lambda item: item.position)]
        if existing_names == exercise_names:
            continue

        for exercise in list(template.exercises):
            db.session.delete(exercise)
        db.session.flush()

        for index, exercise_name in enumerate(exercise_names):
            db.session.add(
                TemplateExercise(
                    template=template,
                    name=exercise_name,
                    position=index,
                )
            )


def import_sessions(user_name, sessions):
    user = User.query.filter_by(display_name=user_name).first()
    if not user:
        print(f"Skipping {user_name}: no matching web user found.")
        return 0

    known_signatures = existing_signatures(user)
    imported = 0

    for session in sessions:
        exercises = session.get("exercises", [])
        signature = session_signature(
            session.get("title", ""),
            parse_date(session.get("date", "")),
            session.get("notes", ""),
            exercises,
        )
        if signature in known_signatures:
            continue

        workout = WorkoutSession(
            user=user,
            title=session.get("title", "").strip() or "Workout",
            workout_date=parse_date(session.get("date", "")),
            notes=session.get("notes", "").strip(),
        )
        db.session.add(workout)
        db.session.flush()

        for exercise_index, exercise_data in enumerate(exercises):
            exercise = Exercise(
                workout_session=workout,
                name=exercise_data.get("name", "").strip() or f"Exercise {exercise_index + 1}",
                position=exercise_index,
            )
            db.session.add(exercise)
            db.session.flush()

            for set_index, set_data in enumerate(exercise_data.get("sets", []), start=1):
                weight = float(set_data.get("weight") or 0)
                reps = int(set_data.get("reps") or 0)
                db.session.add(
                    WorkoutSet(
                        exercise=exercise,
                        set_number=set_index,
                        weight=weight,
                        reps=reps,
                    )
                )

        imported += 1
        known_signatures.add(signature)

    return imported


def main():
    if not LEGACY_FILE.exists():
        print("No gym_data.json file found.")
        return

    with LEGACY_FILE.open("r", encoding="utf-8") as file:
        legacy_data = json.load(file)

    template_map = legacy_data.get("templates", {})
    user_sessions = legacy_data.get("user_sessions", {})

    with app.app_context():
        upsert_templates(template_map)
        total_imported = 0
        for user_name, sessions in user_sessions.items():
            imported = import_sessions(user_name, sessions)
            total_imported += imported
            print(f"{user_name}: imported {imported} sessions")
        db.session.commit()
        print(f"Done. Imported {total_imported} total sessions.")


if __name__ == "__main__":
    main()
