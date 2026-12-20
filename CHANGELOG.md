# Cambios

## 0.13.2 · 20 de diciembre de 2026

- **Arreglado: los nombres de las voces no se guardaban.** En «Revisar», al escribir el nombre de una voz y pulsar Intro, la ventana se cerraba sin guardar (Intro pulsaba el primer botón, «Cerrar»). Ahora Intro guarda los cambios. Lo mismo pasaba en otras ventanas con casillas de texto (por ejemplo, al renombrar un expediente con Intro se cancelaba): ahora Intro acepta o no hace nada, nunca cierra perdiendo lo escrito.
- Si se cierra la revisión de una transcripción con cambios sin guardar (con Esc o con la ×), pregunta antes: «Guardar y cerrar» o seguir editando.
- **Más parecida a la aplicación de escritorio de Claude:**
  - En una conversación nueva, la caja de escribir está en el centro, debajo del nombre del expediente, y las ideas para empezar aparecen debajo, como botones pequeños.
  - La caja de escribir tiene un «+» para añadir documentos al expediente; la pista del dictado solo aparece mientras se dicta.
  - Debajo de cada respuesta, un botón para copiarla.
  - La barra lateral se puede ocultar con el botón de arriba a la izquierda o con ⌘. (Ctrl+. en Windows), y lo recuerda.
  - Las ventanas tienen una × arriba a la derecha para cerrarlas.
  - El botón de seudonimizar del panel de documentos es más discreto.

## 0.13.1 · 20 de diciembre de 2026

- **Arreglado:** en «Rellenar una plantilla», un dato que no se encontraba descolocaba su fila (la etiqueta, la casilla y la nota salían centradas y separadas del resto). Ahora se ve como las demás, con la casilla en ámbar para que se note que falta.

## 0.13.0 · 20 de diciembre de 2026

- **Resumen de un juicio o de una grabación.** Junto a cada grabación transcrita hay un botón «Resumen». Seudónimo lee la transcripción y prepara un acta de trabajo: qué ha pasado, qué sostiene cada persona y, por apartados (lo que pide y alega cada parte, la prueba, lo que declara cada uno, las incidencias, las conclusiones y lo que acuerda el tribunal), cada momento importante con su minuto y, si la hay, la frase exacta para citarla. Para reuniones, llamadas y notas de voz: lo que se cuenta, lo que se pide, lo que se acuerda y lo que queda pendiente. El minuto y quién habla los pone el programa; las frases entre comillas solo se guardan si están tal cual en la transcripción, y las cifras que no aparecen se marcan «comprobar». Queda en un Word junto a la transcripción.
- **Ordenar lo que manda el cliente y la cronología.** Seudónimo reconoce qué es cada documento del expediente (contrato, nómina, carta de despido, parte de baja, vida laboral, correo, foto de WhatsApp…), busca su fecha y propone un nombre claro. Se revisa (tipo, nombre y orden) y, al pulsar «Ordenar», hace copias numeradas en una carpeta «Ordenados» junto a los documentos, con un índice en Word y la cronología del asunto (cada hecho con su fecha y de qué documento y página sale). Una fecha que no está escrita en el documento se marca en rojo. Los originales no se tocan.
- **Comparar dos versiones.** El borrador y la carta definitiva, el contrato y el anexo…: las diferencias, palabra a palabra, las calcula el programa (en rojo tachado lo que se quita, en verde lo que se añade) y el modelo explica en una frase los cambios que más pesan (fechas, cuantías, causas, plazos). Word en «Comparaciones».
- **Rellenar plantillas.** Cualquier Word con huecos entre dobles llaves ({{Nombre de la persona trabajadora}}, {{Fecha de efectos del despido}}…) se rellena con los datos de los documentos del expediente. Antes de crear el Word se ve cada valor, de qué documento y página sale y si en otro documento pone otra cosa; un valor solo se acepta si está escrito tal cual en el documento. Viene una plantilla de ejemplo, la «Ficha del asunto». Word en «Rellenados».
- **Buscar en todos los expedientes.** Arriba a la izquierda: en qué expediente y documento aparece una palabra o una frase exacta (entre comillas), sin importar mayúsculas ni tildes, también en las transcripciones. Para poder buscar, el texto de cada documento se lee poco a poco cuando el ordenador está libre y se guarda cifrado con la clave de su expediente; se puede apagar y borrar en «Ajustes › Buscar en todos los expedientes».
- **Que se sepa lo que hay.** Un botón «Herramientas» encima de la lista de documentos las reúne todas con una frase de qué hace cada una. Seudónimo propone la herramienta que viene bien en cada momento (una grabación sin transcribir, una transcripción sin resumen, documentos sin ordenar, dos versiones de un documento…), con «No, gracias» para que no vuelva a salir. El asistente explica lo que sabe hacer y, si se le pide «hazme el resumen del juicio» o «compara el borrador con la carta», deja el botón para abrir la herramienta. Al actualizar, una ventana cuenta las novedades, y hay un **expediente de ejemplo** con documentos y una grabación inventados para probarlo todo (también en la pantalla de bienvenida y en Ajustes).
- **Arreglado:** en la 0.12.0, «Abrir Word», «Ver en el Finder» y los subtítulos de una transcripción no se abrían («Solo se pueden abrir los resultados de Seudónimo»), porque la carpeta «Transcripciones» no estaba entre las que la aplicación deja abrir.

## 0.12.0 · 20 de diciembre de 2026

- **Transcribir grabaciones, con las voces separadas.** Las grabaciones y vídeos que estén en las carpetas del expediente (juicios, conciliaciones, reuniones, llamadas, notas de voz de WhatsApp…) aparecen en el panel, en «Grabaciones», con el botón «Transcribir». Seudónimo escribe todo lo que se dice, con el minuto de cada intervención, y separa la voz de cada persona («Hablante 1», «Hablante 2»…). El resultado queda en una carpeta «Transcripciones» junto a la grabación: un Word con quién interviene y la transcripción, y unos subtítulos (.srt) para ir al momento exacto. Todo se hace en este ordenador; la grabación no sale de él. Admite MP3, M4A, WAV, OGG y OPUS (notas de voz de WhatsApp), AAC, FLAC, WMA y el sonido de vídeos MP4, MOV, MKV, AVI, WMV o WEBM.
- **Dos calidades.** «Rápida» (modelo *small*) o «Precisa, recomendada para juicios» (modelo *large-v3-turbo*, que entiende mejor nombres, cifras y voces lejanas). En un Mac con chip Apple, media hora de grabación se transcribe y se separa en unos dos minutos y medio con la rápida; en un Windows sin tarjeta gráfica tarda bastante más. Se puede decir cuántas personas hablan o dejar que Seudónimo lo averigüe.
- **Revisar la transcripción.** Con «Revisar» se pone el nombre o el papel de cada voz («Magistrada», «Letrado de la parte actora», «Testigo»…), que pasa al Word y a los subtítulos. «Proponer quién es cada uno» deja que el modelo de IA lo sugiera a partir de lo que dice cada voz. Se puede cambiar quién dice cada intervención, dividir una intervención en la que hablan dos personas («Dividir aquí»), unir dos voces que son la misma persona («Es la misma persona que…»), corregir el texto escribiendo encima y buscar en la transcripción.
- **Seudonimizar la transcripción.** El botón «Seudonimizar» añade el Word de la transcripción al expediente y saca su copia sin datos personales, como con cualquier documento, para trabajarla con otra IA.
- Para separar las voces se descargan una sola vez unos 46 MB de modelos (segmentación pyannote 3.0 y huellas de voz TitaNet-S), la primera vez que se transcribe. La transcripción usa los mismos modelos de voz que el dictado.

