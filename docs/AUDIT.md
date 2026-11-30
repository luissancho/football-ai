# Auditoría inicial de `football-ai`

Fecha: 2026-11-30 · Commit analizado: `bc3e893` · Alcance: todo el código versionado salvo el interior de las librerías de terceros copiadas en `mtpy/lib/NBJWCalib` y `mtpy/lib/TVCalib`.

La auditoría se hizo sin modificar código fuente. Después, el mismo día, se sincronizó el framework con el del proyecto hermano `elections-model` (sección siguiente), y este documento refleja el estado posterior: cada hallazgo lleva una columna **Estado**. La auditoría y la sincronización entraron juntas en el primer commit de la rama `dev`; `git diff master dev` lo muestra entero.

## Sincronización con `elections-model` (2026-11-30)

`elections-model` usa el mismo framework y lo tiene más avanzado. Cada fichero del framework de este repositorio era idéntico, byte a byte, a una versión anterior del mismo fichero en su historial, así que traer su versión actual no pisa ningún cambio hecho aquí. Se tomó el estado confirmado en su commit `c95caef` (2026-11-26), sin tocar ese proyecto ni usar sus cambios sin confirmar.

**Aplicado:**

- **Framework**: 19 ficheros copiados tal cual: todo `mtpy/core` que había cambiado (`app`, `api`, `data`, `io`, `worker`, `dal/PostgreSQL`, `dal/Redshift`, `services/aws`, `services/s3`, `utils/dataviz`, `dates`, `helpers`, `nlp`, `stat` y el nuevo `utils/serialize`), `mtpy/mtpy.py`, `pipeline.py`, `job.py` y `mtpy/jobs/Pipeline.py`. `mtpy/core` queda idéntico al suyo.
- **Pruebas**: `tests/` y `pytest.ini`, con los tests del framework de allí (adaptados donde nombraban cosas de elecciones) y dos ficheros nuevos para este repositorio. `python -m pytest -q` pasa 119 tests sin base de datos ni red.
- **Dependencias**: `requirements.txt` con versiones exactas, como allí, y `requirements-cv.txt` para la visión por computador (sección 7).
- **Despliegue y configuración**: `Dockerfile`, `deploy/docker/init.sh` y `supervisord.conf` (genéricos); `.dockerignore` y `.gitignore` más estrictos (DEP-08); `.env.example` con los nombres de las variables; `statement_timeout` opcional en `config.json`.

**No aplicado**, por ser propio de aquel proyecto: sus rutas y controladores web, `nginx.conf`, el lanzador de ECS y el flujo de GitHub, `mtpy/pipelines/base.py`, `mtpy/jobs/progress.py`, `mtpy/jobs/Update.py` y el contenido de `data/`.

**Efecto sobre los hallazgos**: de los 164 originales, 16 quedan resueltos y 18 resueltos en parte. Los dos más graves del framework **siguen abiertos**, porque allí tampoco están corregidos: `bulk` sigue borrando la tabla (DAT-01) y una acción desconocida sigue ejecutando `bulk` (FW-13). Un hallazgo de la primera versión era en parte erróneo y está corregido (DB-01), y hay uno nuevo (DEP-08). El código de fútbol (`mtpy/lib`, `mtpy/models`, `mtpy/pipelines`, cuadernos) no se ha tocado.

**Convenciones de `elections-model`** que conviene seguir aquí, porque el framework es compartido: identificadores en inglés y textos de consola en castellano; docstrings numpydoc en inglés y docstrings de los tests en castellano; cada arreglo reproduce antes el fallo y lleva su test; todo cambio en `mtpy/core` ha de ser compatible hacia atrás; los diseños se escriben en `docs/superpowers/specs/AAAA-MM-DD-<tema>-design.md` y los planes en `docs/superpowers/plans/`; las entradas versionadas van en `data/` (accesible como `app.data`) y lo generado en `files/`.

## Cómo leer este documento

Cada hallazgo tiene un identificador estable para poder citarlo al arreglarlo (por ejemplo «arregla DAT-01»).

| Estado | Significado |
|---|---|
| **Abierto** | Sigue como se describe. |
| **Parcial** | Una parte está corregida; la fila termina diciendo cuál y qué queda. |
| **Resuelto** | Corregido por la sincronización o por los ficheros nuevos; la fila termina diciendo cómo se comprobó. |

Las referencias `fichero:línea` son del árbol de trabajo tras la sincronización. En las filas **Resuelto**, la descripción y sus referencias son las del commit `bc3e893`: describen el código que había.

| Severidad | Significado |
|---|---|
| **Crítica** | Destruye datos o impide ejecutar una parte entera del proyecto. |
| **Alta** | Fallo seguro o resultado incorrecto en una ruta de uso normal. |
| **Media** | Fallo en rutas secundarias o casos límite. |
| **Baja** | Deprecaciones, deuda técnica, código muerto. |

| Verificación | Significado |
|---|---|
| **E** | Reproducido ejecutando el código, sin base de datos ni red (datos sintéticos, adaptador simulado, `pip --dry-run`, importación de módulos). |
| **L** | Deducido leyendo el código. Reproducirlo exige base de datos, red o datos reales, y no se ha hecho. |
| **R** | Reproducido ejecutando por una de las tres revisiones delegadas (gráficos, utilidades, servicios), con datos sintéticos y clientes simulados. No lo he repetido yo. |
| **E/R** | Hallazgo de una revisión delegada cuyo fallo principal repetí yo de forma independiente, con el mismo resultado (15 filas; si repetí la fila entera figura como **E**). Los detalles adicionales de la fila son de la revisión. |

## 1. Resumen

El proyecto es un framework de datos genérico (`mtpy/core`, unas 20.000 líneas) con un dominio de fútbol encima (`mtpy/lib`, `mtpy/models`, `mtpy/pipelines`, unas 7.600 líneas) y 14 cuadernos de análisis. La arquitectura es coherente y el núcleo está razonablemente documentado, pero **tal como está en el repositorio no se puede ejecutar ningún pipeline de fútbol**, y hay un defecto que borra tablas. Los cinco puntos que condicionan todo lo demás:

1. **La acción `bulk` borra la tabla destino y no carga nada** (DAT-01). Ejecutar `python pipeline.py <nombre> bulk <chunk>` lanza `DROP TABLE … CASCADE`, recrea la tabla vacía y termina sin error. Hasta que se arregle, no debe usarse.
2. **No hay un entorno reproducible.** `requirements.txt` no se podía instalar (ENV-01, ENV-02) y no incluía lo que usa el código de fútbol (ENV-03). Tras la sincronización el fichero resuelve y coincide casi por completo con lo instalado (sección 7), pero se sigue trabajando sobre el Python global, sin entorno virtual, y `mplsoccer` sigue sin instalar.
3. **Los nueve pipelines fallan al importarse** (FUT-01, FUT-02) y, superado eso, fallarían por el servicio `instat_api` sin registrar (FUT-03), por las rutas con el prefijo antiguo `football/` (FUT-05) y por `remove_task` (FUT-06).
4. **La API de Instat no responde**: sus dominios no resuelven en DNS a fecha de hoy (FUT-04). Seis de los nueve pipelines y toda la descarga de eventos dependen de ella. Hay que decidir si Instat queda como histórico.
5. **Las tablas de referencia no son reproducibles**: se crearon desde cuadernos de `notebooks/build/`, que está fuera de git, y uno de ellos usa un módulo (`mtpy.lib.besoccer`) que no se trajo al separar el proyecto (REP-01).

Lo que sí funciona hoy: el arranque (`mtpy.run()`), la API (`python -m uvicorn api:api` responde en `/`), la importación de `mtpy.core`, de los modelos y de los jobs, los 119 tests del framework (`python -m pytest -q`) y Git LFS para los cuadernos. No se han encontrado secretos en los archivos versionados.

Buena parte de los desajustes tiene un mismo origen. En el monorepo todo lo de fútbol vivía en subcarpetas `football/` (`mtpy/pipelines/football/`, `mtpy/lib/football/`, `files/football/`, `notebooks/football/`) y la extracción las subió un nivel. El código sigue asumiendo la estructura anterior: rutas de datos con prefijo (FUT-05), nombres de pipeline con punto (FW-02), `sys.path` de los cuadernos (NB-01) e imports de `mtpy.lib.football` (NB-02).

Además de los bloqueantes, tres revisiones en paralelo ejecutaron con datos sintéticos los módulos de gráficos, utilidades numéricas y servicios (filas UT-10 a UT-35, VZ-01 a VZ-21 y SV-04 a SV-17). No encontraron nada crítico y no cambian el orden de trabajo, pero sí **resultados incorrectos sin ningún error** en funciones que los cuadernos usan: mapas de color que salen en blanco (VZ-01), argumentos `quad=True` y `diag=True` que no hacen nada (VZ-09), límites de `plot_scatter` que recortan datos (VZ-08) y una regresión local que devolvía `NaN` con su ancho de banda por defecto (UT-10, ya resuelto). Conviene tenerlo presente al regenerar los gráficos de los cuadernos.

La sección 9 propone un orden de trabajo y la 10 recoge las decisiones que dependen de ti.

## 2. Radiografía

| Aspecto | Estado |
|---|---|
| Tamaño | 126 archivos versionados; unas 29.400 líneas de Python propias (28.000 antes de la sincronización) y unas 9.500 de terceros copiadas. |
| Historial | `master` tiene 2 commits (`979d542` inicial, `bc3e893` metadatos). La auditoría y la sincronización son un commit más en la rama `dev`: 25 ficheros modificados y 21 nuevos. |
| Python | 3.11.9 con pyenv, instalación global, **sin entorno virtual**. El `Dockerfile` usa `python:3.11-slim`. |
| Pruebas, linter, CI | `tests/` con 119 tests del framework (`pytest`, sin base de datos ni red); ninguno del código de fútbol. No hay linter ni CI. Tampoco `pyproject.toml`. |
| Datos | `files/` (13 GB, fuera de git): `catapult/` (temporadas 21-22 a 25-26), `instat/`, `static/`, `video/` (4,3 GB), `learning/` (8,5 GB), `wyscout/`, `events/`. |
| Base de datos | PostgreSQL, esquema `football.*`, 21 tablas definidas en `mtpy/models/football.py`. No se ha consultado. |
| Cuadernos | 14 versionados con Git LFS (unos 50 MB, con salidas incluidas); 20 más en `notebooks/build/`, fuera de git. |
| Documentación | `README.md` contiene solo el título. `AGENTS.md` fija PEP8, nombres descriptivos y docstrings en todas las funciones. |

Puntos fuertes que conviene conservar: separación limpia entre adaptadores, modelos y pipelines; el esquema de cada tabla se declara una sola vez (`meta`) y de ahí salen el DDL, los tipos y la selección de columnas; los registros perezosos permiten añadir un pipeline con un solo archivo; `mtpy/core` tiene docstrings numpydoc y anotaciones de tipos de forma consistente.

