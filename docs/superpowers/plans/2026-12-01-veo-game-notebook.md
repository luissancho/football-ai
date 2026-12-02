# Cuaderno de un partido de Veo — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rellenar `players` y `games_players` de un partido desde la web del club, sembrar `veo_models`, y construir `notebooks/VeoEventsGame.ipynb` sobre funciones probadas que cruzan los eventos de Veo con los jugadores del partido.

**Architecture:** Lo que puede fallar va en funciones sin base de datos ni red: `mtpy/lib/wordpress.py` (cliente y lectura de la API), `mtpy/lib/lineups.py` (emparejar jugadores y calcular el plan), lectura de `veo-models.csv` en `mtpy/lib/reference.py`, y `mtpy/lib/veo_game.py` (carga del partido y datos de cada gráfico). Dos jobs las conectan con la base de datos: uno nuevo, `WpGamesPlayers`, y `Reference`, que se amplía. Los dos enseñan el plan y solo escriben con `apply`. El cuaderno solo llama a esas funciones y dibuja.

**Tech Stack:** Python 3.11.9 global (pyenv), pandas, requests 2.33.1, nbformat 5.10.4, mplsoccer, pytest. Sin paquetes nuevos.

**Spec:** `docs/superpowers/specs/2026-12-01-veo-game-notebook-design.md` (aprobado por Luis el 2026-12-01). Manda sobre este plan.

## Global Constraints

- **Nada contra la base de datos.** No se ejecuta `pipeline.py`, `job.py`, `worker.py`, el cuaderno ni nada que llame a `mtpy.run()`: `.env` apunta a producción. Todo se comprueba con `python -m pytest -q`, que no abre conexión. No se lee ni se imprime `.env`.
- **Sin red en los tests ni en la construcción.** Los tests sustituyen el cliente HTTP. Las respuestas reales del evento 26903 ya están en `files/wordpress/event-26903.json` y `files/wordpress/event-26903-timeline.json`, fuera de git.
- **No se tocan** `mtpy/core/`, `mtpy/lib/instat.py`, `mtpy/lib/veo.py`, los pipelines ni los cuadernos existentes. El código nuevo no importa `mtpy.lib.instat`.
- **Sin paquetes nuevos**, sin instalar ni actualizar nada y sin virtualenv.
- **El repositorio es público:** no se versionan respuestas de la API, filas del CSV de Veo ni salidas del cuaderno. El cuaderno se versiona sin ejecutar. Los tests usan datos sintéticos; las cifras del partido real que pueden aparecer son las del diseño (16 y 20 jugadores, 1-3).
- Identificadores en inglés. Texto para el usuario (errores, líneas del plan, avisos, títulos y textos del cuaderno) en español.
- Docstring numpydoc en inglés (`Parameters` / `Returns`) y anotaciones de tipo en cada función nueva. Docstring de cada test: una frase en español que dice qué debe cumplirse.
- `pytest.ini` convierte `FutureWarning` en error: nada de `groupby(...).apply` sobre columnas de agrupación, `applymap` ni `fillna(method=...)`, y cuidado con `pd.concat` de marcos vacíos.
- **Escrituras:**
  - de `players`, solo un `UPDATE football.players SET "wp_id" = <w> WHERE "id" = <i>` por pareja, y filas nuevas con `INSERT … ON CONFLICT` de columnas nombradas;
  - de `games_players`, `INSERT … ON CONFLICT` de columnas nombradas sobre su clave, y el `DELETE` de las filas que sobran de ese `game_id`, nombrándolas una a una;
  - nunca `COPY`, stage ni `DELETE` sin `game_id`;
  - `apply` es booleano estricto, como en `reference`.
- **Un jugador del Laredo solo recibe `wp_id`, o se da de alta, por una fila de `data/reference/players-wp.csv`.** Una coincidencia de nombre nunca escribe nada.
- Campo de 105×68. Los eventos de Veo ya están en el marco de su equipo (ataca hacia x = 105).

## Review Focus

1. **Un jugador del Laredo emparejado con otra persona.** Ningún camino escribe un `wp_id` del Laredo que no venga de `players-wp.csv`. Lo fija el test `test_a_name_match_alone_never_writes_a_laredo_player` (tarea 3).
2. **Un día con varios partidos del club** (femenino, juvenil). Se elige solo el evento cuyos dos nombres coinciden exactamente; si ninguno coincide, o coinciden varios, el job falla sin escribir. Lo fijan los tests de `choose_event` (tarea 3).
3. **Un dorsal de Veo sin jugador en `games_players`** se queda sin nombre y se cuenta, nunca se rellena por aproximación. Lo fija `test_attach_players_leaves_unknown_numbers_empty_and_counts_them` (tarea 6).
4. **Repetir el job o corregir una alineación** no deja filas viejas de ese partido ni toca las de otros partidos. Lo fijan `test_rows_that_left_the_web_are_deleted_only_for_this_game` y la segunda pasada (tareas 3 y 4).
5. **La web caída, lenta o con error** termina el job antes de escribir, con el motivo en español. Lo fija `test_fetch_turns_network_errors_and_bad_status_into_wordpress_errors` (tarea 2).

## File Structure

| Fichero | Responsabilidad |
|---|---|
| `mtpy/models/football.py` | `wp_id` en `Players`; modelo `VeoModels` |
| `mtpy/lib/wordpress.py` | Cliente de la API de SportsPress y lectura de una ficha de partido a marcos |
| `mtpy/lib/utils.py` | `get_team_game`: el partido de un equipo en una jornada, con nombres y códigos |
| `mtpy/lib/lineups.py` | Clave de partido, fichero `players-wp.csv`, elección del evento, emparejamiento y plan de `players` + `games_players` |
| `mtpy/jobs/WpGamesPlayers.py` | Job que lee la web y la base de datos, enseña el plan y escribe con `apply` |
| `mtpy/lib/reference.py`, `mtpy/jobs/Reference.py` | Lectura y plan de `veo-models.csv` |
| `mtpy/lib/veo_game.py` | Carga de un partido de Veo y datos de cada gráfico |
| `notebooks/VeoEventsGame.ipynb` | El cuaderno |
| `data/reference/veo-models.csv`, `data/reference/players-wp.csv` | Etiquetas de Veo; parejas confirmadas (nace con cabecera) |
| `tests/wp_samples.py` | Fichas de partido sintéticas con la forma de la API |
| `tests/test_football_wordpress.py`, `tests/test_football_lineups.py`, `tests/test_football_veo_game.py`, `tests/test_football_veo_notebook.py`, `tests/test_football_veo_game_sample.py` | Tests nuevos |
| `tests/test_football_reference.py` | Tests de `veo-models.csv` |

---

### Task 1: Modelos `Players.wp_id` y `VeoModels`

**Files:**
- Modify: `mtpy/models/football.py`
- Test: `tests/test_football_lineups.py` (se crea aquí)

**Interfaces:**
- Produces: `Players.meta['wp_id'] = ['int', 4]`, la última clave de `meta` (así coincide con el `ALTER TABLE … ADD COLUMN`, que la añade al final). `VeoModels(Model)` con `table = 'football.veo_models'` y `key`, `sort` y `meta` iguales a los de `InstatModels`, copiados y no referenciados.

- [ ] **Step 1: Escribir los tests que fallan**

