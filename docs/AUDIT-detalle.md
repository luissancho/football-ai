# Auditoría inicial: detalle de las revisiones delegadas

Complemento de [AUDIT.md](AUDIT.md). Recoge lo que allí se resume en una sola fila (UT-35, VZ-21, SV-17): los defectos menores, las sospechas sin confirmar, lo que quedó sin ejecutar y lo que se ejecutó y funciona.

Procede de tres revisiones en paralelo hechas el 2026-11-30 sobre el commit `bc3e893`, con datos sintéticos y clientes simulados, sin base de datos ni red, sobre las versiones instaladas (numpy 2.4.4, pandas 2.2.2, matplotlib 3.10.8, scikit-learn 1.8.0). Las versiones que fijaba entonces `requirements.txt` no estaban instaladas en ninguna parte, así que nada se ejecutó con ellas. Salvo donde se indica «leído», cada punto se reprodujo ejecutando el código.

**Actualización tras la sincronización con `elections-model`** (mismo día; ver [AUDIT.md](AUDIT.md)). El framework es ahora el de ese proyecto. Las referencias `:línea` se han reubicado al árbol de trabajo actual, y los puntos que la sincronización corrige están marcados con «(corregido)». Las listas de «ejecutado y correcto» (1.4 y 2.4) se obtuvieron sobre `bc3e893` y no se han repetido enteras: de `dataviz.py`, `dates.py` y `stat.py`, que han cambiado, solo está comprobado de nuevo lo que cubren los tests de `tests/`. Las menciones a versiones fijadas (numpy 1.25.2, pymongo 3.12.0…) se refieren al `requirements.txt` original.

## 1. Gráficos: `mtpy/core/utils/dataviz.py`

### 1.1 Defectos menores

Parámetros que se ignoran sin aviso:

- `:1208` — `plot_series` declara `xlim`, `xmin` y `xmax` y no los usa.
- `plot_series_ci`, `plot_series_cmp` y `plot_series_grid` declaran `log` y `fmt`; `plot_series` lee `ylog` e `yfmt`.
- `:542-545` — dar `cm` solo para algunas columnas los descarta todos.
- `:1950-1954` — `plot_kde` ignora su argumento `p`.
- `:4460` — `plot_cmap` ignora `dpi`.

Límites y ejes:

- `:622-634`, `:1406-1415` — los gráficos de barras no empiezan en cero por defecto (límites (0,95; 5,25) con datos de 1 a 5).
- `:859` — `set_num_locator()` con `n=None` por defecto lanza `TypeError`.
- `:887` — `set_ts_locator(None)` lanza `ValueError`; la rama `AutoDateLocator` de `:900-901` es inalcanzable.
- `:878` — con `axis='both'` se comparte una misma instancia de localizador entre los dos ejes.
- `:965`, `:977-978`, `:987-988` — `x or valor_por_defecto` descarta un 0 explícito (`set_note(x=0, y=0)` acaba en (0,025; −0,015)).
- `:3308` — `plot_series_mesh` con índice numérico que no empieza en 0 deja vacías las etiquetas del eje X.
- `:3481-3515` — la rejilla de meses del mapa de calendario dibuja siempre 12 polígonos en posiciones absolutas; con `full_year=False` quedan fuera del eje.

Errores en casos concretos:

- `:2779-2780` — `x.quantile` usa el argumento original en vez de la serie ya convertida: con `ndarray` lanza `AttributeError`.
- `:2771` — `colors[cm_[i]]` lanza `KeyError` con colores hexadecimales.
- `:2883`, `:2891` — `xticks`/`yticks` sin `xlim`/`ylim` lanzan `TypeError` en `plot_diverging` y `plot_regression_grid`.
- `:2884`, `:2892` — `.astype(int)` trunca las etiquetas (2,4 / 2,0 / 1,6 salen como `2`, `1`, `1`).
- `:3757` — `plot_regression_grid(grid=False)` lanza `IndexError`.
- `:1745-1753` — histograma con pesos y `NaN`: `ValueError` por longitudes distintas.
- `:1773` — un único valor distinto da un ancho de barra `NaN`.
- `:2539` — `plot_missing_grid` falla salvo que haya al menos dos columnas parcialmente vacías y ninguna totalmente vacía.
- `:4902` — `get_columns(d, dtypes=…)`, pero el argumento se llama `mtypes`: `plot_feature_grid` lanza siempre `TypeError`.
- `:4263` — `plot_heatmap` con una lista de 2 colores: `TypeError: unhashable type: 'list'`.
- `:4309-4317`, `:4331` — `plot_colors` con un solo mapa de color, o con `ax=`, lanza `TypeError`.
- `:414` — `get_color_map(None, 3, rtype='dict')` lanza `TypeError`.
- `:139-140` — `get_color('a-b-c')` lanza `ValueError`; `get_color(None)`, `TypeError`.
- `:1173` — `show_duplicates(show=True)` con las columnas por defecto lanza `KeyError`.

