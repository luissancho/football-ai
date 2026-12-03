# Hoja de ruta de `football-ai`

Anotado el 2026-12-01. Son los planes de Luis a corto y medio plazo, tal como los describió ese día. **No son diseños ni están en marcha**: cada proyecto se planificará e implementará en su propia conversación, poco a poco, y empezará por un diseño en `docs/superpowers/specs/AAAA-MM-DD-<tema>-design.md` que Luis aprueba antes de construir. El proyecto 1 ya pasó por ahí: tiene diseño y está construido, y también el cuaderno de un partido de Veo que lo sigue (su apartado «Estado»). El proyecto 3, anotado después, también tiene diseño y está construido, pendiente de ponerlo en marcha (su apartado «Estado»).

En cada proyecto, «Lo que se quiere» es la descripción de Luis. «De qué se parte» es lo que había en el repositorio y en disco el 2026-12-01, comprobado ese día. «Para el diseño» son preguntas que quedaron a la vista al anotarlo; no son decisiones.

Las rutas de datos son relativas a `files/`, que no está en git. En el monorepo de origen llevaban el prefijo `football/` (`files/football/events/…`); aquí no (`files/events/…`).

## Proyecto 1 — Eventos de Veo

### Lo que se quiere

Probar los eventos de Veo, el software de la cámara de grabación: importar sus CSV de eventos de un partido con un conector similar al de Instat, que traduzca sus eventos y datos al sistema que se usa aquí.

### De qué se parte

- **Ejemplo de eventos:** `files/events/veo-L12-bezana-laredo-2026-11-21.csv`. Son 2.220 filas y 25 columnas, con BOM al principio del fichero:
  `id`, `matchId`, `team`, `eventType`, `outcome`, `periodId`, `periodTimeMs`, `periodClock`, `videoTimeMs`, `videoClock`, `x`, `z`, `playerJersey`, `createdAt`, `modifiedAt`, `attr_degree`, `attr_distance`, `attr_receiver_id`, `attr_receiver_pts`, `attr_receiver_timestamp_ms`, `attr_receiver_x`, `attr_receiver_z`, `attr_receiver_jersey`, `attr_outcome`, `attr_FootballAssist`.
- **Vídeo del mismo partido:** `files/video/veo-L12-bezana-laredo-2026-11-21.mp4`. 1920×1080, 29,97 fotogramas por segundo, 131 minutos, 4,6 GB.
- **Qué trae el CSV:**
  - 21 tipos de evento: `pass` (956), `possession` (617), `duel` (175), `FootballOutOfPlay` (86), `FootballThrowIn` (62), `interception` (52), `tackle` (37), `tackle_target` (37), `dribble_target` (31), `FootballFoul` (27), `dribble` (25), `FootballGoalKick` (21), `foul_target` (21), `FootballFreeKick` (20), `FootballShot` (17), `loose` (13), `save` (7), `FootballKickOff` (6), `FootballCornerKick` (5), `FootballGoal` (4), `FootballPenaltyKick` (1).
  - El equipo es `Own` u `Opponent` (1.299 y 921 filas), no un nombre.
  - El jugador es su dorsal (`playerJersey`), no un identificador; falta en 159 filas.
  - Las coordenadas `x` y `z` van normalizadas entre 0 y 1 (en la muestra, de −0,03 a 1,03) y faltan en 112 filas.
  - Hay dos relojes: el del periodo (`periodId` 1 y 2, `periodTimeMs`) y el del vídeo (`videoTimeMs`).
  - `outcome` (0 o 1) viene en 959 filas. Los atributos de receptor, distancia y ángulo (`attr_*`) vienen en 820.
- **El modelo a imitar es el de Instat**, que queda como código de referencia (no hay cuenta, no se arregla):
  - `mtpy/lib/instat.py`: agrupa acciones en eventos, los tipifica (tiro, pase, duelo…) y los encadena en jugadas sobre un campo de 105×68.
  - `mtpy/pipelines/InstatGamesEvents.py` y las tablas `football.instat_games_actions`, `_events`, `_plays` y `_sequences`.
  - `files/events/es-2223-…-{actions,events,plays,timeline}.csv`: la salida de ese modelo para dos partidos, que sirve de ejemplo del formato de destino.
  - Antes de reutilizar el modelo de eventos hay que revisar FUT-07 a FUT-14 en `docs/AUDIT.md`: fallos con pandas 2 que no se corrigieron.
