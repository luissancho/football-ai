# Conector de eventos de Veo — plan de construcción

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cargar los eventos de un partido de Veo en dos tablas propias (acciones y eventos traducidos al formato propio) y dar de alta, desde ficheros versionados, la competición, los equipos y el partido que el conector necesita.

**Architecture:** La traducción son funciones puras sobre marcos de datos en `mtpy/lib/veo.py`. Dos pipelines con el patrón de `CatapultSessions` las usan: `VeoGamesActions` (CSV → acciones) y `VeoGamesEvents` (acciones → eventos). Los datos de referencia se leen y se planifican en `mtpy/lib/reference.py`, también puro, y el job `Reference` enseña el plan o lo aplica.

**Tech Stack:** Python 3.11.9 (pyenv global, sin virtualenv), pandas 2.2.2, numpy, openpyxl 3.1.5, pytest. Framework propio `mtpy`.

**Spec:** `docs/superpowers/specs/2026-12-01-veo-events-design.md`. Las reglas de traducción están en sus secciones 6.3 y 6.4; este plan no las repite, las cita.

## Global Constraints

- **Nada contra la base de datos.** No se ejecuta `pipeline.py`, `job.py`, `worker.py`, un cuaderno ni nada que llame a `mtpy.run()`: `.env` apunta a producción. Todo se comprueba con `python -m pytest -q`, que no abre conexión. No se lee ni se imprime `.env`.
- **No se tocan** `mtpy/core/`, `mtpy/lib/instat.py`, `mtpy/pipelines/CatapultSessions.py` ni los pipelines `Instat*`. El código nuevo no importa `mtpy.lib.instat`.
- **Sin paquetes nuevos** y sin instalar ni actualizar nada en el entorno global.
- **El repositorio es público:** no se versiona ningún CSV real de Veo ni fragmentos suyos. Los tests usan filas sintéticas.
- Identificadores en inglés. Texto para el usuario (motivos de fallo, líneas de resumen, plan del job) en español.
- Docstring numpydoc en inglés (`Parameters` / `Returns`) y anotaciones de tipo en cada función nueva. Docstring de cada test: una frase en español que diga qué debe cumplirse.
- `pytest.ini` convierte `FutureWarning` en error: nada de `groupby(...).apply` sobre columnas de agrupación, `applymap` ni `fillna(method=...)`.
- Campo de 105×68. Vocabulario de eventos: el de la sección 6.4 del diseño, incluido `posession` con una sola «s».
- Tolerancias iniciales: 200 ms para agrupar filas, 3 s para saques y goles, 2 s para paradas, 5 s para «quién tiene el balón después».
- Trabajo en la rama `dev`. Un commit por tarea, con mensaje en español: una línea de asunto y un cuerpo que diga qué cambia, por qué, qué se verificó y qué no, terminado en `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`. Los `git commit -m` de las tareas dan solo el asunto. No se hace `push`.
- Si una cifra del partido real (tarea 11) no cuadra con una regla, no se retoca la regla hasta que cuadre: se averigua cuál de las dos está mal, se corrige esa y se deja escrito el motivo.

## Review Focus

Entradas que el diseño da por supuestas y que más fácilmente romperían el programa. Cada una tiene su test en la tarea que se indica.

1. **Filas sin coordenadas ni dorsal** (112 y 159 en el ejemplo): se cargan con esos campos vacíos y los eventos que salen de ellas no fallan ni inventan una posición. Tareas 3 y 6.
2. **Un fichero con un solo periodo** (media parte grabada): se carga; la comprobación de que los dos periodos tienen sentidos opuestos solo se aplica si hay dos. Tarea 2.
3. **El mismo dorsal en los dos equipos dentro de una disputa** (pasa en el ejemplo, dorsal 11 contra dorsal 11): las filas se emparejan por equipo y dorsal, nunca solo por dorsal. Tarea 7.
4. **Un chunk mal escrito** (`es-2627-5-3-12`): la ejecución termina como fallida con un mensaje, sin excepción y sin borrar nada. Tarea 4.
5. **Espacios sobrantes en la hoja de equipos** (`'CD Laredo '`): se recortan antes de comparar con la base de datos, porque un nombre que no coincide crea un equipo duplicado que el job nunca borra. Tarea 9.

## File Structure

| Fichero | Responsabilidad |
|---|---|
| `mtpy/lib/veo.py` (nuevo) | Constantes y traducción: leer la fuente, sentido del ataque, acciones, eventos. Sin `App` ni base de datos. |
| `mtpy/models/sources/football.py` | Añade `VeoGamesActions`: las 25 columnas del CSV. |
| `mtpy/models/football.py` | Añade `VeoGamesActions` y `VeoGamesEvents` (tablas). |
| `mtpy/pipelines/VeoGamesActions.py` (nuevo) | CSV de un partido → `football.veo_games_actions`. |
| `mtpy/pipelines/VeoGamesEvents.py` (nuevo) | Acciones del partido → `football.veo_games_events`. Hereda del anterior la identificación del partido y el borrado. |
| `mtpy/lib/reference.py` (nuevo) | Leer la hoja de equipos y los calendarios; calcular el plan. Sin `App` ni base de datos. |
| `mtpy/jobs/Reference.py` (nuevo) | Cargar lo que hay en la base de datos, enseñar el plan y, con `apply`, escribir. |
| `data/reference/` (nuevo) | Borrador de los dos ficheros de `es-2627`. |
| `tests/veo_samples.py` (nuevo) | Constructores de filas sintéticas para los tests de Veo. No es un fichero de tests. |
| `tests/conftest.py` | Recibe `RecordingAdapter` y `football_app` de `tests/test_football_pipelines.py`, sin cambiarlos, cuando un segundo fichero los necesita (tarea 10). |
| `tests/test_football_veo.py` (nuevo) | Tests de `mtpy/lib/veo.py` y de los modelos. |
| `tests/test_football_pipelines.py` | Tests de los dos pipelines, junto a los de Catapult. |
| `tests/test_football_reference.py` (nuevo) | Tests de `mtpy/lib/reference.py` y del job. |
| `tests/test_football_veo_sample.py` (nuevo) | Comprobación con el partido real; se salta si el fichero no está. |

En todos los tests de Veo: el equipo propio es `team_id` 1 (`CD Laredo`) y el rival `team_id` 2 (`CD Bezana`).

---

### Task 1: Modelos y lectura de la fuente

**Files:**
- Create: `mtpy/lib/veo.py`, `tests/veo_samples.py`, `tests/test_football_veo.py`
- Modify: `mtpy/models/sources/football.py` (al final), `mtpy/models/football.py` (tras `InstatGamesPlays`)

**Interfaces:**
- Produces, en `mtpy/lib/veo.py`:
  - `PITCH_DIM = (105, 68)`, `HALF_SECONDS = 2700`, `GROUP_TOLERANCE_MS = 200`, `RESTART_WINDOW_S = 3`, `GOAL_WINDOW_S = 3`, `SAVE_WINDOW_S = 2`, `NEXT_WINDOW_S = 5`.
  - `SOURCE_COLUMNS: dict[str, str]`, cabecera de Veo → columna propia, en el orden del CSV: `id`→`veo_id`, `matchId`→`match_id`, `team`→`team`, `eventType`→`event_type`, `outcome`→`outcome`, `periodId`→`period_id`, `periodTimeMs`→`period_time_ms`, `periodClock`→`period_clock`, `videoTimeMs`→`video_time_ms`, `videoClock`→`video_clock`, `x`→`x`, `z`→`z`, `playerJersey`→`player_jersey`, `createdAt`→`created_at`, `modifiedAt`→`modified_at`, `attr_degree`→`degree`, `attr_distance`→`distance`, `attr_receiver_id`→`receiver_id`, `attr_receiver_pts`→`receiver_pts`, `attr_receiver_timestamp_ms`→`receiver_time_ms`, `attr_receiver_x`→`receiver_x`, `attr_receiver_z`→`receiver_z`, `attr_receiver_jersey`→`receiver_jersey`, `attr_outcome`→`shot_outcome`, `attr_FootballAssist`→`assist`.
  - `KNOWN_ACTIONS: list[str]`, los 21 tipos ya convertidos: `pass`, `possession`, `duel`, `out_of_play`, `throw_in`, `interception`, `tackle`, `tackle_target`, `dribble_target`, `foul`, `dribble`, `goal_kick`, `foul_target`, `free_kick`, `shot`, `loose`, `save`, `kick_off`, `corner_kick`, `goal`, `penalty_kick`.
  - `ACTION_COLUMNS: list[str]` y `EVENT_COLUMNS: list[str]`: las columnas de las dos tablas, en el orden de la sección 6.3 y 6.4 del diseño.
  - `class VeoError(ValueError)`: su mensaje es el motivo, en español, que el pipeline enseña.
  - `to_action(event_type: str) -> str`
  - `parse_source(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]`: marco con las columnas de `SOURCE_COLUMNS` y lista de columnas de más.
- Produces, en `tests/veo_samples.py`:
  - `GAME = {'competition_id': 3, 'day': 12, 'id': 99, 'team_id': 1, 'team_rival_id': 2, 'loc': 'away', 'score_team': 3, 'score_rival': 1}` y `TEAM_NAMES = {1: 'CD Laredo', 2: 'CD Bezana'}`.
  - `veo_rows(*rows: dict) -> pd.DataFrame`: marco con las 25 cabeceras de Veo, una fila por diccionario. Valores por defecto de la fila `i`: `id` `'r<i>'`, `matchId` `'m1'`, `team` `'Own'`, `eventType` `'pass'`, `periodId` 1, `periodTimeMs` `i * 1000`, `videoTimeMs` = 985000 (periodo 1) o 4542000 (periodo 2) + `periodTimeMs`, `x` 0.5, `z` 0.5, `playerJersey` 8, relojes y `createdAt` `''`, y el resto `NaN`.

- [ ] **Step 1: Escribir `tests/veo_samples.py`** con `GAME`, `TEAM_NAMES` y `veo_rows`.

- [ ] **Step 2: Escribir los tests que fallan** en `tests/test_football_veo.py`

Las tareas 3 y 5 añaden a la última línea de la cabecera `GAME`, `TEAM_NAMES`, `match_rows` y `make_actions`.

```python
import pandas as pd
import pytest

from mtpy.lib import veo
from mtpy.models import football as models
from mtpy.models.sources import football as sources
from tests.veo_samples import veo_rows


def test_veo_models_follow_the_instat_event_tables(fresh_app):
    """Las tablas de Veo tienen su clave y sus columnas, y la de eventos es idéntica a la de Instat."""
    actions, events, instat = models.VeoGamesActions(), models.VeoGamesEvents(), models.InstatGamesEvents()
    assert actions.table == 'football.veo_games_actions' and events.table == 'football.veo_games_events'
    assert actions.key == actions.sort == ['competition_id', 'day', 'game_id', 'event_id', 'action_id']
    assert actions.columns == veo.ACTION_COLUMNS and events.columns == veo.EVENT_COLUMNS
    assert events.meta == instat.meta and events.key == instat.key and events.sort == instat.sort
    assert sources.VeoGamesActions().columns == list(veo.SOURCE_COLUMNS.values())
    assert len(veo.SOURCE_COLUMNS) == 25 and len(veo.KNOWN_ACTIONS) == 21


@pytest.mark.parametrize('name, action', [
    ('pass', 'pass'), ('FootballThrowIn', 'throw_in'), ('FootballOutOfPlay', 'out_of_play'),
    ('tackle_target', 'tackle_target'), ('FootballShot', 'shot'), ('FootballPenaltyKick', 'penalty_kick'),
])
def test_veo_event_types_become_snake_case_actions(name, action):
    """El tipo de Veo pasa a minúsculas con guiones bajos y sin el prefijo `Football`."""
    assert veo.to_action(name) == action


def test_parse_source_renames_the_veo_columns_and_reports_the_new_ones():
    """`parse_source` devuelve las 25 columnas con su nombre propio y nombra las que Veo haya añadido."""
    raw = veo_rows({}, {'eventType': 'possession'}).assign(attr_new=1)
    df, extra = veo.parse_source(raw)
    assert list(df.columns) == list(veo.SOURCE_COLUMNS.values()) and extra == ['attr_new']
    assert df.event_type.tolist() == ['pass', 'possession']


@pytest.mark.parametrize('change, word', [
    (lambda raw: raw.drop(columns=['videoTimeMs']), 'videoTimeMs'),
    (lambda raw: raw.assign(matchId=['m1', 'm2']), 'matchId'),
    (lambda raw: raw.assign(team=['Own', 'Home']), 'Home'),
    (lambda raw: raw.assign(periodId=[1, 3]), 'periodo'),
    (lambda raw: raw.iloc[:0], 'ninguna fila'),
])
def test_parse_source_rejects_a_file_it_cannot_trust(change, word):
    """Un CSV sin una columna, con dos partidos, con otro equipo, con otro periodo o vacío se rechaza diciendo por qué."""
    with pytest.raises(veo.VeoError, match=word):
        veo.parse_source(change(veo_rows({}, {})))
```

