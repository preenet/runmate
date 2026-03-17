#!/usr/bin/env python3
"""Parse Apple Watch .fit files from HealthFit exporter into structured JSON."""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import fitparse

SKILL_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = SKILL_DIR / "data"
DEFAULT_FIT_DIR = Path.home() / "Dropbox" / "apps" / "HealthFitExporter"

FILENAME_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})-(\d{6})-(.+)-(.+)\.fit$"
)


def parse_filename(filename):
    """Extract date, time, type, source from HealthFit filename."""
    m = FILENAME_RE.match(filename)
    if not m:
        return None
    date_str, time_str, workout_type, source = m.groups()
    return {
        "date": date_str,
        "time": f"{time_str[:2]}:{time_str[2:4]}",
        "type": workout_type,
        "source": source,
    }


def parse_fit_file(filepath):
    """Parse a single .fit file and return workout dict."""
    filename = os.path.basename(filepath)
    meta = parse_filename(filename)
    if not meta:
        return None

    workout = {
        "id": f"{meta['date']}-{filename.split('-')[3]}",
        "filename": filename,
        "date": meta["date"],
        "time": meta["time"],
        "type": meta["type"],
        "source": meta["source"],
        "duration_min": None,
        "distance_km": None,
        "pace_min_per_km": None,
        "avg_heart_rate": None,
        "max_heart_rate": None,
        "min_heart_rate": None,
        "avg_cadence_spm": None,
        "avg_power": None,
        "total_ascent_m": None,
        "total_descent_m": None,
        "calories": None,
        "avg_speed_kmh": None,
        "max_speed_kmh": None,
        "avg_temperature_c": None,
        "is_indoor": None,
        "laps": [],
    }

    try:
        fitfile = fitparse.FitFile(str(filepath))

        # Parse session data
        for msg in fitfile.get_messages("session"):
            fields = {f.name: f.value for f in msg.fields}

            if fields.get("total_elapsed_time"):
                workout["duration_min"] = round(fields["total_elapsed_time"] / 60, 2)

            if fields.get("total_distance"):
                dist_km = fields["total_distance"] / 1000
                workout["distance_km"] = round(dist_km, 2)

            if fields.get("enhanced_avg_speed") or fields.get("avg_speed"):
                speed_ms = fields.get("enhanced_avg_speed") or fields.get("avg_speed")
                if speed_ms and speed_ms > 0:
                    workout["avg_speed_kmh"] = round(speed_ms * 3.6, 2)
                    workout["pace_min_per_km"] = round(1000 / speed_ms / 60, 2)

            if fields.get("enhanced_max_speed") or fields.get("max_speed"):
                max_ms = fields.get("enhanced_max_speed") or fields.get("max_speed")
                if max_ms:
                    workout["max_speed_kmh"] = round(max_ms * 3.6, 2)

            workout["avg_heart_rate"] = fields.get("avg_heart_rate")
            workout["max_heart_rate"] = fields.get("max_heart_rate")
            workout["min_heart_rate"] = fields.get("min_heart_rate")
            workout["calories"] = fields.get("total_calories")
            workout["avg_temperature_c"] = fields.get("avg_temperature")
            workout["total_ascent_m"] = fields.get("total_ascent")
            workout["total_descent_m"] = fields.get("total_descent")

            # Cadence: Apple Watch reports strides/min, multiply by 2 for steps/min
            if fields.get("avg_running_cadence"):
                workout["avg_cadence_spm"] = fields["avg_running_cadence"] * 2

            workout["avg_power"] = fields.get("avg_power")

            sub_sport = fields.get("sub_sport", "")
            workout["is_indoor"] = "indoor" in str(sub_sport).lower() if sub_sport else "Indoor" in meta["type"]

        # Parse laps
        fitfile = fitparse.FitFile(str(filepath))
        for msg in fitfile.get_messages("lap"):
            fields = {f.name: f.value for f in msg.fields}
            lap = {}

            if fields.get("total_distance"):
                lap["distance_km"] = round(fields["total_distance"] / 1000, 2)
            if fields.get("total_elapsed_time"):
                lap["duration_min"] = round(fields["total_elapsed_time"] / 60, 2)
            if fields.get("enhanced_avg_speed") or fields.get("avg_speed"):
                speed = fields.get("enhanced_avg_speed") or fields.get("avg_speed")
                if speed and speed > 0:
                    lap["pace_min_per_km"] = round(1000 / speed / 60, 2)
            lap["avg_hr"] = fields.get("avg_heart_rate")
            lap["max_hr"] = fields.get("max_heart_rate")
            lap["calories"] = fields.get("total_calories")

            if lap:
                workout["laps"].append(lap)

    except Exception as e:
        print(f"  Warning: failed to parse {filename}: {e}", file=sys.stderr)
        return None

    return workout


