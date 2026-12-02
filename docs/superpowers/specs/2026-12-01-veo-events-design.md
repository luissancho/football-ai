# Conector de eventos de Veo — diseño

- **Fecha:** 2026-12-01
- **Estado:** aprobada por Luis el 2026-12-01. Construido el 2026-12-01 (plan `docs/superpowers/plans/2026-12-01-veo-events.md`); no se ha ejecutado nunca contra una base de datos y la puesta en marcha (6.8) está pendiente.
- **Origen:** Proyecto 1 de `docs/ROADMAP.md`.
- **Ejemplo de trabajo:** `files/events/veo-L12-bezana-laredo-2026-11-21.csv` (Bezana–Laredo, jornada 12, competición `es-2627-5-3`) y su vídeo en `files/video/`.

## 1. Qué se quiere y por qué

Veo es el software de la cámara con la que se graban los partidos. Además del vídeo exporta un CSV con los eventos que detecta. Se quiere **probar qué dan de sí esos eventos**: importarlos con un conector parecido al de Instat, que los deje en el vocabulario de eventos que ya se usa aquí, para poder mirarlos con las mismas herramientas.

Hay un segundo uso, más adelante: el Proyecto 2 generará eventos a partir del vídeo, y este partido (vídeo y eventos del mismo encuentro, con marcas de tiempo sobre el vídeo) puede servir de referencia para medirlo.

## 2. Objetivos, límites y lo que sería un fracaso

**Objetivos**

1. Cargar el CSV de un partido de Veo en dos tablas propias: las filas tal como vienen (`football.veo_games_actions`) y los eventos traducidos al formato propio (`football.veo_games_events`, con las mismas columnas que `football.instat_games_events`).
2. Dar de alta, desde ficheros versionados, la competición, los equipos y el partido que el conector necesita, porque los de la temporada 2026-27 no están en la base de datos.
3. Que la traducción se pueda ejecutar y probar sin base de datos: funciones que reciben y devuelven marcos de datos, utilizables también desde un cuaderno sobre el CSV.

**Fuera de alcance**

- Jugadas (`plays`) y secuencias. Veo no trae las secuencias ni el tipo de ataque que usaba Instat.
- Nombres o identificadores de jugador. Solo se guarda el dorsal.
- Tablas comunes a varias fuentes, y cualquier cambio en las tablas o el código de Instat.
- Traer `lib/besoccer` del monorepo, y rellenar `games_players`.
- Descargar de Veo de forma automática. El CSV se exporta a mano y se deja en `files/`.
- Transacciones en la carga (DAT-03, DAT-04). El conector hereda el patrón de borrar y cargar.
- Cuadernos o gráficos nuevos para los eventos de Veo.

**Sería un fracaso, aunque funcione**

- Cargar coordenadas con el sentido del ataque equivocado sin que nada avise.
- Borrar un partido ya cargado y no cargar nada en su lugar.
- Rellenar con suposiciones lo que Veo no dice, de modo que un dato deducido parezca medido.
- Escribir en producción sin que Luis lo haya pedido para esa ejecución.

## 3. Restricciones

- `.env` apunta a producción. Durante la construcción no se ejecuta nada contra la base de datos: todo se comprueba con tests, que no abren conexión. La primera carga real la pide Luis (sección 6.8).
- Instat es código de referencia: no se arregla, no se moderniza y no se importa desde el código nuevo. `mtpy/lib/instat.py` tiene fallos con pandas 2 sin corregir (FUT-07 a FUT-14); por eso se reutilizan su vocabulario y la forma de sus tablas, no su código.
- El comportamiento de fútbol va en `mtpy/lib/`, `mtpy/models/`, `mtpy/pipelines/` y `mtpy/jobs/`. `mtpy/core/` no se toca.
- `insert` reemplaza la tabla y `upsert` mezcla, por diseño. `bulk` se define como en Catapult porque es la convención y hay un test que lo exige en todos los pipelines; en este proyecto ni se ejecuta ni se prueba contra una base de datos.
- Convenciones del repositorio: identificadores en inglés, texto para el usuario en español, docstrings numpydoc en inglés, tests con una frase en español, un test por cada comportamiento, sin paquetes nuevos (pandas, numpy y openpyxl ya están fijados).
- El repositorio es público: no se versiona ningún CSV real de Veo ni fragmentos suyos. Los tests usan datos sintéticos.

## 4. De qué se parte

### 4.1 El modelo propio (heredado de Instat)

Un evento tiene tipo (`event_type`: `shot`, `pass`, `foul`, `duel`, `interception`, `pickup`, `bad_control`, `error`, `move`), subtipo (`event`), éxito (`success`), desenlace (`outcome`), equipo, dorsal (`num`), origen (`cx`, `cy`) y destino (`dnum`, `dx`, `dy`, con `dst` y `dadv` calculados). Dos filas enfrentadas (un duelo) comparten `tuple_id`.

