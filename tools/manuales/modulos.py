# -*- coding: utf-8 -*-
"""Secciones (módulos) de los manuales de Pupitre. Cada sección: título, cuerpo HTML y capturas.
Propiedad de Javier Álvarez Flores."""

D = "director/"
X = "extra/"
U = "utp/"

M = {}


def sec(clave, titulo, cuerpo, imgs=()):
    M[clave] = {"titulo": titulo, "cuerpo": cuerpo, "imgs": list(imgs)}


# ---------------------------------------------------------------- Básico, para todos
sec("ingreso", "Ingresar a Pupitre y moverse por la plataforma", """
<p>Pupitre se usa desde el navegador (Chrome, Edge, Firefox o Safari), en el computador, la tablet o el celular.
No hay que instalar nada.</p>
<ol>
<li>Abra la dirección de Pupitre que le entregó su establecimiento.</li>
<li>Escriba su <b>usuario</b> y su <b>contraseña</b> y presione <b>Ingresar</b>.</li>
<li>La primera vez, cambie la contraseña inicial: abajo a la izquierda, bajo su nombre, elija <b>Contraseña y seguridad</b>.</li>
</ol>
<p><b>Si olvidó su contraseña</b>, pídale al administrador(a) de plataforma de su establecimiento que la restablezca. Le entregará una
contraseña temporal; al ingresar con ella, Pupitre le pedirá elegir una nueva antes de continuar.</p>
<h4>El menú de la izquierda</h4>
<p>Solo muestra lo que su cargo puede usar, ordenado en grupos:</p>
<ul>
<li><b>Inicio</b>: su página de «Mi día».</li>
<li><b>Mi día</b>: el Asistente (pendientes del día y alertas) y el Calendario.</li>
<li><b>Aula</b>: los cursos (para el profesor(a), <b>Mis cursos</b>), el seguimiento del libro, las evaluaciones atrasadas, los informes
y el acompañamiento al aula.</li>
<li><b>Currículum</b>: los OA, los horarios y los ensayos con sus resultados.</li>
<li><b>Estudiantes</b>: las fichas, la convivencia escolar y la inclusión (PIE y PACI).</li>
<li><b>Gestión</b>: equipo, PME y SEP, inventario, avisos a apoderados, documentos oficiales y solicitudes.</li>
<li><b>Administración</b>: configuración, importación, protección de datos, respaldos y comentarios.</li>
</ul>
<p>Algunas entradas reúnen varias páginas en <b>pestañas</b>: por ejemplo <b>Equipo</b> tiene <i>Fichas y horas</i>,
<i>Carrera y asignaciones</i>, <i>Asistencia del personal</i>, <i>Actividades lectivas</i> y <i>Cuentas y uso</i>. Al entrar, las pestañas
aparecen arriba de la página. En este manual se indican así: <b>Gestión › Equipo › Asistencia del personal</b>.
Si una sección tiene una sola pestaña para su cargo, el menú muestra directamente el nombre de esa página.</p>
<p>Si a usted le falta una opción que necesita, pídala a Dirección o al administrador(a) de plataforma: las tareas
de cada cargo se pueden ajustar en cada establecimiento.</p>
<p><b>Enviar comentarios</b> (arriba a la derecha) sirve para informar un error o proponer una mejora.
Lo reciben Dirección y la administración de la plataforma. La <b>campana</b> muestra sus avisos pendientes en cualquier momento.</p>
<div class="nota">Para salir, use <b>Cerrar sesión</b> (abajo a la izquierda), sobre todo en computadores compartidos.
Las capturas de este manual son de la versión de prueba, con datos ficticios.</div>
""", [(X + "login.jpg", "Pantalla de ingreso."), (X + "dir-inicio.jpg", "Menú por grupos e inicio «Mi día» de Dirección.")])

sec("inicio", "Página de inicio: «Mi día»", """
<p>El <b>Inicio</b> muestra la portada del establecimiento, un saludo con su cargo y la fecha, y el recuadro <b>Mi día</b>, que
reúne lo que tiene que hacer hoy:</p>
<ul>
<li><b>Profesores y educadoras</b>: el curso del que es profesor(a) jefe, <b>Mis clases de hoy</b> según su horario (con el botón
<b>Registrar</b> para pasar la asistencia y firmar), las <b>clases por firmar</b> de días anteriores (botón <b>Firmar</b>), sus
<b>evaluaciones atrasadas</b> y los <b>pendientes y alertas</b> (reuniones, notas pendientes, plazos).</li>
<li><b>Equipo directivo y de apoyo</b>: las cifras del año (cursos, estudiantes, asignaturas y anotaciones recientes), los
<b>pendientes y alertas</b> de sus funciones y las <b>últimas anotaciones</b>.</li>
</ul>
<p>Con <b>Ver todo</b> se abre el Asistente con el detalle. En el celular, el inicio muestra además accesos directos por área.
Desde cualquier pantalla puede volver al inicio con <b>Inicio</b> en el menú o haciendo clic en el logo de arriba a la izquierda.</p>
""", [(X + "profe-inicio.jpg", "«Mi día» de un profesor(a): jefatura, clases de hoy, clases por firmar y pendientes.")])

sec("asistente_cal", "Asistente y calendario", """
<p>El <b>Asistente</b> (<b>Mi día › Asistente y alertas › Pendientes del día</b>) revisa sus funciones y le avisa lo que está
pendiente, lo que vence pronto y lo que viene en el calendario. Cada aviso tiene un botón <b>Ir</b> que lo lleva directo a la
pantalla donde se resuelve. Se actualiza solo.</p>
<p>El <b>Calendario</b> reúne reuniones, consejos, plazos, evaluaciones, actos y feriados. Para agregar un evento:</p>
<ol>
<li>Entre a <b>Mi día › Calendario</b> y complete <b>Agregar evento</b>: título, tipo, fecha y hora.</li>
<li>Indique <b>¿A quién va dirigido?</b>: funcionarios, estudiantes y cursos, o solo usted (recordatorio personal).</li>
<li>Marque los cargos o cursos convocados y guarde. El asistente les avisa el día anterior y el mismo día.</li>
</ol>
<div class="nota">Cada cargo solo puede convocar a su propio nivel y a los niveles inferiores, nunca hacia arriba
(por ejemplo, Dirección convoca a UTP y a profesores, pero no al sostenedor). Los profesores pueden crear
recordatorios personales y actividades de sus cursos.</div>
""", [(X + "asistente.jpg", "Asistente con los pendientes del día."), (X + "calendario.jpg", "Calendario mensual y formulario para agregar eventos.")])

sec("protocolos", "Protocolos y normativa de convivencia", """
<p>En <b>Estudiantes › Convivencia › Protocolos y normativa</b> están los protocolos de actuación, documentos tipo y formatos
del establecimiento. Cada protocolo tiene:</p>
<ul><li><b>Ver pasos</b>: el paso a paso de qué hacer, quién lo hace y en qué plazo.</li>
<li><b>Word</b>: descarga el documento con los datos del establecimiento para imprimirlo o ajustarlo.</li></ul>
<p>Úselos como guía cuando ocurra una situación (desregulación emocional, maltrato, accidente escolar, etc.).
Los documentos son una base de trabajo y deben contrastarse con el Reglamento Interno vigente.</p>
""", [(X + "protocolos.jpg", "Protocolos y normativa.")])

# ---------------------------------------------------------------- Docentes
sec("cursos_notas_docente", "Mis cursos y libro de notas", """
<p><b>Aula › Mis cursos</b> reúne su trabajo de aula en una sola página, ordenada así:</p>
<ul>
<li><b>Clases por firmar</b>: un aviso plegable arriba, con la clase más antigua sin firma. Ábralo con <b>Ver detalle</b>.</li>
<li><b>Mi jefatura</b>: si es profesor(a) jefe, su curso aparece primero, con accesos directos a sus pestañas:
<i>Asistencia y clases</i>, <i>Notas y promedios</i>, <i>Estudiantes</i>, <i>Convivencia</i> e <i>Informes y actas</i>.</li>
<li><b>Mis asignaturas</b>: agrupadas por asignatura. Cada curso es una fila con el número de clases y evaluaciones, lo que falta
por firmar y dos botones: <b>Leccionario</b> (libro de clases de esa asignatura) y <b>Notas</b> (libro de notas).</li>
<li><b>Todos mis cursos</b>: accesos rápidos a la página de cada curso.</li>
</ul>
<h4>Crear una evaluación</h4>
<ol>
<li>En el libro de notas, presione <b>Nueva evaluación</b>.</li>
<li>Escriba el <b>nombre</b> (ej.: «Prueba 1»), la <b>fecha</b>, el <b>semestre</b> y la <b>ponderación</b>.
La ponderación es un peso relativo: use 1 para que todas pesen igual, o porcentajes (30, 70).</li>
<li>Presione <b>Guardar</b>. La evaluación aparece como una columna nueva.</li>
</ol>
<h4>Ingresar notas</h4>
<ol>
<li>Escriba las notas en la planilla. Se aceptan <b>5,5</b>, <b>5.5</b> o <b>55</b>. Para borrar una nota, deje la casilla vacía.</li>
<li>Presione <b>Guardar notas</b>. Las notas bajo 4,0 se ven en rojo.</li>
</ol>
<p>Los promedios se calculan solos: promedio semestral ponderado, promedio final (promedio de los semestres) y
promedio general del estudiante, con redondeo a un decimal (3,95 sube a 4,0). La situación final sigue el Decreto 67/2018.</p>
<p>También puede <b>Cargar desde Excel</b> (descarga una plantilla con la lista del curso y la sube completa) y
<b>Exportar</b> las notas a Excel.</p>
<div class="nota">Religión no incide en el promedio ni en la promoción, y Orientación se informa con concepto (MB, B, S, I).
Solo puede editar las notas de las asignaturas que usted dicta.</div>
""", [(X + "profe-cursos.jpg", "Mis cursos: jefatura primero y asignaturas agrupadas."), (X + "profe-notas.jpg", "Libro de notas de una asignatura."),
      (X + "profe-nueva-eval.jpg", "Formulario de nueva evaluación.")])

