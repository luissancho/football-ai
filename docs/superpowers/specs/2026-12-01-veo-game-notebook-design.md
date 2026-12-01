# Cuaderno de un partido de Veo — diseño

- **Fecha:** 2026-12-01
- **Estado:** aprobado por Luis el 2026-12-01. No hay nada construido.
- **Origen:** lo pidió Luis el 2026-12-01, tras construir el conector de Veo (`docs/superpowers/specs/2026-12-01-veo-events-design.md`): «la idea es acabar haciendo lo mismo que hacíamos con Instat, replicando sus Notebooks», empezando por el cuaderno de un partido.
- **Partido de trabajo:** Bezana–Laredo, jornada 12 de `es-2627-5-3` (21 de noviembre de 2026). Sus eventos de Veo están en `files/events/veo-L12-bezana-laredo-2026-11-21.csv` y su ficha en la web del club, evento 26903 de la API de SportsPress.

## 1. Qué se quiere y por qué

Hacer con un partido de Veo lo que `notebooks/InstatEventsGame.ipynb` hacía con uno de Instat: ver en el campo los eventos de cada equipo y de cada jugador (mapas de calor, posiciones medias, pases, pérdidas, recuperaciones, tiros) y saltar al vídeo de cualquier jugada.

El cuaderno de Instat sacaba los jugadores (nombre, titular o no, minutos) de las tablas de Instat. Aquí no hay Instat. Luis quiere que los datos del partido salgan de las tablas propias, como en los últimos cuadernos de Catapult:

- `teams_games`: el partido, el rival y el resultado.
- `games_players`: quién jugó, titular o suplente, minutos, goles y tarjetas.
- `players`: el nombre de cada jugador.

`games_players` no tiene fuente en este repositorio. Antes la rellenaba `besoccer`, que solo existe en el monorepo. La nueva fuente es la ficha de cada partido en la web del club (WordPress con SportsPress), que trae los dos equipos completos.

Es el primer cuaderno de una serie: el objetivo final es replicar todos los de Instat con datos de Veo. Por eso este proyecto crea también `football.veo_models`, la tabla de etiquetas y secciones que esos cuadernos necesitan, como `instat_models` y `catapult_models`.

## 2. Objetivos, límites y lo que sería un fracaso

**Objetivos**

1. Rellenar `games_players` de un partido, con los jugadores de los dos equipos, desde la API pública de la web del club, y dar a cada jugador su fila en `players`.
2. Tener `football.veo_models` con las etiquetas en español e inglés y las secciones del vocabulario de Veo, sembrada desde un fichero versionado.
3. Un cuaderno `notebooks/VeoEventsGame.ipynb` que reproduzca lo que de `InstatEventsGame` se puede hacer con eventos de Veo.
4. Que la parte que puede fallar (leer la API, emparejar jugadores, cruzar eventos con jugadores, preparar los datos de cada gráfico) esté en funciones con tests que no necesitan base de datos ni red.

**Fuera de alcance**

- Jugadas, posesión y todo lo que se apoya en ellas: momentum, «ataques que acaban en tiro», el contexto de cada pérdida y de cada recuperación. Veo no trae secuencias; deducirlas sería una regla nueva que tendría que aprobarse aparte.
- Centros. Veo no los etiqueta.
- La matriz por segundo de `InstatGameEvents.get_matrix` y los gráficos que la usan.
- Estadísticas agregadas por equipo o por jugador (los otros cuadernos de Instat). Son el siguiente proyecto, y `veo_models` ya deja su sitio.
- La demarcación de cada jugador. La web la da (portero, defensa, centrocampista, delantero), pero `games_players` no tiene columna para ella. Para separar a los porteros, el cuaderno usa la columna `position` de las acciones de Veo.
- Rellenar desde la web el marcador de `teams_games`. Lo sigue poniendo Luis en el calendario. El job sí avisa si la web y `teams_games` no coinciden.
- Cambiar el código de Instat, `mtpy/core` o los cuadernos existentes.

