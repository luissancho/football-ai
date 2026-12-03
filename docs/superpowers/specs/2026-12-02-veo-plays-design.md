# Jugadas a partir de los eventos de Veo — diseño

- **Fecha:** 2026-12-02
- **Estado:** aprobado por Luis el 2026-12-02. Construido el 2026-12-02 (plan `docs/superpowers/plans/2026-12-02-veo-plays.md`), sin ejecutar contra ninguna base de datos; revisado con el vídeo el 2026-12-03 y corregido con cuatro reglas nuevas (6.10); pendiente la puesta en marcha (6.8).
- **Origen:** Proyecto 3 de `docs/ROADMAP.md`.
- **Partido de trabajo:** Bezana–Laredo, jornada 12 de `es-2627-5-3` (`es-2627-5-3-12-cdl-a-bez`), con su CSV de Veo y su vídeo en `files/veo/es-2627/CDL/`.

## 1. Qué se quiere y por qué

Instat entregaba, además de los eventos, las secuencias de posesión de cada partido, y con ellas se construían las **jugadas**. Veo no las trae. Por eso `notebooks/VeoEventsGame.ipynb` deja fuera lo que más se echa en falta de `notebooks/InstatEventsGame.ipynb`:

- la sección de posesión;
- los ataques que acaban en tiro;
- el contexto de cada pérdida y de cada recuperación (su jugada y la siguiente, o la anterior y la suya);
- los clips por jugada.

Se quiere deducir las jugadas de un partido a partir de sus acciones y eventos de Veo y añadir esas cuatro cosas al cuaderno, con el mismo sentido que tenían con Instat.

## 2. Objetivos, límites y lo que sería un fracaso

**Objetivos**

1. Una función pura que, con las acciones y los eventos de un partido de Veo, devuelva sus jugadas y el número de jugada de cada evento, con tests sin base de datos.
2. El tipo de ataque de cada jugada: balón parado según el saque que la abre, y contraataque o ataque posicional en juego abierto.
3. Las cuatro secciones del cuaderno de la sección 1, con su preparación de datos en `mtpy/lib/veo_game.py` y tests.
4. Una lista de jugadas para revisar a ojo con el vídeo del partido de trabajo, que es la comprobación de que las reglas sirven.

**Fuera de alcance**

- Guardar las jugadas en la base de datos (decisión de Luis, sección 5). No hay tabla, ni pipeline, ni cambios en `veo_games_events`.
- El «momentum» de `notebooks/InstatEventsGameMom.ipynb`. Las jugadas lo dejan posible; se hace aparte.
- Centros, la matriz por segundo (`get_matrix`) y lo que se apoya en ellos, como en el diseño del cuaderno.
- Cambiar la traducción de eventos de `mtpy/lib/veo.py`, el código de Instat, `mtpy/core` o los cuadernos de Instat.
- Estadísticas de varios partidos.

**Sería un fracaso, aunque funcione**

- Que el tipo de ataque, que es deducido, se presente en el cuaderno como si lo diera Veo.
- Que un ataque se parta en trozos por cada toque suelto del rival, o que dos posesiones de equipos distintos queden en una sola jugada.
- Ajustar los umbrales hasta que salgan unas cifras, en lugar de comprobar las jugadas en el vídeo.
- Ejecutar algo contra una base de datos sin que Luis lo haya pedido para esa ejecución.

## 3. Restricciones

Las de `CLAUDE.md`, en particular:

- `.env` apunta a producción. Durante la construcción no se ejecuta nada contra la base de datos: todo se comprueba con tests, que no abren conexión, y con el CSV del partido de trabajo leído desde `files/`, como hace `tests/test_football_veo_sample.py`.
- El código de fútbol va en `mtpy/lib/`; `mtpy/core/` no se toca. Sin paquetes nuevos.
- Instat es código de referencia: se imita el resultado de `build_plays` (`mtpy/lib/instat.py`), no su código.
- El repositorio es público: ni filas reales de Veo en los tests (datos sintéticos de `tests/veo_samples.py`), ni salidas en el cuaderno, que se versiona sin ejecutar (lo comprueba `tests/test_football_veo_notebook.py`).
- Identificadores en inglés, texto para el usuario en español, docstrings numpydoc en inglés, tests con una frase en español.

## 4. De qué se parte

### 4.1 Las jugadas de Instat

`InstatGameEvents.build_plays` (`mtpy/lib/instat.py`, hacia la línea 1358) cruzaba los eventos con las secuencias de Instat:

- Una jugada empieza en la primera **acción de posesión** de un equipo: un tiro, o un pase, una intercepción o un `pickup` con éxito, o un regate con éxito. Empieza una nueva cuando cambia la secuencia de Instat o el equipo.
- El **evento que decide** la jugada es su último tiro; si no tiene, su última falta; si tampoco, el último evento del equipo de la jugada. `event_type`, `event` y `outcome` de la jugada son los de ese evento.
- `play_type` es el tipo de ataque de la secuencia de Instat: `positional`, `counter`, `free_kick`, `corner`, `throwin`, `penalty`, o vacío.
- Cada evento recibe los datos de su jugada con el prefijo `play_` (`play_id`, `play_team`, `play_play_type`, `play_outcome`…).
- En el partido del Laredo de `files/events/es-2223-4-1-27-cdl-pca-plays.csv` hay 220 jugadas: 166 `positional`, 17 `counter`, 10 `corner`, 6 `free_kick` y 21 sin tipo, con una mediana de 9 s. Los saques de banda casi nunca aparecen como tipo: Instat reservaba el balón parado para los que generan peligro.

### 4.2 Cómo usaba las jugadas `InstatEventsGame`

| Sección | Qué hacía |
|---|---|
| Posesión | Por cada parte, una franja por tramos de 2 minutos con el equipo que más tiempo tuvo el balón y su proporción, y los tiros de cada minuto marcados con el dorsal y el desenlace (`plot_series_mesh`). |
| Tiros: ataques con tiro | Las jugadas del equipo con un tiro, cortadas en ese tiro: cuántas, por jugador; un mapa de calor de los eventos que llevan al tiro; y una rejilla con el dibujo de cada jugada (`plot_pitch_clip_grid`), titulada `<minuto>' \| #<dorsal> \| <desenlace>`. |
| Pérdidas | Las pérdidas en campo propio: rejilla con la jugada de la pérdida y la siguiente, con el evento de la pérdida resaltado, titulada `<minuto>' \| #<dorsal> \| <evento> -> <desenlace de la jugada siguiente>`. |
| Recuperaciones | Las recuperaciones en campo rival: rejilla con la jugada anterior y la de la recuperación, con la recuperación resaltada. |
| Clips | Un clip elegido por `play_id`: tabla de acciones y eventos, dibujo en el campo y vídeo desde el principio hasta el final de la jugada. |

### 4.3 Lo que da Veo (medido en el partido de trabajo)

- Las **acciones** (`football.veo_games_actions`) incluyen las paradas del juego: 86 `out_of_play`, 27 `foul`, 4 `goal` y los saques (62 `throw_in`, 21 `goal_kick`, 20 `free_kick`, 6 `kick_off`, 5 `corner_kick`, 1 `penalty_kick`), con su equipo y, salvo 17 saques sueltos, sus coordenadas.
- Los **eventos** (`football.veo_games_events`, 1.414 en el ejemplo) llevan `team_id`, `success`, `outcome`, coordenadas en el marco de su equipo (`cx` crece hacia la portería rival) y `tsec` sobre el vídeo. `success` falta en 67 duelos, 9 `pickup`, 7 intercepciones y 2 tiros.
- `action_id` ordena acciones y eventos en el tiempo del vídeo, así que las dos tablas se pueden recorrer juntas.
- Entre dos acciones seguidas hay una mediana de 1,4 s; 45 huecos pasan de 20 s y casi todos siguen a una parada del juego. Hay faltas con ley de la ventaja: en el ejemplo, una falta del dorsal 6 con el juego seguido cinco segundos antes del penalti.
- `mtpy/lib/veo.py` ya tiene las listas de paradas y saques (`STOPPAGES`, `RESTARTS`) y la regla de «quién tiene el balón después» (`_ball_after`), con la que se decide el `success` de intercepciones, `pickup` y duelos.

**Medición previa.** Un cálculo rápido de la regla de la sección 6.2 sobre el ejemplo, hecho para este diseño y no definitivo, da unas 185 jugadas (99 del Laredo y 86 del Bezana), 62 de un solo evento, una mediana de 5 s, 18 con tiro y un 62 % de posesión del Laredo. Con la regla de contraataque de 6.3 salen unos 7 contraataques, 2 de ellos con tiro.

### 4.4 Lo que ya hay para el cuaderno

- `mtpy/lib/veo_game.py`: `load_game` lee el partido, sus jugadores, acciones y eventos y las etiquetas de `veo_models`, y devuelve un `VeoGame`. Las funciones de preparación son puras (`losses`, `recoveries`, `shots`, `flip`, `clip`, `video_path`…).
- `notebooks/VeoEventsGame.ipynb`: secciones Datos, Resumen, Mapas, Jugador, Pases, Pérdidas y recuperaciones, Tiros y Clips. Las celdas llaman a `veo_game.py` y dibujan con `mtpy/lib/utils.py` (`plot_pitch_clip`, `plot_pitch_clip_grid`, `video_extract_event`, `video_extract_frame`) y `mtpy/core/utils/dataviz.py` (`plot_series_mesh`).
- `veo_game.label(labels, model, name)` devuelve el propio nombre si no hay etiqueta.

## 5. Alternativas consideradas

