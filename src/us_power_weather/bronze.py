"""Save raw API answers to the bronze folder, exactly as received.

Bronze is append-only: every fetch makes a NEW file, named with the time of
the fetch. We never open an old file and change it. Silver, later, decides
which version of an hour is the latest.

Resulting layout:
    data/bronze/eia/CISO/2026-12-17T031500Z.json
    data/bronze/eia/CISO/2026-12-17T081500Z.json   <- a later fetch, a new file
"""

import json
from datetime import UTC, datetime

from us_power_weather import config


def save_raw(
    rows, source, area_code, fetched_at=None, root=config.BRONZE_DIR, key="rows"
):
    """Save the rows of one fetch as one JSON file. Returns the path of the file.

    source     where the rows come from, for example "eia"
    area_code  for example "CISO"
    fetched_at when we fetched, as a datetime in UTC. Default: now.
               It is a parameter only so tests can use a fixed time.
    root       the bronze folder. A parameter only so tests can use a temp folder.
    key        the name under which the data is stored in the file. EIA gives a list
               of rows, so the default is "rows". Open-Meteo gives one answer object,
               so it is saved with key="response". The data itself is never changed.
    """
    if fetched_at is None:
        fetched_at = datetime.now(UTC)

    folder = root / source / area_code
    folder.mkdir(parents=True, exist_ok=True)

    # The file name is the fetch time, for example 2026-12-17T031500Z.
    path = folder / f"{fetched_at:%Y-%m-%dT%H%M%SZ}.json"

    # The fetch time also goes INSIDE the file, so the file still says
    # when it was fetched even if someone renames it.
    content = {
        "source": source,
        "area": area_code,
        "fetched_at": fetched_at.isoformat(),
        key: rows,
    }

    # Write to a temporary file first, then rename it. A rename is instant,
    # so a crash in the middle never leaves a half-written file in bronze.
    temp_path = path.with_suffix(".tmp")
    temp_path.write_text(json.dumps(content))
    temp_path.replace(path)

    return path