El campo mide 105×68 y **cada equipo tiene sus coordenadas en su propio sentido de ataque**: `cx` crece hacia la portería rival y `cy` hacia la banda izquierda del que ataca. Comprobado en `files/events/es-2223-4-1-27-cdl-pca-events.csv`: los carrileros y extremos derechos (`dwr`, `cwr`) tienen un `cy` medio de 9 a 12, y los izquierdos (`dwl`, `cwl`) de 52 a 57.

El tiempo se guarda como `split` (0 la primera parte, 1 la segunda), `second` (segundos de juego, con la segunda parte empezando en 2.700), `minute` y `tsec` (segundo del vídeo).

### 4.2 Lo que trae el CSV de Veo (medido en el ejemplo)

- 2.220 filas, 25 columnas, BOM al principio, un solo `matchId`, ordenado por `videoTimeMs`. Dos periodos; el saque inicial de cada uno está en los segundos 985 y 4.542 del vídeo.
- **Equipo:** `Own` u `Opponent`. En el vídeo `Own` es el equipo de rojo, el Laredo. Goles en el fichero: 3 de `Own`, 1 de `Opponent`.
- **Coordenadas:** `x` y `z` entre 0 y 1 (de −0,03 a 1,03), **absolutas**: el mismo marco para los dos equipos, que cambian de lado en el descanso. Mirando cuatro fotogramas (segundos 1.084, 1.170, 1.238 y 2.020 del vídeo): `x = 0` es la portería de la izquierda vista desde la cámara y `z = 0` la banda de la cámara.
- **Sentido del ataque:** se deduce de los datos. En la primera parte las 26 filas cercanas a una línea de fondo (saques de puerta, paradas y tiros) dicen que `Own` defiende `x = 0`; en la segunda, las 18 dicen lo contrario. Sin ninguna excepción.
- **Escala:** las distancias de pase de Veo (`attr_distance`) cuadran con un campo de 105×62 (error medio de 2 cm) y no con 105×68 (96 cm). El campo real es más estrecho que el normalizado.
- **Pases:** 956, todos con `outcome` (665 completados). 820 traen receptor: del mismo equipo en los 665 completados y rival en los otros 155. Los 136 restantes no traen receptor y son todos fallidos. En el instante del receptor siempre hay otra fila, casi siempre `possession`.
- **Parejas:** `tackle`/`tackle_target` (31 de 37), `dribble`/`dribble_target` (23 de 25) y `FootballFoul`/`foul_target` (21 de 27) aparecen emparejadas con una fila del rival a menos de 200 ms. De las 175 filas `duel`, 153 tienen otra del rival a menos de 200 ms.
- **Saques:** `FootballThrowIn`, `FootballGoalKick`, `FootballFreeKick`, `FootballCornerKick` y `FootballKickOff` suelen venir en el mismo instante que el `pass` o el `FootballShot` que los ejecuta. 17 vienen solos, sin coordenadas ni dorsal.
- **Tiros:** 17. Tres son gol (`outcome` 1 y `attr_outcome` = `goal`) y cuatro tienen una `save` del rival en los dos segundos siguientes. Hay cuatro `FootballGoal`: tres siguen a su tiro y uno no tiene tiro, jugador ni coordenadas.
- **Lo que no trae:** quién gana un duelo, un regate o una entrada; cómo acaba un tiro que no es gol ni parada; fueras de juego, tarjetas o cambios; si un pase es un centro o un pase clave; el nombre del jugador (solo el dorsal, que falta en 159 filas). Faltan coordenadas en 112 filas (balones fuera, goles y saques sin ejecutor).

### 4.3 Lo que ya hay en el repositorio

- `CatapultSessions` es el único pipeline probado contra una base de datos: identifica el partido por el chunk en `teams_games`, reconstruye el nombre del fichero desde la base de datos y termina como fallido, antes de borrar, si falta el partido o el fichero. Es el patrón de carga a seguir.
- Los datos de referencia se sembraron a mano: competición y equipos desde `files/static/competitions-teams-<torneo>-<temporada>.xlsx` (cuaderno `CompetitionsTeams`) y el calendario desde `lib/besoccer`, que solo está en el monorepo (REP-01).
- Los tests de fútbol usan un adaptador SQL que anota sentencias y una carpeta temporal como `files/` (`tests/test_football_pipelines.py`).

## 5. Alternativas consideradas

**Dónde se guardan los eventos.** Decidido por Luis: tablas propias de Veo.