sec("libro_clases", "Libro de clases digital: planificar, registrar asistencia y firmar", """
<p>El <b>libro de clases</b> reemplaza al libro en papel: cada asignatura tiene su <b>leccionario</b> (lista de clases) con la
unidad, el objetivo, la asistencia y la firma del docente. Entre por <b>Aula › Mis cursos</b> y presione <b>Leccionario</b> junto al
curso de la asignatura, o abra la clase de hoy con <b>Registrar</b> desde «Mi día».</p>
<h4>Planificar una clase</h4>
<ol>
<li>En el leccionario, presione <b>Nueva clase</b>.</li>
<li>Complete fecha, hora de inicio, horas pedagógicas, unidad y el <b>objetivo de la clase</b>. Para redactarlo puede usar
el botón <b>Construir objetivo desde el OA (rúbrica Evaluación Docente)</b>, que se explica más abajo.</li>
<li>A la derecha, el <b>Asistente de planificación</b> muestra los OA del currículum nacional del nivel. Marque uno o más y
presione <b>Proponer</b>: el asistente redacta inicio, desarrollo y cierre, que puede usar tal cual o ajustar.
En Ciencias y Matemática también sugiere animaciones 3D para proyectar en la sala.</li>
<li>Si en esa clase aplicará una prueba con nota, marque <b>En esta clase se aplica una evaluación con nota</b>:
la evaluación se crea sola en el libro de notas.</li>
<li>Presione <b>Guardar</b>. La clase queda como <i>Planificada</i>.</li>
</ol>
<h4>Construir el objetivo de la clase con la rúbrica de la Evaluación Docente</h4>
<p>Bajo el campo del objetivo está el botón <b>Construir objetivo desde el OA (rúbrica Evaluación Docente)</b>. Abre una ventana
que parte del <b>OA declarado por el Ministerio</b> y arma el objetivo de <i>esta</i> clase en cuatro pasos, siguiendo la rúbrica
<b>«Formulación de objetivos de aprendizaje»</b> del Portafolio 2026 (Módulo 1, Tarea 1).</p>
<ol>
<li><b>OA de base</b>: aparece primero el OA que usted marcó en la planificación. Puede cambiarlo o elegir «Sin OA» para revisar
un objetivo escrito a mano.</li>
<li><b>Habilidad</b>: el verbo del OA viene marcado. También se sugieren verbos del mismo nivel de Bloom y del anterior, como paso
intermedio hacia el OA.</li>
<li><b>Conocimiento</b>: el contenido del OA, dividido en partes. No es necesario abordar el OA completo en una clase: elija la parte
que trabajará hoy o escríbala.</li>
<li><b>Condición o contexto</b> (opcional): por ejemplo «a partir de fuentes escritas» o «usando material concreto».</li>
<li><b>Actitud</b> (opcional): actitudes de las Bases Curriculares de la asignatura. Integrar habilidad, conocimiento y actitud
corresponde al nivel <b>Destacado</b> de la rúbrica.</li>
</ol>
<p>A la derecha se ve el objetivo armado, el <b>nivel estimado</b> (Insatisfactorio, Básico, Competente o Destacado) y la
<b>revisión</b> punto por punto: si expresa el aprendizaje de los estudiantes y no la tarea del docente, si tiene habilidad y
conocimiento, si es acotado, si deriva del OA y si se puede lograr en las horas de la clase. Cada punto indica su fuente.
Puede también escribir o pegar un objetivo en el recuadro para revisarlo. Con <b>Usar este objetivo</b> pasa a la planificación.</p>
<div class="nota">El nivel es una estimación de apoyo, no un puntaje oficial: la rúbrica evalúa el conjunto de objetivos del
portafolio. Los puntos marcados <i>criterio de Pupitre</i> (coherencia con el OA y tiempo de la clase) son ayudas propias de la
plataforma. Pupitre no detecta errores conceptuales: revíselos usted. Al final de la ventana, en <b>¿En qué se basa?</b>, están los
niveles de la rúbrica y los enlaces a los documentos oficiales de Docentemás.</div>
<h4>Registrar la clase (asistencia y firma)</h4>
<ol>
<li>El día de la clase, abra la clase desde el leccionario (botón <b>Registrar</b>).</li>
<li>En <b>Asistencia</b>, todos parten como presentes. Marque solo a quienes faltaron (<b>A</b>), llegaron atrasados (<b>T</b>)
o se retiraron (<b>R</b>).</li>
<li>Escriba en <b>Observaciones</b> lo realizado o algún incidente.</li>
<li>Para firmar, escriba su contraseña en <b>Firma del docente</b> y presione <b>Guardar y firmar</b>.
Una clase firmada ya no se puede modificar.</li>
</ol>
<div class="nota">La asistencia y la firma se registran el mismo día de la clase. La asistencia del día del curso se toma
de la clase que está en curso a la hora que fijó el establecimiento (por defecto, las 10:00).</div>
<h4>Otras herramientas del leccionario</h4>
<ul>
<li><b>Sugerir evaluación de la unidad</b>: a partir de las clases registradas propone el tipo de evaluación, una tabla de
especificaciones (peso de cada OA según las clases que se le dedicaron) y una rúbrica.</li>
<li><b>Leccionario PDF</b>: imprime el registro de clases de la asignatura.</li>
<li>UTP puede dejar una <b>Observación de UTP</b> en cada clase (también desde el Seguimiento del libro); usted la ve al abrirla.</li>
</ul>
""", [(X + "profe-leccionario.jpg", "Leccionario de una asignatura."), (X + "profe-planificar.jpg", "Planificar una clase."),
      (X + "profe-planificar-asist.jpg", "Asistente de planificación con los OA del nivel."),
      (X + "profe-objetivo-rubrica.jpg", "Constructor de objetivo de clase: desde el OA, con la revisión de la rúbrica de la Evaluación Docente."),
      (X + "profe-clase-asist.jpg", "Registro de asistencia de una clase (P, A, T, R)."),
      (X + "profe-eval-unidad.jpg", "Evaluación sugerida para la unidad.")])

sec("evaluaciones_atrasadas", "Evaluaciones atrasadas", """
<p>En <b>Aula › Evaluaciones atrasadas</b> aparecen los estudiantes que no tienen nota en una evaluación que su
curso ya rindió, con la asistencia de ese día. Usted ve las de sus asignaturas; Dirección y UTP ven las de todo el establecimiento.</p>
<ol>
<li>Filtre por curso, asignatura, semestre o estado (sin motivo, con recuperación agendada, vencida, ya recuperada).</li>
<li>En cada fila, registre el <b>motivo</b> (ausencia, licencia médica, etc.) y la <b>fecha de recuperación</b>.</li>
<li>Cuando ingrese la nota en el libro de notas, el estudiante sale solo del listado.</li>
</ol>
<p>El listado se puede descargar en <b>PDF</b> o <b>Excel</b>.</p>
""", [(X + "atrasadas.jpg", "Evaluaciones atrasadas con filtros.")])

sec("curriculum", "Currículum nacional (OA)", """
<p><b>Currículum › Currículum (OA)</b> reúne los objetivos de aprendizaje que usa el asistente de planificación:
todas las asignaturas de formación general de 1° básico a IV medio, los núcleos de Educación Parvularia, los electivos del
plan diferenciado Científico-Humanista y, si está activo, los niveles EPJA. Filtre por asignatura y nivel o busque una palabra.</p>
<p>Religión, talleres, módulos TP y modalidades flexibles se agregan como <b>OA propios</b> (lo hace UTP).
Junto a algunos OA de Ciencias y Matemática aparece una <b>animación 3D</b> para usar en clases.</p>
""", [(X + "profe-curriculum.jpg", "Currículum nacional con filtros.")])

sec("horarios_ver", "Horarios", """
<p>En <b>Currículum › Horarios</b> se ve el horario semanal de cada curso por bloques. Con <b>Ver un profesor(a)…</b>
aparece el horario de un docente, y con <b>Imprimir (carta)</b> se obtiene el PDF del curso o de todos los cursos.</p>
""", [(X + "profe-horario.jpg", "Horario de un curso.")])

sec("estudiantes_ficha", "Ficha del estudiante y anotaciones", """
<p>En <b>Estudiantes › Estudiantes</b> está la lista por curso con RUT, teléfono y apoderado(a).
Haga clic en un nombre para abrir su <b>ficha</b>: datos personales y de contacto, asistencia, calificaciones del año,
anotaciones, redes de apoyo y entrevistas.</p>
<h4>Registrar una anotación</h4>
<ol>
<li>En la ficha, en <b>Convivencia escolar (anotaciones)</b>, presione <b>Nueva anotación</b>.</li>
<li>Elija el <b>tipo</b> (positiva, negativa u observación); si es negativa, la <b>gravedad</b> (leve, grave o gravísima).</li>
<li>Indique la asignatura, escriba la <b>descripción</b> de lo ocurrido y la <b>medida o acción tomada</b>.</li>
<li>Presione <b>Registrar</b>.</li>
</ol>
<div class="nota">Las faltas <b>graves y gravísimas se derivan solas a Convivencia Escolar</b>. Una falta leve se deriva si
marca <i>Derivar a Convivencia Escolar</i>. Las redes de apoyo y entrevistas son <b>confidenciales</b>: solo las ven Dirección,
UTP, Inspectoría, Convivencia, Orientación, Equipo psicosocial, PIE y el profesor(a) jefe del curso.</div>
<h4>Corregir datos de un estudiante</h4>
<p>Si un dato está mal (nombre, RUT, dirección, teléfono), presione <b>Solicitar modificación</b> en la ficha, corrija los
campos, escriba el motivo y presione <b>Enviar solicitud</b>. El cambio se aplica cuando UTP, Dirección o Secretaría lo aprueban
(ver <i>Gestión › Solicitudes</i>).</p>
<p>Desde la ficha también se descargan el <b>Informe de notas</b> y el <b>Informe final</b> del estudiante.</p>
""", [(X + "profe-ficha.jpg", "Ficha del estudiante."), (X + "profe-anotacion.jpg", "Registrar una anotación."),
      (X + "profe-solicitud.jpg", "Solicitar modificación de datos.")])

sec("profesor_jefe", "Profesor(a) jefe: su curso", """
<p>Cada curso tiene <b>una sola página con pestañas</b>. Ábrala desde <b>Mi jefatura</b> en <i>Mis cursos</i> (o desde «Mi día»).
Arriba se ven las cifras del curso (estudiantes, asistencia anual, promedios bajo 4,0 y anotaciones) y estas pestañas:</p>
<ul>
<li><b>Resumen</b>: plan de estudios con las asignaturas, profesores y horas, con accesos al leccionario y a las notas de cada una.</li>
<li><b>Asistencia y clases</b>: el libro de su curso, con la asistencia diaria del mes, las clases registradas y el <b>PDF del mes</b>.</li>
<li><b>Notas y promedios</b>: todas las notas del curso (sin editar las de otras asignaturas), la tabla de promedios finales y la
situación final proyectada.</li>
<li><b>Estudiantes</b>: la lista del curso con acceso a cada ficha.</li>
<li><b>Convivencia</b>: las anotaciones del curso.</li>
<li><b>Informes y actas</b>: informes de notas, informes finales, acta final, Excel final, informe de personalidad e informe de avance PIE.</li>
</ul>
<p>Además, como profesor(a) jefe puede:</p>
<ul>
<li><b>Ver alertas</b> de bajas notas y baja asistencia de su curso en <i>Mi día › Asistente y alertas › Alertas de notas y asistencia</i>.</li>
<li><b>Registrar entrevistas</b> con apoderados o estudiantes de su curso (en la ficha: <b>Registrar entrevista</b>) e imprimirlas
para firma, o usar el <b>Formato en blanco</b>.</li>
<li><b>Solicitar cambios</b> en los datos de sus estudiantes y seguirlos en <i>Gestión › Solicitudes</i>.</li>
<li><b>Completar el informe de personalidad</b> (Informe de Desarrollo Personal y Social) de cada estudiante por semestre, con la escala
S (siempre), G (generalmente), O (ocasionalmente), N (nunca) y NO (no observado). El segundo semestre parte con lo del primero.</li>
<li><b>Completar el Informe de avance PIE</b> de los estudiantes de su curso que pertenecen al Programa de Integración
(<b>Completar</b> por estudiante y descargar en <b>PDF</b>).</li>
<li><b>Escribir a los apoderados de su curso</b> desde <i>Gestión › Avisos a apoderados</i>, si su establecimiento lo activó.</li>
</ul>
""", [(X + "profe-curso.jpg", "Página del curso con sus pestañas (Resumen)."), (X + "profe-libro-curso.jpg", "Pestaña Asistencia y clases: asistencia mensual del curso."),
      (X + "profe-curso-notas.jpg", "Pestaña Notas y promedios."),
      (X + "informe-pie-curso.jpg", "Informe de avance PIE del curso.")])

sec("informes", "Informes y certificados", """
<p>En <b>Aula › Informes</b> se descargan, por curso, en formato oficial (membrete del Ministerio de Educación y RBD):</p>
<ul>
<li><b>Informes de notas (PDF)</b>: todas las notas por semestre, una página por estudiante.</li>
<li><b>Informes finales (PDF)</b>: el Certificado Anual de Estudios de cada estudiante, con promedios anuales en número y palabras, asistencia y situación final.</li>
<li><b>Acta final (PDF)</b>: Acta de Calificaciones Finales y Promoción Escolar, con resumen por sexo.</li>
<li><b>Final (Excel)</b>: el resumen del curso en planilla.</li>
<li><b>Informe de personalidad</b> (Desarrollo Personal y Social) por semestre, con conceptos S, G, O, N y NO.</li>
<li><b>Notas por asignatura (Excel)</b>, más abajo en la misma página.</li>
</ul>
<p>Los mismos informes están en la pestaña <b>Informes y actas</b> de cada curso. Para un solo estudiante, use los botones
<b>Informe de notas</b> e <b>Informe final</b> de su ficha.
El profesor(a) de asignatura ve sus asignaturas; el profesor(a) jefe, su curso completo; Dirección, UTP y los cargos con la
tarea «Informes y certificados de todos los cursos», todos los cursos.</p>
""", [(X + "informes.jpg", "Informes por curso.")])

# ---------------------------------------------------------------- Niveles
sec("nivel_parvularia", "Educación Parvularia (Pre-kínder y Kínder)", """
<p>En los cursos de Educación Parvularia, las «asignaturas» son los <b>núcleos de aprendizaje</b> de las Bases Curriculares 2018:
Identidad y Autonomía, Convivencia y Ciudadanía, Corporalidad y Movimiento, Lenguaje Verbal, Lenguajes Artísticos,
Exploración del Entorno Natural, Comprensión del Entorno Sociocultural y Pensamiento Matemático.</p>
<ul>
<li><b>Se planifica por núcleo</b>: en el leccionario de cada núcleo (<i>Mis cursos</i>), <b>Nueva clase</b> muestra los OA del núcleo para NT1-NT2.</li>
<li>El <b>constructor de objetivo</b> (rúbrica de la Evaluación Docente) también está disponible, con actitudes propias del nivel.</li>
<li><b>Se evalúa con observación y escalas de apreciación, sin notas</b>: los núcleos no inciden en promedios ni promoción.</li>
<li>La asistencia diaria y la firma se registran igual que en los demás niveles.</li>
</ul>
""", [(X + "parv-curso.jpg", "Curso de Pre-kínder con sus núcleos."), (X + "parv-planificar.jpg", "Planificar una experiencia de aprendizaje por núcleo.")])