```python
from mtpy.models import football as models


def test_players_keep_the_wordpress_id_as_their_last_column(fresh_app):
    """`players` lleva `wp_id` entero, opcional y al final, como lo deja el `ALTER TABLE` de la puesta en marcha."""
    from mtpy.core.dal.PostgreSQL import PostgreSQL
    from tests.conftest import RecordingAdapter

    fresh_app.set('db', RecordingAdapter())
    model = models.Players()
    assert model.columns[-1] == 'wp_id'
    fresh_app.db.data_types = PostgreSQL.data_types
    assert '"wp_id" INTEGER NULL' in fresh_app.db.build_create_query(model.table, model.meta, key=model.key)


def test_veo_models_copy_the_shape_of_instat_models(fresh_app):
    """`veo_models` tiene las columnas, la clave y el orden de `instat_models` en su propia tabla."""
    veo, instat = models.VeoModels(), models.InstatModels()
    assert veo.table == 'football.veo_models'
    assert (veo.columns, veo.key, veo.sort) == (instat.columns, instat.key, instat.sort)
```

- [ ] **Step 2:** `python -m pytest tests/test_football_lineups.py -q` → FAIL (`wp_id` y `VeoModels` no existen).
- [ ] **Step 3:** Añadir `wp_id` y `VeoModels` (después de `CatapultModels`), con docstring de clase.
- [ ] **Step 4:** `python -m pytest -q` → todo PASS.
- [ ] **Step 5: Commit** `git add mtpy/models/football.py tests/test_football_lineups.py`, asunto «Modelos: wp_id en players y tabla veo_models».

---

### Task 2: Cliente y lectura de la API (`mtpy/lib/wordpress.py`)

**Files:**
- Create: `mtpy/lib/wordpress.py`, `tests/wp_samples.py`, `tests/test_football_wordpress.py`

**Interfaces:**
- Produces, en `mtpy/lib/wordpress.py` (sin `App` ni base de datos):
  - `BASE_URL = 'https://www.cdlaredo.com/wp-json/sportspress/v2/'`, `TIMEOUT_S = 30`, `USER_AGENT = 'Mozilla/5.0 (compatible; football-ai)'`.
  - `class WordPressError(RuntimeError)`: mensaje en español.
  - `fetch(resource: str, **params) -> Any`: `requests.get(BASE_URL + resource, params=params, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT_S)`.
    - Si el estado no es 200: `WordPressError('La web del club respondió <estado> a <resource>')`.
    - Si `requests` lanza `RequestException`: `WordPressError('No se puede leer <resource> de la web del club: <error>')`.
    - Si todo va bien, devuelve el JSON.
  - `find_events(date: pd.Timestamp) -> list[dict]`: `fetch('events', after='<fecha>T00:00:00', before='<fecha + 1 día>T00:00:00', per_page=50)`.
  - `read_timeline(event_id: int) -> dict`: `fetch(f'event/{event_id}/timeline')`.
  - `timeline_teams(timeline: dict) -> list[dict]`: los equipos en el orden en que vienen (el local primero), cada uno `{'split': i, 'wp_team_id': int, 'name': str, 'code': str, 'goals': int}`. `goals` sale de `result`.
  - `WP_PLAYER_COLUMNS = ['split', 'wp_team_id', 'team_name', 'wp_id', 'num', 'name', 'started', 'played', 'minutes', 'goals', 'cards_yellow', 'cards_red']`.
  - `parse_players(timeline: dict) -> pd.DataFrame`: una fila por jugador de `performance`, sin la entrada `'0'`, ordenada por `split` y `num`. Reglas de la sección 6.2, paso 3, del diseño:
    - `started` = 1 si `status` es `lineup`, si no 0.
    - `minutes` = entero de `min` (vacío da 0).
    - `played` = 1 si `minutes` > 0.
    - `goals` = el entero del principio del texto (`'2 (12\', 80\')'` da 2; vacío da 0). No se cuentan los `owngoals`.
    - Tarjetas: entero o 0.
    - Un jugador sin dorsal da `WordPressError('El jugador <nombre> del <equipo> no tiene dorsal en la web')`.
    - Un dorsal repetido en un equipo da `WordPressError('El dorsal <n> está repetido en el <equipo> en la web')`.
- `tests/wp_samples.py`:
  - `player(number, name, status='lineup', minutes=93, goals='', yellow='', red='', sub='0', owngoals='') -> dict`: una entrada de `performance` con la forma de 4.1 del diseño (los números van como texto).
  - `timeline(home=('CD Bezana', 'BEZ', 21781, []), away=('CD Laredo', 'CDL', 17007, []), date='2026-11-21 17:00:00') -> dict`. Cada lado es `(nombre, código, id, [(wp_id, entrada), …])`. Construye `teams`, `performance` (con la entrada `'0'` de totales), `events: []`, `date`, `day`, `league`, `season` y `minutes` como la API, con `result` = suma de goles de cada lado.
  - `GAME_TIMELINE`: un partido pequeño, con `wp_id`, dorsal y nombre:
    - Bezana: 20071, el 1 `'Rumenov'`, portero titular; 23665, el 10 `'Fresno'`, titular con `goals='1 (15\')'`.
    - Laredo:
      - 23823, el 13 `'Arturo'`, titular;
      - 19185, el 9 `'Primo'`, titular con `goals='1 (47\')'`;
      - 17342, el 6 `'Sanmi'`, titular con `goals='1 (48\')'` y `min` 66;
      - 21985, el 20 `'David'`, suplente que entra con `min` 27 y `sub` = 17342;
      - 26881, el 24 `'Gael'`, suplente sin jugar.
  - `GAME_TIMELINE_NAMES`: el mapa `wp_id → nombre` de ese partido.

- [ ] **Step 1: Escribir los tests que fallan**

