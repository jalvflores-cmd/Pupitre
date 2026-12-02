from django.core.management.base import BaseCommand

from academico.models import Establecimiento
from academico.privacidad import anonimizar, candidatos_conservacion, purgar_bitacora
from academico.tenencia import en_establecimiento


class Command(BaseCommand):
    help = ("Aplica la política de conservación: anonimiza los datos no obligatorios de los estudiantes retirados "
            "hace más del plazo configurado y borra la bitácora de más de 24 meses. Use --simular para solo listar.")

    def add_arguments(self, parser):
        parser.add_argument("--simular", action="store_true")

    def handle(self, *args, **op):
        total = 0
        for est in Establecimiento.objects.all():
            with en_establecimiento(est):
                lista = candidatos_conservacion(est)
                for e in lista:
                    self.stdout.write(f"{est.nombre}: {e.nombre_completo} (retiro {e.fecha_retiro:%d-%m-%Y})")
                    if not op["simular"]:
                        anonimizar(e)
                total += len(lista)
        if op["simular"]:
            self.stdout.write(f"{total} estudiante(s) por anonimizar (simulación: no se cambió nada).")
        else:
            borrados = purgar_bitacora()
            self.stdout.write(self.style.SUCCESS(f"{total} estudiante(s) anonimizados; {borrados} registros antiguos "
                                                 "de la bitácora eliminados."))
