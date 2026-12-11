"""Inventario de materiales: stock con mínimo y alertas, entregas y préstamos, solicitudes de compra y compras
del PME. Lo administra el/la Encargado(a) de inventario (y Dirección); Dirección aprueba las solicitudes de compra
y UTP, Inspectoría, el encargado(a) SEP y Secretaría pueden consultarlo (tareas «inventario», «inventario_aprobar»
e «inventario_ver», editables por establecimiento).

Propiedad de Javier Álvarez Flores.
"""
from collections import defaultdict

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from django.views.decorators.http import require_POST

from .forms import BootstrapMixin
from .models import (AccionPME, Curso, Establecimiento, GastoSEP, Material, MovimientoInventario, SolicitudCompra,
                     anio_actual)
from .permisos import es_solo_lectura, exigir
from .tareas import puede

T = MovimientoInventario.Tipo
E = SolicitudCompra.Estado
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# --------------------------------------------------------------------------- permisos

def puede_registrar(user):
    return puede(user, "inventario") and not es_solo_lectura(user)


def puede_aprobar(user):
    return puede(user, "inventario_aprobar") and not es_solo_lectura(user)


def puede_ver(user):
    return puede(user, "inventario") or puede(user, "inventario_ver") or puede(user, "inventario_aprobar")


# --------------------------------------------------------------------------- reglas

class StockInsuficiente(Exception):
    pass


def registrar_movimiento(material, tipo, cantidad, usuario=None, **datos):
    """Crea el movimiento y actualiza el stock en una sola transacción. Una salida mayor que el stock se rechaza."""
    with transaction.atomic():
        m = Material.objects.select_for_update().get(pk=material.pk)
        nuevo = m.stock + MovimientoInventario.SUMA[tipo] * cantidad
        if nuevo < 0:
            raise StockInsuficiente(f"Solo hay {m.stock} {m.unidad} de «{m.nombre}» disponibles.")
        mov = MovimientoInventario.objects.create(material=m, tipo=tipo, cantidad=cantidad, registrado_por=usuario,
                                                  **datos)
        m.stock = nuevo
        m.save(update_fields=["stock"])
    material.stock = nuevo
    return mov


def devolver(prestamo, estado=""):
    with transaction.atomic():
        p = MovimientoInventario.objects.select_for_update().get(pk=prestamo.pk)
        if not p.prestamo_abierto:
            return False
        p.devuelto_en = timezone.localdate()
        p.estado_devolucion = estado[:120]
        p.save(update_fields=["devuelto_en", "estado_devolucion"])
        m = Material.objects.select_for_update().get(pk=p.material_id)
        m.stock += p.cantidad
        m.save(update_fields=["stock"])
    return True


def alertas(hoy=None):
    """Lo que requiere atención: materiales bajo el mínimo, préstamos vencidos y solicitudes por resolver."""
    hoy = hoy or timezone.localdate()
    con_solicitud = set(SolicitudCompra.objects.filter(estado__in=SolicitudCompra.ABIERTAS, material__isnull=False)
                        .values_list("material_id", flat=True))
    bajo = [m for m in Material.objects.filter(activo=True) if m.bajo_minimo]
    for m in bajo:
        m.con_solicitud = m.pk in con_solicitud
    vencidos = list(MovimientoInventario.objects.filter(tipo=T.PRESTAMO, devuelto_en__isnull=True, devolver_el__lt=hoy)
                    .select_related("material", "funcionario", "curso"))
    return {
        "bajo_minimo": bajo,
        "por_solicitar": [m for m in bajo if not m.con_solicitud],
        "vencidos": vencidos,
        "por_aprobar": SolicitudCompra.objects.filter(estado=E.SOLICITADA).count(),
        "por_recibir": SolicitudCompra.objects.filter(estado=E.COMPRADA).count(),
        "aprobadas": SolicitudCompra.objects.filter(estado=E.APROBADA).count(),
    }


def avisos_asistente(user, hoy):
    """[(nivel, icono, título, detalle, url)] para el asistente de quien lleva o aprueba el inventario."""
    registra, aprueba = puede(user, "inventario"), puede(user, "inventario_aprobar")
    if not (registra or aprueba):
        return []
    a = alertas(hoy)
    salida = []
    if registra and a["por_solicitar"]:
        n = len(a["por_solicitar"])
        salida.append(("warning", "bi-box-seam",
                       f"{n} material{'es' if n > 1 else ''} bajo el stock mínimo sin solicitud de compra",
                       " · ".join(f"{m.nombre} ({m.stock})" for m in a["por_solicitar"][:4]), reverse("inventario") + "?ver=bajo"))
    if registra and a["vencidos"]:
        n = len(a["vencidos"])
        salida.append(("danger", "bi-arrow-left-right",
                       f"{n} préstamo{'s' if n > 1 else ''} de materiales con la devolución vencida",
                       " · ".join(f"{p.material.nombre}: {p.receptor}" for p in a["vencidos"][:3]),
                       reverse("inventario_prestamos") + "?ver=vencidos"))
    if aprueba and a["por_aprobar"]:
        n = a["por_aprobar"]
        salida.append(("warning", "bi-cart-check", f"{n} solicitud{'es' if n > 1 else ''} de compra por aprobar", "",
                       reverse("inventario_solicitudes") + "?ver=SOLICITADA"))
    if registra and a["aprobadas"]:
        n = a["aprobadas"]
        salida.append(("info", "bi-cart", f"{n} solicitud{'es' if n > 1 else ''} de compra aprobada{'s' if n > 1 else ''} "
                       "por comprar", "", reverse("inventario_solicitudes") + "?ver=APROBADA"))
    return salida