- **Carga:** el patrón de `CatapultSessions` (`rebulk` = borrar el chunk y cargar), probado contra la base de datos local el 2026-12-01.

### Para el diseño

- Cómo se traduce cada tipo de evento de Veo a los del sistema propio, y qué se hace con los que no tienen equivalente (`possession`, los `*_target`).
- Cómo se identifican el partido y los equipos (`Own` / `Opponent`) frente a `teams_games`, y los jugadores a partir del dorsal.
- Orientación y escala de las coordenadas (`x`, `z` de 0 a 1 frente a 105×68; sentido del ataque en cada periodo).
- Si los eventos de Veo van a las tablas de Instat, a unas propias o a unas comunes para todas las fuentes.

### Estado

- **Diseño:** `docs/superpowers/specs/2026-12-01-veo-events-design.md`, aprobado por Luis el 2026-12-01. Las preguntas del apartado anterior se responden en sus secciones 6 y 7.
- **Plan:** `docs/superpowers/plans/2026-12-01-veo-events.md`, en once tareas, todas hechas.
- **Construido y probado sin base de datos:** la traducción (`mtpy/lib/veo.py`), los pipelines `VeoGamesActions` y `VeoGamesEvents`, sus tablas `football.veo_games_actions` y `football.veo_games_events`, y el job `reference` con los datos de `data/reference/` (`mtpy/lib/reference.py`, `mtpy/jobs/Reference.py`). Comprobado además contra el partido de ejemplo con `tests/test_football_veo_sample.py`, que se salta si el CSV no está en `files/`: 2.220 acciones, 18 tiros (4 goles, 3 del Laredo y 1 del Bezana, como el marcador), 27 faltas, una de ellas penalti, y 956 pases que dan un evento cada uno.
- **Las dos tablas de Veo existen:** Luis creó `football.veo_games_actions` y `football.veo_games_events` el 2026-12-01 en las dos bases de datos, la local y la de producción.
- **Puesto en marcha en la base de datos local** el 2026-12-02 (sección 6.8 del diseño), con `.env` apuntando a la local:
  - `reference` con `apply` para `es-2627`: competición 23, sus dos enlaces y el partido 149 de `teams_games`, con el 3-1 puesto después en el calendario;
  - el CSV y el vídeo del Bezana–Laredo, en `files/veo/es-2627/CDL/` como enlaces duros a los originales, que siguen en `files/events/` y `files/video/`;
  - `rebulk` de las acciones y después de los eventos: 2.220 acciones y 1.414 eventos, 3 goles del Laredo y 1 del Bezana.
- **Puesto en marcha en producción** el mismo 2026-12-02, después de la local y con los mismos resultados: Luis creó `football.veo_models` y `players.wp_id`, se añadió el índice único `players_wp_id_key`, y después `reference` con `apply` (competición 23, sus dos enlaces, el partido 149 con el 3-1 y las 55 etiquetas) y el `rebulk` de las acciones y los eventos sobre tablas vacías (2.220 acciones y 1.414 eventos).
- **Sobre `notebooks/build/Models.ipynb`** (guardado con Git LFS): `Model.create()` tiene `replace=True` por defecto (`mtpy/core/data.py`, `def create`): borra la tabla antes de crearla, así que volver a ejecutar la celda de creación cuando ya haya partidos o etiquetas cargados los pierde. Después de crear una tabla, conviene dejar sus listas otra vez comentadas. Se recomienda hacer cada paso primero en la base de datos local y solo después en producción.
- **Cuaderno de un partido de Veo:** diseño `docs/superpowers/specs/2026-12-01-veo-game-notebook-design.md` y plan `docs/superpowers/plans/2026-12-01-veo-game-notebook.md`, en nueve tareas, todas hechas. Construido y probado sin base de datos ni red: el cuaderno `notebooks/VeoEventsGame.ipynb` (versionado sin ejecutar), los jugadores de cada partido desde la web del club con el job `wp_games_players` (`players-wp.csv` es la única vía por la que un jugador del Laredo recibe su `wp_id` o se da de alta), y las etiquetas de Veo en `veo_models` desde `data/reference/veo-models.csv` con el job `reference`. Comprobado contra la ficha de la web del mismo partido de ejemplo con `tests/test_football_veo_game_sample.py`: 16 jugadores del Bezana y 20 del Laredo, 1-3, y todos los dorsales de Veo tienen jugador en la web. El 2026-12-02 se pusieron en marcha en la base de datos local, con la web en vivo (siguiente punto).
- **Puesto en marcha en la base de datos local** el 2026-12-02: `wp_id` añadido a `players` con `ALTER TABLE` y el índice único `players_wp_id_key`; `veo_models` creada y cargada (55 etiquetas); `wp_games_players` del Bezana–Laredo con 7 parejas de `players-wp.csv` (una de ellas, un exjugador del Laredo que ahora juega en el Bezana), 29 jugadores nuevos (15 rivales y 14 altas del Laredo desde el fichero) y las 36 filas del partido en `games_players`; y el cuaderno ejecutado entero sobre una copia, sin avisos y con todos los dorsales de Veo con jugador.
- **Puesto en marcha en producción** el mismo día, con el mismo plan y los mismos resultados que en la local: `wp_games_players` con las 7 parejas y las 29 altas (`players` pasa de 88 a 117 jugadores, 36 con `wp_id`) y las 36 filas del partido en `games_players`; y el cuaderno ejecutado entero sobre una copia contra producción, sin errores, con el 3-1, las plantillas con nombre y el clip de vídeo. Para otro partido, los pasos son los de la sección 6.6 del diseño: `wp_games_players` sin `apply`, las parejas que falten en `data/reference/players-wp.csv` y después con `apply`.