## 0.11.2 · 18 de diciembre de 2026

- **OCR en Windows.** En algunos equipos con Windows, al seudonimizar un documento escaneado salía «El OCR ha fallado: Error opening data file …\tessdata/spa.traineddata». La ventana pasaba la carpeta del programa en un formato de ruta larga («\\?\C:\…») que Tesseract no sabe abrir. Ahora se le pasa una ruta normal y, si aun así no puede abrir sus idiomas, Seudónimo los copia a una carpeta sencilla y lo vuelve a intentar solo.
- **Cuando el modelo se cae.** Si el proceso del modelo de Ollama se cierra de golpe a mitad de un trabajo (casi siempre por falta de memoria), Seudónimo espera unos segundos y lo reintenta una vez pidiendo menos memoria. Si vuelve a pasar, explica qué hacer en lugar de enseñar el error técnico («error reading llama-server response…»).

## 0.11.1 · 17 de diciembre de 2026

- **Modo claro u oscuro, a elegir.** En «Ajustes › Apariencia» se puede elegir «Claro», «Oscuro» o «Como el sistema» (lo de siempre: sigue el modo del Mac o de Windows). Se aplica al momento, también a la barra de título de la ventana, y se recuerda al volver a abrir Seudónimo. Las páginas de los documentos se siguen viendo en blanco con los tachones en negro.

## 0.11.0 · 17 de diciembre de 2026

- **Interfaz renovada.** Seudónimo estrena un aspecto más limpio y sereno, con las mismas funciones en el mismo sitio. La barra lateral tiene arriba el botón «Nuevo expediente», debajo la lista de expedientes y abajo el estado del motor y «Ajustes». El cuadro para escribir es una tarjeta con el botón de enviar redondo. Los documentos del panel llevan un icono y un punto de color según su estado, y sus acciones caben en una sola línea («Carpeta ▾» pasa a ser «⋯»). Los diálogos, menús y avisos tienen esquinas más suaves y el fondo se difumina al abrirlos. El modo oscuro se ha repasado entero. Los tachones de las páginas siguen siendo negros en los dos modos.

## 0.10.8 · 17 de diciembre de 2026

- **Doble clic en una palabra.** Al hacer doble clic en una palabra del visor, a veces se colaba también la palabra anterior («Tapar «de pisos,»» al pulsar en «pisos,»), porque la selección rozaba el espacio que la separa. Ahora solo cuenta la palabra pulsada.

## 0.10.7 · 17 de diciembre de 2026

- **Tapar en documentos con marca de agua.** En los PDF con una marca de agua en diagonal (por ejemplo, «DOCUMENTO FICTICIO»), la marca ocupaba en el visor un recuadro enorme por encima del texto: al pasar por las palabras no salía la cruz del rotulador, había que empezar a arrastrar desde fuera, y el doble clic en una palabra cogía la marca de agua («Tapar «la DOCUMENTO»») y la resaltaba como un cuadro grande. Ahora el visor no tiene en cuenta el texto girado o gigante (marcas de agua, textos verticales del margen): el doble clic coge la palabra en la que se pulsa y el rotulador funciona encima de la marca de agua. Lo de debajo de una marca se sigue pudiendo tapar con el rotulador.

## 0.10.6 · 17 de diciembre de 2026

- **Lo tapado a mano entra en la clave.** Las zonas tapadas con el rotulador en el visor de páginas no figuraban en la tabla de correspondencias: en la copia ponían «[TAPADO]», sin etiqueta ni equivalencia. Ahora cada zona lleva su propia etiqueta y aparece en la tabla con lo que tapa en el original (por su capa de texto o, en los escaneados, por el OCR) y «Tapado a mano» como origen:
  - si lo tapado ya era un dato detectado («María López»), la zona lleva su etiqueta ([PERSONA_001]);
  - si es un texto nuevo, una etiqueta propia ([OTRO_001], o [DNI_001] si es un DNI, [IBAN_001] si es una cuenta…), que comparten todas las zonas con el mismo texto;
  - si no hay texto (una foto, un sello, una firma), una entrada «Zona tapada a mano sin texto legible (página N de «documento»)».
- Al quitar una zona con ✕, sale de la tabla. En el visor, la zona muestra su etiqueta, y en «Datos tapados» figura con la nota «tapado a mano» (se destapa con ✕ sobre la zona, no con «Dejar a la vista»).
- Las zonas que ya estaban tapadas antes de esta versión entran en la tabla la próxima vez que se rehaga la copia de ese documento: al tapar o quitar cualquier zona en él, o al volver a seudonimizarlo.

## 0.10.5 · 7 de diciembre de 2026

- **Actualizar en Windows sin ventanas negras.** Al pulsar «Actualizar», el guion que espera a que se cierre la aplicación abría en Windows 11 una ventana de terminal negra (titulada, por ejemplo, «find "11828"»), que parecía un error. Ahora se ejecuta oculto. Además espera también a que se cierre el motor interno de la aplicación antes de instalar (antes podía quedarse abierto y el instalador no podía sustituir sus archivos) y, si algo no se cierra en un minuto, lo cierra él.
- Esta mejora se nota a partir de la siguiente actualización: para pasar a esta versión desde Windows, si aparece la ventana negra, se puede cerrar y, si la aplicación no se ha actualizado, instalar a mano la última versión desde la página de descarga. Los expedientes se conservan.

## 0.10.4 · 4 de diciembre de 2026