## 3. Bloqueantes de ejecución

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| ENV-01 | Crítica | `requirements.txt:53` | `umap==0.1.1` no existe en PyPI: `Could not find a version that satisfies the requirement umap==0.1.1 (from versions: none)`. Además ningún módulo importa `umap`. Quitarlo (el paquete real sería `umap-learn`, pero no se usa). **Resuelto:** `requirements.txt` reescrito sin `umap`; `pip install --dry-run --ignore-installed -r requirements.txt` resuelve (119 paquetes). | E | Resuelto |
| ENV-02 | Crítica | `requirements.txt:12,13,30,31` | Quitando `umap`, pip sigue sin resolver: `google-ads==28.0.0`, `google-analytics-data==0.18.7` y `proto-plus==1.26.1` son incompatibles con `protobuf==6.32.0` (`ResolutionImpossible`). Los tres son restos del monorepo; ver LEG-02. **Resuelto:** los SDK de Google salen del fichero (LEG-02); misma comprobación que ENV-01. | E | Resuelto |
| ENV-03 | Crítica | `requirements.txt` | Faltan paquetes que el código importa. Fútbol: `mplsoccer`, `moviepy`, `lxml`, `Pillow`. Visión: `torch`, `torchvision`, `opencv-python`, `supervision`, `ultralytics`, `roboflow`, `transformers`. Librerías copiadas: `kornia`, `pytorch-lightning`, `SoccerNet`, `shapely`, `sympy`, `pyyaml`, `lsq-ellipse`. Cuadernos: `kloppy`, `statsbombpy`. Otros: `sendgrid`, `pyenchant`, `spacy`, `spacy-stanza`, `spacy-spanish-lemmatizer`, `stanza`, `pke`. Importados directamente pero presentes solo como dependencia de otros paquetes: `python-dateutil`, `google-auth`. **Parcial:** `requirements.txt` declara ya `mplsoccer`, `moviepy`, `lxml` y `Pillow`, y el nuevo `requirements-cv.txt`, la visión (`torch`, `torchvision`, `opencv`, `supervision`, `ultralytics`, `roboflow`, `transformers`). Siguen sin declarar, a propósito, las dependencias de las librerías copiadas, de los cuadernos (`kloppy`, `statsbombpy`), de `nlp.py` y de los servicios ajenos, y `dataframe_image` (VZ-12). | E | Parcial |
| ENV-04 | Alta | entorno local | El intérprete global no coincide con lo fijado (tabla de la sección 7). Lo relevante: SQLAlchemy 2.0.36 frente a 1.4.27 (el adaptador usa la API 1.4), numpy 2.4 frente a 1.25, moviepy 2.2 (API distinta). No instalados: `mplsoccer`, `roboflow`, `ultralytics`. **Parcial:** las versiones fijadas son ahora las instaladas, salvo `boto3`, `gunicorn` y `jinja2` (se conserva el pin de `elections-model`) y `mplsoccer`, `roboflow` y `ultralytics`, que siguen sin instalar (sección 7). Sigue sin haber entorno virtual. | E | Parcial |
| ENV-05 | Media | `mtpy/mtpy.py:73` | `Log` abre ficheros en `log/` y esa carpeta está en `.gitignore`: en un clon nuevo `mtpy.run()` falla con `FileNotFoundError`. Crear la carpeta al arrancar (`os.makedirs(..., exist_ok=True)`). **Resuelto:** `Log` crea la carpeta al construirse (`mtpy/core/app.py:171`). | E | Resuelto |
| FUT-01 | Crítica | `mtpy/lib/utils.py:5-6`, `:213` | Todos los pipelines importan `lib/utils.py`, que importa `mplsoccer` (no instalado) y `from moviepy.editor import VideoFileClip` (ese módulo desapareció en moviepy 2; `subclip` pasó a llamarse `subclipped`). Resultado: `ImportError` en los nueve pipelines, en `lib/instat.py` y en `lib/cv.py` (este por `roboflow`). Además de instalar dependencias, conviene sacar los imports de vídeo y de dibujo de la ruta de los pipelines (fase 3 de la sección 9). **Sigue abierto.** `mplsoccer==1.8.1` está ya en `requirements.txt` y se probó desde una carpeta temporal con los gráficos de campo de este módulo (`plot_pitch_scatter` y `plot_pitch_heatmap`, en horizontal y vertical, con flechas, ángulos y anotaciones: 5 llamadas correctas con matplotlib 3.10.8 y numpy 2.4.4), pero no está instalado en el entorno. `moviepy` queda fijado en 2.2.1, la versión instalada, y el import de `moviepy.editor` sigue sin migrar. | E | Abierto |
| FUT-02 | Crítica | `mtpy/pipelines/InstatGamesEvents.py:3` | `from ..core.services import instat` → `ImportError`: el módulo está en `mtpy/lib/instat.py`. Debe ser `from ..lib import instat`. | E | Abierto |
| FUT-03 | Crítica | `mtpy/mtpy.py` (ausencia); usos en `InstatGames.py:75`, `InstatGamesTeams.py:130`, `InstatTeams.py:114`, `InstatPlayersFp.py:146`, `InstatPlayersGk.py:144`, `InstatGamesPlayersFp.py:151`, `InstatGamesPlayersGk.py:146`, `lib/instat.py:1137`, `:1169` | `app.instat_api` no se registra en ningún sitio: ni en el arranque de este repositorio, ni en el del monorepo de origen, ni en los cuadernos locales. Como `App.__getattr__` devuelve `None` para claves desconocidas, el fallo sería `'NoneType' object has no attribute 'get_matches_info'`. Falta `app.set('instat_api', InstatApi(config.football.instat.credentials.to_dict()))` o equivalente en `mtpy.run()`. | L | Abierto |
| FUT-04 | Crítica | servicio externo | `api-football.instatscout.com` y `football.instatscout.com` no resuelven en DNS (comprobado el 2026-11-30 con `dig` y `curl`); `new.instatscout.com` redirige al segundo. Sin esa API no hay descarga de partidos, informes ni eventos. Ver decisión D-1. | E | Abierto |
| FUT-05 | Alta | `CatapultSessions.py:37,56,62,65`; `InstatGamesPlayersFp.py:49,55,146`; `InstatGamesPlayersGk.py:46,52`; `InstatPlayersFp.py:138-139`; `InstatPlayersGk.py:137` | Las rutas llevan el prefijo `football/` del monorepo (`football/catapult/…`), pero los datos están ahora en `files/catapult`, `files/instat` y `files/static`. `get_chunks()` y la lectura de ficheros no encontrarían nada. Quitar el prefijo, o declarar la raíz de datos una sola vez. | L | Abierto |
| FUT-06 | Alta | `InstatGames.py:112`, `InstatGamesTeams.py:179`, `InstatTeams.py:146`, `InstatPlayersFp.py:180`, `InstatPlayersGk.py:179`, `InstatGamesPlayersFp.py:193`, `InstatGamesPlayersGk.py:188`, `lib/instat.py:1130` | `self.target.dal.query(...)`: `Model` no tiene atributo `dal` (es `_dal`) y los adaptadores no tienen `query` (es `execute`). `AttributeError` en `remove_task`, es decir, en las acciones `rebulk` y `remove` de siete pipelines, y en `save_game()` / `remove_game()`. `CatapultSessions.py:181` lo hace bien con `self.target.execute(...)`. | E | Abierto |
| FUT-07 | Alta | `mtpy/lib/instat.py:1409-1411`, `:1415-1417`, `:1448` | `groupby(...)['a', 'b', …]` con varias columnas sin lista: `ValueError` en pandas ≥ 2 (instalado 2.2.2, que además es la versión fijada). Rompe `build_plays()`. Usar doble corchete. | E | Abierto |
| FUT-08 | Alta | `mtpy/lib/instat.py:1273-1275` | `events_.groupby('split').apply(lambda xs: xs.shift())` devuelve en pandas 2 un índice de dos niveles (`split`, índice original); el `pd.concat(axis=1)` posterior ya no alinea con `events_` y duplica filas (con 3 filas de prueba salen 6). `build_events()` produciría eventos corruptos **sin lanzar error**. Sustituir por `groupby('split').shift(n)`. | E | Abierto |
| FW-01 | Alta | `mtpy/core/worker.py:37`, `:63` | `Worker` usa `self.app.qs`, que nadie registra (la clase `SQS` existe en `core/services/aws.py`). Con `APP_QUEUE` definido, `python worker.py` falla con `AttributeError`; sin cola, termina inmediatamente. | L | Abierto |
| FW-02 | Alta | `mtpy/jobs/Pipeline.py:12-19`; `mtpy/core/worker.py:307` | El job `pipeline` no puede funcionar: sin punto en `select`, `module` no existe (`UnboundLocalError`); con punto, `SequenceJob.run` vuelve a aplicar `to_camel` y busca `football.FootballInstatgames`. Además no reenvía `select`, y construye nombres `grupo.Nombre` cuando los pipelines de este repositorio son planos. **Parcial:** ya no hay `UnboundLocalError` ni doble `to_camel`: `select` debe ser `grupo.pipeline` (si no, `ValueError`) y `SequenceJob` construye `grupo.Nombre` una sola vez. Falta lo que depende de este repositorio: los pipelines son planos (`mtpy/pipelines/<Nombre>.py`), así que ningún `grupo.pipeline` resuelve todavía. | E | Parcial |
| FW-03 | Media | `mtpy/jobs/Update.py:6-13` | La secuencia apunta a pipelines que no existen aquí (`ancla`: `stripe_*`; `meteo`: `aemet_station_daily`). `python job.py update` falla en el primero. Resto del monorepo. | L | Abierto |

## 4. Riesgo de pérdida o corrupción de datos

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| DAT-01 | Crítica | `mtpy/core/worker.py:918-947`; `mtpy/core/data.py:1607-1608`, `:1839`, `:2417-2418` | `insert_task` hace `self.target.create().insert()`. `create()` tiene `replace=True` por defecto y ejecuta `DROP TABLE IF EXISTS … CASCADE` + `CREATE TABLE`. Con área de *stage* activa, `insert_task` solo escribe el fichero de stage si recibe `stage=True`, y `pipeline.py` no permite pasarlo; `Model.insert()` no encuentra fichero y devuelve 0. Simulado con un adaptador falso y 2 filas en el pipeline: sentencias emitidas `DROP TABLE IF EXISTS football.demo CASCADE`, `CREATE TABLE …`; filas cargadas: 0. Afecta a la acción `bulk` de ocho de los nueve pipelines (todos menos `InstatGamesEvents`, que no usa `insert`), y `bulk` es además la acción por defecto (FW-13). Arreglo: que `insert_task` no recree la tabla (crear solo si no existe), que escriba el stage por defecto, y que `bulk` por chunk sea «borrar el chunk e insertar». **Sigue abierto:** la sincronización no lo corrige; `insert_task` conserva `self.target.create().insert()` (`mtpy/core/worker.py:939`, y `:959` en `query_insert_task`). | E | Abierto |
| DAT-02 | Alta | `mtpy/core/data.py:430`, `:432-437` | `stage` vale `True` siempre que `stage_dir` no sea `None`, y `config.json` sustituye una variable ausente por cadena vacía; con `DB_STAGE_DIR` vacío el stage sigue «activo», con una ruta que empieza por `/`. Comprobar con `not is_empty(...)`. | E | Abierto |
| DAT-03 | Alta | `mtpy/core/data.py:1515-1530` | El `upsert` por stage hace clon → carga → `DELETE` → `INSERT` → `DROP` en llamadas separadas, cada una con su propia conexión y sin transacción. Si falla el `INSERT`, las filas borradas no vuelven. Envolver en `begin()` / `commit()`, o usar `INSERT … ON CONFLICT`. | L | Abierto |
| DAT-04 | Alta | `mtpy/core/worker.py` (acción `rebulk`) | `rebulk` es `remove` seguido de `upsert`, sin transacción común: si la carga falla después del borrado, el chunk queda vacío. | L | Abierto |
| DAT-05 | Alta | `mtpy/core/data.py:1007-1016` | `build_insert_query` genera los valores como texto. Escapa `'` como `\'`, que PostgreSQL no admite con cadenas estándar: `('1', 'N\'Golo', NULL)` es SQL inválido (por eso `InstatPlayersFp` quita los apóstrofos de los nombres). Convierte en `NULL` los textos literales `None`, `nan`, `<NA>` y `NaT`. Es inyección SQL en potencia con cualquier dato externo. Usar parámetros enlazados o `COPY`. **Parcial:** PostgreSQL y Redshift doblan ahora la comilla (`quote_escape = "''"`; sale `'N''Golo'`, cubierto en `tests/test_dal_unit.py`). El SQL se sigue construyendo como texto y los literales `None`, `nan`, `<NA>` y `NaT` siguen pasando a `NULL`. | E | Parcial |
| DAT-06 | Media | `mtpy/core/data.py:1437-1438` | `insert()` hace `TRUNCATE` por defecto antes de insertar; combinado con DAT-01, una carga parcial sustituye a la tabla entera. | L | Abierto |
| DAT-07 | Media | `mtpy/core/utils/helpers.py:347` (`format_data`) | Elimina sin avisar las columnas que no están en `meta` y añade al DataFrame del llamante las que faltan. Un error tipográfico en un nombre de columna hace desaparecer el dato. Registrar al menos un aviso con las columnas descartadas. | L | Abierto |
| DAT-08 | Media | `mtpy/core/data.py:3031-3032` | `Model.format_data(relations=…)` añade claves `relación__columna` a `self.meta` de la instancia. Un `create()` o `insert()` posterior con esa misma instancia incluiría columnas que no existen. Comprobado: `meta` pasa de `['id','rel_id']` a `['id','rel_id','r__name']`. | E | Abierto |
| DAT-09 | Media | `mtpy/core/data.py:2197-2200`, `:2230-2233` | `get_results()` y `get_row()` modifican el diccionario `query` del llamante (le añaden `columns` y `sort`). Reutilizar el mismo diccionario en dos modelos da consultas equivocadas. | L | Abierto |
| DAT-10 | Media | `mtpy/core/dal/PostgreSQL.py:359` | `vacuum()` ejecuta `VACUUM (FULL, ANALYZE)`, que reescribe la tabla con bloqueo exclusivo. Para mantenimiento rutinario basta `VACUUM (ANALYZE)`. | L | Abierto |
| DAT-11 | Media | `mtpy/models/football.py:950`, `:1245` | `df['xga'] = (df['xg'] + df['xa']).round()` redondea a entero; el resto de métricas usa `.round(2)`. Un jugador con xG 0,30 y xA 0,15 queda con xGA 0. Probable errata. | L | Abierto |
| DAT-12 | Baja | `CatapultSessions.py:87` y seis pipelines de Instat (`:82`–`:109`) | Las columnas se asignan por posición (`df.columns = self.source.meta.keys()`). Si el proveedor añade o reordena una columna, los datos se desplazan sin error. Validar al menos el número de columnas y las cabeceras conocidas. | L | Abierto |
| DAT-13 | Baja | `CatapultSessions.py:67` | La expresión de `get_chunks()` exige nivel numérico y jornada de dos dígitos. En `files/catapult` hay ficheros que no encajan (jornada de un dígito, nivel con letra, entre ellos el más reciente de 25-26) y se omiten sin aviso. | E | Abierto |

