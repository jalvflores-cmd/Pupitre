"""Acompañamiento al aula: el equipo directivo observa clases con la pauta (inicio, desarrollo y cierre),
retroalimenta al docente y sigue su historial. El docente ve sus propias observaciones y retroalimentaciones.

- Observan quienes tienen la tarea «acompanamiento_aula» (por defecto Director/a, UTP y Coordinación de ciclo).
- Director/a y UTP ven todas las observaciones; los demás observadores, las que hicieron.
- Una observación en borrador solo la ve quien observa. Al compartirla, el docente la ve en «Mis observaciones».

Propiedad de Javier Álvarez Flores.
"""
from collections import OrderedDict

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.html import escape

from . import acompanamiento_pautas as P
from .forms import BootstrapMixin
from .models import (AsignaturaCurso, Establecimiento, ObservacionClase, Perfil, RetroalimentacionClase,
                     anio_actual)
from .permisos import es_solo_lectura, exigir, rol_de
from .tareas import puede

User = get_user_model()
E = ObservacionClase.Estado


# --------------------------------------------------------------------------- permisos

def puede_observar(user):
    return puede(user, "acompanamiento_aula") and not es_solo_lectura(user)


def ve_todas(user):
    return user.is_superuser or rol_de(user) in (Perfil.Rol.SUPERADMIN, Perfil.Rol.DIRECTOR, Perfil.Rol.UTP)


def _visibles(user):
    qs = ObservacionClase.objects.select_related("docente", "observador", "asignatura_curso__curso__nivel",
                                                 "asignatura_curso__asignatura", "retroalimentacion")
    if ve_todas(user):
        return qs.filter(Q(estado__in=[E.COMPARTIDA, E.RETROALIMENTADA]) | Q(observador=user))
    return qs.filter(observador=user)


def _ve(user, obs):
    return obs.observador_id == user.id or (ve_todas(user) and obs.estado != E.BORRADOR)


def _edita(user, obs):
    return puede_observar(user) and (obs.observador_id == user.id or (ve_todas(user) and obs.estado != E.BORRADOR))


def docentes():
    """Quienes hacen clases en el establecimiento (carga académica del año o cargo docente)."""
    est = Establecimiento.actual()
    q = Q(asignaturas_curso__curso__anio=anio_actual())
    if est and est.pk:
        q = Q(asignaturas_curso__curso__establecimiento=est, asignaturas_curso__curso__anio=anio_actual())
        q |= Q(perfil__establecimiento=est, perfil__rol__in=[Perfil.Rol.PROFESOR, Perfil.Rol.EDUCADORA])
    else:
        q |= Q(perfil__rol__in=[Perfil.Rol.PROFESOR, Perfil.Rol.EDUCADORA])
    return User.objects.filter(q, is_active=True).distinct().order_by("last_name", "first_name", "username")


def _nombre(u):
    return (u.get_full_name() or u.username) if u else "—"


# --------------------------------------------------------------------------- formularios

class _DocenteChoice(forms.ModelChoiceField):
    def label_from_instance(self, u):
        return _nombre(u)


class _ClaseChoice(forms.ModelChoiceField):
    def label_from_instance(self, ac):
        return f"{ac.curso.nombre_corto} · {ac.asignatura.nombre}"