- **OCR en Windows con tildes en la ruta.** En Windows, los documentos escaneados fallaban con «Error opening data file …\\Seud?nimo\\…\\spa.traineddata»: la aplicación se instala en una carpeta «Seudónimo», con tilde, y Tesseract abre sus archivos con funciones de Windows que no entienden las tildes. Ahora Tesseract solo recibe rutas sin tildes: el nombre corto de la carpeta que da Windows o, si no lo hay, una copia de los idiomas en una carpeta sin tildes (una sola vez). Cubre también a quien tenga un usuario de Windows con tilde o eñe.
- **Crear carpetas.** Desde el chat: «guárdalas en una carpeta nueva que se llame Despido López, en Documentos»; la tarjeta dice que se creará la carpeta y Seudónimo la crea al confirmar (el nombre se limpia de signos que Windows o el Mac no admiten). En las ventanas para elegir carpeta aparece también el botón «Nueva carpeta».

## 0.10.3 · 29 de noviembre de 2026

Últimos ajustes del caso sintético tras la prueba con el expediente de adaptación de jornada:

- **Profesión sin género.** «Técnica en prevención» delataba el sexo; ahora «técnica», «médica», «ingeniera», «abogada», «psicóloga»… seguidas de su especialidad («en», «superior», «de prevención», «de familia»…) se escriben con el nombre genérico de la categoría. «La oficina técnica» o «la mecánica del vehículo» no se tocan.
- **Parentesco.** «La persona ascendiente (o descendiente, o progenitora) de primer grado» pasa a «un familiar de primer grado»: se conserva el grado, que en el art. 34.8 ET importa, pero no si es el padre, la madre o un hijo.
- **Cuestiones de la materia.** Las cuestiones a analizar ya no traen conceptos de otra materia (en la prueba proponía la «base reguladora» en una adaptación de jornada). En la conciliación, el plazo del art. 139 LRJS se trata como de caducidad.

## 0.10.2 · 29 de noviembre de 2026

- **«Datos que no constan», fiable.** Al preguntar al modelo qué datos faltan, daba por ausentes casi todos (en la prueba, 6 de 7 que sí estaban en el dossier). Ahora se le pregunta al revés: en qué hecho consta cada dato, con su número; falta solo lo que no sabe situar en un hecho que exista. En la prueba, de 6 «faltan» se pasó a 1 («Razones de la empresa», que de verdad no constaban: la empresa concedió la medida).
- **Aviso de permiso también al seudonimizar.** Tras actualizar, macOS vuelve a pedir permiso para leer Descargas, Escritorio o Documentos, y la seudonimización se quedaba en «preparando una copia de trabajo…» sin decir por qué. Ahora dice qué carpeta espera permiso y qué hay que pulsar, y ese tiempo no cuenta para el tope por documento (como ya hacía el caso sintético).

## 0.10.1 · 29 de noviembre de 2026

Ajustes tras probar todo con un expediente nuevo (un dossier de 10 páginas sobre una adaptación de jornada del art. 34.8 ET):

- **Correos sin dominio.** Un correo escrito como «nombre.apellido@», sin nada detrás (el documento lo cortaba), no se reconocía como correo y quedaba a la vista. Ahora se tapa.
- **Fechas de los periodos.** «15-17/10/2026» salía en el caso sintético como «15/17/2010»; ahora la fecha es la del primer día y el periodo queda en el hecho. Una fecha con un mes imposible ya no se escribe.
- **Años que no están en el documento.** En una tabla de mensajes con fechas sin año («21/09»), el modelo les puso 2024 a todas; ahora se toma el año con el que esa fecha aparece en el resto del documento (en la prueba, 27 fechas corregidas). Así, además, los mensajes y la cronología del mismo día se reconocen como un solo hecho.
- **Clasificación de los hechos.** Lo que no habla de dinero ya no se clasifica como «retribuciones», sino como relación laboral.
- **Redacción.** «De el» → «del», «a el» → «al», la misma expresión repetida en una enumeración («de un familiar, de un familiar») y la mayúscula al principio de cada hecho.
- **Nuevo tipo de asunto: adaptación de jornada o conciliación.** Busca la solicitud y lo que se pide, a quién se cuida y por qué, la negociación y cada propuesta, la respuesta de la empresa y sus razones, el acuerdo y el plazo de la demanda del art. 139 LRJS.

## 0.10.0 · 29 de noviembre de 2026

Cuatro mejoras del caso sintético:

- **Revisar y corregir dentro de la aplicación.** Nuevo botón «Revisar y corregir»: cada hecho se ve con su fecha y su fuente, se puede reescribir, cambiar de fecha, dar por bueno o quitar, y también el resumen. «Ver en el original» abre al lado la página del documento original de la que sale el hecho, con sus cifras y fechas señaladas en amarillo (o avisa de que no aparecen en esa página), y se puede pasar a la anterior o la siguiente. Con «Solo lo que hay que comprobar» se ven únicamente los hechos con aviso. Al guardar, el Word y el PDF se vuelven a generar en el mismo sitio; lo escrito a mano pasa por la misma limpieza que el resto (datos del expediente, reglas y el modelo), por si se cuela un nombre. La página del original solo se ve dentro de la aplicación.
- **Segunda lectura de las nóminas.** Cada página de nómina se vuelve a leer pidiendo solo el periodo, el total devengado, el total a deducir, el líquido y la base de cotización. Se aceptan únicamente las cifras que están en la página, y se comprueba que el devengado menos las deducciones dé el líquido. El hecho de esa nómina se reescribe con esas cifras («Nómina de agosto de 2026: total devengado de…, total a deducir de…, líquido a percibir de…»), en lugar del de la primera lectura, que solía tomar el total a deducir por el líquido. Como el OCR de un recibo escaneado mezcla los rótulos, las cifras se identifican por aritmética: se buscan en el pie las tres que cumplen devengado = deducciones + líquido, se prefiere la que tiene como devengado la base sujeta a IRPF y se descarta la suma del bloque de bases (remuneración + prorrata = base de cotización), que también cuadra y engañaba al modelo. También se recomponen las cifras que el OCR parte con un espacio («2. 751,60»). En la prueba con las siete nóminas del expediente de 35 páginas, las siete salen con las cuatro cifras correctas. Si en alguna no se encuentra un trío que cuadre, no se adivina: todas sus cifras llevan «comprobar».
- **Elegir qué documentos entran.** Antes de crear el caso, una lista con casillas para dejar fuera lo que no haga falta (nóminas repetidas, documentos de otro asunto).
- **Tipo de asunto.** Incapacidad o Seguridad Social, despido o sanción, reclamación de cantidad o general (por defecto, el del expediente). Según el asunto, el modelo busca especialmente unos datos (en una incapacidad, la profesión habitual, cada informe médico, el dictamen, la notificación y la base reguladora; en un despido, la causa, la fecha de efectos, la antigüedad y el salario), el resumen y las cuestiones se centran en ellos, y el informe trae una sección nueva, «Datos que no constan en los documentos», con los que faltan.