```python
import pandas as pd
import pytest
import requests

from mtpy.lib import wordpress
from tests import wp_samples


def test_players_of_both_teams_come_out_with_their_side_and_numbers():
    """Cada jugador sale con su lado (0 local, 1 visitante), dorsal, titularidad, minutos y goles."""
    players = wordpress.parse_players(wp_samples.GAME_TIMELINE)
    assert players.columns.tolist() == wordpress.WP_PLAYER_COLUMNS
    assert players.groupby('split').size().to_dict() == {0: 2, 1: 5}
    sub = players[(players.split == 1) & (players.num == 20)].iloc[0]
    assert (sub.wp_id, sub.started, sub.played, sub.minutes, sub.team_name) == (21985, 0, 1, 27, 'CD Laredo')
    bench = players[(players.split == 1) & (players.num == 24)].iloc[0]
    assert (bench.started, bench.played, bench.minutes) == (0, 0, 0)
    assert players[players.goals > 0][['split', 'num', 'goals']].values.tolist() == [[0, 10, 1], [1, 6, 1], [1, 9, 1]]


def test_teams_come_in_the_order_of_the_web_with_their_goals():
    """El local va primero, con su código y sus goles."""
    teams = wordpress.timeline_teams(wp_samples.GAME_TIMELINE)
    assert [(t['split'], t['name'], t['code'], t['goals']) for t in teams] == [(0, 'CD Bezana', 'BEZ', 1), (1, 'CD Laredo', 'CDL', 2)]


@pytest.mark.parametrize('text, goals', [('', 0), ("1 (48')", 1), ("2 (12', 80')", 2)])
def test_goals_are_read_from_the_text_of_the_web(text, goals):
    """El número de goles es el entero con que empieza el texto de la web."""
    timeline = wp_samples.timeline(home=('CD Bezana', 'BEZ', 1, [(10, wp_samples.player(10, 'A', goals=text))]),
                                   away=('CD Laredo', 'CDL', 2, [(20, wp_samples.player(9, 'B'))]))
    assert wordpress.parse_players(timeline).goals.tolist() == [goals, 0]


@pytest.mark.parametrize('number, word', [('', 'no tiene dorsal'), ('9', 'repetido')])
def test_a_player_without_number_or_with_a_repeated_one_is_an_error(number, word):
    """Sin dorsal o con un dorsal repetido en su equipo, la ficha no se puede cargar."""
    timeline = wp_samples.timeline(away=('CD Laredo', 'CDL', 2, [(20, wp_samples.player(9, 'B')),
                                                                  (21, wp_samples.player(number, 'C'))]))
    with pytest.raises(wordpress.WordPressError, match=word):
        wordpress.parse_players(timeline)


def test_fetch_turns_network_errors_and_bad_status_into_wordpress_errors(monkeypatch):
    """Una web caída, lenta o que responde con error da un `WordPressError` en español."""
    calls = []

    def fail(url, **kwargs):
        calls.append(kwargs)
        raise requests.Timeout('tarda demasiado')

    monkeypatch.setattr(wordpress.requests, 'get', fail)
    with pytest.raises(wordpress.WordPressError, match='No se puede leer event/1/timeline'):
        wordpress.read_timeline(1)
    assert calls[0]['timeout'] == wordpress.TIMEOUT_S

    monkeypatch.setattr(wordpress.requests, 'get', lambda url, **kwargs: type('R', (), {'status_code': 404})())
    with pytest.raises(wordpress.WordPressError, match='respondió 404'):
        wordpress.find_events(pd.Timestamp('2026-11-21'))


def test_events_of_a_day_are_asked_for_that_day_only(monkeypatch):
    """La búsqueda pide los partidos desde las 0 h de ese día hasta las 0 h del siguiente."""
    seen = {}

    class Response:
        status_code = 200

        def json(self):
            return []

    def get(url, params=None, **kwargs):
        seen.update(url=url, params=params)
        return Response()

    monkeypatch.setattr(wordpress.requests, 'get', get)
    assert wordpress.find_events(pd.Timestamp('2026-11-21')) == []
    assert seen['url'] == wordpress.BASE_URL + 'events'
    assert (seen['params']['after'], seen['params']['before']) == ('2026-11-21T00:00:00', '2026-11-22T00:00:00')
```

- [ ] **Step 2:** `python -m pytest tests/test_football_wordpress.py -q` → FAIL (`No module named 'mtpy.lib.wordpress'`).
- [ ] **Step 3:** Implementar `mtpy/lib/wordpress.py` y `tests/wp_samples.py` con las interfaces de arriba.
- [ ] **Step 4:** `python -m pytest -q` → todo PASS.
- [ ] **Step 5: Commit** de los tres ficheros, asunto «Web del club: leer la ficha de un partido de SportsPress».

---

### Task 3: El partido y el plan de alineaciones (`utils.get_team_game`, `mtpy/lib/lineups.py`)

**Files:**
- Modify: `mtpy/lib/utils.py`
- Create: `mtpy/lib/lineups.py`
- Test: `tests/test_football_lineups.py`

**Interfaces:**
- Consumes: `wordpress.WP_PLAYER_COLUMNS`, `wordpress.timeline_teams`; `reference.ReferenceFileError`, `reference.next_id`, `reference.show_value`; los modelos `Players`, `GamesPlayers`.
- Produces:
  - **En `mtpy/lib/utils.py`:**
    - `get_team_game(ckey: list, day: int, team: str) -> dict`, con `ckey` = `[torneo, temporada, nivel, grupo]`. Hace lo mismo que `setup_task` de `VeoGamesActions` (`get_competition`, `get_competitions_teams`, `TeamsGames().get_row`), con los mismos tres mensajes de error, como `ValueError`.
    - Devuelve `tournament`, `season`, `level`, `group`, `competition_id`, `day`, `game_id` (el `id` de `teams_games`), `date`, `loc`, `team_id`, `team`, `code`, `rival_id`, `rival`, `rival_code`, `score_team`, `score_rival` y `result`, con nombres y códigos tomados de `get_competitions_teams`.
    - Un rival que no está en la competición es un `ValueError`.
    - El pipeline no se cambia.
  - **En `mtpy/lib/lineups.py`** (sin `App`, base de datos ni red):
    - `class LineupError(ValueError)`.
    - `parse_game_key(game: str) -> tuple[list, int, str]`: `'es-2627-5-3-12-cdl'` da `(['es', 2627, 5, 3], 12, 'cdl')`. Otra forma es `LineupError('El partido <game> no tiene la forma <torneo>-<temporada>-<nivel>-<grupo>-<jornada>-<equipo>')`.
    - `PAIRS_FILE = 'reference/players-wp.csv'`, `read_pairs(fs: FileSystem) -> pd.DataFrame`: columnas `wp_id` (entero) y `player_id` (`Int64`, vacío = alta).
      - Sin fichero, marco vacío.
      - `wp_id` vacío, no entero o repetido, o falta una columna: `reference.ReferenceFileError` que lo nombra.
    - `choose_event(timelines: dict[int, dict], team: str, rival: str) -> int`: el único evento cuyos dos nombres de `timeline_teams` son exactamente `{team, rival}`. Con cero o más de uno, `LineupError` que empieza por `'No hay un único partido de la web entre <team> y <rival>'` y lista los candidatos (`<id>: <local> - <visitante>`).
    - `normalize_name(text: str) -> str`: minúsculas, sin tildes y con los espacios colapsados.
    - `build_lineup_plan(game: dict, web: pd.DataFrame, teams: list[dict], players: pd.DataFrame, pairs: pd.DataFrame, stored: pd.DataFrame) -> dict`. `game` es lo de `get_team_game`; `web`, lo de `parse_players`; `teams`, lo de `timeline_teams`; `players` y `stored`, el contenido de `players` y las filas de `games_players` de ese `game_id`. Devuelve:
      - `'wp_ids'`: `DataFrame[id, wp_id]` de los `UPDATE`.
      - `'new_players'`: columnas de `Players`, con `instat_alias` y `catapult_alias` = `[]`.
      - `'games_players'`: columnas de `GamesPlayers`, filas nuevas o cambiadas.
      - `'extra'`: `DataFrame[split, num]` de las filas guardadas que ya no están.
      - `'known'`: número de jugadores emparejados por `wp_id`.
      - `'proposals'`: líneas para el fichero.
      - `'changes'`, `'warnings'`: listas de texto.
      - `'result'`: `(goles del equipo, goles del rival)` según la web.
    - `describe_lineup_plan(plan: dict, event_id: int, game: dict) -> list[str]`.

**Reglas de `build_lineup_plan`** (diseño 6.2, pasos 3 a 5):

- **Equipo de cada lado:** el lado cuyo `name` es `game['team']` es el del Laredo (el equipo del parámetro); el otro tiene que ser `game['rival']`, o `LineupError`. `team_id` y `team` de cada fila salen de ahí.
- **`player_id`:**
  - Jugador con ese `wp_id` en `players`: su `id`.
  - Si no, y su `wp_id` está en `pairs`:
    - con `player_id`, ese (entra en `wp_ids`);
    - con `player_id` vacío, un jugador nuevo con el nombre de la web.
  - Si no, si es rival: un jugador nuevo con el nombre de la web.
  - Si no (Laredo), vacío y una propuesta.