**Sería un fracaso, aunque funcione**

- Que un jugador del Laredo quede emparejado con otra persona de `players`, porque entonces sus datos se mezclan con los de esa persona en Catapult y en las temporadas siguientes.
- Duplicar en `players` a un jugador del Laredo que ya estaba.
- Borrar o cambiar filas de `players` o de `games_players` que no son del partido que se carga.
- Escribir en producción sin que Luis lo haya pedido para esa ejecución.
- Un cuaderno que da cifras sin decir de dónde salen: que un jugador aparezca con nombre por un cruce equivocado de dorsales.

## 3. Restricciones

Las de `CLAUDE.md`, en particular:

- `.env` apunta a producción. Nada se ejecuta contra una base de datos salvo que Luis lo pida. Las comprobaciones son tests sin conexión.
- No se instalan paquetes; `requests` 2.33.1 ya está fijado y se usa con `timeout` (FUT-12 de la auditoría).
- El repositorio es público: no se versionan respuestas reales de la API ni salidas del cuaderno ejecutado contra producción. Los nombres de los jugadores son públicos en la web del club; aun así, los tests usan datos sintéticos.
- Texto para el usuario en español, identificadores en inglés, docstring numpydoc en cada función, test con su frase en español.

## 4. De qué se parte

### 4.1 La API de la web del club (medida el 2026-12-01)

Base: `https://www.cdlaredo.com/wp-json/sportspress/v2/`, pública, sin credenciales. El monorepo ya la leía en `notebooks/cdlaredo/WP.ipynb`.

- `events?after=<fecha>&before=<fecha>` lista los partidos del club en un intervalo. Entre el 15 y el 25 de noviembre hay tres: el femenino, el juvenil y el primer equipo. Cada uno trae `id`, `date`, `title`, `day`, `teams` (identificadores de WordPress), `main_results` y `performance`.
- `event/<id>/timeline` trae, para el evento 26903:
  - `teams`: por cada equipo, `id`, `name` y `code`. Aquí son `CD Bezana`/`BEZ` y `CD Laredo`/`CDL`, los mismos nombres y códigos del borrador de `data/reference/`.
  - `performance`: por equipo, una entrada por jugador, con clave el identificador de WordPress del jugador y los campos `number`, `name`, `status` (`lineup` o `sub`), `sub` (a quién sustituye, `0` si no sustituye o no jugó), `min`, `goals` (texto como `1 (48')`), `yellowcards`, `redcards` y `owngoals`. La entrada `0` es el total del equipo.
  - `events`: goles, tarjetas y cambios con su minuto, equipo y dorsal.
  - `date`, `day` («Jornada 12»), `league` («Tercera RFEF»), `season`, `minutes` (93).
- `events/<id>` trae lo mismo sin nombres y con la demarcación (`position`: 283 portero, 284 defensa, 279 centrocampista, 280 delantero).
- `players/<id>` trae el nombre (`title`), dorsal y equipos de un jugador.

En el partido de trabajo vienen 16 jugadores del Bezana y 20 del Laredo, con titulares, suplentes que entraron (con sus minutos) y suplentes que no jugaron (`min` 0). El resultado, 1-3, cuadra con los goles de Veo. Los nombres son los de la web, a menudo cortos («Primo», «Sanmi»).

### 4.2 Lo que ya hay en el repositorio

- `GamesPlayers` (`mtpy/models/football.py`): clave `competition_id`, `day`, `game_id`, `split`, `num`; además `player_id`, `player`, `team_id`, `team`, `played`, `started`, `minutes`, `cards_yellow`, `cards_red`, `goals`.
- Cómo la rellenaba `besoccer` (`mtpy/lib/besoccer.py` del monorepo), que es el formato de las filas que ya hay:
  - `game_id` es el `id` de la fila de `teams_games` del equipo para el que se carga el partido;
  - bajo ese `game_id` van los jugadores de los dos equipos;
  - `split` no es la parte del partido sino el equipo (0 o 1);
  - los rivales llevan `player_id` vacío y su nombre en `player`;
  - `played` y `started` son 0 o 1, y `minutes` los minutos jugados.