class ObservacionForm(BootstrapMixin, forms.ModelForm):
    docente = _DocenteChoice(queryset=User.objects.none(), label="Docente observado(a)")
    asignatura_curso = _ClaseChoice(queryset=AsignaturaCurso.objects.none(), required=False,
                                    label="Curso y asignatura")

    class Meta:
        model = ObservacionClase
        fields = ["docente", "asignatura_curso", "tipo", "fecha", "hora_inicio", "hora_termino",
                  "estudiantes_presentes", "foco", "objetivo_clase", "notas_inicio", "notas_desarrollo",
                  "notas_cierre", "fortalezas", "aspectos_mejora"]
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "hora_inicio": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "hora_termino": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "objetivo_clase": forms.Textarea(attrs={"rows": 2}),
            **{c: forms.Textarea(attrs={"rows": 3}) for c in
               ("notas_inicio", "notas_desarrollo", "notas_cierre", "fortalezas", "aspectos_mejora")},
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["docente"].queryset = docentes()
        self.fields["asignatura_curso"].queryset = (
            AsignaturaCurso.objects.filter(curso__anio=anio_actual(), profesor__isnull=False)
            .select_related("curso__nivel", "asignatura").order_by("curso__nivel__orden", "curso__letra",
                                                                   "asignatura__orden"))
        self.profesor_de = {ac.pk: ac.profesor_id for ac in self.fields["asignatura_curso"].queryset}

    def clean_docente(self):
        d = self.cleaned_data["docente"]
        if self.user and d == self.user:
            raise forms.ValidationError("No puede observar su propia clase. Pida a otro integrante del equipo.")
        return d

    def clean(self):
        datos = super().clean()
        hi, ht = datos.get("hora_inicio"), datos.get("hora_termino")
        if hi and ht and ht <= hi:
            self.add_error("hora_termino", "Debe ser posterior a la hora de inicio.")
        return datos


class RetroForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = RetroalimentacionClase
        fields = ["fecha", "modalidad", "reconocimiento", "preguntas_reflexion", "reflexion_docente",
                  "indicador_foco", "foco_mejora", "acciones", "apoyos", "fecha_seguimiento", "seguimiento_hecho"]
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "fecha_seguimiento": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            **{c: forms.Textarea(attrs={"rows": 3}) for c in
               ("reconocimiento", "preguntas_reflexion", "reflexion_docente", "foco_mejora", "acciones", "apoyos")},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        opciones = [("", "— Ninguno en particular —")]
        for momento, (titulo, _, lista) in P.MOMENTOS.items():
            opciones.append((titulo, [(c, f"{c}. {t}") for c, t, *_ in lista]))
        self.fields["indicador_foco"] = forms.ChoiceField(
            choices=opciones, required=False, label="Indicador de la pauta que se prioriza",
            widget=forms.Select(attrs={"class": "form-select"}))
        for campo, titulo, ayuda in P.PASOS_RETRO:
            self.fields[campo].label = f"{titulo} · {self.fields[campo].label}"
            self.fields[campo].help_text = ayuda

    def clean(self):
        datos = super().clean()
        if datos.get("fecha_seguimiento") and datos.get("fecha") and datos["fecha_seguimiento"] < datos["fecha"]:
            self.add_error("fecha_seguimiento", "Debe ser posterior a la retroalimentación.")
        return datos


def _leer_pauta(post):
    valoraciones, evidencias = {}, {}
    for cod in P.INDICADORES:
        v = post.get(f"v_{cod}", "")
        if v.isdigit() and int(v) in P.NIVELES:
            valoraciones[cod] = int(v)
        texto = (post.get(f"e_{cod}") or "").strip()[:500]
        if texto:
            evidencias[cod] = texto
    return valoraciones, evidencias


def _pauta(obs):
    """Momentos con sus indicadores y lo marcado en la observación (para pantallas y PDF)."""
    val = (obs.valoraciones if obs else None) or {}
    evi = (obs.evidencias if obs else None) or {}
    resumen = P.resumen(val)
    salida = []
    for momento, (titulo, descripcion, lista) in P.MOMENTOS.items():
        filas = [{"codigo": c, "texto": t, "estandar": P.ESTANDARES[e], "e": e, "m2": P.M2.get(m2) if m2 else "",
                  "valor": val.get(c), "nivel": P.nivel_nombre(val[c]) if c in val else "",
                  "evidencia": evi.get(c, "")} for c, t, e, m2 in lista]
        salida.append({"clave": momento, "titulo": titulo, "descripcion": descripcion, "filas": filas,
                       "promedio": resumen[momento], "nivel": P.nivel_de_promedio(resumen[momento]),
                       "notas": getattr(obs, f"notas_{momento}", "") if obs else ""})
    return salida, resumen


