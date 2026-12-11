"""Calendario del establecimiento: eventos de la comunidad (consejos, reuniones de apoderados, plazos, actividades),
recordatorios personales y, de forma automática, las evaluaciones del docente, los plazos del PME y los feriados
nacionales de fecha fija."""
import calendar
import datetime
from collections import defaultdict

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import BootstrapMixin
from .models import AccionPME, EventoCalendario, Evaluacion, Perfil
from .permisos import es_gestion, es_solo_lectura, exigir, rol_de

MESES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
# Feriados nacionales de fecha fija (los movibles se agregan como evento «Feriado o interferiado»).
FERIADOS_FIJOS = {(1, 1): "Año Nuevo", (5, 1): "Día del Trabajo", (5, 21): "Día de las Glorias Navales",
                  (7, 16): "Virgen del Carmen", (8, 15): "Asunción de la Virgen", (9, 18): "Independencia Nacional",
                  (9, 19): "Glorias del Ejército", (11, 1): "Todos los Santos", (12, 8): "Inmaculada Concepción",
                  (12, 25): "Navidad"}
# Jerarquía para avisos y convocatorias: cada cargo publica para su nivel y los inferiores, nunca hacia arriba.
# (nivel, nombre del nivel, [(cargo, nombre como destinatario)])
JERARQUIA = [
    (5, "Sostenedor", [(Perfil.Rol.SOSTENEDOR, "Sostenedor")]),
    (4, "Dirección", [(Perfil.Rol.DIRECTOR, "Dirección")]),
    (3, "Equipo directivo", [(Perfil.Rol.UTP, "UTP"), (Perfil.Rol.INSPECTOR, "Inspectoría general")]),
    (2, "Coordinaciones", [(Perfil.Rol.CONVIVENCIA, "Convivencia"), (Perfil.Rol.ORIENTADOR, "Orientación"),
                           (Perfil.Rol.PIE, "PIE"), (Perfil.Rol.SEP, "SEP"),
                           (Perfil.Rol.CICLO, "Coordinación de ciclo")]),
    (1, "Funcionarios", [(Perfil.Rol.PROFESOR, "Profesores"), (Perfil.Rol.EDUCADORA, "Educadoras de párvulos"),
                         (Perfil.Rol.DUPLA, "Equipo psicosocial"), (Perfil.Rol.SECRETARIA, "Secretaría"),
                         (Perfil.Rol.INVENTARIO, "Inventario")]),
]
ROLES_DESTINO = [par for _, _, cargos in JERARQUIA for par in cargos]
NIVEL_CARGO = {cargo: nivel for nivel, _, cargos in JERARQUIA for cargo, _ in cargos}
NIVEL_CARGO.update({Perfil.Rol.SUPERADMIN: 6, Perfil.Rol.ADMIN_SOSTENEDOR: 1, Perfil.Rol.ADMIN: 1})
NOMBRE_DESTINO = dict(ROLES_DESTINO)


def nivel_jerarquico(user):
    if user.is_superuser:
        return 6
    return NIVEL_CARGO.get(rol_de(user), 1)


def roles_convocables(user):
    """Cargos a los que el usuario puede dirigir avisos o convocar: su nivel y los inferiores."""
    tope = nivel_jerarquico(user)
    return [(c, n) for c, n in ROLES_DESTINO if NIVEL_CARGO[c] <= tope]


COLORES = {"REUNION": "primary", "CONSEJO": "primary", "APODERADOS": "info", "PLAZO": "danger", "EVALUACION": "warning",
           "ACTIVIDAD": "success", "FERIADO": "secondary", "RECORDATORIO": "dark"}


def ve_calendario_completo(user):
    """Cargos con la tarea «calendario institucional» (por defecto Dirección, UTP e Inspectoría): publican avisos
    para funcionarios y para todo el establecimiento, y ven el calendario completo de niveles, cursos y aulas."""
    from .tareas import puede
    return puede(user, "calendario_institucional")


def publica_eventos(user):
    """Publica avisos y convocatorias: los cargos con calendario institucional y el sostenedor (que, aunque solo
    consulta el resto de la plataforma, puede convocar a la dirección y al personal de sus establecimientos)."""
    return ve_calendario_completo(user) or rol_de(user) == Perfil.Rol.SOSTENEDOR