| Alternativa | A favor | En contra |
|---|---|---|
| **Tablas propias `veo_games_*`** (elegida) | Lo más simple y aislado; sigue la costumbre de `instat_*` y `catapult_*`; no hay riesgo para otros datos. | Cada fuente nueva repetirá su juego de tablas; comparar fuentes pedirá unirlas. |
| Crudo de Veo más una tabla común con columna `source` | Un solo formato; comparar Veo con el detector del Proyecto 2 sería una consulta. | Una tabla compartida no admite `bulk`; se generaliza con una sola fuente viva. |
| Tablas de Instat | Ninguna tabla nueva. | El `game_id` de Instat y el de `teams_games` son numeraciones distintas; un fallo tocaría el histórico de Instat. |

**Cómo se dan de alta los datos de referencia.** Decidido por Luis: ficheros en `data/` y un job.

| Alternativa | A favor | En contra |
|---|---|---|
| **Ficheros versionados en `data/` y un job** (elegida) | Sin red, reproducible, se prueba sin base de datos. | Cada partido se añade a mano al calendario. |
| Traer `lib/besoccer` del monorepo | El calendario y los resultados salen solos. | Depende de la red y del HTML de una web; nunca se ha ejecutado aquí. |
| Que el conector cree la fila del partido | Lo más corto. | Mezcla datos de referencia con la carga de eventos y no resuelve la competición. |

**Cómo se construye la traducción.** Decisión mía (sección 7).

| Alternativa | A favor | En contra |
|---|---|---|
| **Funciones sobre marcos de datos en `mtpy/lib/veo.py`** (elegida) | Cada paso se prueba solo; equivalencias a la vista en un diccionario; sirve en un cuaderno sin base de datos. | No se parece al código de Instat, solo a su resultado. |
| Calcar las clases de Instat (una subclase por tipo, fila a fila) | Es el modelo literal. | Hereda lo que falla con pandas 2 y es difícil de probar por partes. |
| Equivalencias en un fichero o tabla de diccionario con un motor genérico | Editable sin tocar código. | Demasiado para 21 tipos y una fuente; las reglas no son solo equivalencias. |

**Un pipeline o dos.** Decisión mía: dos, uno por tabla. Un pipeline del framework tiene una fuente y un destino, y las tareas de carga de la clase base trabajan sobre ese destino. Con dos pipelines las dos cargas usan las tareas de la base sin sobrescribirlas, y al cambiar una regla de traducción se reconstruyen los eventos sin releer el CSV. A cambio son dos órdenes por partido.

## 6. Diseño

### 6.1 Vista general

```
data/reference/*.xlsx, *.csv ──job reference──▶ competitions, teams, competitions_teams, teams_games
files/veo/…/veo-events-<chunk>.csv ──veo_games_actions──▶ football.veo_games_actions
football.veo_games_actions ──veo_games_events──▶ football.veo_games_events
```

```bash
python job.py reference '{"key": "es-2627"}'                  # enseña lo que cambiaría; no escribe
python job.py reference '{"key": "es-2627", "apply": true}'   # escribe
python pipeline.py veo_games_actions rebulk es-2627-5-3-12-cdl-a-bez
python pipeline.py veo_games_events rebulk es-2627-5-3-12-cdl-a-bez
```

El chunk es el de Catapult: `<torneo>-<temporada>-<nivel>-<grupo>-<jornada>-<equipo>-<h|a>-<rival>`. El equipo del chunk es `Own`.

### 6.2 Parte A — Datos de referencia

**Entradas**, en `data/reference/` (versionadas, accesibles como `app.data`):

- `competitions-teams-<torneo>-<temporada>.xlsx`: el formato que ya se usaba. Una pestaña por `<nivel>-<grupo>` con las columnas `name`, `code` y `bs_ref` (esta última opcional).
- `teams-games-<torneo>-<temporada>-<nivel>-<grupo>-<equipo>.csv`: el calendario de un equipo, una fila por jornada, con `day`, `date`, `loc` (`home` o `away`), `rival` (código del rival), `score_team` y `score_rival` (vacíos si no se ha jugado). Puede tener solo las jornadas que interesan.

**Los dos ficheros reales de `es-2627`.** Quien construya deja un borrador mínimo y Luis lo revisa y completa antes de aplicar nada:

- La hoja, con la pestaña `5-3` y solo los dos equipos del ejemplo: `CD Laredo` / `CDL` y `CD Bezana` / `BEZ`. Son los nombres de `files/teams.csv`, una exportación antigua; no están comprobados contra producción.
- El calendario de `cdl`, con solo la jornada 12: 2026-11-21, `away`, rival `BEZ`, marcador vacío. El marcador lo pone Luis; no se copia de los goles de Veo, para que la comparación de 6.6 sirva de algo.