def _revision_objetivo(obs):
    if not obs or not (obs.objetivo_clase or "").strip():
        return None
    from .objetivo_clase import revisar
    return revisar(obs.objetivo_clase)


# --------------------------------------------------------------------------- panel

def _anios():
    anios = {f.year for f in ObservacionClase.objects.values_list("fecha", flat=True)}
    anios.add(timezone.localdate().year)
    return sorted(anios, reverse=True)


@login_required
def panel(request):
    exigir(puede(request.user, "acompanamiento_aula"))
    hoy = timezone.localdate()
    anio = request.GET.get("anio") or str(hoy.year)
    anio = int(anio) if anio.isdigit() else hoy.year
    qs = _visibles(request.user).filter(fecha__year=anio)
    obs = list(qs)
    por_docente = OrderedDict()
    for o in sorted(obs, key=lambda x: x.fecha):
        por_docente.setdefault(o.docente_id, []).append(o)

    filas = []
    for d in docentes():
        lista = por_docente.get(d.pk, [])
        ultima = lista[-1] if lista else None
        filas.append({"docente": d, "n": len(lista), "ultima": ultima,
                      "nivel": P.nivel_de_promedio(ultima.resumen["total"]) if ultima else "",
                      "pendiente": any(o.estado == E.COMPARTIDA for o in lista)})
    filas.sort(key=lambda f: (f["n"] > 0, f["ultima"].fecha if f["ultima"] else hoy))

    # Indicadores más débiles del año (promedio del establecimiento en lo que ve el usuario)
    acumulado = {}
    for o in obs:
        if o.estado == E.BORRADOR:
            continue
        for c, v in (o.valoraciones or {}).items():
            if v and c in P.INDICADORES:
                acumulado.setdefault(c, []).append(v)
    debiles = sorted(({"codigo": c, "texto": P.INDICADORES[c]["texto"], "promedio": P.promedio(v), "n": len(v),
                       "pct": int(P.promedio(v) / 4 * 100)} for c, v in acumulado.items()),
                     key=lambda x: x["promedio"])[:6]

    seguimientos = [o for o in obs if hasattr(o, "retroalimentacion") and o.retroalimentacion.fecha_seguimiento
                    and not o.retroalimentacion.seguimiento_hecho]
    total_docentes = len(filas)
    return render(request, "academico/acompanamiento.html", {
        "anio": anio, "anios": _anios(), "obs": obs[:200], "filas": filas, "debiles": debiles,
        "n_obs": len([o for o in obs if o.estado != E.BORRADOR]),
        "n_borradores": len([o for o in obs if o.estado == E.BORRADOR]),
        "n_por_retro": len([o for o in obs if o.estado == E.COMPARTIDA]),
        "n_observados": len([f for f in filas if f["n"]]), "total_docentes": total_docentes,
        "seguimientos": sorted(seguimientos, key=lambda o: o.retroalimentacion.fecha_seguimiento),
        "hoy": hoy, "editable": puede_observar(request.user), "ve_todas": ve_todas(request.user),
    })


# --------------------------------------------------------------------------- observación

