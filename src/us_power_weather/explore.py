"""Open the DuckDB web UI with one view per table of the project.

A view is a saved query, not a copy of the data. Every view reads the files in
data/ when you query it, so you always see the current data, with no refresh.

Run it from the project folder:
    make explore
Then open http://localhost:4213 in your browser and press Enter here to stop.

When a new table appears (weather, gold), add one entry to VIEWS below.
"""

import logging
from pathlib import Path

import duckdb

log = logging.getLogger(__name__)

# Where the explorer keeps its views (inside data/, which git ignores).
EXPLORE_DB = Path("data/explore.duckdb")

# name of the view -> (file it needs, SQL that reads it). {path} is the file or glob.
VIEWS = {
    # Bronze: one row per hour per fetch. Same hour can appear many times.
    # "value_text" is still text here, exactly as EIA sent it.
    "bronze_eia": (
        "bronze/eia/*/*.json",
        """
        SELECT
            CAST(fetched_at AS TIMESTAMP) AS fetched_at,
            r.respondent AS area,
            r.type AS type,
            r.period AS period,
            r.value AS value_text
        FROM (
            SELECT fetched_at, unnest(rows) AS r
            FROM read_json_auto('{path}')
        )
        """,
    ),
    # Silver: one row per area, type and hour (the latest fetch), typed.
    "silver_eia_demand": (
        "silver/eia_demand.parquet",
        "SELECT * FROM read_parquet('{path}')",
    ),
}


def create_views(con, data_dir=Path("data")):
    """Create (or replace) a view for each table whose files exist.

    Returns the names of the views created. A table that does not exist yet
    (for example silver before you build it) is skipped with a log message.
    """
    created = []
    for name, (file_pattern, sql) in VIEWS.items():
        if not list(data_dir.glob(file_pattern)):
            log.warning(
                "%s skipped: no files match %s/%s", name, data_dir, file_pattern
            )
            continue
        path = data_dir.resolve() / file_pattern
        con.execute(f"CREATE OR REPLACE VIEW {name} AS {sql.format(path=path)}")
        created.append(name)
    return created


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    EXPLORE_DB.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(EXPLORE_DB))
    con.execute("SET TimeZone = 'UTC'")
    created = create_views(con)
    log.info("views ready: %s", ", ".join(created) or "none")
    con.execute("CALL start_ui_server()")
    print("DuckDB UI is running: open http://localhost:4213 in your browser.")
    input("Press Enter to stop. ")


if __name__ == "__main__":
    main()