Una hoja o un calendario parciales son válidos: el job solo añade, así que el resto del grupo y de las jornadas puede llegar después. El diseño no inventa la lista de equipos del grupo.

**Job `Reference`** (`mtpy/jobs/Reference.py`), con los parámetros `key` (`<torneo>-<temporada>`) y `apply` (por defecto falso):

1. Lee la hoja de equipos y los calendarios que haya para esa clave. Si un fichero no cumple el formato (columnas, códigos de tres letras únicos por pestaña, `loc` válido, rival que no está en la pestaña), falla sin escribir.
2. Busca lo que ya existe: la competición por torneo, temporada, nivel y grupo; el equipo por `name` exacto, como hacía el cuaderno; el partido por competición, equipo y jornada.
3. Calcula el plan: competiciones nuevas, equipos nuevos, enlaces competición-equipo nuevos, y partidos nuevos o cambiados. Las filas nuevas de tablas con clave automática reciben `max(id) + 1` en adelante, como en los cuadernos. `result` se deduce del marcador (`won`, `lost`, `tied`), como hacía `besoccer`.
4. **Sin `apply`** imprime el plan y termina. Es la forma de ver, antes de escribir, si un nombre mal escrito crearía un equipo duplicado: para el borrador de `es-2627` el plan no debe anunciar ningún equipo nuevo; si lo hace, el nombre de la hoja no coincide con el de la base de datos y se corrige la hoja.
5. **Con `apply`** escribe en este orden: `competitions`, `teams`, `competitions_teams`, `teams_games`; después ajusta las secuencias de las tres tablas con clave automática (`reset_autokey`).

`competitions`, `teams` y `teams_games` se escriben con `upsert`. En `competitions_teams` todas las columnas son clave y solo hay enlaces que añadir, así que el job inserta los que faltan con una sentencia propia (`INSERT … ON CONFLICT DO NOTHING`), siempre por el mismo camino. El motivo: el `upsert` sin stage de `mtpy/core` genera para una tabla así `ON CONFLICT (…) DO UPDATE SET` sin nada detrás, que PostgreSQL no acepta (`build_upsert_query`, `mtpy/core/data.py:1022`). Ese defecto se anota en `docs/AUDIT.md` como hallazgo nuevo y abierto; no se corrige aquí.

No modifica equipos que ya existen: si el código o el `bs_ref` de la hoja difieren de los de la base de datos, lo avisa en el plan y los deja como están. No borra nada. Es repetible: una segunda ejecución con los mismos ficheros no cambia nada, y una ejecución que falló a medias se completa repitiéndola.

Es un job y no un pipeline a propósito: todos los pipelines tienen `bulk`, que reemplaza la tabla entera, y eso no puede existir sobre `teams` o `teams_games`.

### 6.3 Parte B — Acciones (`VeoGamesActions`)

**Fichero.** `files/veo/<torneo>-<temporada>/<EQUIPO>/veo-events-<chunk>.csv`, con la carpeta del equipo en mayúsculas y la jornada a dos cifras. El ejemplo pasa a ser `files/veo/es-2627/CDL/veo-events-es-2627-5-3-12-cdl-a-bez.csv`; lo mueve y renombra Luis (`files/` no está en git). El vídeo no lo lee el conector; se recomienda dejarlo al lado como `veo-video-<chunk>.mp4`.

**Identificación.** Igual que Catapult: competición por la clave, equipo por su código en la competición, partido en `teams_games` por competición, equipo y jornada. `Own` es ese equipo y `Opponent` su `team_rival_id`. `game_id` es el `id` de esa fila de `teams_games`. El nombre del fichero se reconstruye desde el partido de la base de datos, no se copia del chunk.

**Lectura.** Por nombre de columna, no por posición, con `utf-8-sig`. Las columnas nuevas que Veo añada se ignoran y se nombran en el resumen.

**Tiempo.** `split` = `periodId` − 1. `second` = segundos enteros de `periodTimeMs` + 2.700 × `split`. `minute` = `second` // 60. `tsec` = `videoTimeMs` / 1.000. `tsec_start` = `tsec`; `tsec_end` = el instante del receptor en los pases y `tsec` en lo demás.

**Coordenadas.**

1. Por periodo se decide qué portería defiende `Own` con las filas cercanas a una línea de fondo: los saques de puerta y las paradas están junto a la portería propia y los tiros junto a la rival. Cada fila vota; gana el signo de la suma.
2. Para el equipo que ataca hacia `x = 1` en ese periodo: `cx` = 105 · `x`, `cy` = 68 · `z`. Para el otro: `cx` = 105 · (1 − `x`), `cy` = 68 · (1 − `z`).
3. No se recorta: los valores fuera del campo (saques de banda, balones que salen) se conservan.
4. Se guardan también `x` y `z` tal como vienen, y la distancia y el ángulo de Veo (`distance`, `degree`), que están medidos sobre el campo real.