## 5. Hallazgos por módulo

### 5.1 Arranque, contenedor de servicios, API y jobs

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| FW-04 | Media | `mtpy/core/app.py:26-28` | `App.__getattr__` devuelve `None` para cualquier nombre no registrado. Un servicio ausente o mal escrito no falla donde se pide sino más tarde, como error de `NoneType` (así se manifiestan FUT-03 y FW-01). Lanzar `AttributeError`. | E | Abierto |
| FW-05 | Media | `mtpy/core/app.py:34-39`, `:47-60` | `App.set()` invoca cualquier valor invocable y trata las cadenas como nombres de clase: `class_exists` hace `hasattr(parts[0], parts[1])` sobre una **cadena**, así que `app.set('x', 'abc.upper')` guarda `'ABC'`, y `app.set('x', 'Config')` guarda una instancia de `Config`. Guardar el valor tal cual y ofrecer un método aparte para factorías. | E | Abierto |
| FW-06 | Media | `mtpy/mtpy.py:46-49` | La sustitución de `${VAR}` se hace sobre el texto JSON. Una contraseña con comillas dobles o barra invertida rompe el `json.loads` o altera el valor. Cargar el JSON primero y sustituir sobre los valores. | L | Abierto |
| FW-07 | Media | `mtpy/core/api.py:77-78` | Cada petición guarda `request` y `response` en el singleton `App`. Con peticiones concurrentes en un mismo proceso (gunicorn con workers asíncronos) una petición puede leer o responder con los objetos de otra. Pasarlos como argumento. **Parcial:** siguen guardándose en el singleton (`:77-78`), pero el controlador los copia al construirse (`:640-641`) y el test de dos peticiones entrelazadas (`test_concurrent_requests_keep_their_own_params`) pasa. El riesgo queda para el código que lea `app.request` después de ceder el control. | L | Parcial |
| FW-08 | Baja | `mtpy/core/api.py:130` | `Response.status_codes[content]` lanza `KeyError` con códigos no mapeados. No hay captura general de excepciones que devuelva un 500. El ámbito `lifespan` de ASGI no está contemplado (al arrancar, uvicorn avisa `ASGI 'lifespan' protocol appears unsupported` y continúa). **Resuelto:** un estado desconocido o una excepción devuelven 500 y el ámbito `lifespan` se atiende (`tests/test_api_asgi.py`). | L | Resuelto |
| FW-09 | Baja | `mtpy/core/worker.py:261` | `SequenceJob.__init__` comprueba `type(self) is Job` en vez de `SequenceJob`: la clase abstracta se puede instanciar. | L | Abierto |
| FW-10 | Media | `mtpy/core/worker.py:222-238` | El `except` captura cualquier excepción, la registra, avisa y hace `return`: el proceso termina con código de salida 0 aunque un pipeline haya fallado, y los grupos siguientes de la secuencia no se ejecutan. Un planificador externo no puede distinguir el fallo. **Resuelto:** el fallo de un pipeline acaba en `RuntimeError` al final de la secuencia (o la corta en el primero con `stop_on_error`), y `job.py` y `pipeline.py` terminan con código de salida 1 (`tests/test_worker_unit.py`, `tests/test_launchers.py`). | L | Resuelto |
| FW-11 | Media | `mtpy/core/worker.py:955,959,1002,1006` | `query_insert_task` y `query_upsert_task` leen `self.query`, pero el atributo es `self._query` y no hay propiedad pública: `AttributeError`. | E | Abierto |
| FW-12 | Baja | `mtpy/core/worker.py:491`, `:867`; `mtpy/core/utils/dates.py:550` | `(fin - inicio).seconds` descarta los días; una ejecución de más de 24 h mostraría una duración menor. Usar `total_seconds()`. | L | Abierto |
| FW-13 | Baja | `mtpy/core/worker.py:871`, `:875` | El mensaje final imprime el parámetro `action` (puede ser `None` o inválido) en vez de `self._action`, que es la acción realmente ejecutada. Relacionado: una acción desconocida u omitida no da error, se ejecuta la primera de `pipes` (`:749`), que en los nueve pipelines es `bulk`. Con DAT-01, **una errata en el nombre de la acción borra la tabla**. | L | Abierto |
| FW-14 | Baja | `mtpy/mtpy.py:16` | `warnings.filterwarnings('ignore')` global: oculta los avisos de deprecación de pandas y numpy que anuncian precisamente fallos como FUT-07. **Resuelto:** el filtro global ya no existe, y `pytest.ini` convierte los `FutureWarning` en error. | L | Resuelto |
| FW-15 | Baja | `mtpy/mtpy.py:6-13` | El arranque importa scikit-learn, statsmodels, scipy e IPython a través de `helpers.py`. Cada worker de gunicorn (4) carga toda la pila científica para servir una ruta. **Parcial:** `helpers.py`, `dates.py` y `dataviz.py` importan ya de forma perezosa lo más pesado: al arrancar la API no se cargan scikit-learn ni statsmodels (comprobado en un intérprete nuevo). Siguen cargándose scipy, IPython y PIL. | L | Parcial |
| FW-16 | Baja | `mtpy/learners/__init__.py`, `mtpy/controllers/Index.py`, `mtpy/jobs/Test.py` | Registro `learners` sin ninguna clase; una única ruta de API de prueba; un job de prueba. | L | Abierto |

### 5.2 Capa de datos

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| DB-01 | Baja | `mtpy/core/data.py:529-541` | **Corregido respecto a la primera versión de esta auditoría**, que lo daba por roto con SQLAlchemy 2.0 (severidad Alta, deducido por lectura). No lo está: `_execute_client` ya envuelve el SQL en `text()` (`:529`) y `elections-model` ejecuta este mismo adaptador con 2.0.36. Lo que queda es `connection.execute(query, **kwargs)` (`:534`, `:539`, `:541`): la 2.0 no admite parámetros como argumentos con nombre y lanza `TypeError` si llega alguno (reproducido con SQLite en memoria). Hoy no ocurre, porque las llamadas de este repositorio solo pasan `autocommit`, que el método consume antes. Pasar los parámetros como diccionario. | E | Abierto |
| DB-02 | Media | `mtpy/core/data.py:173-200` | `DBAdapter.create` está declarado `@classmethod def create(adapter, params, database)`: el primer argumento es la clase, así que la llamada documentada falla con `TypeError`. Además `SQLAdapter.create(table, meta, …)` lo oculta con otra firma. | E | Abierto |
| DB-03 | Media | `mtpy/core/data.py:678-707` | Las versiones base de `execute_load` y `execute_unload` aceptan `(query, **kwargs)` pero se llaman con `(query, path)`: `TypeError` en cualquier adaptador que no las redefina (MySQL, BigQuery). PostgreSQL y Redshift sí las redefinen. | E | Abierto |
| DB-04 | Media | `mtpy/core/dal/PostgreSQL.py:208` | `build_unload_query` genera `COPY ('SELECT 1 AS a') TO STDOUT WITH (…)`: la consulta va entre comillas, SQL inválido. Debe ir entre paréntesis sin comillas. | E | Abierto |
| DB-05 | Media | `mtpy/core/dal/PostgreSQL.py:88`; `mtpy/core/io.py:361` | `execute_unload` pasa bytes a `fs.write()`, que hace `io.StringIO(df)` → `TypeError`. La descarga a fichero (`unload_task`) no puede funcionar. **Resuelto:** `FileSystem.write` acepta bytes, texto y `None`; comprobado escribiendo los tres. | E | Resuelto |
| DB-06 | Media | `mtpy/core/dal/PostgreSQL.py:329`, `:337` | `assure_autokeys` filtra por `n.nspname = '{schema}'`; con una tabla sin esquema `get_table_parts` devuelve `(None, 't')` y se busca el esquema `'None'`. Además devuelve `None` en lugar de `self` cuando no hay secuencias, rompiendo el encadenado. | E | Abierto |
| DB-07 | Media | `mtpy/core/data.py:708-729` | `table_exists('football.tabla')` pasa el nombre con esquema a `inspect().has_table()`, que espera el esquema en un argumento aparte: devuelve `False` para tablas que existen. **Parcial:** hay un `Model.table_exists()` nuevo (`:2710`) que separa esquema y tabla y consulta el listado del esquema; el del adaptador sigue igual. | L | Parcial |
| DB-08 | Media | `mtpy/core/data.py:146-156`; `mtpy/core/services/pushover.py:29-32` | `raise r.raise_for_status()`: con 4xx/5xx funciona por casualidad (la excepción salta dentro), pero con un 2xx distinto de 200 `raise_for_status()` devuelve `None` y se ejecuta `raise None` → `TypeError: exceptions must derive from BaseException`. Las peticiones no llevan `timeout`. | E | Abierto |
| DB-09 | Baja | `mtpy/core/data.py:2331-2393` | `Model.get_results_staged` es código muerto con tres errores: `self.unload(self.table, query, …)` (argumento de más), `self._meta` (no existe) y `self._dal.stage_clean` (no existe). | L | Abierto |
| DB-10 | Baja | `mtpy/core/data.py:672-675` | `execute()` desconecta en el `finally` antes de que el llamante lea el resultado; funciona solo porque el driver ya lo tiene en memoria. Frágil ante cursores de servidor. | L | Abierto |
| DB-11 | Baja | `mtpy/core/dal/PostgreSQL.py:168` | `int(self.get_version().split('.')[0])` depende del formato de la cadena de versión y hace una consulta extra en cada carga. | L | Abierto |
| DB-12 | Baja | `mtpy/core/dal/BigQuery.py:11` | `quote = ''` hace que `self.quote in col` sea siempre cierto en el constructor de consultas (`data.py:1092`): las columnas nunca se cualifican. | L | Abierto |
| DB-13 | Baja | `mtpy/core/data.py:1012` | Construcción de `INSERT` fila a fila con `iterrows()`: lenta con tablas grandes. | L | Abierto |
| DB-14 | Media | `mtpy/core/data.py:1075-1137`; `mtpy/lib/utils.py:46-129` | Todas las consultas se montan con `str.format` y los filtros son fragmentos de SQL en texto (`"t.name = '{}'".format(name)`). Un nombre de equipo con apóstrofo rompe la consulta. | L | Abierto |