## 0.9.3 · 29 de noviembre de 2026

- **Aviso cuando macOS pide permiso.** La primera vez, y tras cada actualización, macOS pregunta si Seudónimo puede leer el Escritorio, Documentos o Descargas; mientras ese aviso está abierto (a veces detrás de otras ventanas) la lectura se queda parada sin dar error, y el caso sintético se quedaba en «Leyendo el documento 1 de 7». Ahora, si abrir un archivo tarda más de cuatro segundos, la ventana dice qué carpeta está esperando permiso y que hay que pulsar «Permitir»; en cuanto se concede, sigue sola.

## 0.9.2 · 29 de noviembre de 2026

Tres mejoras de fiabilidad del caso sintético:

- **Las tablas escaneadas se leen por filas.** El OCR de una nómina escaneada lee por columnas: primero todos los conceptos y luego una ristra de cifras sueltas, así que el modelo no sabía qué cifra era de qué concepto e intercambiaba importes. Ahora cada página escaneada se recompone por la posición del texto: «SALARIO BASE | unidades | precio | importe» vuelve a estar en una sola línea, y la fila de cifras queda justo debajo de la de sus rótulos.
- **Cada cifra, en la fila de su concepto; cada fecha, en su documento.** Además de buscar cada importe en el original, se comprueba que el que el hecho atribuye al salario base, al plus de transporte, a la antigüedad, a la retención, al líquido o al total devengado esté en la fila de ese concepto o bajo su rótulo; y que cada fecha esté en el documento (o, si es el primer o el último día de un mes, que el documento nombre ese mes). En la prueba cazó tres nóminas en las que el modelo había dado como «líquido» el «total a deducir», y un «agosto de 2024» que era de 2026. Lo que no cuadra lleva «comprobar».
- **Datos que no coinciden entre documentos.** Si la categoría profesional, la fecha de antigüedad, la de alta, la base reguladora o la contingencia salen con valores distintos según el documento, el informe lo dice en una sección propia con cada valor y su fuente («empleados administrativos» en el Doc. 1, «auxiliar administrativo» en el Doc. 3), en lugar de quedarse con uno.
- **«Comprobar riesgo» sobre el propio informe.** Antes de guardarlo se analiza si alguien del entorno podría reconocer a la persona y se generaliza lo que no hace falta para el caso: la situación familiar se escribe sin parentesco («el fallecimiento de su madre» → «el fallecimiento de un familiar», que conserva el duelo), el origen, y el ser «la única» o «la más…». La edad, las fechas, los importes, el puesto, la lateralidad y todo lo clínico (síntomas, diagnósticos, tratamientos) se quedan siempre: en una prueba, el análisis quiso convertir la descripción de los síntomas en «una descripción de sintomatología», y por eso lo clínico queda excluido. En la ventana se ve qué se ha generalizado (solo lo ves tú).
- Tarda algo más (en la prueba de 35 páginas, unos 20 minutos en lugar de 13).

## 0.9.1 · 29 de noviembre de 2026

Ajustes del caso sintético tras probarlo con un expediente real de incapacidad permanente de 35 páginas escaneadas:

- **No se queda colgado.** En una parte del expediente el modelo se quedó escribiendo sin parar (más de diez minutos). Ahora cada respuesta tiene un tope; si llega cortada o vacía, el trozo se parte en dos y se vuelve a pedir, y si un trozo sale vacío se pregunta página a página (una hoja de protección de datos hacía que se perdiera el acuse de notificación de la página siguiente, del que depende el plazo).
- **Menos ruido, mismos hechos.** De cada nómina sale un solo hecho (periodo, total devengado, base de cotización y líquido), sin cuotas de la empresa ni deducciones una a una; de un certificado fiscal, lo percibido y lo retenido; fuera el texto genérico de los impresos (obligación de declarar la renta, protección de datos, instrucciones de la sede electrónica). Hechos repetidos con otras palabras se cuentan una vez. En la prueba, de 154 hechos a unos 75, con la misma información útil.
- **Fechas honradas.** Los datos permanentes (diagnóstico de base, categoría, régimen) ya no llevan la fecha del documento; si solo consta el mes, se escribe «05/2026» en lugar de inventar el día; se recogen las fechas de notificación o acceso a cada resolución. Nueva sección «Retribuciones, nóminas, bases de cotización y datos fiscales».
- **Cifras comprobadas contra el original.** El modelo puede copiar mal un importe de una nómina escaneada (en la prueba, 1.705,81 en lugar de 1.705,85). Cada importe de cada hecho se busca ahora en el documento original; si no aparece, el hecho lleva «comprobar» y la cifra, y la ventana dice cuántos hay. También se avisa si el resumen trae una cifra que no está en ningún hecho, y el resumen ya no añade calificativos que no estén en los hechos (decía «base reguladora mensual» de una base diaria).
- **Más cosas que delataban a la persona:** organismos que dicen la comunidad o la isla («el cabildo», «Servicio Canario de la Salud», «Gobierno de…», «Ayuntamiento de…») pasan a «una administración pública», «el servicio público de salud»…; gentilicios fuera; anticonceptivos y tratamientos hormonales o de próstata se quitan de la lista de medicación (el resto se conserva con su dosis); las categorías en femenino («auxiliar administrativa», «la jefa») se escriben con el nombre genérico de la categoría. Arreglado «en la su centro de trabajo».

## 0.9.0 · 29 de noviembre de 2026