Se normaliza a 105×68, como Instat, aunque el campo de Veo sea más estrecho: es lo que esperan los gráficos y lo que permite comparar partidos. La conversión del punto 2 da por hecho que el marco de Veo es siempre el del ejemplo (`z` crece alejándose de la cámara cuando `x` crece hacia la derecha). Está comprobado en un partido; conviene mirar un saque de banda en el primer partido de cada campo nuevo.

**Portero.** `position` = `gk` para el dorsal de cada equipo con más filas `save` y `FootballGoalKick`; `fp` para el resto.

**Tabla `football.veo_games_actions`**, una fila por fila del CSV. Clave: `competition_id`, `day`, `game_id`, `event_id`, `action_id`.

| Sección | Columnas |
|---|---|
| Claves | `competition_id`, `day`, `game_id`, `event_id`, `action_id` |
| Información | `veo_id` (el `id` de Veo), `team`, `player` (vacío) |
| Acción | `split`, `minute`, `second`, `action`, `outcome`, `team_id`, `position`, `num`, `x`, `z`, `cx`, `cy` |
| Destino | `dnum`, `dx`, `dy`, `dtsec`, `distance`, `degree`, `shot_outcome`, `assist` |
| Vídeo | `tsec`, `tsec_start`, `tsec_end` |

- `action_id` numera las filas ordenadas por `videoTimeMs` y, a igualdad, por su orden en el fichero. El mismo fichero da siempre los mismos números.
- `event_id` agrupa las filas del mismo momento: empieza un grupo nuevo cuando una fila queda a más de 200 ms de la primera del grupo.
- `action` es el `eventType` de Veo en minúsculas con guiones bajos y sin el prefijo `Football`: `pass`, `possession`, `throw_in`, `out_of_play`, `tackle_target`…
- `outcome` es el 0 o 1 de Veo. `dnum`, `dx`, `dy` y `dtsec` son el dorsal, la posición (en el marco del equipo de la fila) y el segundo de vídeo del receptor. `shot_outcome` es `attr_outcome` y `assist` es `attr_FootballAssist`.
- Los tipos de columna son los de la columna del mismo nombre en `instat_games_actions`.

**Acciones del pipeline**, como Catapult: `bulk` (`insert`), `rebulk` (`remove` y `upsert`) y `remove`. `remove` borra solo las filas del partido.

### 6.4 Parte C — Eventos (`VeoGamesEvents`)

Lee de `veo_games_actions` las filas del partido, las traduce y las carga en `veo_games_events`.

**Principio.** Se traduce lo que Veo etiqueta. No se deduce por geometría lo que Veo no dice (un centro, un pase al área, un despeje). La única deducción que se admite es la que el modelo necesita y el propio código de Instat hacía: decidir quién gana una disputa mirando quién tiene el balón después. Cuando no se puede saber, el campo queda vacío.

**Equivalencias.** «Junto a» significa una fila del mismo equipo en el mismo `event_id`.

| Filas de Veo | `event_type` / `event` | Notas |
|---|---|---|
| `pass` | `pass` / `pass` | `success` = `outcome` de Veo. Destino: el receptor. |
| `pass` junto a `throw_in`, `goal_kick`, `free_kick`, `corner_kick` | `pass` / `throwin`, `goal_kick`, `free_kick_pass`, `corner_pass` | Un saque que viene solo califica el siguiente `pass` de su equipo si llega en 3 s; si no, no produce nada. |
| `pass` junto a `kick_off` | `pass` / `pass` | El modelo no tiene palabra para el saque de centro; la marca queda en las acciones. |
| `pass` junto a `interception` del mismo dorsal | `interception` / `interception_pass` | Un solo evento, con el `success` y el destino del pase. |
| `interception` | `interception` / `interception` | |
| `duel` y `duel` del rival | `duel` / `duel` | Dos filas con el mismo `tuple_id`. |
| `dribble` y `dribble_target` | `duel` / `dribble`, y `tackle` para el rival | Tupla. |
| `tackle` y `tackle_target` | `duel` / `tackle`, y `dribble` para el rival | Tupla. |
| `foul` (y `foul_target`) | `foul` / `foul` | `success` 0, `outcome` `foul`, `dnum` = dorsal del que la recibe. Es `penalty` solo la última falta de ese equipo antes de un `penalty_kick` del otro, sin otro saque entre medias. |
| `shot` | `shot` / `shot` | `free_kick_shot` junto a `free_kick` (o tras uno suelto en 3 s); `penalty_shot` junto a `penalty_kick`. Destino: el centro de la portería (105, 34). |
| `goal` sin `shot` de su equipo en los 3 s anteriores | `shot` / `shot` | `success` 1, `outcome` `goal`, sin coordenadas; con el dorsal si viene. Así ningún gol se pierde. |
| `loose` | `pickup` / `pickup` | El jugador se hace con un balón suelto. |
| `possession` que no es la recepción de un pase completado | `pickup` / `pickup` | |
| `save` sin `shot` del rival en los 2 s anteriores | `pickup` / `pickup` | El portero se hace con el balón. |

