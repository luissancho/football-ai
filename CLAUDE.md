# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Personal research code on football analytics and AI. It was extracted on 2026-11-30 from a larger personal monorepo (`manythings-py`), so `mtpy/` is a **generic data framework** (config, DB adapters, ETL, API, plotting, ML helpers) with a **football domain** on top (Instat and Catapult data, event modelling, pitch plots, computer vision). Expect monorepo leftovers: unrelated services (Stripe, Facebook, Google Ads…), references to pipelines that are not here, and paths that still assume the old layout.

**The framework comes from a sibling project, `elections-model`, which is independent.** On 2026-11-30 `mtpy/core/`, `mtpy/mtpy.py`, `pipeline.py`, `job.py` and `mtpy/jobs/Pipeline.py` were copied byte for byte from that repository's commit `c95caef`, and `tests/` holds its framework tests. By the user's decision (2026-12-01), what is fixed here stays here: never modify `elections-model` from this repo and do not plan to carry changes over; at most, suggest to the user what might be worth porting. The two copies will drift apart, and that is fine. A change in `mtpy/core` still comes with a test. Football-specific behaviour belongs in `mtpy/lib/`, `mtpy/models/`, `mtpy/pipelines/` and `mtpy/jobs/`, not in `mtpy/core/`.

## Conventions

Coding standards are in @AGENTS.md (PEP8, descriptive names, a docstring on every function). On top of them, the conventions of the sibling project apply:

- Identifiers in English; text shown to the user (console output, job summaries, alerts) in Spanish.
- numpydoc docstrings in English (`Parameters` / `Returns`), type hints and `typing_extensions.Self`, as in `mtpy/core/`. Test docstrings in Spanish, one sentence saying what must hold. Most of `mtpy/lib/`, `mtpy/pipelines/` and `mtpy/models/` has no docstrings yet, so add them to what you touch.
- A fix first reproduces the failure and ships with the test that would have caught it.
- Work happens on branch `dev`; `master` only receives finished work. Commit messages are long and explanatory, in Spanish: what changed, why, what was verified and what was not.
- Designs go to `docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md` and are approved by the user before building; plans go to `docs/superpowers/plans/`.
- `requirements.txt` holds exact pins of versions that were actually run. No `pyproject.toml`.
- Versioned inputs go in `data/` (reachable as `app.data`); anything downloaded or generated goes in `files/`, which is gitignored. Model weights are never committed (`*.pt` and `*.pth` are gitignored).
- The remote is public. Read a notebook or data file in full, code and saved outputs, before adding it to git, and keep credentials out of cells: API keys come from `.env` through `config.json` (for example `App.get_().config.football.roboflow.api_key`).

## Current state — read before running anything

As of 2026-12-01 **only `CatapultSessions` has been run end to end**, and only its `rebulk` and `remove` actions, against the local database: 57 of the 64 session files reload to exactly the rows that were there, and the other seven do not load because of the data (`docs/AUDIT.md`, REP-03). `bulk` has never been run, and the Instat pipelines are reference code and will not run. The full, verified list of defects (with `file:line`, evidence and an `Estado` column: Abierto / Parcial / Resuelto / Descartado / Referencia) is in `docs/AUDIT.md`; check it before trusting a code path, and update the row when you fix something. Minor findings, and the list of utility and plotting functions that were executed and work, are in `docs/AUDIT-detalle.md`. The points that change how you work:

- **`insert` replaces, `upsert` merges — by design.** `Model.insert` / `insert_task` drop and recreate the target table and load the new data (a full reload); `upsert` updates and adds rows without dropping anything. `bulk` actions use `insert`, `rebulk` (delete chunk + upsert) uses `upsert`. Do not report the drop-and-recreate as a defect or try to "fix" it. What follows from it: `bulk` on one chunk replaces the whole table with that chunk, and an omitted or misspelled action runs the first key of `pipes`, which is `bulk`.
- **Left alone on purpose: here `bulk` recreates the table and loads nothing** (`docs/AUDIT.md`, DAT-01 and DAT-02). The user decided on 2026-12-01 to skip this: do not fix it, and do not raise it again unless asked. With this `config.json` the stage area always counts as active, and `insert_task` then loads only from a stage file that it does not write unless called with `stage=True`. The eight pipelines whose `Load` is just `['insert']` (all but `InstatGamesEvents`) never write one; the monorepo's pattern for staged loads is `'Load': ['stage', 'insert']`. Measured with a stub adapter, not against the database.
- **Instat is reference code only** (user's decision, 2026-12-01): there is no Instat account any more. `mtpy/lib/instat.py`, the eight `Instat*` pipelines and the Instat notebooks are kept as a model for the connectors of the new measuring systems, to be written later. Do not fix, modernise or delete them, and do not spend effort on their open findings (status `Referencia` in `docs/AUDIT.md`). `CatapultSessions` is the only live pipeline.
- Pipelines and jobs write to the PostgreSQL database configured in `.env`. There are two: a local one on the user's Mac and production on AWS. **Since 2026-12-01 `.env` points to production, and the user means to keep it there.** Anything that calls `mtpy.run()` and then queries or writes (`pipeline.py`, `job.py`, `worker.py`, a script, a notebook cell) hits production, reads included: run none of it unless the user asks for that specific run. The tests are safe, they never open a connection. `APP_ENV` does not tell the two databases apart (it reads `loc` with either), and a statement about where `.env` points is not enough either: once that day it was believed to be local and pointed to AWS. Before any run that writes, check the host the app loads (`mtpy.run().db.params['host']`): a loopback address means local; print only yes or no, never the value. `rebulk` deletes a chunk and then loads it with no transaction (`docs/AUDIT.md`, DAT-03 and DAT-04), so in production copy the chunk's rows first. The local database has the `football` schema, restored by the user that day (REP-02); testing there again means the user switching `.env` back.
- There is no virtualenv, by the user's choice (2026-12-01): everything runs on the global pyenv 3.11.9. Do not create one, and do not install or upgrade packages in the global environment unasked. `requirements.txt` now resolves and matches what is installed, except `boto3`, `gunicorn` and `jinja2` (the sibling's pins are kept). `mplsoccer` 1.8.1 has been in the global environment since 2026-12-01. Computer-vision packages are in `requirements-cv.txt` (`ultralytics` and `roboflow` are not installed and their pins are untested).
- The nine pipelines import and build since 2026-12-01. `mtpy/lib/utils.py` imports `mplsoccer` and `moviepy` lazily (inside `build_pitch` and the two video functions) so that pipelines do not depend on them: keep plotting and video imports out of module level there.
- Data paths are relative to `files/` (`catapult/…`, `instat/…`, `static/…`); the monorepo's `football/` prefix is gone from the pipelines. Catapult sessions are `catapult/<tournament>-<season>/<TEAM>/catapult-session-<chunk>.csv`, with the team folder in upper case and a two-digit day; `read_task` rebuilds that name from the game stored in the database, so a mislabelled file is not loaded: the chunk ends as failed, before anything is deleted, when that file does not exist or when the game is not in `teams_games` (`docs/AUDIT.md`, FUT-20 to FUT-22).
- Notebooks still do `sys.path.append('../..')` and import `mtpy.lib.football` / `mtpy.helpers`, which no longer exist (now `mtpy/lib/utils.py`, `mtpy/core/utils/helpers.py`).

## What comes next

`docs/ROADMAP.md` holds the user's planned projects, noted on 2026-12-01: a connector for Veo event CSVs modelled on the Instat one, and automatic event generation and tracking from match video (pitch calibration, detection, tracking, event detection). They are notes, not designs: each one is planned and built in its own conversation and starts with a spec the user approves. Read it before starting either.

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

Football tests are `tests/test_football_utils.py` and `tests/test_football_pipelines.py`: no database, a SQL adapter that records statements and a temporary folder standing in for `files/`; the two pitch-plot tests are skipped where `mplsoccer` is not installed. The event model in `mtpy/lib/instat.py` has no tests yet. There is no linter configuration and no CI. A new test file needs no setup beyond `tests/conftest.py` (`fresh_app` gives an isolated `App` singleton). The `integration` marker is reserved for tests that need a database; there are none yet, and no test database to run them against.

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

**Plotting** (`mtpy/core/utils/dataviz.py`, behind `lib/utils.py` and every notebook). Options are `**kwargs` resolved by `get_params`: an unknown name is dropped silently (`plot_scatter(quad=True)` draws nothing; the option is `show_quad`), and a list value means one value per series, so axis limits must be tuples (`ylim=(0, 10)`, not `[0, 10]`). Tables (`get_df_styler`, and `print_df` on top of it) use `app.fs`, so they need `mtpy.run()` first.

**Reference data is not reproducible from tracked code.** The tables every pipeline depends on (`competitions`, `teams`, `players`, `competitions_teams`, `teams_games`, the `*_models` dictionaries) were seeded by hand from notebooks in `notebooks/build/`. Those notebooks are tracked since 2026-12-01 but do not run as they are: they keep the monorepo's imports (`mtpf`, `mtpy.lib.football.…`) and `football/` paths, and one needs `mtpy.lib.besoccer`, which exists only in the monorepo.

**Notebooks** are stored with Git LFS (`*.ipynb`), so diffs and greps need the LFS content checked out. Their saved outputs include tables of player data; that is public data and is kept on purpose (user's decision, 2026-12-01): do not strip the outputs or report them as a privacy problem.