def load_json(path, default=None):
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return default if default is not None else {}


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def format_pace(decimal_min):
    """Convert decimal minutes (e.g. 6.35) to MM:SS string."""
    if not decimal_min:
        return "N/A"
    mins = int(decimal_min)
    secs = int((decimal_min - mins) * 60)
    return f"{mins}:{secs:02d}"


def compute_aggregates(workouts):
    """Compute weekly, monthly stats, PRs, and trends from all workouts."""
    if not workouts:
        return {}

    now = datetime.now()

    # Sort by date
    sorted_workouts = sorted(workouts, key=lambda w: w["date"])

    # Personal records
    prs = {}
    for w in sorted_workouts:
        dist = w.get("distance_km") or 0
        pace = w.get("pace_min_per_km")
        dur = w.get("duration_min") or 0

        # Fastest 5K (must have run at least 4.8km)
        if dist >= 4.8 and pace:
            if "fastest_5k_pace" not in prs or pace < prs["fastest_5k_pace"]["value"]:
                prs["fastest_5k_pace"] = {"value": pace, "formatted": format_pace(pace), "date": w["date"], "workout_id": w["id"]}

        # Fastest 10K (must have run at least 9.5km)
        if dist >= 9.5 and pace:
            if "fastest_10k_pace" not in prs or pace < prs["fastest_10k_pace"]["value"]:
                prs["fastest_10k_pace"] = {"value": pace, "formatted": format_pace(pace), "date": w["date"], "workout_id": w["id"]}

        # Longest run
        if dist > 0:
            if "longest_run_km" not in prs or dist > prs["longest_run_km"]["value"]:
                prs["longest_run_km"] = {"value": dist, "date": w["date"], "workout_id": w["id"]}

        # Longest duration
        if dur > 0:
            if "longest_duration_min" not in prs or dur > prs["longest_duration_min"]["value"]:
                prs["longest_duration_min"] = {"value": dur, "date": w["date"], "workout_id": w["id"]}

    # Weekly aggregates
    weekly = defaultdict(lambda: {"runs": 0, "total_km": 0, "total_min": 0, "paces": [], "hrs": [], "types": defaultdict(int)})
    for w in sorted_workouts:
        d = datetime.strptime(w["date"], "%Y-%m-%d")
        iso_year, iso_week, _ = d.isocalendar()
        week_key = f"{iso_year}-W{iso_week:02d}"
        week_start = (d - timedelta(days=d.weekday())).strftime("%Y-%m-%d")

        wk = weekly[week_key]
        wk["week"] = week_key
        wk["start_date"] = week_start
        wk["runs"] += 1
        wk["total_km"] += w.get("distance_km") or 0
        wk["total_min"] += w.get("duration_min") or 0
        if w.get("pace_min_per_km"):
            wk["paces"].append(w["pace_min_per_km"])
        if w.get("avg_heart_rate"):
            wk["hrs"].append(w["avg_heart_rate"])
        wk["types"][w["type"]] += 1

    weekly_list = []
    for wk in sorted(weekly.values(), key=lambda x: x["week"]):
        entry = {
            "week": wk["week"],
            "start_date": wk["start_date"],
            "runs": wk["runs"],
            "total_km": round(wk["total_km"], 2),
            "total_min": round(wk["total_min"], 1),
            "avg_pace": round(sum(wk["paces"]) / len(wk["paces"]), 2) if wk["paces"] else None,
            "avg_pace_formatted": format_pace(round(sum(wk["paces"]) / len(wk["paces"]), 2)) if wk["paces"] else "N/A",
            "avg_hr": round(sum(wk["hrs"]) / len(wk["hrs"])) if wk["hrs"] else None,
            "types": dict(wk["types"]),
        }
        weekly_list.append(entry)

    # Monthly aggregates
    monthly = defaultdict(lambda: {"runs": 0, "total_km": 0, "total_min": 0, "paces": [], "hrs": []})
    for w in sorted_workouts:
        month_key = w["date"][:7]
        mo = monthly[month_key]
        mo["month"] = month_key
        mo["runs"] += 1
        mo["total_km"] += w.get("distance_km") or 0
        mo["total_min"] += w.get("duration_min") or 0
        if w.get("pace_min_per_km"):
            mo["paces"].append(w["pace_min_per_km"])
        if w.get("avg_heart_rate"):
            mo["hrs"].append(w["avg_heart_rate"])

    monthly_list = []
    for mo in sorted(monthly.values(), key=lambda x: x["month"]):
        entry = {
            "month": mo["month"],
            "runs": mo["runs"],
            "total_km": round(mo["total_km"], 2),
            "total_min": round(mo["total_min"], 1),
            "avg_pace": round(sum(mo["paces"]) / len(mo["paces"]), 2) if mo["paces"] else None,
            "avg_pace_formatted": format_pace(round(sum(mo["paces"]) / len(mo["paces"]), 2)) if mo["paces"] else "N/A",
            "avg_hr": round(sum(mo["hrs"]) / len(mo["hrs"])) if mo["hrs"] else None,
        }
        monthly_list.append(entry)

    # Trends (last 4 weeks vs previous 4 weeks)
    recent_4 = weekly_list[-4:] if len(weekly_list) >= 4 else weekly_list
    prev_4 = weekly_list[-8:-4] if len(weekly_list) >= 8 else []

    recent_avg_km = sum(w["total_km"] for w in recent_4) / len(recent_4) if recent_4 else 0
    recent_avg_runs = sum(w["runs"] for w in recent_4) / len(recent_4) if recent_4 else 0
    recent_avg_pace = sum(w["avg_pace"] for w in recent_4 if w["avg_pace"]) / len([w for w in recent_4 if w["avg_pace"]]) if any(w["avg_pace"] for w in recent_4) else None

    prev_avg_pace = None
    if prev_4:
        paces = [w["avg_pace"] for w in prev_4 if w["avg_pace"]]
        if paces:
            prev_avg_pace = sum(paces) / len(paces)

    pace_trend = "not enough data"
    if recent_avg_pace and prev_avg_pace:
        diff = prev_avg_pace - recent_avg_pace  # lower pace = faster
        if diff > 0.1:
            pace_trend = "improving"
        elif diff < -0.1:
            pace_trend = "declining"
        else:
            pace_trend = "stable"

    # Consistency: weeks with at least 1 run out of last 12 weeks
    last_12 = weekly_list[-12:] if len(weekly_list) >= 12 else weekly_list
    active_weeks = sum(1 for w in last_12 if w["runs"] > 0)
    consistency_pct = round(active_weeks / len(last_12) * 100, 1) if last_12 else 0

    # Current streak
    last_run_date = sorted_workouts[-1]["date"] if sorted_workouts else None
    days_since = (now - datetime.strptime(last_run_date, "%Y-%m-%d")).days if last_run_date else None

    trends = {
        "last_4_weeks": {
            "avg_weekly_km": round(recent_avg_km, 1),
            "avg_weekly_runs": round(recent_avg_runs, 1),
            "avg_pace": recent_avg_pace,
            "avg_pace_formatted": format_pace(round(recent_avg_pace, 2)) if recent_avg_pace else "N/A",
            "pace_trend": pace_trend,
        },
        "consistency_pct": consistency_pct,
        "last_run_date": last_run_date,
        "days_since_last_run": days_since,
    }

    return {
        "generated": now.isoformat(),
        "total_workouts": len(workouts),
        "personal_records": prs,
        "weekly": weekly_list,
        "monthly": monthly_list,
        "trends": trends,
    }