### 5.3 Entrada y salida de ficheros

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| IO-01 | Media | `mtpy/core/io.py:300` | `read()` abre en modo binario y pasa `encoding=`: `ValueError: binary mode doesn't take an encoding argument` al leer gzip o Excel indicando codificación. **Resuelto:** en modo binario ya no se pasa `encoding`; comprobado leyendo un CSV gzip con `encoding='utf-8'`. | E | Resuelto |
| IO-02 | Media | `mtpy/core/io.py:361` | `write()` sin formato hace `io.StringIO(df)`: `TypeError` si recibe bytes (ver DB-05). **Resuelto** (ver DB-05). | E | Resuelto |
| IO-03 | Media | `mtpy/core/io.py:542`, `:570`, `:592` | `read_url` usa `verify=False` en las tres peticiones: desactiva la validación de certificados. | L | Abierto |
| IO-04 | Baja | `mtpy/core/io.py:547`, `:630` | `read_url` falla si el servidor no envía `Content-Length`, y hace `re.match(..., None)` si no envía `Content-Type`. No tiene rama para Excel. | L | Abierto |
| IO-05 | Baja | `mtpy/core/io.py:8` | Importa `PIL` en el arranque; `Pillow` no está en `requirements.txt`. **Resuelto:** `Pillow` está fijado en `requirements.txt`. El import en el arranque sigue (FW-15). | E | Resuelto |

### 5.4 Utilidades (`mtpy/core/utils`)

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| UT-01 | Media | `mtpy/core/utils/helpers.py:1231`, `:1251` | `is_empty(0)` devuelve `True`, y por tanto `is_numeric(0)` devuelve `False`. Cualquier comprobación de «vacío» sobre un entero trata el cero como ausente. | E | Abierto |
| UT-02 | Media | `mtpy/core/utils/helpers.py:564` | `format_data_obj` hace `d.fillna([])`: `TypeError: "value" parameter must be a scalar or dict`. Afecta a las columnas de tipo `obj` con valor por defecto lista. | E | Abierto |
| UT-03 | Media | `mtpy/core/utils/helpers.py:1024` | `get_kde(outliers='remove')` sin pesos lanza `TypeError`. | E | Abierto |
| UT-04 | Media | `mtpy/core/utils/helpers.py:1642` | `inverse_scale_data` devuelve una tupla `(datos, escalador)` en la salida temprana y un DataFrame en el resto. | E | Abierto |
| UT-05 | Media | `mtpy/core/utils/dates.py:548-550` | `strfdelta` usa `dt_from`, que no está definido en esa rama: `UnboundLocalError` con entrada de tipo fecha o texto. | E | Abierto |
| UT-06 | Baja | `mtpy/core/utils/helpers.py:45` | `alarm()` construye el objeto `Audio` pero no lo muestra: no suena. | L | Abierto |
| UT-07 | Baja | `mtpy/core/utils/helpers.py:110`, `:645` | `datetime.utcnow()` está en desuso desde Python 3.12. | L | Abierto |
| UT-08 | Baja | `mtpy/core/utils/helpers.py:1731` | `apply_agg_func` sin `window` falla cuando la función devuelve un escalar. | L | Abierto |
| UT-09 | Baja | varios | Imports sin usar detectados con pyflakes: `PostgreSQL.py:1-2` (`glob`, `gzip`), `MySQL.py` (`Self`), `dataviz.py:14`, `nlp.py:11`, `s3.py:1`. `nlp.py` no se puede importar (falta `pyenchant`). Tras la sincronización `gzip` sí se usa en `PostgreSQL.py`; `glob` sigue sobrando. | E | Abierto |

Las filas siguientes proceden de la revisión delegada de `dates.py`, `strings.py`, `stat.py`, `learning.py` y `nlp.py`. El código de fútbol solo usa de ellos `strings.to_camel` y, a través de `dataviz` y `worker`, parte de `dates` y `stat`. Los cuadernos llaman además a `LocalKernelEstimator`, `plot_scatter(show_reg=True)`, `feature_correlations`, `feature_regression`, `feature_vif` y `sfs` (`InstatEventsGameMom`, `InstatGamesTeamsML`, `CatapultTeamSessions`). El resto son funciones sin llamadas en este repositorio: la severidad describe el fallo, no su urgencia.

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| UT-10 | Alta | `mtpy/core/utils/stat.py:284-291` | Con el ancho de banda indicado por nombre (`bw='isj'`, el valor por defecto), `np.repeat('isj', k)` crea una matriz de texto de 3 caracteres y el ancho calculado se guarda truncado (`0.357273` → `0.3`; `0.036821` → `0.0`). `LocalKernelEstimator(x, y)` con valores por defecto devolvió `NaN` en los 200 puntos de la prueba. Es también la ruta de `ts_fitreg(reg_type='lk')`. `InstatEventsGameMom.ipynb` usa esta clase: si no pasa un `bw` numérico, obtiene `NaN`. Calcular el ancho antes de construir la matriz. **Resuelto:** el ancho se calcula antes de montar la matriz y `LocalKernelEstimator(x, y)` con valores por defecto ya no devuelve `NaN` (`test_kernel_bandwidth_not_truncated`). | E/R | Resuelto |
| UT-11 | Alta | `stat.py:948-957`, `:1128-1137` | `index.set_levels(…)` recibe valores por fila donde se esperan niveles únicos y ordenados: con fechas desordenadas, las predicciones se asignan a fechas equivocadas sin error; con fechas duplicadas lanza `ValueError`. | R | Abierto |
| UT-12 | Alta | `stat.py:962`, `:1142`; `dates.py:693`, `:803`, `:865-868` | Series semanales: `datetime64[W]` de numpy ancla las semanas en jueves, `ts_from_delta` devuelve jueves y el `resample('W-MON').asfreq()` posterior no encuentra filas. `ts_fitreg` y `LeastSquaresEstimator.predict` devuelven todo `NaN`. El mismo `asfreq` rellena con `NaN` las series irregulares (30 observaciones → 182 filas, 152 vacías). | R | Abierto |
| UT-13 | Alta | `stat.py:162-164`, `:166-169` | `Stat.quantile` y `median` con `NaN` en los datos: el orden se calcula sobre los datos filtrados y se aplica a los no filtrados. `Stat([nan, 5, 1, 3, 2]).median()` devuelve 2,0; lo correcto es 2,5. Con pesos no uniformes, `quantile(1.0)` puede lanzar `IndexError`. **Resuelto:** `Stat([nan, 5, 1, 3, 2]).median()` da 2,5 (`test_quantile_matches_numpy_and_handles_nan`). | E/R | Resuelto |
| UT-14 | Alta | `dates.py:647`, `:699` | `ts_diff` con el `axis=-1` por defecto devuelve una matriz vacía con entrada 1-D y lanza `ValueError` con una `Series`. Con `axis` explícito funciona. | E/R | Abierto |
| UT-15 | Alta | `dates.py:934-942` | `ts_add_delta(x, 1, 'week')` suma 7 semanas: `np.timedelta64(1, 'W')` ya son semanas y después se multiplica por 7 (2021-01-31 → 2021-03-21). Con `'quarter'` lanza `TypeError` antes de llegar al ajuste. | E/R | Abierto |
| UT-16 | Alta | `dates.py:1132-1133`, `:1192-1193` | `n_add = ds.min() + 1` tiene el signo invertido (debe ser `1 - ds.min()`): una serie con mínimo −30 pasa a mínimo −59 en lugar de a 1. `ts_trend(model='multiplicative')` devuelve `NaN`, oculto por el `except Exception` de `:1142`, y `ts_momentum` da un valor erróneo. | E/R | Abierto |
| UT-17 | Alta | `dates.py:1358` | `ts_benchmark` alinea cada año por posición de fila, no por fecha: con un primer año incompleto o una fecha ausente, la columna de ese año queda desplazada. | R | Abierto |
| UT-18 | Alta | `dates.py:633-635` | `ts_resample` hace `resample('D').asfreq()` antes de agregar: descarta las filas intradía (valores 0 a 5 cada 8 horas, suma diaria → `[0, 3]` en lugar de `[3, 12]`) y falla con marcas de tiempo duplicadas. | R | Abierto |
| UT-19 | Alta | `mtpy/core/utils/strings.py:37`, `:66` | `process(text, tasks=[…])` lanza siempre `TypeError: 'str' object is not callable`: el parámetro `split` oculta la función `split` del módulo. Renombrar el parámetro. | E | Abierto |
| UT-20 | Alta | `mtpy/core/utils/learning.py:205-207`, `:242-244`; `dataviz.py:3921-3923`, `:4516-4518` | Tras `y = x[y]`, `x.drop(columns=[y])` recibe la `Series` en lugar del nombre: `KeyError` al pasar la variable objetivo como nombre de columna en `feature_stat_test`, `feature_regression`, `plot_feature_rank` y `print_feature_split`. Guardar el nombre antes de reasignar `y`. | E/R | Abierto |
| UT-21 | Alta | `learning.py:190`, `:223` | `feature_correlations(X, y)` con `y` como lista o `ndarray` asigna por índice y no por posición: con índice de texto da todo `NaN`, y con un índice reordenado, correlaciones erróneas (0,083 frente a 0,848). | R | Abierto |
| UT-22 | Media | `learning.py:52`, `:339`, `:379-392` | Solo con las versiones instaladas: `TSNE(n_iter=…)` (ahora `max_iter`) y `cross_validate(fit_params=…)` lanzan `TypeError` en scikit-learn 1.8, y `sfs()` falla porque mlxtend 0.21.0 usa `np.NINF`, eliminado en numpy 2. `InstatGamesTeamsML.ipynb` llama a `sfs`. | E/R | Abierto |
| UT-23 | Media | `learning.py:346`, `:385-387` | `sfs()` usa por defecto `cv=None`, que en mlxtend significa **sin validación cruzada**: las variables se eligen con la puntuación de entrenamiento. `n_jobs=-1` está fijo e ignora el argumento. | L | Abierto |
| UT-24 | Media | `learning.py:291` | `feature_vif` calcula el VIF sin columna constante y da valores inflados (11.102 frente a 405,8 en la prueba). Lo usa `InstatGamesTeamsML.ipynb`. | R | Abierto |
| UT-25 | Media | `stat.py:183-188`, `:203-208` | `conf` y `conf_mean` con `alpha ≥ 1` (múltiplos de sigma) usan `erf(a/√2)` en lugar de `(1 + erf)/2`: el intervalo de «2 sigmas» cubre el 90,6 % y no el 95,4 %. **Resuelto:** `conf(2)` da ±1,99 σ sobre una normal (`test_conf_with_multiples_of_sigma`). | R | Resuelto |
| UT-26 | Media | `stat.py:614-627`, `:737` | `predict()` sin argumento falla en cualquier modelo de serie temporal (`ValueError`), y con él `LocalKernelEstimator.r2_score`. **Resuelto:** `predict()` sin argumento funciona con índice temporal (`test_estimator_predict_without_points_on_time_index`). | R | Resuelto |
| UT-27 | Media | `stat.py:1297-1306`, `:1206-1208` | La salida de `KernelDensityEstimator` no es una densidad: en 1-D falta el factor `1/√(2π)` (integra 2,49) y en 2-D integra `2π·hx·hy`. | R | Abierto |
| UT-28 | Media | `stat.py:102-134`, `:1215-1249` | Tratamiento de atípicos: `'group'` sustituye los atípicos bajos por el máximo (−50 pasa a +1,80); `'remove'` con `NaN` lanza `ValueError`; en `KernelDensityEstimator`, `'remove'` lanza `IndexError` y `'group'` no hace nada. **Parcial:** corregidos `'group'` en `Stat` (recorta las dos colas; `test_winsorize_group_clips_both_tails`) y `'remove'` y `'group'` en `KernelDensityEstimator`. `Stat(..., outliers='remove')` con `NaN` sigue lanzando `ValueError`. | R | Parcial |
| UT-29 | Media | `stat.py:86-95`, `:108`, `:251`, `:287-290`, `:609-612` | Los pesos del llamante se modifican en sitio cuando llegan como `Series` (con numpy 2, `np.array(Series)` devuelve una vista), y los pesos enteros lanzan `ValueError` o `UFuncTypeError`. **Parcial:** `Stat` copia los pesos y admite enteros (`test_stat_does_not_mutate_the_callers_weights`). `LeastSquaresEstimator` y `LocalKernelEstimator` siguen modificando la `Series` de pesos del llamante, y los pesos enteros en `LeastSquaresEstimator` siguen lanzando `UFuncTypeError`. | R | Parcial |
| UT-30 | Media | `dates.py:46-57` | Las frecuencias de minuto y trimestre se traducen a `'min'` y `'Q'`, que no son unidades de numpy: `ts_diff`, `ts_to_delta`, `ts_from_delta`, `ts_add_delta` y `ts_fitreg` lanzan `TypeError`, también cuando la frecuencia se infiere sola. | R | Abierto |
| UT-31 | Media | `dates.py:161`, `:327-330`, `:350-355` | Un `Delta` construido sin sus siete campos no se puede usar (`AttributeError: … 'years'`). `Freq.parse('Minute')` devuelve `MONTH`, y `'sum'` o `'season'` devuelven `SECOND`. | R | Abierto |
| UT-32 | Media | `strings.py:515`, `:725`, `:817-820`, `:447-451`, `:899-907` | Las expresiones regulares de limpieza se comen texto normal: `remove_urls` borra `3.50` y `file.txt`; `remove_emoticons` convierte `Result:Draw at 8pm` en `Resultraw at m`; `fix_punctuation` convierte `18:45` en `18: 45`; `limit_charseq` reduce `10000000` a `1000`. Las dos primeras están en la lista de tareas por defecto de `nlp.text_process`. | E/R | Abierto |
| UT-33 | Media | `strings.py:693` | `remove_emojis(text, delimiters=…)` no hace nada salvo que se pase también `lang`. | R | Abierto |
| UT-34 | Media | `mtpy/core/utils/nlp.py:316-324`, `:220` | `text_process_spellcheck` sustituye cada palabra mal escrita por la **primera letra** de la sugerencia. `detect_key_phrases(clean_pos=True)` usa `np.in1d`, que ya no existe en numpy 2. El módulo no se puede importar aquí (LEG-03). **Parcial:** `np.in1d` ya es `np.isin`. El fallo de `text_process_spellcheck` sigue. | L | Parcial |
| UT-35 | Baja | `dates.py`, `stat.py`, `learning.py`, `strings.py`, `nlp.py` | Unos 40 defectos menores en casos límite: desbordamiento de mes en `ts_add_delta` (31 de enero + 1 mes = 3 de marzo), `ts_impute`, `ts_scale_to_max`, índices con zona horaria, grados de libertad y R² ponderado en `stat.py`, `fix_contractions` (`'Man U'` → `'Man YOU'`), `to_slug` (`'Ødegaard'` → `'degaard'`) y ejemplos de docstring que no dan la salida documentada. Lista completa en [AUDIT-detalle.md](AUDIT-detalle.md), sección 2. **Parcial:** corregidos los grados de libertad, el R² ponderado, la ventana local con pocos datos y `fillna(method=)`; el resto sigue (anexo, sección 2.1). | R | Parcial |

