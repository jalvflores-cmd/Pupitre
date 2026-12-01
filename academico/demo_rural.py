"""Escuela rural multigrado de demostración (datos ficticios).

«Escuela Rural Los Maitenes»: cinco docentes, tres cursos combinados (multigrado) y un profesor encargado que dirige
la escuela y además hace clases. Cada nivel es un curso propio (SIGE, notas, acta y certificado según el
Decreto 67/2018, OA de las Bases Curriculares de su nivel) y los niveles de cada sala forman un curso combinado:
se planifica y registra una sola clase multigrado con los OA de cada nivel.

«Escuela Rural Unidocente Las Quilas»: una sola profesora encargada (cargo Director(a)) atiende de 1° a 6° básico en
una sala combinada: dirige, hace de UTP, es profesora jefe de cada nivel y dicta todas las asignaturas.

Lo crea `python manage.py datos_demo` (solo si no existe: nunca modifica una escuela ya creada).
Usuarios (contraseña demo1234): rural.encargado, rural.profesora, rural.parvularia, rural.profesor, rural.pie;
unidocente.encargada.
"""
import random
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from .models import (
    Anotacion, AsignaturaCurso, AsistenciaClase, Calificacion, Clase, Curso, CursoCombinado, Establecimiento,
    Estudiante, Evaluacion, Funcionario, Nivel, Perfil, Religion, anio_actual,
)
from .rut import calcular_dv
from .tenencia import en_establecimiento

NOMBRE = "Escuela Rural Los Maitenes"
SLUG = "rural"
CLAVE = "demo1234"

DATOS = {
    "nombre": NOMBRE, "rbd": "18245", "comuna": "San Fabián", "region": "Ñuble",
    "direccion": "Camino a Los Maitenes km 6, sector El Roble", "telefono": "+56 9 5555 0186",
    "director": "Héctor Riquelme Sáez", "jefe_utp": "Héctor Riquelme Sáez",
    "oferta": Establecimiento.Oferta.BASICA, "rural": True, "alta_concentracion": True,
    "pct_prioritarios": Decimal("88"), "color_principal": "#2E6B30", "color_acento": "#E0A526",
    "lema": "Aprender juntos, desde el campo", "pie_documentos": "Escuela rural multigrado · Datos ficticios de demostración",
    "resolucion_reconocimiento": "Resolución Exenta N° 0000 (ficticia, demostración)",
    "mensaje_inicio": "Escuela rural multigrado de demostración: tres cursos combinados, cinco docentes y un profesor "
                      "encargado que también hace clases. Todos los datos son ficticios.",
}

# usuario, nombre, apellidos, cargo en la plataforma, ficha (cargo, título, mención, horas, primer ciclo), rut
DOCENTES = [
    ("rural.encargado", "Héctor", "Riquelme Sáez", Perfil.Rol.DIRECTOR,
     ("DIRECTIVO", "Profesor de Educación General Básica", "Profesor encargado de escuela rural (dirección y UTP)", 44, False),
     11_870_452),
    ("rural.profesora", "Marta", "Jara Cifuentes", Perfil.Rol.PROFESOR,
     ("DOCENTE", "Profesora de Educación General Básica", "Primer ciclo, escuela multigrado", 44, True), 13_602_118),
    ("rural.parvularia", "Javiera", "Ulloa Pincheira", Perfil.Rol.EDUCADORA,
     ("DOCENTE", "Educadora de Párvulos", "", 44, True), 16_244_935),
    ("rural.profesor", "Cristián", "Sanhueza Bravo", Perfil.Rol.PROFESOR,
     ("DOCENTE", "Profesor de Educación Física", "Inglés y Religión (habilitado)", 30, True), 15_118_730),
    ("rural.pie", "Daniela", "Fuentes Mardones", Perfil.Rol.PIE,
     ("DOCENTE", "Profesora de Educación Diferencial", "Coordinación PIE, compartida con el microcentro", 22, True),
     17_330_461),
]