@login_required
def observacion(request, pk=None):
    exigir(puede(request.user, "acompanamiento_aula"))
    obs = get_object_or_404(ObservacionClase.objects.select_related("docente", "observador"), pk=pk) if pk else None
    if obs:
        exigir(_ve(request.user, obs))
        editable = _edita(request.user, obs)
    else:
        exigir(puede_observar(request.user))
        editable = True
    inicial = None
    if not obs:
        inicial = {"fecha": timezone.localdate(), "tipo": ObservacionClase.Tipo.PROGRAMADA}
        if (request.GET.get("docente") or "").isdigit():
            inicial["docente"] = int(request.GET["docente"])
    form = ObservacionForm(request.POST or None, instance=obs, initial=inicial, user=obs.observador if obs else
                           request.user)
    if request.method == "POST":
        exigir(editable)
        valoraciones, evidencias = _leer_pauta(request.POST)
        if form.is_valid():
            nueva = form.save(commit=False)
            nueva.valoraciones, nueva.evidencias = valoraciones, evidencias
            if not obs:
                nueva.observador = request.user
            compartir = "compartir" in request.POST and nueva.estado == E.BORRADOR
            if compartir:
                if not valoraciones or not any(valoraciones.values()):
                    messages.error(request, "Marque al menos un indicador antes de compartir la observación.")
                    compartir = False
                else:
                    nueva.estado, nueva.compartida_en = E.COMPARTIDA, timezone.now()
            nueva.save()
            if compartir:
                messages.success(request, f"Observación compartida con {_nombre(nueva.docente)}. Ya la ve en "
                                          "«Mis observaciones de clase». Agende la retroalimentación.")
            else:
                messages.success(request, "Observación guardada.")
            return redirect("acompanamiento_observacion", pk=nueva.pk)
        # se conservan las marcas si el formulario tiene errores
        obs_tmp = obs or ObservacionClase()
        obs_tmp.valoraciones, obs_tmp.evidencias = valoraciones, evidencias
        pauta, resumen = _pauta(obs_tmp)
    else:
        pauta, resumen = _pauta(obs)
    return render(request, "academico/acompanamiento_observacion.html", {
        "form": form, "obs": obs, "pauta": pauta, "resumen": resumen, "niveles": list(P.NIVELES.items()),
        "editable": editable, "revision": _revision_objetivo(obs), "profesor_de": form.profesor_de,
        "retro": getattr(obs, "retroalimentacion", None) if obs else None, "fuentes": P.FUENTES,
    })


@login_required
def eliminar(request, pk):
    obs = get_object_or_404(ObservacionClase, pk=pk)
    exigir(request.method == "POST" and obs.observador_id == request.user.id and obs.estado == E.BORRADOR)
    obs.delete()
    messages.success(request, "Borrador eliminado.")
    return redirect("acompanamiento")


@login_required
def retroalimentacion(request, pk):
    exigir(puede(request.user, "acompanamiento_aula"))
    obs = get_object_or_404(ObservacionClase.objects.select_related("docente"), pk=pk)
    exigir(_ve(request.user, obs))
    retro = getattr(obs, "retroalimentacion", None)
    editable = _edita(request.user, obs)
    if obs.estado == E.BORRADOR:
        messages.info(request, "Primero comparta la observación con el docente.")
        return redirect("acompanamiento_observacion", pk=obs.pk)
    inicial = None
    if not retro:
        foco = min(((v, c) for c, v in (obs.valoraciones or {}).items() if v), default=(None, ""))[1]
        inicial = {"fecha": timezone.localdate(), "reconocimiento": obs.fortalezas, "foco_mejora": obs.aspectos_mejora,
                   "indicador_foco": foco, "preguntas_reflexion": "\n".join(P.PREGUNTAS_SUGERIDAS[:3])}
    form = RetroForm(request.POST or None, instance=retro, initial=inicial)
    if request.method == "POST":
        exigir(editable)
        if form.is_valid():
            nueva = form.save(commit=False)
            nueva.observacion = obs
            if not retro:
                nueva.creado_por = request.user
            nueva.save()
            if obs.estado != E.RETROALIMENTADA:
                obs.estado = E.RETROALIMENTADA
                obs.save(update_fields=["estado", "modificado_en"])
            messages.success(request, "Retroalimentación registrada. El docente la ve y puede dejar su comentario.")
            return redirect("acompanamiento_observacion", pk=obs.pk)
    return render(request, "academico/acompanamiento_retro.html", {
        "form": form, "obs": obs, "retro": retro, "editable": editable, "pasos": P.PASOS_RETRO,
        "preguntas": P.PREGUNTAS_SUGERIDAS, "resumen": obs.resumen,
    })