- `Players` tiene `id` autoincremental, `name`, `code`, `fullname`, `bs_ref` y dos listas de alias (`instat_alias`, `catapult_alias`). No tiene columna para WordPress.
- `InstatModels` y `CatapultModels`: `model`, `pos`, `source`, `name`, `section`, `aggr`, `sign`, `level`, `lang_en`, `lang_es`, clave `model` + `pos`. Se sembraban desde hojas Excel en `files/static/` con un cuaderno.
- El job `reference` (`mtpy/jobs/Reference.py`, `mtpy/lib/reference.py`): plan en seco por defecto, `apply` booleano, escritura con `INSERT … ON CONFLICT` de columnas nombradas.
- Los pipelines de Veo dejan las acciones en `football.veo_games_actions` (con `position` `gk`/`fp` deducido por equipo) y los eventos en `football.veo_games_events`, con `competition_id`, `day`, `game_id`, `team_id` y `num`.
- Funciones de gráficos de campo en `mtpy/lib/utils.py` (`plot_pitch_scatter`, `plot_pitch_heatmap`, sus versiones en rejilla, `plot_pitch_clip`) y de vídeo (`video_extract_event`, `video_extract_frame`). `mplsoccer` está instalado.

### 4.3 El cuaderno de Instat, sección por sección

| Sección de `InstatEventsGame` | Qué necesita | Con Veo |
|---|---|---|
| Datos: acciones, eventos, línea de tiempo, jugadas | `InstatGameEvents` | Acciones y eventos sí; línea de tiempo y jugadas no |
| Resumen y matriz por segundo | `get_summary`, `get_matrix` | Resumen sí (recuentos); matriz no |
| Mapas de calor por equipo y parte; posición media por dorsal | eventos, titulares | Sí |
| Jugador: eventos por minuto, calor por tramos de 10' | eventos | Sí |
| Pases: calor de completados, recepciones, fallidos y destinos; red de pases; flechas con avance | eventos con `dnum`, `dx`, `dy`, `dadv` | Sí |
| Centros | `event == 'cross'` | No |
| Posesión | jugadas | No |
| Pérdidas y recuperaciones: puntos en el campo | `outcome` `loss`, `recovery` | Sí, sin la jugada anterior ni la siguiente |
| Tiros: puntos con flecha y desenlace | eventos de tiro | Sí; «ataques con tiro» no |
| Clips: tabla, campo y vídeo de un momento | `tsec`, vídeo | Sí; `tsec` es tiempo del vídeo de Veo |

## 5. Alternativas consideradas

Las eligió Luis el 2026-12-01.

| Decisión | Elegida | Descartada y por qué |
|---|---|---|
| Identificar a cada jugador | Columna `wp_id` en `players` | Un fichero de equivalencias (hay que mantenerlo a mano); guardar solo nombre y dorsal (no se puede seguir a un jugador entre temporadas ni cruzarlo con Catapult) |
| Jugadores del Laredo sin `wp_id` | El plan propone las parejas como líneas listas para pegar en `data/reference/players-wp.csv`; con `apply` solo se escriben las del fichero; nunca se crea un jugador del Laredo por su cuenta. Elegido tras ver que un apodo de la web («David») puede coincidir con el alias de un exjugador | Emparejar y crear automáticamente (un apodo de la web crearía duplicados); todo a mano (mucho trabajo la primera vez) |
| Jugadores rivales | Se crean en `players` con el nombre de la web y su `wp_id` | Dejarlos sin `player_id`, como hacía `besoccer` |
| Cargar `games_players` | Un job con plan en seco y `apply` | Un pipeline: todo pipeline tiene `bulk`, que vacía la tabla (DAT-01), y una acción mal escrita lo lanza |
| Sembrar `veo_models` | Fichero `data/reference/veo-models.csv` cargado por el job `reference` | Hoja Excel cargada desde un cuaderno, como `instat_models` (sin pruebas ni historial) |
| El cuaderno | Funciones de carga y de preparación con tests en `mtpy/lib/`; las celdas llaman a esas funciones y dibujan | Todo en celdas, como `InstatEventsGame` (no se puede probar y se rompe en silencio) |