# Salas: niveles del curso combinado y docente a cargo (estudiantes por nivel)
SALAS = [
    ("Sala de párvulos (NT1-NT2)", "rural.parvularia", [("Pre-Kínder", 1, 3), ("Kínder", 2, 4)]),
    ("", "rural.profesora", [("1° Básico", 3, 3), ("2° Básico", 4, 4), ("3° Básico", 5, 3)]),
    ("", "rural.encargado", [("4° Básico", 6, 4), ("5° Básico", 7, 3), ("6° Básico", 8, 4)]),
]
# Asignaturas que dicta el profesor de asignatura en ambas salas de básica
DEL_PROFESOR = {"Inglés", "Educación Física y Salud", "Religión Católica", "Religión Evangélica"}

MAITENES = {"nombre": NOMBRE, "datos": DATOS, "docentes": DOCENTES, "salas": SALAS, "del_profesor": DEL_PROFESOR,
            "profesor_asignaturas": "rural.profesor", "encargado": "rural.encargado", "semilla": "escuela-rural",
            "rut_base": 23_480_000, "pme": True}

# Escuela unidocente: un(a) solo(a) docente, profesor(a) encargado(a), con todos los niveles de 1° a 6° básico en una
# sola sala. Es a la vez la dirección, la UTP y el profesor(a) jefe de cada nivel, y dicta todas las asignaturas.
NOMBRE_UNIDOCENTE = "Escuela Rural Unidocente Las Quilas"
UNIDOCENTE = {
    "nombre": NOMBRE_UNIDOCENTE,
    "datos": {
        "nombre": NOMBRE_UNIDOCENTE, "rbd": "18311", "comuna": "San Fabián", "region": "Ñuble",
        "direccion": "Camino a Las Quilas km 18, sector cordillera", "telefono": "+56 9 5555 0244",
        "director": "Rosa Navarrete Chandía", "jefe_utp": "Rosa Navarrete Chandía",
        "oferta": Establecimiento.Oferta.BASICA, "rural": True, "alta_concentracion": True,
        "pct_prioritarios": Decimal("92"), "color_principal": "#6B4E2E", "color_acento": "#D9A441",
        "lema": "Una sala, todos los niveles", "pie_documentos": "Escuela rural unidocente · Datos ficticios de demostración",
        "resolucion_reconocimiento": "Resolución Exenta N° 0000 (ficticia, demostración)",
        "mensaje_inicio": "Escuela unidocente de demostración: una profesora encargada atiende de 1° a 6° básico en una "
                          "sola sala combinada. Todos los datos son ficticios.",
    },
    "docentes": [
        ("unidocente.encargada", "Rosa", "Navarrete Chandía", Perfil.Rol.DIRECTOR,
         ("DIRECTIVO", "Profesora de Educación General Básica", "Profesora encargada de escuela unidocente", 44, True),
         12_715_604),
    ],
    "salas": [("Sala única (1° a 6° básico)", "unidocente.encargada",
               [("1° Básico", 3, 2), ("2° Básico", 4, 1), ("3° Básico", 5, 2), ("4° Básico", 6, 2),
                ("5° Básico", 7, 1), ("6° Básico", 8, 2)])],
    "del_profesor": set(), "profesor_asignaturas": None, "encargado": "unidocente.encargada",
    "semilla": "escuela-unidocente", "rut_base": 23_910_000, "pme": False,
}

NOMBRES_F = ["Antonia", "Catalina", "Josefa", "Florencia", "Isidora", "Emilia", "Trinidad", "Agustina", "Amanda",
             "Maite", "Javiera", "Rayén"]
NOMBRES_M = ["Benjamín", "Vicente", "Tomás", "Joaquín", "Lucas", "Martín", "Bastián", "Matías", "Agustín",
             "Cristóbal", "Facundo", "Diego"]
