from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from academico.seguridad import restablecer_segundo_factor


class Command(BaseCommand):
    help = ("Quita la verificación en dos pasos de una cuenta (por ejemplo, si el superadministrador perdió su "
            "celular y sus códigos de respaldo). Al ingresar deberá configurarla de nuevo.")

    def add_arguments(self, parser):
        parser.add_argument("usuario")

    def handle(self, *args, **op):
        user = User.objects.filter(username=op["usuario"]).select_related("perfil").first()
        if user is None or not hasattr(user, "perfil"):
            raise CommandError("No existe esa cuenta.")
        restablecer_segundo_factor(user.perfil)
        self.stdout.write(self.style.SUCCESS(f"Verificación en dos pasos restablecida para {user.username}."))