| Decisión | Elegida | Descartadas y por qué |
|---|---|---|
| Qué es una jugada (Luis) | **Como Instat:** cambia cuando el otro equipo se hace con el balón o se para el juego. En el ejemplo, unas 185 jugadas. | Posesión estricta: cada toque del rival corta la jugada. Da 364 jugadas, 159 de una sola acción, y parte los ataques en cada rechace. |
| Tipo de ataque (Luis) | **Balón parado y también contraataque o posicional**, este último deducido con una regla a la vista. | Solo balón parado y el resto «juego abierto»: lo único seguro, pero deja fuera los contraataques, que interesan. |
| Dónde viven las jugadas (Luis) | **Calculadas al cargar el partido, sin tabla.** Sin cambios en ninguna base de datos; un ajuste de regla se nota al volver a ejecutar el cuaderno; no puede haber jugadas desfasadas. | Tabla `football.veo_games_plays` con pipeline: crearla en las dos bases de datos y recargar todos los partidos con cada ajuste, con riesgo de jugadas desfasadas. Columnas de jugada en `veo_games_events`: cambia una tabla ya en producción y mezcla dos cálculos. |

Si más adelante los cuadernos de varios partidos necesitan las jugadas en la base de datos, la misma función sirve para un pipeline. Se decidirá entonces.

## 6. Diseño

### 6.1 Vista general

```
veo_games_actions + veo_games_events ──(load_game)──► mtpy/lib/veo_plays.py: build_plays
        ──► VeoGame.plays y events con play_id ──(veo_game.py)──► notebooks/VeoEventsGame.ipynb
```

- **`mtpy/lib/veo_plays.py`** (nuevo): constantes y `build_plays(actions, events)`. Sin acceso a base de datos ni a `App`, como `veo.py`. Va en un módulo aparte porque `veo.py` ya tiene 1.200 líneas y su trabajo es la traducción.
- **`load_game`** la llama después de leer acciones y eventos. `VeoGame` gana el atributo `plays`, y sus `events` ganan las columnas de jugada (6.5). Si el cálculo falla, `load_game` avisa, deja `plays` vacío y sigue, para que las secciones que no usan jugadas funcionen.

### 6.2 Qué es una jugada

Todo se recorre por `action_id`, que ordena juntas acciones y eventos, dentro de cada parte (`split`). Una jugada nunca cruza el descanso.

**Hacerse con el balón.** Un evento de un equipo es de **posesión** si es:

- un tiro, sea cual sea su `success`, si tiene desenlace (6.10, regla 3: un «tiro» sin desenlace no es un tiro);
- un pase, una intercepción o un `pickup` con `success` = 1;
- un `pickup` de un portero (`position` = `gk`) salvo con `success` = 0, aunque venga vacío (6.10, regla 4);
- un regate (`event` = `dribble`) con `success` = 1;
- cualquier evento con `outcome` = `recovery`. Así entra la entrada ganada (`tackle`), que Instat no contaba como posesión pero que con Veo es como se marca una recuperación. Si no se contara, la recuperación quedaría dentro de la jugada del rival.

Fuera de la recogida del portero, un evento con `success` vacío no es de posesión. Un duelo, un pase fallado o un rechace del rival no cortan la jugada.

**Paradas del juego.** Cortan la jugada en curso:

- un `out_of_play`, un `goal` o un saque (`RESTARTS` de `veo.py`);
- una `foul`, solo si lo siguiente que pasa con el balón es un saque. Si el juego sigue sin saque (ley de la ventaja), la falta no corta la jugada.
  - En el ejemplo, 10 faltas no tienen saque apuntado detrás. Algunas van seguidas de 27 a 59 s sin acciones de balón: parece una falta sacada que Veo no marcó, y ahí la jugada la cierra el hueco largo.
  - Una falta sacada rápido sin marcar no se distingue de la ventaja. Se ve en la revisión con el vídeo (6.7).
  - *Regla fijada al construir:* la falta también corta cuando la siguiente acción de balón comparte su `event_id` con un saque, es decir, cuando Veo apunta el pase o tiro de la falta un instante antes que el propio saque. Es el mismo motivo que el de la jugada de un saque (punto 1 de «Inicio de una jugada»): sin esto, esa falta se tomaría por ventaja.

**Inicio de una jugada.** Empieza una jugada nueva:

1. con cada saque: es una jugada del equipo que saca, aunque el saque se pierda enseguida. Un saque suelto, sin pase ni tiro que lo ejecute, también empieza su jugada.
   - La jugada empieza en la primera acción del `event_id` del saque. Si el saque es suelto, empieza en el pase o tiro que `veo._restarts` le asocia, si llega antes.
   - El motivo: en 46 de los 108 saques que tienen pase o tiro, Veo apunta ese pase o tiro un instante antes que el saque, dentro del mismo `event_id`. Tras un `out_of_play`, lo más frecuente es `pass` y después `throw_in`. Si la jugada empezara en la acción del saque, cada uno de esos casos daría una jugada fantasma de un evento antes de la del saque.
   - *Límite visto al construir:* `veo._restarts` solo asocia a un saque suelto un pase o tiro posterior, así que un pase apuntado antes de un saque suelto, en otro `event_id`, no se recoge. En el partido de trabajo eso puede dejar una jugada corta antes del saque (la jugada 22, de 0,57 s). Se mira en la revisión con el vídeo (6.7).
   - *Corregido tras la revisión (6.10, regla 1):* un saque de banda suelto empieza en el pase que lo saca cuando ese pase sale de fuera de la línea de banda hasta `THROW_IN_LEAD_S` = 1 s antes, y es del equipo de ese pase.