def puede_eliminar(evento, user):
    """Quien lo creó, o un cargo con calendario completo de igual o mayor nivel que quien lo creó."""
    if evento.creado_por_id == user.id:
        return True
    if not ve_calendario_completo(user) or evento.privado:
        return False
    autor = evento.creado_por
    return autor is None or nivel_jerarquico(autor) <= nivel_jerarquico(user)


def cursos_del_usuario(user):
    """Cursos donde el usuario hace clases o es profesor(a) jefe (año actual)."""
    from .models import Curso, anio_actual
    from django.db.models import Q
    return Curso.objects.filter(Q(asignaturas_curso__profesor=user) | Q(profesor_jefe=user),
                                anio=anio_actual()).distinct().select_related("nivel")


def visible(evento, user, rol, completo, cursos, niveles, aulas):
    if evento.privado:
        return evento.creado_por_id == user.id
    if evento.creado_por_id == user.id:
        return True
    if rol == Perfil.Rol.SOSTENEDOR:  # al sostenedor solo le llega lo que lo convoca expresamente
        return rol in (evento.roles or [])
    if completo:
        return True
    if evento.alcance == "NIVEL":
        return evento.nivel_id in niveles
    if evento.alcance == "CURSO":
        return evento.curso_id in cursos
    if evento.alcance == "AULA":
        return evento.asignatura_curso_id in aulas or evento.curso_id in cursos
    return not evento.roles or rol in evento.roles


ALCANCES = [("ESTABLECIMIENTO", "Todo el establecimiento"), ("NIVEL", "Un nivel"), ("CURSO", "Un curso"),
            ("AULA", "Una asignatura de un curso")]
DESTINATARIOS = [("FUNCIONARIOS", "Funcionarios (reunión, consejo o aviso al personal)"),
                 ("ESTUDIANTES", "Estudiantes y cursos (actividad, salida, evaluación)"),
                 ("PERSONAL", "Solo para mí (recordatorio)")]


