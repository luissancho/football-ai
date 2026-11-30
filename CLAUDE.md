# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Personal research code on football analytics and AI. It was extracted on 2026-11-30 from a larger personal monorepo (`manythings-py`), so `mtpy/` is a **generic data framework** (config, DB adapters, ETL, API, plotting, ML helpers) with a **football domain** on top (Instat and Catapult data, event modelling, pitch plots, computer vision). Expect monorepo leftovers: unrelated services (Stripe, Facebook, Google Ads…), references to pipelines that are not here, and paths that still assume the old layout.

**The framework is shared with a sibling project, `elections-model`.** Since 2026-11-30 `mtpy/core/`, `mtpy/mtpy.py`, `pipeline.py`, `job.py` and `mtpy/jobs/Pipeline.py` are byte-identical to that repository's commit `c95caef`, and `tests/` holds its framework tests. Treat those files as shared code: a change must stay backward compatible, come with a test, and be carried over to the sibling (flag it to the user; do not edit the sibling unasked). Football-specific behaviour belongs in `mtpy/lib/`, `mtpy/models/`, `mtpy/pipelines/` and `mtpy/jobs/`, not in `mtpy/core/`.

## Conventions

Coding standards are in @AGENTS.md (PEP8, descriptive names, a docstring on every function). On top of them, the conventions of the sibling project apply:

- Identifiers in English; text shown to the user (console output, job summaries, alerts) in Spanish.
- numpydoc docstrings in English (`Parameters` / `Returns`), type hints and `typing_extensions.Self`, as in `mtpy/core/`. Test docstrings in Spanish, one sentence saying what must hold. Most of `mtpy/lib/`, `mtpy/pipelines/` and `mtpy/models/` has no docstrings yet, so add them to what you touch.
- A fix first reproduces the failure and ships with the test that would have caught it.
- Work happens on branch `dev`; `master` only receives finished work. Commit messages are long and explanatory, in Spanish: what changed, why, what was verified and what was not.
- Designs go to `docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md` and are approved by the user before building; plans go to `docs/superpowers/plans/`.
- `requirements.txt` holds exact pins of versions that were actually run. No `pyproject.toml`.
- Versioned inputs go in `data/` (reachable as `app.data`); anything downloaded or generated goes in `files/`, which is gitignored.

## Current state — read before running anything

As of 2026-11-30 **no football pipeline runs end to end from a fresh checkout**. The full, verified list of defects (with `file:line`, evidence and an `Estado` column: Abierto / Parcial / Resuelto) is in `docs/AUDIT.md`; check it before trusting a code path, and update the row when you fix something. Minor findings, and the list of utility and plotting functions that were executed and work, are in `docs/AUDIT-detalle.md`. The points that change how you work:

