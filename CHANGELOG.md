# Registro de cambios

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Sin publicar]

### Añadido

- Al crear o subir una capa de QGIS se llevan sus colores (símbolo único o por
  categorías de un campo que se sube: relleno, opacidad, borde y grosor) y sus
  grupos del árbol del proyecto, como carpetas en la web. Lo que no se puede
  llevar (graduado, por reglas) se avisa antes de subir. Necesita un servidor
  que lo entienda; uno anterior crea la capa como antes.
- El aspecto de la geometría del editor nuevo de LAD de la web: borde de los
  polígonos (sin borde, color y grosor), grosor de las líneas y borde de los
  puntos. Si el LAD no dice nada del borde, se ve como hasta ahora.
- "Condiciones combinadas…" en el menú de la capa: el mismo árbol de filtros
  que la web (y, o, grupos), guardado en la capa. Necesita un servidor que lo
  entienda; si no, la capa no abre en vez de abrir sin filtrar.
- Cada selección múltiple (un campo que guarda una lista, como "marked_as")
  trae al lado un campo de texto, "<campo>_texto", que se puede clasificar por
  categorías. Al escribir un valor que no está en la lista, QGIS avisa.
- Las capas se pueden abrir en metros (ETRS89 / UTM, el huso según dónde estén):
  casilla "Abrir las capas en metros" en el menú de la conexión. Al guardar
  vuelven a grados, que es como las guarda GreenCityControl.
- El paquete de pruebas lleva fijado el servidor de devel y se distingue del de
  producción; la contraseña provisional se cambia desde QGIS, como en la web.
- Sin permiso para crear capas en un mapa, "Crear capa" y "Subir capas" salen
  desactivadas, con el motivo, en vez de fallar al final de la subida.
- Cada petición lleva la versión del complemento en la cabecera
  `X-GreenCityControl-Plugin`; el servidor la añade al User-Agent que anota.
- Crear capas en GreenCityControl desde QGIS («Crear capa en este mapa…»): a
  partir de otra capa (formularios, partes, colores y, si se quiere, vistas) o
  con los campos de una capa de QGIS y sus elementos. Por encima de 2.000
  elementos suben como GeoPackage a trozos, en segundo plano.
- «Subir capas de QGIS a este mapa…»: varias capas de una vez, una detrás de
  otra; salen marcadas las seleccionadas en el panel de capas.
- Edición (fase 2): altas, cambios de atributos y de geometría y retiradas,
  guardados en Geosian en un lote todo o nada. Más de 300 cambios van en segundo
  plano; el reenvío de un guardado sin respuesta no se aplica dos veces.
- Conflictos: si otra persona cambió lo mismo, diálogo con quién y cuándo y
  elección por elemento.
- Fotos y archivos en las altas, subidos antes de guardar.
- Simbología de GCC a partir del esquema de cada capa, con los tamaños de la
  web, y etiquetas por defecto.
- Vistas de capa: en el panel, con su filtro (traducido a `attr__` como hace la
  web) y su estilo.
- «Añadir el mapa entero»: orden, carpetas, capas apagadas y vistas activas de
  las preferencias del usuario, y un fondo si el proyecto no lo tiene.
- Capas de más de 50.000 elementos por zona, con escala mínima calculada.
- Los LAD de un mapa se piden en paralelo: 50 capas en 1,4 s en vez de 17 s.
- Recargar el complemento recarga también el proveedor.

### Corregido

- Vaciar un campo de lista con un texto vacío (la calculadora de campos con '')
  daba "«Zona»: «» no está en su lista de valores" y no guardaba. Un texto vacío
  es dejar el campo vacío, igual que el nulo, y ya no se toma por un valor.
- Un nulo en la calculadora de campos vaciaba un campo en toda la capa sin
  avisar. Si un guardado deja vacío un campo que tenía valor en 10 elementos o
  más, QGIS pregunta antes, con el campo y cuántos. Cancelar no guarda nada y
  deja los cambios pendientes.
- En "Filtrar por partes y fechas…" se podía poner "> 1" en un campo de lista
  (como "Poda") y la capa se quedaba vacía. Ahora mayor y menor solo salen en
  números y fechas, y un campo con valores permitidos se elige de un desplegable.
- Quitar las condiciones dejaba la capa filtrada si seguían marcadas las fechas,
  que también filtran solas. Hay un botón "Quitar todos los filtros" que lo
  limpia todo, y la ventana avisa de que las fechas filtran.
