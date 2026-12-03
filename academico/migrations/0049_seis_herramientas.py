"""Divide el antiguo módulo «curricular» en las herramientas libro, notas, pie y utp.

Los establecimientos y sostenedores que lo tenían activo quedan con las cuatro, de modo que nadie pierde acceso.
"""
from django.db import migrations

NUEVOS = ["libro", "notas", "pie", "utp"]


def _dividir(lista):
    lista = list(lista or [])
    if "curricular" not in lista:
        return lista, False
    i = lista.index("curricular")
    resto = [m for m in lista if m != "curricular"]
    return resto[:i] + [m for m in NUEVOS if m not in resto] + resto[i:], True


def adelante(apps, schema_editor):
    for nombre in ("Establecimiento", "Sostenedor"):
        Modelo = apps.get_model("academico", nombre)
        for obj in Modelo.objects.all():
            campos = []
            obj.modulos, cambio = _dividir(obj.modulos)
            if cambio:
                campos.append("modulos")
            permisos = getattr(obj, "permisos_roles", None)
            if permisos and "curricular" in permisos:
                roles = permisos.pop("curricular")
                for m in NUEVOS:
                    permisos.setdefault(m, roles)
                obj.permisos_roles = permisos
                campos.append("permisos_roles")
            if campos:
                obj.save(update_fields=campos)


def atras(apps, schema_editor):
    for nombre in ("Establecimiento", "Sostenedor"):
        Modelo = apps.get_model("academico", nombre)
        for obj in Modelo.objects.all():
            lista = list(obj.modulos or [])
            if any(m in lista for m in NUEVOS):
                obj.modulos = [m for m in lista if m not in NUEVOS] + ["curricular"]
                obj.save(update_fields=["modulos"])


class Migration(migrations.Migration):
    dependencies = [("academico", "0048_proteccion_datos")]
    operations = [migrations.RunPython(adelante, atras)]