def print_stats(workouts, aggregates):
    """Print human-readable summary for Discord/Miku."""
    if not workouts:
        print("No workouts found.")
        return

    agg = aggregates
    trends = agg.get("trends", {})
    prs = agg.get("personal_records", {})
    last = workouts[-1]

    print(f"Running Summary ({agg['total_workouts']} workouts)")
    print(f"{'=' * 40}")

    print(f"\nLast run: {last['date']} — {last['type']}")
    print(f"  Distance: {last.get('distance_km', 'N/A')} km")
    print(f"  Duration: {last.get('duration_min', 'N/A')} min")
    print(f"  Pace: {format_pace(last.get('pace_min_per_km'))} /km")
    print(f"  Avg HR: {last.get('avg_heart_rate', 'N/A')} bpm")

    l4 = trends.get("last_4_weeks", {})
    print(f"\nLast 4 weeks:")
    print(f"  Avg weekly: {l4.get('avg_weekly_km', 0)} km / {l4.get('avg_weekly_runs', 0)} runs")
    print(f"  Avg pace: {l4.get('avg_pace_formatted', 'N/A')} /km")
    print(f"  Trend: {l4.get('pace_trend', 'N/A')}")
    print(f"  Consistency: {trends.get('consistency_pct', 0)}%")

    if prs:
        print(f"\nPRs:")
        if "fastest_5k_pace" in prs:
            print(f"  5K: {prs['fastest_5k_pace']['formatted']} /km ({prs['fastest_5k_pace']['date']})")
        if "fastest_10k_pace" in prs:
            print(f"  10K: {prs['fastest_10k_pace']['formatted']} /km ({prs['fastest_10k_pace']['date']})")
        if "longest_run_km" in prs:
            print(f"  Longest: {prs['longest_run_km']['value']} km ({prs['longest_run_km']['date']})")