2. con un evento de posesión de un equipo distinto al de la jugada en curso;
3. con un evento de posesión cuando no hay jugada en curso, porque una parada cortó la anterior y no hubo saque, o porque la anterior terminó por un hueco largo (siguiente punto).

**Fin de una jugada.** Termina en lo primero de esto:

- la parada que la corta: el final es el `tsec` de esa acción;
- el inicio de la jugada siguiente: el final es ese inicio;
- un hueco de más de `MAX_GAP_S` = 20 s sin ninguna acción: el final es su último evento. Es una protección por si Veo no registra una parada;
- el final de la parte: el final es su último evento.

**Eventos de cada jugada.** Un evento pertenece a la jugada en curso cuando ocurre, desde su inicio hasta su final, ambos incluidos. Pueden ser de los dos equipos: el pase fallado que pierde el balón es de la jugada del que lo pierde, y la falta que la corta, de la jugada que corta. Los eventos fuera de toda jugada, por ejemplo entre una parada y el saque, quedan sin `play_id`.

Excepción en las disputas: en el `event_id` en que empieza una jugada nueva por un cambio de equipo, los eventos del equipo que pierde el balón van a la jugada anterior, la suya, aunque Veo los apunte después del evento del que lo gana. En las entradas ganadas del ejemplo, el evento del ganador va primero en 30 casos y el del perdedor en 23. Sin esta excepción, la pérdida de esos 23 caería en la jugada del rival y su contexto (6.5) estaría mal.

**Jugadas de un solo evento.** Se quedan, por ejemplo un pase de un equipo que el rival intercepta enseguida. Son posesiones cortas reales, y quitarlas cambiaría las pérdidas.

### 6.3 Tipo de ataque (`play_type`)

Se usa el vocabulario de Instat. Se mira en el marco del equipo de la jugada (`cx` = 105 es la portería rival). Las coordenadas del saque son las de su acción; si no tiene, las del pase o tiro que lo ejecuta.

| Inicio de la jugada | `play_type` |
|---|---|
| `corner_kick` | `corner` |
| `penalty_kick` | `penalty` |
| `free_kick` sacada en campo rival (`cx` ≥ 52,5) | `free_kick` |
| `throw_in` sacado en el último tercio (`cx` ≥ 70) | `throwin` |
| Cualquier otro saque (falta en campo propio, saque de banda antes del último tercio, saque de puerta, saque de centro) o un saque sin coordenadas | `positional` |
| Una recuperación en juego que cumple la regla de contraataque | `counter` |
| Cualquier otro inicio en juego | `positional` |

**Regla de contraataque.** Una jugada es `counter` si cumple todo esto:

1. empieza en juego, no con un saque, y la jugada anterior de esa parte es del rival, sin ninguna parada entre las dos. Es decir, el balón se ganó con el juego en marcha;
2. su primer evento está en campo propio (`cx` < 52,5);
3. llega al último tercio en `COUNTER_SECONDS` = 12 s o menos desde su inicio. Llegar al último tercio significa un evento del equipo con `cx` ≥ 70, o un pase completado con `dx` ≥ 70;
4. hasta ese momento ha dado `COUNTER_PASSES` = 4 pases o menos;
5. su primer pase hasta ese momento, si lo hay, va hacia delante (`dx` > `cx`). Añadida tras la revisión con el vídeo (6.10, regla 2).

Limitación: Veo no registra las conducciones. El avance solo se ve por pases y eventos, así que un contraataque de un jugador que conduce sin pasar puede quedar como `positional`.

Los umbrales (52,5; 70; 12 s; 4 pases) son constantes con nombre en `veo_plays.py`. **El tipo es deducido, no medido.** El cuaderno lo dice junto a cada gráfico o tabla que lo usa, y lo mismo las etiquetas.

### 6.4 Qué devuelve `build_plays`

Recibe las acciones y los eventos de un partido, como los devuelve `load_game` o como los dan `veo.build_actions` y `veo.build_events`. Devuelve dos marcos de datos: las jugadas y los eventos con su jugada.

**Jugadas**, una fila por jugada, numeradas desde 1 en orden de tiempo (`play_id`). Las columnas siguen a `instat_games_plays` y añaden lo que hace falta para entender la deducción:

| Columna | Qué |
|---|---|
| `play_id` | Número de la jugada. |
| `team_id`, `team` | Equipo de la jugada. |
| `split`, `minute` | Parte y minuto del inicio. |
| `second_start`, `second_end` | Segundos de juego del inicio y del final, como `second` de los eventos. |
| `tsec_start`, `tsec_end` | Segundos del vídeo del inicio y del final (6.2). |
| `event_start`, `event_end` | `event_id` del primer y del último evento de la jugada. |
| `event_id`, `event_type`, `event`, `outcome` | El evento que la decide, con la regla de Instat (4.1): su último tiro; si no, su última falta; si no, el último evento de su equipo. Un «tiro» sin desenlace no cuenta como tiro (6.10, regla 3). |
| `play_type` | Tipo de ataque (6.3). |
| `restart` | El saque que la abre (`throw_in`, `corner_kick`…), vacío si empieza en juego. |
| `end` | Cómo termina: `rival` (el otro equipo se hace con el balón), el nombre de la parada (`out_of_play`, `foul`, `goal` o el saque), `gap` (hueco largo) o `period_end`. |
| `duration` | `tsec_end` − `tsec_start`, en segundos. |
| `events`, `passes`, `shots` | Cuántos eventos del equipo, cuántos pases y cuántos tiros (con desenlace, 6.10) tiene. |
| `start_cx` | `cx` de su primer evento, en el marco de su equipo. |
| `third_seconds` | Segundos desde el inicio hasta llegar al último tercio, vacío si no llega. |

**Eventos con su jugada.** Los eventos de entrada, sin quitar ninguno, con estas columnas nuevas: `play_id`, `play_team_id`, `play_type` y `play_outcome` (el `outcome` de la jugada). Quedan vacías en los eventos fuera de toda jugada.

**Fallos.** `build_plays` lanza un error en español si faltan columnas que necesita. Un partido sin ningún evento de posesión devuelve cero jugadas, y `load_game` lo avisa.

### 6.5 Preparación de datos en `veo_game.py`

Funciones puras con tests, que el cuaderno llama. El reparto y los nombres quedan a quien construya; estos son los comportamientos:

- **Posesión.** Porcentaje de cada equipo en el partido y en cada parte: la suma de `duration` de sus jugadas sobre la suma de las de los dos. El tiempo con el balón parado no cuenta para nadie.
- **Posesión por tramos.** Para cada parte y tramo de N minutos (2 por defecto, como en Instat): la proporción de tiempo de jugada de cada equipo dentro del tramo, recortando las jugadas a sus bordes, y los tiros de cada minuto con su dorsal y desenlace. Es lo que dibuja la franja de 4.2.
- **Ataques con tiro.** Las jugadas de un equipo con al menos un tiro suyo, cada una con sus eventos hasta su primer tiro incluido. Si una jugada tiene varios tiros, hay una entrada por tiro, cortada en ese tiro. Para cada una, el minuto, el dorsal del que tira y el desenlace del tiro.
- **Pérdidas y recuperaciones salen de las jugadas** (decisión de Luis), no del `outcome` de los eventos:
  - una **pérdida** es cada jugada de un equipo que termina con `end` = `rival`; su evento es el último de ese equipo en la jugada;
  - una **recuperación** es cada jugada que empieza en juego justo después de una del rival, sin parada entre las dos (la condición 1 del contraataque, 6.3); su evento es el primero de la jugada.
  - Por construcción, cada pérdida de un equipo es una recuperación del otro.
  - El motivo: con el `outcome`, un pase interceptado lleva `interception` y no `loss` (38 en el ejemplo, 19 en campo propio), y un balón suelto ganado lleva `posession` y no `recovery` (63). Así, la misma intercepción contaba como recuperación de un equipo y no como pérdida del otro.
  - *Regla fijada al construir:* una jugada de un equipo que termina con `end` = `rival` y no tiene ningún evento de ese equipo (un saque suelto que el rival gana enseguida; 3 en el partido de trabajo) también cuenta como pérdida. Su fila se construye con los datos de la jugada y no tiene posición ni dorsal, para que cada pérdida siga siendo una recuperación del otro equipo. En la rejilla de contexto solo sale con el filtro de campo propio quitado.
  - `veo_game.losses` y `veo_game.recoveries` pasan a esta definición. Reciben también las jugadas, y sus tests cambian. Los puntos de la sección del cuaderno y las rejillas de contexto usan las mismas funciones, así que las cifras coinciden. Una nota del cuaderno explica la definición y que es deducida.
- **Contexto de una pérdida.** Para cada pérdida, su jugada y la siguiente de la misma parte, con el evento de la pérdida señalado y el `play_outcome` de la siguiente. Filtrable por campo propio (`cx` < 52,5 del evento, en el marco de su equipo).
  - El cuaderno de Instat filtraba por `dx`, el destino del pase perdido. Aquí se usa el origen (`cx`), que existe en todos los eventos de pérdida; con `dx`, una pérdida que no es un pase no tendría sitio.
- **Contexto de una recuperación.** Para cada recuperación, la jugada anterior y la suya, con la recuperación señalada. Filtrable por campo rival (`cx` ≥ 52,5).
- **Eventos de una jugada para dibujar.** Los eventos de una o varias jugadas con las columnas que pide `plot_pitch_clip` (`team`, `num`, `position`, `event_type`, `event`, `success`, `cx`, `cy`, `dx`, `dy`, `dst`). Los del rival van con `flip`, para que los dos equipos compartan campo en el sentido del equipo de la jugada.
- **Clip de una jugada.** Del `tsec_start` al `tsec_end` de una jugada, con un margen antes y después, para `video_extract_event`.
- **Lista de revisión** (6.7).