Salida:

- `:742` — `save_figure` escribe siempre bytes PNG, sea cual sea la extensión (`.pdf` y `.jpg` empiezan por `\x89PNG`).
- `:1307-1319` — el ancho de barra se calcula una vez para la primera serie; con datos horarios salen barras de 0,8 días.
- `:1472` — las etiquetas polares se colocan en un radio fijo de 110.
- `:1597` — `plot_series_ci` toma el color de la banda de `plt.gca()` y no de `ax`.

Deprecaciones que hoy funcionan: `:3261` `Index.is_numeric` (desaparece en pandas 3; `DataFrame.applymap`, que estaba en `:3265`, ya es `DataFrame.map`: corregido); `:4693` `plt.cm.get_cmap` (retirada anunciada para matplotlib 3.11); `:4177`, `:5067` acceso posicional `Series[int]`; `:3374` `datetime.utcnow` (leído).

Fuera del fichero: `helpers.is_timeseries` devuelve `False` para un `DatetimeIndex` con zona horaria, y `plot_series` lo trata como categórico.

### 1.2 Sospechas sin confirmar

- VZ-01 y VZ-18 bajo matplotlib 3.8.0 (la versión fijada): se espera el mismo resultado, no ejecutado.
- `:770` — `dfi.export(…, max_rows=-1)` escribiendo en un objeto fichero con `dataframe_image` 0.2.3 (paquete no instalado).
- `:4168-4171` — el `scatter` de clústeres pasa un `c=` de longitud completa para un subconjunto; queda tapado por la excepción anterior de `:4140`.
- `:3565-3566` — `plot_calmap` aplica el máximo acumulado de `xlim` solo hacia delante; los paneles anteriores pueden quedar más estrechos.
- `:4285` — las marcas de la barra de color asumen `vmax − vmin = 1`.
- `:4426` — la barra de color común de `plot_heatmap_grid` usa la escala de la primera imagen.
- `:4055` — `ax.flatten()` en `plot_geo_heatmap_grid` debería fallar con una rejilla 1×1.

### 1.3 Sin ejecutar (solo leído)

`plot_geo_heatmap` y `plot_geo_heatmap_grid` (reciben un mapa geográfico; `geopandas` no está instalado ni figura en `requirements.txt`); `plot_som_umat/map/grid/split` (necesitan un modelo SOM); `show_cv_results`; la rama `show_cv=True` de `plot_feature_rank`; `set_styler` con plantillas reales (no hay ficheros `.tpl` en el repositorio); la exportación PNG con `dataframe_image`; las rutas con `plt.show()`.

### 1.4 Ejecutado y correcto

Sirve de punto de partida para las pruebas de la fase 2.