#### Gráficos (`mtpy/core/utils/dataviz.py`)

`dataviz.py` (5.137 líneas) es la base de todos los gráficos de `lib/utils.py` y de los cuadernos, donde `print_df` aparece 71 veces, `plot_scatter` 32 y `plot_series` 16. La revisión delegada leyó el fichero entero y ejecutó la mayoría de sus funciones públicas con datos sintéticos. La lista de lo que funciona está en [AUDIT-detalle.md](AUDIT-detalle.md), sección 1.4.

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| VZ-01 | Alta | `dataviz.py:199` | `build_color_cat_map` devuelve un mapa de color **completamente blanco**: pasa colores RGB en escala 0–255 a `LinearSegmentedColormap.from_list`, que espera 0–1. `build_color_cat_map(['blue', 'green', 'red', 'orange'])` da cuatro veces `#ffffff`. Afecta a todo lo que recibe una lista de colores como mapa: `lib/utils.py:746`, `InstatEventsGame.ipynb`, los gradientes de tablas (`:1080`), `plot_heatmap` (`:4267`) y `print_feature_split` (`:4567`). Dividir entre 255. | E/R | Abierto |
| VZ-02 | Alta | `dataviz.py:607` | `parse_col_params` hace `col.startswith(c)`. Con columnas de nombre no textual (`plot_series(pd.Series([1., 2., 3.]))`) lanza `AttributeError`. Y la coincidencia por prefijo mezcla parámetros entre columnas: con `xg` y `xga`, el `agg` de `xg` se aplica también a `xga` al calcular los límites. Comparar por igualdad. | E/R | Abierto |
| VZ-03 | Alta | `dataviz.py:516-521`, `:564` | `get_params` interpreta toda lista como «un valor por serie»: `plot_series(s, ylim=[0, 10])` lanza `TypeError`, mientras que con una tupla (`ylim=(0, 10)`) funciona. `agg=['sum', 30]` usa en silencio la ventana por defecto. | E/R | Abierto |
| VZ-04 | Alta | `dataviz.py:1334`, `:1338-1339`, `:1347` | `plot_series` con `disp='split'` o `kind='top'` solo funciona con índice numérico (`TypeError` con fechas o texto; `lib/utils.py` lo esquiva renombrando el índice). Con `NaN`, las barras apiladas y las anotaciones fallan por longitudes distintas. | R | Abierto |
| VZ-05 | Alta | `dataviz.py:1571-1577`, `:3150` | `plot_series_ci` y `plot_sfs` pasan los parámetros de columna en un diccionario plano que `plot_series` ignora: se pierden color, grosor y límites, y la banda de confianza queda recortada. | R | Abierto |
| VZ-06 | Alta | `dataviz.py:2024-2029`, `:2257-2261` | `plot_kde` fuerza los límites del eje Y a [0, 1] aunque Y sea un eje de datos: `plot_scatter(show_kde=True)` deja los puntos fuera del gráfico. | R | Abierto |
| VZ-07 | Alta | `dataviz.py:2538`, `:2550` | `plot_corr_dendogram` calcula el enlace con las columnas ordenadas y etiqueta con las columnas sin ordenar: las hojas llevan nombres equivocados. Lo usa un cuaderno. | R | Abierto |
| VZ-08 | Alta | `dataviz.py:2614-2619`, `:2624-2629` | Los límites por defecto de `plot_scatter` multiplican los extremos por 0,95 y 1,05. Con valores negativos o alejados de cero recortan los datos: x de −20 a −1 da límites (−19,9; −0,05). Sumar un margen proporcional al rango. | R | Abierto |
| VZ-09 | Media | `dataviz.py` (`get_params`), `:1208` | Los argumentos desconocidos se descartan sin aviso. En los cuadernos hay 27 apariciones de `quad=True` y 10 de `diag=True` en llamadas a `plot_scatter`, que no hacen nada: los parámetros se llaman `show_quad` y `show_diag` (comprobado: 0 líneas dibujadas frente a 2 y 1). `plot_series` declara `xlim`, `xmin` y `xmax` y no los usa. Lanzar error ante un argumento desconocido. | E/R | Abierto |
| VZ-10 | Media | `dataviz.py:589`, `:591-592`, `:1403-1407` | `ymax = np.min(ymax)` debería ser `max`: con `ymax` 10 y 4 en dos series, el eje se corta en 4. Un `ylim` puesto en una columna que no es la primera se ignora. | R | Abierto |
| VZ-11 | Media | `dataviz.py:2382`, `:3467` | API retirada en pandas 2: `Series.append` en `plot_prevalence(show_any=True)` lanza `AttributeError`, y `df.pivot('day', 'week', 'annot')` posicional en `plot_calmap_year(annot=…)` lanza `TypeError`. **Parcial:** `Series.append` ya es `pd.concat` (`:2382`); el `pivot` posicional sigue en `:3467`. | E/R | Parcial |
| VZ-12 | Media | `dataviz.py:745`, `:760-794`, `:802` | Las tablas y el guardado dependen de `App.fs`: sin `mtpy.run()`, `get_df_styler` y `print_df` fallan con `'NoneType' object has no attribute 'exists'` (FW-04). `save_styler` importa `dataframe_image` (no instalado) incluso para `.xlsx`, captura el fallo y no escribe nada. | E/R | Abierto |
| VZ-13 | Media | `dataviz.py:1036-1061`, `:1083`, `:1094`, `:1101` | `get_df_styler`: con `names` parcial lanza `KeyError`; con cabecera multinivel los formatos se pierden y los gradientes lanzan `KeyError`; `note` se inserta como atributo HTML de la tabla y nunca se muestra. | R | Abierto |
| VZ-14 | Media | `dataviz.py:301-307` | `build_color_div_map` ordena mal los colores: la mitad derecha del mapa divergente no es monótona. Lo usa `InstatEventsGame.ipynb`. | R | Abierto |
| VZ-15 | Media | `dataviz.py:2334`, `:2489-2491`, `:2979` | `plot_corr_matrix` con una matriz cuadrada ordena solo las columnas (la diagonal deja de ser 1 y la máscara oculta celdas equivocadas); `plot_scores(abs_val=True)` intercambia los extremos del error en todas las filas; `plot_category(stat='probability')` lanza `ValueError`. | R | Abierto |
| VZ-16 | Media | `dataviz.py:409`, `:1690`, `:2196`, `:4145`, `:4150` | La paleta se trunca a 10 colores: con 11 o más series o clústeres, `KeyError` o `ValueError`. Una etiqueta de ruido (menor que 0) en `plot_clusters_grid` lanza `IndexingError`. | R | Abierto |
| VZ-17 | Media | `dataviz.py:672`, `:720`, `:3358` | Las rejillas se crean con `constrained_layout=True` y después se llama a `tight_layout`: un aviso en general, y `RuntimeError` si alguna celda tiene barra de color. | R | Abierto |
| VZ-18 | Media | `dataviz.py:2395`, `:2499`, `:2990`, `:3073`, `:3283`, `:3860`, `:3993` | Tamaño por defecto `(20, n // 3)`: con menos de 3 filas la figura tiene altura 0 (`LinAlgError`, `ValueError` o una imagen de 34 píxeles de alto). | R | Abierto |
| VZ-19 | Media | `dataviz.py:489`, `:1432-1435`, `:3386-3387`, `:3558-3580` | Ejes y escalas: `get_scale_range` aplica `ceil` al mínimo y el eje empieza por encima de los datos; las etiquetas de las marcas se fijan con 2 decimales (de 0,0005 a 0,0045 salen todas como `0`); un `vmin=0` explícito se ignora en los mapas de calendario, donde cada año usa su propia escala de color con una barra común. | R | Abierto |
| VZ-20 | Baja | `dataviz.py:63-64`, `:663-664`, `:733-736` | Efectos globales: `create_figure(n=…)` y `plot_figure` llaman a `plt.close('all')`, que cierra también las figuras del llamante; al importar el módulo, `font.size` pasa a 12. | R | Abierto |
| VZ-21 | Baja | `dataviz.py` | Unos 30 casos menores y deprecaciones (`Index.is_numeric`, `applymap`, `plt.cm.get_cmap`). Lista completa en [AUDIT-detalle.md](AUDIT-detalle.md), sección 1. Tras la sincronización `applymap` ya es `DataFrame.map`. | R | Abierto |

### 5.5 Servicios (`mtpy/core/services`)