class EventoForm(BootstrapMixin, forms.ModelForm):
    """Primero se elige el destinatario: funcionarios (por cargo, según la jerarquía), estudiantes (todo el
    establecimiento, un nivel, un curso o una asignatura) o un recordatorio personal."""
    destinatario = forms.ChoiceField(label="¿A quién va dirigido?", choices=DESTINATARIOS, required=False)
    alcance = forms.ChoiceField(label="¿Qué estudiantes?", choices=ALCANCES, required=False)
    roles = forms.MultipleChoiceField(label="¿Qué funcionarios?", choices=ROLES_DESTINO, required=False,
                                      widget=forms.CheckboxSelectMultiple,
                                      help_text="Sin marcar = todos los cargos que usted puede convocar.")
    field_order = ["titulo", "tipo", "fecha", "hora", "destinatario", "roles", "alcance", "nivel", "curso",
                   "asignatura_curso", "descripcion"]

    class Meta:
        model = EventoCalendario
        fields = ["titulo", "tipo", "fecha", "hora", "nivel", "curso", "asignatura_curso", "descripcion"]
        widgets = {"fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "hora": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
                   "descripcion": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, publica=True, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from .models import AsignaturaCurso, Curso, Nivel, anio_actual
        self.publica = publica
        if publica:
            cursos = Curso.objects.filter(anio=anio_actual()).select_related("nivel")
            aulas = AsignaturaCurso.objects.filter(curso__anio=anio_actual())
            self.permitidos = roles_convocables(user)
            self.fields["roles"].choices = self.permitidos
            self.fields["destinatario"].initial = "FUNCIONARIOS"
        else:
            cursos = cursos_del_usuario(user)
            aulas = AsignaturaCurso.objects.filter(profesor=user, curso__anio=anio_actual())
            self.permitidos = []
            self.fields["destinatario"].choices = [DESTINATARIOS[2], DESTINATARIOS[1]]
            self.fields["destinatario"].initial = "PERSONAL"
            self.fields["alcance"].choices = ALCANCES[1:]
            del self.fields["roles"]
        self.fields["curso"].queryset = cursos
        self.fields["nivel"].queryset = Nivel.objects.filter(cursos__in=cursos).distinct()
        self.fields["asignatura_curso"].queryset = aulas.select_related("asignatura", "curso__nivel")
        self.fields["asignatura_curso"].label_from_instance = lambda ac: f"{ac.asignatura} · {ac.curso.nombre_corto}"
        for campo in ("nivel", "curso", "asignatura_curso"):
            self.fields[campo].required = False

    def _destinatario(self, datos):
        """El elegido, o deducido de los demás campos (formularios antiguos o enviados sin él)."""
        if datos.get("destinatario"):
            return datos["destinatario"]
        if datos.get("roles"):
            return "FUNCIONARIOS"
        if self.publica:
            return "ESTUDIANTES"
        return "ESTUDIANTES" if self.data.get("alcance") not in (None, "", "PERSONAL") else "PERSONAL"

    def clean(self):
        datos = super().clean()
        destinatario = self._destinatario(datos)
        datos["destinatario"] = destinatario
        if destinatario == "FUNCIONARIOS":
            if not self.publica:
                raise forms.ValidationError("Su cargo no publica avisos para funcionarios; elija un curso o un "
                                            "recordatorio personal.")
            permitidos = [c for c, _ in self.permitidos]
            elegidos = datos.get("roles") or permitidos
            fuera = [c for c in elegidos if c not in permitidos]
            if fuera:  # también lo valida la lista de opciones; se deja explícito por la regla jerárquica
                self.add_error("roles", "Solo puede convocar a cargos de su nivel o inferiores.")
            datos["roles"] = elegidos
            datos["alcance"] = "ESTABLECIMIENTO"
        elif destinatario == "ESTUDIANTES":
            alcance = datos.get("alcance") or ("ESTABLECIMIENTO" if self.publica else "")
            if alcance == "ESTABLECIMIENTO" and not self.publica:
                self.add_error("alcance", "Los eventos de todo el establecimiento los publican los cargos directivos.")
            if not alcance:
                self.add_error("alcance", "Elija qué estudiantes.")
            datos["alcance"] = alcance
            datos["roles"] = []
            requerido = {"NIVEL": "nivel", "CURSO": "curso", "AULA": "asignatura_curso"}.get(alcance)
            if requerido and not datos.get(requerido):
                self.add_error(requerido, "Elija a quién va dirigido el evento.")
            if alcance == "AULA" and datos.get("asignatura_curso"):
                datos["curso"] = datos["asignatura_curso"].curso
        else:
            datos["alcance"] = "ESTABLECIMIENTO"
            datos["roles"] = []
        return datos

    def save(self, commit=True):
        evento = super().save(commit=False)
        evento.alcance = self.cleaned_data["alcance"]
        evento.roles = self.cleaned_data["roles"]
        evento.privado = self.cleaned_data["destinatario"] == "PERSONAL"
        if evento.privado:
            evento.tipo = EventoCalendario.Tipo.RECORDATORIO
        if evento.alcance != "NIVEL":
            evento.nivel = None
        if evento.alcance not in ("CURSO", "AULA"):
            evento.curso = None
        if evento.alcance != "AULA":
            evento.asignatura_curso = None
        if evento.tipo == EventoCalendario.Tipo.RECORDATORIO:
            evento.privado = True
        if commit:
            evento.save()
        return evento


def eventos_visibles(user, desde, hasta):
    from .models import AsignaturaCurso
    rol = rol_de(user)
    completo = ve_calendario_completo(user)
    cursos = set() if completo else {c.pk: c for c in cursos_del_usuario(user)}
    niveles = {c.nivel_id for c in cursos.values()} if cursos else set()
    aulas = set() if completo else set(AsignaturaCurso.objects.filter(profesor=user).values_list("pk", flat=True))
    return [e for e in EventoCalendario.objects.filter(fecha__range=(desde, hasta)).select_related("nivel", "curso")
            if visible(e, user, rol, completo, cursos, niveles, aulas)]


def items_del_periodo(user, desde, hasta):
    """Todo lo que el usuario ve en el calendario entre dos fechas, agrupado por día."""
    from .tareas import puede

    dias = defaultdict(list)
    for e in eventos_visibles(user, desde, hasta):
        destino = (f" · {e.nivel}" if e.alcance == "NIVEL" and e.nivel else
                   f" · {e.curso.nombre_corto}" if e.alcance in ("CURSO", "AULA") and e.curso else "")
        para = ", ".join(NOMBRE_DESTINO.get(r, r) for r in e.roles or [])
        dias[e.fecha].append({"titulo": e.titulo + destino, "hora": e.hora, "tipo": e.get_tipo_display(),
                              "color": COLORES.get(e.tipo, "primary"), "evento": e,
                              "para": para, "eliminable": puede_eliminar(e, user),
                              "detalle": e.descripcion})
    for ev in (Evaluacion.objects.filter(asignatura_curso__profesor=user, fecha__range=(desde, hasta))
               .select_related("asignatura_curso__asignatura", "asignatura_curso__curso__nivel")):
        ac = ev.asignatura_curso
        dias[ev.fecha].append({"titulo": f"{ev.nombre} · {ac.curso.nombre_corto} {ac.asignatura.nombre}", "tipo": "Evaluación",
                               "color": "warning", "hora": None})
    if puede(user, "pme_sep"):
        for a in AccionPME.objects.filter(termino__range=(desde, hasta)).exclude(estado=AccionPME.Estado.EJECUTADA):
            dias[a.termino].append({"titulo": f"Término acción PME: {a.nombre}", "tipo": "Plazo PME", "color": "danger",
                                    "hora": None})
    d = desde
    while d <= hasta:
        if (d.month, d.day) in FERIADOS_FIJOS:
            dias[d].insert(0, {"titulo": FERIADOS_FIJOS[(d.month, d.day)], "tipo": "Feriado nacional",
                               "color": "secondary", "hora": None})
        d += datetime.timedelta(days=1)
    for lista in dias.values():
        lista.sort(key=lambda x: (x["hora"] is not None, x["hora"] or datetime.time(0)))
    return dias


@login_required
def calendario_vista(request):
    hoy = timezone.localdate()
    try:
        anio, mes = (int(x) for x in request.GET.get("mes", "").split("-"))
        datetime.date(anio, mes, 1)
    except ValueError:
        anio, mes = hoy.year, hoy.month
    publica = publica_eventos(request.user)
    puede_crear = publica or not es_solo_lectura(request.user)
    if request.method == "POST":
        exigir(puede_crear)
        form = EventoForm(request.POST, publica=publica, user=request.user)
        if form.is_valid():
            evento = form.save(commit=False)
            evento.creado_por = request.user
            evento.save()
            messages.success(request, f"«{evento.titulo}» quedó en el calendario el {evento.fecha:%d/%m/%Y}.")
            return redirect(f"{request.path}?mes={evento.fecha:%Y-%m}")
    else:
        form = EventoForm(publica=publica, user=request.user, initial={"fecha": request.GET.get("fecha") or hoy})
    semanas = calendar.Calendar(firstweekday=0).monthdatescalendar(anio, mes)
    items = items_del_periodo(request.user, semanas[0][0], semanas[-1][-1])
    grilla = [[{"fecha": d, "otro_mes": d.month != mes, "hoy": d == hoy, "items": items.get(d, [])} for d in semana]
              for semana in semanas]
    proximos = sorted(((d, x) for d, lista in items_del_periodo(request.user, hoy, hoy + datetime.timedelta(days=30)).items()
                       for x in lista), key=lambda p: (p[0], p[1]["hora"] or datetime.time(0)))
    anterior = datetime.date(anio, mes, 1) - datetime.timedelta(days=1)
    siguiente = datetime.date(anio, mes, 28) + datetime.timedelta(days=7)
    return render(request, "academico/calendario.html", {
        "grilla": grilla, "mes_txt": f"{MESES[mes]} {anio}", "form": form, "publica": publica,
        "puede_crear": puede_crear, "jerarquia": JERARQUIA, "mi_nivel": nivel_jerarquico(request.user),
        "anterior": f"{anterior:%Y-%m}", "siguiente": f"{siguiente:%Y-%m}",
        "actual": f"{hoy:%Y-%m}", "proximos": proximos[:12],
        "dias_semana": ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"],
    })


@login_required
@require_POST
def evento_eliminar(request, pk):
    evento = get_object_or_404(EventoCalendario, pk=pk)
    exigir(puede_eliminar(evento, request.user))
    mes = f"{evento.fecha:%Y-%m}"
    evento.delete()
    messages.success(request, "Evento eliminado del calendario.")
    return redirect(f"/calendario/?mes={mes}")
