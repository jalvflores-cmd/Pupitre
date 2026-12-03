"""Prepara el sitio de producción al arrancar: crea la cuenta del superadministrador si aún no existe.

Usa las variables de entorno SUPERADMIN_USUARIO (por defecto «superadmin») y SUPERADMIN_CLAVE. Solo actúa la primera
vez: si ya hay un superadministrador, no cambia nada (la contraseña se cambia desde la plataforma). Así el sitio nunca
queda «sin configurar» a la vista de cualquiera que lo visite primero.
"""
import os

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from academico.models import Perfil


class Command(BaseCommand):
    help = "Crea el superadministrador del sitio de producción (solo la primera vez)."

    def handle(self, *args, **opciones):
        if not getattr(settings, "PRODUCCION", False):
            raise CommandError("Este comando es solo para el sitio de producción (PUPITRE_PRODUCCION=true).")
        if Perfil.objects.filter(rol=Perfil.Rol.SUPERADMIN).exists():
            self.stdout.write("El superadministrador ya existe: no se cambia nada.")
            return
        usuario = os.environ.get("SUPERADMIN_USUARIO", "").strip() or "superadmin"
        clave = os.environ.get("SUPERADMIN_CLAVE", "")
        if not clave:
            raise CommandError("Falta la variable SUPERADMIN_CLAVE: sin ella no se puede crear el superadministrador.")
        if User.objects.filter(username=usuario).exists():
            raise CommandError(f"Ya existe un usuario «{usuario}» que no es superadministrador. Use otro SUPERADMIN_USUARIO.")
        u = User(username=usuario, first_name="Javier", last_name="Álvarez Flores")
        try:
            validate_password(clave, u)
        except ValidationError as e:
            raise CommandError("SUPERADMIN_CLAVE no es segura: " + " ".join(e.messages))
        u.set_password(clave)
        u.save()
        Perfil.objects.create(usuario=u, rol=Perfil.Rol.SUPERADMIN, establecimiento=None)
        self.stdout.write(self.style.SUCCESS(f"Superadministrador «{usuario}» creado."))
