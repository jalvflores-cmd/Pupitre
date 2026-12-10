"""Ficha familiar del estudiante y cierre del año escolar.

Ficha familiar: madre, padre, apoderados, tutores y otros contactos, cruzada con Convivencia (entrevistas y
protocolos). Ver permisos.puede_ver_familia / puede_editar_familia; restricciones y observaciones solo con acceso a
datos confidenciales (permisos.ve_datos_sensibles).
"""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import BootstrapMixin
from .models import CierreAnio, Curso, Estudiante, Familiar, Matricula, anio_actual
from .permisos import exigir, puede, puede_editar_familia, ve_datos_sensibles
from .rut import normalizar_rut, validar_rut

CONFIDENCIALES = ("restriccion_detalle", "observaciones")


class FamiliarForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Familiar
        fields = ["nombre", "rut", "parentesco", "apoderado", "telefono", "telefono_2", "email", "direccion",
                  "vive_con_estudiante", "contacto_emergencia", "autorizado_retirar", "restriccion",
                  "restriccion_detalle", "observaciones", "avisos_correo", "avisos_whatsapp", "avisos_autorizado"]
        widgets = {"restriccion_detalle": forms.Textarea(attrs={"rows": 2}),
                   "observaciones": forms.Textarea(attrs={"rows": 2}),
                   "avisos_autorizado": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, confidencial=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not confidencial:
            for campo in CONFIDENCIALES:
                self.fields.pop(campo)

    def clean_rut(self):
        rut = self.cleaned_data.get("rut", "").strip()
        if rut:
            validar_rut(rut)
            rut = normalizar_rut(rut)
        return rut


@login_required
def familiar_form(request, est_pk, pk=None):
    est = get_object_or_404(Estudiante.objects.select_related("curso"), pk=est_pk)
    exigir(puede_editar_familia(request.user, est))
    familiar = get_object_or_404(Familiar, pk=pk, estudiante=est) if pk else Familiar(estudiante=est)
    confidencial = ve_datos_sensibles(request.user, est)
    if request.method == "POST" and request.POST.get("eliminar") and familiar.pk:
        familiar.delete()
        messages.success(request, "Integrante eliminado de la ficha familiar.")
        return redirect("estudiante_detalle", pk=est.pk)
    form = FamiliarForm(request.POST or None, instance=familiar, confidencial=confidencial)
    if request.method == "POST" and form.is_valid():
        familiar = form.save(commit=False)
        familiar.estudiante, familiar.actualizado_por = est, request.user
        familiar.save()
        messages.success(request, f"Ficha familiar actualizada: {familiar}.")
        if (familiar.avisos_correo or familiar.avisos_whatsapp) and not familiar.avisos_autorizado:
            Familiar.objects.filter(pk=familiar.pk).update(avisos_autorizado=timezone.localdate())
        if request.POST.get("otro"):
            return redirect("familiar_crear", est_pk=est.pk)
        return redirect(f"{reverse('estudiante_detalle', args=[est.pk])}#familia")
    ayuda = ("La ven los profesores del curso y el equipo de convivencia. Si marca una restricción judicial o medida "
             "de protección, esa persona queda «No autorizada a retirar».")
    if confidencial:
        ayuda += (" El detalle de la restricción y las observaciones son confidenciales: solo los ve el equipo con "
                  "acceso a datos sensibles y el profesor(a) jefe.")
    return render(request, "academico/form.html", {
        "form": form, "titulo": f"{'Editar' if pk else 'Agregar'} integrante de la familia · {est}", "ayuda": ayuda,
        "volver": ("estudiante_detalle", est.pk), "eliminar_red": bool(pk),
        "boton_otro": "Guardar y agregar otro integrante",
    })


# ------------------------------------------------------------------ Cierre del año escolar

@login_required
def cierre_anio(request):
    exigir(puede(request.user, "cierre_anio"))
    if request.method == "POST":
        exigir(puede(request.user, "cierre_anio"))
        anio = int(request.POST.get("anio") or 0)
        if request.POST.get("accion") == "cerrar" and anio:
            CierreAnio.objects.get_or_create(anio=anio, defaults={"cerrado_por": request.user})
            messages.success(request, f"Año escolar {anio} cerrado: sus notas ya no se pueden modificar.")
        elif request.POST.get("accion") == "reabrir" and anio:
            CierreAnio.objects.filter(anio=anio).delete()
            messages.warning(request, f"Año escolar {anio} reabierto: las notas vuelven a ser editables.")
        return redirect("cierre_anio")
    cierres = {c.anio: c for c in CierreAnio.objects.select_related("cerrado_por")}
    anios = sorted(set(Curso.objects.values_list("anio", flat=True)) | {anio_actual()}, reverse=True)
    filas = []
    for anio in anios:
        cursos = Curso.objects.filter(anio=anio).select_related("nivel").annotate(
            matriculados=Count("matriculas", filter=Q(matriculas__estado=Matricula.Estado.ACTIVA)),
            retirados=Count("matriculas", filter=Q(matriculas__estado=Matricula.Estado.RETIRADA)),
        ).order_by("nivel__orden", "letra")
        filas.append({"anio": anio, "cierre": cierres.get(anio), "cursos": cursos})
    return render(request, "academico/cierre_anio.html", {"filas": filas, "actual": anio_actual()})