## Proyecto 2 — Generación automática de eventos y seguimiento de un partido (event-tracking)

### Lo que se quiere

Continuar el desarrollo del modelo que genera eventos y sigue un partido de forma automática a partir del vídeo. Las grabaciones son de una cámara moderna, pero no de televisión: la calidad es menor, y eso condiciona todo. El proyecto completo, por fases:

1. **Posición en el campo (2.1).** Tratamiento de la perspectiva y detección de las líneas del terreno de juego. Luis está probando TVCalib (<https://mm4spa.github.io/tvcalib/>) en `notebooks/build/LearningSVCalib.ipynb`.
2. **Detección de jugadores (2.2).** Saber dónde están los jugadores, técnicos, árbitros y el balón en cada fotograma, de qué equipo es cada jugador y su dorsal.
3. **Seguimiento de jugadores (2.3).** Seguir los movimientos de cada jugador por el campo fotograma a fotograma, incluidos los que salen de plano. Hay grabaciones con vista panorámica que cubren todo el campo.
4. **Detección de eventos (2.4).** Anotar los eventos de un partido (pases, tiros, goles, tarjetas, etc.) de forma automática, en el formato y con los detalles y campos que se necesitan.

### De qué se parte

- **Posición en el campo (2.1):**
  - `notebooks/build/LearningSVCalib.ipynb` prueba TVCalib y NBJWCalib sobre cuatro imágenes. Define en el propio cuaderno una interfaz `Calibrator` (`load`, `detect`, `segment`, `calibrate`, `draw_segments`) con dos implementaciones, `TVCalibrator` y `NBJWCalibrator`; el `calibrate` de `TVCalibrator` está sin escribir.
  - El código de terceros está copiado en `mtpy/lib/TVCalib/` y `mtpy/lib/NBJWCalib/`, sin fichero de licencia; `NBJWCalib` no se puede importar como subpaquete (CV-07). El cuaderno todavía los importa con la ruta del monorepo (`mtpy.lib.football.…`).
  - `mtpy/lib/cv.py` tiene `Detections.perspective_from_tvcalib` y `perspective_transform`, que proyecta la esquina de la caja en lugar del punto de apoyo (CV-04).
  - Pesos en `files/learning/models/`: `tvcalib.pt`, `NBJWCalib/`, `TVCalib/`, `sn-pitch-seg`.
- **Detección (2.2):**
  - `mtpy/lib/cv.py`: una interfaz `Detector` con `YoloDetector`, `RoboflowDetector` y `DetrDetector`, sobre `supervision`. Defectos conocidos: CV-01, CV-03 y CV-05.
  - Cuadernos `notebooks/build/LearningCVDetect.ipynb` y `LearningYoloSG.ipynb`.
  - Pesos en `files/learning/models/`: `yolov8x.pt`, `yolov8x-seg.pt`, `yolo-ff-seg.pt`, `yolo-pp-seg.pt`, `detr-resnet-50`, `sam2`.
  - La clave de Roboflow se lee de `.env` (`FOOTBALL_ROBOFLOW_API_KEY`).
  - De la asignación de equipo y la lectura del dorsal no hay nada hecho.
- **Seguimiento (2.3):**
  - `Detector.process_video(track=True, smooth=True, trace=True)` usa ByteTrack y el suavizado de `supervision`, pero hoy falla al activar el seguimiento porque lee `self.params`, que no existe (CV-02).
  - Hay un recorte con vista panorámica en `files/learning/cdl-vim-pan-1.mp4`, junto a otros recortes de partidos (`cdl-*.mp4`, `bundesliga-1.mp4`).
- **Eventos (2.4):** no hay nada construido. Material de referencia en `notebooks/build/`:
  - `LearningBundesliga.ipynb`: un conjunto de datos de la Bundesliga con eventos etiquetados sobre vídeo (`files/learning/bundesliga/`).
  - `StatsBomb.ipynb`: eventos y fotogramas 360 de datos abiertos.
  - `Wyscout.ipynb`: XML de Sportscode leído con `kloppy` (`files/wyscout/`).
- **Entorno:** los paquetes de visión están en `requirements-cv.txt`. `ultralytics` y `roboflow` no están instalados y sus versiones fijadas no se han probado. Los pesos de los modelos no van a git (`*.pt` y `*.pth` están en `.gitignore`).

### Para el diseño

- El partido de Veo del proyecto 1 tiene vídeo y eventos del mismo encuentro, con marcas de tiempo sobre el vídeo: puede servir de referencia para medir la detección de eventos (2.4).
- Qué se hace con el código de terceros sin licencia (CV-07), puesto que el repositorio es público.
- Dónde viven los pesos y cómo se obtienen, para que un entorno nuevo pueda reproducir las pruebas.

## Proyecto 3 — Jugadas a partir de los eventos de Veo

Anotado el 2026-12-02 como una nota. Ese mismo día se diseñó y se construyó en su propia conversación (apartado «Estado», al final).

### Lo que se quiere

Deducir las jugadas (posesiones) de un partido a partir de sus eventos de Veo, como las que Instat entregaba ya hechas. El cuaderno `notebooks/VeoEventsGame.ipynb` deja fuera, por no haberlas, lo que más se echa en falta de `notebooks/InstatEventsGame.ipynb`:

- la sección de posesión;
- los ataques que acaban en tiro;
- el contexto de cada pérdida y de cada recuperación (la jugada anterior y la siguiente);
- los clips por jugada.

Con las jugadas se abre además el «momentum» de `notebooks/InstatEventsGameMom.ipynb`.

### De qué se parte

- **Cómo eran las jugadas de Instat** (`mtpy/lib/instat.py`, `build_plays`, alrededor de la línea 1358; tabla `football.instat_games_plays`, modelo `InstatGamesPlays`):
  - Instat daba, además de las acciones, sus **secuencias** de posesión con un tipo de ataque. Las jugadas se construían cruzando los eventos con esas secuencias.
  - Una jugada empieza en la primera acción de posesión de un equipo: un tiro, o un pase, una intercepción, un `pickup` o un regate con éxito. Empieza cuando cambia la secuencia o el equipo.
  - Cada jugada guarda:
    - claves y `play_id`;
    - `seq_id`, `team` y `event_id`, que es el evento que la decide;
    - `split`, `minute`, `event_start`/`event_end` y `second_start`/`second_end`;
    - `team_id`, `play_type`, y `event_type`, `event` y `outcome` del evento final;
    - `tsec`, `tsec_start` y `tsec_end`.
  - `play_type` es el tipo de ataque de Instat: `positional`, `counter`, `free_kick`, `corner`, `throwin`, `penalty`, o vacío.
  - La «línea de tiempo» (`timeline`) son los eventos, sin los duelos perdidos, con los datos de su jugada (`play_id`, `play_team`, `play_play_type`…). Los cuadernos dibujan sobre ella.
  - Instat es código de referencia: no se arregla ni se reutiliza (FUT-07 a FUT-14 de `docs/AUDIT.md` lo rompen con pandas 2). Sirve de modelo del resultado, no del código.
- **Ejemplos del resultado de Instat** en `files/events/` (fuera de git): `es-2223-4-1-27-cdl-pca-plays.csv` y `-timeline.csv`, de un partido del Laredo, y el de `es-2223-2-1-27-rac-leg-…`.
  - El del Laredo tiene 220 jugadas de los dos equipos.
  - Por tipo de ataque: 166 `positional`, 17 `counter`, 10 `corner`, 6 `free_kick` y 21 sin tipo.
  - Por evento final: 103 pase, 32 falta, 20 tiro, 19 duelo, 19 `move` y el resto otros.
  - Duración: mediana de 9 s; cuartiles, 4 s y 19 s; máximo, 110 s.
- **Lo que trae Veo** (diseño del conector, `docs/superpowers/specs/2026-12-01-veo-events-design.md`):
  - **No trae secuencias ni tipo de ataque.** Las jugadas se tienen que deducir.
  - **Las acciones** (`football.veo_games_actions`) incluyen las paradas del juego: `out_of_play`, `goal`, y los saques `throw_in`, `goal_kick`, `free_kick`, `corner_kick`, `kick_off` y `penalty_kick`. En el ejemplo hay 86 balones fuera y 62 saques de banda.
  - **Los eventos** (`football.veo_games_events`) traen equipo, `success` (que a veces está vacío), `outcome` (`loss`, `recovery`, `interception`, `out`…), tiempos `tsec` sobre el vídeo y coordenadas en el marco del equipo.
  - `mtpy/lib/veo.py` ya tiene una regla de «quién tiene el balón después», en `_ball_after` (línea 394). Busca la primera acción de balón del mismo periodo en 5 s, cortando en una parada del juego. Sirve de punto de partida.
- **Dónde se usarían:** `mtpy/lib/veo_game.py` y el cuaderno, que se rellenarían con las secciones que faltan.
- **Partido de prueba:** el Bezana–Laredo, ya cargado en las dos bases de datos (`es-2627-5-3-12-cdl-a-bez`, 1.414 eventos). Tiene su vídeo en `files/veo/es-2627/CDL/` para comprobar a ojo dónde empieza y acaba una jugada.

### Para el diseño

- **Qué es una jugada aquí.** ¿Una posesión de un equipo de principio a fin (hasta que el rival tiene el balón o se para el juego)? ¿O, como en Instat, también se corta cuando cambia la «secuencia»?
- **Cuándo cambia la posesión.** ¿Qué eventos la dan y cuáles la quitan? ¿Qué se hace con los duelos, que Veo no siempre resuelve, y con los eventos con `success` vacío? ¿Cuánto tiempo sin eventos corta una jugada?
- **Tipo de ataque.** Los de balón parado salen del saque que inicia la jugada. ¿Se quiere distinguir contraataque de ataque posicional? Sería una deducción (velocidad, avance, número de pases) y el principio del conector es no hacer pasar lo deducido por medido.
- **Dónde se guarda.**
  - ¿Una tabla `football.veo_games_plays` calcada de `instat_games_plays`, con su pipeline?
  - ¿O columnas de jugada en `football.veo_games_events`?
  - ¿O solo un cálculo en `mtpy/lib/veo_game.py` para el cuaderno, sin tabla?
- **Cómo se comprueba.** Con el vídeo del partido de ejemplo: una muestra de jugadas revisadas a ojo, y las cifras del partido de Instat del Laredo como orden de magnitud. No como objetivo: los dos sistemas etiquetan distinto.

### Estado

- **Diseño:** `docs/superpowers/specs/2026-12-02-veo-plays-design.md`, aprobado por Luis el 2026-12-02. Las preguntas del apartado anterior se responden en sus secciones 6 y 7: una jugada es una posesión de un equipo hasta que el rival se hace con el balón o se para el juego, con contraataque y ataque posicional deducidos, y se calcula al cargar el partido, sin tabla.
- **Plan:** `docs/superpowers/plans/2026-12-02-veo-plays.md`, en ocho tareas, todas hechas.
- **Construido y probado sin base de datos** el 2026-12-02:
  - `mtpy/lib/veo_plays.py` con `build_plays`: los cortes de 6.2, el evento que decide la jugada con la regla de Instat, el tipo de ataque y la regla de contraataque de 6.3, con los umbrales como constantes con nombre.
  - `mtpy/lib/veo_game.py`: `load_game` calcula las jugadas (`VeoGame.plays`) y las pone en los eventos; pérdidas y recuperaciones salen ahora de las jugadas, y hay funciones para sus contextos, la posesión total, por partes y por tramos, los ataques con tiro, el clip de una jugada y la lista de revisión.
  - El cuaderno `notebooks/VeoEventsGame.ipynb`, con diez secciones: las nuevas Posesión y Revisión de jugadas, y Datos, Pérdidas y recuperaciones, Tiros y Clips ampliadas. Se sigue versionando sin ejecutar.
  - Las etiquetas `PlayTypes` en `data/reference/veo-models.csv`, con «(deducido)» en `positional` y `counter`.
  - Tests: `tests/test_football_veo_plays.py` (nuevo, un test por regla), los ampliados de `veo_game`, del cuaderno y de `reference`, y cuatro comprobaciones sobre el partido real en `tests/test_football_veo_sample.py`, que se saltan sin el CSV: ninguna jugada cruza el descanso ni se solapa con la siguiente, todo tiro está en una jugada de su equipo, las pérdidas de cada equipo son tantas como las recuperaciones del otro, y no hay jugadas fantasma de menos de 0,2 s antes de un saque del mismo equipo.
- **Revisado con el vídeo** el 2026-12-03 (sección 6.10 del diseño). Luis revisó 33 jugadas (los 10 contraataques, 20 al azar y 3 dudosas) y dio 26 por buenas. Las 7 malas dieron tres reglas nuevas, y al corregirlas salió una cuarta, todas aprobadas por él:
  1. Un saque de banda que Veo apunta hasta 1 s después del pase que lo saca, desde fuera de la línea, empieza en ese pase y es del equipo del pase (3 de los 62 saques de banda del partido; quitaba dos jugadas fantasma y un falso contraataque).
  2. Un contraataque necesita además que su primer pase vaya hacia delante (dos «contraataques» eran balones largos al delantero desde un ataque posicional).
  3. Un tiro sin desenlace no es un tiro (los dos del partido eran intentos que no llegaban al balón).
  4. La recogida del portero es de posesión aunque Veo deje vacío su `success` (5 de las 10 del partido); salió al corregir la 174, en la que la jugada del rival seguía a través del portero.
  - Los despejes, que Veo da como pases, quedan como límite conocido.
- **Cifras del partido de ejemplo** tras la revisión, fijadas en `tests/test_football_veo_sample.py` (se salta sin el CSV):
  - 222 jugadas, 110 del Laredo y 112 del Bezana. Por tipo: 181 `positional`, 20 `throwin`, 8 `free_kick`, 7 `counter` (2 con tiro), 5 `corner` y 1 `penalty`. 29 de un solo evento, mediana de 9 s, 16 con tiro (13 del Laredo y 3 del Bezana).
  - Posesión del Laredo: 59,4 % en el partido (59,9 % y 58,8 % por partes).
  - Pérdidas y recuperaciones: 51 pérdidas del Laredo y 51 recuperaciones del Bezana; 53 pérdidas del Bezana y 53 recuperaciones del Laredo. Dos de las pérdidas del Laredo son saques de banda sueltos que el rival gana enseguida, sin posición.
  - 60 jugadas las decide un duelo (regla de Instat: el último evento del equipo).
  - Frente a la medición previa de 4.3 del diseño (unas 185 jugadas, 62 de un solo evento, mediana de 5 s, 62 % de posesión, unos 7 contraataques): hay más jugadas porque cada saque abre la suya, y menos de un solo evento porque la jugada de un saque empieza en la primera acción de su `event_id`.
- **Evento resaltado en las rejillas:** `utils.plot_pitch_clip` no dibuja los eventos con `dst` = 0, así que el cuaderno le quita el `dst` al evento resaltado de cada rejilla de contexto (una entrada o un `pickup`, por ejemplo) para que se vea, como un punto sin flecha. Los títulos de las rejillas y de los ataques con tiro usan las etiquetas de `veo_models`.
- **Pendiente: la puesta en marcha** (sección 6.8 del diseño), que decide Luis paso a paso: revisar las etiquetas `PlayTypes`; `reference` sin `apply` y después con `apply`, primero en la base de datos local y después en producción, comprobando antes a qué base de datos apunta la aplicación; y ejecutar el cuaderno. La revisión con el vídeo del partido de ejemplo ya está hecha. No hacen falta tablas ni columnas nuevas, ni recargar el partido.

## Pendiente de antes

Lo que quedó abierto al cerrar la preparación del repositorio está en `docs/AUDIT.md`. Lo más cercano a estos dos proyectos:

- **Carga con transacción** (DAT-03, DAT-04): cualquier conector nuevo heredará el patrón de borrar y cargar.
- **Datos de referencia** (REP-01): los cuadernos de `notebooks/build/` ya están versionados, pero `lib/besoccer`, del que salía `teams_games`, sigue solo en el monorepo. Desde el proyecto 1, competición, equipos y partidos se dan de alta desde `data/reference/` con el job `reference`, y los jugadores de un partido (`players` y `games_players`) desde la web del club con el job `wp_games_players`; ninguno de los dos se ha ejecutado todavía contra una base de datos.
- **Sesiones de Catapult pendientes** (REP-03).