- **Caso sintético.** Un botón nuevo, «Caso sintético» (en la lista de documentos y en «Expediente ▾»), convierte el expediente en un informe nuevo para trabajarlo con otra IA: cuenta el caso con todo lo que hace falta (fechas exactas, resoluciones y su sentido, prestaciones, bases reguladoras y cuantías, diagnósticos, síntomas, limitaciones, profesión, plazos y normas citadas) y sin nada que permita saber de quién se habla: ni nombres, ni sexo, ni nacionalidad, ni empresa, mutua u hospital, ni lugares, ni DNI, NAF, números de expediente o de registro, teléfonos o cuentas. La fecha de nacimiento se convierte en edad. Se hace en el ordenador con el modelo local, a partir de los documentos originales (por eso las fechas y cuantías son las exactas aunque en la copia estuvieran tapadas).
- El informe trae un resumen, la cronología (fecha, hecho y de qué documento y página sale: «Doc. 2 · pág. 3»), los hechos sin fecha agrupados por materia y unas cuestiones a analizar. Se guarda en Word y en PDF en «Seudonimizados/Casos sintéticos», junto a los originales (o en la carpeta de resultados del expediente), y se puede copiar de una vez para pegarlo en otra IA. Los nombres de los archivos no salen en el informe: qué archivo es cada «Doc.» solo se ve dentro de la aplicación.
- Antes de guardarlo, el texto pasa por tres filtros: los datos ya tapados en el expediente, las reglas de identificadores (DNI, teléfonos, cuentas, domicilios, provincias, islas y los municipios más habituales) y una pasada del modelo para cazar nombres sueltos. También se quitan los tratamientos («Doña», «Sr.») y se cambian «la trabajadora», «el beneficiario»… por su forma neutra. Lo redacta un modelo de IA: hay que leerlo antes de usarlo.

## 0.8.4 · 28 de noviembre de 2026

- **Revisión de la copia a lo ancho.** En un expediente con un solo documento, la lista de documentos de la izquierda se oculta y la página se quedaba en una columna estrecha; con «Datos tapados» abierto, la lista de datos acababa en una tira de unos 50 píxeles con su propia barra de desplazamiento, y a su derecha quedaba un hueco vacío. Ahora cada pieza tiene su columna fija: la página ocupa todo el centro y «Datos tapados», su columna de la derecha.

## 0.8.3 · 28 de noviembre de 2026

- **¿Llega este ordenador?** Antes de instalar Ollama y de descargar el modelo, Seudónimo comprueba el ordenador y lo dice con un semáforo: verde (cumple), amarillo (funciona, con matices) o rojo (no llega), con el motivo en una frase. Mira la memoria (se recomiendan 16 GB; con 8 o menos no funciona), el espacio libre (unos 16 GB para Ollama y el modelo), el procesador (en Mac, chip Apple; en Windows, 64 bits), la tarjeta gráfica en Windows (sin una que acelere la IA, funciona pero más despacio) y si Windows está al día. «Ver detalles» enseña cada dato; también en «Ajustes › Comprobar este ordenador» y en «Modelos y dictado». Si sale rojo, los botones pasan a «… de todas formas», para que nadie se baje 8 GB sin saberlo. Nada de esto sale del ordenador.
- Descarga: la página del proyecto tiene arriba una sección «Descargar» con enlaces que dan siempre la última versión (`releases/latest/download/Seudonimo-Windows.exe` y `Seudonimo-Mac.dmg`).

## 0.8.2 · 27 de noviembre de 2026

- **Seleccionar varias palabras, una frase o un párrafo y tapar de una vez.** Al arrastrar sobre la página era fácil empezar o acabar a mitad de una palabra, y entonces no se tapaba nada (solo funcionaba palabra a palabra con el doble clic). Ahora la selección se ajusta siempre a palabras enteras y se ve resaltado exactamente lo que se va a tapar. Unas pocas palabras (un nombre, una frase corta) se tapan como dato, en esta copia y en las demás del expediente; un párrafo o más de dos líneas de un PDF se tapan línea a línea con un recuadro en esa copia, con un solo «Tapar» y un solo «Deshacer». En Word y PowerPoint, una frase larga se apunta línea a línea para que se encuentre en su párrafo.
- Los recuadros tapados a mano se ven en la revisión como el tachón que son, con su rótulo.

## 0.8.1 · 27 de noviembre de 2026

- **Una sola vista en la revisión.** Desaparecen los botones «Página | Texto»: la copia se ve como página, tal como ha quedado, y encima lleva una capa de texto invisible, así que el doble clic sobre una palabra y «Tapar» funcionan directamente sobre la página, igual que el rotulador. Las etiquetas («Persona 1»…) se ven sobre sus recuadros y se pueden pulsar. Los documentos que no tienen página (texto, correos) se siguen viendo como texto.
- **Word, PowerPoint y Excel también se ven como página** si en el ordenador está Microsoft Office (o Pages, en Mac): es el propio programa el que dibuja la copia, en este ordenador, para enseñarla. La primera vez tarda unos segundos y puede verse abrirse el programa. El rotulador sigue siendo solo para PDF; en Office se tapa con el doble clic.
- Arreglado: en la aplicación de escritorio las páginas salían en blanco (la ventana no permitía mostrar las imágenes cargadas con el token).
- «Ver en el Finder» y «Guardar en…» también arriba, en la revisión; en la lista de documentos, el botón «⋯» pasa a llamarse «Carpeta ▾».

## 0.8.0 · 27 de noviembre de 2026

- **Visor de páginas con rotulador.** La revisión de un PDF (también las fotos y los escaneos, que se convierten a PDF) enseña la página tal como ha quedado, con los tachones. Para tapar algo que falta, se arrastra el ratón por encima, como con un rotulador: la zona se tapa en el acto con un recuadro «Tapado», se puede quitar (✕ al pasar el ratón) y queda guardada en el expediente, de modo que se mantiene si la copia se vuelve a generar. El texto que había debajo desaparece del archivo. Un selector «Página | Texto» permite seguir viendo el texto con las etiquetas; los documentos de Office se ven en texto.
- La vista de texto de una copia ya no repite el contenido de las páginas tachadas (antes se leía dos veces: la capa de texto y la imagen).
- Robustez: la biblioteca de PDF ya no se usa desde dos hilos a la vez (podía cerrar la aplicación al abrir varias páginas mientras un trabajo tachaba otro documento). Y si la aplicación se cierra y se abre enseguida, vuelve a usar el mismo puerto.

## 0.7.0 · 27 de noviembre de 2026

Menos pasos y palabras más claras, para que se use sin explicaciones.

- **«Tapar» tapa de una vez.** En la revisión, al tapar una palabra (o dejar a la vista una etiqueta) la copia se rehace en el acto y aparece «Deshacer». Desaparecen los cambios pendientes y los botones «Rehacer esta copia» y «Rehacer todas»; si una copia se abrió antes que un cambio, un solo botón, «Actualizar esta copia».
- **Sin confirmaciones** para lo que no toca los originales: «Seudonimizar», volver a leer páginas y lo que se pide en el chat se ejecutan directamente (siempre con «Cancelar» a la vista). Se sigue confirmando lo que no tiene vuelta atrás (borrar un expediente, destruir la clave).
- **«Comprobar riesgo» a la vista** en cada documento terminado y en la tarjeta «Listo». El cuadro habla claro: un semáforo, «Se ve «54 años», se cambiaría por «entre 50 y 59 años»», un interruptor por dato y un botón «Aplicar». La propuesta se puede cambiar pulsándola.
- **Etiquetas en lugar de códigos** en la revisión: «Persona 1», «Empresa 1», «DNI / NIE 1» (el archivo sigue llevando [PERSONA_001]…). «Dejar a la vista» en vez de «Descartar», «clave para recuperar los nombres» en vez de «tabla de correspondencias».
- **La revisión se abre dentro de la ventana**, con la lista de documentos del expediente a la izquierda y los «Datos tapados» plegados hasta que se piden.
- **Un expediente es un chat.** La columna izquierda ya no acumula conversaciones; las anteriores están en «Expediente ▾ › Conversaciones anteriores».
- **Guía en tres globos** la primera vez (añadir, seudonimizar, abrir y revisar).