## 6. Diseño

### 6.1 Vista general

```
web del club ──(job wp_games_players)──► players (wp_id, rivales nuevos) + games_players
data/reference/veo-models.csv ──(job reference)──► veo_models
teams_games + games_players + players + veo_models + veo_games_actions + veo_games_events
        ──(mtpy/lib/veo_game.py)──► notebooks/VeoEventsGame.ipynb
```

Órdenes nuevas (ninguna se ha ejecutado; todas abren la base de datos de `.env`):

```bash
python job.py wp_games_players '{"game": "es-2627-5-3-12-cdl"}'                  # enseña el plan, no escribe
python job.py wp_games_players '{"game": "es-2627-5-3-12-cdl", "apply": true}'   # escribe
python job.py reference '{"key": "es-2627"}'                                     # ahora incluye veo_models
```

### 6.2 Parte A — Jugadores del partido (`wp_games_players`)

**Cambios de esquema** (los aplica Luis, sección 6.6):

- `players.wp_id`: entero, puede estar vacío. Es el identificador del jugador en la web del club.

**Código:**

- `mtpy/lib/wordpress.py`: cliente de la API (una función por recurso, con `timeout`, cabecera `User-Agent` genérica y error en español si la respuesta no es 200) y funciones puras que convierten la respuesta en marcos de datos. Sin `App` ni base de datos.
- `mtpy/jobs/WpGamesPlayers.py`: el job.
- `data/reference/players-wp.csv` (columnas `wp_id`, `player_id`): las parejas que Luis confirma, versionadas. Es la única vía por la que un jugador del Laredo recibe su `wp_id` o se da de alta (sección «Jugadores del Laredo»). Es un solo fichero que crece con las temporadas: en cada partido se usan las filas cuyo `wp_id` está en ese partido, y las demás se ignoran. Una fila cuyo `wp_id` ya está escrito en `players` con ese mismo `player_id` no hace nada.

**Parámetros del job:** `game` (`<torneo>-<temporada>-<nivel>-<grupo>-<jornada>-<equipo>`, el mismo formato que los chunks de Veo sin localía ni rival), `event` (identificador de WordPress, opcional) y `apply` (booleano, por defecto falso; cualquier otro valor es un error antes de leer nada, como en `reference`).

**Pasos:**

1. **El partido en la base de datos.** Competición, equipo y fila de `teams_games` de ese equipo y jornada, con fecha y rival. Si falta algo, el job falla diciendo qué.
2. **El partido en la web.** Con `event`, ese evento. Sin `event`, los eventos del día de `teams_games.date`. De ellos se queda con el único cuyo `timeline` tiene los dos equipos con los mismos nombres que `teams.name` del equipo y del rival. Si hay cero o más de uno, falla y enseña los candidatos (identificador, título, hora) para repetir con `event`. El femenino y el juvenil tienen otros nombres («CD Laredo Femenino»), así que no se confunden.
3. **Los jugadores de la web.** Una fila por jugador de cada equipo, sin la entrada `0`:
   - `split`: 0 para el local y 1 para el visitante, según el orden de `teams` en el evento (local primero).
   - `num`: `number`.
   - `started`: 1 si `status` es `lineup`.
   - `minutes`: `min` como entero.
   - `played`: 1 si `minutes` > 0.
   - `goals`: número de goles del texto de `goals` (`1 (48')` da 1, `2 (12', 80')` da 2), sin los goles en propia meta.
   - `cards_yellow`, `cards_red`: los números de esos campos, 0 si vienen vacíos.
   - `team_id` y `team`: los de `teams` del equipo de ese lado.
   - Un dorsal repetido dentro de un equipo es un error: la clave de `games_players` es por dorsal.