APELLIDOS = ["Sepúlveda", "Muñoz", "Parra", "Fuentealba", "Sandoval", "Contreras", "Riquelme", "San Martín",
             "Garrido", "Vergara", "Navarrete", "Chandía", "Torres", "Mellado", "Bustos", "Cartes"]
SECTORES = ["Sector El Roble", "Camino a Los Maitenes", "Sector La Montaña", "Fundo Santa Elena", "Villa Caracol",
            "Sector Los Puquios", "Camino Real", "Sector Las Lumas"]


def _usuario(est, username, nombre, apellido, rol):
    u, creado = User.objects.get_or_create(username=username, defaults={"first_name": nombre, "last_name": apellido,
                                                                        "email": f"{username}@ejemplo.cl"})
    if creado:
        u.set_password(CLAVE)
        u.save()
    Perfil.objects.get_or_create(usuario=u, defaults={"rol": rol, "establecimiento": est})
    return u


def crear_escuela_unidocente(anio=None):
    """Escuela rural unidocente de demostración (una docente, todos los niveles en una sala)."""
    return crear_escuela_rural(anio, UNIDOCENTE)


@transaction.atomic
def crear_escuela_rural(anio=None, config=None):
    """Crea la escuela rural multigrado de demostración. Devuelve el establecimiento (o None si ya existía)."""
    from .plan_oficial import DECRETO_PARVULARIA, aplicar_plan, asegurar_catalogo

    cfg = config or MAITENES
    if Establecimiento.objects.filter(nombre=cfg["nombre"]).exists():
        return None
    anio = anio or anio_actual()
    rnd = random.Random(cfg["semilla"])
    est = Establecimiento.objects.create(**cfg["datos"])
    with en_establecimiento(est):
        usuarios = {}
        for username, nombre, apellido, rol, ficha, rut in cfg["docentes"]:
            u = usuarios[username] = _usuario(est, username, nombre, apellido, rol)
            cargo, titulo, mencion, horas, ciclo = ficha
            Funcionario.objects.get_or_create(rut=f"{rut}-{calcular_dv(rut)}", defaults={
                "usuario": u, "nombres": nombre, "apellido_paterno": apellido.split()[0],
                "apellido_materno": " ".join(apellido.split()[1:]), "cargo": cargo, "titulo": titulo,
                "mencion": mencion, "tipo_contrato": "TITULAR", "horas_contrato": horas, "primer_ciclo": ciclo,
                "email": f"{username}@ejemplo.cl"})

        catalogo = asegurar_catalogo()
        rut_base = cfg["rut_base"]
        cursos_basica, combinados = [], []
        for nombre_sala, docente, niveles in cfg["salas"]:
            profe = usuarios[docente]
            comb = CursoCombinado.objects.create(nombre=nombre_sala, anio=anio, profesor=profe,
                                                 observaciones="Sala multigrado de la escuela rural (demostración).")
            combinados.append(comb)
            cursos = []
            for nombre_nivel, orden, n_est in niveles:
                parv = "Kínder" in nombre_nivel
                nivel, _ = Nivel.objects.get_or_create(nombre=nombre_nivel, defaults={
                    "orden": orden, "ensenanza": Nivel.Ensenanza.PARVULARIA if parv else Nivel.Ensenanza.BASICA,
                    "decreto_plan_estudios": DECRETO_PARVULARIA if parv else ""})
                curso = Curso.objects.create(nivel=nivel, letra="A", anio=anio, profesor_jefe=profe, combinado=comb)
                aplicar_plan(curso, None if parv else catalogo)
                for ac in curso.asignaturas_curso.select_related("asignatura"):
                    del_otro = cfg["profesor_asignaturas"] and ac.asignatura.nombre in cfg["del_profesor"] and not parv
                    ac.profesor = usuarios[cfg["profesor_asignaturas"]] if del_otro else profe
                    ac.save(update_fields=["profesor"])
                cursos.append(curso)
                grado = orden - 2  # 1..6 en básica; parvularia: -1 y 0
                for _ in range(n_est):
                    rut_base += rnd.randint(4_000, 30_000)
                    mujer = rnd.random() < 0.5
                    pie = rnd.random() < 0.18 and not parv
                    Estudiante.objects.create(
                        rut=f"{rut_base}-{calcular_dv(rut_base)}",
                        nombres=rnd.choice(NOMBRES_F if mujer else NOMBRES_M),
                        apellido_paterno=rnd.choice(APELLIDOS), apellido_materno=rnd.choice(APELLIDOS),
                        curso=curso, genero="F" if mujer else "M",
                        fecha_nacimiento=date(anio - grado - 6, rnd.randint(4, 12), rnd.randint(1, 28)),
                        direccion=f"{rnd.choice(SECTORES)} km {rnd.randint(1, 14)}", comuna="San Fabián",
                        telefono=f"+56 9 {rnd.randint(1000, 9999)} {rnd.randint(1000, 9999)}",
                        apoderado_nombre=f"{rnd.choice(NOMBRES_F + NOMBRES_M)} {rnd.choice(APELLIDOS)}",
                        apoderado_telefono=f"+56 9 {rnd.randint(1000, 9999)} {rnd.randint(1000, 9999)}",
                        contacto_emergencia="Vecino(a) del sector", telefono_emergencia=f"+56 9 {rnd.randint(1000, 9999)} {rnd.randint(1000, 9999)}",
                        religion=rnd.choices([Religion.CATOLICA, Religion.EVANGELICA, Religion.NO_OPTA], [55, 35, 10])[0],
                        sep=rnd.choices(["PRIORITARIO", "PREFERENTE", ""], [75, 13, 12])[0],
                        pie="TRANSITORIA" if pie else "", en_pie=pie,
                        pie_diagnostico=rnd.choice(["Dificultad específica del aprendizaje",
                                                    "Trastorno específico del lenguaje"]) if pie else "",
                        pie_fecha_ingreso=date(anio, 3, 15) if pie else None,
                        pie_apoyos="Apoyo en aula de la educadora diferencial (2 h semanales) y adecuación de "
                                   "instrumentos de evaluación." if pie else "",
                        porcentaje_asistencia=Decimal(str(round(rnd.uniform(84, 98), 1))))
            if not nombre_sala:  # nombre automático, p. ej. «Combinado 1°, 2° y 3° Básico»
                comb.nombre = comb.nombre_mostrado
                comb.save(update_fields=["nombre"])
            # Una sala, un horario: cada asignatura tiene en todos los niveles las horas del nivel que más tiene.
            por_asig = {}
            for ac in AsignaturaCurso.objects.filter(curso__in=cursos):
                por_asig.setdefault(ac.asignatura_id, []).append(ac)
            for acs in por_asig.values():
                horas = max((ac.horas_semanales or 0) for ac in acs)
                AsignaturaCurso.objects.filter(pk__in=[ac.pk for ac in acs]).update(horas_semanales=horas)
            if not any("Kínder" in n for n, _, _ in niveles):
                cursos_basica += cursos

        _notas(cursos_basica, anio, rnd)
        _anotaciones(cursos_basica, anio, rnd)
        _libro_multigrado(combinados, anio, rnd)
        _anio_lectivo(est, usuarios[cfg["encargado"]])
        if cfg["pme"]:
            _pme(anio)
    from .importacion import reordenar_niveles
    reordenar_niveles()
    return est