- **Colores**: `get_color` (hex, rgb, rgba, hsv, sufijos `-light/-alpha/-bold/-bolder`), `build_color_seq_map`, `build_color_map`, `get_color_map`, `get_color_luminance`, `get_text_color`.
- **Figuras y ejes**: `create_figure`, `adjust_figure`, `plot_figure(show=False)`, `set_ts_locator` (D/W/M/Q/Y/h), `set_polar_locator`, `set_null_locator`, `set_log_scale`, `set_cat_locator`, `set_num_locator` (numérico y `'xN'`), `set_title`, `set_note`.
- **`plot_series`**: `line`, `area`, `bar`, `step`, `scatter` con índice de fechas, texto o enteros; `top` y `disp='split'` solo con índice entero; `disp='stacked'` sin `NaN`; ejes gemelos, `agg`, `smooth`, `annot=True` en barras, modo polar, `vlines`/`hlines`.
- **Otras series**: `plot_series_cmp`, `plot_series_polar` (hasta 10 columnas), `plot_series_grid`.
- **Tablas** (con sistema de ficheros simulado): `get_df_styler` (meta automática, por texto o diccionario; `names` completos; barras; gradientes secuenciales), `print_styler`, `print_df`, `print_feature_split`. `get_df_styler` no modifica el DataFrame ni los diccionarios del llamante.
- **Distribuciones**: `plot_histogram`, `plot_histogram_grid`, `plot_kde` 1-D, `plot_kde_1d`, `plot_category` (recuento).
- **Análisis de variables**: `plot_prevalence` (sin `show_any`), `plot_corr_matrix` y `plot_collinearity_grid` (3 o más variables), `plot_feature_rank` (sin `show_cv`), `plot_clusters_grid` (sin ruido, hasta 10 clústeres).
- **Dispersión**: `plot_scatter` (simple, `show_reg`, `show_diag`, `show_quad`, anotaciones, escala logarítmica), `plot_diverging`, `plot_regression_grid`, `plot_scores`, `plot_odds_ratio` (3 o más filas), `plot_sfs`.
- **Mallas, calendario, imágenes**: `plot_series_mesh`, `plot_calmap_year` (sin `annot`), `plot_calmap`, `plot_image`, `plot_heatmap`, `plot_colors` (lista), `plot_cmap`.

## 2. Utilidades: `dates.py`, `strings.py`, `stat.py`, `learning.py`, `nlp.py`

### 2.1 Defectos menores

`dates.py`:

- `:1012` — `ts_impute(freq=)` usa `asfreq`: con datos a mitad de mes o en miércoles devuelve todo `NaN`.
- `:1015` — `drop_empty` convierte en `NaN` todo valor ≤ 0.
- `:1020-1027` — `ffill`/`bfill` ignoran `fill_out`; el relleno lineal con `fill_out=True` solo rellena el final. (`fillna(method=)`, en desuso, ya es `.ffill()` / `.bfill()`: corregido.)
- `:1280-1296` — `ts_scale_to_max` usa `distance` como número de muestras en `find_peaks` y como días en `DateOffset`, y escala al pico local más alto, no al máximo.
- `:951-953` — desbordamiento de mes en `ts_add_delta`: 31 de enero + 1 mes = 3 de marzo.
- `:222` — `Freq.infer` sobre una `Series` de fechas con `RangeIndex` infiere del índice y falla.
- `:596`, `:602` — `ts_range` con índice con zona horaria lanza `TypeError`.
- `:263`, `:516` — `Format.ZULU` imprime la hora local con sufijo `Z`; `Format.ISO` es `'%c'`.
- `:389-404` — `date_trunc` deja los nanosegundos y rechaza milisegundo y microsegundo.
- `:545` — los segundos como `np.int64` entran en la rama de fechas de `strfdelta`; los negativos salen como `'-1d 23h 58m 30s'`.
- `:1402-1408` — `apply_mom_func` sustituye la columna de orden por 0..n−1 y convierte en decimales las claves numéricas de grupo.
- `:754-767` — el docstring llama a `ts_delta`, que no existe; dos ejemplos no dan la salida documentada.
- `:1370-1373` (leído) — las etiquetas `%W` de `ts_benchmark` van una semana tarde cuando el 1 de enero no es lunes.

`stat.py`:

- (corregido; `test_wls_degrees_of_freedom_polynomial`) Grados de libertad erróneos en polinomios multivariantes (36 usados, 34 correctos con 2 variables y grado 2). Estaba en `:722` de `bc3e893`.
- (corregido; `test_wls_matches_statsmodels`) El R² ponderado centraba en la media sin ponderar (0,99616 frente a 0,99528 de statsmodels). Estaba en `:782-790` de `bc3e893`.
- (corregido; `test_local_estimator_sparse_window_gives_nan_not_error`) Una ventana local con pocos datos abortaba todo el `predict` de la regresión local; ahora ese punto da `NaN`.
- `:48-58` — los argumentos posicionales en llamadas de estilo estático se asignan al constructor (`Stat.quantile(x, 0.5)` lanza `IndexError`; hay que escribir `q=0.5`).
- `:392-393` — `Kernel.get_bw_isj(x)` sin pesos lanza `UFuncTypeError`.
- `:304` — se modifica la lista `bw` del llamante.