4. **Emparejar con `players`.**
   - Si algún jugador de `players` tiene ese `wp_id`, es él.
   - **Jugadores del Laredo** (del equipo del parámetro `game`) sin `wp_id`:
     - Si `data/reference/players-wp.csv` trae ese `wp_id`, manda: con `apply` se escribe el `wp_id` en ese `player_id`. Si su `player_id` está vacío, es la orden de crear al jugador con el nombre de la web.
     - Si no, el jugador queda sin `player_id` en esta carga y el plan propone una pareja. Los candidatos son jugadores sin `wp_id` cuyo `name`, `fullname` o alguno de sus alias coincide con el nombre de la web, sin distinguir mayúsculas ni tildes.
       - Con un candidato, el plan da la línea `<wp_id>,<player_id>` lista para pegar, con el nombre de los dos al lado para comprobarla.
       - Con varios, una línea por candidato.
       - Con ninguno, la línea `<wp_id>,` (alta de jugador nuevo).
     - Nada de esto se escribe sin pasar por el fichero: una coincidencia de nombre nunca basta. Una vez escrito, el `wp_id` empareja solo en los partidos siguientes.
   - **Jugadores rivales** sin `wp_id`: se crean en `players` con `name` = nombre de la web y su `wp_id`, sin buscar parecidos. Un rival duplicado de una temporada antigua importa poco; un rival seguido desde ahora vale más.
   - `player` en `games_players`: el `name` de `players` si hay `player_id`; si no, el nombre de la web.
5. **El plan** (siempre se enseña):
   - el partido de la web (identificador, título, fecha, resultado);
   - parejas por `wp_id` ya conocido, parejas y altas del fichero que se escribirán, jugadores del Laredo sin pareja (con las líneas propuestas para el fichero), rivales que se crearán;
   - filas de `games_players`: nuevas, cambiadas (con valor guardado y nuevo, como en `reference`) y las que sobran (filas guardadas de ese `game_id` cuyo `split` + `num` ya no está en la web);
   - aviso si el resultado de la web y el de `teams_games` no coinciden, o si `teams_games` aún no tiene marcador.
   - La línea final, igual que en `reference`: «No hay nada que escribir», «No se ha escrito nada. Para aplicar el plan, repite con "apply": true» o «Plan aplicado».
6. **Con `apply`, en este orden:**
   1. `players`: el `wp_id` de las parejas nuevas, con un `UPDATE` que solo toca esa columna de esa fila; nunca se reescriben las demás columnas de un jugador existente. Después, las filas nuevas (rivales y altas pedidas en el fichero), con `id` = `max(id) + 1` en adelante, y el ajuste de la secuencia.
   2. `games_players`: las filas nuevas y cambiadas con un `INSERT … ON CONFLICT` de columnas nombradas sobre la clave; después se borran las filas que sobran de ese `game_id`, y solo esas.
   - Repetir el job con la misma web no escribe nada.
   - Un fallo a medias se arregla repitiéndolo: todo lo que escribe sale de la web y del estado guardado.

### 6.3 Parte B — Etiquetas (`veo_models`)

