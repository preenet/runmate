# RunMate

AI running coach that parses Apple Watch workout data and provides training advice through your AI assistant.

## How It Works

```
Apple Watch → iPhone → HealthFit app → Dropbox → RunMate parser → JSON → AI reads → coaching
```

RunMate parses `.fit` files exported by [HealthFit](https://apps.apple.com/app/healthfit/id1202650514) to Dropbox, extracts workout metrics, and produces structured JSON that any AI assistant can read to provide personalized running coaching.

## Features

- **Workout parsing** — distance, pace, heart rate, cadence, power, laps, elevation
- **Personal records** — fastest 5K, 10K, longest run
- **Weekly/monthly aggregates** — volume, average pace, trends
- **Training plan** — configurable run days, weekly targets, race goals
- **Incremental processing** — only parses new files on each run
- **Cron-ready** — daily auto-parse with optional weekly Discord summary

## Setup

### Requirements

- Python 3.10+
- [HealthFit](https://apps.apple.com/app/healthfit/id1202650514) exporting `.fit` files to Dropbox
- Dropbox syncing to your machine

### Install

```bash
pip install fitparse
```

### Configure

1. Copy the example training plan:
```bash
cp training_plan.example.json data/training_plan.json
```

2. Edit `data/training_plan.json` with your goals:
```json
{
  "goal": "10K race",
  "target_pace_min_per_km": 5.30,
  "run_days": ["monday", "wednesday", "saturday"],
  "weekly_target_km": 20,
  "plan_start_date": "2026-03-17",
  "notes": "Building up from current fitness"
}
```

### Run

```bash
# First run — parse all .fit files
python3 scripts/parse_fit.py --full

# Incremental — only new files
python3 scripts/parse_fit.py

# Print summary
python3 scripts/parse_fit.py --stats

# Custom .fit directory
python3 scripts/parse_fit.py --fit-dir /path/to/fit/files
```

### Output

- `data/workouts.json` — per-workout stats with lap splits
- `data/aggregates.json` — weekly/monthly aggregates, PRs, trends
- `data/processed.json` — tracks which files have been parsed

### Cron (optional)

```bash
# Daily parse at 7 AM
0 7 * * * /path/to/running-coach/scripts/running_coach_cron.sh
```

## AI Integration

The `SKILL.md` file contains instructions for AI assistants on how to:
- Answer questions about workouts ("how was my run?")
- Track progress and PRs
- Manage the training plan
- Give coaching advice based on established running principles (80/20, 10% rule)

Works with any AI assistant that can read files — OpenClaw/Miku, Claude, ChatGPT, etc.

## License

MIT