sec("nivel_basica", "Educación Básica (1° a 8° básico)", """
<ul>
<li>Cada curso tiene las asignaturas del plan oficial con sus horas semanales y, si el establecimiento tiene JEC, los
<b>talleres JEC</b>, que se califican con nota y cuentan para el promedio (según configure UTP).</li>
<li>El establecimiento puede decidir <b>evaluar con conceptos de 1° a 4° básico</b> (MB, B, S, I). Si está activo, usted
ingresa conceptos y el certificado y el acta los convierten a la escala 1,0 a 7,0.</li>
<li>Religión (Católica o Evangélica) se califica con nota, pero no incide en el promedio ni en la promoción.
Cada estudiante cursa la de su credo o ninguna. Orientación se informa con concepto.</li>
<li>En 7° y 8° básico, Lenguaje pasa a llamarse <b>Lengua y Literatura</b>.</li>
</ul>
""", [(X + "profe-curso.jpg", "Curso de básica con plan de estudios y talleres JEC.")])

sec("nivel_media_hc", "Enseñanza Media Científico-Humanista", """
<ul>
<li>I y II medio tienen el plan común de formación general.</li>
<li>En III y IV medio el curso muestra la <b>formación general</b> (Lengua y Literatura, Matemática, Inglés, Educación Ciudadana,
Filosofía, Ciencias para la Ciudadanía, etc.) y los <b>electivos del plan diferenciado</b> que dicta el liceo.</li>
<li>Los 27 electivos HC ya tienen sus OA en <b>Currículum (OA)</b>, así que el asistente de planificación funciona igual que en
las asignaturas comunes.</li>
<li>UTP puede crear ensayos PAES (también desde el banco de preguntas) y ver los resultados por curso en <i>Currículum › Ensayos y resultados</i>.</li>
</ul>
""", [(X + "hc-curso.jpg", "Curso de IV medio HC.")])

sec("nivel_media_tp", "Enseñanza Media Técnico-Profesional", """
<ul>
<li>En III y IV medio TP, el curso muestra la <b>especialidad</b> (ej.: Mecánica Automotriz), la formación general y los
<b>módulos de la especialidad</b>, cada uno con su profesor(a) y horas.</li>
<li>Los módulos se califican igual que una asignatura: libro de notas, evaluaciones y promedios.</li>
<li>Los OA de los módulos TP se agregan como <b>OA propios</b> en Currículum (lo hace UTP). Si su módulo no tiene OA cargados,
puede escribir el objetivo a mano al planificar.</li>
<li>El acta final de IV medio TP incluye la especialidad del curso.</li>
</ul>
""", [(X + "tp-curso.jpg", "Curso de IV medio TP con módulos de la especialidad.")])

sec("nivel_epja", "Educación de Personas Jóvenes y Adultas (EPJA)", """
<p>EPJA es un módulo opcional: lo activa el administrador(a) de plataforma del establecimiento (o el superadministrador(a)) si el
establecimiento imparte educación para jóvenes y adultos.
Pupitre sigue el <b>Ord. DEG N° 4369 de 2026</b>, que instruye implementar las <b>Bases Curriculares EPJA (Decreto Supremo N° 10 de 2022)</b>
de forma gradual. Una vez activo:</p>
<ul>
<li>Los cursos se organizan por <b>niveles</b>: 1er, 2° y 3er Nivel Básico; 1er y 2° Nivel Medio; y 3er Nivel Medio (solo TP con especialidades).</li>
<li>Cada curso trae el <b>plan de su nivel y año</b>. Los niveles que ya implementan las Bases Curriculares (en 2026: 1er y 2° Nivel Básico
y 1er Nivel Medio) usan las asignaturas y horas del Ord. 4369; los demás siguen con el Decreto 257 de 2009 hasta que les corresponda
(3er Nivel Básico y 2° Nivel Medio en 2027; 3er Nivel Medio en 2028).</li>
<li>En media, el curso es <b>Humanístico-Científico</b>, <b>TP con formación en especialidades</b> o <b>TP con formación en oficios</b>.</li>
<li><b>Formación general</b>: Lengua y Literatura, Matemática, Ciencias Naturales, Historia, Geografía y Cs. Sociales e Inglés (en los
niveles con Bases Curriculares).</li>
<li><b>Formación instrumental</b> (obligatoria): Pensamiento Computacional y Responsabilidad Personal y Social (nivel 1), Educación Financiera y
Emprendimiento y Empleabilidad (nivel 2). En los niveles con Decreto 257 siguen Inserción Laboral, Convivencia Social, Consumo y Calidad de
Vida y TIC.</li>
<li><b>Formación diferenciada</b>: en HC, asignaturas electivas (cada estudiante cursa una por nivel); en TP, los módulos de la especialidad
(DS 452 de 2013) o del oficio. Se agregan en la página del curso, y sus OA como OA propios.</li>
<li>Usan el mismo <b>libro de clases digital</b>: leccionario, asistencia, firma y libro de notas. Al planificar, el asistente ofrece los
<b>OA del nivel EPJA</b>, incluidos los de las nuevas asignaturas instrumentales y Educación Ciudadana, y el
<b>constructor de objetivo</b> con la rúbrica de la Evaluación Docente arma el objetivo de la clase desde esos OA.</li>
<li><b>Tiempo escolar</b>: 36 semanas de clases. <b>Evaluación</b>: sigue vigente el Decreto Exento N° 2169 de 2007, que citan los informes
y actas de los cursos EPJA.</li>
</ul>
""", [(X + "epja-curso.jpg", "Curso de 1er Nivel Medio EPJA (Bases Curriculares) con formación general e instrumental."),
      (X + "epja-leccionario.jpg", "Leccionario de Pensamiento Computacional."),
      (X + "epja-planificar.jpg", "Planificar con los OA del nivel EPJA.")])

# ---------------------------------------------------------------- Gestión pedagógica (Dirección / UTP)
sec("cursos_gestion", "Cursos, plan de estudios y carga académica", """
<p><b>Aula › Cursos</b> muestra todos los cursos del año, ordenados por nivel, con su profesor(a) jefe y su número de estudiantes.
Al abrir un curso se ve su página con pestañas (<i>Resumen</i>, <i>Asistencia y clases</i>, <i>Notas y promedios</i>,
<i>Estudiantes</i>, <i>Convivencia</i> e <i>Informes y actas</i>):</p>
<ul>
<li>En <b>Resumen</b> está el <b>plan de estudios</b> (asignaturas, módulos y talleres JEC) con profesor(a) y horas.
Con la tarea <i>Plan de estudios</i> (Dirección y UTP), se agregan asignaturas o talleres, se asigna o cambia el profesor(a)
y las horas semanales, y se quita una asignatura.</li>
<li><b>Notas y promedios</b> muestra la tabla de promedios finales con la situación de cada estudiante. Dirección y UTP pueden
abrir y <b>editar las notas de cualquier asignatura</b>; otros cargos las ven sin editar.</li>
<li><b>Asistencia y clases</b> es el libro del curso: asistencia diaria y clases registradas de todas las asignaturas.</li>
<li><b>Cargar plan oficial</b> (en la lista de cursos) aplica de una vez el plan del Mineduc a los cursos, y <b>Cierre del año</b>
deja fijas las notas y la situación final.</li>
</ul>
<p>Los cursos nuevos, niveles y asignaturas se crean en <b>Administración › Configuración y permisos › Usuarios, cursos y opciones avanzadas</b>
o se crean solos al importar la nómina SIGE.</p>
""", [(X + "dir-cursos.jpg", "Cursos del año por nivel."), (X + "dir-curso.jpg", "Página de un curso: pestañas y plan de estudios.")])

sec("libro_gestion", "Seguimiento del libro de clases", """
<p><b>Aula › Seguimiento del libro</b> (tarea <i>Seguimiento del libro de clases</i>, por defecto de Dirección y UTP) muestra en
gráficos cómo se está llevando el libro de clases y permite hojear el leccionario de cada curso como si fuera el libro en papel.
Tiene dos pestañas.</p>
<h4>Gráficos de cobertura</h4>
<p>Filtre por <b>curso</b> y por <b>período</b>. Arriba aparecen cuatro cifras: % de <b>clases firmadas</b> de las ya dictadas,
clases <b>pendientes de firma o de asistencia</b>, % de clases <b>planificadas antes del día</b> (y cuántas ya están planificadas a
futuro) y <b>cobertura de OA</b>. Debajo hay gráficos:</p>
<ul>
<li><b>Estado de las clases dictadas por curso</b>: firmadas, realizadas sin firma y sin asistencia registrada.</li>
<li><b>% de clases firmadas por docente</b>, con la meta de 90 %: en rojo y con ▲ quienes están bajo la meta.</li>
<li><b>Cobertura de OA por curso</b>: OA del nivel marcados en al menos una clase del leccionario.</li>
<li><b>Evaluaciones por curso</b>: con notas, aplicadas sin notas y programadas.</li>
<li><b>Planificación de la próxima semana por docente</b>: días con clase en el horario de los próximos 7 días que ya tienen su clase
planificada.</li>
</ul>
<p>Al final, una tabla por curso y asignatura con su docente resume lo mismo, para conversar con cada profesor(a).
Pase el mouse sobre cada barra para ver el número.</p>
<h4>Leccionario como libro</h4>
<ol>
<li>Elija un curso. Se muestra <b>una página por día</b> del mes, con todas las clases del día: asignatura, docente, objetivo, OA,
actividades, asistencia, firma y observaciones.</li>
<li>Con <b>Asignatura</b> puede ver el libro <b>por asignatura</b>, y con las flechas, el mes anterior o siguiente.</li>
<li>Deje una <b>Observación de UTP</b> en una clase: el docente la ve al abrirla.</li>
<li><b>Imprimir</b> genera el libro del mes en papel o PDF.</li>
</ol>
<p>El Asistente avisa además las <b>clases de la última semana sin firma docente</b>.</p>
""", [(X + "libro-revision.jpg", "Seguimiento del libro: gráficos de cobertura por curso y por docente."),
      (X + "libro-revision-2.jpg", "Cobertura de OA, evaluaciones y planificación de la próxima semana."),
      (X + "libro-hojear.jpg", "Leccionario como libro: una página por día con firmas y observaciones.")])

sec("horarios_editar", "Armar horarios", """
<ol>
<li>Revise primero <b>Jornada y bloques</b>: hora de inicio, duración de bloques y recreos.</li>
<li>Si el establecimiento tiene <b>salas o espacios especiales</b> (gimnasio, laboratorio, sala de enlaces), regístrelos en
<b>Salas y espacios</b> con su capacidad (cuántos cursos a la vez) y asígnelos a las asignaturas que los usan.</li>
<li>Elija un curso (o «Todos los cursos») y presione <b>Generar horario</b>. El generador reparte las horas de la carga académica sin
topes de profesores ni de espacios, de a dos bloques seguidos y en días distintos para una misma asignatura.</li>
<li><b>Mover clases a mano</b>: arrastre una clase a otro bloque, o tóquela, presione <b>mover</b> y elija el destino (sirve en el
celular). Si el destino tiene otra clase, se <b>intercambian</b>. Pupitre no deja mover si el profesor(a) queda con tope.</li>
<li>Lo que se mueve a mano <b>queda fijo</b> (con candado): al volver a generar, el generador lo respeta. Puede fijar o soltar una clase,
<b>Fijar todo este curso</b> o <b>Deshacer</b> el último movimiento. <b>Desde cero</b> descarta lo fijo (pide confirmación).</li>
<li>El panel <b>Avisos de topes</b> lista los choques de profesor(a) o de espacio que queden.</li>
<li><b>Imprimir (carta)</b> genera el PDF de un curso o de todos.</li>
</ol>
""", [(X + "horarios.jpg", "Horario de un curso: generar, mover y fijar clases."), (X + "horarios-jornada.jpg", "Jornada y bloques.")])

sec("curriculum_editar", "Currículum: agregar OA propios", """
<p>En <b>Currículum › Currículum (OA)</b>, UTP puede agregar o importar <b>OA propios</b> para Religión, talleres JEC, módulos TP,
electivos y modalidades flexibles. Así el asistente de planificación los ofrece a los docentes de esas asignaturas.
Use <b>Importar Excel</b> para cargar muchos de una vez.</p>
""", [(X + "curriculum-utp.jpg", "Currículum nacional.")])

sec("estudiantes_gestion", "Estudiantes: matrícula y fichas", """
<p>En <b>Estudiantes › Estudiantes</b>:</p>
<ul>
<li><b>Nuevo estudiante</b>: RUT (se valida el dígito verificador), nombres, fecha de nacimiento, dirección, teléfonos,
apoderado(a) con su correo y su autorización de avisos, contacto de emergencia, curso y credo para Religión.</li>
<li><b>Editar</b> desde la ficha, o marcar como <b>retirado</b> (con <i>Incluir retirados</i> se vuelven a ver).</li>
<li><b>Exportar</b> la lista a Excel.</li>
<li>La forma más rápida de cargar la matrícula es <b>Importar Excel</b> con la nómina de SIGE tal como se descarga.</li>
</ul>
<p>Inspectoría, Convivencia, Orientación, Equipo psicosocial y Secretaría actualizan directamente los datos de contacto (dirección,
teléfonos, apoderado). El nombre, el RUT y la fecha de nacimiento se cambian mediante solicitud.</p>
""", [(X + "estudiantes.jpg", "Lista de estudiantes por curso.")])

