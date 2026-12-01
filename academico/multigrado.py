"""Cursos combinados (multigrado) de escuelas rurales.

Cada nivel del curso combinado es un `Curso` propio (SIGE, acta, certificado y OA de su nivel, Decreto 67/2018).
Aquí se planifica una sola clase para toda la sala: la actividad común se registra una vez y cada nivel queda con su
propia clase en el libro, con sus OA, su asistencia y la misma firma del docente.
"""
import datetime
import uuid
from collections import OrderedDict

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from . import curriculo, objetivo_clase
from .forms import BootstrapMixin
from .models import Asignatura, AsignaturaCurso, Clase, CursoCombinado, anio_actual
from .permisos import es_solo_lectura, exigir, puede_editar_notas


class ClaseMultigradoForm(BootstrapMixin, forms.ModelForm):
    """Lo que comparten todos los niveles de la clase multigrado."""

    class Meta:
        model = Clase
        fields = ["fecha", "hora_inicio", "bloques", "unidad", "actividades", "recursos"]
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "hora_inicio": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "actividades": forms.Textarea(attrs={"rows": 6}),
        }
        labels = {"actividades": "Actividad común y trabajo diferenciado por nivel",
                  "unidad": "Unidad o eje común"}
        help_texts = {"actividades": "Inicio común, desarrollo con tareas por nivel (o por grupos) y cierre común. "
                                     "Queda registrado en el leccionario de cada nivel."}


def acs_editables(user, combinado, asignatura=None):
    """{asignatura: [AsignaturaCurso de cada nivel]} del curso combinado que el usuario puede registrar."""
    qs = (AsignaturaCurso.objects.filter(curso__combinado=combinado)
          .select_related("curso__nivel", "asignatura", "profesor")
          .order_by("asignatura__tipo", "asignatura__orden", "asignatura__nombre", "curso__nivel__orden"))
    if asignatura is not None:
        qs = qs.filter(asignatura=asignatura)
    por_asignatura = OrderedDict()
    for ac in qs:
        if puede_editar_notas(user, ac):
            por_asignatura.setdefault(ac.asignatura, []).append(ac)
    return por_asignatura


def combinados_del_usuario(user, anio=None):
    """[(combinado, [(asignatura, [acs])])] con las asignaturas que el usuario dicta en dos o más niveles."""
    if es_solo_lectura(user):
        return []
    resultado, propios = [], []
    for comb in CursoCombinado.objects.filter(anio=anio or anio_actual()).select_related("profesor"):
        grupos = [(a, acs) for a, acs in acs_editables(user, comb).items() if len(acs) > 1]
        if grupos:
            resultado.append((comb, grupos))
        mios = [(a, acs) for a, acs in grupos if any(ac.profesor_id == user.id for ac in acs)]
        if mios:
            propios.append((comb, mios))
    # Quien también hace clases (p. ej. el profesor encargado) ve primero sus salas; si no dicta, todas.
    return propios or resultado


@login_required
def clase_multigrado(request, pk, asig_pk):
    combinado = get_object_or_404(CursoCombinado, pk=pk)
    asignatura = get_object_or_404(Asignatura, pk=asig_pk)
    exigir(not es_solo_lectura(request.user))
    acs = acs_editables(request.user, combinado, asignatura).get(asignatura, [])
    exigir(bool(acs))
    ultima = Clase.objects.filter(asignatura_curso__in=acs).order_by("-fecha", "-id").first()
    clase_base = Clase(bloques=ultima.bloques if ultima else 2, hora_inicio=ultima.hora_inicio if ultima else None,
                       unidad=ultima.unidad if ultima else "")
    if request.GET.get("fecha"):
        try:
            clase_base.fecha = datetime.date.fromisoformat(request.GET["fecha"])
        except ValueError:
            pass
    form = ClaseMultigradoForm(request.POST or None, instance=clase_base)

    niveles = []
    for ac in acs:
        oas = curriculo.oas_para(ac, anteriores=False)
        marcados = set(request.POST.getlist(f"oas_{ac.pk}")) if request.method == "POST" else set()
        niveles.append({"ac": ac, "oas": list(oas.order_by("numero")), "marcados": marcados,
                        "objetivo": request.POST.get(f"objetivo_{ac.pk}", "").strip(), "error": ""})

    if request.method == "POST" and form.is_valid():
        validos = True
        for n in niveles:
            elegidos = [o for o in n["oas"] if str(o.pk) in n["marcados"]]
            n["elegidos"] = elegidos
            if not n["objetivo"] and elegidos:
                n["objetivo"] = "\n".join(f"{o.codigo}: {o.texto}" for o in elegidos)
            if not n["objetivo"]:
                n["error"] = "Indique el objetivo de este nivel o marque al menos un OA."
                validos = False
        if validos:
            grupo = uuid.uuid4()
            with transaction.atomic():
                creadas = []
                for n in niveles:
                    clase = Clase(asignatura_curso=n["ac"], grupo_multigrado=grupo, creada_por=request.user,
                                  objetivo=n["objetivo"],
                                  **{c: form.cleaned_data[c] for c in ClaseMultigradoForm.Meta.fields})
                    clase.save()
                    clase.oas.set(n["elegidos"])
                    creadas.append(clase)
            messages.success(request, f"Clase multigrado guardada en el leccionario de {len(creadas)} niveles.")
            return redirect("clase_detalle", pk=creadas[0].pk)

    return render(request, "academico/clase_multigrado.html", {
        "form": form, "combinado": combinado, "asignatura": asignatura, "niveles": niveles,
        "es_parvularia": all(curriculo.grado_de_curso(n["ac"].curso) == curriculo.GRADO_PARVULARIA for n in niveles),
        "titulo": f"Clase multigrado – {asignatura} · {combinado}",
        "rubrica": objetivo_clase.contexto_rubrica(),
    })