`learning.py`:

- `:171` — `silhouette_samples` incluye la etiqueta de ruido −1 como clúster, aunque la puntuación la excluye.
- `:261-265` — con etiquetas {1, 2} devuelve p = 0 y OR = infinito sin avisar; con `y` booleano, `IndexError`; los coeficientes de MCO exponenciados se etiquetan como `odds_ratio`.
- `:319`, `:366` — `ZeroDivisionError` cuando `y` no tiene positivos.
- `:418` — la tolerancia usa `std/n` en lugar de `std/√n`.

`strings.py`:

- `:756` — `remove_laughters` no detecta `haha`, `jaja`, `jeje` ni `hehe` (exige 5 caracteres o más).
- `:547` — `remove_emails` deja `first.last+` en direcciones con `+` y no reconoce dominios con guion.
- `:785` — `fix_contractions` expande jerga inglesa en cualquier texto: `'U.D. Las Palmas'` → `'YOU.D. Las Palmas'`, `'plata u oro'` → `'plata you oro'`.
- `:255-271` vía `:382-423` — los *slugs* pierden letras no descomponibles: `'Martin Ødegaard'` → `'martin-degaard'`, `'Łukasz'` → `'ukasz'`.
- `:939-951` — `truncate('Hello world', 2, '...')` devuelve `'Hello worl...'`.
- `:481` — `remove_html` borra `'a < b and c > d'` y conserva el contenido de `<script>`.
- Ejemplos de docstring que no dan la salida documentada: `:444`, `:577-584`, `:628`, `:686`, `:846`, `:936`.

`nlp.py` (todo leído; el módulo no se puede importar):

- `:199`, `:204` — `pos=None` está fijo; el `pos` del llamante se ignora al elegir candidatos.
- `:297-305` — una tarea de texto desconocida reutiliza la función de la tarea anterior, o lanza `UnboundLocalError` si es la primera.
- `:364` — `self.name.split('/')[1]` lanza `IndexError` con nombres de modelo sin barra.
- `:404-407` — `max_length` resta los identificadores de los tokens BOS/EOS, no un recuento.
- `:259` — `spellcheck` lanza `AttributeError` si no hay diccionario de enchant para el idioma.
- `:166-176` — el modelo se recarga en cada llamada a `detect_language` / `detect_sentiment`.

### 2.2 Sospechas sin confirmar

- UT-10, UT-29 (pesos enteros) y UT-30 dependen del comportamiento de numpy; se espera el mismo resultado con numpy 1.25.2, no ejecutado.
- `nlp.py:417` — `tokenizer.batch_encode_plus` no aparece definido en transformers 5.2.0; probable `AttributeError`.
- `nlp.py:409` — `problem_type` es `None` en muchas configuraciones de Hugging Face; los modelos de una sola etiqueta pasarían por sigmoide en lugar de softmax.
- `nlp.py:72`, `:133` — asignar `Defaults.stop_words` después de cargar el modelo probablemente no cambia `token.is_stop`.
- `learning.py:274` — `np.linalg.eig` sobre una matriz simétrica podría devolver complejos.
- `learning.py:103` — el valor por defecto de `n_init` en KMeans cambió entre scikit-learn 1.2 y 1.8: los clústeres pueden diferir entre entornos.

### 2.3 Sin cubrir

- `nlp.py` solo se leyó: no se ejecutó ninguna ruta de spaCy, stanza, pke, enchant ni transformers.
- En `learning.py`, `tsne`, `cv_model_train` y `sfs` fallan en su primera llamada a la librería, así que el resto de su lógica solo se leyó.
- No se juzgó la orientación de la salida 2-D del estimador de densidad (`stat.py:1301`) ni el método de ancho de banda adaptativo.

### 2.4 Ejecutado y correcto