def _funcionarios():
    est = Establecimiento.actual()
    qs = get_user_model().objects.filter(is_active=True).order_by("first_name", "last_name")
    if est.pk:
        qs = qs.filter(perfil__establecimiento=est)
    return qs


def _acciones_pme():
    return AccionPME.objects.filter(plan__anio__gte=anio_actual() - 1).order_by("-plan__anio", "dimension", "nombre")


class _NombreUsuario(forms.ModelChoiceField):
    def label_from_instance(self, u):
        return u.get_full_name() or u.username


class _NombreAccion(forms.ModelChoiceField):
    def label_from_instance(self, a):
        return f"PME {a.plan.anio} · {a.nombre}"


# --------------------------------------------------------------------------- formularios

class MaterialForm(BootstrapMixin, forms.ModelForm):
    stock_inicial = forms.IntegerField(label="Stock inicial", min_value=0, initial=0, required=False,
                                       help_text="Cantidad que hay hoy en bodega (queda como primera entrada).")

    class Meta:
        model = Material
        fields = ["nombre", "codigo", "categoria", "tipo", "unidad", "stock_minimo", "ubicacion", "accion_pme",
                  "observaciones", "activo"]
        widgets = {"observaciones": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["accion_pme"] = _NombreAccion(queryset=_acciones_pme().select_related("plan"), required=False,
                                                  label="Acción del PME", empty_label="No es material del PME",
                                                  help_text=Material._meta.get_field("accion_pme").help_text)
        self.fields["accion_pme"].widget.attrs["class"] = "form-select"
        if self.instance.pk:
            del self.fields["stock_inicial"]


class MovimientoForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = MovimientoInventario
        fields = ["material", "tipo", "cantidad", "fecha", "funcionario", "destinatario", "curso", "motivo",
                  "devolver_el"]
        widgets = {"fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "devolver_el": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, material=None, tipos=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["funcionario"] = _NombreUsuario(queryset=_funcionarios(), required=False,
                                                    label="Entregado a (funcionario)", empty_label="—")
        self.fields["funcionario"].widget.attrs["class"] = "form-select"
        self.fields["curso"].queryset = Curso.objects.filter(anio=anio_actual()).select_related("nivel")
        self.fields["curso"].empty_label = "—"
        self.fields["cantidad"].widget.attrs["min"] = 1
        if tipos:
            self.fields["tipo"].choices = [c for c in T.choices if c[0] in tipos]
        if material is not None:
            del self.fields["material"]
            self.material = material
        else:
            self.fields["material"].queryset = Material.objects.filter(activo=True)
            self.fields["material"].label_from_instance = lambda m: f"{m.nombre} ({m.stock} {m.unidad})"

    def clean(self):
        d = super().clean()
        tipo = d.get("tipo")
        if not d.get("cantidad"):
            self.add_error("cantidad", "Indique una cantidad mayor que cero.")
        if tipo in (T.ENTREGA, T.PRESTAMO) and not (d.get("funcionario") or d.get("destinatario") or d.get("curso")):
            self.add_error("destinatario", "Indique a quién se entrega o presta el material.")
        if tipo != T.PRESTAMO:
            d["devolver_el"] = None
        elif d.get("devolver_el") and d.get("fecha") and d["devolver_el"] < d["fecha"]:
            self.add_error("devolver_el", "La devolución no puede ser anterior a la entrega.")
        return d


class SolicitudForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = SolicitudCompra
        fields = ["material", "detalle", "cantidad", "monto_estimado", "accion_pme", "motivo"]
        widgets = {"motivo": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["material"].queryset = Material.objects.filter(activo=True)
        self.fields["material"].empty_label = "Material nuevo (descríbalo en «detalle»)"
        self.fields["material"].required = False
        self.fields["accion_pme"] = _NombreAccion(queryset=_acciones_pme().select_related("plan"), required=False,
                                                  label="Acción del PME", empty_label="No es para el PME",
                                                  help_text=SolicitudCompra._meta.get_field("accion_pme").help_text)
        self.fields["accion_pme"].widget.attrs["class"] = "form-select"
        self.fields["cantidad"].widget.attrs["min"] = 1

    def clean(self):
        d = super().clean()
        if not d.get("material") and not (d.get("detalle") or "").strip():
            self.add_error("detalle", "Describa el material o elíjalo del inventario.")
        if not d.get("cantidad"):
            self.add_error("cantidad", "Indique una cantidad mayor que cero.")
        return d


class CompraForm(BootstrapMixin, forms.ModelForm):
    registrar_gasto = forms.BooleanField(
        label="Registrar también como gasto SEP de la acción del PME", required=False, initial=True)

    class Meta:
        model = SolicitudCompra
        fields = ["fecha_compra", "proveedor", "documento", "monto"]
        widgets = {"fecha_compra": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha_compra"].required = True
        if not (self.instance.accion_pme_id and Establecimiento.actual().tiene_modulo("sep")) or self.instance.gasto_id:
            del self.fields["registrar_gasto"]


# --------------------------------------------------------------------------- vistas: materiales

@login_required
def panel(request):
    exigir(puede_ver(request.user))
    if request.GET.get("exportar") == "excel":
        return _excel()
    if request.GET.get("exportar") == "pdf":
        return _pdf_respuesta(pdf_inventario(), f"inventario-{timezone.localdate():%Y-%m-%d}.pdf")
    ver = request.GET.get("ver", "")
    q = (request.GET.get("q") or "").strip()
    categoria = request.GET.get("categoria", "")
    qs = Material.objects.select_related("accion_pme")
    qs = qs.filter(activo=False) if ver == "inactivos" else qs.filter(activo=True)
    if q:
        qs = qs.filter(Q(nombre__icontains=q) | Q(codigo__icontains=q) | Q(ubicacion__icontains=q))
    if categoria in Material.Categoria.values:
        qs = qs.filter(categoria=categoria)
    if ver == "pme":
        qs = qs.filter(accion_pme__isnull=False)
    materiales = list(qs)
    a = alertas()
    if ver == "bajo":
        ids = {m.pk for m in a["bajo_minimo"]}
        materiales = [m for m in materiales if m.pk in ids]
    prestado = defaultdict(int)
    for mid, cant in MovimientoInventario.objects.filter(tipo=T.PRESTAMO, devuelto_en__isnull=True) \
            .values_list("material_id", "cantidad"):
        prestado[mid] += cant
    solicitado = set(SolicitudCompra.objects.filter(estado__in=SolicitudCompra.ABIERTAS)
                     .values_list("material_id", flat=True))
    for m in materiales:
        m.prestado = prestado.get(m.pk, 0)
        m.con_solicitud = m.pk in solicitado
    return render(request, "academico/inventario.html", {
        "materiales": materiales, "a": a, "ver": ver, "q": q, "categoria": categoria,
        "categorias": Material.Categoria.choices, "editable": puede_registrar(request.user),
        "n_activos": Material.objects.filter(activo=True).count(),
        "n_prestamos": MovimientoInventario.objects.filter(tipo=T.PRESTAMO, devuelto_en__isnull=True).count(),
        "n_solicitudes": SolicitudCompra.objects.filter(estado__in=SolicitudCompra.ABIERTAS).count(),
    })


@login_required
def material_form(request, pk=None):
    exigir(puede_registrar(request.user))
    material = get_object_or_404(Material, pk=pk) if pk else Material()
    form = MaterialForm(request.POST or None, instance=material)
    if request.method == "POST" and form.is_valid():
        nuevo = material.pk is None
        material = form.save()
        inicial = form.cleaned_data.get("stock_inicial") or 0
        if nuevo and inicial:
            registrar_movimiento(material, T.ENTRADA, inicial, request.user, motivo="Stock inicial")
        messages.success(request, "Material guardado.")
        return redirect("inventario_material", pk=material.pk)
    return render(request, "academico/form.html", {
        "form": form, "titulo": f"Editar «{material.nombre}»" if pk else "Nuevo material",
        "ayuda": "Los consumibles (resmas, plumones, tóner) se entregan y descuentan del stock; los devolutivos "
                 "(notebooks, proyectores, balones) se prestan y vuelven al stock al devolverlos. Con el stock mínimo "
                 "la plataforma avisa cuando hay que solicitar más.",
        "volver_url": reverse("inventario_material", args=[pk]) if pk else reverse("inventario"),
    })


@login_required
def material(request, pk):
    exigir(puede_ver(request.user))
    material = get_object_or_404(Material.objects.select_related("accion_pme__plan"), pk=pk)
    editable = puede_registrar(request.user)
    form = None
    if editable:
        form = MovimientoForm(request.POST or None, material=material,
                              initial={"tipo": T.PRESTAMO if material.devolutivo else T.ENTREGA})
        if request.method == "POST" and form.is_valid():
            datos = {k: v for k, v in form.cleaned_data.items() if k not in ("material", "tipo", "cantidad")}
            try:
                registrar_movimiento(material, form.cleaned_data["tipo"], form.cleaned_data["cantidad"],
                                     request.user, **datos)
            except StockInsuficiente as e:
                form.add_error("cantidad", str(e))
            else:
                messages.success(request, "Movimiento registrado.")
                return redirect("inventario_material", pk=pk)
    elif request.method == "POST":
        exigir(False)
    return render(request, "academico/inventario_material.html", {
        "m": material, "form": form, "editable": editable,
        "movimientos": material.movimientos.select_related("funcionario", "curso__nivel", "registrado_por")[:200],
        "solicitudes": material.solicitudes.all()[:20],
    })


# --------------------------------------------------------------------------- vistas: entregas y préstamos

@login_required
def prestamos(request):
    exigir(puede_ver(request.user))
    editable = puede_registrar(request.user)
    ver = request.GET.get("ver", "abiertos")
    form = MovimientoForm(request.POST or None, tipos=(T.PRESTAMO, T.ENTREGA)) if editable else None
    if request.method == "POST":
        exigir(editable)
        if form.is_valid():
            d = dict(form.cleaned_data)
            mat, tipo, cant = d.pop("material"), d.pop("tipo"), d.pop("cantidad")
            try:
                mov = registrar_movimiento(mat, tipo, cant, request.user, **d)
            except StockInsuficiente as e:
                form.add_error("cantidad", str(e))
            else:
                messages.success(request, f"{mov.get_tipo_display().split(' (')[0]} registrado: {cant} {mat.unidad} de "
                                          f"«{mat.nombre}» a {mov.receptor}.")
                return redirect(f"{request.path}?ver={ver}")
    qs = MovimientoInventario.objects.filter(tipo__in=(T.PRESTAMO, T.ENTREGA)) \
        .select_related("material", "funcionario", "curso__nivel", "registrado_por")
    hoy = timezone.localdate()
    if ver == "abiertos":
        qs = qs.filter(tipo=T.PRESTAMO, devuelto_en__isnull=True)
    elif ver == "vencidos":
        qs = qs.filter(tipo=T.PRESTAMO, devuelto_en__isnull=True, devolver_el__lt=hoy)
    elif ver == "entregas":
        qs = qs.filter(tipo=T.ENTREGA)
    persona = request.GET.get("persona")
    if persona and persona.isdigit():
        qs = qs.filter(funcionario_id=int(persona))
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(material__nombre__icontains=q) | Q(destinatario__icontains=q)
                       | Q(funcionario__first_name__icontains=q) | Q(funcionario__last_name__icontains=q))
    return render(request, "academico/inventario_prestamos.html", {
        "movimientos": list(qs[:300]), "form": form, "editable": editable, "ver": ver, "q": q,
        "n_abiertos": MovimientoInventario.objects.filter(tipo=T.PRESTAMO, devuelto_en__isnull=True).count(),
        "n_vencidos": MovimientoInventario.objects.filter(tipo=T.PRESTAMO, devuelto_en__isnull=True,
                                                          devolver_el__lt=hoy).count(),
    })


@login_required
@require_POST
def prestamo_devolver(request, pk):
    exigir(puede_registrar(request.user))
    p = get_object_or_404(MovimientoInventario, pk=pk, tipo=T.PRESTAMO)
    if devolver(p, request.POST.get("estado", "")):
        messages.success(request, f"Devolución registrada: «{p.material.nombre}» vuelve al stock.")
    return redirect(request.POST.get("volver") or reverse("inventario_prestamos"))


@login_required
def comprobante(request, pk):
    """Comprobante de entrega o préstamo para que firme quien recibe."""
    exigir(puede_ver(request.user))
    mov = get_object_or_404(MovimientoInventario.objects.select_related("material", "funcionario", "curso__nivel"),
                            pk=pk, tipo__in=(T.ENTREGA, T.PRESTAMO))
    return _pdf_respuesta(pdf_comprobante(mov), f"comprobante-{mov.get_tipo_display().split(' ')[0].lower()}-{mov.pk}.pdf")


# --------------------------------------------------------------------------- vistas: solicitudes y compras

@login_required
def solicitudes(request):
    exigir(puede_ver(request.user))
    editable = puede_registrar(request.user)
    inicial = {}
    if request.GET.get("material", "").isdigit():
        mat = Material.objects.filter(pk=int(request.GET["material"])).first()
        if mat:
            falta = max(mat.stock_minimo * 2 - mat.stock, 1) if mat.stock_minimo else 1
            inicial = {"material": mat, "cantidad": falta, "accion_pme": mat.accion_pme,
                       "motivo": f"Stock bajo el mínimo ({mat.stock} de {mat.stock_minimo} {mat.unidad})."
                       if mat.bajo_minimo else ""}
    form = SolicitudForm(request.POST or None, initial=inicial) if editable else None
    if request.method == "POST":
        exigir(editable)
        if form.is_valid():
            s = form.save(commit=False)
            s.solicitado_por = request.user
            s.save()
            messages.success(request, "Solicitud de compra registrada. Dirección la verá en sus pendientes.")
            return redirect(request.path)
    ver = request.GET.get("ver", "abiertas")
    qs = SolicitudCompra.objects.select_related("material", "accion_pme__plan", "solicitado_por", "resuelto_por", "gasto")
    if ver == "abiertas":
        qs = qs.filter(estado__in=SolicitudCompra.ABIERTAS)
    elif ver in E.values:
        qs = qs.filter(estado=ver)
    elif ver == "pme":
        qs = qs.filter(accion_pme__isnull=False)
    lista = list(qs[:300])
    return render(request, "academico/inventario_solicitudes.html", {
        "solicitudes": lista, "form": form, "editable": editable, "aprueba": puede_aprobar(request.user),
        "ver": ver, "estados": E.choices,
        "total_estimado": sum(s.monto_estimado for s in lista if s.abierta),
    })


@login_required
@require_POST
def solicitud_accion(request, pk):
    s = get_object_or_404(SolicitudCompra, pk=pk)
    accion = request.POST.get("accion")
    hoy = timezone.localdate()
    if accion in ("aprobar", "rechazar"):
        exigir(puede_aprobar(request.user) and s.estado == E.SOLICITADA)
        s.estado = E.APROBADA if accion == "aprobar" else E.RECHAZADA
        s.resuelto_por, s.resuelto_en = request.user, hoy
        s.observacion_resolucion = (request.POST.get("observacion") or "")[:250]
        s.save()
        messages.success(request, f"Solicitud {'aprobada' if accion == 'aprobar' else 'rechazada'}.")
    elif accion == "recibir":
        exigir(puede_registrar(request.user) and s.estado in (E.APROBADA, E.COMPRADA))
        recibir(s, request.user)
        messages.success(request, f"Recepción registrada: {s.cantidad} de «{s.descripcion}» ingresan al inventario.")
    elif accion == "eliminar":
        exigir(puede_registrar(request.user) and s.estado in (E.SOLICITADA, E.RECHAZADA))
        s.delete()
        messages.success(request, "Solicitud eliminada.")
    else:
        exigir(False)
    return redirect(request.POST.get("volver") or reverse("inventario_solicitudes"))


def recibir(s, usuario):
    """Ingresa lo comprado al inventario (crea el material si era nuevo) y cierra la solicitud."""
    with transaction.atomic():
        if s.material_id is None:
            s.material = Material.objects.create(nombre=s.detalle[:150], categoria=Material.Categoria.OTRO,
                                                 accion_pme=s.accion_pme)
        elif s.accion_pme_id and not s.material.accion_pme_id:
            s.material.accion_pme = s.accion_pme
            s.material.save(update_fields=["accion_pme"])
        registrar_movimiento(s.material, T.ENTRADA, s.cantidad, usuario, solicitud=s,
                             motivo=f"Compra{' · ' + s.proveedor if s.proveedor else ''}"
                                    f"{' · ' + s.documento if s.documento else ''}"[:200])
        s.estado, s.recibido_en = E.RECIBIDA, timezone.localdate()
        s.save()


@login_required
def solicitud_compra(request, pk):
    """Registrar la compra (proveedor, documento, monto) y, si es del PME, el gasto SEP de la acción."""
    exigir(puede_registrar(request.user))
    s = get_object_or_404(SolicitudCompra.objects.select_related("accion_pme__plan"), pk=pk)
    exigir(s.estado in (E.APROBADA, E.COMPRADA, E.RECIBIDA))
    if not s.fecha_compra:
        s.fecha_compra = timezone.localdate()
        s.monto = s.monto or s.monto_estimado
    form = CompraForm(request.POST or None, instance=s)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            s = form.save(commit=False)
            if s.estado == E.APROBADA:
                s.estado = E.COMPRADA
            if form.cleaned_data.get("registrar_gasto") and s.accion_pme_id and not s.gasto_id:
                cat = (GastoSEP.Categoria.EQUIPAMIENTO if s.material_id and s.material.categoria in (
                    Material.Categoria.TECNOLOGIA, Material.Categoria.MOBILIARIO) else GastoSEP.Categoria.RECURSOS)
                s.gasto = GastoSEP.objects.create(
                    plan=s.accion_pme.plan, accion=s.accion_pme, fecha=s.fecha_compra, categoria=cat,
                    detalle=f"{s.cantidad} × {s.descripcion}"[:200], proveedor=s.proveedor, documento=s.documento,
                    monto=s.monto)
            elif s.gasto_id:
                GastoSEP.objects.filter(pk=s.gasto_id).update(fecha=s.fecha_compra, proveedor=s.proveedor,
                                                              documento=s.documento, monto=s.monto)
            s.save()
        if request.POST.get("otro") and s.estado == E.COMPRADA:
            recibir(s, request.user)
            messages.success(request, "Compra registrada y material ingresado al inventario.")
        else:
            messages.success(request, "Compra registrada." + (" Quedó también como gasto SEP de la acción del PME."
                                                               if s.gasto_id else ""))
        return redirect("inventario_solicitudes")
    return render(request, "academico/form.html", {
        "form": form, "titulo": f"Registrar compra: {s.cantidad} × {s.descripcion}",
        "ayuda": "Anote el proveedor, la boleta o factura y el monto pagado."
                 + (f" Es una compra para la acción del PME «{s.accion_pme.nombre}»: puede quedar registrada como "
                    "gasto SEP para la rendición." if s.accion_pme_id else ""),
        "boton_otro": "Guardar y recibir en bodega" if s.estado in (E.APROBADA, E.COMPRADA) else "",
        "volver_url": reverse("inventario_solicitudes"),
    })


# --------------------------------------------------------------------------- vistas: compras del PME

@login_required
def pme(request):
    exigir(puede_ver(request.user))
    try:
        anio = int(request.GET.get("anio") or anio_actual())
    except ValueError:
        anio = anio_actual()
    acciones = list(AccionPME.objects.filter(plan__anio=anio).select_related("plan"))
    sols = defaultdict(list)
    for s in SolicitudCompra.objects.filter(accion_pme__plan__anio=anio).select_related("material", "gasto"):
        sols[s.accion_pme_id].append(s)
    mats = defaultdict(list)
    for m in Material.objects.filter(accion_pme__plan__anio=anio):
        mats[m.accion_pme_id].append(m)
    filas = []
    for a in acciones:
        if not (sols[a.pk] or mats[a.pk]):
            continue
        lista = sols[a.pk]
        filas.append({"accion": a, "solicitudes": lista, "materiales": mats[a.pk],
                      "comprado": sum(s.monto for s in lista if s.estado in (E.COMPRADA, E.RECIBIDA)),
                      "pendiente": sum(s.monto_estimado for s in lista if s.estado in (E.SOLICITADA, E.APROBADA))})
    return render(request, "academico/inventario_pme.html", {
        "anio": anio, "filas": filas, "sin_compras": [a for a in acciones if not (sols[a.pk] or mats[a.pk])],
        "total_comprado": sum(f["comprado"] for f in filas), "total_pendiente": sum(f["pendiente"] for f in filas),
        "anios": sorted({anio_actual(), anio_actual() - 1, anio}, reverse=True),
    })


# --------------------------------------------------------------------------- importar desde Excel

COLUMNAS = ["Nombre", "Código", "Categoría", "Tipo", "Unidad", "Stock", "Stock mínimo", "Ubicación"]


def _buscar(opciones, texto):
    texto = (texto or "").strip().lower()
    for valor, nombre in opciones:
        if texto and (texto == valor.lower() or nombre.lower().startswith(texto)):
            return valor
    return None


@login_required
def importar(request):
    exigir(puede_registrar(request.user))
    if request.GET.get("plantilla"):
        from openpyxl import Workbook

        from .propiedad import marcar_xlsx

        libro = Workbook()
        hoja = libro.active
        hoja.title = "Materiales"
        hoja.append(COLUMNAS)
        hoja.append(["Resma papel carta", "OF-001", "Oficina y papelería", "Consumible", "resma", 40, 10, "Bodega"])
        hoja.append(["Notebook", "TEC-014", "Tecnología", "Devolutivo", "unidad", 12, 2, "Sala de enlaces"])
        for col, ancho in zip("ABCDEFGH", (34, 12, 22, 14, 12, 8, 12, 20)):
            hoja.column_dimensions[col].width = ancho
        marcar_xlsx(libro)
        return _xlsx(libro, "plantilla-inventario.xlsx")
    resultado = None
    if request.method == "POST" and request.FILES.get("archivo"):
        from openpyxl import load_workbook

        try:
            hoja = load_workbook(request.FILES["archivo"], read_only=True, data_only=True).active
            filas = list(hoja.iter_rows(values_only=True))
        except Exception:
            messages.error(request, "No se pudo leer el archivo. Use la plantilla en formato .xlsx.")
            return redirect(request.path)
        creados = actualizados = 0
        errores = []
        enc = [str(c or "").strip().lower() for c in (filas[0] if filas else [])]
        idx = {c: enc.index(c.lower()) if c.lower() in enc else None for c in COLUMNAS}
        if idx["Nombre"] is None:
            messages.error(request, "Falta la columna «Nombre». Use la plantilla.")
            return redirect(request.path)

        def val(fila, col):
            i = idx[col]
            return fila[i] if i is not None and i < len(fila) else None

        for n, fila in enumerate(filas[1:], start=2):
            nombre = str(val(fila, "Nombre") or "").strip()
            if not nombre:
                continue
            try:
                stock = int(val(fila, "Stock") or 0)
                minimo = int(val(fila, "Stock mínimo") or 0)
                if stock < 0 or minimo < 0:
                    raise ValueError
            except (TypeError, ValueError):
                errores.append(f"Fila {n}: stock o stock mínimo no es un número entero positivo.")
                continue
            codigo = str(val(fila, "Código") or "").strip()[:40]
            existente = (Material.objects.filter(codigo=codigo).first() if codigo else None) \
                or Material.objects.filter(nombre__iexact=nombre).first()
            m = existente or Material(nombre=nombre[:150])
            m.codigo = codigo or m.codigo
            m.categoria = _buscar(Material.Categoria.choices, val(fila, "Categoría")) or m.categoria
            m.tipo = _buscar(Material.Tipo.choices, val(fila, "Tipo")) or m.tipo
            m.unidad = str(val(fila, "Unidad") or m.unidad).strip()[:30]
            m.stock_minimo = minimo
            m.ubicacion = str(val(fila, "Ubicación") or m.ubicacion).strip()[:120]
            m.save()
            if existente:
                actualizados += 1
                diferencia = stock - m.stock
                if diferencia:
                    tipo = T.ENTRADA if diferencia > 0 else T.BAJA
                    registrar_movimiento(m, tipo, abs(diferencia), request.user, motivo="Ajuste por planilla Excel")
            else:
                creados += 1
                if stock:
                    registrar_movimiento(m, T.ENTRADA, stock, request.user, motivo="Stock inicial (planilla Excel)")
        resultado = {"creados": creados, "actualizados": actualizados, "errores": errores}
    return render(request, "academico/inventario_importar.html", {"resultado": resultado, "columnas": COLUMNAS})


# --------------------------------------------------------------------------- Excel y PDF

def _xlsx(libro, nombre):
    from io import BytesIO
    salida = BytesIO()
    libro.save(salida)
    r = HttpResponse(salida.getvalue(), content_type=XLSX)
    r["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return r


def _pdf_respuesta(contenido, nombre):
    r = HttpResponse(contenido, content_type="application/pdf")
    r["Content-Disposition"] = f'inline; filename="{nombre}"'
    return r


def _excel():
    from openpyxl import Workbook

    from .exportacion import _xl_encabezado, _xl_titulo
    from .propiedad import marcar_xlsx

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Inventario"
    _xl_titulo(hoja, "Inventario de materiales", f"Al {timezone.localdate():%d-%m-%Y}")
    _xl_encabezado(hoja, 5, ["Código", "Material", "Categoría", "Tipo", "Unidad", "Stock", "Stock mínimo",
                             "Prestado", "Ubicación", "Acción PME", "Estado"])
    prestado = defaultdict(int)
    for mid, cant in MovimientoInventario.objects.filter(tipo=T.PRESTAMO, devuelto_en__isnull=True) \
            .values_list("material_id", "cantidad"):
        prestado[mid] += cant
    for m in Material.objects.filter(activo=True).select_related("accion_pme"):
        hoja.append([m.codigo, m.nombre, m.get_categoria_display(), m.get_tipo_display().split(" (")[0], m.unidad,
                     m.stock, m.stock_minimo, prestado.get(m.pk, 0), m.ubicacion, str(m.accion_pme or ""),
                     "Agotado" if m.agotado else "Bajo el mínimo" if m.bajo_minimo else "OK"])
    for col, ancho in zip("ABCDEFGHIJK", (12, 34, 22, 12, 10, 8, 12, 10, 20, 34, 14)):
        hoja.column_dimensions[col].width = ancho
    p = libro.create_sheet("Préstamos y entregas")
    p.append(["Fecha", "Tipo", "Material", "Cantidad", "Entregado a", "Motivo", "Devolver el", "Devuelto el",
              "Registrado por"])
    for mv in MovimientoInventario.objects.filter(tipo__in=(T.PRESTAMO, T.ENTREGA)) \
            .select_related("material", "funcionario", "curso__nivel", "registrado_por"):
        p.append([mv.fecha, mv.get_tipo_display().split(" (")[0], mv.material.nombre, mv.cantidad, mv.receptor,
                  mv.motivo, mv.devolver_el, mv.devuelto_en,
                  mv.registrado_por.get_full_name() if mv.registrado_por else ""])
    for col, ancho in zip("ABCDEFGHI", (11, 10, 30, 9, 34, 30, 12, 12, 24)):
        p.column_dimensions[col].width = ancho
    s = libro.create_sheet("Solicitudes y compras")
    s.append(["Fecha", "Material", "Cantidad", "Estado", "Acción PME", "Monto estimado", "Proveedor", "Documento",
              "Monto pagado", "Solicitado por"])
    for x in SolicitudCompra.objects.select_related("material", "accion_pme", "solicitado_por"):
        s.append([x.solicitado_en, x.descripcion, x.cantidad, x.get_estado_display(), str(x.accion_pme or ""),
                  x.monto_estimado, x.proveedor, x.documento, x.monto,
                  x.solicitado_por.get_full_name() if x.solicitado_por else ""])
    for col, ancho in zip("ABCDEFGHIJ", (11, 30, 9, 16, 34, 14, 22, 16, 14, 24)):
        s.column_dimensions[col].width = ancho
    marcar_xlsx(libro)
    return _xlsx(libro, f"inventario-{timezone.localdate():%Y-%m-%d}.xlsx")


def pdf_inventario():
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

    from .exportacion import (E_CELDA, E_CELDA_C, E_NORMAL, GRIS_FONDO, GRIS_LINEA, _construir_pdf, _firmas,
                              _membrete)

    hoy = timezone.localdate()
    historia = _membrete("Inventario de materiales", f"Al {hoy:%d-%m-%Y}", decreto=False)
    materiales = list(Material.objects.filter(activo=True))
    bajo = sum(1 for m in materiales if m.bajo_minimo)
    abiertos = list(MovimientoInventario.objects.filter(tipo=T.PRESTAMO, devuelto_en__isnull=True)
                    .select_related("material", "funcionario", "curso__nivel"))
    historia += [Paragraph(f"<b>{len(materiales)}</b> materiales activos · <b>{bajo}</b> en el stock mínimo o bajo él · "
                           f"<b>{len(abiertos)}</b> préstamos sin devolver.", E_NORMAL), Spacer(1, 8)]
    rojo = colors.HexColor("#C00000")
    datos = [[Paragraph(f"<b>{t}</b>", E_CELDA_C) for t in
              ("Código", "Material", "Categoría", "Tipo", "Ubicación", "Stock", "Mínimo", "Estado")]]
    estilo = [("GRID", (0, 0), (-1, -1), 0.5, GRIS_LINEA), ("BACKGROUND", (0, 0), (-1, 0), GRIS_FONDO),
              ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
    for i, m in enumerate(materiales, 1):
        estado = "Agotado" if m.agotado else "Bajo el mínimo" if m.bajo_minimo else "OK"
        datos.append([Paragraph(escape(m.codigo or "—"), E_CELDA), Paragraph(escape(m.nombre), E_CELDA),
                      Paragraph(escape(m.get_categoria_display()), E_CELDA),
                      Paragraph(m.get_tipo_display().split(" (")[0], E_CELDA), Paragraph(escape(m.ubicacion or "—"), E_CELDA),
                      Paragraph(f"{m.stock} {escape(m.unidad)}", E_CELDA_C), Paragraph(str(m.stock_minimo), E_CELDA_C),
                      Paragraph(estado, E_CELDA_C)])
        if m.bajo_minimo:
            estilo.append(("TEXTCOLOR", (7, i), (7, i), rojo))
    if len(datos) == 1:
        datos.append([Paragraph("No hay materiales registrados.", E_CELDA)] + [""] * 7)
        estilo.append(("SPAN", (0, 1), (-1, 1)))
    t = Table(datos, colWidths=[1.8 * cm, 4.6 * cm, 2.6 * cm, 1.9 * cm, 2.4 * cm, 1.6 * cm, 1.3 * cm, 1.8 * cm],
              repeatRows=1)
    t.setStyle(TableStyle(estilo))
    historia.append(t)
    if abiertos:
        historia += [Spacer(1, 14), Paragraph("<b>Préstamos pendientes de devolución</b>", E_NORMAL), Spacer(1, 4)]
        datos = [[Paragraph(f"<b>{x}</b>", E_CELDA_C) for x in ("Fecha", "Material", "Cant.", "Prestado a", "Devolver el")]]
        estilo = [("GRID", (0, 0), (-1, -1), 0.5, GRIS_LINEA), ("BACKGROUND", (0, 0), (-1, 0), GRIS_FONDO)]
        for i, p in enumerate(abiertos, 1):
            datos.append([Paragraph(f"{p.fecha:%d-%m-%Y}", E_CELDA_C), Paragraph(escape(p.material.nombre), E_CELDA),
                          Paragraph(str(p.cantidad), E_CELDA_C), Paragraph(escape(p.receptor), E_CELDA),
                          Paragraph(f"{p.devolver_el:%d-%m-%Y}" if p.devolver_el else "—", E_CELDA_C)])
            if p.vencido:
                estilo.append(("TEXTCOLOR", (4, i), (4, i), rojo))
        t = Table(datos, colWidths=[2 * cm, 5.5 * cm, 1.3 * cm, 6 * cm, 2.2 * cm], repeatRows=1)
        t.setStyle(TableStyle(estilo))
        historia.append(t)
    historia += _firmas(["Encargado(a) de inventario", "Director(a)"], espacio=45)
    return _construir_pdf(historia, titulo="Inventario de materiales", interno=True)


def pdf_comprobante(mov):
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, Spacer

    from .exportacion import E_MINI, E_NORMAL, _construir_pdf, _firmas, _membrete, _tabla_datos

    prestamo = mov.tipo == T.PRESTAMO
    titulo = "Comprobante de préstamo de material" if prestamo else "Comprobante de entrega de material"
    historia = _membrete(titulo, f"N° {mov.pk:05d}", decreto=False)
    m = mov.material
    filas = [("Material", escape(m.nombre), "Código", escape(m.codigo or "—")),
             ("Cantidad", f"{mov.cantidad} {escape(m.unidad)}", "Fecha", f"{mov.fecha:%d-%m-%Y}"),
             ("Entregado a", escape(mov.receptor or "—"), "Motivo o uso", escape(mov.motivo or "—"))]
    if prestamo:
        filas.append(("Devolver a más tardar", f"{mov.devolver_el:%d-%m-%Y}" if mov.devolver_el else "—",
                      "Devuelto el", f"{mov.devuelto_en:%d-%m-%Y}" if mov.devuelto_en else "________________"))
    historia += [_tabla_datos(filas, [3.2 * cm, 5.3 * cm, 3.2 * cm, 5.3 * cm]), Spacer(1, 12)]
    texto = ("Quien recibe declara recibir el material en buen estado y se compromete a devolverlo en la fecha "
             "indicada, en las mismas condiciones, respondiendo por su pérdida o daño por mal uso."
             if prestamo else "Quien recibe declara recibir conforme el material indicado.")
    historia += [Paragraph(texto, E_NORMAL), Spacer(1, 4),
                 Paragraph("Este comprobante queda registrado en el inventario del establecimiento.", E_MINI)]
    historia += _firmas(["Recibe conforme", "Encargado(a) de inventario"], espacio=55)
    return _construir_pdf(historia, titulo=titulo, interno=True)