**Una sola lectura por jugador y momento.** Veo describe a veces lo mismo con varias filas en el mismo `event_id`. En el ejemplo pasa en 10 de los 166 momentos con disputa y en todas las paradas menos una.

- **Disputas.** Una disputa es entre dos jugadores, uno de cada equipo. Todas las filas `duel`, `dribble`, `dribble_target`, `tackle` y `tackle_target` de un `event_id` que nombran a esos dos jugadores son una sola disputa y dan una sola tupla. Su subtipo sale de la fila más específica: si hay un `tackle`, el que entra lleva `tackle` y el otro `dribble`; si no, si hay un `dribble`, el que regatea lleva `dribble` y el otro `tackle`; si solo hay filas `duel`, los dos llevan `duel`.
- **Balón ganado.** Un jugador da como mucho un evento entre `interception` y `pickup` en un `event_id`, y manda `interception`. Las filas `possession`, `loose` y `save` del mismo dorsal que acompañan a esa fila no producen otro evento, y varias de ellas juntas producen un solo `pickup`.

**No producen evento:** la `possession` que recibe un pase completado (es el destino del pase), las filas `*_target` emparejadas (son la otra mitad de una tupla o el `dnum` de una falta), los saques, `goal`, `out_of_play` y la `save` que sigue a un tiro. Todas siguen en la tabla de acciones. Una fila `*_target` cuya disputa no tiene más filas produce el evento de su lado (`tackle` para un `dribble_target`, `dribble` para un `tackle_target`) con `dnum` vacío; una fila `duel` sin pareja, un evento solo.

**Quién tiene el balón después.** Es el equipo de la primera fila posterior del mismo periodo que sea `pass`, `possession`, `interception`, `dribble`, `shot`, `loose` o `save`, si llega en 5 s y antes de un `out_of_play`, un `foul`, un `goal` o un saque. Si no hay tal fila, no se sabe.

**Éxito y desenlace.**

| Evento | `success` | `outcome` |
|---|---|---|
| Pase completado | 1 | `goal` si es la asistencia de un gol (último pase completado de ese equipo antes del gol, del dorsal que dice `assist`); `shot` si la siguiente acción del receptor es un tiro; `foul` si el receptor recibe una falta en la recepción; si no, `completed`. |
| Pase fallido | 0 | `out` si lo siguiente es `out_of_play`; `interception` si lo recibe un rival con `interception`; `loss` si lo recibe un rival sin ella; si no, vacío. |
| `interception`, `pickup` | 1 si su equipo tiene el balón después; 0 si lo tiene el rival; vacío si no se sabe | `recovery` / `loss` en la intercepción; `posession` / `loss` en el `pickup`; `out` si lo siguiente es `out_of_play`. |
| `duel`, `dribble`, `tackle` | Igual; en una tupla, el rival recibe lo contrario | En `tackle`: `recovery` para quien gana y `loss` para su pareja. `out` si lo siguiente es `out_of_play`. Si no, vacío. |
| Tiro | 1 si es gol; 1 si hay `save` del rival en 2 s; 0 si sale y el siguiente saque es un `goal_kick` del rival; si no, vacío | `goal`, `saved` (`dnum` = el portero), `wide`, vacío. |

`posession` se escribe con una sola «s», como en el vocabulario y los datos de Instat.

**Destino.** En los pases, el receptor: `dnum`, y `dx`, `dy` en el marco del pasador. En un pase sin receptor, `dx`, `dy` son los de la siguiente fila con coordenadas del mismo periodo (el punto donde se saca o se disputa el balón) y `dnum` queda vacío. En el resto de eventos el destino es el origen (`dst` y `dadv` valen 0), salvo en los tiros. En las tuplas y las faltas, `dnum` es el dorsal del rival. `dst` es la distancia entre origen y destino sobre 105×68 con un decimal y `dadv` = `dx` − `cx`, como en Instat.

**Tuplas.** La fila principal es la del que gana o, si no se sabe, la primera; su `tuple_id` es su propio `action_id`. La otra lleva el `tuple_id` de la principal. Cada fila usa sus propias coordenadas, en el marco de su equipo. Como en Instat, la «línea de tiempo» son los eventos con `action_id` = `tuple_id`.