El arranque solo usa `aws.py` (manejador de registros de CloudWatch; contiene también la clase `SQS` que necesitaría el worker), `s3.py` y `pushover.py`. El resto no lo usa el código de fútbol (ver LEG-01).

Las filas SV-04 a SV-09 afectan a esa ruta en uso, aunque las cuatro de AWS solo se activan si se definen `CWL_GROUP` o `S3_BUCKET`. De SV-10 en adelante son módulos y adaptadores sin ninguna referencia en este repositorio: solo importan si se decide conservarlos (D-2). Proceden de la revisión delegada, hecha con clientes simulados y la red bloqueada.

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| SV-01 | Baja | `mtpy/core/services/simplecast.py:94`, `:97` | Clave `'type'` duplicada en un diccionario literal: la primera se pierde. | E | Abierto |
| SV-02 | Baja | `mtpy/core/services/s3.py:133` | El método `glob` oculta el módulo `glob` importado en la línea 1. | E | Abierto |
| SV-03 | Baja | `facebook.py`, `google.py`, `sendgrid.py`, `stripe.py`, `dal/Salesforce.py` | No se pueden importar en el entorno actual (faltan sus SDK). | E | Abierto |
| SV-04 | Alta | `mtpy/core/services/aws.py:146-157` | `CloudWatchLogHandler.emit()` llama a `connect()` y `add_stream()` fuera de cualquier `try` y sin `handleError`. Si falla la creación del flujo (grupo inexistente, permisos, región, red), **cada** `app.logger.info()` o `error()` lanza una excepción al llamante, y se reintenta en cada registro. En `worker.py:233`, el `logger.error(e)` de dentro del `except` enmascara el error original. **Resuelto:** todo `emit()` va dentro de un `try` que termina en `handleError`; un fallo de CloudWatch ya no llega a quien registra (`tests/test_aws_unit.py`). | R | Resuelto |
| SV-05 | Alta | `aws.py:98`, `:134`; `deploy/docker/supervisord.conf:31` | El nombre del flujo es una marca de tiempo con resolución de segundos más el nombre del logger, sin PID ni host. Los procesos que arrancan en el mismo segundo (los 4 workers de gunicorn) calculan el mismo nombre, y el que llega segundo ya no puede registrar nada (SV-04). Añadir PID o un identificador único. | R | Abierto |
| SV-06 | Media | `aws.py:182-189` | Los errores de `put_log_events` se descartan con `except Exception: pass`: los registros se pierden sin aviso. Además hace una llamada HTTPS bloqueante por registro con el cerrojo del manejador tomado. | R | Abierto |
| SV-07 | Media | `aws.py:27-32` y otros siete constructores; `s3.py:50-54`; `mtpy.py:48` | Las credenciales se pasan siempre de forma explícita y una variable ausente se convierte en `''`: resultan credenciales estáticas vacías en lugar de la cadena por defecto de AWS (roles de instancia, `AWS_ACCESS_KEY_ID`). Con la región vacía, `ValueError: Invalid endpoint` en el primer registro. Pasar `None` cuando el valor esté vacío. **Parcial:** clave y secreto vacíos pasan como `None`, es decir, la cadena de credenciales por defecto de AWS (`tests/test_aws_unit.py`, `tests/test_s3_unit.py`). La región vacía se sigue pasando tal cual. | R | Parcial |
| SV-08 | Media | `mtpy/core/services/s3.py:47-64`, `:114-123`; `mtpy/core/io.py:430-453` | `S3` no se comporta como `FileSystem`, y el código de fútbol asume disco local. Devuelve rutas `bucket/clave` sin esquema, mientras `CatapultSessions.py:74-77` lee con `pd.read_csv(f'{app.fspath}/{path}')`. `listdir()` sin argumento lista `bucket/None` y devuelve `[]`. El `save_image` heredado guarda en disco local y nunca en S3. s3fs 0.4.2 conserva los listados en caché toda la vida del proceso, así que `exists` y `listdir` quedan obsoletos si otro proceso escribe. Con `S3_BUCKET` definido, los pipelines no pueden funcionar. **Parcial:** la caché de listados está desactivada (`use_listings_cache=False`, `s3.py:53`). El resto sigue igual. | R | Parcial |
| SV-09 | Media | `mtpy/core/services/pushover.py:29`; `mtpy/core/worker.py:206-232` | `Job.alert` envía a Pushover sin `timeout`: si el servicio no responde, el final del job queda bloqueado (ver DB-08). **Parcial:** `Job.alert` ya no propaga un fallo de Pushover y recorta el mensaje; la petición sigue sin `timeout`. | L | Parcial |
| SV-10 | Media | `aws.py:42-52`, `:54-73` | `SQS.read_messages` borra cada mensaje al recibirlo, antes de ejecutar el job: si el proceso cae, el trabajo se pierde. `get_queue` convierte cualquier error en `None`. Hoy no tiene efecto porque nadie instancia `SQS` (FW-01); hay que resolverlo antes de activar el worker. | L | Abierto |
| SV-11 | Media | `mtpy/core/dal/Mongo.py:30`, `:46`, `:196-216`, `:229`; `mtpy/core/data.py:57` | Adaptador inutilizable. `insert()` trunca por defecto **antes** de validar la entrada: una lista de documentos vacía la colección y devuelve 0. `create()` usa `self.dbh`, que no existe. Con el pymongo 4.16 instalado, `collection_names`, `count` y `ssl_ca_certs` ya no existen. | R | Abierto |
| SV-12 | Media | `mtpy/core/dal/DynamoDB.py:63`, `:73`, `:83-84`; `mtpy/core/dal/Salesforce.py:74`, `:80-84` | `DynamoDB`: `'sort' in query` se evalúa sobre el texto SQL (nunca ordena, o lanza `TypeError`) y todos los valores se convierten en texto (`NULL` pasa a `'None'`). `Salesforce`: los filtros se unen con `', '`, que no es SOQL válido. Ninguno de los tres adaptadores no SQL implementa lo que `Model` invoca (`stage`, `upsert`, transacciones, `unload`, `vacuum`). | R | Abierto |
| SV-13 | Media | `mtpy/core/services/google.py:64-65`, `:110`, `:403`, `:424` | `credentials.get('type')` se ejecuta antes de comprobar si `credentials` es una ruta: con un fichero de credenciales falla siempre. `GoogleSheets.get_results` y `GoogleAds.get_results` no llaman a `build()`, y el segundo usa un atributo que no existe. | R | Abierto |
| SV-14 | Media | `mtpy/core/services/pipedrive.py:19`, `apilayer.py:43`; `worker.py:176-180` | El secreto viaja como parámetro de la URL, y `raise_for_status()` incluye la URL completa en el texto de la excepción, que el worker registra y envía a Pushover y a CloudWatch. | R | Abierto |
| SV-15 | Media | `mtpy/core/services/smtp.py:23-25` | `starttls()` sin contexto: la contraseña se envía sin verificar el certificado ni el nombre del servidor. Un asunto o un cuerpo con acentos lanza `UnicodeEncodeError`. | R | Abierto |
| SV-16 | Media | `simplecast.py:93-108`, `apilayer.py:49-55`, `facebook.py:16-25`, `sendgrid.py:46-102`, `aws.py:723-762` | Otros defectos en servicios sin uso: filtros enviados en el cuerpo de un GET, que nunca llegan a la API; respuestas `success:false` ignoradas; API global compartida entre cuentas de Facebook; paginación frágil en SendGrid; `Lex` falla al conectar con sus parámetros por defecto. | R | Abierto |
| SV-17 | Baja | varios | Sin `timeout` en `apilayer`, `clevertap`, `pipedrive`, `simplecast` y `smtp`; 16 `except Exception` que devuelven `None` en `aws.py`; listados sin paginar. Lista completa, compatibilidad de versiones y mapa de uso en [AUDIT-detalle.md](AUDIT-detalle.md), sección 3. | R | Abierto |

### 5.6 Dominio de fútbol

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| FUT-09 | Media | `mtpy/lib/instat.py:604`, `:663` | `self.cgames` se recorta a tres columnas (`competition_id`, `day`, `game_id`) y después se lee `cgame['team_home_id']`: `KeyError` al cargar varios partidos sin indicar equipo. | L | Abierto |
| FUT-10 | Media | `mtpy/lib/instat.py:2244` | `inc=['pickup', 'interception', 'bad_control']` en singular; las claves de `drel` están en plural (`pickups`, `bad_controls`, como en la línea 2239). Esa rama no se cumple nunca y el desenlace del evento queda sin asignar. | L | Abierto |
| FUT-11 | Baja | `mtpy/lib/instat.py:1277`, `:1372`; `CatapultSessions.py:93` | `applymap` y `fillna(method='bfill')` están en desuso en pandas 2.2 y desaparecen en pandas 3. Usar `DataFrame.map` y `.bfill()`. | L | Abierto |
| FUT-12 | Media | `mtpy/lib/instat.py` (17 llamadas `requests.*`) | Ninguna petición a Instat lleva `timeout` ni comprueba el código de respuesta: un servidor que no contesta deja el pipeline colgado indefinidamente. | L | Abierto |
| FUT-13 | Baja | `mtpy/lib/instat.py:1700`, `:1705`, `:1820`, `:1825` | Argumentos por defecto mutables (`inc=[]`, `exc=[]`). No se modifican dentro, así que hoy no causan fallo. | L | Abierto |
| FUT-14 | Baja | `mtpy/lib/instat.py` | Se instancian subclases de `Model` por fila dentro de `apply`; cada instancia reconstruye su `meta`. Coste alto en partidos completos. | L | Abierto |
| FUT-15 | Media | `mtpy/lib/utils.py:539-541` | `x = x[~np.isnan(x)]` y a continuación `yerr = yerr[~np.isnan(x)]`: la segunda máscara se calcula sobre `x` ya filtrado, con otra longitud. Barras de error mal emparejadas o `IndexError`. Calcular la máscara una vez. | L | Abierto |
| FUT-16 | Baja | `mtpy/models/football.py` | `set_metrics()` está copiado en seis clases con variaciones mínimas. | L | Abierto |
| FUT-17 | Baja | `mtpy/models/football.py` | Las columnas `possesion_*` y el valor `posession` están mal escritos, pero de forma consistente con la base de datos. No renombrar sin migración. | L | Abierto |
| FUT-18 | Baja | pipelines de Instat | `fix_excel`, `parse_team`, `get_chunks` y `read_excel` están duplicados casi literalmente en seis pipelines. | L | Abierto |
| FUT-19 | Media | pipelines (`setup_task`) | Sin chunk, `setup_task` vuelve sin preparar nada y la tarea siguiente falla con `'NoneType' object is not subscriptable`. El chunk es obligatorio pero no se valida. | L | Abierto |
| CV-01 | Media | `mtpy/lib/cv.py:144-145` | `Detector.__init__` no inicializa `self.model`: `is_loaded()` lanza `AttributeError` antes de `load()`. | L | Abierto |
| CV-02 | Media | `mtpy/lib/cv.py:226` | `process_video(track=True)` usa `self.params`, que no existe: `AttributeError`. El seguimiento no puede funcionar. | L | Abierto |
| CV-03 | Media | `mtpy/lib/cv.py:348` | `DetrDetector.detect` pasa al procesador el fotograma tal como lo entrega OpenCV (BGR); el modelo espera RGB. Detecciones degradadas sin error. | L | Abierto |
| CV-04 | Media | `mtpy/lib/cv.py:86-90` | `perspective_transform` proyecta la esquina inferior derecha de la caja (`x2, y2`) en lugar del punto de apoyo (centro inferior). Las posiciones sobre el campo quedan desplazadas media caja. | L | Abierto |
| CV-05 | Baja | `mtpy/lib/cv.py:103-109` | `self.device` se calcula y no se usa: DETR se ejecuta siempre en CPU. | L | Abierto |
| CV-06 | Baja | `mtpy/lib/cv.py:223`, `:232` | El total de la barra de progreso ignora `stride`. | L | Abierto |
| CV-07 | Media | `mtpy/lib/NBJWCalib/`, `mtpy/lib/TVCalib/` | Código de terceros copiado sin archivo de licencia ni referencia al proyecto de origen (`TVCalib` solo trae un README de uso). `NBJWCalib` no tiene `__init__.py` y usa imports absolutos (`from utils… import`), así que no es importable como subpaquete. Solo lo usa un cuaderno de `notebooks/build/`. | L | Abierto |