- **Ids nuevos:** `reference.next_id(players)` en adelante, en orden de `split` y `num`.
- **Errores (`LineupError`), solo con las filas del fichero que se usan en este partido:**
  - un `player_id` que no existe;
  - un `player_id` que ya tiene otro `wp_id`;
  - un `player_id` repetido;
  - un `wp_id` de la web que en `players` es de un jugador distinto del que dice el fichero.
- **Propuestas:** candidatos = jugadores con `wp_id` vacío cuyo `normalize_name` de `name`, `fullname` o algún alias (`instat_alias`, `catapult_alias`) es igual al del nombre de la web.
  - Uno o varios: una línea `'<wp_id>,<player_id>  # <nombre web> = <name>'` por candidato.
  - Ninguno: `'<wp_id>,  # <nombre web>: alta'`.
- **`player`:** `name` de `players` si hay `player_id` (o el nombre nuevo); si no, el nombre de la web.
- **Filas de `games_players`:**
  - Claves: `competition_id`, `day`, `game_id` de `game`; `split` y `num` de la web.
  - Comparar con `stored` por `split` + `num` en `player_id`, `player`, `team_id`, `team`, `played`, `started`, `minutes`, `cards_yellow`, `cards_red`, `goals`. Dos valores ausentes son iguales, y `80` es igual a `80.0`.
  - Un cambio es `'<equipo> dorsal <n>: <columna> <guardado> → <nuevo>[, …]'`, con `reference.show_value`.
  - Sobran las guardadas cuyo `split` + `num` no está.
- **Avisos:**
  - `'La web da <a>-<b> y teams_games <c>-<d>'` si el marcador guardado existe y no coincide (orden equipo-rival);
  - `'teams_games aún no tiene marcador de este partido'` si está vacío.

**Líneas de `describe_lineup_plan`**, en este orden:
1. `Partido de la web: <event_id> (<local> <g>-<g> <visitante>)`
2. `Jugadores ya emparejados: <known>`
3. `Parejas del fichero que se escribirán: <len(wp_ids)>`
4. `Jugadores nuevos: <n> (<nombres>)`, sin paréntesis si son 0
5. `Jugadores del <team> sin pareja: <n>`
6. Una línea `Para players-wp.csv: <propuesta>` por propuesta
7. `Filas de games_players nuevas: <n>`
8. `Filas de games_players cambiadas: <n>`
9. Una línea `Cambio: …` por cambio
10. `Filas de games_players que sobran: <n>`
11. Una línea `Aviso: …` por aviso

- [ ] **Step 1: Escribir los tests que fallan**, añadidos a `tests/test_football_lineups.py`.
  - `GAME`: dict con `competition_id` 3, `day` 12, `game_id` 99, `team_id` 1, `team` `'CD Laredo'`, `code` `'CDL'`, `rival_id` 2, `rival` `'CD Bezana'`, `rival_code` `'BEZ'`, `score_team` 2, `score_rival` 1.
  - `PLAYERS`: un marco de `players` con tres filas.
    - `id` 5, `name` `'Iker López'`, `instat_alias` `['Primo']`, `wp_id` 19185.
    - `id` 6, `name` `'Mario Sanmillán'`, `catapult_alias` `['Sanmi']`, `wp_id` vacío.
    - `id` 7, `name` `'David'`, `wp_id` vacío.
  - `plan(**overrides)` llama a `build_lineup_plan` con esos datos y marcos vacíos de `pairs` y `stored`, salvo los que se le pasen.

```python
def test_parse_game_key_reads_competition_day_and_team():
    """La clave de partido da la competición, la jornada y el equipo."""
    assert lineups.parse_game_key('es-2627-5-3-12-cdl') == (['es', 2627, 5, 3], 12, 'cdl')
    with pytest.raises(lineups.LineupError, match='no tiene la forma'):
        lineups.parse_game_key('es-2627-5-3-cdl')


def test_the_event_is_the_one_whose_two_names_match_exactly():
    """De los partidos del día se elige el de los dos equipos exactos; el femenino del mismo día no cuenta."""
    women = wp_samples.timeline(home=('SD Villaescusa Femenino', 'VIL', 3, []), away=('CD Laredo Femenino', 'CDF', 4, []))
    assert lineups.choose_event({27302: women, 26903: wp_samples.GAME_TIMELINE}, 'CD Laredo', 'CD Bezana') == 26903
    with pytest.raises(lineups.LineupError, match='No hay un único partido de la web entre CD Laredo y CD Bezana'):
        lineups.choose_event({27302: women}, 'CD Laredo', 'CD Bezana')
    with pytest.raises(lineups.LineupError, match='26903'):
        lineups.choose_event({26903: wp_samples.GAME_TIMELINE, 26904: wp_samples.GAME_TIMELINE}, 'CD Laredo', 'CD Bezana')


def test_a_name_match_alone_never_writes_a_laredo_player():
    """Un jugador del Laredo cuyo nombre coincide con uno de `players` solo recibe una propuesta, no su `wp_id`."""
    result = plan()
    assert result['wp_ids'].empty
    assert '17342,6  # Sanmi = Mario Sanmillán' in result['proposals']
    assert '21985,7  # David = David' in result['proposals']
    assert set(result['new_players']['name']) == {'Rumenov', 'Fresno'}      # solo los rivales
    rows = result['games_players'].set_index(['split', 'num'])
    assert pd.isna(rows.loc[(1, 6), 'player_id']) and rows.loc[(1, 6), 'player'] == 'Sanmi'
    assert rows.loc[(1, 9), 'player_id'] == 5 and rows.loc[(1, 9), 'player'] == 'Iker López'   # por wp_id


def test_the_pairs_file_writes_the_wordpress_id_or_adds_the_player():
    """Una fila del fichero con `player_id` escribe el `wp_id`; con `player_id` vacío da de alta al jugador."""
    pairs = pd.DataFrame({'wp_id': [17342, 26881], 'player_id': pd.array([6, None], dtype='Int64')})
    result = plan(pairs=pairs)
    assert result['wp_ids'].values.tolist() == [[6, 17342]]
    added = result['new_players'].set_index('wp_id')
    assert added.loc[26881, 'name'] == wp_samples.GAME_TIMELINE_NAMES[26881] and added.loc[26881, 'id'] == 10
    assert result['new_players'].id.tolist() == [8, 9, 10]                   # Bezana 1, Bezana 10, Laredo 24


@pytest.mark.parametrize('pairs, word', [
    ({'wp_id': [17342], 'player_id': [99]}, 'no existe'),
    ({'wp_id': [17342], 'player_id': [5]}, 'ya tiene'),
    ({'wp_id': [17342, 21985], 'player_id': [6, 6]}, 'repetido'),
    ({'wp_id': [19185], 'player_id': [6]}, '19185'),
])
def test_pairs_that_contradict_the_database_stop_the_plan(pairs, word):
    """Un fichero que apunta a un jugador inexistente, ya emparejado o repetido, o que contradice un `wp_id`, para el plan."""
    with pytest.raises(lineups.LineupError, match=word):
        plan(pairs=pd.DataFrame(pairs).astype({'player_id': 'Int64'}))


def test_pairs_of_players_who_are_not_in_this_game_are_ignored():
    """Las filas del fichero de jugadores que no juegan este partido no se usan ni se comprueban."""
    assert plan(pairs=pd.DataFrame({'wp_id': [1], 'player_id': pd.array([99], dtype='Int64')}))['wp_ids'].empty


def test_rows_that_left_the_web_are_deleted_only_for_this_game():
    """Una fila guardada de ese partido que ya no está en la web sobra; las iguales no cambian y las distintas sí."""
    first = plan()['games_players']
    stored = pd.concat([first, first.iloc[[0]].assign(num=77)], ignore_index=True)
    stored.loc[stored.num == 9, 'minutes'] = 80
    result = plan(stored=stored)
    assert result['extra'].values.tolist() == [[0, 77]]
    assert result['games_players'].num.tolist() == [9]
    assert result['changes'] == ['CD Laredo dorsal 9: minutes 80 → 93']


def test_the_description_lists_proposals_and_warns_about_the_score():
    """El plan dice qué se emparejó, qué se propone y avisa si el marcador de la web no es el guardado."""
    result = plan(game=dict(GAME, score_team=3))
    lines = lineups.describe_lineup_plan(result, 26903, dict(GAME, score_team=3))
    assert lines[:5] == ['Partido de la web: 26903 (CD Bezana 1-2 CD Laredo)', 'Jugadores ya emparejados: 1',
                         'Parejas del fichero que se escribirán: 0', 'Jugadores nuevos: 2 (Rumenov, Fresno)',
                         'Jugadores del CD Laredo sin pareja: 4']
    assert 'Para players-wp.csv: 17342,6  # Sanmi = Mario Sanmillán' in lines
    assert lines[-1] == 'Aviso: La web da 2-1 y teams_games 3-1'


def test_get_team_game_finds_the_game_with_both_names(monkeypatch):
    """El partido de un equipo en una jornada sale con su `id`, sus nombres y los del rival."""
    ...  # sustituir utils.get_competition, utils.get_competitions_teams (CD Laredo/CDL 1, CD Bezana/BEZ 2) y TeamsGames.get_row
```