### 6.6 El cuaderno

Las secciones nuevas y las que cambian, en el orden actual. Las celdas solo eligen qué dibujar, como ahora.

- **Datos.** Tras la carga, un resumen de las jugadas: cuántas por equipo y por `play_type`, y cuántas quedan de un solo evento. Una nota en markdown explica que las jugadas y su tipo son deducidos (regla de 6.2 y 6.3, con los umbrales).
- **Posesión** (nueva, después de Pases): el porcentaje de cada equipo, total y por parte, y la franja por tramos de 2 minutos con los tiros, por parte, como en Instat.
- **Pérdidas y recuperaciones:** los puntos que ya hay pasan a la definición por jugadas de 6.5, con una nota que lo explica, y se añaden las rejillas de contexto de 4.2. Pérdidas en campo propio: su jugada y la siguiente. Recuperaciones en campo rival: la anterior y la suya. En las dos, el evento resaltado y el título de Instat.
  - *Fijado al construir:* `utils.plot_pitch_clip` no dibuja los eventos con `dst` = 0, y una entrada, un `pickup` o una intercepción sin desplazamiento suelen ser justo el evento resaltado. El cuaderno le quita el `dst` a ese evento antes de dibujar, para que salga como un punto sin flecha y con su borde negro; `utils.py` no se cambia porque lo comparten los cuadernos de Instat. Los títulos de las rejillas usan las etiquetas de `veo_models`.
- **Tiros:** se añaden los ataques con tiro: cuántos, por jugador, el mapa de calor de los eventos previos al tiro y la rejilla de jugadas.
- **Clips:** se puede elegir el momento por `play_id`, además de por `tsec`. Con `play_id`, la tabla de eventos de la jugada, su dibujo y el vídeo de la jugada entera con margen.
- **Revisión de jugadas** (nueva, al final): la lista de 6.7 y, si está el vídeo, un clip por jugada de la lista.

El cuaderno se sigue versionando sin ejecutar. `tests/test_football_veo_notebook.py` se amplía con las secciones nuevas y las funciones que llaman.

**Etiquetas.** Se añade a `data/reference/veo-models.csv` el modelo `PlayTypes` (`positional`, `counter`, `corner`, `free_kick`, `throwin`, `penalty`). Su `lang_es` y `lang_en` dicen «(deducido)» en `positional` y `counter`. Llegan a `veo_models` cuando Luis ejecuta `reference` con `apply` (6.8). Hasta entonces el cuaderno enseña los nombres internos, que es lo que ya hace `label` sin etiqueta.

### 6.7 Comprobación

**Tests sin base de datos** (`tests/test_football_veo_plays.py`, nuevo, con acciones y eventos sintéticos de `tests/veo_samples.py`). Un test por regla:

- un toque suelto del rival no corta la jugada, y un evento de posesión del rival sí;
- un evento con `success` vacío no es de posesión, y una entrada ganada (`recovery`) sí;
- un saque abre jugada aunque se pierda enseguida, también si viene suelto, y un pase apuntado antes que su saque en el mismo `event_id` no da una jugada aparte;
- en una entrada ganada, el evento del que pierde va a su propia jugada, venga antes o después del del ganador;
- pérdidas y recuperaciones por jugadas: cada pérdida de un equipo es justo una recuperación del otro, y una jugada que acaba en parada no da ninguna de las dos;
- un `out_of_play` corta la jugada; una falta con saque detrás la corta, y una falta con ventaja no;
- el hueco de más de 20 s y el descanso;
- a qué jugada va cada evento, y los que quedan fuera;
- cada fila de la tabla de 6.3, incluidos los bordes (52,5 y 70) y el saque sin coordenadas;
- la regla de contraataque: cada condición por separado, y los bordes de 12 s y 4 pases;
- el evento que decide la jugada, con la regla de Instat.

Además, un test de `load_game` con jugadas, y uno por cada función de 6.5.

**Partido real, si está en `files/`.** Se amplía `tests/test_football_veo_sample.py`, que se salta sin el CSV: ninguna jugada cruza el descanso, todo tiro está en una jugada de su equipo, las jugadas de cada parte no se solapan, y las cifras del partido. Esas cifras (jugadas por equipo, por tipo y con tiro) se fijan cuando Luis ha revisado la lista de abajo, no antes. Las de 4.3 son orientativas.

**Revisión a ojo.** La lista de revisión tiene todos los contraataques del partido, más 20 jugadas elegidas al azar con semilla fija entre las demás. De cada una da `play_id`, equipo, tipo, `restart`, `end`, `tsec_start`, `tsec_end` y su número de eventos. Luis las mira en el vídeo y dice, para cada una, si el principio, el final y el tipo son los que él marcaría.