def _notas(cursos, anio, rnd):
    notas = []
    for curso in cursos:
        ests = list(curso.estudiantes.filter(activo=True))
        for ac in curso.asignaturas_curso.select_related("asignatura"):
            cursan = [e for e in ests if e.cursa(ac.asignatura)]
            for sem in (1, 2):
                for k in (1, 2):
                    ev = Evaluacion.objects.create(asignatura_curso=ac, nombre=f"Evaluación {k}", semestre=sem,
                                                   fecha=date(anio, 3 + k + (sem - 1) * 5, 14))
                    notas += [Calificacion(evaluacion=ev, estudiante=e, nota=Decimal(str(round(
                        min(7, max(2.8, rnd.gauss(5.6, 0.75))), 1)))) for e in cursan]
    Calificacion.objects.bulk_create(notas)


def _anotaciones(cursos, anio, rnd):
    textos = [(Anotacion.Tipo.POSITIVA, "", "Ayuda a sus compañeros de niveles menores en la lectura compartida."),
              (Anotacion.Tipo.POSITIVA, "", "Excelente participación en la feria de ciencias del microcentro."),
              (Anotacion.Tipo.NEGATIVA, "LEVE", "No trae materiales de trabajo en tres oportunidades."),
              (Anotacion.Tipo.OBSERVACION, "", "Llega atrasado(a) por demora del transporte escolar rural.")]
    for curso, (tipo, gravedad, texto) in zip(cursos, textos):
        est = rnd.choice(list(curso.estudiantes.all()))
        Anotacion.objects.create(estudiante=est, tipo=tipo, gravedad=gravedad, descripcion=texto,
                                 fecha=date(anio, rnd.randint(4, 10), rnd.randint(1, 28)), autor=curso.profesor_jefe)