El último test se escribe completo: `get_team_game(['es', 2627, 5, 3], 12, 'cdl')` da `game_id` 99, `team` `'CD Laredo'`, `rival_code` `'BEZ'`. Con `get_row` devolviendo `None`, da `ValueError` con `'No hay partido de CDL en la jornada 12 de es-2627-5-3 en teams_games'`.

Con `PLAYERS`, el 9 (`wp_id` 19185) ya está emparejado y el 13, el 6, el 20 y el 24 no. Hay propuestas con candidato para el 6 (`Sanmi` es alias del jugador 6) y el 20 (`David`), y de alta para el 13 y el 24.

- [ ] **Step 2:** `python -m pytest tests/test_football_lineups.py -q` → FAIL.
- [ ] **Step 3:** Implementar `get_team_game` y `mtpy/lib/lineups.py`.
- [ ] **Step 4:** `python -m pytest -q` → todo PASS.
- [ ] **Step 5: Commit** de los ficheros de la tarea, asunto «Alineaciones: emparejar los jugadores de la web y calcular qué escribir».

---

### Task 4: Job `WpGamesPlayers`

**Files:**
- Create: `mtpy/jobs/WpGamesPlayers.py`, `data/reference/players-wp.csv` (solo la cabecera `wp_id,player_id`)
- Test: `tests/test_football_lineups.py`

**Interfaces:**
- Consumes: `lineups.*`, `wordpress.find_events`, `read_timeline`, `parse_players`, `timeline_teams`, `utils.get_team_game`; `Reference.show` y `Reference.write_frame`.
- Produces: `WpGamesPlayers`, subclase del job `Reference`, con `run(self, game: str = None, event: int = None, apply: bool = False, **kwargs)` y `lines`.
  - Importa el padre con `from . import Reference as ReferenceJob`, por el registro perezoso; así se hizo en `VeoGamesEvents`.

**Pasos de `run`:**
1. Comprobaciones antes de leer nada:
   - sin `game`: `ValueError('Falta el parámetro "game" (<torneo>-<temporada>-<nivel>-<grupo>-<jornada>-<equipo>), por ejemplo es-2627-5-3-12-cdl')`;
   - `apply` no booleano: el error de `reference`;
   - `event` que no es entero ni vacío: `ValueError('El parámetro "event" debe ser el número del partido en la web')`.
2. Leer:
   - el partido: `parse_game_key`, y después `get_team_game`; sin `date`, `LineupError('El partido no tiene fecha en teams_games')`;
   - `read_pairs(self.app.data)`;
   - `Players().get_results(formatted=True)`;
   - `GamesPlayers().get_results(query={'filters': ['game_id = <id>']}, formatted=True)`.
3. Elegir el evento:
   - con `event`, `read_timeline(event)`, comprobando con `choose_event({event: timeline}, …)`;
   - sin él, `find_events(date)` y un `read_timeline` por evento, y `choose_event`.
4. `parse_players`, `timeline_teams`, `build_lineup_plan`, y `show` de cada línea de `describe_lineup_plan`.
5. Línea final y escritura, como `Reference`:
   - sin nada que escribir (`wp_ids`, `new_players`, `games_players` y `extra` vacíos): con `apply`, `Players().reset_autokey()`; después `'No hay nada que escribir'`;
   - sin `apply`: `'No se ha escrito nada. Para aplicar el plan, repite con "apply": true'`;
   - con `apply`:
     1. un `UPDATE` por fila de `wp_ids` con `Players().execute`;
     2. `write_frame(Players(), new_players)`;
     3. `write_frame(GamesPlayers(), games_players)`;
     4. el `DELETE`, si hay `extra`, en una sola sentencia exacta: `DELETE FROM football.games_players WHERE "game_id" = <id> AND ("split", "num") IN ((<s>, <n>), …)`;
     5. `Players().reset_autokey()`;
     6. `'Plan aplicado'`.

- [ ] **Step 1: Escribir los tests que fallan**, con una fixture `lineup_app`. Parte de `football_app` y devuelve un `types.SimpleNamespace` con `db`, `calls`, `resets`, `tables` y `write_pairs`:
  - registra `data` con un `FileSystem` sobre `tmp_path`; `write_pairs(texto)` escribe `reference/players-wp.csv`;
  - sustituye `get_team_game` (donde lo use el job) por una función que devuelve `GAME` de la tarea 3 con `date` `pd.Timestamp('2026-11-21')`;
  - sustituye `wordpress.find_events` por `[{'id': 27302}, {'id': 26903}]` y `wordpress.read_timeline` por el mapa `{27302: femenino, 26903: GAME_TIMELINE}`;
  - `calls` anota cada llamada a esas tres funciones;
  - sustituye `Players.get_results` y `GamesPlayers.get_results` por `tables['Players']` (al empezar, `PLAYERS` de la tarea 3) y `tables['GamesPlayers']` (vacío);
  - sustituye `Model.reset_autokey` por un registro de tablas en `resets`.