- **Modelo `VeoModels`** en `mtpy/models/football.py`, tabla `football.veo_models`, con las columnas y la clave de `InstatModels`.
- **`data/reference/veo-models.csv`**, con esas columnas y estos `model`:
  - `Actions`: una fila por tipo de Veo. `source` = el `eventType` de Veo, `name` = la acción (`tackle_target`…), `section` = el tipo de evento al que da lugar, si da alguno.
  - `EventTypes`: `pass`, `shot`, `foul`, `duel`, `interception`, `pickup`.
  - `Events`: los subtipos del vocabulario de la sección 6.4 del diseño de eventos (`pass`, `throwin`, `goal_kick`, `free_kick_pass`, `corner_pass`, `shot`, `free_kick_shot`, `penalty_shot`, `foul`, `penalty`, `duel`, `tackle`, `dribble`, `interception`, `interception_pass`, `pickup`…), con `section` = su `event_type`.
  - `Outcomes`: los desenlaces (`goal`, `saved`, `wide`, `loss`, `recovery`, `out`, `posession`…).
  - `aggr` = `sum`, `sign` = `pos` o `neg` según si es bueno para el equipo, `level` como en Instat, `lang_es` y `lang_en`.
  - Las etiquetas son un borrador que revisa Luis.
- **El job `reference`** lee además ese fichero en cada ejecución, sea cual sea la `key`, y su plan añade «Etiquetas de Veo nuevas o cambiadas: N», con las mismas reglas de siempre: en seco por defecto, nunca borra, `INSERT … ON CONFLICT` sobre `model` + `pos`. Un `model` + `pos` repetido o un `name` vacío en el fichero es un error del fichero.

### 6.4 Parte C — El cuaderno

**`mtpy/lib/veo_game.py`**, con dos tipos de funciones:

- **De carga** (leen de la base de datos con los modelos, y en los tests con `get_results` simulado):
  - `load_game(ckey, day, team)`: devuelve el partido (fila de `teams_games` con nombres y códigos de los dos equipos y el resultado), sus jugadores (`games_players` + `players`), sus acciones, sus eventos y las etiquetas de `veo_models` en el idioma pedido.
  - Si el partido no tiene eventos de Veo cargados, error en español que dice qué pipeline ejecutar. Si no tiene filas en `games_players`, aviso y se sigue solo con dorsales.
- **De preparación** (puras, sin base de datos):
  - Cruzar eventos y acciones con los jugadores por `team_id` + `num`, añadiendo `player`, `player_id`, `started` y `minutes`. Un dorsal de Veo que no está en `games_players` queda con `player` vacío y aparece en un recuento de «dorsales sin jugador»: nunca se rellena por aproximación.
  - Recuentos por equipo y tipo con etiquetas (el resumen).
  - Posición media por dorsal y parte.
  - Pases completados, fallidos, recepciones y destinos.
  - La red de pases: pares pasador–receptor de pases completados, con sus recuentos y la posición media de cada jugador.
  - Pérdidas (`outcome` `loss`) y recuperaciones (`outcome` `recovery`).
  - Tiros con su desenlace.
  - Los eventos de un tramo de tiempo para un clip.
  - Coordenadas en el sentido de ataque de cada equipo para los gráficos en que hace falta (los eventos ya están en el marco de su equipo; se da la vuelta al rival cuando se dibujan juntos).

**`notebooks/VeoEventsGame.ipynb`**:

- **Parámetros:** `tournament`, `season`, `level`, `group`, `sel_team`, `day`, `lang`.
- **Secciones:** Datos, Resumen, Mapas, Jugador, Pases, Pérdidas y recuperaciones, Tiros, Clips. Son las de la tabla 4.3 que se pueden hacer con Veo.
- **Las celdas** llaman a `veo_game.py` y a las funciones de gráficos de `mtpy/lib/utils.py`. No tienen lógica de datos propia más allá de elegir qué dibujar.
- **Imports actuales** (`mtpy.lib.utils`, `mtpy.core.utils.dataviz`), sin `mtpy.lib.football` ni `mtpy.helpers`, que ya no existen.
- **El vídeo** se busca junto al CSV de Veo del partido, como recomendaba el diseño del conector: `files/veo/<torneo>-<temporada>/<EQUIPO>/veo-video-<chunk>.mp4`. Si no está, los clips de vídeo se saltan con un mensaje que dice la ruta esperada. Hoy el del ejemplo sigue en `files/video/`; lo mueve Luis.
- Se versiona sin ejecutar. Lo ejecuta Luis contra la base de datos que elija.