### 5.7 Cuadernos y reproducibilidad

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| NB-01 | Alta | los 14 cuadernos | Todos hacen `sys.path.append('../..')`, válido cuando estaban dos niveles por debajo de la raíz; ahora debe ser `'..'`. | E | Abierto |
| NB-02 | Alta | 7 cuadernos (`Catapult*`, `InstatEvents*`) | Importan `mtpy.lib.football`, que no existe: ahora es `mtpy/lib/utils.py`. | E | Abierto |
| NB-03 | Alta | 6 cuadernos (`InstatGamesPlayers`, `InstatGamesTeams`, `InstatGamesTeamsCMP`, `InstatGamesTeamsML`, `InstatPlayers`, `InstatTeams`) | Importan `mtpy.helpers` (estructura anterior del monorepo) y se guardaron con Python 3.9.7. Requieren reescribir los imports contra `mtpy.core.utils` y `mtpy.lib`. | E | Abierto |
| NB-04 | Media | los 14 cuadernos | Están versionados con sus salidas, que incluyen tablas con columnas identificativas de jugadores (`player`, `name`, `height`, `weight`, `age`) y datos físicos de sesiones. Si el repositorio es o va a ser público, son datos personales publicados. Ver decisión D-5. | E | Abierto |
| REP-01 | Alta | `notebooks/build/` (fuera de git) | Los cuadernos que crean y pueblan las tablas de referencia (`DataModels`, `InstatModels`, `CatapultModels`, `CompetitionsTeams`, `Players`, `TeamsGames`) no están versionados, e importan `mtpf`, `mtpy.lib.football.cv` y `mtpy.lib.besoccer`; este último no existe en el repositorio (sí en el monorepo de origen, como `mtpy/lib/besoccer.py`). Sin ellos no se puede reconstruir la base de datos desde cero. | E | Abierto |

### 5.8 Despliegue

| ID | Sev. | Dónde | Problema y arreglo propuesto | V | Estado |
|---|---|---|---|---|---|
| DEP-01 | Crítica | `Dockerfile:33` | `pip install -r requirements.txt` es el mismo comando que falla en local (ENV-01, ENV-02): la imagen no se construye. **Parcial:** la causa está corregida (`requirements.txt` resuelve; ENV-01, ENV-02), y para Linux x86-64 con Python 3.11 hay paquete binario de todo salvo `hdbscan` (se compila; la imagen trae `build-essential`), `husl` y `MiniSom` (Python puro). La imagen no se ha construido. | L | Parcial |
| DEP-02 | Media | `Dockerfile:20-24` | Descarga `supercronic-linux-amd64` fijo: no construye para ARM (Apple Silicon, Graviton) sin emulación. | L | Abierto |
| DEP-03 | Media | `deploy/docker/init.sh:5` | `python /app/job.py $RUN_JOB` sin comillas: los parámetros JSON con espacios se parten en varios argumentos. **Resuelto:** `init.sh` separa el nombre del job, pasa el resto como un solo argumento y lo lanza con `exec` (`tests/test_deploy_files.py`, con un `python` simulado). | L | Resuelto |
| DEP-04 | Baja | `deploy/docker/init.sh:39-40` | Tras arrancar los servicios queda en `tail -f /dev/null`; si gunicorn muere, el contenedor sigue «sano». No hay `HEALTHCHECK`. **Parcial:** sin nada que arrancar, el contenedor termina ahora con código 1; tras arrancar servicios sigue el `tail -f /dev/null` y no hay `HEALTHCHECK`. | L | Parcial |
| DEP-05 | Baja | `deploy/docker/nginx.conf:19` | Admite TLS 1.0 y 1.1, obsoletos. (El servidor escucha en 8042 sin TLS, así que hoy la directiva no tiene efecto.) | L | Abierto |
| DEP-06 | Baja | `deploy/docker/supervisord.conf:31` | Cuatro workers de gunicorn, cada uno cargando la pila científica completa (FW-15). **Parcial:** el número de workers sale de `GUNICORN_WORKERS` (4 por defecto). | L | Parcial |
| DEP-07 | Baja | `deploy/docker/crontab` | Vacío: no hay ninguna tarea programada. | E | Abierto |
| DEP-08 | Alta | `.dockerignore`; `Dockerfile:60` | Hallazgo nuevo, visto al comparar con `elections-model`. `.dockerignore` solo excluía `*.env`, y Docker ancla los patrones en la raíz del contexto: `COPY . .` habría copiado `deploy/*.env`, con las credenciales, dentro de la imagen, además de `.git`. **Resuelto:** añadidos `**/*.env`, `**/env.*`, `**/*.key`, `**/*.crt`, `**/*.pem` y `.git` (`tests/test_deploy_files.py` comprueba los patrones). No se ha comprobado construyendo la imagen. | L | Resuelto |

## 6. Restos del monorepo

| ID | Qué | Detalle |
|---|---|---|
| LEG-01 | Servicios y adaptadores ajenos al fútbol | `core/services/`: `apilayer`, `clevertap`, `facebook`, `google`, `pipedrive`, `sendgrid`, `simplecast`, `smtp`, `stripe`. `core/dal/`: `BigQuery`, `DynamoDB`, `Mongo`, `MySQL`, `Redshift`, `Salesforce`. Ninguno se referencia desde `lib/`, `models/`, `pipelines/` ni desde el arranque (salvo las ramas para Redshift de `mtpy.py:54` y `:65`). La revisión delegada lo confirmó también en configuración, despliegue y cuadernos; de `aws.py` solo se usa `CloudWatchLogHandler`, y sus otras siete clases (`SQS`, `Firehose`, `Rekognition`, `SNS`, `Translate`, `Comprehend`, `Lex`) no tienen referencias. Sus defectos están en SV-10 a SV-17. |
| LEG-02 | Dependencias que solo sirven a LEG-01 o a nada | Sin importar en ningún módulo: `umap`, `pdfminer.six`, `tabula-py`, `dnspython`, `oauth2client`, `nbconvert`, `cython`, `cmake`. Solo para servicios ajenos: `facebook-business`, `google-ads`, `google-analytics-data`, `google-api-python-client`, `proto-plus`, `protobuf`, `stripe`, `simple-salesforce`, `pymongo`, `pymysql`, `sqlalchemy-bigquery`, `sqlalchemy-redshift`. Eliminarlas resuelve ENV-01 y ENV-02 de una vez. **Hecho tras la sincronización:** el nuevo `requirements.txt` no lleva ninguna de las dos listas; los módulos de LEG-01 se conservan, sin sus SDK, como en `elections-model`. |
| LEG-03 | `mtpy/core/utils/nlp.py` | 498 líneas de procesamiento de lenguaje; no importable y sin uso en fútbol. |
| LEG-04 | `mtpy/jobs/Update.py` | Secuencia de pipelines de otros proyectos (FW-03). |
| LEG-05 | `config.json:40` | Asunto de las notificaciones: `"ManyThings"`. |
| LEG-06 | `mtpy/mtpy.py:26-28` | Lógica de `../../shared` para el despliegue antiguo. |
| LEG-07 | Nombre del paquete | `mtpy` y `mtpy/mtpy.py` siguen llamándose como el proyecto de origen. No es un error; conviene decidir si se mantiene. |

## 7. Dependencias: fijado frente a instalado

`requirements.txt` se reescribió tras la sincronización con la regla de `elections-model`: versiones exactas y una línea por paquete que el código importa o que la ejecución necesita. Contiene lo que usan el framework y los pipelines de fútbol, y es lo que instala la imagen. `requirements-cv.txt` añade encima la visión por computador (`mtpy/lib/cv.py` y los cuadernos), que no importa ningún pipeline ni la API.

Comprobado: `pip install --dry-run --ignore-installed` resuelve los dos ficheros (119 y 155 paquetes) con Python 3.11 en macOS. Para la plataforma de la imagen (Linux x86-64) hay paquete binario de todo `requirements.txt` salvo `hdbscan`, `husl` y `MiniSom`, que se instalan desde el código fuente. No se ha instalado nada ni se ha construido la imagen.

| Paquete | Fijado | Instalado | Nota |
|---|---|---|---|
| 30 paquetes compartidos con `elections-model` | el mismo pin que allí | igual | Entre ellos numpy 2.4.4, pandas 2.2.2, scipy 1.17.0, scikit-learn 1.8.0, statsmodels 0.14.6, SQLAlchemy 2.0.36, matplotlib 3.10.8, lxml 6.0.2 y xlrd 2.0.2. Con esta combinación pasan los tests de `tests/`. |
| boto3 | 1.22.13 | 1.42.88 | Pin de `elections-model`. Los tests de `aws.py` y `s3.py` pasan con la versión instalada; con la fijada no se han ejecutado aquí. |
| gunicorn | 23.0.0 | 25.3.0 | Pin de `elections-model`; solo lo usa la imagen. |
| jinja2 | 3.1.6 | 3.1.2 | Pin de `elections-model`; lo usan las tablas (`Styler`). |
| hdbscan, MiniSom, shap, xgboost | 0.8.41, 2.3.6, 0.50.0, 3.2.0 | igual | Solo `learning.py`; no figuran en `elections-model`. |
| mlxtend | 0.21.0 | 0.21.0 | También con el pin de `elections-model`. Usa `np.NINF`, eliminado en numpy 2: `sfs()` falla con esta combinación (UT-22). |
| moviepy | 2.2.1 | 2.2.1 | El código usa la API 1.x: con este pin `lib/utils.py` sigue sin poder importarse hasta que se migre (FUT-01). |
| mplsoccer | 1.8.1 | no instalado | La versión que resuelve pip, probada desde una carpeta temporal con los gráficos de campo (FUT-01). |
| torch, torchvision, transformers, supervision | 2.10.0, 0.25.0, 5.2.0, 0.27.0.post1 | igual | `requirements-cv.txt`. |
| opencv-python, opencv-python-headless | 4.13.0.92 los dos | igual | `ultralytics` y `supervision` piden el primero y `roboflow` el segundo; los dos instalan el mismo módulo `cv2`, por eso van a la misma versión. |
| ultralytics, roboflow | 8.4.223, 1.7.4 | no instalados | La versión que resuelve pip, **sin probar**. |

Quedan fuera de los dos ficheros, a propósito: los SDK de los servicios ajenos (LEG-02); `dataframe_image`, sin el cual no se guardan tablas como imagen (VZ-12); las dependencias de `nlp.py` (LEG-03), de las librerías copiadas (`kornia`, `pytorch-lightning`, `SoccerNet`, `shapely`, `sympy`, `pyyaml`, `lsq-ellipse`) y de los cuadernos (`kloppy`, `statsbombpy`); y `python-dateutil`, que llega con pandas. De los pins de `elections-model` no se han traído los que aquí no importa nadie: `cmake`, `cython`, `dnspython`, `nbconvert`, `oauth2client`, `pdf2image`, `proto-plus`, `protobuf`, `PyJWT`, `pyzbar`, `unidecode` y `xlsxwriter`.

## 8. Seguridad y privacidad