```python
def test_the_job_shows_the_plan_and_writes_nothing_without_apply(lineup_app):
    """Sin `apply` el job lee la web, enseña el plan y no envía ninguna sentencia."""
    job = jobs.WpGamesPlayers()
    job.dispatch(game='es-2627-5-3-12-cdl')
    assert lineup_app.db.statements == [] and lineup_app.resets == []
    assert job.lines[0] == 'Partido de la web: 26903 (CD Bezana 1-2 CD Laredo)'
    assert job.lines[-1] == 'No se ha escrito nada. Para aplicar el plan, repite con "apply": true'


def test_the_job_writes_players_then_games_players_and_resets_the_sequence(lineup_app):
    """Con `apply` y una pareja en el fichero: `UPDATE` de `wp_id`, jugadores nuevos, filas del partido y secuencia."""
    lineup_app.write_pairs('wp_id,player_id\n17342,6\n')
    job = jobs.WpGamesPlayers()
    job.dispatch(game='es-2627-5-3-12-cdl', apply=True)
    update, new_players, rows = lineup_app.db.statements
    assert update == 'UPDATE football.players SET "wp_id" = 17342 WHERE "id" = 6'
    assert new_players.startswith('INSERT INTO football.players ') and 'ON CONFLICT ("id")' in new_players
    assert rows.startswith('INSERT INTO football.games_players ') and 'ON CONFLICT ("competition_id", "day", "game_id", "split", "num")' in rows
    assert lineup_app.resets == ['football.players'] and job.lines[-1] == 'Plan aplicado'


def test_rows_that_left_the_web_are_deleted_by_name(lineup_app):
    """Las filas que sobran se borran con una sentencia que nombra el partido y cada dorsal."""
    ...  # guardadas = las que da la web + (0, 77); con apply, la última sentencia es el DELETE exacto


def test_a_second_run_has_nothing_to_write(lineup_app):
    """Con todo ya escrito, el job no envía ninguna escritura y lo dice."""
    ...  # players y games_players simulados con el resultado del primer plan


def test_an_explicit_event_skips_the_search_by_date(lineup_app):
    """Con `event` se lee ese partido y no se buscan los del día."""
    ...  # find_events no se llama; read_timeline solo con 26903


@pytest.mark.parametrize('params, word', [({}, 'game'), ({'game': 'es-2627-5-3-12-cdl', 'apply': 'true'}, 'apply'),
                                          ({'game': 'es-2627-5-3-12-cdl', 'event': 'x'}, 'event')])
def test_bad_parameters_stop_the_job_before_reading(lineup_app, params, word):
    """Un parámetro que falta o no tiene el tipo esperado para el job antes de leer la web o la base de datos."""
    with pytest.raises(ValueError, match=word):
        jobs.WpGamesPlayers().dispatch(**params)
    assert lineup_app.calls == []
```

  Los tests con `...` se escriben completos con lo que dice su comentario.

- [ ] **Step 2:** `python -m pytest tests/test_football_lineups.py -q` → FAIL (`No module named 'mtpy.jobs.WpGamesPlayers'`).
- [ ] **Step 3:** Implementar el job y el fichero de parejas vacío.
- [ ] **Step 4:** `python -m pytest -q` → todo PASS.
- [ ] **Step 5: Commit**, asunto «Job wp_games_players: jugadores del partido desde la web del club».

---

### Task 5: Etiquetas de Veo (`veo-models.csv` y el job `reference`)

**Files:**
- Create: `data/reference/veo-models.csv`
- Modify: `mtpy/lib/reference.py`, `mtpy/jobs/Reference.py`
- Test: `tests/test_football_reference.py`

**Interfaces:**
- **En `reference.py`:**
  - `VEO_MODELS_FILE = 'reference/veo-models.csv'` y `VEO_MODELS_COLUMNS` (las de `VeoModels`, en su orden).
  - `read_veo_models(fs: FileSystem) -> Optional[pd.DataFrame]`. Sin fichero, `None`. Errores de fichero con `ReferenceFileError` que nombra la fila:
    - falta una columna;
    - `model` + `pos` repetido;
    - `name` vacío;
    - `pos` no entero.
  - `plan_veo_models(rows: pd.DataFrame, stored: pd.DataFrame) -> pd.DataFrame`: las filas nuevas o con alguna columna distinta (valores ausentes iguales entre sí); nunca borra.
- **En `Reference.run`:**
  - si `read_veo_models(self.app.data)` no es `None`, lee `VeoModels().get_results(formatted=True)` y añade después de las líneas de `describe_plan` la línea `'Etiquetas de Veo nuevas o cambiadas: <n>'`;
  - el «nada que escribir» cuenta también estas filas;
  - con `apply`, `write_frame(models.VeoModels(), …)` después de `teams_games` y antes de las secuencias;
  - sin fichero, el job hace exactamente lo de antes: no lee `veo_models` ni añade la línea.
- **Contenido de `veo-models.csv`** (`aggr` `sum`; `level` 1; `sign` `pos`, salvo los que son malos para el equipo: `foul`, `penalty`, `loss`, `out`, `wide`, `bad_control`; etiquetas en español e inglés, borrador que revisa Luis):
  - `Actions`: una fila por cada valor de `veo.KNOWN_ACTIONS`, en su orden, con `source` = el `eventType` original de Veo (`FootballTackleTarget` para `tackle_target`, `pass` para `pass`; la lista de 4.2 del diseño del conector) y `section` = el `event_type` al que da lugar (`pass`, `shot`, `foul`, `duel`, `interception`, `pickup`) o vacío.
  - `EventTypes`: `pass`, `shot`, `foul`, `duel`, `interception`, `pickup`.
  - `Events`: `pass`, `throwin`, `goal_kick`, `free_kick_pass`, `corner_pass`, `shot`, `free_kick_shot`, `penalty_shot`, `foul`, `penalty`, `duel`, `tackle`, `dribble`, `interception`, `interception_pass`, `pickup`, con `section` = su `event_type`.
  - `Outcomes`: `completed`, `loss`, `interception`, `out`, `foul`, `shot`, `goal`, `recovery`, `posession`, `saved`, `wide`, `penalty`.

- [ ] **Step 1: Escribir los tests que fallan:**
  - `test_veo_models_file_names_the_whole_vocabulary`: el fichero versionado se lee sin error; los `name` de `Actions` son `veo.KNOWN_ACTIONS` y los de cada otro modelo son las listas de arriba.
  - `test_veo_models_that_break_the_format_are_rejected`: parametrizado con columna ausente, `model` + `pos` repetido, `name` vacío y `pos` no entero.
  - `test_veo_models_plan_has_new_and_changed_rows_only`: un guardado igual salvo una etiqueta da una fila; repetirlo con lo escrito da cero.
  - `test_reference_writes_veo_models_after_the_season`: con el fichero en `data/`, `apply` envía competiciones, enlaces, partidos y, por último, `INSERT INTO football.veo_models … ON CONFLICT ("model", "pos")`, y el plan trae la línea de etiquetas.
  - `test_reference_without_veo_models_file_does_not_read_the_table`: `VeoModels.get_results` sustituido por una función que falla si se llama; el job funciona.
  - Los tests existentes de `reference` no cambian y siguen pasando.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Implementar y escribir el CSV.
- [ ] **Step 4:** `python -m pytest -q` → todo PASS.
- [ ] **Step 5: Commit**, asunto «Etiquetas de Veo en veo_models desde data/reference con el job reference».

---

### Task 6: Carga del partido y cruce con los jugadores (`mtpy/lib/veo_game.py`)

**Files:**
- Create: `mtpy/lib/veo_game.py`, `tests/test_football_veo_game.py`