### 6.5 Código

| Fichero | Qué |
|---|---|
| `mtpy/lib/wordpress.py` | Cliente de la API y conversión a marcos de datos |
| `mtpy/jobs/WpGamesPlayers.py` | Job de jugadores del partido |
| `mtpy/models/football.py` | `wp_id` en `Players`; modelo `VeoModels` |
| `mtpy/lib/reference.py`, `mtpy/jobs/Reference.py` | Lectura y plan de `veo-models.csv` |
| `mtpy/lib/veo_game.py` | Carga y preparación del cuaderno |
| `data/reference/veo-models.csv`, `data/reference/players-wp.csv` | Etiquetas; parejas a mano (nace vacío, solo cabecera) |
| `notebooks/VeoEventsGame.ipynb` | El cuaderno |
| `tests/test_football_wordpress.py`, `tests/test_football_veo_game.py`, ampliación de `tests/test_football_reference.py` | Tests |

### 6.6 Puesta en marcha

No forma parte de la construcción: son ejecuciones contra una base de datos y las decide Luis. En orden:

1. **Comprobar a qué base de datos apunta la aplicación** (regla de `CLAUDE.md`).
2. **Añadir `wp_id` a `players`** con `ALTER TABLE football.players ADD COLUMN wp_id INTEGER`. Conviene además un índice único sobre `wp_id`.
   - No con `modify()` del framework: recrea la tabla (crea una temporal, copia, borra y renombra), y sobre `players`, con secuencia y tablas que la referencian, es un riesgo innecesario.
3. **Crear `football.veo_models`** con `create()` de `VeoModels`, una vez por base de datos.
4. **`reference` sin `apply`**, revisar las etiquetas y repetir con `apply`.
5. **`wp_games_players` del partido sin `apply`**:
   - revisar las parejas propuestas;
   - poner en `data/reference/players-wp.csv` las que falten;
   - repetir hasta que el plan no deje jugadores del Laredo sin pareja que importen;
   - aplicar con `apply`.
6. **Ejecutar el cuaderno.**

### 6.7 Fallos y avisos

**Terminan el job sin escribir, con un mensaje en español:**

- `game` mal formado; el partido no está en `teams_games`; falta la fecha.
- La web no responde, da un error o tarda más del `timeout`.
- No hay un único partido de la web que cuadre.
- Un dorsal repetido en un equipo.
- En las filas del fichero que se usan en ese partido: un `player_id` que no existe, un `wp_id` repetido, o un `player_id` que ya tiene otro `wp_id`.
- Un `wp_id` que ya tiene otro jugador.

**Van al plan, sin detenerlo:** jugadores del Laredo sin pareja, resultado distinto del de `teams_games`, filas de `games_players` que sobran.

**En el cuaderno:**

- sin eventos de Veo, error que dice qué ejecutar;
- sin `games_players`, aviso y se sigue con dorsales;
- dorsales de Veo sin jugador, recuento visible en la sección Datos.

### 6.8 Tests

- **API:** respuestas sintéticas con la forma medida en 4.1 (dos equipos, titulares, suplentes con y sin minutos, goles con texto, tarjetas, propia meta). Sin red: el cliente HTTP se sustituye en los tests.
- **Job** con el adaptador que anota sentencias:
  - plan en seco sin escrituras;
  - orden de escritura;
  - el `UPDATE` de `wp_id` solo toca esa columna;
  - las parejas del fichero (alta incluida), las líneas propuestas con uno, varios o ningún candidato, y que una coincidencia de nombre sin fichero no escribe nada;
  - los rivales nuevos;
  - la segunda pasada sin escrituras;
  - las filas que sobran;
  - el partido ambiguo en la web;
  - `apply` no booleano.