- **Secretos**: `.env` y `deploy/*.env` están en `.gitignore` y `git check-ignore` lo confirma. Una búsqueda de literales con forma de credencial en los archivos versionados (código, configuración y los 14 cuadernos, incluidas salidas) no encontró ninguno. `.claude/settings.json` impide a Claude leer esos ficheros. `.dockerignore` los dejaba entrar en la imagen (DEP-08, resuelto).
- **Inyección SQL** (DAT-05, DB-14): todo el SQL se construye concatenando texto. Hoy los datos vienen de fuentes propias; deja de ser aceptable en cuanto la API reciba parámetros de usuario.
- **TLS desactivado** en `read_url` (IO-03).
- **Peticiones sin `timeout`** (DB-08, FUT-12, SV-09, SV-17).
- **Secretos en el texto de las excepciones** (SV-14): en `pipedrive` y `apilayer` el token va en la URL y acabaría en los registros y en las notificaciones. Módulos sin uso hoy.
- **SMTP sin verificación de certificado** (SV-15). Módulo sin uso hoy.
- **Credenciales de AWS**: clave y secreto vacíos ya se pasan como `None` y rige la cadena por defecto de AWS; la región vacía sigue pasándose tal cual (SV-07).
- **Credenciales de Instat** en variables de entorno, usadas en un `login` por HTTPS; correcto.
- **Datos personales** en las salidas de los cuadernos (NB-04).
- **API**: sin autenticación, con una única ruta de prueba. Correcto mientras no exponga datos.

## 9. Orden de trabajo recomendado

Actualizado tras la sincronización: lo ya hecho figura como tal y lo pendiente conserva el orden original.

**Fase 0 — Decisiones** (sección 10). Condicionan cuánto se borra y cuánto se arregla.

**Fase 1 — Entorno reproducible.** Hecho: `requirements.txt` y `requirements-cv.txt` con versiones que resuelven, `log/` se crea al arrancar (ENV-05) y hay `.env.example`. La recomendación de adoptar pandas 2.2 y SQLAlchemy 2.0 queda confirmada: es lo que usa `elections-model`, y el adaptador ya funciona con 2.0 (DB-01). Pendiente: crear un entorno virtual con Python 3.11 e instalar en él (hoy sigue todo en el Python global, sin `mplsoccer`), y actualizar la línea de instalación de `AGENTS.md` si se adopta `requirements-cv.txt`.

**Fase 2 — Red de seguridad antes de tocar lógica.** Hecho para el framework: `pytest` con 119 tests y sin el `filterwarnings('ignore')` global (FW-14). Pendiente: tests del código de fútbol (hoy no hay ninguno), una prueba de humo que importe todos los módulos y pipelines, y `ruff`. Los hallazgos abiertos marcados con **E** son pruebas que hoy fallarían; los guiones de esta auditoría sirven de base. La lista de funciones que se ejecutaron y funcionan ([AUDIT-detalle.md](AUDIT-detalle.md), secciones 1.4 y 2.4) sirve de línea base, con la salvedad que allí se indica.

**Fase 3 — Arreglos críticos, de menor a mayor riesgo.**
1. DAT-01 y FW-13: que `bulk` no pueda borrar una tabla, y que una acción desconocida sea un error. Son de `mtpy/core/worker.py`, que es código compartido: el arreglo ha de ser compatible con `elections-model` y conviene llevarlo también allí (decisión D-7).
2. FUT-06, FUT-02, FUT-05: llamadas `dal.query`, import de `instat` y prefijo de rutas.
3. FUT-01: migrar el recorte de vídeo a moviepy 2 y sacar de la ruta de los pipelines los imports de vídeo y de dibujo; instalar `mplsoccer`.
4. FUT-07, FUT-08, FUT-11: compatibilidad con pandas 2 en `lib/instat.py`, con una prueba que compare la salida de `build_events()` sobre un partido guardado.
5. DAT-03, DAT-04, DAT-05: transacciones y parámetros enlazados en la carga.
6. DAT-11, FUT-09, FUT-10, FUT-15 y los de `cv.py`: errores puntuales.
7. Gráficos que hoy salen mal en los cuadernos: VZ-01, VZ-02, VZ-03, VZ-08 y VZ-09, más UT-20 (UT-10 ya está resuelto). Son arreglos de una o dos líneas cada uno, también en código compartido.

Con esto el pipeline de Catapult —el único cuya fuente son ficheros locales y que tiene datos de la temporada en curso— queda operativo de principio a fin.

**Fase 4 — Limpieza.** Las dependencias de LEG-02 ya no están. Queda decidir sobre los módulos de LEG-01, LEG-03 y LEG-04 (D-2): `elections-model` los conserva sin instalar sus SDK, y borrarlos aquí haría divergir `mtpy/core` de su copia. El resto de `core/utils` (UT-11 a UT-33, VZ-04 a VZ-21) se arregla cuando se vaya a usar cada función, con su prueba.

**Fase 5 — Reproducibilidad de los datos.** Convertir los cuadernos de `notebooks/build/` que crean y pueblan tablas en scripts versionados (`Model.create()` más carga desde `files/static/*.xlsx`), o en un job con un pipeline por acción, como hace `elections-model`. Las entradas pequeñas que deban versionarse pueden ir a `data/` (`app.data`). Recuperar `lib/besoccer` del monorepo o prescindir de él. Arreglar los imports de los 14 cuadernos (NB-01 a NB-03).

**Fase 6 — Construir.** A partir de aquí, con una base que se puede ejecutar y probar.

## 10. Decisiones que dependen de ti

- **D-1. Instat.** ¿Sigue siendo una fuente viva o queda como histórico? Si es histórico, los seis pipelines de Instat pasan a leer solo los ficheros ya guardados en `files/instat` y el cliente de API se puede retirar. Si hay otra fuente prevista (en `files/` hay carpetas `wyscout` y `events`, y cuadernos de StatsBomb y Wyscout en `notebooks/build/`), el modelo de eventos de `lib/instat.py` es lo más valioso a generalizar.
- **D-2. Alcance del framework.** ¿Se conservan los adaptadores y servicios ajenos al fútbol (LEG-01) o se eliminan? En la primera versión recomendaba eliminarlos. Visto `elections-model`, que los conserva y solo dejó de instalar sus SDK, cambio la recomendación: conservarlos mientras `mtpy/core` se comparta copiando ficheros, porque borrarlos aquí complica cada sincronización. Las dependencias rotas, que eran el coste real, ya no están.
- **D-3. Base de datos.** ¿La base configurada en `.env` es local o la única copia de los datos? ¿Hay copia de seguridad? Antes de ejecutar cualquier pipeline conviene tener una base de pruebas separada.
- **D-4. `notebooks/build/` y `lib/besoccer`.** ¿Se incorporan al repositorio (REP-01)?
- **D-5. Visibilidad del repositorio.** Hay licencia MIT, `CITATION.cff` y remoto en GitHub. Si es o va a ser público: decidir qué hacer con las salidas de los cuadernos (NB-04) y con el código de terceros sin licencia (CV-07).
- **D-6. Gestión de dependencias.** Resuelta por convención: `requirements.txt` con versiones exactas, como en `elections-model`, en lugar del `pyproject.toml` con `uv` que recomendaba la primera versión. Queda por confirmar la separación de la visión por computador en `requirements-cv.txt`, que allí no existe porque no hace falta. La alternativa es un solo fichero, y entonces la imagen cargaría con torch.
- **D-7. Cómo se comparte `mtpy/core`.** Hoy son dos copias idénticas en dos repositorios. Mientras sea así, propongo tratar `elections-model` como origen: los arreglos del framework se hacen con su test, compatibles hacia atrás, y se llevan al otro proyecto en el mismo momento. Si aparece un tercer proyecto, compensa extraer `mtpy/core` a un repositorio o paquete propio.
- **D-8. Forma de trabajo.** En `elections-model` se trabaja en la rama `dev`, con mensajes de commit largos en castellano, y `master` despliega. Adoptado aquí el 2026-11-30 en lo que toca a la rama y a los mensajes: la sincronización está en `dev`. Queda por decidir cuándo pasa algo a `master`; en este repositorio `master` no despliega nada.

## Anexo: cómo se verificó

- Lectura completa de todos los módulos propios de `mtpy/`, los puntos de entrada, `config.json` y `deploy/`.
- `pyflakes` sobre el código propio.
- Importación de cada módulo en el entorno actual: 43 correctos, 18 con error.
- `pip install --dry-run --ignore-installed -r requirements.txt`, con y sin la línea de `umap`.
- Guiones con datos sintéticos para los hallazgos marcados **E**; para DAT-01, un adaptador SQL simulado que registra las sentencias en lugar de ejecutarlas.
- Arranque real de la API en un puerto local y dos peticiones (`/` → 200, ruta inexistente → 404).
- Consulta DNS de los dominios de Instat.
- Tres revisiones delegadas en paralelo (subagentes), cada una con lectura completa de sus ficheros y ejecución sin red ni base de datos: `dataviz.py`; `dates.py`, `strings.py`, `stat.py`, `learning.py` y `nlp.py`; `core/services` y los adaptadores `Mongo`, `DynamoDB` y `Salesforce`. Sus hallazgos figuran con **R**.
- Contraste propio de esas revisiones: 15 hallazgos repetidos ejecutando el código (VZ-01, VZ-02, VZ-03, VZ-09, VZ-11, VZ-12, UT-10, UT-13, UT-14, UT-15, UT-16, UT-19, UT-20, UT-22, UT-32) y 12 más comprobados leyendo las líneas citadas (VZ-07, VZ-08, VZ-10, SV-04, SV-05, SV-06, SV-08, SV-11, SV-12, SV-13, SV-14, SV-15). Todos coincidieron.
- De los ficheros `.env` solo se han mirado los nombres de las claves y si estaban vacías; nunca los valores. No se ha abierto ninguna conexión a la base de datos ni se ha ejecutado ningún pipeline o job.

Tras la sincronización con `elections-model`:

- Procedencia: el hash de cada fichero del framework de este repositorio se buscó en el historial de `elections-model` y apareció en todos los casos (en sus commits `d2cd9d5` o `995db83`). Los ficheros se extrajeron de su commit `c95caef` con `git archive`, y `diff -rq` confirma que `mtpy/core` es idéntico al suyo.
- `python -m pytest -q`: 119 tests pasan. `python -m compileall -q mtpy`: sin errores.
- Los guiones de la primera auditoría se repitieron sobre el código nuevo. De ahí salen los estados: lo que dejó de fallar figura como resuelto y lo que sigue fallando, como abierto. En particular, DAT-01 (el adaptador simulado sigue registrando `DROP TABLE … CASCADE`, `CREATE TABLE` y 0 filas cargadas) y FW-13 (con la acción `rebluk` o sin acción se ejecuta `bulk`) se reprodujeron de nuevo.
- Las referencias `fichero:línea` se reubicaron con un guion que compara cada fichero con su versión de `bc3e893` y solo mueve una referencia si todas las líneas citadas siguen idénticas (223 entre los dos documentos). Las 26 que caían en código cambiado, fuera de las filas resueltas, se revisaron una a una.
- Para los hallazgos de las revisiones delegadas (**R**) que no se han vuelto a ejecutar, «Abierto» significa que las líneas citadas siguen siendo idénticas, no que el fallo se haya repetido.
- Dependencias: `pip install --dry-run --ignore-installed` sobre los dos ficheros, y de nuevo sobre `requirements.txt` restringido a paquetes binarios de Linux x86-64 y Python 3.11. `mplsoccer` 1.8.1 se descargó en una carpeta temporal, sin instalarlo en el entorno, para ejecutar los gráficos de campo.
- Regresión de los pipelines: con `mplsoccer` en la carpeta temporal y `moviepy.editor` simulado, los nueve se importaron e instanciaron contra un adaptador simulado sobre `bc3e893` y sobre el árbol sincronizado, con el mismo resultado: ocho correctos, con las mismas acciones, e `InstatGamesEvents` con el `ImportError` de FUT-02. Todas sus tareas aceptan `**kwargs`, así que admiten el argumento `position` que el nuevo `worker.py` pasa a cada una. No se ha ejecutado ninguna acción.
- API en proceso tras los cambios (`/` → 200, ruta inexistente → 404) y módulos cargados en el arranque.
- No se ha construido la imagen de Docker, no se ha instalado ningún paquete en el entorno, no se ha ejecutado ningún pipeline o job ni se ha abierto ninguna conexión a la base de datos. `elections-model` solo se ha leído; su `.env` y su carpeta de memoria de Claude no se han abierto.