sec("importar", "Importar desde Excel o SIGE", """
<p><b>Administración › Importar Excel</b> acepta Excel (.xlsx y .xls), CSV, Word (primera tabla) y la nómina de SIGE tal como se
descarga. Cada importación es <b>todo o nada</b>: si hay errores, se informan fila por fila y no se guarda nada.</p>
<ul>
<li><b>Estudiantes</b>: suba la nómina SIGE (nomina_excel.xls) o la plantilla de Pupitre. Si el RUT ya existe se actualizan
sus datos; los cursos que no existen se crean. Se valida que el RBD sea el del establecimiento.</li>
<li><b>Notas</b>: elija la asignatura y el curso, descargue la plantilla (trae la lista y las evaluaciones) y súbala completa.</li>
<li><b>Anotaciones</b>: carga varias anotaciones de una vez.</li>
</ul>
""", [(X + "utp-importar.jpg", "Importar desde Excel.")])

sec("ensayos", "Ensayos SIMCE, DIA y PAES", """
<ol>
<li>En <b>Currículum › Ensayos y resultados › Ensayos</b>, complete <b>Nuevo ensayo</b>: tipo, prueba, curso, nombre, fecha,
número de preguntas y la pauta (alternativas correctas, ej.: ABDCA…; se puede completar después). También puede armarlo desde el
<b>Banco de preguntas</b> (sección siguiente).</li>
<li><b>Imprimir ensayo</b> genera el cuadernillo y las hojas de respuesta en PDF; con la <b>planilla Excel</b> se cargan las respuestas del curso.</li>
<li>El análisis muestra el logro por pregunta, por habilidad, por OA y por estudiante, con un nivel referencial.</li>
</ol>
<p><b>Material de apoyo</b> guarda textos del estudiante y pruebas liberadas para todos los docentes.
Los niveles de logro son una guía interna y no equivalen a los oficiales de la Agencia de Calidad.</p>
""", [(X + "ensayos.jpg", "Lista de ensayos."), (X + "ensayo-detalle.jpg", "Análisis de un ensayo.")])

sec("resultados", "Resultados", """
<p><b>Resultados</b> (en el grupo Currículum; para UTP, en la pestaña de <i>Ensayos y resultados</i>) reúne el rendimiento interno
del año (promedio por curso y por asignatura, % de promovidos proyectado, asistencia por curso y situación final proyectada) y los
resultados oficiales SIMCE y PAES. Las barras en rojo marcan promedios bajo 4,0 o asistencia bajo 85 %.</p>
""", [(X + "resultados.jpg", "Resultados internos del año.")])

sec("epja_activar", "Activar y organizar EPJA (administración del establecimiento)", """
<p>El módulo EPJA <b>solo lo ven y lo activan el administrador(a) de plataforma del establecimiento y el superadministrador(a)</b>.
Dirección, UTP y los demás cargos no ven la página EPJA ni pueden activarla; esta tarea tampoco aparece en <i>Tareas por cargo</i>,
porque no se traspasa a otros cargos. Si un establecimiento necesita EPJA, la Dirección se lo pide a su administrador(a).</p>
<ol>
<li>Entre a <b>Aula › EPJA (jóvenes y adultos)</b> o a <b>Configuración y permisos › Activar o revisar EPJA</b>, y presione
<b>Activar EPJA en este establecimiento</b>.</li>
<li>En <b>Crear curso EPJA</b>, elija el <b>nivel</b>, la letra y, en media, la <b>formación</b> (Humanístico-Científica, TP con
especialidades o TP con oficios) y la especialidad u oficio. Presione <b>Crear</b>.</li>
<li>El curso se crea con el plan de estudios de su nivel y año (Bases Curriculares o Decreto 257, según la gradualidad), con formación
general e instrumental. Luego Dirección o UTP ajustan horas, agregan la formación diferenciada y asignan profesor(a) jefe y docentes
en la página del curso, como en cualquier otro curso.</li>
</ol>
<p>Con EPJA activo, los cursos EPJA se trabajan desde <b>Aula › Cursos</b> e <b>Informes</b> según las tareas de cada cargo, igual que
los demás cursos.</p>
<p>La página EPJA muestra además la tarjeta <b>Normativa vigente</b> (Ord. DEG N° 4369, calendario de implementación por año, formación
instrumental y diferenciada, evaluación y oficios) y el <b>Plan de estudios EPJA</b> del año, con las horas de cada nivel y modalidad.</p>
<p>Con <b>Desactivar EPJA</b> los cursos y registros se conservan, pero dejan de mostrarse en el libro de clases y el currículum.</p>
""", [(X + "admin-conf-epja.jpg", "Configuración y permisos: tarjeta EPJA, visible solo para la administración."),
      (X + "admin-epja.jpg", "Página EPJA del administrador(a), con el botón para activarlo."),
      (X + "epja-panel.jpg", "Cursos EPJA del año y formulario para crear un curso."),
      (X + "epja-normativa.jpg", "Normativa vigente: Bases Curriculares EPJA y su implementación gradual."),
      (X + "epja-plan.jpg", "Plan de estudios EPJA del año por nivel.")])

sec("evaluaciones_atrasadas_gestion", "Evaluaciones atrasadas de todo el establecimiento", """
<p>En <b>Aula › Evaluaciones atrasadas</b>, Dirección y UTP ven las de todos los cursos: cuántas hay, cuántas sin motivo registrado,
cuántas con recuperación agendada o vencida. Pueden registrar el motivo y la fecha de recuperación de cualquier estudiante
y descargar el listado en PDF o Excel para el consejo de profesores.</p>
""", [(X + "atrasadas.jpg", "Evaluaciones atrasadas de todo el establecimiento.")])

# ---------------------------------------------------------------- Convivencia y apoyo
sec("convivencia_gestion", "Convivencia escolar: anotaciones, derivaciones y entrevistas", """
<p><b>Estudiantes › Convivencia › Anotaciones y entrevistas</b> lista todas las anotaciones, con filtros por curso, tipo y estado de la
derivación. Arriba se avisa cuántas derivaciones están <b>pendientes de revisión</b>. Las anotaciones de un curso también se ven en la
pestaña <i>Convivencia</i> de ese curso.</p>
<h4>Gestionar una derivación</h4>
<ol>
<li>En la anotación derivada, presione <b>Gestionar</b>.</li>
<li>Cambie el <b>estado</b> (pendiente, en proceso, cerrada), indique el <b>protocolo activado</b> si corresponde
(vulneración de derechos, maltrato, connotación sexual, drogas, autolesión, Aula Segura, etc.) y escriba el <b>seguimiento</b>.</li>
<li>Guarde. Desde ahí mismo puede registrar una <b>Entrevista</b> o ver los <b>Pasos del protocolo</b>.</li>
</ol>
<h4>Entrevista rápida</h4>
<p>El botón <b>Entrevista rápida</b> busca al estudiante por nombre o RUT, permite elegir el protocolo a activar y registrar la
entrevista, imprimir el formato en blanco o descargar el acta de activación con sus datos. También muestra las derivaciones abiertas.</p>
<h4>Redes de apoyo y entrevistas (confidencial)</h4>
<p>En la ficha del estudiante se registran las <b>redes externas</b> (Mejor Niñez, OLN, OPD, Tribunal de Familia, CESFAM, etc.)
y las <b>entrevistas</b> con apoderado(a), estudiante o por activación de protocolo, con PDF para firmar.
El sostenedor y los profesores de asignatura solo ven que la anotación fue derivada, no el detalle.</p>
<p>Con <b>Exportar</b> se descarga el registro a Excel. Inspectoría, Convivencia y Dirección pueden eliminar anotaciones de otras personas.</p>
""", [(X + "conv-lista.jpg", "Registro de convivencia con derivaciones."), (X + "conv-entrevista-rapida.jpg", "Entrevista rápida y derivaciones abiertas."),
      (X + "dir-ficha.jpg", "Ficha del estudiante vista por Dirección.")])

sec("seguimiento", "Seguimiento de estudiantes en riesgo", """
<p><b>Estudiantes › Convivencia › Seguimiento de estudiantes</b> reúne a quienes tienen factores de riesgo: rendimiento (asignaturas
bajo 4,0), asistencia (bajo 85 %), conducta y derivaciones abiertas. Arriba se indica cuántos tienen dos o más factores (prioridad)
y cuántos no tienen entrevistas. El botón <b>Entrevista</b> de cada fila abre el registro de entrevista del estudiante.</p>
""", [(X + "seguimiento.jpg", "Seguimiento de estudiantes con factores de riesgo.")])

sec("pie", "Programa de Integración Escolar (PIE)", """
<p><b>Estudiantes › Inclusión (PIE y PACI) › Programa de Integración</b> lista a los estudiantes con diagnóstico de NEE. Pupitre
distingue dos cosas: el <b>diagnóstico</b> (NEE transitoria o permanente) y la <b>pertenencia al programa</b>. Un estudiante puede
tener diagnóstico sin pertenecer al PIE.</p>
<ol>
<li>En <b>Agregar o actualizar estudiante</b>, elija al estudiante, el tipo de NEE y el diagnóstico.</li>
<li>Marque <b>Pertenece al Programa de Integración (PIE)</b> e indique la fecha de ingreso y los apoyos.</li>
<li>El <b>Informe de avance PIE</b> se completa por curso (pestaña <i>Informes y actas</i> del curso): primer semestre o anual,
por estudiante, con PDF. Las notas y la asistencia se toman solas de la plataforma.</li>
</ol>
""", [(X + "pie.jpg", "Programa de Integración."), (X + "informe-pie-curso.jpg", "Informe de avance PIE del curso.")])

sec("pie_horas", "Horas de los profesionales PIE (Decreto 170)", """
<p>Desde <b>Estudiantes › Inclusión (PIE y PACI) › Programa de Integración › Horas de los profesionales PIE</b> se calcula, para cada curso con estudiantes que
<b>pertenecen</b> al PIE, el tiempo mínimo de apoyo que exige el Decreto 170/2009 y se compara con las horas asignadas.
Un diagnóstico sin incorporación al programa no suma horas.</p>
<ul>
<li><b>Mínimo por curso</b> (art. 87): 10 horas cronológicas semanales con Jornada Escolar Completa y 7 sin JEC, por grupo de
hasta 5 estudiantes. El régimen se toma de Actividades lectivas y se puede cambiar arriba a la derecha.</li>
<li><b>Aula regular</b> (art. 89): de ese tiempo, al menos 8 horas pedagógicas con JEC (6 sin JEC) son de co-enseñanza en la sala.
El resto se reparte entre apoyo fuera del aula, trabajo colaborativo con los profesores y trabajo con la familia y otros profesionales.</li>
<li><b>Trabajo colaborativo</b> (art. 86 b y Cartilla 2 del Mineduc, 2025): 3 horas cronológicas por curso con PIE para los profesores
de aula regular; son lectivas para ellos y no lectivas para los profesionales PIE.</li>
<li><b>Cupos</b> (art. 94): máximo 5 estudiantes con NEE transitorias y 2 con permanentes por curso. <b>TEL</b> (art. 88): sesiones
fonoaudiológicas individuales o en grupos de hasta 3, de 30 minutos como mínimo. En escuelas rurales, el aula multigrado cuenta como un curso.</li>
</ul>
<ol>
<li>En <b>Asignar horas</b>, elija el curso, el profesional y su función (educador(a) diferencial, fonoaudiólogo(a), psicólogo(a),
profesor(a) de aula regular, etc.).</li>
<li>Anote las horas en el aula regular (pedagógicas), fuera del aula, de trabajo colaborativo y con la familia u otros profesionales
(cronológicas). Para el profesor(a) de aula regular, anote solo sus 3 horas de trabajo colaborativo.</li>
<li>La tabla <b>Por curso</b> muestra en rojo lo que falta; <b>Por profesional</b>, si alguien supera su contrato o sus horas lectivas.</li>
</ol>
<p class="nota">La página cita sus fuentes y separa lo que Pupitre interpreta (por ejemplo, un curso con más de 5 estudiantes en el PIE
se calcula como dos grupos). Las horas lectivas del PIE también se suman en Gestión › Equipo › Carrera y asignaciones (Dotación).</p>
""", [(X + "pie-horas.jpg", "Horas de los profesionales PIE por curso y por profesional.")])