## 0.6.2 · 27 de noviembre de 2026

- **Tapar a mano dentro de una generalización.** Si en la revisión se tapa una palabra que puso el riesgo por contexto (por ejemplo «proceso», de «un proceso de salud mental»), ahora se tapa al rehacer la copia. Antes la copia quedaba «para revisar» porque esa palabra no está en el original.
- En la revisión de las copias, en cuanto hay un cambio pendiente, el botón se ilumina y dice lo que hace: «Aplicar el cambio a esta copia» (o «Aplicar a todas las copias»). El aviso tras «Tapar» indica que hay que pulsarlo.

## 0.6.1 · 27 de noviembre de 2026

- Riesgo por contexto: si el modelo señala un trozo de una frase de unicidad que ya ha encontrado la regla («única mujer… en la isla» dentro de «la única mujer… dentro del grupo empresarial»), se muestra una sola vez, con la propuesta de la regla. Y si el modelo propone una versión que sigue siendo única («única persona… en la zona»), se corrige a «una persona…».

## 0.6.0 · 27 de noviembre de 2026

Más sencilla: el chat en el centro y una sola lista de documentos.

- **Expedientes** en lugar de proyectos. Para crear uno basta con el nombre; lo demás está en «Más opciones». Si se arrastra la carpeta de un asunto a la ventana sin expediente abierto, se propone uno con el nombre de la carpeta.
- **Una sola lista de documentos** a la derecha, sin pestañas: cada documento con su estado, «Abrir copia» y «⋯» (Mostrar en el Finder, Guardar en…, Revisar y tapar a mano, Riesgo por contexto, Pedírselo al asistente). Los que conviene mirar llevan «Revisar». Debajo, dónde se guardan las copias, el certificado y, plegados, las carpetas del expediente y el detalle técnico.
- **El chat, protagonista**: ejemplos que se pulsan para rellenar la caja («Seudonimiza solo la página 6 del informe», «¿Dónde está la copia…?», «Guarda las copias en el Escritorio», «En la página 2 se ve "…", tápalo») y botón «Dictar» más visible.
- Fuera de la vista lo técnico: el selector de modelo, la casilla de revisión a fondo y los botones de añadir repetidos. «Expediente ▾» reúne los ajustes del expediente, la revisión de las copias, el uso con otra IA y la tabla; «Ajustes» (abajo a la izquierda), los modelos, el dictado, las listas del despacho y las actualizaciones.
- **Primera puesta en marcha guiada** en dos pasos: instalar Ollama y descargar el modelo recomendado con un botón.
- **Riesgo por contexto: «la única…» y «el más…»**. Se detectan por regla, sin depender del modelo, frases como «la única mujer con categoría de jefa de almacén en la isla» o «el más antiguo de la plantilla», y se propone «una mujer con categoría de jefa de almacén» o «una de las personas con más antigüedad». Un segundo análisis ya no se salta estas frases cuando llevan dentro algo generalizado antes.

## 0.5.1 · 27 de noviembre de 2026

- Riesgo por contexto: las versiones generales encajan en la frase (sin «por un un proceso…»; «nacionalidad colombiana» → «nacionalidad extranjera»), un segundo análisis ya no señala lo que se generalizó antes y no repite el mismo dato con más o menos palabras («12/02/2026» y «desde el 12/02/2026»).

## 0.5.0 · 27 de noviembre de 2026

- **Riesgo por contexto (opcional, con un botón).** En cada documento seudonimizado (pestaña Resultados, tarjeta «Listo» y mesa de revisión), «Riesgo por contexto» busca en la copia los datos indirectos que, juntos, podrían permitir reconocer a la persona aunque no aparezca su nombre: edad, fechas de hechos personales, salario exacto, municipio, puesto concreto, centro de trabajo, salud, situación familiar, nacionalidad, representación sindical y rasgos singulares (considerando 26 RGPD). Da un nivel de riesgo (bajo, medio o alto) con la explicación y propone una versión más general de cada dato («54 años» → «entre 50 y 59 años»; «Arrecife» → «un municipio de Lanzarote»). El profesional marca lo que quiere generalizar, puede cambiar el texto propuesto y la copia se rehace. Si no se pulsa, no cambia nada.
- Las generalizaciones valen para todo el proyecto (la misma persona en otros documentos) y se pueden quitar desde el mismo cuadro.

## 0.4.2 · 27 de noviembre de 2026

- **La comprobación final busca caras en la copia.** En cada ciclo, después de generar la copia, el detector vuelve a buscar caras desde cero en sus páginas (PDF) o imágenes (Word, PowerPoint y Excel). Si encuentra alguna que se escapó, el ciclo siguiente la tapa en ese sitio; si sigue viéndola donde ya se tapó, el documento queda «Para revisar» con el motivo, en vez de darse por bueno.

## 0.4.1 · 27 de noviembre de 2026

- **Caras en las fotos.** Se detectan en el propio ordenador (en Mac con el sistema; en Windows con OpenCV y el modelo YuNet) y se tapan con «[CARA]» en los PDF (también en las copias escaneadas de un DNI) y en las imágenes de Word, PowerPoint y Excel.
- **Logotipos, sellos y firmas en Word, PowerPoint y Excel**, con el mismo criterio que en los PDF: las imágenes que se muestran pequeñas se sustituyen enteras por un recuadro «[LOGO O SELLO]» del mismo tamaño. Los logotipos vectoriales (EMF/WMF), que no se pueden editar, se cambian por ese recuadro en PNG.
- La opción del proyecto pasa a llamarse «Tapar logotipos, sellos, firmas pequeñas y caras de las fotos» y vale para todos los formatos.

## 0.4.0 · 27 de noviembre de 2026

Más fácil de usar: se ve qué hacer y dónde queda cada documento.