def main():
    parser = argparse.ArgumentParser(description="Parse .fit files into running data")
    parser.add_argument("--full", action="store_true", help="Re-parse all files (ignore processed.json)")
    parser.add_argument("--stats", action="store_true", help="Print summary stats to stdout")
    parser.add_argument("--fit-dir", default=str(DEFAULT_FIT_DIR), help="Path to .fit files directory")
    args = parser.parse_args()

    fit_dir = Path(args.fit_dir)
    if not fit_dir.exists():
        print(f"Error: {fit_dir} does not exist", file=sys.stderr)
        sys.exit(1)

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    workouts_path = DATA_DIR / "workouts.json"
    aggregates_path = DATA_DIR / "aggregates.json"
    processed_path = DATA_DIR / "processed.json"

    # Load existing data
    existing = load_json(workouts_path, {"workouts": []})
    processed = load_json(processed_path, {"files": [], "last_run": None})

    # Find all running .fit files
    all_files = sorted([
        f for f in os.listdir(fit_dir)
        if f.endswith(".fit") and "Running" in f
    ])

    if args.full:
        to_process = all_files
        existing["workouts"] = []
        processed["files"] = []
    else:
        processed_set = set(processed.get("files", []))
        to_process = [f for f in all_files if f not in processed_set]

    if args.stats and not to_process:
        # Just print stats from existing data
        agg = load_json(aggregates_path, {})
        print_stats(existing.get("workouts", []), agg)
        return

    # Parse new files
    new_count = 0
    for i, filename in enumerate(to_process):
        filepath = fit_dir / filename
        workout = parse_fit_file(filepath)
        if workout:
            existing["workouts"].append(workout)
            processed["files"].append(filename)
            new_count += 1

        if (i + 1) % 50 == 0:
            print(f"  Parsed {i + 1}/{len(to_process)} files...", file=sys.stderr)

    if new_count > 0:
        # Sort workouts by date
        existing["workouts"].sort(key=lambda w: w["date"] + w["time"])

        # Compute aggregates
        aggregates = compute_aggregates(existing["workouts"])

        # Save
        save_json(workouts_path, existing)
        save_json(aggregates_path, aggregates)

    processed["last_run"] = datetime.now().isoformat()
    save_json(processed_path, processed)

    print(f"Processed {new_count} new workouts. Total: {len(existing['workouts'])}")

    if args.stats:
        print()
        agg = load_json(aggregates_path, {})
        print_stats(existing["workouts"], agg)


if __name__ == "__main__":
    main()