- [ ] **Step 3: Ejecutar y ver que fallan**

Run: `python -m pytest tests/test_football_veo.py -q`
Expected: FAIL, `No module named 'mtpy.lib.veo'`.

- [ ] **Step 4: Añadir los tres modelos**

En `mtpy/models/sources/football.py`, `VeoGamesActions(Model)` sin tabla, con `meta` en el orden de `SOURCE_COLUMNS`: `str` para `veo_id`, `match_id`, `team`, `event_type`, `period_clock`, `video_clock`, `created_at`, `modified_at`, `shot_outcome`; `int` para `outcome`, `period_id`, `period_time_ms`, `video_time_ms`, `player_jersey`, `receiver_id`, `receiver_jersey`, `assist`; `num` para el resto.

En `mtpy/models/football.py`, con `meta_sections` y el `__init__` que las une, como `InstatGamesEvents`:

- `VeoGamesEvents`: tabla `football.veo_games_events`; `key`, `sort` y `meta_sections` copiados de `InstatGamesEvents`.
- `VeoGamesActions`: tabla `football.veo_games_actions`; `key` y `sort` = `['competition_id', 'day', 'game_id', 'event_id', 'action_id']`; secciones:

```python
'keys': {'competition_id': ['int', 3], 'day': ['int', 1], 'game_id': ['int', 3], 'event_id': ['int', 3], 'action_id': ['int', 3]},
'info': {'veo_id': 'str', 'team': 'str', 'player': 'str'},
'action': {'split': ['int', 1], 'minute': ['int', 2], 'second': ['int', 2], 'action': 'str', 'outcome': ['int', 1],
           'team_id': ['int', 3], 'position': ['str', 3], 'num': ['int', 1], 'x': 'num', 'z': 'num', 'cx': 'num', 'cy': 'num'},
'target': {'dnum': ['int', 1], 'dx': 'num', 'dy': 'num', 'dtsec': 'num', 'distance': 'num', 'degree': 'num',
           'shot_outcome': 'str', 'assist': ['int', 1]},
'clip': {'tsec': 'num', 'tsec_start': 'num', 'tsec_end': 'num'}
```

- [ ] **Step 5: Escribir `mtpy/lib/veo.py`** con las constantes, `VeoError`, `to_action` y `parse_source`.

`parse_source` comprueba, por este orden, y lanza `VeoError` con estos textos: columnas que faltan (`'Al fichero le faltan columnas: videoTimeMs'`), ninguna fila (`'El fichero no tiene ninguna fila'`), más de un `matchId` (`'El fichero mezcla 2 partidos (matchId)'`), equipos que no son `Own` u `Opponent` (`'Equipo desconocido: Home'`), periodos que no son 1 o 2 (`'Hay filas de un periodo que no es 1 ni 2: 3'`).

- [ ] **Step 6: Ejecutar y ver que pasan**

Run: `python -m pytest tests/test_football_veo.py -q`
Expected: PASS (13 tests).

- [ ] **Step 7: Commit** (con el diseño y este plan, que todavía no están en git)

```bash
git add docs/superpowers mtpy/lib/veo.py mtpy/models/football.py mtpy/models/sources/football.py tests/veo_samples.py tests/test_football_veo.py
git commit -m "Modelos de Veo y lectura de su CSV de eventos"
```

---

### Task 2: Sentido del ataque y coordenadas

**Files:**
- Modify: `mtpy/lib/veo.py`, `tests/test_football_veo.py`

**Interfaces:**
- Consumes: `parse_source`, `VeoError`, `PITCH_DIM` (tarea 1).
- Produces:
  - `get_attack_directions(df: pd.DataFrame) -> dict[int, int]`: por `period_id`, `1` si `Own` ataca hacia `x = 1` y `-1` si ataca hacia `x = 0`. Recibe el marco de `parse_source`.
  - `convert_coords(x: pd.Series, z: pd.Series, forward: pd.Series) -> tuple[pd.Series, pd.Series]`: `forward` es verdadero en las filas cuyo equipo ataca hacia `x = 1`. Devuelve `cx`, `cy` redondeados a dos decimales.

- [ ] **Step 1: Escribir los tests que fallan**

```python
def test_attack_direction_comes_from_the_rows_next_to_each_goal_line():
    """Saques de puerta y paradas están junto a la portería propia y los tiros junto a la rival."""
    df, _ = veo.parse_source(veo_rows(
        {'eventType': 'FootballGoalKick', 'x': 0.02},
        {'eventType': 'FootballShot', 'team': 'Opponent', 'x': 0.10},
        {'eventType': 'save', 'x': 0.99, 'periodId': 2},
        {'eventType': 'FootballShot', 'x': 0.15, 'periodId': 2},
    ))
    assert veo.get_attack_directions(df) == {1: 1, 2: -1}


def test_a_file_with_one_period_gets_its_direction():
    """Con un solo periodo grabado no se exige el cambio de campo."""
    df, _ = veo.parse_source(veo_rows({'eventType': 'FootballGoalKick', 'x': 0.98}))
    assert veo.get_attack_directions(df) == {1: -1}


@pytest.mark.parametrize('rows', [
    [{'eventType': 'pass'}],
    [{'eventType': 'FootballGoalKick', 'x': 0.02}, {'eventType': 'FootballGoalKick', 'x': 0.98}],
    [{'eventType': 'FootballGoalKick', 'x': 0.02}, {'eventType': 'FootballGoalKick', 'x': 0.02, 'periodId': 2}],
    [{'eventType': 'FootballGoalKick', 'x': float('nan')}],
])
def test_an_attack_direction_that_cannot_be_trusted_is_an_error(rows):
    """Sin filas junto a las líneas de fondo, con empate o sin cambio de campo, no se cargan coordenadas."""
    df, _ = veo.parse_source(veo_rows(*rows))
    with pytest.raises(veo.VeoError, match='sentido del ataque'):
        veo.get_attack_directions(df)


def test_coordinates_turn_with_the_attacking_team():
    """El equipo que ataca hacia x = 1 se escala; el otro gira 180 grados. No se recorta ni se rellena."""
    x, z = pd.Series([0.6, 0.1, 1.02, float('nan')]), pd.Series([0.25, 0.25, -0.03, 0.5])
    cx, cy = veo.convert_coords(x, z, pd.Series([True, False, True, True]))
    assert cx.iloc[:3].tolist() == pytest.approx([63.0, 94.5, 107.1], abs=0.01)
    assert cy.iloc[:3].tolist() == pytest.approx([17.0, 51.0, -2.04], abs=0.01)
    assert pd.isna(cx.iloc[3])
```

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python -m pytest tests/test_football_veo.py -q -k "direction or coordinates or period"`
Expected: FAIL, `module 'mtpy.lib.veo' has no attribute 'get_attack_directions'`.

- [ ] **Step 3: Implementar las dos funciones**

Votos de `get_attack_directions`, solo de filas con `x` y con `x != 0.5`: una fila `FootballGoalKick` o `save` de `Own` vota `+1` si `x < 0.5` y `-1` si no; una `FootballShot` de `Own` vota `+1` si `x > 0.5` y `-1` si no; las de `Opponent` votan lo contrario. El sentido del periodo es el signo de la suma. Suma cero, o dos periodos con el mismo signo: `VeoError('No se puede decidir el sentido del ataque del periodo 1: …')`.

- [ ] **Step 4: Ejecutar y ver que pasan**

Run: `python -m pytest tests/test_football_veo.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add mtpy/lib/veo.py tests/test_football_veo.py
git commit -m "Sentido del ataque por periodo y conversión de coordenadas de Veo"
```

---

### Task 3: Construir las acciones

**Files:**
- Modify: `mtpy/lib/veo.py`, `tests/veo_samples.py`, `tests/test_football_veo.py`

**Interfaces:**
- Consumes: tareas 1 y 2.
- Produces:
  - `group_events(time_ms: pd.Series, tolerance: int = GROUP_TOLERANCE_MS) -> pd.Series`: número de grupo desde 1; empieza grupo nuevo la fila que queda a más de `tolerance` de la primera del grupo. La serie debe venir ordenada.
  - `build_actions(df: pd.DataFrame, game: dict, teams: dict[int, str]) -> pd.DataFrame`: `df` es el marco de `parse_source`; `game` una fila de `teams_games` (`competition_id`, `day`, `id`, `team_id`, `team_rival_id`); `teams` los nombres por `team_id`. Devuelve `ACTION_COLUMNS`, ordenado por `action_id`.
  - `tests/veo_samples.py`: `match_rows(*extra: dict) -> pd.DataFrame`, las siete filas de abajo y, detrás, las que se le pasen. Lo reutilizan los tests de los pipelines.

- [ ] **Step 1: Añadir `match_rows()` a `tests/veo_samples.py`**

```python
def match_rows(*extra):
    """Partido sintético mínimo (dos periodos con sentido del ataque decidible, un pase con receptor y un penalti) y las filas `extra`."""
    return veo_rows(
        {'eventType': 'FootballGoalKick', 'x': 0.02, 'playerJersey': 13, 'periodTimeMs': 1000},
        {'eventType': 'pass', 'outcome': 1, 'x': 0.6, 'z': 0.25, 'periodTimeMs': 61500, 'attr_receiver_x': 0.4,
         'attr_receiver_z': 0.5, 'attr_receiver_jersey': 15, 'attr_receiver_timestamp_ms': 1048000},
        {'eventType': 'possession', 'x': 0.4, 'z': 0.5, 'playerJersey': 15, 'periodTimeMs': 63000},
        {'eventType': 'FootballGoalKick', 'team': 'Opponent', 'x': 0.98, 'playerJersey': 1, 'periodTimeMs': 90000},
        {'eventType': 'FootballGoalKick', 'x': 0.98, 'playerJersey': 13, 'periodId': 2, 'periodTimeMs': 5000},
        {'eventType': 'FootballPenaltyKick', 'x': 0.1, 'z': 0.25, 'playerJersey': 10, 'periodId': 2, 'periodTimeMs': 9000},
        {'eventType': 'FootballShot', 'x': 0.1, 'z': 0.25, 'playerJersey': 10, 'periodId': 2, 'periodTimeMs': 9050},
        *extra,
    )
```

- [ ] **Step 2: Escribir los tests que fallan**

```python
def test_build_actions_translates_teams_time_and_coordinates():
    """Cada fila del CSV es una acción con su equipo, su tiempo de juego y de vídeo y su posición en 105x68."""
    actions = veo.build_actions(veo.parse_source(match_rows())[0], GAME, TEAM_NAMES)
    assert list(actions.columns) == veo.ACTION_COLUMNS
    assert actions.action_id.tolist() == [1, 2, 3, 4, 5, 6, 7] and actions.event_id.tolist() == [1, 2, 3, 4, 5, 6, 6]
    assert actions.action.tolist() == ['goal_kick', 'pass', 'possession', 'goal_kick', 'goal_kick', 'penalty_kick', 'shot']
    assert actions.team_id.tolist() == [1, 1, 1, 2, 1, 1, 1] and actions.team.iloc[3] == 'CD Bezana'
    assert set(actions.competition_id) == {3} and set(actions.day) == {12} and set(actions.game_id) == {99}
    assert actions.veo_id.tolist() == ['r0', 'r1', 'r2', 'r3', 'r4', 'r5', 'r6'] and actions.player.isna().all()
    passed = actions.iloc[1]
    assert (passed.split, passed.second, passed.minute, passed.tsec) == (0, 61, 1, 1046.5)
    assert (passed.x, passed.z, passed.outcome, passed.dnum) == (0.6, 0.25, 1, 15)
    assert (passed.cx, passed.cy, passed.dx, passed.dy) == pytest.approx((63.0, 17.0, 42.0, 34.0), abs=0.01)
    assert (passed.dtsec, passed.tsec_start, passed.tsec_end) == (1048.0, 1046.5, 1048.0)
    assert actions.iloc[3].cx == pytest.approx(2.1)    # el rival ataca hacia x = 0 en la primera parte
    shot = actions.iloc[6]
    assert (shot.split, shot.second, shot.tsec_end) == (1, 2709, shot.tsec)
    assert (shot.cx, shot.cy) == pytest.approx((94.5, 51.0), abs=0.01)
    assert actions.position.tolist() == ['gk', 'fp', 'fp', 'gk', 'gk', 'fp', 'fp']