- **`bulk` drops the target table.** `Pipeline.insert_task` calls `target.create()` (`DROP TABLE … CASCADE` + `CREATE`) and then loads only from a stage file that the `bulk` action never writes, so `python pipeline.py <name> bulk <chunk>` leaves the table empty in the eight pipelines that load with `insert` (all but `InstatGamesEvents`). `bulk` is also what runs when the action argument is omitted or misspelled (the first key of `pipes`). The sibling's framework has the same defect, so the sync did not fix it. `rebulk` (delete chunk + upsert) is the per-chunk load, but its `remove` step is broken in the seven Instat pipelines that call `self.target.dal.query`; only `CatapultSessions` has a working one. Never run `bulk` without asking.
- Pipelines and jobs write to the PostgreSQL database configured in `.env`. There is no separate dev/test database. Ask before running `pipeline.py`, `job.py` or `worker.py`.
- There is no virtualenv: everything runs on the global pyenv 3.11.9. `requirements.txt` now resolves and matches what is installed, except `boto3`, `gunicorn` and `jinja2` (the sibling's pins are kept) and `mplsoccer`, which is pinned but not installed. Computer-vision packages are in `requirements-cv.txt` (`ultralytics` and `roboflow` are not installed and their pins are untested).
- All nine pipelines still fail at import: `mtpy/lib/utils.py` needs `mplsoccer` and the `moviepy.editor` module that moviepy 2 removed. The Instat ones also need `app.instat_api`, which `mtpy.run()` never registers, and the Instat API hosts did not resolve in DNS on 2026-11-30.
- Code reads data under a `football/` prefix (`football/static/…`, `football/instat/…`, `football/catapult/…`); the files are now directly under `files/` (`files/static`, `files/instat`, `files/catapult`).
- Notebooks still do `sys.path.append('../..')` and import `mtpy.lib.football` / `mtpy.helpers`, which no longer exist (now `mtpy/lib/utils.py`, `mtpy/core/utils/helpers.py`).

## Commands

```bash
# Tests: framework only, no database or network needed (pytest.ini turns FutureWarning into an error)
python -m pytest -q
python -m pytest tests/test_worker_unit.py -q
python -m pytest tests/test_stat.py::test_wls_matches_statsmodels -q

# Syntax check of everything, including modules whose imports are not installed
python -m compileall -q mtpy

# API (verified: serves GET / only). Docker runs the same app with gunicorn behind nginx on :8042.
python -m uvicorn api:api --port 8000

# One pipeline, one action, one or more chunks (snake_case name -> mtpy/pipelines/<CamelCase>.py). Exit code 1 if a chunk fails.
python pipeline.py <pipeline_name> <action> <chunk> [<chunk> ...]
python pipeline.py catapult_sessions rebulk <tournament>-<season>-<level>-<group>-<day>-<team>-<h|a>-<rival>

# A job (mtpy/jobs/<CamelCase>.py), parameters as one JSON argument. Exit code 1 on failure, with an alert.
python job.py <job_name> '{"key": "value"}'

# Queue worker (needs APP_QUEUE and an SQS service that is not wired up yet)
python worker.py [queue]

# Container (never built since requirements.txt was rewritten)
docker build -t football-ai .
docker run --env-file deploy/docker.env -p 8042:8042 football-ai   # RUN_JOB='<job_name> {json}' runs that job and exits with its code
```

There are no tests for the football code, no linter configuration and no CI. A new test file needs no setup beyond `tests/conftest.py` (`fresh_app` gives an isolated `App` singleton). The `integration` marker is reserved for tests that need a database; there are none yet, and no test database to run them against.

`init.sh` starts services by environment variable: `APP_API` → nginx + gunicorn (`GUNICORN_WORKERS`, default 4), `APP_CRONTAB` → supercronic (`deploy/docker/crontab`, currently empty), `APP_QUEUE` → worker. With none of them and no `RUN_JOB` the container exits with 1.

## Configuration and secrets

`mtpy.run()` loads `.env`, then substitutes every `${VAR}` in `config.json` as plain text (missing variables become `''`) and parses the result. `.env.example` lists every variable; `.env` and `deploy/*.env` hold the real values and are gitignored — do not read or print them (`.claude/settings.json` denies it). `DB_STATEMENT_TIMEOUT` (milliseconds) is optional and empty means no limit. If a `shared/` directory exists two levels above the repo root (old deploy layout), `.env`, `files/` and `log/` are taken from there instead of the repo root. `log/` is created at startup.

## Architecture

**Service locator.** `mtpy/mtpy.py:run()` builds the `App` singleton (`mtpy/core/app.py`) and registers `config`, `db` (default adapter), `dbs`, `logger`, `fs` (local `FileSystem` rooted at `files/`, or `S3` when `S3_BUCKET` is set), `ps` (Pushover), `data` (a second `FileSystem` rooted at `data/`, for versioned inputs; the folder does not exist yet) and paths. Classes deriving from `Core` reach it as `self.app` and log with `self.log(level, message)`; anything else uses `App.get_()`. `App.__getattr__` returns `None` for names that were never registered, so a missing service shows up later as `'NoneType' object has no attribute …` rather than at the access.

**Lazy registries by naming convention.** `mtpy/pipelines`, `mtpy/jobs`, `mtpy/controllers`, `mtpy/learners` and `mtpy/core/dal` resolve `package.Name` by importing `Name.py` and returning the class `Name` inside it. Adding a pipeline, job, controller or adapter means adding one file whose name equals its class; nothing is registered by hand. A dotted name (`group.Name`) expects a sub-package (`mtpy/pipelines/<group>/<Name>.py`), which this repo does not have: its pipelines are flat. `SequenceJob` resolves `sequence = {group: [pipeline, …]}` to dotted names, and the `pipeline` job requires `select` to be `group.pipeline`, so neither can launch the current pipelines; `pipeline.py` can.

**Data layer** (`mtpy/core/data.py`). `Adapter` → `DBAdapter` → `SQLAdapter` (SQLAlchemy; concrete adapters in `core/dal/`, selected by `DB_ADAPTER`, PostgreSQL here). A `Model` subclass is one table: `table`, `key`, `sort`, `autokey` and a `meta` dict that is the single source of truth for the schema — DDL (`create`/`modify`), dtype coercion and column selection all derive from it. `meta` values use the framework's own type names (`str`, `cat`, `obj`, `dtd`, `dts`, `num`, `int`, `bin`), either bare or as `[type, length, nullable]`. `Model.format_data()` coerces a DataFrame to `meta` and **silently drops columns that are not in `meta`**, so a new column must be added to the model first. Queries are dicts (`columns`, `relations`, `filters` as raw SQL fragments, `sort`, `limit`, `offset`; `groupby` for aggregates) or raw SQL strings; a joined column is addressed as `relation__column`. Values are interpolated into SQL with `str.format`, never bound as parameters.

**Two model modules.** `mtpy/models/sources/football.py` describes raw inputs (API payloads, Instat XLS/XML exports, Catapult CSVs) and has no tables; `mtpy/models/football.py` describes the PostgreSQL tables in schema `football.*`. Several pipelines assign source columns positionally (`df.columns = self.source.meta.keys()`), so the order of keys in a source `meta` is significant.

**Pipelines** (`mtpy/core/worker.py`). `pipes = {action: {stage: [task, …]}}`; stages run in the fixed order Setup → Extract → Transform → Load → Build → Set, and task `x` is the method `x_task(**kwargs)`. After Extract the frame is coerced to `source.meta`, after Transform to `target.meta`. `self.data` returns a copy: mutate a local frame and assign it back. Every task also receives `position=(i, n)` (the chunk's place in the run), so a task signature must keep `**kwargs`. Around the stages a pipeline may define `start`, `finish`, `summary` and `failure_name` hooks, and `self.end(result)` stops a run early with an explicit result (`{'status': …, 'reason': …}`; only `'failed'` counts as a failure). A failing chunk makes `pipeline.py` exit with 1; in a `SequenceJob` it stops the sequence (`stop_on_error`, default true) or is collected and raised at the end, and the job alerts through Pushover and exits with 1. The base class provides `read`, `stage`, `unload`, `insert`, `upsert`, `query_insert`, `query_upsert` and `vacuum` tasks; football pipelines define `bulk` / `rebulk` / `remove` and require a chunk. Chunk keys are `tournament-season-level-group` plus pipeline-specific parts (`-day`, `-day-home-away`, `-day-team-loc-rival`), matching file names under `files/`.

**Football libraries** (`mtpy/lib/`). `instat.py` holds the Instat API client and the event model: raw actions are grouped into events, typed (`InstatGameEvent` subclasses: shot, pass, duel…) and chained into plays on a 105×68 pitch. `utils.py` has the reference lookups (competitions, teams, chunks), mplsoccer pitch plots and video clip extraction. `cv.py` wraps YOLO / Roboflow / DETR detectors behind one `Detector` interface on top of `supervision`. `NBJWCalib/` and `TVCalib/` are vendored third-party camera-calibration code used only from notebooks — do not restyle them.

**Plotting** (`mtpy/core/utils/dataviz.py`, behind `lib/utils.py` and every notebook). Options are `**kwargs` resolved by `get_params`: an unknown name is dropped silently (`plot_scatter(quad=True)` draws nothing; the option is `show_quad`), and a list value means one value per series, so axis limits must be tuples (`ylim=(0, 10)`, not `[0, 10]`). Tables (`get_df_styler`, and `print_df` on top of it) use `app.fs`, so they need `mtpy.run()` first. A list of colours passed as a colormap currently renders white (`docs/AUDIT.md`, VZ-01).

**Reference data is not reproducible from tracked code.** The tables every pipeline depends on (`competitions`, `teams`, `players`, `competitions_teams`, `teams_games`, the `*_models` dictionaries) were seeded from notebooks in `notebooks/build/`, which is gitignored along with `files/`. Those notebooks also import modules that were not brought over (`mtpy.lib.besoccer`).

**Notebooks** are stored with Git LFS (`*.ipynb`), so diffs and greps need the LFS content checked out.