- "Filtrar por partes y fechas…" podía cerrar QGIS de golpe en Windows al
  aplicar el filtro: el diálogo se abría dentro de la acción del menú de la capa,
  y QGIS borra ese menú al cerrarlo. Ahora se abre justo después y se suelta al
  cerrarlo, en vez de quedarse en memoria.
- El editor de las selecciones múltiples (como "marked_as") salía vacío: lo que
  se escribía no se guardaba, sin ningún aviso, y si el elemento ya tenía
  valores se guardaba vacío. Ahora enseña lo que hay y guarda lo escrito.
- Guardar la ficha de un elemento después de cambiar un campo borraba los
  números guardados como texto ("0-5 m" en la altura): su editor no sabe
  enseñarlos y los devolvía vacíos. Ahora se conservan.
- Al subir una capa en metros, un polígono válido en su sistema podía cortarse a
  sí mismo al pasarlo a grados (una esquina que retrocede milímetros sobre su
  borde). GreenCityControl rechazaba el lote entero y la capa nueva se quedaba
  vacía. Ahora se corrige al pasarlo a grados y se dice cuántos. Si la geometría
  ya está rota en QGIS, se avisa antes de crear la capa, con el elemento.
- Cuando GreenCityControl rechaza una geometría, el aviso dice dónde está.
- Lo mismo al guardar una edición en una capa abierta en metros (pegar, dibujar,
  mover vértices): el polígono que se corta al pasarlo a grados se corrige en vez
  de tumbar el guardado. Y la corrección ya no deja una parte suelta sin área.
- El estilo por defecto no pintaba los valores de una selección múltiple: en
  QGIS 4 una lista no se convierte en texto. Ahora casa como en la web, y una
  lista vacía cuenta como vacía.
- Al guardar un cambio en bloque rechazado, la barra nombraba solo el primer
  elemento. Ahora salen juntos todos los que tienen el mismo error, y el motivo.
- Datos que no casan con su campo, como "0-5 m" en un campo de número, ya no
  cierran QGIS al guardar: se conservan si no se tocan y, si se escriben
  nuevos, la confirmación se para con el motivo. Reescribir lo que ya había no
  cuenta como cambio.

Encontrado al probarlo por primera vez contra un Geosian real:

- El doble factor no funcionaba. El código iba a `/users/login/verify-2fa`, sin
  la barra final, y la redirección del servidor acababa en «Protocolo
  desconocido». Además viajaba en el campo `otp` y el servidor lo espera en
  `otp_code`.
- Las capas se abrían sin tipo de geometría y el mapa salía en blanco. El
  detalle `/layers/<id>/` no devuelve `tile_metadata`; ahora se toma del listado
  de capas del mapa, que sí lo trae.
- `make install` enlazaba siempre en el perfil de QGIS 3. Ahora pregunta la
  versión al PyQGIS instalado y usa `QGIS3/` o `QGIS4/`.

### Añadido

- Proveedor de datos `geosian://` registrado en QGIS, de solo lectura.
- Cliente de la API con dos transportes: la pila de red de QGIS (respeta proxy y
  certificados) y la biblioteca estándar (pruebas y uso fuera de QGIS).
- Autenticación con usuario y contraseña, incluido el doble factor. El token se
  guarda en el gestor de autenticación de QGIS y, si no hay contraseña maestra,
  solo en memoria.
- Conexiones guardadas por nombre. La URI de las capas referencia la conexión,
  así que un proyecto `.qgs` no lleva dentro ni la dirección ni la credencial.
- Traducción del esquema de atributos (LAD) a campos, tipos, alias, listas de
  valores, obligatoriedad, campos de solo lectura y formularios con pestañas.
- Visibilidad condicional: los once operadores de `visible_if` se traducen a
  expresiones de QGIS.
- Panel de mapas y capas, con carga a demanda y apertura con doble clic.
- Recuento y extensión desde los metadatos de la capa, sin descargar datos.
- Valores únicos servidos desde el esquema cuando el campo declara sus valores
  permitidos, para que la simbología graduada no se descargue la capa entera.
- Batería de 64 pruebas, 25 de ellas contra QGIS real con un servidor que imita
  la API.

### Notas de la versión

- Las capas se abren en modo consulta. La edición es la fase 2 y llega con el
  bloqueo optimista, para no pisar el trabajo de otros.
- Las capas grandes se descargan enteras la primera vez que se piden datos: la
  carga por recuadro visible depende de que la API acepte un filtro espacial.