sec("paci", "PACI: Plan de Adecuación Curricular Individual (Decreto 83)", """
<p>El <b>PACI</b> es el Plan de Adecuación Curricular Individual que exige el Decreto Exento 83/2015 (el decreto lo llama
también «Plan de Adecuaciones Curriculares Individualizado»). En Pupitre se elabora para los estudiantes que <b>pertenecen</b> al PIE,
uno por año, desde <b>Estudiantes › Inclusión (PIE y PACI) › PACI</b> (el profesor(a) jefe lo ve en <b>Estudiantes › PACI</b>).</p>
<ul>
<li><b>Quién lo completa:</b> los profesionales que trabajan con el estudiante. Pueden hacerlo quienes tienen horas PIE en su curso
(Horas de los profesionales PIE) y quienes la coordinación agrega como <b>profesionales que lo completan</b>, por ejemplo
trabajador(a) social o kinesiólogo(a). Cada profesional puede sumar un <b>aporte</b> desde su especialidad.</li>
<li><b>Quién lo revisa:</b> la coordinación PIE lo marca como <b>revisado</b> o lo <b>devuelve con observaciones</b>. Si se modifica
después de revisado, vuelve a quedar en elaboración.</li>
<li>El profesor(a) jefe del curso lo puede consultar.</li>
</ul>
<ol>
<li>En la lista, presione <b>Elaborar</b> (o <b>Completar</b>) junto al estudiante.</li>
<li>Complete los elementos mínimos del decreto: necesidades educativas, adecuaciones de <b>acceso</b> (presentación de la
información, formas de respuesta, entorno, tiempo y horario), adecuaciones en los <b>objetivos de aprendizaje</b> (graduación,
priorización, temporalización, enriquecimiento o, en última instancia, eliminación), asignaturas, estrategias, tiempo de aplicación,
responsables, recursos, seguimiento, evaluación de resultados, revisión del plan y participación de la familia.</li>
<li>Use <b>Guardar y enviar a revisión</b> cuando esté listo. El botón <b>PDF</b> descarga el plan con espacio para firmas.</li>
</ol>
<p class="nota">La evaluación, calificación y promoción del estudiante se determinan según su PACI y el reglamento de evaluación
del establecimiento (Decreto 83, III.4). El PACI debe estar a disposición de la familia.</p>
""", [(X + "paci-lista.jpg", "Lista de PACI de los estudiantes del PIE."), (X + "paci-form.jpg", "PACI de un estudiante, con la revisión de la coordinación y los aportes de los profesionales.")])

sec("prioritarios", "Estudiantes prioritarios y preferentes (SEP)", """
<p>En <b>Gestión › PME y SEP › Prioritarios y preferentes</b>, según la nómina anual del Mineduc (Ley SEP 20.248), marque a los
estudiantes: elija <b>Todos (para marcar)</b>, seleccione los estudiantes y use <b>Marcar los seleccionados como</b> Prioritario(a),
Preferente o Quitar. El porcentaje de prioritarios define la concentración del establecimiento y la asignación docente correspondiente.</p>
""", [(X + "prioritarios.jpg", "Prioritarios y preferentes.")])

sec("alertas", "Alertas académicas y de asistencia", """
<p><b>Mi día › Asistente y alertas › Alertas de notas y asistencia</b> se actualiza sola con las notas y la asistencia del libro de clases. Tiene tres pestañas:</p>
<ul><li><b>Profesores con notas pendientes</b>: asignaturas sin notas en el semestre, sin evaluaciones nuevas hace más de 45 días,
o con evaluaciones aplicadas que aún no tienen notas.</li>
<li><b>Bajas notas</b>: estudiantes con asignaturas bajo 4,0 y en riesgo de repitencia.</li>
<li><b>Baja asistencia</b>: estudiantes bajo 85 %.</li></ul>
<p>El profesor(a) jefe ve las alertas de su curso; los cargos directivos y de apoyo, las de todo el establecimiento.</p>
""", [(X + "alertas.jpg", "Alertas del establecimiento.")])

sec("solicitudes", "Solicitudes de modificación de datos", """
<p>Profesores jefe, Inspectoría, Convivencia, Orientación y Equipo psicosocial solicitan cambios en los datos de los estudiantes
(nombre, RUT, fecha de nacimiento y otros). En <b>Gestión › Solicitudes</b>:</p>
<ul><li>Quien <b>solicita</b> ve el estado de sus solicitudes (pendiente, aprobada o rechazada).</li>
<li>Quien <b>resuelve</b> (Dirección, UTP y Secretaría) revisa cada cambio y lo <b>aprueba</b> (se aplica de inmediato) o lo
<b>rechaza</b>. El número de pendientes aparece junto al menú.</li></ul>
""", [(X + "solicitudes.jpg", "Solicitudes de modificación.")])

# ---------------------------------------------------------------- Gestión directiva y administrativa
sec("funcionarios", "Fichas de funcionarios", """
<p><b>Gestión › Equipo › Fichas y horas</b> registra a docentes y asistentes de la educación: RUT, título, mención, tipo de contrato
(titular o contrata), horas de contrato y su distribución lectiva/no lectiva según la Ley 20.903 (65/35, o 60/40 para docentes de
pre-kínder a 4° básico en establecimientos con 80 % o más de prioritarios; se puede fijar a mano).
Use <b>Nuevo funcionario</b> y <b>Exportar</b> para descargar la planilla.</p>
""", [(X + "funcionarios.jpg", "Fichas de funcionarios.")])

sec("actividades_lectivas", "Registro de actividades lectivas", """
<p>En <b>Gestión › Equipo › Actividades lectivas</b> se lleva el registro administrativo del año lectivo de Dirección, UTP e
Inspectoría General:</p>
<ol>
<li>En <b>Fechas y régimen</b>, indique si el año es con JEC (38 semanas) o sin JEC (40), las fechas de clases y vacaciones de
invierno y la resolución de la SEREMI (se puede adjuntar).</li>
<li>Registre las actividades que afectan los días de clases (suspensiones, jornadas, feriados) y sus recuperaciones.
El panel calcula las semanas lectivas, los días con clases y los días por recuperar.</li>
<li>En cada <b>Jornada de Evaluación</b>, presione <b>Subir o ver evidencias</b> y adjunte acta, registro de asistencia (firmas),
presentación, conclusiones y fotografías.</li>
<li><b>Excel</b> descarga el registro completo.</li>
</ol>
""", [(X + "actividades.jpg", "Registro de actividades lectivas.")])

sec("asistencia_personal", "Asistencia del personal", """
<ol>
<li>Cada día, en <b>Gestión › Equipo › Asistencia del personal</b>, marque el estado de cada funcionario: presente, atraso,
inasistencia, licencia médica, permiso administrativo, cometido o capacitación, u otro permiso.</li>
<li>Registre hora de entrada y salida, minutos de atraso y observaciones, y guarde.</li>
<li><b>Resumen mensual</b> muestra el consolidado del mes por funcionario.</li>
</ol>
""", [(X + "asistencia-personal.jpg", "Asistencia diaria del personal."), (X + "asist-personal-mes.jpg", "Resumen mensual.")])

sec("gestion_personal", "Gestión de personal (dotación y carrera docente)", """
<p><b>Gestión › Equipo › Carrera y asignaciones</b> muestra los docentes por <b>tramo de desarrollo profesional</b>, los resultados de
la <b>evaluación docente</b> (con alerta en Básico o Insatisfactorio, que requieren plan de superación) y las <b>asignaciones mensuales
estimadas</b> (BRP, tramo y alta concentración de prioritarios). <b>Dotación vs plan de estudios</b> compara las horas contratadas con
las que exige el plan de cada curso, más las horas lectivas asignadas en el Programa de Integración (PIE).</p>
""", [(X + "personal.jpg", "Carrera y asignaciones."), (X + "dotacion.jpg", "Dotación versus plan de estudios.")])

sec("pme", "PME / SEP: acciones, gastos y rendición", """
<ol>
<li>En <b>Gestión › PME y SEP › PME / SEP</b>, cree cada acción con <b>Nueva acción</b>: dimensión, responsable, fechas, monto
planificado y avance.</li>
<li>En <b>Gastos y rendición SEP</b> registre cada gasto asociado a una acción, con su categoría y respaldo. Las compras de
materiales para una acción del PME que se registran en <i>Inventario</i> pueden quedar como gasto SEP automáticamente.</li>
<li>El panel muestra los recursos del año, lo ejecutado, el saldo, el avance por dimensión y las acciones con plazo vencido.</li>
</ol>
""", [(X + "pme.jpg", "Plan de Mejoramiento Educativo."), (X + "pme-gastos.jpg", "Gastos y rendición SEP.")])

sec("pme_revision", "Revisión del PME", """
<p><b>Gestión › PME y SEP › Revisión del PME</b> revisa la coherencia del PME con el <b>PEI</b> (sellos, misión y visión), su relación
con el <b>Marco para la Buena Dirección y el Liderazgo Escolar</b> y, si el sostenedor es un SLEP, con los planes territoriales.
Entrega un índice de coherencia, sugerencias para fortalecer el PME, comentarios del equipo y un <b>Informe en Word</b>. Puede subir el
PEI como documento para que Pupitre lo lea.</p>
""", [(X + "pme-revision.jpg", "Revisión del PME.")])

# ---------------------------------------------------------------- Administración técnica
sec("usuarios", "Crear usuarios y asignar cargos", """
<p>Cada persona debe tener su propia cuenta. El <b>administrador(a) de plataforma del establecimiento</b> trabaja como un
superadministrador de su propio establecimiento: crea los usuarios y les asigna el cargo según lo que se le solicite.
También pueden hacerlo Dirección y UTP. Nadie ve ni crea usuarios de otro establecimiento.</p>
<h4>Desde «Usuarios, cursos y opciones avanzadas»</h4>
<ol>
<li>Entre a <b>Administración › Configuración y permisos</b> y presione <b>Usuarios, cursos y opciones avanzadas</b>.</li>
<li>Junto a <b>Usuarios</b>, presione <b>Añadir</b>: escriba el nombre de usuario, nombres, apellidos, correo y una contraseña
inicial (dos veces). Presione <b>Guardar</b>.</li>
<li>Se abre la ficha del usuario. Abajo, en <b>Perfil</b>, elija el <b>Rol</b> (Director(a), Jefe(a) de UTP, Profesor(a),
Educador(a) de párvulos, Encargado(a) de inventario, etc.), escriba su RUT y presione <b>Guardar</b>.</li>
<li>Entregue el usuario y la contraseña inicial a la persona y pídale que la cambie al ingresar.</li>
</ol>
<p>Las fichas de las cuentas, la activación y el restablecimiento de contraseñas se hacen más fácil desde
<b>Gestión › Equipo › Cuentas y uso</b> (ver la sección siguiente).
Para cambiar el cargo de alguien, abra su usuario y cambie el <b>Rol</b>. Para dar de baja a alguien, desmarque <b>Activo</b>:
no se borra su historial. Las funciones de cada cargo se ajustan en <b>Configuración y permisos › Tareas por cargo</b>.
En esta misma sección se administran <b>cursos, asignaturas, carga académica</b> (qué profesor dicta qué asignatura en cada
curso) y estudiantes.</p>
<div class="nota">Desde el establecimiento no se pueden crear superadministradores ni cargos del sostenedor. El superadministrador
de la plataforma es uno solo: cualquier solicitud de algo que no exista en la plataforma se dirige a él.</div>
<h4>Desde «Mis establecimientos» (administrador del sostenedor)</h4>
<p>El administrador(a) de plataforma del sostenedor usa <b>Crear usuario</b> en su panel: elige dónde trabaja la persona
(el sostenedor o un establecimiento), el cargo, nombres, usuario y contraseña inicial. Cuando entra a uno de sus establecimientos,
también puede usar «Usuarios, cursos y opciones avanzadas» de ese establecimiento.</p>
""", [(X + "adm-index.jpg", "Usuarios, cursos y opciones avanzadas."), (X + "adm-user-add.jpg", "Añadir un usuario."),
      (X + "adm-user-rol.jpg", "Asignar el cargo (Rol) del usuario.")])

sec("configuracion", "Configuración del establecimiento y permisos por cargo", """
<p><b>Administración › Configuración y permisos</b> tiene cuatro partes:</p>
<ul>
<li><b>Datos del establecimiento</b>: nombre, RBD, dirección, comuna, región, teléfono, nombres del director(a) y del jefe(a) de UTP,
resolución de reconocimiento oficial (sale en el certificado anual), alta concentración de prioritarios, evaluación con conceptos
de 1° a 4° básico, hora de la asistencia diaria, sugerencias con IA y texto al pie de documentos internos.</li>
<li><b>Imagen institucional e inicio</b>: color institucional y de acento, logo, foto de portada, lema, aviso para la comunidad
y qué noticias mostrar. La vista previa cambia en vivo. Los documentos oficiales mantienen el formato del Ministerio.</li>
<li><b>Listas</b>: protocolos de convivencia y redes de apoyo externas con los nombres de su Reglamento Interno.</li>
<li><b>Tareas por cargo</b>: una tabla con cada tarea y una casilla por cargo. Marque o desmarque y presione
<b>Guardar tareas por cargo</b>. Las tareas de módulos no activos aparecen en gris.</li>
</ul>
""", [(X + "configuracion.jpg", "Datos del establecimiento."), (X + "conf-imagen.jpg", "Imagen institucional con vista previa."),
      (X + "conf-tareas.jpg", "Tareas por cargo.")])