**Interfaces:**
- Consumes: `utils.get_team_game`; los modelos `GamesPlayers`, `VeoGamesActions`, `VeoGamesEvents`, `VeoModels`; `tests/veo_samples.make_actions`, `veo.build_events` en los tests.
- Produces:
  - `class VeoGameError(ValueError)`.
  - `@dataclass VeoGame`: `game: dict`, `players: pd.DataFrame`, `actions: pd.DataFrame`, `events: pd.DataFrame`, `labels: dict[str, dict[str, str]]`, `warnings: list[str]`.
  - `load_game(competition: str, day: int, team: str, lang: str = 'es') -> VeoGame`, con `competition` = `'es-2627-5-3'`.
    - Carga `get_team_game`, `games_players` de ese `game_id`, y las acciones y eventos del partido con los filtros de `VeoGamesEvents.read_task` (`competition_id`, `day`, `game_id`).
    - Carga las etiquetas de `veo_models`: `labels[model][name] = lang_<lang>`, o el propio `name` si falta.
    - Acciones y eventos pasan por `attach_players`.
    - Sin eventos: `VeoGameError('El partido no tiene eventos de Veo: ejecuta antes los pipelines veo_games_actions y veo_games_events de ese partido')`.
    - Sin filas en `games_players`: aviso `'El partido no tiene jugadores en games_players: ejecuta wp_games_players; se sigue solo con dorsales'`.
    - Sin `veo_models`: aviso `'veo_models está vacía: las etiquetas son los nombres internos'`.
    - Cada aviso se imprime y se guarda en `warnings`.
  - `attach_players(frame: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame`: añade o sustituye `player`, `player_id`, `started` y `minutes`, cruzando por `team_id` + `num`. Sin coincidencia, los cuatro vacíos.
  - `unknown_numbers(frame: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame`: `team_id`, `num`, `events` (cuántas filas), de los dorsales con fila en `frame` que no están en `players`, ordenado.
  - `label(labels: dict, model: str, name: str) -> str`.

- [ ] **Step 1: Escribir los tests que fallan**

```python
def test_attach_players_puts_name_and_minutes_by_team_and_number():
    """Cada evento recibe el nombre, si fue titular y los minutos del jugador de su equipo con ese dorsal."""
    events = make_events({'team_id': 1, 'num': 9}, {'team_id': 2, 'num': 9})
    players = pd.DataFrame({'team_id': [1, 2], 'num': [9, 9], 'player_id': [5, 8], 'player': ['Primo', 'Rival'],
                            'started': [1, 0], 'minutes': [89, 30]})
    out = veo_game.attach_players(events, players)
    assert out[['team_id', 'player', 'started', 'minutes']].values.tolist() == [[1, 'Primo', 1, 89], [2, 'Rival', 0, 30]]


def test_attach_players_leaves_unknown_numbers_empty_and_counts_them():
    """Un dorsal de Veo que no está en `games_players` queda sin jugador y aparece en el recuento."""
    events = make_events({'team_id': 1, 'num': 9}, {'team_id': 1, 'num': 99}, {'team_id': 1, 'num': 99})
    players = pd.DataFrame({'team_id': [1], 'num': [9], 'player_id': [5], 'player': ['Primo'], 'started': [1], 'minutes': [89]})
    out = veo_game.attach_players(events, players)
    assert pd.isna(out.loc[out.num == 99, 'player']).all()
    assert veo_game.unknown_numbers(events, players).values.tolist() == [[1, 99, 2]]


def test_load_game_brings_game_players_events_and_labels(fresh_app, monkeypatch):
    """La carga junta el partido, sus jugadores, sus eventos con nombre y las etiquetas en el idioma pedido."""
    ...  # sustituir get_team_game, y get_results de GamesPlayers, VeoGamesActions, VeoGamesEvents y VeoModels


def test_load_game_without_events_says_what_to_run(fresh_app, monkeypatch):
    """Sin eventos de Veo cargados, el error dice qué pipelines ejecutar."""
    ...


def test_load_game_without_players_warns_and_goes_on_with_numbers(fresh_app, monkeypatch):
    """Sin `games_players` del partido, se avisa y los eventos quedan solo con dorsal."""
    ...
```

  - `make_events(*rows)` es un ayudante del test: `veo.build_events(make_actions(…))` con pases simples.
  - Los tests con `...` se escriben completos y comprueban:
    - los filtros de las consultas;
    - `game['rival']`;
    - una etiqueta en español;
    - el texto exacto del error y del aviso.

- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `python -m pytest -q` → todo PASS.
- [ ] **Step 5: Commit**, asunto «Partido de Veo: cargar el partido y cruzar los eventos con sus jugadores».

---

### Task 7: Datos de cada gráfico (`mtpy/lib/veo_game.py`)

**Files:**
- Modify: `mtpy/lib/veo_game.py`
- Test: `tests/test_football_veo_game.py`

**Interfaces** (todas puras; reciben los eventos ya cruzados):
- `summary(events: pd.DataFrame, game: dict, labels: dict) -> pd.DataFrame`.
  - Índice: `event_type` y `event`, con etiquetas.
  - Columnas: los nombres de los dos equipos (el del parámetro primero), con el recuento, y `<equipo> %` con el porcentaje de `success` = 1 sobre los eventos con `success` conocido.
- `mean_positions(events: pd.DataFrame, team_id: int, split: Optional[int] = None) -> pd.DataFrame`.
  - Índice: `num`.
  - Columnas: `cx`, `cy`, `events`, `player`, `started`.
  - Sin porteros (`position == 'gk'`).
- `passes(events: pd.DataFrame, team_id: int) -> dict[str, pd.DataFrame]`.
  - Claves: `'completed'` (origen), `'received'` (destino de los completados), `'failed'` (origen) y `'destinations'` (destino de los fallidos).
  - Cada marco tiene `cx`, `cy`; los destinos salen de `dx`, `dy` renombrados.
  - Solo eventos `event_type == 'pass'` de ese equipo, con `success` 1 o 0.
- `pass_network(events: pd.DataFrame, team_id: int, min_count: int = 1) -> tuple[pd.DataFrame, pd.DataFrame]`.
  - Nodos: índice `num`; columnas `cx`, `cy` (posición media de todos sus eventos), `passes` (completados que da o recibe) y `started`.
  - Aristas: `num`, `dnum`, `count`, de pases completados con `dnum`, con `count >= min_count`.
- `losses(events, team_id)` y `recoveries(events, team_id)`: eventos con `outcome` `loss` y `recovery`, respectivamente.
- `shots(events, team_id)`: eventos `event_type == 'shot'`.
- `flip(frame: pd.DataFrame) -> pd.DataFrame`: `cx` → 105 − `cx`, `cy` → 68 − `cy`, y lo mismo con `dx`, `dy`. Sirve para dibujar al rival en el mismo campo.
- `clip(events: pd.DataFrame, tsec: float, before: float = 5, after: float = 5) -> pd.DataFrame`: los eventos con `tsec` en `[tsec − before, tsec + after]`.
- `video_path(game: dict) -> str`: `veo/<torneo>-<temporada>/<CÓDIGO>/veo-video-<torneo>-<temporada>-<nivel>-<grupo>-<jornada a dos cifras>-<código>-<h|a>-<código rival>.mp4`, con los códigos en minúsculas salvo la carpeta. Es el nombre del CSV del pipeline con `veo-video-` y `.mp4`.
  - Para el partido de trabajo: `veo/es-2627/CDL/veo-video-es-2627-5-3-12-cdl-a-bez.mp4`.