- Si una regla falla, se cambia la regla y se escribe el motivo en este diseño. No se cambia un umbral solo para que cuadre una cifra.
- Las cifras del partido de Instat sirven como orden de magnitud, no como objetivo: los dos sistemas etiquetan distinto.

### 6.8 Puesta en marcha

No forma parte de la construcción, y lo decide Luis:

1. Revisar las etiquetas `PlayTypes` de `veo-models.csv`.
2. `reference` sin `apply` y después con `apply`, primero en la base de datos local y después en producción (regla de `CLAUDE.md` para comprobar a qué base de datos apunta la aplicación). Solo añade etiquetas.
3. Ejecutar el cuaderno sobre una copia, como se hizo con el anterior, y revisar la lista del final con el vídeo.

No hace falta nada más: no hay tablas ni columnas nuevas y no se recarga ningún partido.

### 6.9 Código

| Fichero | Qué |
|---|---|
| `mtpy/lib/veo_plays.py` (nuevo) | Constantes y `build_plays` |
| `mtpy/lib/veo_game.py` | `plays` en `VeoGame` y en `load_game`, y las funciones de 6.5 |
| `notebooks/VeoEventsGame.ipynb` | Secciones de 6.6 |
| `data/reference/veo-models.csv` | Modelo `PlayTypes` |
| `tests/test_football_veo_plays.py` (nuevo), `tests/veo_samples.py`, `tests/test_football_veo_game.py`, `tests/test_football_veo_notebook.py`, `tests/test_football_veo_sample.py`, `tests/test_football_reference.py` si cambia el recuento de etiquetas | Tests |
| `CLAUDE.md`, `docs/ROADMAP.md` | Estado del proyecto 3 |

### 6.10 Revisión con el vídeo (2026-12-03)

Luis revisó con el vídeo las 33 jugadas de la lista: los 10 contraataques, 20 al azar y las tres que se apartaron por dudosas (22, 160 y 186). Dio 26 por buenas y 7 por malas. La 160, un saque de puerta de 0 s seguido de más de 20 s sin acciones, está bien. Las 7 malas tienen tres causas, y cada una da una regla nueva, aprobada por Luis ese día; una cuarta salió al corregirlas.

**Regla 1. El saque de banda apuntado después de su pase** (jugadas 22, 186 y 188). En 3 de los 62 saques de banda del partido, Veo apunta la marca del saque entre 0,3 y 0,6 s después del pase que lo saca, en otro `event_id`, y ese pase sale de fuera de la línea de banda (`cy` < 0 o `cy` > 68). El pase abría una jugada fantasma y la marca, otra.

- En la 22, el pase del Laredo abría una jugada de 0,57 s antes de la del saque (la 23), que es la misma.
- En la 186, el pase es del Bezana, pero Veo pone la marca al Laredo: salía una jugada del Laredo de 2 s (la 187) sin ningún evento suyo, y el Bezana seguía con el balón en la 188, que salía como contraataque.

La regla: un `throw_in` sin pase ni tiro de su equipo en su `event_id` empieza su jugada en el pase anterior cuando la acción de balón (`BALL_ACTIONS`) inmediatamente anterior de la parte es un pase que sale de fuera de la línea de banda, como mucho `THROW_IN_LEAD_S` = 1 s antes. El saque es del equipo de ese pase, aunque Veo apunte otro, y se saca donde sale el pase. Una falta seguida de ese pase también corta la jugada. Un pase desde fuera de la línea sin marca de saque detrás no cambia nada: hay 44 en el partido, porque Veo sitúa a veces el balón uno o dos metros fuera.

**Regla 2. El contraataque empieza hacia delante** (jugadas 61 y 144, y la 188). Según Luis, eran pases largos al delantero desde un ataque posicional, no contraataques. En los 7 contraataques buenos, el primer pase después de ganar el balón va hacia delante (de +1,8 a +13 m). En la 61 va hacia atrás (−2,1 m) y tarda 7 s en llegar el pase largo; en la 144 el equipo tiene el balón 4,8 s y su primer pase va hacia atrás (−9,3 m); en la 188, −1,8 m. Se añade la condición 5 de 6.3: el primer pase de la jugada hasta llegar al último tercio, si lo hay, va hacia delante (`dx` > `cx`); un pase sin `dx` no cuenta como hacia delante. No es un umbral nuevo, pero sale de 10 jugadas y el margen es corto (+1,8 m en la 192, que es buena): se vigila en los próximos partidos.

**Regla 3. Un tiro sin desenlace no es un tiro** (jugada 174, y la 213, que Luis miró aparte). Los dos tiros del partido sin desenlace (ni `goal`, ni `saved`, ni `wide`) eran intentos que no llegan al balón: en la 174, una disputa de cabeza tras la que el balón cae al portero; en la 213, un centro que el jugador trata de rematar sin llegar, y el balón sale hacia arriba y cae. No cuentan como tiros: no son de posesión, no deciden la jugada (si la jugada no tiene tiros ni faltas, la decide el último evento de su equipo que no sea uno de estos intentos), no suman en `shots`, no salen en `veo_game.shots` ni en los ataques con tiro, ni en la franja de posesión. El evento sigue siendo `shot` en `veo_games_events`, porque es lo que da Veo, y el resumen de eventos del cuaderno lo cuenta así. *Límite:* un tiro bloqueado que sigue en juego o que sale a córner tampoco tiene desenlace y dejaría de contar; en este partido no hay ninguno. Se vigila en los próximos partidos.

