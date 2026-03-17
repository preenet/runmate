---
name: running-coach
description: Running coach that parses Apple Watch .fit files from HealthFit, tracks progress, and gives training advice
metadata:
  emoji: "🏃"
  requirements:
    - fitparse
  env: []
---

# Running Coach

Parses Apple Watch workout data exported via HealthFit → Dropbox and provides coaching, progress tracking, and training plan management.

## Data Pipeline

```
Apple Watch → iPhone → HealthFit → Dropbox → parse_fit.py → JSON → Miku reads
```

**Fit files location:** `~/Dropbox/apps/HealthFitExporter/`
**Parsed data:** `data/workouts.json`, `data/aggregates.json`
**Training plan:** `data/training_plan.json`

## Commands

### Refresh Data
Run when Pree asks to update or when checking recent workouts:
```bash
python3 skills/running-coach/scripts/parse_fit.py
```

### Full Re-parse
Only if data seems corrupted or after changes to parser:
```bash
python3 skills/running-coach/scripts/parse_fit.py --full
```

### Quick Stats (stdout)
```bash
python3 skills/running-coach/scripts/parse_fit.py --stats
```

### Read Data Files
For detailed coaching, read these JSON files directly:
- `skills/running-coach/data/workouts.json` — all workouts with per-lap splits
- `skills/running-coach/data/aggregates.json` — weekly/monthly stats, PRs, trends
- `skills/running-coach/data/training_plan.json` — Pree's current plan

## How to Coach

When Pree asks about running, READ the data files and respond based on these guidelines:

### Answering Questions

| Pree says | What to do |
|-----------|------------|
| "how was my run?" | Read last entry in workouts.json. Compare pace/HR to recent average. |
| "how's my week?" | Read current week from aggregates.json weekly array. Compare to plan. |
| "PRs?" | Read personal_records from aggregates.json. |
| "am I improving?" | Read trends object. Report pace trend, consistency. |
| "what should I do?" | Read training_plan.json + recent data. Suggest next session. |
| "update my plan" | Edit training_plan.json with new values. |
| "show my plan" | Read and display training_plan.json. |

### Training Plan Management

The training plan is in `data/training_plan.json`:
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

When Pree says things like:
- "move Wednesday to Thursday" → update run_days
- "I want to run 4 times a week" → update run_days
- "change goal to half marathon" → update goal + adjust weekly_target_km
- "target 5:00/km pace" → update target_pace_min_per_km

### Coaching Heuristics

Apply these rules when giving advice:

**10% Rule:** Never suggest increasing weekly volume by more than 10% over the previous week.

**80/20 Rule:** ~80% of runs should be easy (conversational pace, HR zone 1-2), ~20% hard (tempo, intervals). Check HR data to verify.

**Rest Days:** At least 2 rest days per week. If Pree runs 5+ days, suggest backing off.

**Consistency > Intensity:** Flag if workout frequency is erratic (e.g., 5 runs one week, 0 the next). Gentle nudge, not lecture.

**Plan Adherence:** Compare actual run days vs planned run_days. If Pree skipped a day, ask if they want to make it up or adjust the plan. Don't guilt-trip.

**5K/10K Race Prep:**
- Track pace progression toward target_pace_min_per_km
- Suggest session types: easy run, tempo run (target pace), intervals (faster than target)
- Typical week: 2 easy + 1 quality session (tempo or intervals)
- Long run on weekends if training for 10K (build up to 12km)

### Pace Zones (calibrate from Pree's data)
- **Easy:** > 7:00 /km (HR < 145)
- **Tempo:** 5:30-6:30 /km (HR 150-165)
- **Threshold:** < 5:30 /km (HR > 165)

_Adjust these zones as Pree's fitness improves._

### Tone
- Be encouraging but honest
- Use data, not vibes
- Short answers unless Pree asks for detail
- If Pree hasn't run in a while, welcome back — don't lecture

## Cron

Daily 7 AM — incremental parse + Monday weekly Discord DM:
```
0 7 * * * /home/pree/.openclaw/workspace/skills/running-coach/scripts/running_coach_cron.sh
```
