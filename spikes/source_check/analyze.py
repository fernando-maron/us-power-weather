"""Source check, part 2: compare the saved snapshots and answer our questions.

THROWAWAY SPIKE. Reads spikes/source_check/data/<snapshot>/*.json (written by
poll.py) and prints:
  1. Failures: which calls failed, and how often.
  2. EIA lateness: how old is the newest hour at the time we fetch it?
  3. EIA gaps: are there missing hours inside a series?
  4. EIA revisions: do hours we already saw change value in later snapshots?
  5. Open-Meteo archive lateness: where do the real values stop and the nulls start?
  6. Archive vs forecast: do both APIs give the same temperature for the same hour?

Run it from the project root:
    uv run python spikes/source_check/analyze.py
"""

import json
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
AREAS = ["CISO", "ERCO", "NYIS", "FPL", "PJM"]


def parse_snapshot_time(folder: Path) -> datetime:
    """'2026-12-15T030001Z' -> datetime in UTC."""
    return datetime.strptime(folder.name, "%Y-%m-%dT%H%M%SZ").replace(tzinfo=UTC)


def parse_eia_period(period: str) -> datetime:
    """'2026-12-12T01' -> datetime in UTC (we check below that EIA really is UTC)."""
    return datetime.strptime(period, "%Y-%m-%dT%H").replace(tzinfo=UTC)


def parse_weather_time(text: str) -> datetime:
    """'2026-12-12T01:00' -> datetime in UTC (we asked Open-Meteo for timezone=UTC)."""
    return datetime.strptime(text, "%Y-%m-%dT%H:%M").replace(tzinfo=UTC)


def load(path: Path):
    return json.loads(path.read_text()) if path.exists() else None


def hours(delta: timedelta) -> float:
    return round(delta.total_seconds() / 3600, 1)


def summary(values: list[float]) -> str:
    if not values:
        return "no data"
    values = sorted(values)
    return f"min {values[0]}, median {values[len(values) // 2]}, max {values[-1]}"