**Regla 4. La recogida del portero es de posesión** (vista al corregir la 174; decisión de Luis del 2026-12-03). En la 174 el balón cae al portero tras el intento, pero Veo apunta su recogida (`pickup`) con `success` vacío, que no era de posesión, y la jugada del Laredo seguía a través del portero hasta un pase perdido 14 s después. En el partido hay 10 recogidas de porteros: 5 con `success` 1 y 5 con `success` vacío, ninguna con 0. Ahora un `pickup` de un portero (`position` = `gk`) es de posesión salvo con `success` = 0. Las 4 recogidas de jugadores de campo con `success` vacío siguen sin serlo, igual que las 3 intercepciones de porteros con `success` vacío.

**Sin cambio de reglas.** En la 22-23 y la 193, el evento que decide la jugada es un despeje, y Veo no tiene despejes: los da como pases fallados largos (25 y 32 m). Deducirlos sería un tipo de evento nuevo en `veo.py`, otro diseño. Queda como límite conocido (decisión de Luis).

**Cifras del partido revisado**, fijadas en `tests/test_football_veo_sample.py` tras las cuatro reglas: 222 jugadas (110 del Laredo y 112 del Bezana; antes también 222, 111 y 111); 7 contraataques (6 y 1), los 7 que Luis dio por buenos, 2 de ellos con tiro; 16 jugadas con tiro y 16 tiros (antes 18); 59,4 % de posesión del Laredo (antes 59,7 %); 51 pérdidas del Laredo y 53 del Bezana, cada una con su recuperación del otro; 60 jugadas decididas por un duelo (antes 59), entre ellas la 174, que ahora acaba en la recogida del portero. La regla 1 se aplica a los saques de banda de los segundos 1633,07 y 2161,5 del vídeo (Laredo) y 6623,7 (Bezana).

## 7. Decisiones

**De Luis (2026-12-02)**

- Una jugada cambia cuando el otro equipo se hace con el balón o se para el juego, como en Instat; un toque suelto del rival no la corta.
- Tipo de ataque: balón parado y también contraataque o ataque posicional.
- Las jugadas se calculan al cargar el partido, sin tabla.
- Pérdidas y recuperaciones salen de las jugadas, y no del `outcome` de los eventos, también en los puntos que el cuaderno ya dibuja.

**De Luis (2026-12-03), tras la revisión con el vídeo (6.10)**

- Las reglas 1 (saque de banda apuntado después de su pase), 2 (el contraataque empieza hacia delante), 3 (un tiro sin desenlace no es un tiro) y 4 (la recogida del portero es de posesión).
- Los despejes que Veo da como pases quedan como límite conocido.

**Mías, para que las revises al leer**

1. Cada saque abre una jugada del equipo que saca, aunque la pierda enseguida.
2. La entrada ganada (`outcome` = `recovery`) es de posesión, aunque Instat no la contaba.
3. Una falta solo corta la jugada si después hay un saque (ley de la ventaja).
4. La posesión solo cuenta el tiempo de las jugadas; el tiempo con el balón parado no es de nadie.
5. Las jugadas de un solo evento se quedan.
6. Balón parado como tipo solo para córner, penalti, falta en campo rival y saque de banda en el último tercio; los demás saques dan `positional`.
7. La regla de contraataque de 6.3: 12 s y 4 pases.
8. Hueco largo de 20 s sin acciones como fin de una jugada.
9. Módulo aparte, `mtpy/lib/veo_plays.py`.
10. Las pérdidas se filtran por campo propio con el origen del evento (`cx`) y no con su destino (`dx`), como hacía Instat.
11. Etiquetas `PlayTypes` con «(deducido)» en los tipos deducidos.
12. El momentum queda fuera.
13. La jugada de un saque empieza en la primera acción de su `event_id`, porque Veo a veces apunta el pase antes que el saque.
14. En una disputa que cambia la posesión, el evento del que pierde va a su propia jugada, sea cual sea el orden en que Veo lo apunte.

## 8. Lo que queda a quien lo construya

- El reparto de funciones de `veo_plays.py` y `veo_game.py`, sus nombres y el texto de los mensajes.
- Qué gráficos concretos lleva cada sección nueva, tomando como referencia las celdas de `InstatEventsGame` de 4.2.
- Las cifras del test del partido real, que se fijan después de la revisión de Luis (6.7).

## 9. Después de este proyecto

- El momentum, sobre las jugadas.
- Las jugadas en la base de datos, con un pipeline que llame a `build_plays`, si las piden los cuadernos de varios partidos.
- Un tipo de ataque mejor cuando haya seguimiento de jugadores (Proyecto 2), que vería las conducciones.
