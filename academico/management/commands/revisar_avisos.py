"""Revisión de avisos a apoderados: reglas diarias de cada establecimiento y avisos programados vencidos.

Uso: python manage.py revisar_avisos   (por ejemplo, como Cron Job de Render cada 30 minutos)
Propiedad de Javier Álvarez Flores.
"""
from django.core.management.base import BaseCommand

from academico.avisos import procesar_pendientes


class Command(BaseCommand):
    help = "Revisa las alertas de los apoderados y envía los avisos programados que ya vencieron."

    def handle(self, *args, **opciones):
        r = procesar_pendientes()
        self.stdout.write(self.style.SUCCESS(
            f"Establecimientos revisados: {r['revisados']} · mensajes de avisos programados: {r['mensajes']}"))