def _actividad(asignatura, cursos):
    niveles = [c.nivel.nombre for c in cursos]
    por_nivel = "\n".join(f"  · {n}: {t}" for n, t in zip(niveles, [
        "trabajo guiado con material concreto junto al docente",
        "guía de práctica en parejas (tutoría entre pares)",
        "desafío de aplicación y registro autónomo"]))
    return (f"Inicio común: pregunta o situación del entorno rural que conecta con {asignatura.lower()} para toda la sala.\n"
            f"Desarrollo diferenciado por nivel (rotación del docente entre grupos):\n{por_nivel}\n"
            "Cierre común: puesta en común; los mayores explican su estrategia a los menores.")


def _libro_multigrado(combinados, anio, rnd):
    """Clases multigrado de las últimas tres semanas (y la próxima, planificada) en cada sala."""
    from .curriculo import oas_para
    from .libro import recalcular_asistencia, semestre_de

    hoy = timezone.localdate()
    if hoy.year != anio:
        return
    dias = [hoy + timedelta(days=i) for i in range(-21, 6) if (hoy + timedelta(days=i)).weekday() < 5]
    horas = [time(8, 30), time(10, 15), time(11, 45), time(14, 0)]
    for comb in combinados:
        cursos = list(comb.cursos.select_related("nivel").order_by("nivel__orden"))
        por_asig = {}
        for ac in AsignaturaCurso.objects.filter(curso__in=cursos).select_related("asignatura", "curso__nivel", "profesor"):
            if ac.asignatura.religion:  # Religión: cada credo por separado, fuera de la clase común
                continue
            por_asig.setdefault(ac.asignatura, []).append(ac)
        asignaturas = sorted(por_asig, key=lambda a: (-(por_asig[a][0].horas_semanales or 0), a.orden))
        ests = {c.pk: list(c.estudiantes.filter(activo=True)) for c in cursos}
        for i_dia, d in enumerate(dias):
            del_dia = [asignaturas[(i_dia * 2 + k) % len(asignaturas)] for k in range(3)]
            ausentes = {e.id for lista in ests.values() for e in lista if rnd.random() < 0.05}
            for slot, asig in enumerate(dict.fromkeys(del_dia)):
                acs = sorted(por_asig[asig], key=lambda a: a.curso.nivel.orden)
                grupo = uuid.uuid4()
                actividad = _actividad(asig.nombre, [ac.curso for ac in acs])
                for ac in acs:
                    oficiales = list(oas_para(ac).order_by("numero"))
                    n = Clase.objects.filter(asignatura_curso=ac).count()
                    oa = oficiales[(n // 2) % len(oficiales)] if oficiales else None
                    clase = Clase.objects.create(
                        asignatura_curso=ac, fecha=d, hora_inicio=horas[slot], bloques=2, grupo_multigrado=grupo,
                        unidad=f"Unidad {3 if semestre_de(d) == 2 else 1}",
                        objetivo=f"OA {oa.numero}: {oa.texto}" if oa else
                        f"Desarrollar los objetivos de {asig.nombre} de {ac.curso.nivel} (clase multigrado).",
                        actividades=actividad, recursos="Texto escolar del nivel, guías diferenciadas, material concreto",
                        creada_por=ac.profesor)
                    if oa:
                        clase.oas.add(oa)
                    if d > hoy:
                        continue
                    AsistenciaClase.objects.bulk_create([
                        AsistenciaClase(clase=clase, estudiante=e, estado="A" if e.id in ausentes else "P")
                        for e in ests[ac.curso_id] if e.cursa(ac.asignatura)])
                    clase.asistencia_registrada = True
                    if d < hoy - timedelta(days=2):
                        clase.firmada_por = ac.profesor
                        clase.firmada_en = timezone.make_aware(datetime.combine(d, horas[slot])) + timedelta(hours=1, minutes=30)
                    clase.save()
        for c in cursos:
            recalcular_asistencia(c)


def _anio_lectivo(est, encargado):
    """Año lectivo 2027 (calendario de Ñuble) con las reuniones mensuales de microcentro rural."""
    from .actividades_lectivas import crear_desde_calendario
    from .models import ActividadLectiva, AnioLectivo

    if AnioLectivo.objects.filter(anio=2027).exists():
        return
    anio = crear_desde_calendario("nuble-2027", jec=True, usuario=encargado)
    for mes in range(4, 12):
        d = date(2027, mes, 1)
        while d.weekday() != 2:  # primer miércoles del mes
            d += timedelta(days=1)
        ActividadLectiva.objects.create(
            anio_lectivo=anio, tipo=ActividadLectiva.Tipo.MICROCENTRO, titulo="Reunión de microcentro rural",
            fecha=d, registrado_por=encargado,
            descripcion="Planificación conjunta y análisis de prácticas multigrado con las escuelas del microcentro "
                        "de la comuna (se realiza en la tarde, fuera del horario de clases).")


def _pme(anio):
    from .models import AccionPME, PlanMejoramiento

    if PlanMejoramiento.objects.exists():
        return
    plan = PlanMejoramiento.objects.create(
        anio=anio, presupuesto_sep=9_800_000, saldo_anterior=1_200_000,
        objetivo_general="Mejorar la lectura y el razonamiento matemático con estrategias multigrado y la "
                         "participación de las familias del sector.")
    for dim, nombre, resp, m1, m2, monto, estado, avance in [
        ("PEDAGOGICA", "Material concreto y biblioteca de aula para las salas multigrado", "Profesor(a) encargado(a)", 3, 6, 2_400_000, "EJECUTADA", 100),
        ("PEDAGOGICA", "Apoyo PIE en aula para estudiantes con NEE transitorias", "Coordinación PIE", 3, 11, 3_100_000, "PROCESO", 65),
        ("LIDERAZGO", "Planificación colaborativa en el microcentro rural", "Profesor(a) encargado(a)", 4, 11, 600_000, "PROCESO", 55),
        ("CONVIVENCIA", "Encuentros escuela-familia y huerto escolar", "Profesor(a) encargado(a)", 4, 10, 1_500_000, "PROCESO", 40),
        ("RECURSOS", "Conectividad y notebooks para la escuela", "Profesor(a) encargado(a)", 5, 8, 2_200_000, "NO", 0),
    ]:
        AccionPME.objects.create(plan=plan, dimension=dim, nombre=nombre, responsable=resp,
                                 inicio=date(anio, m1, 1), termino=date(anio, m2, 28), monto_sep=monto,
                                 estado=estado, avance=avance,
                                 medios_verificacion="Actas, listas de asistencia y registro fotográfico.")