**Tabla `football.veo_games_events`.** Las mismas columnas, tipos y clave que `football.instat_games_events`: `competition_id`, `day`, `game_id`, `event_id`, `sub_id`; `action_id`, `tuple_id`, `team`, `player`; `split`, `minute`, `second`, `action`, `event_type`, `event`, `success`, `outcome`, `team_id`, `position`, `num`, `cx`, `cy`, `dnum`, `dx`, `dy`, `dst`, `dadv`; `tsec`, `tsec_start`, `tsec_end`.

- `action` es el `action` de la fila de Veo que origina el evento. `player` queda vacío.
- `sub_id` numera los eventos de un mismo `event_id` en el orden de Instat: `pickup`, `duel`, `pass`, `shot`, `interception`, `foul`; dentro de una tupla, primero la fila principal.

**Lo que el modelo tiene y Veo no da** (queda sin usar): los subtipos `cross`, `pass_area`, `pass_key`, `free_kick_cross`, `corner_cross`, `duel_up`, `clearance`, `own_goal` y `offside`; los desenlaces de tiro `post` y `blocked`; y los tipos `bad_control`, `error` y `move`.

**Acciones del pipeline:** `bulk`, `rebulk` y `remove`, igual que el de acciones. Si se recargan las acciones de un partido, sus eventos hay que reconstruirlos después.

### 6.5 Código

| Fichero | Qué |
|---|---|
| `mtpy/lib/veo.py` (nuevo) | Constantes (campo, equivalencias de nombres, tolerancias) y las funciones de traducción: sentido del ataque por periodo, construcción de acciones y construcción de eventos. Sin acceso a base de datos ni a `App`. |
| `mtpy/models/sources/football.py` | `VeoGamesActions`: las 25 columnas del CSV. |
| `mtpy/models/football.py` | `VeoGamesActions` y `VeoGamesEvents`, con `meta_sections` como los de Instat. |
| `mtpy/pipelines/VeoGamesActions.py`, `VeoGamesEvents.py` (nuevos) | Los dos pipelines. |
| `mtpy/jobs/Reference.py` (nuevo) | El job de datos de referencia. |
| `data/reference/` (nuevo) | Los dos ficheros de `es-2627`. |
| `tests/test_football_veo.py`, `tests/test_football_reference.py` (nuevos), `tests/test_football_pipelines.py` | Tests. |
| `CLAUDE.md`, `docs/ROADMAP.md`, `docs/AUDIT.md` | Estado, órdenes nuevas, la parte de REP-01 que esto resuelve y el hallazgo nuevo del `upsert` (6.2). |

No se tocan `mtpy/core/`, `mtpy/lib/instat.py` ni los pipelines existentes.

### 6.6 Fallos y avisos

Todo lo que sigue termina la ejecución como fallida **antes de borrar nada**, con un mensaje en español que dice qué falta:

- El partido no está en `teams_games`, o la competición o el equipo no existen.
- No existe el fichero con el nombre que corresponde al partido.
- Al CSV le falta una columna de las 25, trae más de un `matchId`, un equipo que no es `Own` ni `Opponent`, un periodo que no es 1 o 2, o ninguna fila.
- No se puede decidir el sentido del ataque de un periodo (no hay filas junto a las líneas de fondo, o empatan), o los dos periodos salen con el mismo sentido.
- (Eventos) El partido no tiene acciones cargadas, o la traducción no produce ningún evento.

Van al resumen de la ejecución, sin detenerla:

- Tipos de evento de Veo que no están entre los 21 conocidos: se cargan como acciones y no producen eventos.
- Columnas nuevas del CSV, y valores de `attr_outcome` distintos de `goal`.
- Goles contados en el fichero frente al marcador de `teams_games`, cuando no coinciden.
- Cuántos eventos quedan con `success` vacío, por tipo.

### 6.7 Tests y comprobación con el ejemplo

Sin base de datos ni red, con CSV sintéticos escritos en el propio test:

- **Traducción:** un test por regla de las tablas de 6.4; el sentido del ataque y la conversión de coordenadas en los dos periodos y para los dos equipos; los casos que deben fallar.
- **Pipelines:** listado de chunks, lectura por el nombre reconstruido, que un partido o un fichero ausentes no emiten ningún `DELETE`, y que `remove` borra solo el partido.
- **Job:** el plan sin `apply` no emite ninguna escritura; con `apply` las emite en orden; una segunda pasada no cambia nada; un equipo existente no se modifica.

Además, un test que se salta si el fichero no está en `files/` y comprueba el partido real:

- 2.220 acciones; `Own` ataca hacia `x = 1` en la primera parte y hacia `x = 0` en la segunda.
- El primer pase (`Own`, dorsal 8) sale de (56,0; 36,3) hacia el dorsal 15 en (32,3; 34,5).
- El penalti de la segunda parte queda en `cx` ≈ 94,7, junto al punto de penalti (94).
- 18 eventos de tiro: cuatro `goal` (tres de `Own`, uno de `Opponent`; uno de los de `Own` es el gol sin tiro), cuatro `saved`, ocho `wide` y dos sin desenlace. Una parada manda sobre un saque de puerta posterior.
- 27 faltas, una de ellas `penalty`: la del dorsal 4 del rival en el segundo 6.497 del vídeo. La del dorsal 6, cinco segundos antes y con el juego seguido, queda como `foul`.

Estas cifras salen de aplicar las reglas de 6.3 y 6.4 al ejemplo. Si al construir no cuadran, no se retoca la regla hasta que cuadre: se averigua cuál de las dos está mal, se corrige esa y se deja escrito el motivo.

### 6.8 Puesta en marcha

No forma parte de la construcción: son ejecuciones contra una base de datos y las decide Luis. En orden:

1. Comprobar a qué base de datos apunta la aplicación (regla de `CLAUDE.md`).
2. Crear las dos tablas, una vez por base de datos: `create()` de `VeoGamesActions` y `VeoGamesEvents`, desde `notebooks/build/Models.ipynb`. `rebulk` no crea tablas.
3. `reference` sin `apply`, revisar el plan y repetir con `apply`.
4. Mover el CSV a su sitio y ejecutar `rebulk` de acciones y después de eventos.

En la primera carga las tablas de Veo están vacías, así que el borrado previo no puede perder nada. En una recarga, `rebulk` borra y carga sin transacción, pero todo sale del CSV y la carga da siempre el mismo resultado: una recarga que falle a medias se arregla repitiéndola.

## 7. Decisiones

**De Luis (2026-12-01)**

- Tablas propias de Veo, calcadas de las de Instat.
- Solo eventos, sin jugadas.
- Jugadores solo por dorsal.
- El alta de competición, equipos y partido entra en el proyecto, con ficheros en `data/` y un job.
- El partido de ejemplo es de `es-2627-5-3`, y `Own` es el Laredo.

**Mías, para que las revises al leer**

1. Dos pipelines, uno por tabla, en lugar de uno.
2. La traducción como funciones en `mtpy/lib/veo.py`, sin reutilizar código de `lib/instat.py`.
3. `success` vacío cuando Veo no lo dice y no se puede deducir. En los datos de Instat siempre es 0 o 1.
4. No deducir por geometría lo que Veo no etiqueta (centros, pases al área, despejes).
5. Normalizar a 105×68 aunque las distancias de Veo correspondan a un campo de 62 de ancho, y guardar aparte las de Veo.
6. `split` 0 y 1, como en los eventos de Instat (Catapult usa 1 y 2).
7. El saque de centro se traduce como un pase normal.
8. El job enseña el plan por defecto y solo escribe con `apply`; no modifica equipos existentes.
9. Ubicación y nombre de los ficheros: `files/veo/<torneo>-<temporada>/<EQUIPO>/veo-events-<chunk>.csv` y `data/reference/`. La hoja de equipos sigue en `.xlsx`; pasarla a CSV sería un cambio menor.
10. Un tiro que sale y da saque de puerta al rival es `wide`.
11. Varias filas de Veo sobre la misma disputa o el mismo balón ganado dan un solo evento, no uno por fila.
12. Los ficheros reales de `es-2627` nacen como borrador mínimo (dos equipos, una jornada, marcador vacío) y los completas tú.
13. El defecto del `upsert` de `mtpy/core` con tablas en las que todo es clave se anota en la auditoría y se rodea desde el job, sin tocar `mtpy/core`.

## 8. Lo que queda a quien lo construya

- Los valores exactos de las tolerancias (200 ms para agrupar, 3 s para saques y goles, 2 s para paradas, 5 s para «quién tiene el balón después»). Son los que cuadran con el ejemplo; se pueden ajustar si los tests sobre el partido real lo piden, dejando el motivo escrito.
- El reparto de `mtpy/lib/veo.py` en funciones y sus nombres.
- El texto de los mensajes y de las líneas de resumen.
- Si las consultas de competición, equipo y partido se comparten entre los dos pipelines con una función común. `CatapultSessions` no se modifica.
- La secuencia exacta de llamadas del `upsert` del job. La referencia es `upsert_task` de `mtpy/core/worker.py`, que es lo probado contra PostgreSQL.

## 9. Después de este proyecto

Apuntado para no perderlo, sin compromiso: jugadas a partir de los eventos de Veo; nombres de jugador desde un fichero de dorsales o desde `games_players`; un cuaderno de análisis de un partido de Veo; y, con el Proyecto 2, decidir si los eventos del detector van a una tabla común.