- **Las copias se guardan junto a los originales**, en una carpeta «Seudonimizados» dentro de la carpeta de cada documento, sin subcarpetas por fecha. Cada copia lleva el nombre del original con «(seudonimizado)» o «(seudonimizado - revisar)»; la versión anterior pasa a «Anteriores» y los certificados a «Certificados». Al crear el proyecto se puede elegir otra carpeta.
- **Tarjeta «Listo»** en el chat al terminar: cada documento con «Abrir», «Mostrar en el Finder», «Guardar en…» y «Revisar», la carpeta donde están y el certificado.
- **Pestaña «Resultados»** (antes «Progreso»): todos los documentos seudonimizados del proyecto con sus botones, dónde se guardan, los certificados y, plegado, el detalle técnico.
- **Pedirlo en el chat:** «¿dónde está el documento?» muestra la ruta con botones para abrirlo; «guárdalo en el Escritorio» (o en Documentos, Descargas o cualquier carpeta) lo copia tras confirmarlo.
- **Primer uso guiado** en tres pasos (añadir, seudonimizar, revisar y guardar), un **botón grande «Seudonimizar»** para los documentos pendientes sin pasar por el chat, una zona para **arrastrar archivos** y las opciones técnicas del proyecto en «Opciones avanzadas». «Verificación intensiva» pasa a llamarse «Revisión a fondo».

## 0.3.8 · 27 de noviembre de 2026

- **Imágenes dentro de Word, PowerPoint y Excel.** Se leen con el OCR del propio ordenador y los datos que aparecen en ellas (una firma escaneada, una captura con un nombre) se tapan con un recuadro negro sobre la imagen, que se guarda en el mismo formato. Las imágenes vectoriales (EMF/WMF) no se pueden leer: si el documento las lleva, el resultado lo avisa.
- **Nombres de las hojas de Excel.** Si el nombre de una hoja lleva un dato («Nóminas Ana Ruiz»), se cambia por «Nóminas PERSONA_001» (sin corchetes, que Excel no admite en los nombres de hoja) y se actualizan las fórmulas, los nombres definidos, los gráficos, los hipervínculos internos y las tablas dinámicas que la nombran, para que el libro siga calculando igual.
- **Más texto de Office que antes no se miraba:** títulos y etiquetas de los gráficos (también los valores de texto que copian de las celdas), SmartArt, cuadros de texto de Excel y el texto fijo de los patrones de PowerPoint (un pie «Despacho X · confidencial»).

## 0.3.7 · 27 de noviembre de 2026

- **Pedir en el chat que tape algo.** «En la página 2 se ve "Rodríguez" en la firma, tápalo»: el asistente prepara una tarjeta con lo que va a tapar y, al confirmarla, lo añade a los datos del proyecto y rehace la copia con el mismo alcance (entera o solo esas páginas).
- **Texto dentro de las imágenes.** En los PDF con texto, las imágenes grandes (la firma de un correo, un pie legal, una foto con un nombre) se leen con OCR y lo que pone en ellas se tapa. Antes solo se tapaban enteras las imágenes pequeñas (logos y sellos).
- **Webs y números de colegiado.** Se tapan solos los dominios y direcciones web (josemaria.ai, www…) salvo los de organismos públicos, y los números de colegiado («Graduado Social nº 88», «Col. 1234»), sin tocar un «88» suelto que pueda ser un importe.
- **Páginas en Word, PowerPoint y Excel.** Se puede pedir una página de un Word, una diapositiva de un PowerPoint o una hoja de un Excel, tanto para repasarla como para sacar una copia solo con ella. En la copia recortada no queda nada de lo quitado: ni las diapositivas, hojas, imágenes, notas o comentarios, ni los textos compartidos de Excel. Las páginas de Word son las que Word apuntó al guardar el documento; si no las tiene, la aplicación lo dice.
- **El nombre del archivo también se seudonimiza** aunque la persona no salga en las páginas tratadas (antes, al pedir solo una página, la copia podía llevar el nombre del original).
- Los títulos de las diapositivas y los nombres de las hojas que Office guarda en las propiedades del archivo pasan también por la seudonimización.
- Corregido: borrar un proyecto mientras se seudonimizaba bloqueaba la base de datos y no dejaba crear nada más hasta reiniciar.

## 0.3.6 · 27 de noviembre de 2026

- El asistente encuentra el archivo aunque el modelo escriba su nombre con alguna letra de menos o sin tildes, y si el proyecto tiene un solo archivo entiende «el documento». En la batería de pruebas, un «seudonimiza solo la página 3» fallaba por eso.
- Avisos de adjuntos y fotos de WhatsApp en singular o plural según corresponda.

## 0.3.5 · 27 de noviembre de 2026

- **Seudonimizar solo unas páginas.** Si pides «seudonimiza solo la página 6», la copia es un PDF con únicamente esa página, seudonimizada y verificada. El plan del chat deja elegir entre «Solo esas páginas» y «Documento completo» (repasar esas páginas dentro del documento ya seudonimizado). En la lista de documentos, el archivo aparece como «Copia de algunas páginas».
- **El resultado dice lo que se ha hecho.** Si se repasan unas páginas dentro de un documento que nunca se había seudonimizado entero, la copia queda en «Requiere revisión» y explica que el resto de páginas no lo ha leído el modelo, en lugar de mostrar «Sin hallazgos».

## 0.3.4 · 26 de noviembre de 2026

- Primera actualización instalada con el botón «Actualizar» de la 0.3.3 (comprobación del actualizador). Sin otros cambios.

## 0.3.3 · 26 de noviembre de 2026

- **Actualizar con un clic.** Cuando hay una versión nueva aparece un aviso amarillo, arriba y en la barra lateral, con el botón «Actualizar». Seudónimo la descarga de GitHub, comprueba su huella SHA-256 con la publicada, se cierra, se instala y vuelve a abrirse solo. Los proyectos y los datos se conservan. No actualiza si hay una seudonimización en marcha.

## 0.3.2 · 26 de noviembre de 2026

- **Escaneados: datos conocidos que no se dejaban tapar.** Cuando la verificación encuentra en la copia un dato ya conocido que la edición no supo localizar (partido entre líneas o leído de otra forma por el OCR), ahora marca dónde está y el siguiente ciclo lo tapa en el original. Antes el documento se quedaba en «Requiere revisión».
- **Versión a la vista**, bajo el nombre de la aplicación: un clic dice si hay otra más reciente y abre su descarga o la lista de versiones en GitHub.
- Si se cierra la aplicación con un trabajo en marcha, al volver a abrirla ese trabajo queda como «Interrumpido» y los archivos recuperan su última copia (antes se quedaban «En cola» para siempre).
- **Repasar páginas concretas.** En la mesa de revisión, los PDF se ven por páginas, con su número; las que conservan datos conocidos sin tapar se marcan en rojo. Marca «Repasar esta página» en una o varias y pulsa «Repasar»: el modelo vuelve a buscar datos solo en esas páginas, y la copia se regenera y se verifica entera. También se puede pedir por el chat: «Repasa las páginas 6 y 7 del informe».