def test_build_actions_keeps_rows_without_position_player_or_known_type():
    """Una fila sin coordenadas ni dorsal, o de un tipo nuevo, se carga con esos campos vacíos."""
    rows = match_rows({'eventType': 'FootballOffside', 'x': float('nan'), 'z': float('nan'),
                       'playerJersey': float('nan'), 'periodTimeMs': 70000})
    actions = veo.build_actions(veo.parse_source(rows)[0], GAME, TEAM_NAMES)
    odd = actions[actions.action == 'offside'].iloc[0]
    assert odd.action_id == 4 and pd.isna(odd.cx) and pd.isna(odd.cy) and pd.isna(odd.num)


def test_action_ids_follow_the_video_time_and_then_the_file_order():
    """Las acciones se numeran por tiempo de vídeo, venga el fichero ordenado o no, y a igualdad por su orden en el fichero."""
    shuffled = veo.build_actions(veo.parse_source(match_rows().iloc[::-1])[0], GAME, TEAM_NAMES)
    assert shuffled.veo_id.tolist() == ['r0', 'r1', 'r2', 'r3', 'r4', 'r5', 'r6']
    tied = match_rows({'eventType': 'possession', 'periodId': 2, 'periodTimeMs': 9050})
    assert veo.build_actions(veo.parse_source(tied)[0], GAME, TEAM_NAMES).veo_id.tolist()[-2:] == ['r6', 'r7']


def test_rows_join_a_group_while_they_are_close_to_its_first_row():
    """Un grupo se cierra a los 200 ms de su primera fila, no de la anterior."""
    assert veo.group_events(pd.Series([0, 150, 250, 300, 1000])).tolist() == [1, 1, 2, 2, 3]
```

- [ ] **Step 3: Ejecutar y ver que fallan**

Run: `python -m pytest tests/test_football_veo.py -q -k "action or group"`
Expected: FAIL, `has no attribute 'build_actions'`.

- [ ] **Step 4: Implementar `group_events` y `build_actions`**

Sección 6.3 del diseño. Lo que el test no fija:

- Orden estable por `video_time_ms`; `action_id` = 1…N; `event_id` = `group_events(video_time_ms)`.
- `Own` → `game['team_id']`, `Opponent` → `game['team_rival_id']`; `game_id` = `game['id']`.
- `second` = `period_time_ms // 1000 + HALF_SECONDS * split`.
- `dx`, `dy`: el receptor, convertido con el mismo sentido que la fila. `dtsec` = `receiver_time_ms / 1000`. `tsec_end` = `dtsec` cuando lo hay; si no, `tsec`.
- `gk`: por equipo, el dorsal con más filas `save` y `goal_kick`; a igualdad, el menor. Un equipo sin esas filas no tiene `gk`.
- El marco sale con enteros anulables (`Int64`) en las columnas enteras.
- `df` puede llegar con los tipos de `pd.read_csv` o ya convertido por el modelo fuente (enteros anulables, como lo deja el pipeline tras `Extract`): las dos entradas dan el mismo resultado.

- [ ] **Step 5: Ejecutar y ver que pasan**

Run: `python -m pytest tests/test_football_veo.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add mtpy/lib/veo.py tests/veo_samples.py tests/test_football_veo.py
git commit -m "Acciones de Veo: una fila del CSV, una acción en el marco propio"
```

---

### Task 4: Pipeline `VeoGamesActions`

**Files:**
- Create: `mtpy/pipelines/VeoGamesActions.py`
- Modify: `tests/test_football_pipelines.py`

**Interfaces:**
- Consumes: `veo.parse_source`, `veo.build_actions`, `veo.VeoError`, `veo.KNOWN_ACTIONS`; `get_competition`, `get_competitions_teams` de `mtpy/lib/utils.py`; `TeamsGames`.
- Produces: clase `VeoGamesActions(Pipeline)` con
  - `pipes` idéntico al de `CatapultSessions` (`bulk`, `rebulk`, `remove`), `source` = el modelo fuente, `target` = `models.VeoGamesActions`;
  - `path = 'veo/{}-{}/{}/veo-events-{}-{}-{}-{}-{}-{}-{}-{}.csv'`, con los mismos once huecos que el de Catapult;
  - atributos `ckey`, `comp`, `cteams`, `cgame` (fila de `teams_games`) y `notes: list[str]`;
  - `get_chunks()`, `setup_task`, `read_task`, `transform_task`, `remove_task`, y `fail(reason: str) -> NoReturn`, que llama a `self.end({'status': 'failed', 'reason': reason})`.
  - `get_competition` y `get_competitions_teams` importados con ese nombre en el módulo, para que los tests los sustituyan.

- [ ] **Step 1: Escribir los tests que fallan**, al final de `tests/test_football_pipelines.py`

```python
VEO_CHUNK = 'es-2627-5-3-12-cdl-a-bez'
VEO_FILE = 'veo/es-2627/CDL/veo-events-es-2627-5-3-12-cdl-a-bez.csv'
VEO_TEAMS = pd.DataFrame({'team_id': [1, 2], 'code': ['CDL', 'BEZ'], 'name': ['CD Laredo', 'CD Bezana']})
VEO_WHERE = 'competition_id = 3 AND day = 12 AND game_id = 99'


def stub_veo_game(monkeypatch, game):
    """Sustituye las consultas de competición, equipos y partido de los pipelines de Veo."""
    from mtpy.models import football as models

    module = sys.modules['mtpy.pipelines.VeoGamesActions']
    monkeypatch.setattr(module, 'get_competition', lambda ckey: {'id': 3})
    monkeypatch.setattr(module, 'get_competitions_teams', lambda competition_id: VEO_TEAMS)
    monkeypatch.setattr(models.TeamsGames, 'get_row', lambda self, query=None: game)


def write_veo_file(root, rows):
    """Escribe `rows` como el CSV de Veo del partido de prueba, con BOM, donde lo busca el pipeline."""
    path = os.path.join(str(root), VEO_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows.to_csv(path, index=False, encoding='utf-8-sig')


def test_veo_chunks_are_listed_from_the_veo_folder(football_app, tmp_path):
    """`get_chunks` lista los ficheros guardados en `veo/<torneo>-<temporada>/<EQUIPO>/`."""
    write_file(tmp_path, VEO_FILE)
    write_file(tmp_path, 'veo/es-2627/CDL/veo-video-es-2627-5-3-12-cdl-a-bez.mp4')
    assert build_pipeline('VeoGamesActions').get_chunks() == [VEO_CHUNK]


def test_veo_actions_rebulk_deletes_the_game_and_loads_the_file(football_app, tmp_path, monkeypatch):
    """Con el fichero en su sitio, `rebulk` borra las acciones del partido y carga las del CSV."""
    pipeline = build_pipeline('VeoGamesActions')
    stub_veo_game(monkeypatch, VEO_GAME)
    odd = {'eventType': 'FootballOffside', 'periodTimeMs': 70000, 'attr_outcome': 'post'}
    write_veo_file(tmp_path, match_rows(odd).assign(attr_new=1))

    pipeline.run('rebulk', chunk=VEO_CHUNK, position=(1, 1))

    delete, load = football_app.db.statements
    assert delete == 'DELETE FROM football.veo_games_actions WHERE {}'.format(VEO_WHERE)
    assert load.startswith('INSERT INTO football.veo_games_actions') and pipeline.result is None
    assert pipeline.line == [
        '{}: 8 acciones de Veo'.format(VEO_CHUNK),
        'Aviso: columnas nuevas en el fichero: attr_new',
        'Aviso: tipos de evento no reconocidos: offside',
        'Aviso: desenlaces de tiro no reconocidos: post',
        'Aviso: goles en el fichero 0-0, marcador en teams_games 3-1',
    ]


@pytest.mark.parametrize('chunk, game, rows, words', [
    (VEO_CHUNK, VEO_GAME, None, [VEO_FILE]),
    (VEO_CHUNK, {}, 'match', ['CDL', '12']),
    ('es-2627-5-3-12-xxx-a-bez', VEO_GAME, 'match', ['XXX']),
    ('es-2627-5-3-12', VEO_GAME, 'match', ['chunk']),
    (VEO_CHUNK, VEO_GAME, 'no_column', ['videoTimeMs']),
    (VEO_CHUNK, VEO_GAME, 'no_direction', ['sentido del ataque']),
])
def test_veo_actions_end_as_failed_before_deleting_anything(football_app, tmp_path, monkeypatch, chunk, game, rows, words):
    """Sin fichero, sin partido, sin el equipo en la competición, con un chunk mal escrito o con un CSV que no se puede fiar, no se borra nada."""
    pipeline = build_pipeline('VeoGamesActions')
    stub_veo_game(monkeypatch, game)
    frames = {'match': match_rows(), 'no_column': match_rows().drop(columns=['videoTimeMs']), 'no_direction': veo_rows({}, {})}
    if rows is not None:
        write_veo_file(tmp_path, frames[rows])

    pipeline.run('rebulk', chunk=chunk, position=(1, 1))

    assert football_app.db.statements == [] and pipeline.result['status'] == 'failed'
    assert all(word in pipeline.result['reason'] for word in words)
```

Añadir además esta fila a la lista de parámetros de `test_remove_task_deletes_only_the_rows_of_its_chunk`:

```python
    ('VeoGamesActions', {'cgame': {'competition_id': 3, 'day': 12, 'id': 99, 'team_id': 1}}, VEO_WHERE),
```