# --------------------------------------------------------------------------- historial por docente

def _historial(obs_lista):
    """Tabla indicador × observación con los niveles cortos (D, C, B, I, NO)."""
    filas = []
    for momento, (titulo, _, lista) in P.MOMENTOS.items():
        filas.append({"momento": titulo})
        for c, t, *_ in lista:
            celdas = [(P.CORTOS.get((o.valoraciones or {}).get(c)), (o.valoraciones or {}).get(c)) for o in obs_lista]
            filas.append({"codigo": c, "texto": t, "celdas": celdas})
    return filas


@login_required
def historial(request, docente_id):
    exigir(puede(request.user, "acompanamiento_aula"))
    docente = get_object_or_404(User, pk=docente_id)
    obs = list(_visibles(request.user).filter(docente=docente).exclude(estado=E.BORRADOR).order_by("fecha"))
    borradores = list(_visibles(request.user).filter(docente=docente, estado=E.BORRADOR))
    exigir(obs or borradores or docente in docentes())
    return render(request, "academico/acompanamiento_historial.html", {
        "docente": docente, "obs": obs, "borradores": borradores, "tabla": _historial(obs),
        "momentos": [(k, v[0]) for k, v in P.MOMENTOS.items()], "editable": puede_observar(request.user),
        "propio": False,
    })


@login_required
def historial_pdf(request, docente_id):
    exigir(puede(request.user, "acompanamiento_aula"))
    docente = get_object_or_404(User, pk=docente_id)
    obs = list(_visibles(request.user).filter(docente=docente).exclude(estado=E.BORRADOR).order_by("fecha"))
    return _pdf(pdf_historial(docente, obs), f"acompanamiento-{docente.username}.pdf")


# --------------------------------------------------------------------------- vista del docente

@login_required
def mias(request):
    obs = list(ObservacionClase.objects.filter(docente=request.user).exclude(estado=E.BORRADOR)
               .select_related("observador", "asignatura_curso__curso__nivel", "asignatura_curso__asignatura",
                               "retroalimentacion").order_by("fecha"))
    return render(request, "academico/acompanamiento_historial.html", {
        "docente": request.user, "obs": obs, "tabla": _historial(obs), "propio": True,
        "momentos": [(k, v[0]) for k, v in P.MOMENTOS.items()],
    })


@login_required
def mia(request, pk):
    obs = get_object_or_404(ObservacionClase.objects.select_related("observador"), pk=pk, docente=request.user)
    exigir(obs.estado != E.BORRADOR)
    retro = getattr(obs, "retroalimentacion", None)
    if not obs.vista_por_docente_en:
        obs.vista_por_docente_en = timezone.now()
        obs.save(update_fields=["vista_por_docente_en"])
    if request.method == "POST":
        exigir(retro is not None)
        retro.comentario_docente = (request.POST.get("comentario") or "").strip()[:3000]
        if request.POST.get("conforme") and not retro.conforme_docente_en:
            retro.conforme_docente_en = timezone.now()
        retro.save(update_fields=["comentario_docente", "conforme_docente_en", "modificado_en"])
        messages.success(request, "Su comentario quedó registrado. El equipo directivo lo ve en la observación.")
        return redirect("acompanamiento_mia", pk=obs.pk)
    pauta, resumen = _pauta(obs)
    return render(request, "academico/acompanamiento_mia.html", {
        "obs": obs, "retro": retro, "pauta": pauta, "resumen": resumen, "revision": _revision_objetivo(obs),
        "pasos": P.PASOS_RETRO,
    })


@login_required
def mia_pdf(request, pk):
    obs = get_object_or_404(ObservacionClase, pk=pk, docente=request.user)
    exigir(obs.estado != E.BORRADOR)
    return _pdf(pdf_observacion(obs), f"observacion-{obs.fecha:%Y-%m-%d}.pdf")


# --------------------------------------------------------------------------- pautas y PDF