- **`dates`**: `Freq.parse` y `Freq.infer` con alias estándar de pandas; `Delta.parse` (cadenas ISO; enteros de año a segundo); `add_delta`, `get_delta`, `date_trunc` (año a segundo), `strfdate`, `strfdelta` (timedelta, entero, decimal); `ts_range` (índice sin zona); `ts_to_delta` y `ts_from_delta` (día, mes, hora); `ts_diff` con `axis` explícito; `ts_add_delta` (día, hora, segundo; deltas en matriz); `ts_impute` (lineal, spline, valor); `ts_trend` aditivo y `ts_momentum` con datos positivos; `ts_peaks`; `ts_fitreg` con series ordenadas diarias, mensuales, horarias y anuales; `ts_benchmark` con años completos.
- **`stat`**: `Stat` media, varianza, desviación, mínimo y máximo (coinciden con numpy, con pesos y `NaN`), `ci` con `alpha < 1`, `ppf`, escalados. `LeastSquaresEstimator`: coeficientes, R², errores estándar clásicos y HAC e intervalo de la media coinciden con statsmodels. `LocalKernelEstimator` con `bw` numérico.
- **`learning`**: `pca`, `som`, `kmeans`, `mshift`, `hdbscan`, `shap_values`, `feature_correlations` (con `y` como `Series` o nombre de columna), `feature_stat_test` y `feature_regression` con `y` como `Series` alineada, `feature_collinearity`.
- **`strings`**: `to_title`, `to_camel`, `to_snake`, `to_slug` (ASCII y acentos), `normalize_unicode`, `remove_accents`, `replace_chars`, `clean_string`, `split`, `join`, encadenado con `String`, `remove_mentions`, `remove_hashtags`.

## 3. Servicios y adaptadores no SQL

### 3.1 Defectos menores

- `s3.py:139`, `:120` — el prefijo del *bucket* se quita con `str.replace` sobre todas las apariciones: con *bucket* `data` y clave `raw/data/x.csv`, `glob` devuelve `raw/x.csv`.
- `s3.py:97-112`, `:125-131`, `:143-170` — `move()` de un «directorio» falla; `remove()` de una ruta inexistente lanza error (la clase base no hace nada); `makedir()` seguido de `exists()` devuelve `False`; `assure_remote_file` solo existe en `S3`.
- `aws.py:49, 285, 300, 308, 323, 337, 351, 388, 422, 471, 584, 633, 654, 682, 708, 794` — `except Exception` que devuelve `None`: un error de credenciales no se distingue de «sin resultado».
- `aws.py:283`, `:348` — `list_collections` y `list_faces` ignoran `NextToken`.
- `aws.py:357`, `:531-532` — `KeyError` posibles fuera del `try`.
- `aws.py:234-239` — los registros de Firehose se envían sin delimitador.
- `Mongo.py:43-46`, `:178-194` — `get_count` pasa a `count` argumentos de `find` (`sort`, `limit`, `skip`); `get_agg` devuelve siempre `None`.
- `DynamoDB.py:88-112` (leído) — `get_row` lee solo la primera página y no aplica límite.
- `Salesforce.py:69`, `:80-84`, `:172` — `FIELDS(ALL)` sin `LIMIT`; el orden conserva solo dos palabras (`Name DESC NULLS LAST` → `Name DESC`); los tipos de campo sin correspondencia dan entradas `None` en `meta`.
- `google.py:147-153`, `:190-193`, `:220`, `:231-246`, `:291-295`, `:349-366` (leído) — sin paginación en YouTube ni GA4; los resultados vacíos lanzan error; `YoutubeAnalytics.get_report` es un esbozo que devuelve `[]`.
- `simplecast.py:112`, `:123-124`, `:203`, `:288`, `:360` — sin paginación; una colección vacía lanza `AttributeError`.
- `apilayer.py:52`, `:55` — `.round(2)` destruye la precisión de los tipos de cambio (0,923456 → 0,92); `KeyError` si falta una divisa.
- `sendgrid.py:46`, `:63-74`, `:102` — el token de página se extrae con `.split('=').pop()`; `with_stats` con dos filas de estadísticas por envío lanza `ValueError`.
- `smtp.py:46-54`, `:8-11` — cabeceras sin escapar; tras un fallo de `login`, el cliente queda asignado y se reutiliza; no se llama a `Core.__init__`.
- `pipedrive.py:32`, `:48`, `:63-74` — `limit=1200` devuelve 500 filas; `KeyError: 'additional_data'` en respuestas sin paginación.
- `clevertap.py:194`, `:205` (leído) — `params['max_records']` sin valor por defecto; bucles de sondeo sin límite.
- `stripe.py:34-41`, `:62` — una fecha sin zona se convierte en hora local y una cadena, en UTC; `limit > 100` devuelve 100.
- `google.py:12` — `from typing import Self` exige Python 3.11 o superior; el resto del código usa `typing_extensions`.

