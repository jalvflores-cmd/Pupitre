from django.conf import settings

from .models import Establecimiento, Perfil, SolicitudCambio
from .permisos import puede_ver_funcionarios, es_gestion, es_solo_lectura, gestiona_convivencia, puede_editar_contacto, rol_de, ve_todo


def _marca(est):
    """Logo y color institucional configurados por el establecimiento."""
    from zlib import crc32

    color = est.color_principal or ""
    rgb = ", ".join(str(int(color[i:i + 2], 16)) for i in (1, 3, 5)) if len(color) == 7 else ""
    acento = est.color_acento or ""
    texto_acento = ""
    if len(acento) == 7:  # texto oscuro o claro según la luminosidad del acento
        r, g, b = (int(acento[i:i + 2], 16) for i in (1, 3, 5))
        texto_acento = "#1f1a0a" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#ffffff"
    return {"logo_url": f"/logo.png?v={crc32(bytes(est.logo))}" if est.logo else "",
            "portada_url": f"/portada.jpg?v={crc32(bytes(est.portada))}" if est.portada else "",
            "color_institucional": color, "color_institucional_rgb": rgb,
            "color_acento": acento, "color_acento_texto": texto_acento}


def rol(request):
    from .permisos import es_superadmin

    est = getattr(request, "establecimiento", None) or Establecimiento.actual()
    if not request.user.is_authenticated:
        if Establecimiento.objects.count() > 1:  # plataforma con varios colegios: ingreso genérico
            est = Establecimiento(nombre="")
        return {"modo_demo": settings.MODO_DEMO, "establecimiento": est, **_marca(est), **_herramientas(None)}
    superadmin = es_superadmin(request.user)
    perfil = getattr(request.user, "perfil", None)
    de_sostenedor = bool(perfil and perfil.de_sostenedor)
    if superadmin and getattr(request, "establecimiento", None) is None:
        est = Establecimiento(nombre="Plataforma Pupitre")
    elif de_sostenedor and getattr(request, "establecimiento", None) is None:
        est = Establecimiento(nombre=perfil.sostenedor.nombre)
    extra = {"es_superadmin": superadmin, "de_sostenedor": de_sostenedor,
             "nombre_sostenedor": perfil.sostenedor.nombre if de_sostenedor else "",
             **{f"mod_{m}": est.tiene_modulo(m) if est.pk else _ofrecido(m) for m in _MODULOS},
             **_herramientas(est),
             "ve_administrativo": _ve_administrativo(request.user)}
    from .tareas import TAREAS, es_docente, puede

    gestion = es_gestion(request.user)
    t = {c: puede(request.user, c, est if est.pk else None) for c in TAREAS}
    docente = es_docente(request.user)
    if t["solicitudes_resolver"]:
        pendientes = SolicitudCambio.objects.filter(estado=SolicitudCambio.Estado.PENDIENTE).count()
    else:
        pendientes = None
    return {
        **extra,
        "modo_demo": settings.MODO_DEMO,
        "es_gestion": gestion, "t": t, "docente": docente,
        "solicitudes_pendientes": pendientes,
        "es_profesor_jefe": not gestion and request.user.jefaturas.exists(),
        "obs_nuevas": _obs_nuevas(request.user) if docente else 0,
        "ve_todo": ve_todo(request.user),
        "ve_funcionarios": puede_ver_funcionarios(request.user),
        "gestiona_convivencia": gestiona_convivencia(request.user),
        "puede_editar_contacto": puede_editar_contacto(request.user),
        "solo_lectura": es_solo_lectura(request.user),
        "rol_usuario": Perfil.Rol(rol_de(request.user)).label,
        "es_convivencia": rol_de(request.user) == Perfil.Rol.CONVIVENCIA,
        "establecimiento": est, **_marca(est),
        "ve_alertas": _ve_alertas(request.user),
        "ve_paci": _ve_paci(request.user),
        "ve_avisos_apoderados": bool(est.pk) and est.tiene_alguno(("asistente", "notas", "libro", "convivencia"))
                                and _ve_avisos(request.user),
        "ve_epja": bool(est.pk) and t["epja_activar"],
        "respaldos_disponibles": t["respaldos"] and settings.DATABASES["default"]["ENGINE"].endswith("sqlite3"),
        "minutos_sesion": settings.SESSION_COOKIE_AGE // 60,
        "segundo_factor_obligatorio": _exige_2fa(request.user),
        **_asistente(request),
    }


def _obs_nuevas(user):
    """Observaciones de clase compartidas con el docente que aún no abre (globo en el menú)."""
    from .models import ObservacionClase
    return ObservacionClase.objects.filter(docente=user, vista_por_docente_en__isnull=True).exclude(
        estado=ObservacionClase.Estado.BORRADOR).count() or ""


_MODULOS = ("libro", "notas", "convivencia", "protocolos", "pie", "utp", "funcionarios", "asistencia_personal", "sep",
            "revision_pme", "asistente", "inventario")


def _ofrecido(modulo):
    from .herramientas import modulo_permitido
    return modulo_permitido(modulo)


def _herramientas(est):
    """Herramientas activas (h.libro, h.notas, …) y nombre de la edición si la instalación es de una sola."""
    from .herramientas import HERRAMIENTAS, activas, nombre_edicion

    propias = activas(est)
    return {"h": {c: c in propias for c in HERRAMIENTAS},
            "herramientas_activas": [(c, HERRAMIENTAS[c]) for c in propias],
            "edicion": nombre_edicion()}


def _exige_2fa(user):
    from .seguridad import exige_segundo_factor
    return exige_segundo_factor(user)


def _ve_paci(user):
    from .paci import ve_paci
    return ve_paci(user)


def _asistente(request):
    """Avisos del asistente para la campana y el aviso emergente (una vez al día por sesión)."""
    from django.utils import timezone

    from .asistente import avisos_de

    if not hasattr(request, "session"):
        return {}
    est = getattr(request, "establecimiento", None)
    if est is not None and est.pk and not est.tiene_modulo("asistente"):
        return {"asistente_off": True}
    avisos = avisos_de(request)
    hoy = timezone.localdate().isoformat()
    popup = bool(avisos) and request.method == "GET" and request.path != "/asistente/" \
        and not request.path.startswith(("/verificacion/", "/clave/")) \
        and request.session.get("asistente_popup") != hoy
    if popup:
        request.session["asistente_popup"] = hoy
    return {"avisos_asistente": avisos, "n_avisos": len(avisos), "mostrar_popup": popup}


def _ve_alertas(user):
    from .alertas import ve_alertas

    return ve_alertas(user)


def _ve_administrativo(user):
    from .asistencia_personal import puede_ver

    return puede_ver(user)


def _ve_avisos(user):
    from .avisos import ve_avisos
    return ve_avisos(user)