## 0.3.1 · 26 de noviembre de 2026

- **Cola de trabajos a la vista:** abajo a la izquierda se ve qué se está seudonimizando, en qué proyecto, con qué avance y cuántos trabajos esperan. Un clic lleva a su pestaña Progreso.
- La barra lateral se actualiza sola cuando aparece un proyecto nuevo.
- El razonamiento interno del modelo («thought … <channel|>») ya no se cuela en las respuestas del chat.
- Correcciones: el plan remite a la pestaña «Progreso»; al cambiar de proyecto ya no queda el título de la conversación anterior.

## 0.3.0 · 26 de noviembre de 2026

- **Mesa de revisión** a pantalla completa: cada copia seudonimizada entera, con los marcadores resaltados y en rojo los datos conocidos que siguen a la vista. Se selecciona con el ratón lo que se ha escapado y se pulsa «Tapar»; un clic en un marcador muestra qué tapa y permite dejarlo a la vista. «Rehacer esta copia» o «Rehacer todas» aplican los cambios.
- **Panel más ancho y redimensionable** (arrastrando su borde) y pestañas con nombres claros: Documentos, Progreso y Datos tapados.
- **Usar con otra IA:** «Copiar las copias seudonimizadas» deja el texto listo para pegarlo en Claude o ChatGPT, y «Poner los nombres» devuelve la respuesta con los datos reales, sin conexión.
- **Listas del despacho**, comunes a todos los proyectos: «Nunca tapar» (magistrados, organismos, tu despacho) y «Siempre tapar» (clientes habituales).
- **Tipo de asunto** al crear un proyecto (despido, cantidad, Seguridad Social, consulta sobre la empresa…), con los datos que se dejan a la vista.
- **Correos y chats:** correos de Outlook (.eml y .msg) y chats exportados de WhatsApp (.zip); se entregan como texto.
- **Carpeta vigilada:** lo que llega a las carpetas del proyecto se seudonimiza solo, mientras la aplicación está abierta.
- **Certificado de seudonimización** en PDF en cada carpeta de resultados: método, resultado y huellas SHA-256, sin datos personales.
- **Aviso de versiones nuevas**, consultando las versiones publicadas en GitHub.
- **Licencia PolyForm Shield 1.0.0:** uso libre, también profesional; prohibido usarla para ofrecer un producto que compita.

## 0.2.0 · 26 de noviembre de 2026 · ahora se llama Seudónimo

- **Nuevo nombre: Seudónimo.** Lo que hace la aplicación es seudonimizar, no anonimizar. Cambian la ventana, el icono (un detective con sombrero del que solo se ven los ojos), los instaladores (`Seudonimo-<versión>-…`), las carpetas (`~/Seudónimo` para los resultados) y el repositorio. La primera vez que se abre, traslada sola los datos, los resultados, las tablas cifradas y sus claves de «Áurea Asistente Local».
- **Gestión de proyectos y conversaciones** como en Claude: menú «⋯» en la barra lateral para renombrar, eliminar y mover una conversación a otro proyecto. Al moverla, los planes sin confirmar se anulan.
- **Dictado por voz** (botón «Dictar», ⌘⇧D): Whisper transcribe en el propio ordenador y el texto queda en la caja de mensaje para revisarlo. Modelos `small` (190 MB, por defecto) y `large-v3-turbo` (574 MB), que se descargan solo cuando se piden. `whisper-cli` (whisper.cpp b5454, MIT) va incluido en los instaladores.

## 0.1.1 · 26 de noviembre de 2026

- **Verificación intensiva más fiable.** El ruido del OCR sobre los propios tachones (marcadores mal leídos, tratamientos deformados como «Diña») ya no se reincorpora como dato. Lo que solo aparece en la copia se admite si se parece a la lectura del original o si viene de una regla con forma válida.
- **Validación estructural por tipo** al registrar datos (teléfono, DNI/NIE, NIF, IBAN, NAF, CCC, correo, nombres): la precisión pasa del 92,8 % al 96,8 % sin perder recall.
- La ventana de Mac, probada de punta a punta con Gemma: conversación, plan, ejecución, revisión, descarte y regeneración.
- Correcciones:
  - comprobación previa CORS de la ventana;
  - estilos de los botones de opción en WebKit;
  - «Regenerar copias» respeta la verificación intensiva;
  - el SBOM se genera antes de firmar.

## 0.1.0 · 26 de noviembre de 2026 · primera versión de desarrollo

Implementa los correos «Plan técnico detallado: asistente jurídico documental local» y «Anexo al plan técnico: seudonimización autónoma multipasada y verificación iterativa» (25/11/2026).

- **Fase 0.** Auditoría del motor de Áurea Anonimus 2.1.0 y del entorno (`docs/00-auditoria-motor.md`). Corpus sintético de 12 documentos etiquetados y evaluador de recall, conservación y precisión (`pruebas/`).
- **Fases 1 y 2.**
  - El motor como biblioteca del servicio local.
  - Registro de entidades por proyecto, con etiquetas estables `[TIPO_001]` y sin fusionar homónimos.
  - Tabla de correspondencias opcional y cifrada.
  - Controlador multipasada con verificación independiente y criterio de parada (`docs/multipasada.md`).
- **Fase 3.**
  - Ventana de escritorio con Tauri 2.
  - Servicio local en 127.0.0.1 con token efímero y validación de Host y Origin.
  - SQLite para proyectos, conversaciones e inventario.
- **Fase 4.**
  - Interfaz común de proveedores de modelos, con Ollama como primer adaptador.
  - Gestor de modelos: descargar, borrar, elegir uno por defecto y ver la licencia.
  - Asistente con herramientas registradas y un clasificador de intención para los modelos sin herramientas.
  - Planes que el usuario confirma.
- **Fase 5 (parcial).**
  - Formatos: PDF nativo y escaneado, Word, Excel, PowerPoint, CSV, texto e imágenes (`docs/matriz-formatos.md`).
  - Comentarios, autores, cambios controlados, propiedades y hojas ocultas.
- **Fase 6 (en curso).** Instalador de Mac (.dmg) y de Windows (NSIS), SBOM CycloneDX, `THIRD_PARTY_NOTICES.md` y manual (`docs/manual.md`).