- [ ] **Step 1: Escribir los tests que fallan**, uno por función, con eventos sintéticos de valores redondos.
  - `summary` con dos pases (uno completado) y un tiro de cada equipo: recuentos y 50 %.
  - `mean_positions` sin el portero.
  - `passes` con un pase completado de (40, 30) a (60, 30) y uno fallido de (50, 34) a (70, 20).
  - `pass_network` con 8→9 dos veces y 9→8 una, y `min_count=2`, deja solo 8→9.
  - `flip((5, 4))` da `(100, 64)`.
  - `clip` en los bordes del intervalo.
  - `video_path` con la jornada 5, que da `05`.
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** `python -m pytest -q` → PASS.
- [ ] **Step 5: Commit**, asunto «Partido de Veo: datos de resumen, posiciones, pases, pérdidas, recuperaciones, tiros y clips».

---

### Task 8: El cuaderno `notebooks/VeoEventsGame.ipynb`

**Files:**
- Create: `notebooks/VeoEventsGame.ipynb`, `tests/test_football_veo_notebook.py`

**Interfaces:**
- Consumes: `veo_game.*`; de `mtpy/lib/utils.py`, `plot_pitch_scatter`, `plot_pitch_heatmap`, `plot_pitch_heatmap_grid`, `plot_pitch_clip`, `build_pitch`, `video_extract_event` y `video_extract_frame`; de `mtpy/core/utils/dataviz.py`, `create_figure`, `plot_figure`, `print_df` y `show_summary`. Leer sus firmas antes de usarlas: sus opciones se resuelven con `get_params`, y un nombre de opción mal escrito se ignora sin error (`CLAUDE.md`, «Plotting»).

**Contenido**, con secciones Markdown `## Datos`, `## Resumen`, `## Mapas`, `## Jugador`, `## Pases`, `## Pérdidas y recuperaciones`, `## Tiros`, `## Clips`:
- **Primera celda:**
  - `%matplotlib inline`;
  - `sys.path.append('..')` (el cuaderno está en `notebooks/`);
  - imports de `mtpy.lib.veo_game`, `mtpy.lib.utils` y `mtpy.core.utils.dataviz`;
  - `mtpy.run()`.
- **Parámetros:** `tournament = 'es'`, `season = 2627`, `level = 5`, `group = 3`, `sel_team = 'cdl'`, `day = 12`, `lang = 'es'`.
- **Datos:** `game = veo_game.load_game(...)`. Enseña el partido, la tabla de jugadores de los dos equipos (dorsal, nombre, titular, minutos, goles, tarjetas), los avisos y los dorsales sin jugador.
- **Resumen:** `print_df(summary(...))`.
- **Mapas:**
  - mapas de calor de cada equipo y parte, sin porteros;
  - posiciones medias por dorsal con los titulares en color pleno y los suplentes en claro, como las celdas 18–21 de `InstatEventsGame`.
- **Jugador:** `sel_num`, sus eventos por minuto y mapas de calor por tramos de 10 minutos (celdas 22–23).
- **Pases:**
  - los cuatro mapas de calor de `passes`;
  - la red de pases con `pass_network` (mplsoccer, como la celda 29);
  - las flechas de pases completados coloreadas por `dadv` y las de todos los pases por éxito (celdas 30–31).
- **Pérdidas y recuperaciones:** puntos con dorsal (celdas 38 y 41), sin jugadas.
- **Tiros:** puntos con flecha a portería, con un color por desenlace (celda 44).
- **Clips:**
  - un momento elegido por `tsec`;
  - la tabla de `clip`, y `plot_pitch_clip`;
  - `video_extract_event` y `video_extract_frame` sobre `veo_game.video_path(game.game)` si existe en `files/`; si no, un mensaje con la ruta esperada.

**Cómo se escribe:**
- Se genera con un script de un solo uso que usa `nbformat` y no se versiona.
- Sin salidas ni `execution_count`.
- `*.ipynb` va por Git LFS: comprobar con `git lfs ls-files` después del `git add`.

- [ ] **Step 1: Escribir los tests que fallan**, en `tests/test_football_veo_notebook.py`, leyendo el cuaderno como JSON:
  - tiene las ocho secciones en ese orden;
  - ninguna celda tiene salidas ni `execution_count`;
  - cada celda de código, quitadas las líneas que empiezan por `%`, compila con `ast.parse`;
  - cada `from mtpy… import a, b` del cuaderno importa y los nombres existen;
  - cada `veo_game.<función>` y `utils.<función>` que se llama existe;
  - no hay `mtpy.lib.football`, `mtpy.helpers` ni `mtpy.lib.instat`.
- [ ] **Step 2:** FAIL (no existe el cuaderno).
- [ ] **Step 3:** Generar el cuaderno.
- [ ] **Step 4:** `python -m pytest -q` → todo PASS.
- [ ] **Step 5: Commit**, asunto «Cuaderno VeoEventsGame: un partido de Veo como InstatEventsGame».

---

### Task 9: Comprobación con el partido real y documentación

**Files:**
- Create: `tests/test_football_veo_game_sample.py`
- Modify: `CLAUDE.md`, `docs/ROADMAP.md`

**Step 1: el test del partido real**, que se salta si falta el CSV de Veo (`files/events/…` o `files/veo/…`, como `tests/test_football_veo_sample.py`) o cualquiera de los dos JSON de `files/wordpress/`. No abre conexión ni red:
- `parse_players` del `timeline` da 16 jugadores del Bezana (`split` 0) y 20 del Laredo (`split` 1), con 11 titulares cada uno.
- `timeline_teams` da `CD Bezana` 1 y `CD Laredo` 3.
- Los goles de `parse_players` suman 1 y 3.
- Con las acciones y eventos de Veo (`veo.build_events` sobre `GAME` y `TEAM_NAMES` de `tests/veo_samples.py`, donde 1 es el Laredo y 2 el Bezana), `unknown_numbers` frente a los jugadores de la web da vacío. Para eso se cruza el `team_id` de Veo con el lado de la web: Laredo es `split` 1 y Bezana `split` 0.

Si una cifra no cuadra, no se retoca nada para que cuadre: se averigua qué está mal y se deja escrito.

**Step 2: documentación:**
- `CLAUDE.md`:
  - el job `wp_games_players` (qué lee, plan en seco, `apply`, `players-wp.csv` como única vía para el Laredo, rivales que se crean, el `DELETE` de las filas que sobran, `requests` con `timeout`, nunca ejecutado);
  - `players.wp_id` y `veo_models`, que hay que crear en cada base de datos (diseño 6.6);
  - `veo-models.csv` en el job `reference`;
  - `mtpy/lib/wordpress.py`, `lineups.py` y `veo_game.py` en «Architecture»;
  - el cuaderno y que se versiona sin ejecutar;
  - las órdenes nuevas en «Commands»;
  - los tests nuevos en el párrafo de tests;
  - `files/wordpress/`.
- `docs/ROADMAP.md`, Proyecto 1: una línea que enlace este diseño y este plan, y la puesta en marcha (6.6 del diseño), que decide Luis.

**Step 3:** `python -m pytest -q && python -m compileall -q mtpy` → todo PASS y sin salida.

**Step 4: Commit**, asunto «Cuaderno de un partido de Veo comprobado con el partido real y documentado».

---

## Después del plan

La puesta en marcha (sección 6.6 del diseño) no es parte de este plan: son ejecuciones contra una base de datos y las pide Luis, una a una. Tampoco lo es ejecutar el cuaderno ni mover el vídeo a `files/veo/`.