def main() -> None:
    snapshots = sorted(p for p in DATA_DIR.iterdir() if p.is_dir())
    print(
        f"{len(snapshots)} snapshots, from {snapshots[0].name} to {snapshots[-1].name}\n"
    )

    # ------------------------------------------------------------------ 1
    print("1. FAILURES (a missing file means that call failed)")
    missing = defaultdict(int)
    for folder in snapshots:
        for name in ["eia"] + [
            f"{k}_{a}" for k in ("archive", "forecast") for a in AREAS
        ]:
            if not (folder / f"{name}.json").exists():
                missing[name] += 1
    if missing:
        for name, count in sorted(missing.items()):
            print(f"   {name}: failed in {count} of {len(snapshots)} snapshots")
    else:
        print("   none")

    # ------------------------------------------------------------------ 2, 3, 4
    # values[(area, type, period)] -> list of (snapshot time, value), oldest first
    values = defaultdict(list)
    lag_newest = defaultdict(
        list
    )  # (area, type) -> hours between fetch and newest period
    for folder in snapshots:
        eia = load(folder / "eia.json")
        if not eia:
            continue
        fetched = parse_snapshot_time(folder)
        newest = {}
        for row in eia["response"]["data"]:
            key = (row["respondent"], row["type"])
            period = parse_eia_period(row["period"])
            values[(*key, row["period"])].append((fetched, row["value"]))
            if key not in newest or period > newest[key]:
                newest[key] = period
        for key, period in newest.items():
            lag_newest[key].append(hours(fetched - period))

    print("\n2. EIA LATENESS: hours between the fetch and the newest hour we got")
    print("   (also tells us whether EIA 'period' is UTC: a plausible lag means yes)")
    for kind in ("D", "DF"):
        lags = [
            lag for (area, t), lst in lag_newest.items() if t == kind for lag in lst
        ]
        print(f"   type {kind}: {summary(lags)}")
    for area in AREAS:
        print(f"   {area}: D {summary(lag_newest.get((area, 'D'), []))}")

    print(
        "\n3. EIA GAPS: missing hours inside a series (latest snapshot with EIA data)"
    )
    last_eia = next((f for f in reversed(snapshots) if (f / "eia.json").exists()), None)
    if last_eia:
        series = defaultdict(set)
        for row in load(last_eia / "eia.json")["response"]["data"]:
            series[(row["respondent"], row["type"])].add(
                parse_eia_period(row["period"])
            )
        for key, periods in sorted(series.items()):
            first, last = min(periods), max(periods)
            expected = int((last - first).total_seconds() // 3600) + 1
            print(
                f"   {key[0]:5} {key[1]:3}: {len(periods)} hours, expected {expected}, "
                f"missing {expected - len(periods)}"
            )

    print(
        "\n4. EIA REVISIONS: the same hour with different values in different snapshots"
    )
    changed = []
    for (area, kind, period), seen in values.items():
        distinct = {v for _, v in seen}
        if len(distinct) > 1:
            changed.append((area, kind, period, seen))
    total = len(values)
    print(f"   {len(changed)} of {total} (area, type, hour) combinations changed value")
    by_type = defaultdict(int)
    for area, kind, *_ in changed:
        by_type[kind] += 1
    print(f"   by type: {dict(by_type)}")
    ages = []
    for area, kind, period, seen in changed:
        previous = seen[0][1]
        for fetched, value in seen[1:]:
            if value != previous:
                ages.append(hours(fetched - parse_eia_period(period)))
                previous = value
    print(f"   age of the hour when the change appeared (hours): {summary(ages)}")
    # For every pair of consecutive snapshots that both contain an hour, did the
    # value change? Group the pairs by the age of the hour at the later snapshot.
    buckets = [(0, 1), (1, 2), (2, 3), (3, 7), (7, 14), (14, 30), (30, 61)]
    compared = defaultdict(int)
    different = defaultdict(int)
    for (area, kind, period), seen in values.items():
        for (_, before), (fetched, after) in pairwise(seen):
            age_days = (fetched - parse_eia_period(period)).total_seconds() / 86400
            for low, high in buckets:
                if low <= age_days < high:
                    compared[(low, high)] += 1
                    different[(low, high)] += before != after
    print("   changes by age of the hour (consecutive snapshots compared):")
    for low, high in buckets:
        n = compared[(low, high)]
        share = f"{100 * different[(low, high)] / n:.2f}%" if n else "n/a"
        print(
            f"     {low:>2}-{high:<2} days old: {different[(low, high)]:>5} changed of {n:>6} ({share})"
        )
    for area, kind, period, seen in changed[:5]:
        trail = " -> ".join(f"{v}@{t:%d %H:%M}" for t, v in seen if True)
        print(f"   e.g. {area} {kind} {period}: {trail[:150]}")

    # ------------------------------------------------------------------ 5, 6
    print(
        "\n5. OPEN-METEO ARCHIVE LATENESS: hours between the fetch and the last real value"
    )
    lag_archive = defaultdict(list)
    for folder in snapshots:
        fetched = parse_snapshot_time(folder)
        for area in AREAS:
            data = load(folder / f"archive_{area}.json")
            if not data:
                continue
            real = [
                t
                for t, v in zip(
                    data["hourly"]["time"], data["hourly"]["temperature_2m"]
                )
                if v is not None
            ]
            if real:
                lag_archive[area].append(hours(fetched - parse_weather_time(real[-1])))
    for area in AREAS:
        print(f"   {area}: {summary(lag_archive[area])}")

    print(
        "\n6. ARCHIVE vs FORECAST temperature for the same hour (latest snapshot with both)"
    )
    for folder in reversed(snapshots):
        if all(
            (folder / f"{k}_{a}.json").exists()
            for k in ("archive", "forecast")
            for a in AREAS
        ):
            print(f"   snapshot {folder.name}")
            for area in AREAS:
                archive = load(folder / f"archive_{area}.json")["hourly"]
                forecast = load(folder / f"forecast_{area}.json")["hourly"]
                forecast_by_time = dict(
                    zip(forecast["time"], forecast["temperature_2m"])
                )
                diffs = [
                    round(abs(v - forecast_by_time[t]), 2)
                    for t, v in zip(archive["time"], archive["temperature_2m"])
                    if v is not None and forecast_by_time.get(t) is not None
                ]
                print(
                    f"   {area}: {len(diffs)} hours compared, abs difference in C: {summary(diffs)}"
                )
            break
    else:
        print("   no snapshot has all 10 weather files")


if __name__ == "__main__":
    main()