sec("comentarios", "Comentarios de los usuarios", """
<p><b>Administración › Comentarios</b> reúne los mensajes enviados con el botón <b>Enviar comentarios</b>: fecha, usuario,
tipo (error, sugerencia), texto y la pantalla desde donde se envió. Se pueden <b>Exportar</b> a Excel.</p>
""", [(X + "comentarios.jpg", "Comentarios recibidos.")])

sec("respaldos", "Respaldos (instalación local)", """
<p>Cuando Pupitre está instalado en un computador del establecimiento, <b>Administración › Respaldos</b> permite:</p>
<ul><li><b>Respaldar ahora</b> y descargar cualquier respaldo. Pupitre además respalda solo cada día mientras el computador esté encendido.</li>
<li>Indicar una <b>carpeta adicional</b> (por ejemplo, un disco externo) y cuántos respaldos conservar.</li>
<li>Subir los respaldos a la nube agregando la carpeta de respaldos a Google Drive para escritorio.</li></ul>
""")

# ---------------------------------------------------------------- Sostenedor
sec("red", "Mis establecimientos (panel del sostenedor)", """
<p>Los usuarios del sostenedor trabajan con todos sus establecimientos. <b>Mis establecimientos</b> muestra un resumen del año
de cada uno (estudiantes, cursos, promedio, asistencia, estudiantes con bajas notas y baja asistencia) y gráficos comparados.</p>
<ol>
<li>Presione <b>Entrar</b> en un establecimiento para ver sus cursos, notas, alertas, resultados y gestión con el menú habitual.</li>
<li>Para volver al panel, use <b>salir</b> junto al nombre del establecimiento en el menú.</li>
</ol>
<p>Abajo aparecen los <b>Usuarios del sostenedor</b>. El administrador(a) de plataforma del sostenedor ve además
<b>Crear usuario</b> para crear la primera cuenta de cada establecimiento (su administrador(a) o su director(a)).</p>
""", [(X + "sost-red.jpg", "Mis establecimientos."), (X + "adm-red-crear.jpg", "Crear usuario desde el panel del sostenedor.")])

sec("planes_territoriales", "Planes territoriales", """
<p>Para sostenedores y SLEP: registre el <b>Plan Estratégico Local (PEL)</b> y el <b>Plan Anual Local (PAL)</b> con sus objetivos
(uno por línea) y, si quiere, el archivo. Pupitre muestra el <b>alineamiento del PME</b> de cada establecimiento con su PEI, el PEL,
el PAL, la Estrategia Nacional de Educación Pública (ENEP) y el Modelo de Desarrollo de Capacidades.
Marque <b>Es un SLEP</b> si corresponde.</p>
""", [(X + "sost-planes.jpg", "Planes territoriales y alineamiento del PME.")])

sec("personal_sost", "Gestión de personal del sostenedor", """
<p><b>Gestión de personal</b> muestra la dotación de todos los establecimientos: tramos de la carrera docente, evaluación docente
y asignaciones mensuales estimadas, con exportación a Excel.</p>
""", [(X + "sost-personal.jpg", "Gestión de personal del sostenedor.")])

sec("solo_lectura", "Consulta en modo solo lectura", """
<p>El sostenedor(a) <b>ve todo</b> (cursos, notas, libro de clases, estudiantes, convivencia, informes, resultados, PME y personal)
<b>sin modificar</b>: las pantallas no guardan cambios. De convivencia solo ve que una anotación fue derivada, no los datos
confidenciales. Puede descargar informes y planillas y publicar eventos en el calendario para Dirección y niveles inferiores.</p>
""", [(X + "sost-inicio.jpg", "Inicio del sostenedor(a).")])

# ---------------------------------------------------------------- Superadministrador
sec("plataforma", "Panel de la plataforma: sostenedores y establecimientos", """
<p>El superadministrador(a) administra toda la plataforma. Niveles: <b>superadministrador › sostenedor</b> (con su administrador de
plataforma) <b>› establecimientos</b>. Un establecimiento sin sostenedor funciona solo, con su propio administrador.
Nadie ve datos de otro establecimiento.</p>
<h4>Crear un sostenedor</h4>
<ol><li>En <b>Establecimientos</b>, presione <b>Nuevo sostenedor</b>.</li>
<li>Escriba nombre y RUT, marque si es un SLEP y elija los <b>módulos</b> que pueden usar sus establecimientos.</li>
<li>Cree la <b>primera cuenta del sostenedor</b> (su administrador(a) de plataforma). Con ella el sostenedor crea los usuarios
de sus establecimientos.</li></ol>
<h4>Crear un establecimiento</h4>
<ol><li>Presione <b>Nuevo establecimiento</b>.</li>
<li>Complete nombre, sostenedor (o vacío si es independiente), <b>tipo</b> (escuela básica, liceo HC, liceo TP, polivalente
o básica y media), RBD, dirección y comuna.</li>
<li>Elija los <b>módulos activos</b>: gestión curricular, convivencia, funcionarios, asistencia del personal, PME/SEP, revisión del
PME, protocolos y asistente.</li>
<li>Ajuste las <b>Tareas por cargo</b> si el establecimiento lo pide (la administración del establecimiento también puede hacerlo).</li>
<li>Cree la <b>primera cuenta del establecimiento</b> (se recomienda su administrador(a) de plataforma o su director(a)) y guarde.</li></ol>
<h4>Trabajar dentro de un establecimiento</h4>
<p>Presione <b>Entrar</b> en la tarjeta del establecimiento: verá el menú completo, con todas las tareas, como si fuera de ese
establecimiento. Para volver al panel, use <b>salir</b> bajo <i>Está en:</i> en el menú.</p>
<h4>Desactivar</h4>
<p>En <b>Editar y módulos</b>, desmarque <b>Establecimiento activo</b> (o <b>Sostenedor activo</b>): sus usuarios dejan de poder
ingresar y los datos se conservan.</p><h4>Manuales de uso</h4>
<p>En el menú, <b>Plataforma › Manuales de uso</b> reúne los manuales de todos los cargos (este manual completo y uno por cargo),
ordenados por grupo. Con <b>Ver</b> se abren en el navegador y con <b>Descargar</b> se guardan para entregarlos a cada establecimiento.
Solo los ve el superadministrador(a).</p>
""", [(X + "sa-plataforma.jpg", "Panel de la plataforma."), (X + "sa-est-form.jpg", "Editar establecimiento: datos y módulos."),
      (X + "sa-est-modulos.jpg", "Tareas por cargo de un establecimiento."), (X + "sa-sost-form.jpg", "Editar sostenedor."),
      (X + "sa-dentro.jpg", "Trabajando dentro de un establecimiento."),
      (X + "sa-manuales.jpg", "Manuales de uso, a mano para el superadministrador(a).")])

# ---------------------------------------------------------------- Escuelas rurales: multigrado y unidocente
sec("rural_multigrado", "Escuela rural multigrado: cursos combinados y clase multigrado", """
<p>En una escuela rural varios niveles comparten sala y profesor(a). En Pupitre <b>cada nivel sigue siendo un curso propio</b>
(como en SIGE): sus estudiantes tienen las notas, el acta, el certificado y los OA de su nivel (Decreto 67/2018).
Un <b>curso combinado</b> agrupa los niveles que están en la misma sala, por ejemplo «Combinado 1°, 2° y 3° Básico».</p>
<h4>Dónde se ve</h4>
<ul>
<li><b>Aula › Mis cursos</b> muestra sus jefaturas (una por nivel) y el recuadro <b>Planificar una clase multigrado</b> con cada sala,
su profesor(a) y un botón por cada asignatura que usted dicta en dos o más niveles de la sala.</li>
<li>En <b>Mis asignaturas</b>, cada nivel lleva la etiqueta <i>multigrado</i>, con su leccionario y su libro de notas propios.</li>
</ul>
<h4>Planificar una clase multigrado</h4>
<ol>
<li>En <b>Mis cursos › Planificar una clase multigrado</b>, presione la asignatura (por ejemplo <b>Matemática</b>).</li>
<li>A la izquierda, en <b>Común a todos los niveles</b>, complete fecha, hora de inicio, horas pedagógicas, unidad o eje común,
la <b>actividad común y el trabajo diferenciado por nivel</b> (inicio común, desarrollo con tareas por nivel o por grupos, cierre
común) y los recursos.</li>
<li>A la derecha aparece una tarjeta por nivel con los <b>OA de las Bases Curriculares de ese nivel</b>. Marque los OA de cada
nivel y, si quiere, escriba un objetivo propio del nivel (si lo deja vacío se usa el texto de los OA marcados). El botón
<b>Construir objetivo (rúbrica Evaluación Docente)</b> de cada tarjeta arma ese objetivo desde los OA del nivel.</li>
<li>Presione <b>Guardar</b>. La clase queda en el leccionario de <b>cada nivel</b>, con sus propios OA.</li>
</ol>
<h4>Asistencia y firma, una sola vez para toda la sala</h4>
<p>Al abrir la clase se ve el aviso <b>Clase multigrado del curso combinado</b>. La lista de asistencia muestra a todos los
estudiantes de la sala agrupados por nivel. Marque P, A, T o R, escriba las observaciones y presione <b>Guardar y firmar</b> con su
clave: <b>una sola firma</b> deja firmadas las clases de todos los niveles.</p>
<h4>Notas, informes y horario</h4>
<ul>
<li>Las <b>evaluaciones y notas son de cada nivel</b>. Si la clase tiene evaluación con nota, márquela en el nivel que corresponda
con <b>Editar planificación</b>: cada nivel tiene su propio libro de notas.</li>
<li>Actas, certificados, informes de personalidad y concentraciones se emiten por nivel, como en cualquier curso.</li>
<li>En <b>Horarios</b>, los niveles de una sala comparten el mismo horario: el generador ubica cada asignatura <b>una vez para toda
la sala</b>, sin topes con el profesor(a).</li>
</ul>
<div class="nota">Las asignaturas que en la sala dicta otro docente (por ejemplo un profesor de Inglés o de Educación Física que
viene algunos días) se ven en el libro de ese docente, y él firma sus propias clases.</div>
""", [(X + "rural-cursos.jpg", "Mis cursos: jefaturas de cada nivel y clase multigrado por asignatura."),
            (X + "rural-clase-multigrado.jpg", "Planificar una clase multigrado: actividad común y OA de cada nivel."),
      (X + "rural-objetivo-rubrica.jpg", "Constructor de objetivo en una clase multigrado (un nivel a la vez)."),
      (X + "uni-clase-asistencia.jpg", "Asistencia de toda la sala agrupada por nivel, con una sola firma.")])

sec("rural_configurar", "Configurar una escuela rural: cursos combinados", """
<p>Lo hace Dirección, UTP o el administrador(a) de plataforma del establecimiento.</p>
<ol>
<li>Cree los cursos de cada nivel como siempre (o impórtelos de SIGE) y cargue el plan oficial de cada uno.</li>
<li>Entre a <b>Administración › Configuración y permisos › Usuarios, cursos y opciones avanzadas</b>.</li>
<li>En <b>Cursos combinados (multigrado)</b>, presione <b>Añadir</b>: escriba el año, el <b>profesor(a) a cargo</b> de la sala
(puede ser el profesor(a) encargado(a) o el director(a) que también hace clases) y, si quiere, un nombre. Si deja el nombre vacío,
se arma con los niveles (por ejemplo «Combinado 1°, 2° y 3° Básico»). Guarde.</li>
<li>Abra cada curso de la sala (en <b>Cursos</b> de esa misma sección) y elija ese curso combinado en el campo <b>curso combinado</b>. La ficha del
curso combinado muestra abajo los niveles que forman la sala.</li>
<li>En la <b>carga académica</b> de cada nivel asigne el profesor(a) de cada asignatura. Para planificar una clase multigrado de una
asignatura, la misma persona debe dictarla en los niveles de la sala.</li>
<li>Vaya a <b>Currículum › Horarios</b> y presione <b>Generar horario</b> con «Todos los cursos»: los niveles de la sala quedan con el mismo horario.</li>
</ol>
<div class="nota">Una sala de párvulos también puede ser un curso combinado (por ejemplo NT1 y NT2 con la misma educadora).</div>
""", [(X + "rural-admin-combinados.jpg", "Lista de cursos combinados (multigrado)."),
      (X + "rural-admin-combinado-editar.jpg", "Curso combinado: profesor(a) a cargo y niveles de la sala.")])