e importar arriba `from tests.veo_samples import GAME as VEO_GAME, match_rows, veo_rows` (el fichero ya define otro `GAME`; en los tests nuevos se usa `VEO_GAME`).

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python -m pytest tests/test_football_pipelines.py -q -k veo`
Expected: FAIL, `No module named 'mtpy.pipelines.VeoGamesActions'`.

- [ ] **Step 3: Implementar el pipeline**

- `get_chunks`: como el de Catapult, con `veo/` y el nombre `veo-events-<chunk>.csv`.
- `setup_task`: si el chunk no casa con `^[a-z]{2}-[0-9]{4}-[0-9]-[0-9]-[0-9]{2}-[a-z]{3}-[ha]-[a-z]{3}$`, `fail('El chunk <chunk> no tiene la forma <torneo>-<temporada>-<nivel>-<grupo>-<jornada>-<equipo>-<h|a>-<rival>')`. Si `get_competition` no devuelve nada, `fail('No existe la competición es-2627-5-3')`. Si el código no está entre los equipos, `fail('CDL no está entre los equipos de es-2627-5-3')`. Si no hay partido, el mismo texto que Catapult: `'No hay partido de CDL en la jornada 12 de es-2627-5-3 en teams_games'`. Vacía `self.notes`.
- `read_task`: reconstruye la ruta desde `self.cgame`, como `CatapultSessions.read_task`. Si no existe, `fail('No existe el fichero <ruta>, que es el nombre que corresponde al partido de la base de datos')`. Lee con `pd.read_csv(..., encoding='utf-8-sig')` y pasa por `veo.parse_source`; un `VeoError` se convierte en `fail(str(error))`.
- `transform_task`: `veo.build_actions(self.data, self.cgame, nombres)`, con los nombres de `self.cteams`; `VeoError` → `fail`. Deja en `self.line` la lista de líneas, por este orden: `'<chunk>: <N> acciones de Veo'`; `'Aviso: columnas nuevas en el fichero: a, b'`; `'Aviso: tipos de evento no reconocidos: a, b'` (acciones fuera de `KNOWN_ACTIONS`); `'Aviso: desenlaces de tiro no reconocidos: a, b'` (`shot_outcome` distinto de `goal`); `'Aviso: goles en el fichero <propios>-<rival>, marcador en teams_games <score_team>-<score_rival>'` cuando el partido tiene marcador y no coincide con las filas `goal` de cada equipo. Solo salen los avisos que tienen algo que decir.
- `remove_task`: un `DELETE` con `competition_id`, `day` y `game_id`.

- [ ] **Step 4: Ejecutar y ver que pasan**

Run: `python -m pytest tests/test_football_pipelines.py -q`
Expected: PASS, incluido `test_every_pipeline_imports_and_is_built_with_its_actions[VeoGamesActions]`.

- [ ] **Step 5: Commit**

```bash
git add mtpy/pipelines/VeoGamesActions.py tests/test_football_pipelines.py
git commit -m "Pipeline VeoGamesActions: del CSV de un partido a football.veo_games_actions"
```

---

### Task 5: Eventos — base y pases

**Files:**
- Modify: `mtpy/lib/veo.py`, `tests/veo_samples.py`, `tests/test_football_veo.py`

**Interfaces:**
- Consumes: `ACTION_COLUMNS`, `EVENT_COLUMNS`, `PITCH_DIM`, `group_events`, las tolerancias.
- Produces, en `mtpy/lib/veo.py`:
  - `build_events(actions: pd.DataFrame) -> pd.DataFrame`: recibe las acciones como están en la tabla y devuelve `EVENT_COLUMNS`, ordenado por `event_id`, `sub_id`. Sin acciones, o sin eventos, devuelve el marco vacío con esas columnas.
  - `BUILDERS: list`, las funciones que producen eventos; `build_events` las llama en orden y une lo que devuelven. Esta tarea pone `_passes`; las tareas 6 y 7 añaden las suyas.
  - Contrato de un constructor: `_passes(rows: pd.DataFrame) -> pd.DataFrame` devuelve una fila por evento con `action_id`, `tuple_id`, `event_type`, `event`, `success`, `outcome`, `dnum`, `dx`, `dy`. `rows` son las acciones ordenadas por `action_id`.
  - `_ball_after(rows: pd.DataFrame, action_id: int) -> tuple[float, str | None]`: equipo (`team_id`, o `NaN`) que tiene el balón después de esa acción, y la acción que cortó la búsqueda (`'out_of_play'`, `'foul'`, `'goal'`, un saque, o `None`).
  - `_finish(events: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame`: completa cada evento con los datos de su acción (por `action_id`), calcula `dst`, `dadv` y `sub_id` y ordena las columnas.
  - `RESTARTS = ['throw_in', 'goal_kick', 'free_kick', 'corner_kick', 'kick_off', 'penalty_kick']`, `BALL_ACTIONS = ['pass', 'possession', 'interception', 'dribble', 'shot', 'loose', 'save']`.
  - `_restarts(rows: pd.DataFrame) -> pd.Series`: el saque que califica a cada fila `pass` o `shot`; el índice es el `action_id` de esa fila y el valor la `action` del saque. La usan `_passes` y, en la tarea 6, `_shots`.
- Produces, en `tests/veo_samples.py`:
  - `make_actions(*rows: dict) -> pd.DataFrame`: acciones como salen de la tabla (`ACTION_COLUMNS`). Valores por defecto de la fila `i`: `action` `'pass'`, `team_id` 1, `team` según `TEAM_NAMES`, `num` 8, `position` `'fp'`, `split` 0, `tsec` `10 + 10 * i`, `second` = parte entera de `tsec`, `minute` = `second // 60`, `tsec_start` = `tsec_end` = `tsec`, `cx` 50, `cy` 34, claves de `GAME`, `action_id` `i + 1`, `event_id` = `group_events(tsec * 1000)`, y el resto vacío. Las filas se ordenan por `tsec` antes de numerar.

- [ ] **Step 1: Añadir `make_actions` a `tests/veo_samples.py`.**

- [ ] **Step 2: Escribir los tests que fallan**

```python
def event(events, action_id):
    """Evento que sale de la acción `action_id`."""
    return events.set_index('action_id').loc[action_id]


def test_a_completed_pass_is_a_pass_event_that_ends_at_its_receiver():
    """Un pase completado lleva su receptor como destino y la recepción no es otro evento."""
    events = veo.build_events(make_actions(
        {'action': 'pass', 'outcome': 1, 'tsec': 10, 'cx': 50, 'cy': 30, 'dnum': 15, 'dx': 60, 'dy': 34, 'dtsec': 12},
        {'action': 'possession', 'num': 15, 'tsec': 12, 'cx': 60, 'cy': 34},
        {'action': 'pass', 'outcome': 1, 'num': 15, 'tsec': 14, 'dnum': 8, 'dx': 50, 'dy': 34, 'dtsec': 16},
    ))
    assert list(events.columns) == veo.EVENT_COLUMNS and events.action_id.tolist() == [1, 3]
    passed = event(events, 1)
    assert (passed.event_type, passed.event, passed.success, passed.outcome) == ('pass', 'pass', 1, 'completed')
    assert (passed.tuple_id, passed.sub_id, passed.dnum, passed.dx, passed.dy) == (1, 1, 15, 60, 34)
    assert (passed.dst, passed.dadv, passed.action, passed.team) == (10.8, 10, 'pass', 'CD Laredo')


@pytest.mark.parametrize('restart, name', [
    ('throw_in', 'throwin'), ('goal_kick', 'goal_kick'), ('free_kick', 'free_kick_pass'),
    ('corner_kick', 'corner_pass'), ('kick_off', 'pass'),
])
def test_a_restart_at_the_same_moment_names_the_pass(restart, name):
    """El saque que acompaña a un pase le da su subtipo; el saque de centro no tiene palabra propia."""
    events = veo.build_events(make_actions({'action': restart, 'tsec': 10}, {'action': 'pass', 'outcome': 1, 'tsec': 10.05}))
    assert events.event.tolist() == [name] and events.action.tolist() == ['pass']


@pytest.mark.parametrize('seconds, name', [(2, 'throwin'), (4, 'pass')])
def test_a_lone_restart_names_the_next_pass_of_its_team_within_three_seconds(seconds, name):
    """Un saque que viene solo califica el siguiente pase de su equipo si llega a tiempo."""
    events = veo.build_events(make_actions(
        {'action': 'throw_in', 'tsec': 10, 'num': None, 'cx': None, 'cy': None},
        {'action': 'pass', 'team_id': 2, 'outcome': 1, 'tsec': 11},
        {'action': 'pass', 'outcome': 1, 'tsec': 10 + seconds},
    ))
    assert event(events, 3).event == name and event(events, 2).event == 'pass'


@pytest.mark.parametrize('after, outcome', [
    ([{'action': 'out_of_play', 'tsec': 12, 'cx': None, 'cy': None}], 'out'),
    ([{'action': 'interception', 'team_id': 2, 'num': 4, 'tsec': 12}], 'interception'),
    ([{'action': 'possession', 'team_id': 2, 'num': 4, 'tsec': 12}], 'loss'),
    ([{'action': 'duel', 'team_id': 2, 'num': 4, 'tsec': 12}], None),
])
def test_a_failed_pass_says_how_it_was_lost(after, outcome):
    """Un pase fallido sale fuera, es interceptado o lo recoge un rival; si no se sabe, queda vacío."""
    received = after[0]['action'] in ('interception', 'possession')
    target = {'dnum': 4, 'dx': 60, 'dy': 34, 'dtsec': 12} if received else {}
    events = veo.build_events(make_actions({'action': 'pass', 'outcome': 0, 'tsec': 10, **target}, *after))
    passed = event(events, 1)
    assert passed.success == 0 and (passed.outcome == outcome or (outcome is None and pd.isna(passed.outcome)))


def test_a_completed_pass_can_be_an_assist_a_shot_or_a_foul():
    """El desenlace de un pase completado mira lo que hace o le pasa al receptor."""
    events = veo.build_events(make_actions(
        {'action': 'pass', 'num': 7, 'outcome': 1, 'tsec': 10, 'dnum': 9, 'dx': 90, 'dy': 34, 'dtsec': 12},
        {'action': 'possession', 'num': 9, 'tsec': 12},
        {'action': 'shot', 'num': 9, 'tsec': 13, 'outcome': 1, 'shot_outcome': 'goal'},
        {'action': 'goal', 'num': 9, 'tsec': 13.2, 'assist': 7, 'cx': None, 'cy': None},
        {'action': 'pass', 'num': 5, 'outcome': 1, 'tsec': 40, 'dnum': 9, 'dx': 80, 'dy': 34, 'dtsec': 42},
        {'action': 'shot', 'num': 9, 'tsec': 42},
        {'action': 'pass', 'num': 5, 'outcome': 1, 'tsec': 70, 'dnum': 9, 'dx': 80, 'dy': 34, 'dtsec': 72},
        {'action': 'foul_target', 'num': 9, 'tsec': 72},
        {'action': 'foul', 'team_id': 2, 'num': 4, 'tsec': 72.03},
    ))
    assert [event(events, n).outcome for n in (1, 5, 7)] == ['goal', 'shot', 'foul']


def test_a_pass_without_receiver_ends_where_the_ball_is_next_seen():
    """Sin receptor, el destino es la siguiente fila con coordenadas, en el marco del pasador."""
    events = veo.build_events(make_actions(
        {'action': 'pass', 'outcome': 0, 'tsec': 10, 'cx': 50, 'cy': 10},
        {'action': 'out_of_play', 'tsec': 12, 'cx': None, 'cy': None},
        {'action': 'throw_in', 'team_id': 2, 'tsec': 20, 'cx': 20, 'cy': 68.5},
    ))
    passed = event(events, 1)
    assert (passed.dx, passed.dy, passed.dadv) == (85, -0.5, 35) and pd.isna(passed.dnum)


def test_a_pass_that_is_also_an_interception_is_one_event():
    """El mismo jugador intercepta y pasa en el mismo momento: un `interception_pass` con el éxito del pase."""
    events = veo.build_events(make_actions(
        {'action': 'interception', 'tsec': 10}, {'action': 'pass', 'outcome': 1, 'tsec': 10, 'dnum': 9, 'dx': 60, 'dy': 34, 'dtsec': 12},
    ))
    assert len(events) == 1
    assert events.iloc[0][['event_type', 'event', 'success', 'outcome', 'action']].tolist() == [
        'interception', 'interception_pass', 1, 'recovery', 'pass']


def test_no_actions_give_no_events():
    """Sin acciones el resultado es un marco vacío con las columnas de la tabla."""
    assert list(veo.build_events(make_actions()).columns) == veo.EVENT_COLUMNS
```

- [ ] **Step 3: Ejecutar y ver que fallan**

Run: `python -m pytest tests/test_football_veo.py -q -k "pass or restart or events"`
Expected: FAIL, `has no attribute 'build_events'`.

- [ ] **Step 4: Implementar `build_events`, `_ball_after`, `_finish` y `_passes`**

Reglas: sección 6.4 del diseño (tablas de equivalencias, de éxito y desenlace, y «Destino»). Lo que los tests no fijan:

- «Junto a»: fila del mismo equipo en el mismo `event_id`.
- `_restarts`: un saque califica al `pass` o al `shot` de su equipo que tiene junto a él. Un saque suelto (sin `pass` ni `shot` de su equipo en su `event_id`) califica a la primera fila `pass` de su equipo posterior a él (`pass` o `shot` si el saque es `free_kick`), cuando llega en `RESTART_WINDOW_S` o menos y en el mismo `split`. Una fila recibe como mucho un saque: el más cercano.
- `_ball_after`: recorre las filas del mismo `split` con `action_id` mayor. Devuelve el `team_id` de la primera cuya acción esté en `BALL_ACTIONS`, si su `tsec` está a `NEXT_WINDOW_S` o menos. Antes de encontrarla, una fila `out_of_play`, `foul`, `goal` o de `RESTARTS` corta la búsqueda y se devuelve `(NaN, esa acción)`. Las filas de otros tipos se saltan.
- Asistencia: por cada fila `goal` con `assist`, el último pase completado de su equipo anterior al gol cuyo `num` sea ese.
- `shot`: la primera fila del receptor (mismo equipo, `num == dnum`, mismo `split`) con `tsec >= dtsec` que no sea `possession` es un `shot`, a `NEXT_WINDOW_S` o menos de `dtsec`.
- `foul`: una fila `foul_target` del equipo del pasador con `num == dnum` a 0,2 s o menos de `dtsec`.
- Orden de preferencia en un pase completado: `goal`, `shot`, `foul`, `completed`.
- Pase fallido, por este orden: `out` si la siguiente fila del mismo `split` y de otro `event_id` es `out_of_play`; `interception` si tiene receptor y hay una fila `interception` del otro equipo con `num == dnum` a 0,2 s o menos de `dtsec`; `loss` si tiene receptor y no hay esa fila; si no, vacío.
- Pase sin receptor: el destino es el de la siguiente fila del mismo `split` con `cx`; si es del otro equipo se gira (`105 - cx`, `68 - cy`).
- `interception_pass`: sale de la fila `pass`, con `recovery` si el pase se completa; si no, `out` si el pase sale fuera y `loss` en otro caso.
- `_finish`: `dx`, `dy` vacíos pasan a ser `cx`, `cy`; `dst` = distancia con un decimal; `dadv` = `dx - cx`; `sub_id` numera dentro de cada `event_id` por tipo en el orden `pickup`, `duel`, `pass`, `shot`, `interception`, `foul`, después la fila con `action_id == tuple_id`, después `action_id`. `action` es la de la fila que origina el evento. Enteros anulables en las columnas enteras.

- [ ] **Step 5: Ejecutar y ver que pasan**

Run: `python -m pytest tests/test_football_veo.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add mtpy/lib/veo.py tests/veo_samples.py tests/test_football_veo.py
git commit -m "Eventos de Veo: base de la traducción y pases"
```

---

### Task 6: Eventos — tiros, goles y faltas

**Files:**
- Modify: `mtpy/lib/veo.py`, `tests/test_football_veo.py`

**Interfaces:**
- Consumes: `build_events`, `BUILDERS`, `_ball_after`, `RESTARTS`, `make_actions`, `event` (tarea 5).
- Produces: `_shots(rows) -> pd.DataFrame` y `_fouls(rows) -> pd.DataFrame`, con el contrato de la tarea 5, añadidas a `BUILDERS`.

- [ ] **Step 1: Escribir los tests que fallan**

```python
RIVAL_KEEPER = {'team_id': 2, 'num': 1, 'position': 'gk'}


@pytest.mark.parametrize('tagged, after, success, outcome, dnum', [
    ({}, [], None, None, None),
    ({'outcome': 1, 'shot_outcome': 'goal'}, [{'action': 'goal', 'tsec': 10.8, 'cx': None, 'cy': None}], 1, 'goal', None),
    ({}, [{'action': 'save', 'tsec': 11.5, **RIVAL_KEEPER}], 1, 'saved', 1),
    ({}, [{'action': 'save', 'tsec': 12.5, **RIVAL_KEEPER}], None, None, None),
    ({}, [{'action': 'out_of_play', 'tsec': 11, 'cx': None, 'cy': None}, {'action': 'goal_kick', 'tsec': 30, **RIVAL_KEEPER}], 0, 'wide', None),
    ({}, [{'action': 'out_of_play', 'tsec': 11, 'cx': None, 'cy': None}, {'action': 'corner_kick', 'tsec': 30}], None, None, None),
    ({}, [{'action': 'save', 'tsec': 10.5, **RIVAL_KEEPER}, {'action': 'out_of_play', 'tsec': 11, 'cx': None, 'cy': None},
          {'action': 'goal_kick', 'tsec': 30, **RIVAL_KEEPER}], 1, 'saved', 1),
])
def test_a_shot_says_how_it_ended_only_when_veo_tells(tagged, after, success, outcome, dnum):
    """Gol, parada o fuera salen de las filas de Veo; lo demás queda vacío. La parada manda sobre el saque de puerta."""
    events = veo.build_events(make_actions({'action': 'shot', 'tsec': 10, 'cx': 90, 'cy': 30, **tagged}, *after))
    shot = event(events, 1)
    assert (shot.event_type, shot.event, shot.dx, shot.dy, shot.dst) == ('shot', 'shot', 105, 34, 15.5)
    for value, expected in ((shot.success, success), (shot.outcome, outcome), (shot.dnum, dnum)):
        assert value == expected or (expected is None and pd.isna(value))
    assert (events.event_type == 'shot').sum() == 1


@pytest.mark.parametrize('before, name', [
    ({'action': 'free_kick', 'tsec': 10}, 'free_kick_shot'),
    ({'action': 'free_kick', 'tsec': 8, 'num': None, 'cx': None, 'cy': None}, 'free_kick_shot'),
    ({'action': 'free_kick', 'tsec': 5, 'num': None, 'cx': None, 'cy': None}, 'shot'),
    ({'action': 'penalty_kick', 'tsec': 10}, 'penalty_shot'),
])
def test_a_restart_names_the_shot(before, name):
    """Un tiro junto a una falta o un penalti, o tras una falta suelta en tres segundos, lleva su subtipo."""
    events = veo.build_events(make_actions(before, {'action': 'shot', 'tsec': 10.02}))
    assert events.event.tolist() == [name]


def test_a_goal_without_a_shot_is_still_a_goal():
    """Un gol sin tiro en los tres segundos anteriores es un evento de tiro con gol y sin posición."""
    events = veo.build_events(make_actions(
        {'action': 'shot', 'tsec': 10}, {'action': 'goal', 'tsec': 20, 'num': None, 'cx': None, 'cy': None},
    ))
    goal = event(events, 2)
    assert (goal.event_type, goal.event, goal.success, goal.outcome, goal.action) == ('shot', 'shot', 1, 'goal', 'goal')
    assert pd.isna(goal.cx) and pd.isna(goal.num) and pd.isna(goal.dst) and pd.isna(event(events, 1).outcome)


def test_only_the_last_foul_before_a_penalty_kick_is_the_penalty():
    """La falta lleva el dorsal de quien la recibe; con el juego seguido, solo la última antes del lanzamiento es penalti."""
    events = veo.build_events(make_actions(
        {'action': 'foul', 'team_id': 2, 'num': 6, 'tsec': 10},
        {'action': 'pass', 'outcome': 1, 'tsec': 13, 'dnum': 9, 'dx': 90, 'dy': 30, 'dtsec': 15},
        {'action': 'foul_target', 'num': 9, 'tsec': 15},
        {'action': 'foul', 'team_id': 2, 'num': 4, 'tsec': 15.03},
        {'action': 'penalty_kick', 'num': 10, 'tsec': 60}, {'action': 'shot', 'num': 10, 'tsec': 60},
        {'action': 'foul', 'num': 5, 'tsec': 90},
        {'action': 'free_kick', 'team_id': 2, 'tsec': 100},
    ))
    fouls = events[events.event_type == 'foul'].set_index('action_id')
    assert fouls.event.to_dict() == {1: 'foul', 4: 'penalty', 7: 'foul'}
    assert fouls.outcome.to_dict() == {1: 'foul', 4: 'penalty', 7: 'foul'} and set(fouls.success) == {0}
    assert fouls.dnum.loc[4] == 9 and pd.isna(fouls.dnum.loc[1])
    assert not (events.action == 'foul_target').any()
```

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python -m pytest tests/test_football_veo.py -q -k "shot or goal or foul"`
Expected: FAIL (no sale ningún evento `shot` ni `foul`).

- [ ] **Step 3: Implementar `_shots` y `_fouls` y añadirlas a `BUILDERS`**

Reglas: sección 6.4. Lo que los tests no fijan:

- Parada: una fila `save` del otro equipo con `tsec` entre el del tiro y `SAVE_WINDOW_S` después. `dnum` es su `num`.
- `wide`: la primera fila tras el tiro que no sea `save` es `out_of_play`, y la primera fila de `RESTARTS` que la sigue es un `goal_kick` del otro equipo.
- Gol: el tiro trae `shot_outcome` `goal`.
- Preferencia: `goal`, `saved`, `wide`, vacío.
- Subtipo: el saque que `_restarts` da a la fila del tiro (`free_kick` → `free_kick_shot`, `penalty_kick` → `penalty_shot`); con otro saque, o sin él, `shot`.
- Gol sin tiro: una fila `goal` sin `shot` de su equipo en los `GOAL_WINDOW_S` anteriores. El evento sale de la fila `goal`, sin coordenadas ni destino (`dx`, `dy`, `dst` y `dadv` vacíos).
- Falta: `dnum` es el `num` de una `foul_target` del otro equipo en el mismo `event_id`. `penalty`: la primera fila de `RESTARTS` posterior a la falta es un `penalty_kick` del otro equipo y no hay otra falta del mismo equipo entre medias. Una `foul_target` sin `foul` no produce evento.

- [ ] **Step 4: Ejecutar y ver que pasan**

Run: `python -m pytest tests/test_football_veo.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add mtpy/lib/veo.py tests/test_football_veo.py
git commit -m "Eventos de Veo: tiros, goles y faltas"
```

---

### Task 7: Eventos — disputas y balón ganado

**Files:**
- Modify: `mtpy/lib/veo.py`, `tests/test_football_veo.py`

**Interfaces:**
- Consumes: lo mismo que la tarea 6.
- Produces: `_disputes(rows) -> pd.DataFrame` y `_ball_won(rows) -> pd.DataFrame`, añadidas a `BUILDERS`.

- [ ] **Step 1: Escribir los tests que fallan**

```python
RIVAL = {'team_id': 2, 'num': 4}
OWN_NEXT = {'action': 'pass', 'outcome': 1, 'tsec': 12, 'dnum': 9, 'dx': 60, 'dy': 34, 'dtsec': 14}
RIVAL_NEXT = {**OWN_NEXT, 'team_id': 2}
OUT_NEXT = {'action': 'out_of_play', 'tsec': 12, 'cx': None, 'cy': None}


def pair(events, *action_ids):
    """Eventos de esas acciones, como lista de (event, success, outcome, tuple_id, dnum)."""
    rows = events.set_index('action_id').loc[list(action_ids)]
    return [tuple(None if pd.isna(v) else v for v in row) for row in rows[['event', 'success', 'outcome', 'tuple_id', 'dnum']].values]


@pytest.mark.parametrize('first, second, after, expected', [
    ('duel', 'duel', OWN_NEXT, [('duel', 1, None, 1, 4), ('duel', 0, None, 1, 8)]),
    ('duel', 'duel', RIVAL_NEXT, [('duel', 0, None, 2, 4), ('duel', 1, None, 2, 8)]),
    ('duel', 'duel', OUT_NEXT, [('duel', None, 'out', 1, 4), ('duel', None, 'out', 1, 8)]),
    ('dribble', 'dribble_target', OWN_NEXT, [('dribble', 1, None, 1, 4), ('tackle', 0, None, 1, 8)]),
    ('tackle_target', 'tackle', RIVAL_NEXT, [('dribble', 0, 'loss', 2, 4), ('tackle', 1, 'recovery', 2, 8)]),
])
def test_a_dispute_is_a_tuple_won_by_whoever_has_the_ball_next(first, second, after, expected):
    """Las dos filas de una disputa comparten tupla; gana el equipo que tiene el balón después, si se sabe."""
    events = veo.build_events(make_actions(
        {'action': first, 'tsec': 10}, {'action': second, 'tsec': 10.03, **RIVAL}, after,
    ))
    assert pair(events, 1, 2) == expected and (events.event_type == 'duel').sum() == 2


@pytest.mark.parametrize('extra', [
    [{'action': 'dribble_target', 'tsec': 10, **RIVAL}],
    [{'action': 'duel', 'tsec': 10}, {'action': 'duel', 'tsec': 10, **RIVAL}],
    [{'action': 'dribble', 'tsec': 10}, {'action': 'dribble_target', 'tsec': 10, **RIVAL}],
])
def test_several_rows_about_the_same_two_players_are_one_dispute(extra):
    """Veo describe a veces la misma disputa con varias filas: sale una sola tupla, con el subtipo más específico."""
    events = veo.build_events(make_actions(
        *extra, {'action': 'tackle_target', 'tsec': 10.05}, {'action': 'tackle', 'tsec': 10.08, **RIVAL}, RIVAL_NEXT,
    ))
    duels = events[events.event_type == 'duel']
    assert sorted(zip(duels.team_id, duels.event, duels.success)) == [(1, 'dribble', 0), (2, 'tackle', 1)]
    assert duels.tuple_id.nunique() == 1


def test_the_same_shirt_number_on_both_sides_is_still_two_players():
    """Dorsal 11 contra dorsal 11: se empareja por equipo y dorsal, no por dorsal."""
    events = veo.build_events(make_actions(
        {'action': 'dribble_target', 'team_id': 2, 'num': 11, 'tsec': 10}, {'action': 'tackle_target', 'num': 11, 'tsec': 10},
        {'action': 'tackle', 'team_id': 2, 'num': 11, 'tsec': 10.03}, RIVAL_NEXT,
    ))
    duels = events[events.event_type == 'duel']
    assert sorted(zip(duels.team_id, duels.num, duels.event, duels.dnum)) == [(1, 11, 'dribble', 11), (2, 11, 'tackle', 11)]


@pytest.mark.parametrize('rows, expected', [
    ([{'action': 'tackle_target', 'tsec': 10}], [(1, 'dribble')]),
    ([{'action': 'dribble_target', 'tsec': 10}], [(1, 'tackle')]),
    ([{'action': 'duel', 'tsec': 10}], [(1, 'duel')]),
    ([{'action': 'duel', 'tsec': 10}, {'action': 'duel', 'tsec': 10.03, **RIVAL}, {'action': 'duel', 'tsec': 10.1, 'team_id': 2, 'num': 11}],
     [(1, 'duel'), (2, 'duel'), (3, 'duel')]),
])
def test_rows_without_a_partner_are_events_on_their_own(rows, expected):
    """Una fila sin pareja da el evento de su lado, sin rival; con tres jugadores sobra uno."""
    events = veo.build_events(make_actions(*rows, OWN_NEXT))
    duels = events[events.event_type == 'duel']
    assert list(zip(duels.action_id, duels.event)) == expected
    assert (duels.tuple_id == duels.action_id).sum() == (2 if len(rows) == 3 else 1)


@pytest.mark.parametrize('rows, after, expected', [
    (['interception', 'possession'], OWN_NEXT, ('interception', 'interception', 1, 'recovery')),
    (['interception', 'possession'], RIVAL_NEXT, ('interception', 'interception', 0, 'loss')),
    (['interception'], OUT_NEXT, ('interception', 'interception', None, 'out')),
    (['possession', 'loose'], OWN_NEXT, ('pickup', 'pickup', 1, 'posession')),
    (['possession', 'save', 'loose'], RIVAL_NEXT, ('pickup', 'pickup', 0, 'loss')),
    (['possession'], OWN_NEXT, ('pickup', 'pickup', 1, 'posession')),
    (['save'], OWN_NEXT, ('pickup', 'pickup', 1, 'posession')),
    (['save', 'possession', 'interception'], OWN_NEXT, ('interception', 'interception', 1, 'recovery')),
])
def test_a_player_who_wins_the_ball_gives_one_event(rows, after, expected):
    """Varias filas del mismo jugador en el mismo momento son un solo balón ganado, y manda la intercepción."""
    events = veo.build_events(make_actions(*[{'action': action, 'tsec': 10} for action in rows], after))
    won = events[events.event_type.isin(['interception', 'pickup'])]
    assert len(won) == 1
    row = won.iloc[0]
    assert (row.event_type, row.event, None if pd.isna(row.success) else row.success, row.outcome) == expected


def test_a_save_after_a_shot_and_a_reception_are_not_ball_won_events():
    """La parada que sigue a un tiro y la recepción de un pase completado ya están contadas en otro evento."""
    events = veo.build_events(make_actions(
        {'action': 'pass', 'outcome': 1, 'tsec': 10, 'dnum': 9, 'dx': 60, 'dy': 34, 'dtsec': 12},
        {'action': 'possession', 'num': 9, 'tsec': 12},
        {'action': 'shot', 'num': 9, 'tsec': 13}, {'action': 'save', 'tsec': 14, **RIVAL},
    ))
    assert events.event_type.tolist() == ['pass', 'shot']


def test_who_has_the_ball_next_does_not_cross_the_half_time():
    """La última disputa de una parte no se decide con la primera jugada de la siguiente."""
    events = veo.build_events(make_actions({'action': 'duel', 'tsec': 10}, {**OWN_NEXT, 'split': 1}))
    assert pd.isna(event(events, 1).success)
```

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python -m pytest tests/test_football_veo.py -q -k "dispute or shirt or partner or wins or ball"`
Expected: FAIL (no sale ningún evento `duel`, `interception` ni `pickup`).

- [ ] **Step 3: Implementar `_disputes` y `_ball_won` y añadirlas a `BUILDERS`**

Reglas: sección 6.4, «Una sola lectura por jugador y momento» y «Tuplas». Lo que los tests no fijan:

- Un jugador es el par (`team_id`, `num`). Dentro de un `event_id`, con las filas `duel`, `dribble`, `dribble_target`, `tackle` y `tackle_target`: se forman parejas de un jugador de cada equipo, por orden de `action_id`, juntando primero a los dos que aparecen en una misma pareja de filas (`tackle`/`tackle_target`, `dribble`/`dribble_target`) y después las filas `duel` que queden. Cada pareja de jugadores da una tupla aunque tenga más de dos filas; un jugador que queda sin rival da un evento solo.
- El evento de cada jugador sale de su fila más específica (`tackle` o `dribble` antes que la `*_target`, y esta antes que `duel`), y esa fila pone el `action_id`.
- Subtipo: con una fila `tackle`, quien entra lleva `tackle` y el otro `dribble`; si no, con una fila `dribble`, quien regatea lleva `dribble` y el otro `tackle`; con solo filas `*_target`, el lado contrario al nombre (`tackle_target` → `dribble`); si no, `duel`.
- Gana el equipo de `_ball_after` desde la última fila de la disputa. `success` 1 y 0, o vacío en los dos si no se sabe. La fila principal es la del que gana o, si no se sabe, la de menor `action_id`.
- Desenlace: `out` para los dos si la búsqueda la cortó `out_of_play`; si no, en `tackle`, `recovery` cuando gana, y su pareja `loss`; lo demás, vacío. Un `tackle` sin pareja que gana lleva `recovery`; uno que pierde, vacío.
- `_ball_won`: por jugador y `event_id`, con las filas `interception`, `possession`, `loose` y `save`. No cuentan: la `interception` junto a un `pass` del mismo jugador (tarea 5); la `possession` de un jugador cuyo equipo tiene un pase completado con `dtsec` a 0,2 s o menos; la `save` con un `shot` del otro equipo en los `SAVE_WINDOW_S` anteriores. Con lo que quede: si hay `interception`, el evento es `interception` y sale de esa fila; si no, `pickup`, de la fila de menor `action_id`. `_ball_after` se llama desde la última fila del jugador en el grupo.

- [ ] **Step 4: Ejecutar y ver que pasan**

Run: `python -m pytest tests/test_football_veo.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add mtpy/lib/veo.py tests/test_football_veo.py
git commit -m "Eventos de Veo: disputas en tuplas y balón ganado"
```

---

### Task 8: Pipeline `VeoGamesEvents`

**Files:**
- Create: `mtpy/pipelines/VeoGamesEvents.py`
- Modify: `tests/test_football_pipelines.py`

**Interfaces:**
- Consumes: la clase `VeoGamesActions` del pipeline de la tarea 4 (`setup_task`, `remove_task`, `get_chunks`, `fail`, `cgame`); `veo.build_events`; el modelo `models.VeoGamesActions`.
- Produces: `VeoGamesEvents`, subclase del pipeline `VeoGamesActions`, con `source = models.VeoGamesActions`, `target = models.VeoGamesEvents` y sus propias `read_task` y `transform_task`.

- [ ] **Step 1: Escribir los tests que fallan**

```python
def stub_veo_actions(monkeypatch, actions):
    """Sustituye la lectura de las acciones del partido en la base de datos por `actions`."""
    from mtpy.models import football as models

    queries = []
    monkeypatch.setattr(models.VeoGamesActions, 'get_results', lambda self, query=None, formatted=False: queries.append(query) or actions)
    return queries


def test_veo_events_rebulk_translates_the_actions_of_the_game(football_app, monkeypatch):
    """`rebulk` lee las acciones del partido, borra sus eventos y carga los traducidos."""
    from mtpy.lib import veo

    pipeline = build_pipeline('VeoGamesEvents')
    stub_veo_game(monkeypatch, VEO_GAME)
    queries = stub_veo_actions(monkeypatch, veo.build_actions(veo.parse_source(match_rows())[0], VEO_GAME, {1: 'CD Laredo', 2: 'CD Bezana'}))

    pipeline.run('rebulk', chunk=VEO_CHUNK, position=(1, 1))

    delete, load = football_app.db.statements
    assert queries == [{'filters': ['competition_id = 3', 'day = 12', 'game_id = 99']}]
    assert delete == 'DELETE FROM football.veo_games_events WHERE {}'.format(VEO_WHERE)
    assert load.startswith('INSERT INTO football.veo_games_events') and pipeline.result is None
    assert pipeline.line[0] == '{}: 2 eventos de Veo (pass 1, shot 1)'.format(VEO_CHUNK)
    assert pipeline.line[1] == 'Sin éxito conocido: shot 1'


@pytest.mark.parametrize('actions, word', [('none', 'acciones'), ('untranslatable', 'ningún evento')])
def test_veo_events_end_as_failed_before_deleting_anything(football_app, monkeypatch, actions, word):
    """Sin acciones cargadas, o si de ellas no sale ningún evento, no se borra nada."""
    from mtpy.lib import veo

    pipeline = build_pipeline('VeoGamesEvents')
    stub_veo_game(monkeypatch, VEO_GAME)
    full = veo.build_actions(veo.parse_source(match_rows())[0], VEO_GAME, {1: 'CD Laredo', 2: 'CD Bezana'})
    stub_veo_actions(monkeypatch, full.iloc[:0] if actions == 'none' else full[full.action == 'goal_kick'])

    pipeline.run('rebulk', chunk=VEO_CHUNK, position=(1, 1))

    assert football_app.db.statements == [] and pipeline.result['status'] == 'failed'
    assert word in pipeline.result['reason']
```

Ampliar `test_veo_chunks_are_listed_from_the_veo_folder` para que compruebe los dos pipelines, y añadir a `test_remove_task_deletes_only_the_rows_of_its_chunk` la fila `('VeoGamesEvents', {'cgame': {'competition_id': 3, 'day': 12, 'id': 99, 'team_id': 1}}, VEO_WHERE)`.

El partido sintético da dos eventos: el pase (completado) y el tiro de penalti, sin desenlace. Las tres filas `goal_kick` y la `penalty_kick` no producen ninguno.

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python -m pytest tests/test_football_pipelines.py -q -k veo`
Expected: FAIL, `No module named 'mtpy.pipelines.VeoGamesEvents'`.

- [ ] **Step 3: Implementar el pipeline**

- `read_task`: `models.VeoGamesActions().get_results(query={'filters': [...]}, formatted=True)` con los tres filtros del test. Sin filas: `fail('El partido no tiene acciones cargadas: ejecuta antes veo_games_actions para <chunk>')`.
- `transform_task`: `veo.build_events(self.data)`. Sin eventos: `fail('De las acciones del partido no sale ningún evento')`. `self.line`: `'<chunk>: <N> eventos de Veo (<tipo> <n>, …)'`, con los tipos por orden alfabético; y, si los hay, `'Sin éxito conocido: <tipo> <n>, …'`.
- `setup_task`, `remove_task`, `get_chunks` y `pipes` son los heredados; `remove_task` actúa sobre `self.target`, que aquí es la tabla de eventos.

- [ ] **Step 4: Ejecutar y ver que pasan**

Run: `python -m pytest tests/test_football_pipelines.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add mtpy/pipelines/VeoGamesEvents.py tests/test_football_pipelines.py
git commit -m "Pipeline VeoGamesEvents: de las acciones de un partido a football.veo_games_events"
```

---

### Task 9: Datos de referencia — lectura y plan

**Files:**
- Create: `mtpy/lib/reference.py`, `tests/test_football_reference.py`

**Interfaces:**
- Produces, en `mtpy/lib/reference.py` (sin `App` ni base de datos):
  - `class ReferenceFileError(ValueError)`: mensaje en español.
  - `read_competitions_teams(fs: FileSystem, key: str) -> pd.DataFrame`: lee `reference/competitions-teams-<key>.xlsx`. Columnas: `tournament`, `season`, `level`, `group`, `name`, `code`, `bs_ref`.
  - `read_teams_games(fs: FileSystem, key: str) -> pd.DataFrame`: lee todos los `reference/teams-games-<key>-<nivel>-<grupo>-<equipo>.csv`. Columnas: `tournament`, `season`, `level`, `group`, `team` (código en mayúsculas), `day`, `date`, `loc`, `rival`, `score_team`, `score_rival`. Sin ficheros, marco vacío.
  - `build_plan(sheet, calendar, competitions, teams, links, games) -> dict`: los dos primeros son lo leído; los otros cuatro, el contenido actual de `competitions`, `teams`, `competitions_teams` y `teams_games`. Devuelve `{'competitions', 'teams', 'competitions_teams', 'teams_games'}`, cada uno un marco con las columnas de su modelo y solo las filas que hay que escribir, más `'warnings': list[str]`.
  - `describe_plan(plan: dict) -> list[str]`: las líneas del plan, en español.

- [ ] **Step 1: Escribir los tests que fallan**

```python
import os

import pandas as pd
import pytest

from mtpy.core.io import FileSystem
from mtpy.lib import reference
from mtpy.models import football as models

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SHEET = pd.DataFrame({'name': ['CD Laredo ', 'CD Bezana'], 'code': ['CDL', ' BEZ'], 'bs_ref': ['Laredo', 'Bezana']})
CALENDAR = 'day,date,loc,rival,score_team,score_rival\n12,2026-11-21,away,BEZ,,\n'
TEAMS = pd.DataFrame({'id': [40, 252], 'name': ['CD Laredo', 'CD Bezana'], 'code': ['CDL', 'BEZ'],
                      'bs_ref': ['Laredo', 'Bezana'], 'instat_alias': [[], []]})


def empty(model):
    """Marco vacío con las columnas del modelo `model`."""
    return pd.DataFrame(columns=getattr(models, model)().columns)


def write_reference(root, tabs=None, calendar=CALENDAR, name='teams-games-es-2627-5-3-cdl.csv'):
    """Escribe en `root/reference/` la hoja de equipos de `es-2627` y, si se da, un calendario."""
    folder = os.path.join(str(root), 'reference')
    os.makedirs(folder, exist_ok=True)
    with pd.ExcelWriter(os.path.join(folder, 'competitions-teams-es-2627.xlsx')) as writer:
        for tab, frame in (tabs or {'5-3': SHEET}).items():
            frame.to_excel(writer, sheet_name=tab, index=False)
    if calendar is not None:
        with open(os.path.join(folder, name), 'w') as handle:
            handle.write(calendar)
    return FileSystem(str(root))


def read(fs):
    """Hoja y calendario de `es-2627` leídos de `fs`."""
    return reference.read_competitions_teams(fs, 'es-2627'), reference.read_teams_games(fs, 'es-2627')


def test_reference_files_are_read_with_their_competition_and_trimmed(fresh_app, tmp_path):
    """La hoja da una fila por equipo con su competición, y los espacios sobrantes no cuentan."""
    sheet, calendar = read(write_reference(tmp_path))
    assert sheet.to_dict('records')[0] == {'tournament': 'es', 'season': 2627, 'level': 5, 'group': 3,
                                           'name': 'CD Laredo', 'code': 'CDL', 'bs_ref': 'Laredo'}
    assert sheet.code.tolist() == ['CDL', 'BEZ']
    game = calendar.iloc[0]
    assert (game.team, game.day, game['loc'], game.rival) == ('CDL', 12, 'away', 'BEZ') and pd.isna(game.score_team)
    assert game.date == pd.Timestamp('2026-11-21')


@pytest.mark.parametrize('tabs, calendar, word', [
    ({'cinco': SHEET}, None, 'pestaña'),
    ({'5-3': SHEET.drop(columns=['code'])}, None, 'code'),
    ({'5-3': SHEET.assign(code=['CDL', 'CDL'])}, None, 'CDL'),
    ({'5-3': SHEET.assign(code=['CDL', 'be'])}, None, 'be'),
    (None, CALENDAR.replace('away', 'fuera'), 'fuera'),
    (None, CALENDAR.replace(',,', ',3,'), 'marcador'),
    (None, CALENDAR + CALENDAR.split('\n')[1] + '\n', 'jornada 12'),
])
def test_reference_files_that_break_the_format_are_rejected(fresh_app, tmp_path, tabs, calendar, word):
    """Una pestaña mal nombrada, un código repetido o mal formado, un `loc` raro o medio marcador se rechazan."""
    with pytest.raises(reference.ReferenceFileError, match=word):
        read(write_reference(tmp_path, tabs=tabs, calendar=calendar))


def test_a_missing_sheet_is_an_error_and_a_missing_calendar_is_not(fresh_app, tmp_path):
    """Sin hoja de equipos no hay nada que hacer; sin calendarios solo se dan de alta competición y equipos."""
    with pytest.raises(reference.ReferenceFileError, match='competitions-teams-es-2627.xlsx'):
        reference.read_competitions_teams(FileSystem(str(tmp_path)), 'es-2627')
    assert read(write_reference(tmp_path, calendar=None))[1].empty


def test_the_plan_adds_what_is_missing_and_numbers_it_after_what_exists(fresh_app, tmp_path):
    """Con los equipos ya en la base de datos, el plan crea la competición, sus dos enlaces y el partido."""
    sheet, calendar = read(write_reference(tmp_path, calendar=CALENDAR.replace(',,', ',3,1')))
    competitions = pd.DataFrame({'id': [7], 'tournament': ['es'], 'season': [2324], 'level': [5], 'group': [3], 'instat_alias': [None]})
    plan = reference.build_plan(sheet, calendar, competitions, TEAMS, empty('CompetitionsTeams'), empty('TeamsGames'))
    assert plan['competitions'][['id', 'tournament', 'season', 'level', 'group']].values.tolist() == [[8, 'es', 2627, 5, 3]]
    assert plan['teams'].empty and plan['warnings'] == []
    assert plan['competitions_teams'].values.tolist() == [[8, 40], [8, 252]]
    game = plan['teams_games'].iloc[0]
    assert (game.id, game.competition_id, game.team_id, game.day, game['loc'], game.team_rival_id) == (1, 8, 40, 12, 'away', 252)
    assert (game.result, game.score_team, game.score_rival) == ('won', 3, 1)
    assert reference.describe_plan(plan) == [
        'Competiciones nuevas: 1 (es-2627-5-3)', 'Equipos nuevos: 0',
        'Enlaces competición-equipo nuevos: 2', 'Partidos nuevos o cambiados: 1',
    ]


def test_the_plan_is_empty_when_everything_is_already_there(fresh_app, tmp_path):
    """Una segunda pasada con los mismos ficheros no tiene nada que escribir."""
    sheet, calendar = read(write_reference(tmp_path))
    first = reference.build_plan(sheet, calendar, empty('Competitions'), TEAMS, empty('CompetitionsTeams'), empty('TeamsGames'))
    again = reference.build_plan(sheet, calendar, first['competitions'], TEAMS, first['competitions_teams'], first['teams_games'])
    assert all(again[table].empty for table in ('competitions', 'teams', 'competitions_teams', 'teams_games'))


def test_the_plan_never_changes_a_team_that_exists_and_names_the_new_ones(fresh_app, tmp_path):
    """Un equipo existente con otro código se avisa y se deja; un nombre que no está es un equipo nuevo."""
    tab = pd.DataFrame({'name': ['CD Laredo', 'Bezana CD'], 'code': ['LAR', 'BEZ'], 'bs_ref': ['Laredo', 'Bezana']})
    sheet, calendar = read(write_reference(tmp_path, tabs={'5-3': tab}, calendar=None))
    plan = reference.build_plan(sheet, calendar, empty('Competitions'), TEAMS, empty('CompetitionsTeams'), empty('TeamsGames'))
    assert plan['teams'][['id', 'name', 'code']].values.tolist() == [[253, 'Bezana CD', 'BEZ']]
    assert plan['warnings'] == ['CD Laredo tiene el código CDL en la base de datos y LAR en la hoja: no se modifica']
    assert reference.describe_plan(plan)[1] == 'Equipos nuevos: 1 (Bezana CD)'
    assert reference.describe_plan(plan)[-1] == 'Aviso: ' + plan['warnings'][0]


def test_a_calendar_must_name_teams_of_its_sheet(fresh_app, tmp_path):
    """Un rival o un equipo que no está en la pestaña de su competición es un error del fichero."""
    sheet, calendar = read(write_reference(tmp_path, calendar=CALENDAR.replace('BEZ', 'GIM')))
    with pytest.raises(reference.ReferenceFileError, match='GIM'):
        reference.build_plan(sheet, calendar, empty('Competitions'), TEAMS, empty('CompetitionsTeams'), empty('TeamsGames'))
```

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python -m pytest tests/test_football_reference.py -q`
Expected: FAIL, `No module named 'mtpy.lib.reference'`.

- [ ] **Step 3: Implementar `mtpy/lib/reference.py`**

Sección 6.2 del diseño. Lo que los tests no fijan:

- La hoja se abre con `pd.ExcelFile(fs.get_path(...))`. Pestaña válida: `^[0-9]-[0-9]$`. `name` y `code` se recortan; `code` válido: `^[A-Z]{3}$` tras recortar; `bs_ref` es opcional. `name` y `code` únicos por pestaña.
- Calendario: `day` entero y único por fichero; `loc` en `home`, `away`; los dos marcadores o ninguno; `rival` recortado.
- `build_plan` comprueba que el equipo de cada calendario y cada `rival` están en la pestaña de su nivel y grupo; si no, `ReferenceFileError` con el código que falta.
- Coincidencias: competición por `tournament`, `season`, `level`, `group`; equipo por `name` exacto; partido por `competition_id`, `team_id`, `day`.
- Identificadores nuevos: `max(id) + 1` en adelante por tabla, o desde 1 si está vacía, en el orden de la hoja y del calendario. Las filas del plan que se refieren a una competición o un equipo nuevos usan ese identificador.
- Equipo nuevo: `instat_alias` = `[]`. Competición nueva: `instat_alias` vacío.
- `result`: `won`, `lost` o `tied` según el marcador; vacío sin marcador.
- Un partido existente entra en el plan, con su `id`, solo si cambia `date`, `loc`, `team_rival_id`, `score_team`, `score_rival` o `result`.
- Avisos: código o `bs_ref` de un equipo existente distintos de los de la hoja, con el texto del test (y `bs_ref` en lugar de `código`).

- [ ] **Step 4: Ejecutar y ver que pasan**

Run: `python -m pytest tests/test_football_reference.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add mtpy/lib/reference.py tests/test_football_reference.py
git commit -m "Datos de referencia: leer la hoja de equipos y el calendario y calcular qué falta"
```

---

### Task 10: Job `Reference` y borrador de `es-2627`

**Files:**
- Create: `mtpy/jobs/Reference.py`, `data/reference/competitions-teams-es-2627.xlsx`, `data/reference/teams-games-es-2627-5-3-cdl.csv`
- Modify: `tests/test_football_reference.py`

**Interfaces:**
- Consumes: `reference.read_competitions_teams`, `read_teams_games`, `build_plan`, `describe_plan` (tarea 9); `Job` de `mtpy/core/worker.py`; los modelos `Competitions`, `Teams`, `CompetitionsTeams`, `TeamsGames`; `self.app.data` (un `FileSystem` sobre `data/`).
- Produces: `Reference(Job)` con `run(self, key: str = None, apply: bool = False, **kwargs)` y `lines: list[str]`, las líneas que ha enseñado.

- [ ] **Step 1: Escribir los tests que fallan**, en `tests/test_football_reference.py`

```python
@pytest.fixture
def reference_app(football_app, tmp_path, monkeypatch):
    """Hoja y calendario de prueba en `data/`, las cuatro tablas simuladas (`tables`) y las secuencias ajustadas (`resets`)."""
    tables = {'Competitions': empty('Competitions'), 'Teams': TEAMS,
              'CompetitionsTeams': empty('CompetitionsTeams'), 'TeamsGames': empty('TeamsGames')}
    resets = []
    football_app.set('data', write_reference(tmp_path))
    for name in tables:
        monkeypatch.setattr(getattr(models, name), 'get_results',
                            lambda self, query=None, formatted=False: tables[type(self).__name__])
    monkeypatch.setattr(models.Model, 'reset_autokey', lambda self: resets.append(self.table))
    return types.SimpleNamespace(db=football_app.db, data=football_app.data, tables=tables, resets=resets)


def test_reference_shows_the_plan_and_writes_nothing_without_apply(reference_app):
    """Sin `apply` el job enseña el plan y no envía ninguna escritura."""
    job = jobs.Reference()
    job.dispatch(key='es-2627')
    assert reference_app.db.statements == [] and reference_app.resets == []
    assert job.lines[:4] == ['Competiciones nuevas: 1 (es-2627-5-3)', 'Equipos nuevos: 0',
                             'Enlaces competición-equipo nuevos: 2', 'Partidos nuevos o cambiados: 1']
    assert job.lines[-1] == 'No se ha escrito nada. Para aplicar el plan, repite con "apply": true'


def test_reference_applies_the_plan_in_order(reference_app):
    """Con `apply` escribe competición, enlaces y partido, por ese orden, y ajusta las secuencias."""
    job = jobs.Reference()
    job.dispatch(key='es-2627', apply=True)
    competitions, links, games = reference_app.db.statements
    assert competitions.startswith('INSERT INTO football.competitions ') and 'ON CONFLICT' in competitions
    assert links == ('INSERT INTO football.competitions_teams ("competition_id", "team_id") '
                     'VALUES (1, 40), (1, 252) ON CONFLICT DO NOTHING')
    assert games.startswith('INSERT INTO football.teams_games ') and 'ON CONFLICT' in games
    assert reference_app.resets == ['football.competitions', 'football.teams', 'football.teams_games']
    assert job.lines[-1] == 'Plan aplicado'


def test_reference_has_nothing_to_write_the_second_time(reference_app):
    """Repetir el job con lo ya cargado no envía ninguna escritura."""
    sheet, calendar = read(reference_app.data)
    plan = reference.build_plan(sheet, calendar, *[reference_app.tables[name] for name in
                                                   ('Competitions', 'Teams', 'CompetitionsTeams', 'TeamsGames')])
    reference_app.tables.update(Competitions=plan['competitions'], CompetitionsTeams=plan['competitions_teams'],
                                TeamsGames=plan['teams_games'])
    job = jobs.Reference()
    job.dispatch(key='es-2627', apply=True)
    assert reference_app.db.statements == [] and job.lines[-1] == 'No hay nada que escribir'


def test_reference_needs_a_key(reference_app):
    """Sin la clave `<torneo>-<temporada>` el job falla diciendo qué falta."""
    with pytest.raises(ValueError, match='key'):
        jobs.Reference().dispatch()


def test_the_draft_files_of_es_2627_are_valid(fresh_app):
    """El borrador versionado en `data/reference/` se lee sin errores y trae el partido del ejemplo."""
    sheet, calendar = read(FileSystem(os.path.join(ROOT, 'data')))
    assert sheet[['level', 'group', 'name', 'code']].values.tolist() == [[5, 3, 'CD Laredo', 'CDL'], [5, 3, 'CD Bezana', 'BEZ']]
    game = calendar.iloc[0]
    assert (game.team, game.day, game['loc'], game.rival, game.date) == ('CDL', 12, 'away', 'BEZ', pd.Timestamp('2026-11-21'))
    assert pd.isna(game.score_team) and len(calendar) == 1
```

Añadir a la cabecera `import types` y `from mtpy import jobs`. `football_app` es la fixture de `tests/test_football_pipelines.py`: moverla, junto con `RecordingAdapter`, a `tests/conftest.py` para que la usen los dos ficheros, sin cambiarla.

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python -m pytest tests/test_football_reference.py -q`
Expected: FAIL, `No module named 'mtpy.jobs.Reference'` y, en el último, falta el fichero.

- [ ] **Step 3: Implementar `mtpy/jobs/Reference.py`**

- Sin `key`: `ValueError('Falta el parámetro "key" (<torneo>-<temporada>), por ejemplo es-2627')`.
- Lee los ficheros de `self.app.data` y las cuatro tablas con `get_results(formatted=True)`; la de partidos, completa.
- Enseña cada línea de `describe_plan` con `print` y con `self.log('info', …)` y la guarda en `self.lines`. Línea final: `'No hay nada que escribir'` si el plan no tiene filas, con o sin `apply`; si las tiene, `'No se ha escrito nada. Para aplicar el plan, repite con "apply": true'` sin `apply` y `'Plan aplicado'` con él.
- Con `apply`, y solo para los marcos del plan que tengan filas: `competitions`, `teams` y `teams_games` con la misma secuencia que `Pipeline.upsert_task` (`mtpy/core/worker.py:963`): con stage, `stage_write`, `upsert()` y `stage_clean()`; sin stage, `upsert(datos)`. Los datos se pasan antes por `format_data(..., int_type='nullable', bin_type='nullable', obj_type='json', sort=True)`. `competitions_teams` se inserta siempre con `execute` de la sentencia exacta del test. Después, `reset_autokey()` de `Competitions`, `Teams` y `TeamsGames`, por ese orden, si se escribió algo.
- No alerta al terminar bien. Un `ReferenceFileError` se deja salir: `dispatch` alerta y `job.py` devuelve 1.

- [ ] **Step 4: Crear el borrador de `es-2627`**

`data/reference/teams-games-es-2627-5-3-cdl.csv`:

```
day,date,loc,rival,score_team,score_rival
12,2026-11-21,away,BEZ,,
```

`data/reference/competitions-teams-es-2627.xlsx`, con una orden de un solo uso que no se versiona:

```bash
python -c "import pandas as pd; pd.DataFrame({'name': ['CD Laredo', 'CD Bezana'], 'code': ['CDL', 'BEZ'], 'bs_ref': ['Laredo', 'Bezana']}).to_excel('data/reference/competitions-teams-es-2627.xlsx', sheet_name='5-3', index=False)"
```

Los nombres y los `bs_ref` salen de `files/teams.csv` y de `files/static/competitions-teams-es-2324.xlsx`, que son ficheros locales antiguos: no están comprobados contra producción. Luis los revisa y pone el marcador.

- [ ] **Step 5: Ejecutar y ver que pasan**

Run: `python -m pytest -q`
Expected: PASS, toda la suite.

- [ ] **Step 6: Commit**

```bash
git add mtpy/jobs/Reference.py data/reference tests/conftest.py tests/test_football_pipelines.py tests/test_football_reference.py
git commit -m "Job reference: alta de competición, equipos y partidos desde data/reference"
```

---

### Task 11: Comprobación con el partido real y documentación

**Files:**
- Create: `tests/test_football_veo_sample.py`
- Modify: `CLAUDE.md`, `docs/ROADMAP.md`, `docs/AUDIT.md`

**Interfaces:**
- Consumes: `veo.parse_source`, `veo.get_attack_directions`, `veo.build_actions`, `veo.build_events`; `GAME`, `TEAM_NAMES` de `tests/veo_samples.py`.

- [ ] **Step 1: Escribir el test del partido real**

Busca el CSV en `files/veo/es-2627/CDL/veo-events-es-2627-5-3-12-cdl-a-bez.csv` y, si no está, en `files/events/veo-L12-bezana-laredo-2026-11-21.csv`. Si no está en ninguno, `pytest.skip`. No abre conexión: usa `GAME` y `TEAM_NAMES`.

```python
import os

import pandas as pd
import pytest

from mtpy.lib import veo
from tests.veo_samples import GAME, TEAM_NAMES

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PATHS = [
    os.path.join(ROOT, 'files', 'veo', 'es-2627', 'CDL', 'veo-events-es-2627-5-3-12-cdl-a-bez.csv'),
    os.path.join(ROOT, 'files', 'events', 'veo-L12-bezana-laredo-2026-11-21.csv'),
]


@pytest.fixture(scope='module')
def match():
    """Fuente, acciones y eventos del Bezana-Laredo real, o el test se salta si el fichero no está en `files/`."""
    path = next((p for p in PATHS if os.path.exists(p)), None)
    if path is None:
        pytest.skip('El CSV de Veo del partido no está en files/')
    source, _ = veo.parse_source(pd.read_csv(path, encoding='utf-8-sig'))
    actions = veo.build_actions(source, GAME, TEAM_NAMES)
    return source, actions, veo.build_events(actions)


def test_the_real_match_loads_with_its_attack_directions(match):
    """2.220 acciones, y el Laredo ataca hacia x = 1 en la primera parte y hacia x = 0 en la segunda."""
    source, actions, _ = match
    assert len(actions) == 2220 and veo.get_attack_directions(source) == {1: 1, 2: -1}
    first = actions[actions.action == 'pass'].iloc[0]
    assert (first.team_id, first.num, first.dnum) == (1, 8, 15)
    assert (first.cx, first.cy, first.dx, first.dy) == pytest.approx((56.0, 36.3, 32.3, 34.5), abs=0.1)
    penalty = actions[actions.action == 'penalty_kick'].iloc[0]
    assert (penalty.split, penalty.cx) == (1, pytest.approx(94.7, abs=0.1))


def test_the_real_match_has_its_shots_goals_and_fouls(match):
    """18 tiros (4 goles, 4 paradas, 8 fuera y 2 sin desenlace) y 27 faltas, una de ellas penalti."""
    events = match[2]
    shots = events[events.event_type == 'shot']
    assert shots.outcome.fillna('-').value_counts().to_dict() == {'wide': 8, 'goal': 4, 'saved': 4, '-': 2}
    assert shots[shots.outcome == 'goal'].team_id.value_counts().to_dict() == {1: 3, 2: 1}
    fouls = events[events.event_type == 'foul']
    assert len(fouls) == 27 and fouls.event.value_counts().to_dict() == {'foul': 26, 'penalty': 1}
    penalty = fouls[fouls.event == 'penalty'].iloc[0]
    assert (penalty.team_id, penalty.num) == (2, 4) and penalty.tsec == pytest.approx(6497.133)


def test_the_real_match_keeps_the_model_consistent(match):
    """Cada pase de Veo da un evento, las tuplas tienen dos filas de equipos distintos y no hay claves repetidas."""
    _, actions, events = match
    passes = events[events.action == 'pass']
    assert len(passes) == 956 and set(passes.event_type) <= {'pass', 'interception'}
    assert not events.duplicated(['event_id', 'sub_id']).any() and not events.duplicated('action_id').any()
    tuples = events.groupby('tuple_id').team_id.agg(['size', 'nunique'])
    assert tuples['size'].max() == 2 and (tuples[tuples['size'] == 2]['nunique'] == 2).all()
    assert set(events.event_type) <= {'pass', 'shot', 'foul', 'duel', 'interception', 'pickup'}
    assert not events.action.isin(['out_of_play', 'throw_in', 'goal_kick', 'corner_kick', 'free_kick', 'kick_off',
                                   'penalty_kick', 'foul_target']).any()
```

- [ ] **Step 2: Ejecutarlo**

Run: `python -m pytest tests/test_football_veo_sample.py -q`
Expected: PASS (3 tests) con el fichero en `files/events/`; SKIPPED si no está.

Si una cifra no cuadra, aplicar la última restricción global: no se toca la regla para que cuadre. Las cifras de tiros y faltas están contadas a mano sobre el CSV el 2026-12-01.

- [ ] **Step 3: Anotar el resultado para Luis**

Con el fichero presente, imprimir una vez (sin guardarlo en el repositorio) el recuento de eventos por `event_type` y `event`, y cuántos quedan con `success` vacío por tipo. Esas dos tablas van en el mensaje del commit y en el informe final: son lo primero que Luis querrá ver de la traducción.

- [ ] **Step 4: Actualizar la documentación**

- `CLAUDE.md`, «Current state»: los pipelines son once; `VeoGamesActions` y `VeoGamesEvents` existen, están probados sin base de datos y **no se han ejecutado nunca contra una**; sus tablas no existen todavía en ninguna base de datos y se crean con `create()` desde `notebooks/build/Models.ipynb`. «Commands»: las cuatro órdenes de la sección 6.1 del diseño. «Architecture»: `mtpy/lib/veo.py`, `mtpy/lib/reference.py`, el job `reference` (plan por defecto, `apply` para escribir) y `data/reference/`, que ya existe. Quitar «the folder does not exist yet» de la descripción de `data`.
- `docs/ROADMAP.md`, Proyecto 1: enlazar el diseño y este plan y decir qué queda (la puesta en marcha de la sección 6.8 del diseño, que decide Luis).
- `docs/AUDIT.md`: en REP-01, que competición, equipos y partidos se dan de alta desde `data/reference/` con el job `reference`, y que `games_players` y `players` siguen sin fuente aquí. Una fila nueva `DAT-14`, estado `Abierto`, severidad `Media`, en `mtpy/core/data.py:1022-1045`: `build_upsert_query` genera `ON CONFLICT (…) DO UPDATE SET` sin nada detrás cuando todas las columnas son clave (`competitions_teams`), que PostgreSQL rechaza; solo afecta al `upsert` sin stage; el job `reference` lo rodea con `INSERT … ON CONFLICT DO NOTHING`. Y, en el recuento de hallazgos del principio, uno más.

- [ ] **Step 5: Suite completa y compilación**

Run: `python -m pytest -q && python -m compileall -q mtpy`
Expected: todo PASS (los 165 tests anteriores más los nuevos; los del partido real pasan o se saltan), y `compileall` sin salida.

- [ ] **Step 6: Commit**

```bash
git add tests/test_football_veo_sample.py CLAUDE.md docs/ROADMAP.md docs/AUDIT.md
git commit -m "Conector de Veo comprobado con el partido real y documentado"
```

---

## Después del plan

La puesta en marcha (sección 6.8 del diseño) no es parte de este plan: son ejecuciones contra una base de datos y las pide Luis, una a una. Tampoco lo es mover el CSV y el vídeo del ejemplo a `files/veo/es-2627/CDL/`, que hace él.