`raise r.raise_for_status()` (DB-08) aparece también en `clevertap.py:40`, `pipedrive.py:24` y `apilayer.py:22`, pero protegido por `if not r.ok`, de modo que allí no puede llegar a `raise None`.

### 3.2 Sospechas sin confirmar

- Que AWS devuelva `ResourceAlreadyExistsException` ante un flujo duplicado, y que los workers de gunicorn arranquen realmente en el mismo segundo (SV-05).
- Que el adaptador `Mongo` funcione con el pymongo 3.12.0 fijado (se espera que sí, con avisos de deprecación).
- `google-ads` 28.0.0: que `developer_token` sea obligatorio, que `adwords.readonly` no sea un ámbito real y que la versión `v16` no esté incluida.
- `facebook-business`: el comportamiento de la API global por proceso (SV-16) y que la Marketing API v19.0 esté retirada.
- Límites del lado del servidor: máximo de 50 en YouTube, cierre de UA Reporting v4, `LIMIT ≤ 200` de SOQL con `FIELDS(ALL)`.
- Un s3fs más reciente (basado en aiobotocore) entraría en conflicto con `boto3==1.22.13`.

### 3.3 Compatibilidad de versiones

| Paquete | Fijado | Instalado | Resultado |
|---|---|---|---|
| pymongo | 3.12.0 | 4.16.0 | Roto con lo instalado: `collection_names` y `count` retirados, `ssl_ca_certs` rechazado, `bool(Database)` lanza `NotImplementedError` en el segundo `build()`. |
| dnspython | 1.16.0 | 2.8.0 | pymongo 4.16 exige `dnspython>=2.6.1`; la versión fijada solo encaja con pymongo 3.x. |
| boto3 | 1.22.13 | 1.42.88 | Sin llamadas rotas: todas las operaciones y parámetros usados existen en los modelos instalados. |
| s3fs | 0.4.2 | 0.4.2 | Lectura, escritura, listado, `glob`, copia y movimiento funcionan contra un S3 simulado con fsspec 2026.2.0. Sin mantenimiento desde 2020. |
| simple-salesforce, stripe, google-ads, google-analytics-data, google-api-python-client, facebook-business, sendgrid | varios | no instalados | Revisados solo por lectura. |

### 3.4 Mapa de uso

| Módulo | Quién lo usa |
|---|---|
| `services/aws.py` → `CloudWatchLogHandler` | Solo el arranque (`mtpy.py:10`, `:77`), cuando `CWL_GROUP` está definido. |
| `services/aws.py` → `SQS` | Nadie lo instancia; `worker.py:37` lee `app.qs`, que no se registra (FW-01). |
| `services/aws.py` → `Firehose`, `Rekognition`, `SNS`, `Translate`, `Comprehend`, `Lex` | Sin referencias. |
| `services/s3.py` | El arranque (`mtpy.py:12`, `:83`); pasa a ser `app.fs` cuando `S3_BUCKET` está definido, y entonces lo usan `data.py`, `dal/PostgreSQL.py`, `dataviz.py` y los pipelines. |
| `services/pushover.py` | `mtpy.py:11`, `:91` → `app.ps` → `Job.alert` (`worker.py:206-232`, llamado desde `:178`, `:180` y `:509`; `jobs/Test.py:7`). |
| `services/apilayer.py`, `clevertap.py`, `facebook.py`, `google.py`, `pipedrive.py`, `sendgrid.py`, `simplecast.py`, `smtp.py`, `stripe.py` | Sin referencias en código, configuración, despliegue ni cuadernos. |
| `dal/Mongo.py`, `dal/DynamoDB.py`, `dal/Salesforce.py` | Sin referencias estáticas; solo se cargarían si `DB_ADAPTER` o una entrada de `dbs` los nombrara. |

Los 25 cuadernos locales que llaman a `mtpy.run()` no referencian ninguno de estos módulos.