@login_required
def pautas(request):
    exigir(puede(request.user, "acompanamiento_aula"))
    return render(request, "academico/acompanamiento_pautas.html", {
        "momentos": _pauta(None)[0], "niveles": list(P.NIVELES.items()), "pasos": P.PASOS_RETRO,
        "preguntas": P.PREGUNTAS_SUGERIDAS, "fuentes": P.FUENTES, "estandares": P.ESTANDARES,
    })


@login_required
def observacion_pdf(request, pk):
    exigir(puede(request.user, "acompanamiento_aula"))
    obs = get_object_or_404(ObservacionClase, pk=pk)
    exigir(_ve(request.user, obs))
    return _pdf(pdf_observacion(obs), f"observacion-{obs.fecha:%Y-%m-%d}.pdf")


@login_required
def pauta_pdf(request):
    exigir(puede(request.user, "acompanamiento_aula"))
    return _pdf(pdf_observacion(None), "pauta-observacion-de-clase.pdf")


def _pdf(contenido, nombre):
    r = HttpResponse(contenido, content_type="application/pdf")
    r["Content-Disposition"] = f'inline; filename="{nombre}"'
    return r


def pdf_observacion(obs):
    """Pauta de observación (y retroalimentación, si la hay). Sin `obs` genera la pauta en blanco para imprimir."""
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import KeepTogether, Paragraph, Spacer, Table, TableStyle

    from .exportacion import (E_CELDA, E_CELDA_C, E_MINI, E_NORMAL, GRIS_FONDO, GRIS_LINEA, _construir_pdf,
                              _firmas, _membrete, _seccion, _tabla_datos)

    blanco = obs is None
    raya = "_" * 26
    historia = _membrete("Pauta de observación de clase",
                         "Acompañamiento al aula · Marco para la Buena Enseñanza" if blanco else
                         escape(obs.get_tipo_display()), decreto=False)
    if blanco:
        datos = [("Docente", raya, "Observador(a)", raya), ("Curso", raya, "Asignatura", raya),
                 ("Fecha", raya, "Horario", "____:____ a ____:____"), ("Estudiantes presentes", "______",
                                                                       "Foco acordado", raya)]
    else:
        ac = obs.asignatura_curso
        horario = " a ".join(h.strftime("%H:%M") for h in (obs.hora_inicio, obs.hora_termino) if h) or "—"
        datos = [("Docente", escape(_nombre(obs.docente)), "Observador(a)", escape(_nombre(obs.observador))),
                 ("Curso", escape(ac.curso.nombre_corto) if ac else "—", "Asignatura",
                  escape(ac.asignatura.nombre) if ac else "—"),
                 ("Fecha", f"{obs.fecha:%d-%m-%Y}", "Horario", horario),
                 ("Estudiantes presentes", obs.estudiantes_presentes or "—", "Foco acordado",
                  escape(obs.foco) or "—")]
    historia += [_tabla_datos(datos, [3.2 * cm, 5.3 * cm, 3.2 * cm, 5.3 * cm]), Spacer(1, 6)]
    historia += _seccion("Objetivo de la clase (como lo comunicó el docente)",
                         None if blanco else (obs.objetivo_clase or "—"), 2)

    leyenda = " · ".join(f"<b>{P.CORTOS[k]}</b> {n}" for k, (n, _) in P.NIVELES.items())
    historia += [Paragraph(f"Niveles: {leyenda}. Los «No observado» no cuentan en el promedio.", E_MINI),
                 Spacer(1, 6)]

    pauta, resumen = _pauta(obs)
    columnas = [P.CORTOS[k] for k in P.NIVELES]
    for m in pauta:
        prom = "" if blanco or m["promedio"] is None else \
            f" · promedio {m['promedio']:.1f} ({m['nivel']})".replace(".", ",", 1)
        filas = [[Paragraph(f"<b>{m['titulo'].upper()}</b>{prom}", E_CELDA), "", ""] + [""] * (len(columnas) - 1),
                 [Paragraph("<b>Indicador</b>", E_CELDA), Paragraph("<b>MBE</b>", E_CELDA_C)]
                 + [Paragraph(f"<b>{c}</b>", E_CELDA_C) for c in columnas]]
        estilo = [("SPAN", (0, 0), (-1, 0)), ("BACKGROUND", (0, 0), (-1, 1), GRIS_FONDO),
                  ("GRID", (0, 0), (-1, -1), 0.5, GRIS_LINEA), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
        for f in m["filas"]:
            texto = f"<b>{f['codigo']}.</b> {escape(f['texto'])}"
            if f["evidencia"]:
                texto += f"<br/><font color='#444444'><i>Evidencia: {escape(f['evidencia'])}</i></font>"
            marcas = [Paragraph("<b>X</b>" if f["valor"] == k else "", E_CELDA_C) for k in P.NIVELES]
            filas.append([Paragraph(texto, E_CELDA), Paragraph(f"E{f['e']}", E_CELDA_C)] + marcas)
            if f["valor"] is not None:
                col = 2 + list(P.NIVELES).index(f["valor"])
                estilo.append(("BACKGROUND", (col, len(filas) - 1), (col, len(filas) - 1),
                               colors.HexColor("#DCE9F7")))
        t = Table(filas, colWidths=[11.2 * cm, 1.2 * cm] + [0.92 * cm] * len(columnas), repeatRows=2)
        t.setStyle(TableStyle(estilo))
        historia += [t, Spacer(1, 4)]
        historia += _seccion(f"Registro del {m['titulo'].split(' de ')[0].lower()} (lo que hacen y dicen docente "
                             "y estudiantes)", None if blanco else (m["notas"] or "—"), 3)

    if not blanco:
        filas = [[Paragraph(f"<b>{n}</b>", E_CELDA_C) for n in ("Inicio", "Desarrollo", "Cierre", "Clase completa")],
                 [Paragraph(("—" if resumen[k] is None else f"{resumen[k]:.1f}".replace(".", ",")
                             + f" · {P.nivel_de_promedio(resumen[k])}"), E_CELDA_C)
                  for k in ("inicio", "desarrollo", "cierre", "total")]]
        t = Table(filas, colWidths=[4.25 * cm] * 4)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, GRIS_LINEA), ("BACKGROUND", (0, 0), (-1, 0), GRIS_FONDO)]))
        historia += [KeepTogether([Paragraph("<b>Resumen</b> (promedio de 1 a 4)", E_NORMAL), Spacer(1, 3), t]),
                     Spacer(1, 8)]
    historia += _seccion("Fortalezas observadas", None if blanco else (obs.fortalezas or "—"), 3)
    historia += _seccion("Aspectos por mejorar", None if blanco else (obs.aspectos_mejora or "—"), 3)

    retro = None if blanco else getattr(obs, "retroalimentacion", None)
    if blanco or retro:
        historia += [Spacer(1, 6), Paragraph("<b>RETROALIMENTACIÓN AL DOCENTE</b>"
                                             + ("" if blanco else f" · {retro.fecha:%d-%m-%Y} · "
                                                f"{retro.get_modalidad_display()}"), E_NORMAL), Spacer(1, 4)]
        for campo, titulo, ayuda in P.PASOS_RETRO:
            valor = None if blanco else getattr(retro, campo)
            if campo == "foco_mejora" and retro and retro.indicador_foco in P.INDICADORES:
                valor = f"[{retro.indicador_foco}] {valor}"
            if campo == "apoyos" and retro and retro.fecha_seguimiento:
                valor = f"{valor or '—'}\nPróxima visita: {retro.fecha_seguimiento:%d-%m-%Y}"
            historia += _seccion(f"{titulo}: {ayuda}", valor if valor is None else (valor or "—"), 3)
        historia += _seccion("Reflexión y comentario del docente", None if blanco else "\n\n".join(
            x for x in (retro.reflexion_docente, retro.comentario_docente) if x) or "—", 3)
        if retro and retro.conforme_docente_en:
            historia.append(Paragraph(f"El docente tomó conocimiento y manifestó su conformidad en Pupitre el "
                                      f"{timezone.localtime(retro.conforme_docente_en):%d-%m-%Y %H:%M}.", E_MINI))
    nombres = ["Observador(a)", "Docente"] if blanco else [
        f"{escape(_nombre(obs.observador))}<br/>Observador(a)", f"{escape(_nombre(obs.docente))}<br/>Docente"]
    historia += _firmas(nombres, espacio=40)
    return _construir_pdf(historia, titulo="Pauta de observación de clase", interno=True)