sec("unidocente", "Escuela unidocente: una sola profesora para todos los niveles", """
<p>En una escuela unidocente, un solo profesor(a) encargado(a) atiende todos los niveles (por ejemplo 1° a 6° básico) en
<b>una sala</b>: dirige la escuela, es profesor(a) jefe de cada nivel y dicta todas las asignaturas. Pupitre lo resuelve sin
módulos especiales:</p>
<ul>
<li><b>Cuenta con cargo Director(a)</b>: así tiene las tareas de gestión (matrícula, informes, certificados, actas, convivencia,
PME, configuración y comentarios) y aprueba ella misma las solicitudes de cambio de datos.</li>
<li><b>Profesora jefe de cada nivel</b> y <b>profesora de todas las asignaturas</b> en la carga académica de cada curso.</li>
<li><b>Un curso combinado</b> con todos los niveles y ella como profesora a cargo («Sala única (1° a 6° básico)»).</li>
</ul>
<h4>Su día en Pupitre</h4>
<ol>
<li>Al entrar, el Asistente le muestra las clases por firmar y lo pendiente de toda la escuela.</li>
<li>En <b>Aula › Cursos</b>, en el recuadro <b>Planificar una clase multigrado</b>, presione la asignatura de la hora y planifique una sola clase para toda la
sala, con los OA de cada nivel. Si prefiere planificar con anticipación, puede dejar planificada la semana.</li>
<li>Al hacer la clase, abra la clase, registre la asistencia de todos los niveles y firme <b>una sola vez</b>.</li>
<li>Ingrese las notas de cada nivel en su libro de notas (botón <b>Notas</b> de cada nivel en <b>Mis asignaturas</b>).</li>
<li>Al cierre del semestre, emita informes, actas y certificados de cada nivel desde <b>Aula › Informes</b>.</li>
</ol>
<h4>Qué cambia respecto de una escuela con equipo</h4>
<ul>
<li>No necesita cuentas de UTP, inspectoría ni secretaría: todo lo hace la misma persona. Si la escuela recibe apoyo
(por ejemplo una educadora diferencial PIE o un profesor de Religión), se le crea su cuenta con su cargo y asignaturas.</li>
<li>El <b>horario</b> es uno solo para la sala: el generador reparte todas las asignaturas sin topes, porque todos los niveles
comparten profesora.</li>
<li>El <b>Registro de actividades lectivas</b> queda disponible para que el sostenedor vea la jornada de la profesora
encargada.</li>
</ul>
<div class="nota">Si en la plataforma falta algo que la escuela unidocente necesita, solicítelo al superadministrador(a) de
Pupitre. En la versión de prueba, la escuela de ejemplo es la <b>Escuela Rural Unidocente Las Quilas</b> (enlace de
demostración «Escuela rural unidocente»).</div>
""", [(X + "demo-unidocente.jpg", "Enlace de demostración de la escuela unidocente."),
      (X + "uni-cursos.jpg", "Una sala única con los seis niveles, todos a cargo de la misma profesora."),
      (X + "uni-libro.jpg", "Planificar una clase multigrado para la sala única, por asignatura."),
      (X + "uni-clase-multigrado.jpg", "Clase multigrado de Matemática con los OA de 1° a 6° básico."),
      (X + "uni-horarios.jpg", "Horario único de la sala generado sin topes.")])

# ---------------------------------------------------------------- Funcionarios en la plataforma y demostraciones
sec("cuentas", "Funcionarios en la plataforma: cuentas, contraseñas y uso", """
<p><b>Gestión › Equipo › Cuentas y uso</b> muestra quién tiene cuenta, cuándo ingresó por última vez y qué herramientas
usó en los últimos 30 días. Arriba hay cuatro contadores (usaron la plataforma esta semana, sin uso esta semana, más de 30 días sin uso
y nunca han ingresado); al hacer clic en uno se filtra la lista. También se filtra por cargo, por uso o buscando por nombre, usuario,
RUT o correo.</p>
<h4>Quién ve qué</h4>
<ul>
<li><b>Administrador(a) de plataforma del establecimiento</b>: todas las cuentas de su establecimiento, y además las <b>edita</b>.</li>
<li><b>Dirección y UTP</b>: el uso de la plataforma de <b>su nivel y los inferiores</b>, nunca hacia arriba (UTP no ve el uso de
Dirección). Pueden abrir la ficha de cada persona, pero no modificarla.</li>
<li><b>Superadministrador(a)</b>: en <b>Plataforma › Funcionarios y cuentas</b>, las cuentas de toda la plataforma, filtrando por
establecimiento o por nivel sostenedor.</li>
</ul>
<h4>Editar la ficha de una cuenta (administración)</h4>
<ol>
<li>Presione <b>Ficha</b> en la fila de la persona.</li>
<li>Corrija nombres, apellidos, correo, RUT o el <b>cargo en la plataforma</b>, o desmarque <b>Cuenta activa</b> para que deje de
ingresar (su historial se conserva). Guarde.</li>
</ol>
<p>Desde un establecimiento nunca se modifican cuentas del sostenedor ni del superadministrador(a).</p>
<h4>Restablecer una contraseña olvidada</h4>
<ol>
<li>En la ficha, presione <b>Restablecer contraseña</b> y confirme. La contraseña anterior deja de funcionar y se cierran las sesiones
abiertas de esa persona.</li>
<li>Aparece una <b>contraseña temporal</b> que <b>solo se muestra esa vez</b>: cópiela con <b>Copiar</b> y entréguela a la persona.</li>
<li>Al ingresar con su usuario y la contraseña temporal, Pupitre le pide elegir una nueva antes de continuar.</li>
</ol>
<h4>Uso de la plataforma</h4>
<p>La ficha muestra el estado, último ingreso, última actividad, días con uso en los últimos 30 días (con un cuadro por día),
las herramientas que usó y cuántos días, el detalle por día y, en el establecimiento, su ficha de funcionario y las asignaturas que dicta.
Sirve para acompañar a quienes no están usando la plataforma.</p>
<div class="nota">En las demostraciones se pueden mirar las fichas, pero no modificarlas ni restablecer contraseñas.</div>
""", [(X + "cuentas-lista.jpg", "Cuentas y uso (administrador(a) del establecimiento)."),
      (X + "cuenta-clave-temporal.jpg", "Contraseña temporal recién restablecida y uso de la plataforma."),
      (X + "cuentas-utp.jpg", "Vista de UTP: su nivel y los inferiores, solo lectura."),
      (X + "sa-cuentas.jpg", "Superadministrador(a): cuentas de toda la plataforma.")])

sec("demostraciones", "Demostraciones: vitrina y enlaces por tipo de establecimiento", """
<p>Con la versión de prueba (datos ficticios), la dirección <b>/demo/</b> es una <b>página pública de vitrina</b> con todos los tipos
de establecimiento y sus funciones destacadas: escuela básica, escuela rural multigrado, escuela rural unidocente, liceo
Científico-Humanista, Técnico-Profesional, Polivalente, EPJA y sostenedor con varios establecimientos. Es la dirección única para compartir.</p>
<ul>
<li>Cada tarjeta tiene <b>Recorrer esta demostración</b>, que abre el enlace de ese tipo (por ejemplo <b>/demo/unidocente/</b>).</li>
<li>En el enlace se elige el <b>cargo</b> con que se quiere entrar, sin contraseña. Después se cambia de cargo desde la barra amarilla superior.</li>
<li>Cada enlace muestra solo su establecimiento. Nunca se entra como superadministrador(a), no se puede cambiar la contraseña ni
entrar al panel técnico, y las cuentas no se pueden modificar.</li>
</ul>
""", [(X + "demo-vitrina.jpg", "Vitrina pública de demostraciones (/demo/)."),
      (X + "demo-unidocente.jpg", "Enlace de demostración de un tipo de establecimiento.")])

sec("documentos_oficiales", "Documentos oficiales: oficios, memorándums, actas, reuniones y entrevistas", """
<p>En <b>Gestión › Documentos oficiales</b> (Secretaría, Dirección, UTP e Inspectoría General) se redactan, numeran y archivan los
documentos del establecimiento. Hay cinco tipos y cada uno lleva su propia <b>numeración correlativa por año</b>: Oficio N° 015/2026,
Memorándum N° 003/2026, Acta, Acta de reunión y Registro de entrevista. El número lo pone Pupitre al guardar, en orden, y no se repite.</p>
<ol>
<li>En la tarjeta del tipo de documento, presione <b>Nuevo</b>. Arriba se ve el número que recibirá.</li>
<li>Complete los campos. Pupitre propone la fecha de hoy y, en oficios, memorándums y actas, al director(a) como firmante.
  <ul>
  <li><b>Oficio</b>: comunicación hacia fuera (Deprov, SEREMI, Superintendencia, municipio, otras instituciones). Lleva
  ANT. (antecedentes), MAT. (materia), DE, A, texto y distribución.</li>
  <li><b>Memorándum</b>: comunicación interna entre funcionarios o unidades.</li>
  <li><b>Acta</b>: constancia de un hecho (entrega de textos, inventario, visita, ceremonia).</li>
  <li><b>Acta de reunión</b>: consejo de profesores, equipo directivo, consejo escolar, reunión con apoderados. Lleva participantes,
  tabla, desarrollo y acuerdos con responsables.</li>
  <li><b>Registro de entrevista</b>: con apoderados, funcionarios u otras personas; puede ligarse a un estudiante por su RUT.
  Las entrevistas de convivencia de un estudiante se siguen registrando en su ficha.</li>
  </ul></li>
<li>Presione <b>Emitir</b>. El documento queda con su número y se descarga con <b>PDF con membrete</b> para firmarlo, timbrarlo y
archivarlo. Las actas incluyen una planilla de firmas de los participantes.</li>
<li><b>Formato</b> descarga el documento en blanco, con el membrete, para completarlo a mano.</li>
</ol>
<h4>Archivo y búsqueda</h4>
<p>La lista muestra todos los documentos del año. Se filtra por año, tipo y estado, y se busca por número (15 o 015/2026),
materia, destinatario, persona o texto. <b>Libro de registro (Excel)</b> descarga el registro de correspondencia con lo que
está filtrado.</p>
<div class="nota">Un documento con número <b>no se borra</b>. Si se emitió por error, ábralo y use <b>Anular este documento</b>
indicando el motivo: queda en el archivo marcado como anulado y su número no se reutiliza, para que la numeración no tenga saltos.
Si este año ya emitió documentos en papel, al crear el primero de cada tipo puede indicar el <b>número con que parte</b>.</div>
<div class="nota">Marque <b>Confidencial</b> cuando el contenido sea reservado (las entrevistas parten marcadas). En el archivo
se ve su número, pero solo lo abren quien lo registró y la Dirección.</div>
""", [(X + "doc-archivo.jpg", "Archivo de documentos oficiales con el próximo número de cada tipo."),
      (X + "doc-nuevo-oficio.jpg", "Nuevo oficio: el número se asigna al emitirlo."),
      (X + "doc-pdf-oficio.jpg", "Oficio en PDF con membrete del establecimiento, ANT., MAT., DE y A."),
      (X + "doc-pdf-reunion.jpg", "Acta de reunión con tabla, acuerdos y planilla de firmas."),
      (X + "doc-busqueda.jpg", "Búsqueda en el archivo."),
      (X + "doc-ficha.jpg", "Documento emitido: guardar cambios o anularlo con su motivo.")])

# ---------------------------------------------------------------- Nuevas (diciembre de 2026)