- **`reference`** con `veo-models.csv`: nuevas, cambiadas, repetidas.
- **`veo_game.py`:**
  - el cruce por `team_id` + `num`, también con dorsales sin jugador;
  - cada función de preparación con eventos sintéticos de `tests/veo_samples.py`;
  - la carga, con `get_results` simulado.
- **Partido real, si está en `files/`:** un test que se salta si falta, sobre el CSV de Veo y las dos respuestas de la API del evento 26903, que ya están guardadas (2026-12-01) en `files/wordpress/event-26903.json` (`events/26903`) y `files/wordpress/event-26903-timeline.json` (`event/26903/timeline`), fuera de git. Quien construya no necesita red. Comprueba 16 jugadores del Bezana y 20 del Laredo, 1-3, y que todos los dorsales de Veo con eventos tienen jugador en la web.

## 7. Decisiones

**De Luis (2026-12-01)**

- Empezar por el cuaderno de un partido.
- Los datos del partido salen de `teams_games`, `games_players` y `players`, como en los cuadernos de Catapult.
- `games_players` se rellena con un script desde la API de WordPress del club.
- Columna `wp_id` en `players`.
- Jugadores del Laredo: el plan propone parejas y solo se escriben las confirmadas en `data/reference/players-wp.csv`; no se crea ninguno sin esa confirmación.
- Jugadores rivales: se crean en `players`.
- Un job con plan en seco para `games_players`; `veo_models` desde un fichero con el job `reference`; funciones con tests y gráficos en las celdas.

**Mías, para que las revises al leer**

1. **`split` en `games_players`:** 0 para el local y 1 para el visitante. Las filas antiguas de `besoccer` lo asignaban por orden alfabético de su referencia.
2. **`data/reference/players-wp.csv`** como la forma de confirmar parejas y altas del Laredo, en vez de editar la base de datos: un solo fichero para todas las temporadas.
3. **Partido de la web** buscado por fecha y nombres de los dos equipos, con `event` para forzarlo.
4. **Candidatos propuestos:** jugadores sin `wp_id` cuyo nombre, nombre completo o alias coincide sin mayúsculas ni tildes.
5. **`goals`** sin los goles en propia meta, y **`played`** = minutos > 0.
6. **`games_players` del partido:** se escriben las filas nuevas o cambiadas y se borran las que sobran de ese partido. No se borra y recarga todo.
7. **`wp_id`** con `ALTER TABLE` y no con `modify()`.
8. **Modelos de `veo_models`:** `Actions`, `EventTypes`, `Events` y `Outcomes`.
9. **Porteros:** el cuaderno los separa con la `position` de Veo y no con la demarcación de la web.
10. **Vídeo:** junto al CSV de Veo, como `veo-video-<chunk>.mp4`.
11. **Nombres:** el job `wp_games_players`, el módulo `mtpy/lib/veo_game.py` y el cuaderno `VeoEventsGame.ipynb`.

## 8. Lo que queda a quien lo construya

- El reparto de funciones de `wordpress.py` y `veo_game.py` y sus nombres.
- El texto de los mensajes y de las líneas del plan.
- Las etiquetas del borrador de `veo-models.csv`, que revisa Luis.
- Qué gráficos concretos lleva cada sección del cuaderno, tomando como referencia las celdas de `InstatEventsGame` que la tabla 4.3 marca como posibles.

## 9. Después de este proyecto

- Los cuadernos de estadísticas agregadas (`InstatGamesTeams`, `InstatGamesPlayers`…): necesitan tablas por equipo y por jugador calculadas desde los eventos de Veo y las filas de métricas en `veo_models`. Solo hay datos de los partidos del Laredo: las comparaciones con toda la liga no salen tal cual.
- Cargar el marcador de `teams_games` desde la web, si Luis lo quiere.
- La demarcación de cada jugador por partido, si hace falta: una columna en `games_players` o en `players`.