def pdf_historial(docente, obs):
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

    from .exportacion import (E_CELDA, E_CELDA_C, E_MINI, E_NORMAL, GRIS_FONDO, GRIS_LINEA, _construir_pdf,
                              _membrete, _seccion)

    historia = _membrete("Historial de acompañamiento al aula", escape(_nombre(docente)), decreto=False)
    if not obs:
        historia.append(Paragraph("No hay observaciones compartidas con el docente.", E_NORMAL))
        return _construir_pdf(historia, titulo="Historial de acompañamiento", interno=True)
    ultimas = obs[-8:]
    if len(obs) > 8:
        historia.append(Paragraph(f"Se muestran las 8 observaciones más recientes de {len(obs)}.", E_MINI))
    encabezado = [Paragraph("<b>Indicador</b>", E_CELDA)] + [
        Paragraph(f"<b>{o.fecha:%d-%m}<br/>{o.fecha:%Y}</b>", E_CELDA_C) for o in ultimas]
    filas, estilo = [encabezado], [("GRID", (0, 0), (-1, -1), 0.5, GRIS_LINEA), ("BACKGROUND", (0, 0), (-1, 0), GRIS_FONDO),
                                   ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
    for f in _historial(ultimas):
        if "momento" in f:
            filas.append([Paragraph(f"<b>{f['momento'].upper()}</b>", E_CELDA)] + [""] * len(ultimas))
            estilo += [("SPAN", (0, len(filas) - 1), (-1, len(filas) - 1)),
                       ("BACKGROUND", (0, len(filas) - 1), (-1, len(filas) - 1), GRIS_FONDO)]
        else:
            filas.append([Paragraph(f"<b>{f['codigo']}.</b> {escape(f['texto'])}", E_CELDA)]
                         + [Paragraph(c or "", E_CELDA_C) for c, _ in f["celdas"]])
    for clave, nombre in (("total", "Promedio de la clase"),):
        filas.append([Paragraph(f"<b>{nombre}</b>", E_CELDA)] + [Paragraph(
            "—" if o.resumen[clave] is None else f"{o.resumen[clave]:.1f}".replace(".", ","), E_CELDA_C)
            for o in ultimas])
    ancho_col = min(1.4, 7.0 / len(ultimas))
    t = Table(filas, colWidths=[17 * cm - ancho_col * cm * len(ultimas)] + [ancho_col * cm] * len(ultimas),
              repeatRows=1)
    t.setStyle(TableStyle(estilo))
    historia += [t, Spacer(1, 4), Paragraph(
        "D Destacado · C Competente · B Básico · I Insatisfactorio · NO No observado", E_MINI), Spacer(1, 10)]
    for o in obs:
        r = getattr(o, "retroalimentacion", None)
        if r:
            texto = f"Foco: {r.foco_mejora}\nAcciones acordadas: {r.acciones}"
            if r.fecha_seguimiento:
                texto += f"\nSeguimiento: {r.fecha_seguimiento:%d-%m-%Y}" + (" (realizado)" if r.seguimiento_hecho else "")
            historia += _seccion(f"Compromisos de la retroalimentación del {r.fecha:%d-%m-%Y}", texto)
    return _construir_pdf(historia, titulo="Historial de acompañamiento", interno=True)