# ---------------------------------------------------------------- Diciembre de 2026: banco, acompañamiento, inventario, avisos, IA
sec("banco", "Banco de preguntas", """
<p>El <b>Banco de preguntas</b> (botón en <i>Ensayos</i>) guarda preguntas reutilizables para armar ensayos SIMCE, DIA y PAES.
Cada establecimiento ve <b>su propio banco</b> y el <b>banco común de Pupitre</b>, que carga solo el superadministrador(a) con pruebas
liberadas oficiales (DEMRE, Agencia de Calidad).</p>
<h4>Cargar preguntas</h4>
<p>Con <b>Subir archivo o extraer preguntas</b>:</p>
<ol>
<li>En <b>Datos de las preguntas</b>, indique tipo de ensayo, prueba, nivel, fuente y referencia (ej.: «DEMRE, PAES Competencia
Lectora 2024»). Marque la casilla que confirma que el material es de uso libre o que el establecimiento tiene permiso: es obligatoria.</li>
<li>Elija cómo cargarlas: <b>subir un archivo</b> (PDF con texto, Word, Excel o texto; reconoce el formato «1. Enunciado» y «A) …»),
<b>pegar las preguntas</b>, <b>extraerlas del material de apoyo</b> (los archivos largos se procesan por partes) o usar la
<b>planilla Excel</b> del banco, fila a fila. Si la IA está activa, también reconoce otros formatos y puede proponer preguntas nuevas.</li>
<li>También puede crear una pregunta a mano con <b>Nueva pregunta</b> (con imagen de hasta 2 MB) o enviar al banco las preguntas de
un ensayo ya hecho.</li>
</ol>
<p>Todo entra <b>«por revisar»</b>. Revise cada pregunta (enunciado, alternativas, clave, eje, OA, habilidad y dificultad) y
<b>apruébela</b>; también puede marcar varias y usar <b>Aprobar marcadas</b>. Las preguntas de un mismo texto quedan ligadas a él.</p>
<h4>Armar un ensayo desde el banco</h4>
<ol>
<li>Filtre por tipo, prueba, nivel, eje, habilidad, OA, dificultad, estado o fuente.</li>
<li>En <b>Armar ensayo</b> elija <b>Con las preguntas marcadas</b> o <b>Automático</b>: Pupitre elige solo preguntas aprobadas,
equilibradas por eje y de fácil a difícil, y deja juntas las preguntas de un mismo texto.</li>
<li>Indique curso, nombre, tipo, prueba, fecha y si quiere <b>dos formas</b> (A y B, con otro orden de preguntas y, si marca la
casilla, de alternativas). Presione <b>Armar ensayo</b>.</li>
<li>El ensayo queda listo con cuadernillo y pauta: se imprime, se aplica y se analiza como cualquier ensayo. Al cargar las respuestas,
el banco guarda el logro real de cada pregunta.</li>
</ol>
<div class="nota">Las pruebas liberadas oficiales y el material propio se pueden usar. Los ensayos de preuniversitarios, editoriales u
otros autores tienen derechos de autor: súbalos solo si el establecimiento tiene permiso. El material de terceros queda marcado en la lista.</div>
""", [(X + "banco.jpg", "Banco de preguntas con filtros y estado de revisión."),
      (X + "banco-importar.jpg", "Cargar preguntas: archivo, texto pegado, material de apoyo o planilla."),
      (X + "banco-armar.jpg", "Armar un ensayo con preguntas marcadas o en forma automática.")])

sec("acompanamiento", "Acompañamiento al aula: observación de clases y retroalimentación", """
<p><b>Aula › Acompañamiento al aula</b> (tarea <i>Acompañamiento al aula</i>: Dirección, UTP y coordinación de ciclo) sirve para
observar clases con una pauta común, retroalimentar al docente y hacer seguimiento de lo acordado. Tiene dos pestañas:
<i>Observaciones y retroalimentación</i> y <i>Pautas</i>.</p>
<h4>El panel</h4>
<p>Muestra cuántos docentes se han observado en el año, las observaciones compartidas, las que están <b>por retroalimentar</b> y los
<b>seguimientos pendientes</b>; la lista de docentes con su número de observaciones, la última y su nivel (botón <b>Observar</b>); los
compromisos con fecha de seguimiento; los <b>indicadores con menor nivel</b> del establecimiento (para orientar la formación del
equipo) y todas las observaciones del año.</p>
<h4>Observar una clase</h4>
<ol>
<li>Presione <b>Nueva observación</b> (u <b>Observar</b> junto al docente). Complete docente, curso y asignatura, tipo de visita,
fecha y horas, estudiantes presentes, el <b>foco acordado</b> con el docente (opcional) y el objetivo de la clase como lo comunicó.</li>
<li>Pupitre revisa el objetivo con la rúbrica de <b>formulación de objetivos</b> de la Evaluación Docente.</li>
<li>Marque cada indicador mientras observa. Son 21, en tres momentos: <b>Inicio</b> (I1 a I5), <b>Desarrollo</b> (D1 a D11) y
<b>Cierre</b> (C1 a C5). Cada uno indica su estándar del <b>Marco para la Buena Enseñanza</b> y el indicador del Portafolio
que se relaciona. Los niveles son Destacado, Competente, Básico e Insatisfactorio; lo que no alcance a ver, déjelo en
<b>No observado</b>: no baja el promedio.</li>
<li>Escriba el registro de cada momento (evidencias concretas) y guarde. Mientras es <b>borrador</b> solo lo ve usted; al
<b>compartirla</b>, el docente la ve en <i>Mis observaciones de clase</i>.</li>
</ol>
<h4>Retroalimentar</h4>
<p>Desde la observación, presione <b>Retroalimentación</b>. La conversación sigue cinco pasos: <b>1. Reconocer</b> fortalezas con
evidencia, <b>2. Reflexionar</b> (con preguntas sugeridas y lo que dijo el docente), <b>3. Focalizar</b> un solo aspecto de mejora
(el indicador que se prioriza), <b>4. Acordar</b> acciones concretas y <b>5. Apoyar y hacer seguimiento</b>, con la fecha de la próxima
visita. Cuando se cumple, marque <b>Seguimiento realizado</b>.</p>
<h4>Historial y documentos</h4>
<ul>
<li><b>Historial del docente</b>: todas sus observaciones y la evolución de cada indicador, con PDF.</li>
<li><b>PDF</b> de cada observación, con su retroalimentación, para firmar.</li>
<li><b>Pautas › Imprimir pauta en blanco</b>: la pauta en papel para observar sin computador.</li>
</ul>
<div class="nota">Dirección y UTP ven todas las observaciones compartidas; la coordinación de ciclo, solo las suyas.
La redacción de los indicadores es un criterio de Pupitre basado en el MBE 2021 y la rúbrica de la Evaluación Docente, no un texto
oficial del Ministerio.</div>
""", [(X + "acomp-panel.jpg", "Panel de acompañamiento al aula."),
      (X + "acomp-observar.jpg", "Pauta de observación: indicadores de inicio con su estándar del MBE."),
      (X + "acomp-retro.jpg", "Retroalimentación en cinco pasos."),
      (X + "acomp-historial.jpg", "Historial de un docente con la evolución por indicador.")])

sec("acompanamiento_docente", "Mis observaciones de clase", """
<p>Cuando el equipo directivo observa una de sus clases y la comparte, aparece en <b>Aula › Mis observaciones de clase</b> (con un
número junto al menú si hay algo nuevo). Para cada observación ve la fecha, el curso, quién observó, el promedio de inicio,
desarrollo y cierre, y el foco acordado.</p>
<ol>
<li>Presione <b>Ver detalle</b> para leer la pauta completa, los registros y la retroalimentación.</li>
<li>Escriba su <b>comentario</b> y marque su <b>conformidad</b>; quien observó lo verá.</li>
<li>Descargue el <b>PDF</b> si necesita firmarlo o guardarlo.</li>
</ol>
<p>La tabla <b>Evolución por indicador</b> muestra cómo ha cambiado cada indicador de una observación a otra
(D Destacado, C Competente, B Básico, I Insatisfactorio, NO No observado). Las observaciones en borrador no se ven.</p>
""", [(X + "acomp-mias.jpg", "Mis observaciones de clase, con la evolución por indicador.")])

sec("inventario", "Inventario de materiales", """
<p><b>Gestión › Inventario</b> lleva el stock de materiales del establecimiento, a quién se entregan o prestan, las solicitudes de
compra y las compras ligadas al PME. Tiene cuatro pestañas.</p>
<h4>Materiales y stock</h4>
<ol>
<li>Presione <b>Nuevo material</b>: nombre, código, categoría (oficina, útiles, didáctico, tecnología, deportes, laboratorio, arte,
aseo, mobiliario u otro), unidad, ubicación, <b>stock mínimo</b> y si es <b>consumible</b> (se entrega) o <b>devolutivo</b> (se presta
y se devuelve). Si se compró para una acción del PME, indíquela. También puede <b>Importar Excel</b>.</li>
<li>Arriba se ven los materiales activos, cuántos están en el mínimo o bajo él, los préstamos sin devolver (y vencidos) y las
solicitudes en curso. Los avisos rojos indican qué hay que <b>solicitar</b> y qué préstamos están <b>vencidos</b>.</li>
<li>Filtre por categoría o por estado (bajo el mínimo, comprados para el PME, dados de baja). Descargue el inventario en <b>PDF</b> o <b>Excel</b>.</li>
<li>Al abrir un material se ven su stock, su mínimo, su acción del PME y todos sus <b>movimientos</b>. En <b>Registrar movimiento</b>
anote entradas, entregas, préstamos, devoluciones, ajustes o bajas.</li>
</ol>
<h4>Entregas y préstamos</h4>
<p>Registre a quién se facilita cada material: un funcionario con cuenta, u otra persona o curso (estudiante, apoderado, taller),
el motivo y, si es préstamo, la fecha en que debe volver. Los préstamos quedan abiertos hasta que presione <b>Devuelto</b> y avisan si
se pasa la fecha. Cada entrega tiene su <b>comprobante PDF</b> para firmar.</p>
<h4>Solicitudes y compras</h4>
<p>El recorrido es: <b>solicitada › aprobada por Dirección › comprada › recibida en bodega</b> (al recibirla se suma al stock).</p>
<ol>
<li>Con <b>Solicitar</b> junto a un material bajo el mínimo, o en <b>Nueva solicitud de compra</b>, indique el material (o descríbalo si
aún no está en el inventario), la cantidad, el monto estimado, la acción del PME si corresponde y el motivo.</li>
<li>Dirección la <b>aprueba</b> o la <b>rechaza</b>.</li>
<li>Al comprar, presione <b>Registrar compra</b> (proveedor, documento y monto). Si es para una acción del PME, puede quedar registrada
como gasto SEP. Al llegar, presione <b>Recibido</b>.</li>
</ol>
<h4>Compras del PME</h4>
<p>Muestra, por cada acción del Plan de Mejoramiento, lo solicitado, comprado y recibido, con el monto comprado frente al planificado
y los materiales del inventario que pertenecen a esa acción. Al final se listan las acciones sin compras de materiales.</p>
<div class="nota">El Asistente avisa los materiales bajo el stock mínimo sin solicitud de compra, los préstamos vencidos y, a Dirección,
las solicitudes por aprobar. Por defecto administran el inventario el Encargado(a) de inventario y Dirección; lo consultan UTP,
Inspectoría, Encargado(a) SEP, Secretaría y el sostenedor.</div>
""", [(X + "inv-materiales.jpg", "Materiales y stock con avisos de stock bajo y préstamos vencidos."),
      (X + "inv-material.jpg", "Ficha de un material con sus movimientos."),
      (X + "inv-prestamos.jpg", "Entregas y préstamos."),
      (X + "inv-solicitudes.jpg", "Solicitudes y compras: de la solicitud a la recepción en bodega."),
      (X + "inv-pme.jpg", "Compras de materiales por acción del PME.")])

sec("avisos_apoderados", "Avisos a apoderados (correo y WhatsApp)", """
<p><b>Gestión › Avisos a apoderados</b> envía alertas automáticas y recordatorios a los apoderados por <b>correo electrónico</b> y por
<b>WhatsApp oficial</b> (no se usan SMS). Solo reciben los apoderados que <b>autorizaron</b> ese canal en su ficha familiar o en
<b>Autorizaciones</b>.</p>
<ul>
<li><b>Nuevo aviso o recordatorio</b>: elija los destinatarios, el canal, el texto y, si quiere, la fecha de envío. Dirección, UTP,
Inspectoría y Convivencia escriben a cualquier curso; el profesor(a) jefe, solo a su curso.</li>
<li><b>Alertas automáticas</b> (las configuran Dirección y UTP en <b>Configurar</b>): inasistencias seguidas, asistencia anual baja,
promedio bajo en una asignatura, anotación negativa, anotación positiva (felicitación) y evaluación atrasada sin rendir, cada una
con su umbral y sus canales. La revisión es diaria, de lunes a viernes; con <b>Ver qué se enviaría hoy</b> se revisa antes de enviar.</li>
<li><b>Registro de envíos</b>: lo enviado, a quién, por qué canal y su estado.</li>
</ul>
<div class="nota">Los avisos de anotaciones no incluyen la descripción: invitan a comunicarse con el establecimiento. Si un apoderado(a)
pide no recibir más avisos, desmarque su autorización. En la versión de prueba los avisos quedan «simulados».</div>
""", [(X + "avisos-apoderados.jpg", "Avisos a apoderados: canales, alertas automáticas y últimos envíos.")])

sec("ia", "Inteligencia artificial", """
<p>En <b>Plataforma › Inteligencia artificial</b> (solo el superadministrador(a)) se elige el proveedor de IA que usan el asistente de
planificación, la revisión del PME y el banco de preguntas: <b>automático</b>, <b>Claude</b>, <b>Gemini</b> o <b>apagado</b>, y el modelo.
Las claves se guardan solo como variables de entorno del servidor (nunca en la plataforma). La página muestra el estado de cada clave
y permite <b>Probar conexión</b>.</p>
<p>Cada establecimiento activa o no las sugerencias con IA en <b>Configuración y permisos</b>. Antes de enviar texto a la IA se borran
RUT y correos. Sin IA, el asistente sigue funcionando con reglas fijas.</p>
""", [(X + "sa-ia.jpg", "Inteligencia artificial: proveedor, modelo y diagnóstico.")])
