# -*- coding: utf-8 -*-
"""Genera el HTML de cada manual. Propiedad de Javier Álvarez Flores."""
import html
import json
import os
import sys

sys.path.insert(0, "/home/user/Pupitre/academico")
import tareas as T  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
from modulos import M  # noqa: E402
from roles import R, SUPERADMIN_PARTES  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(AQUI, "shots_small")
OUT = os.path.join(AQUI, "html")
os.makedirs(OUT, exist_ok=True)
MENUS = json.load(open(os.path.join(AQUI, "menus.json")))
EMBLEMA = "file:///home/user/Pupitre/academico/static/pupitre/emblema.svg"
FECHA = "Diciembre de 2026"  # regenerados el 11-12-2026

NOMBRE_CARGO = {
    "SUPERADMIN": "Superadministrador(a)", "ADMIN_SOSTENEDOR": "Administrador(a) del sostenedor",
    "SOSTENEDOR": "Sostenedor(a)", "ADMIN": "Administrador(a) del establecimiento", "DIRECTOR": "Director(a)",
    "UTP": "Jefe(a) de UTP", "INSPECTOR": "Inspector(a) general", "CONVIVENCIA": "Encargado(a) de convivencia",
    "ORIENTADOR": "Orientador(a)", "DUPLA": "Equipo psicosocial", "PIE": "Coordinador(a) PIE", "SEP": "Encargado(a) SEP",
    "CICLO": "Coordinador(a) de ciclo", "SECRETARIA": "Secretaría", "INVENTARIO": "Encargado(a) de inventario", "PROFESOR": "Profesor(a)",
    "EDUCADORA": "Educador(a) de párvulos",
}

CSS = """
@page { size: Letter; margin: 18mm 16mm 20mm 16mm; }
:root { --azul: #1f3a5f; --acento: #f2b705; --gris: #5b6472; }
* { box-sizing: border-box; }
body { font-family: 'Inter', 'Helvetica Neue', Arial, sans-serif; color: #1d232b; font-size: 10.5pt; line-height: 1.5; margin: 0; }
h1, h2, h3, h4 { color: var(--azul); line-height: 1.25; }
h2.parte { font-size: 20pt; border-bottom: 3px solid var(--acento); padding-bottom: 6px; break-before: page; margin-top: 0; }
h2.cap { font-size: 15pt; margin: 26px 0 8px; padding-top: 4px; border-top: 1px solid #dfe3e8; break-after: avoid; }
h3 { font-size: 12pt; margin: 18px 0 6px; break-after: avoid; }
h4 { font-size: 10.5pt; margin: 12px 0 4px; break-after: avoid; }
p, li { orphans: 3; widows: 3; }
ol, ul { padding-left: 20px; margin: 6px 0; }
li { margin: 2px 0; }
.nota { background: #fff8e1; border-left: 4px solid var(--acento); padding: 7px 11px; margin: 10px 0; font-size: 9.8pt; break-inside: avoid; }
figure { margin: 12px 0 16px; break-inside: avoid; text-align: center; }
figure img { width: 92%; border: 1px solid #cfd5dc; border-radius: 6px; box-shadow: 0 1px 4px rgba(0,0,0,.08); }
figcaption { font-size: 8.8pt; color: var(--gris); margin-top: 4px; }
.portada { height: 235mm; display: flex; flex-direction: column; justify-content: center; break-after: page; }
.portada .marca { display: flex; align-items: center; gap: 12px; color: var(--azul); font-weight: 700; font-size: 18pt; }
.portada .marca img { width: 54px; height: 54px; }
.portada .tipo { margin-top: 70px; text-transform: uppercase; letter-spacing: .12em; font-size: 10pt; color: var(--gris); }
.portada h1 { font-size: 30pt; margin: 8px 0 14px; }
.portada .barra { width: 90px; height: 6px; background: var(--acento); border-radius: 3px; }
.portada .bajada { margin-top: 18px; font-size: 12pt; color: #333; max-width: 150mm; }
.portada .pie { margin-top: auto; font-size: 9.5pt; color: var(--gris); }
.indice { break-after: page; }
.indice ol { columns: 2; column-gap: 24px; font-size: 10pt; }
.indice li { break-inside: avoid; }
.indice a { color: #1d232b; text-decoration: none; }
.indice .partes { list-style: none; padding: 0; columns: 1; }
.indice .partes > li { margin-top: 8px; font-weight: 600; color: var(--azul); }
.indice .partes ol { font-weight: 400; columns: 2; margin-top: 2px; }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 8px 0 14px; }
th, td { border: 1px solid #d5dae0; padding: 4px 6px; text-align: left; vertical-align: top; }
th { background: #eef2f7; color: var(--azul); }
tr { break-inside: avoid; }
.menu-grupo { margin: 3px 0; }
.menu-grupo b { color: var(--azul); }
.caja { border: 1px solid #d5dae0; border-radius: 8px; padding: 10px 14px; margin: 10px 0; break-inside: avoid; }
table.matriz { font-size: 7.4pt; }
table.matriz th.v { writing-mode: vertical-rl; transform: rotate(180deg); white-space: nowrap; height: 105px; padding: 3px 1px; text-align: left; }
table.matriz td.c { text-align: center; width: 22px; padding: 2px; }
table.matriz td.area { background: #f6f8fb; font-weight: 700; color: var(--azul); }
.si { color: #1a7f37; font-weight: 700; }
.ficha-rol { break-inside: avoid-page; }
"""


def e(t):
    return html.escape(t)


def figura(img):
    ruta, pie = img
    return f'<figure><img src="file://{SHOTS}/{ruta}"><figcaption>{e(pie)}</figcaption></figure>'


def seccion_html(clave, num, nivel="cap"):
    s = M[clave]
    imgs = "".join(figura(i) for i in s["imgs"])
    return f'<h2 class="{nivel}" id="s-{clave}">{num}. {e(s["titulo"])}</h2>{s["cuerpo"]}{imgs}'


def tareas_de(rol):
    filas = []
    for area, lista in T.AREAS.items():
        for codigo, nombre, roles, modulo in lista:
            if rol in roles:
                filas.append((area, nombre))
    return filas


def menu_de(r):
    if r.get("menu"):
        return r["menu"]
    usuario = "sostenedor" if r["rol"] == "SOSTENEDOR" else r["usuario"]
    lineas = [x for x in MENUS.get(usuario, []) if not x.startswith("ROL:")]
    if r["rol"] == "SOSTENEDOR":
        lineas = ["Fuera de un establecimiento: Mis establecimientos · Gestión de personal · Planes territoriales · Asistente",
                  "Dentro de un establecimiento:"] + lineas
    return [x.replace("Asistente1", "Asistente").replace("Asistente2", "Asistente").replace("Asistente3", "Asistente")
             .replace("Asistente4", "Asistente").replace("Asistente5", "Asistente").replace("Asistente7", "Asistente")
             .replace("Asistente8", "Asistente").replace(" inactivo", "") for x in lineas]


def menu_html(lineas):
    out = []
    for x in lineas:
        if x.startswith("["):
            g, resto = x[1:].split("] ", 1)
            out.append(f'<div class="menu-grupo"><b>{e(g)}:</b> {e(resto)}</div>')
        else:
            out.append(f'<div class="menu-grupo">{e(x)}</div>')
    return "".join(out)


def ficha_cargo(r, titulo_nivel="cap", num="1", con_tareas=True):
    rutina = "".join(f"<li>{e(x)}</li>" for x in r["rutina"])
    tareas = tareas_de(r["rol"])
    tabla = ""
    if con_tareas and tareas and r["rol"] not in ("PROFESOR", "EDUCADORA"):
        filas = "".join(f"<tr><td>{e(a)}</td><td>{e(n)}</td></tr>" for a, n in tareas)
        tabla = (f"<h4>Tareas habilitadas para su cargo (configuración por defecto)</h4><table><tr><th>Área</th><th>Tarea</th></tr>"
                 f"{filas}</table><p class='nota'>Cada establecimiento puede ajustar estas tareas en «Configuración y permisos › "
                 f"Tareas por cargo». Si ve opciones distintas a las de este manual, es porque su establecimiento las cambió.</p>")
    elif con_tareas and r["rol"] in ("PROFESOR", "EDUCADORA"):  # docentes: por asignatura y jefatura
        tabla = ("<h4>Qué puede ver y hacer</h4><ul><li>Ver y editar las notas de las asignaturas que dicta.</li>"
                 "<li>Planificar, registrar asistencia y firmar sus clases.</li><li>Ver a los estudiantes de sus cursos y registrar anotaciones.</li>"
                 "<li>Consultar protocolos y normativa.</li><li>Como profesor(a) jefe: consultar todas las notas de su curso, emitir sus informes, "
                 "ver datos confidenciales y registrar entrevistas de sus estudiantes, solicitar cambios de datos y completar el informe de avance PIE.</li></ul>")
    return (f'<h2 class="{titulo_nivel}" id="s-cargo">{num}. Su cargo en Pupitre</h2>'
            f'<p>{e(r["intro"])}</p><h4>Su trabajo habitual en la plataforma</h4><ol>{rutina}</ol>'
            f'<h4>Lo que ve en el menú</h4><div class="caja">{menu_html(menu_de(r))}</div>{tabla}')


def documento(titulo_doc, subtitulo, bajada, cuerpo, indice):
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>{e(titulo_doc)}</title>
<style>{CSS}</style></head><body>
<section class="portada">
  <div class="marca"><img src="{EMBLEMA}"> Pupitre</div>
  <div class="tipo">Manual de uso</div>
  <h1>{e(subtitulo)}</h1>
  <div class="barra"></div>
  <p class="bajada">{bajada}</p>
  <div class="pie">{FECHA} · Plataforma de gestión curricular Pupitre<br>Propiedad de Javier Álvarez Flores</div>
</section>
<section class="indice"><h2 style="font-size:15pt">Contenido</h2>{indice}</section>
{cuerpo}
</body></html>"""


def manual_cargo(r):
    secs = r["secciones"]
    cuerpo = ficha_cargo(r)
    indice = '<ol><li><a href="#s-cargo">Su cargo en Pupitre</a></li>'
    for i, clave in enumerate(secs, start=2):
        cuerpo += seccion_html(clave, i)
        indice += f'<li><a href="#s-{clave}">{e(M[clave]["titulo"])}</a></li>'
    indice += "</ol>"
    bajada = e(r["intro"])
    return documento(f"Manual Pupitre · {r['titulo']}", r["titulo"], bajada, cuerpo, indice)


def matriz_html():
    cols = T.CARGOS + [(T.S, "Sostenedor(a)"), (T.AS, "Admin. sostenedor")]
    cab = "".join(f'<th class="v">{e(n)}</th>' for _, n in cols)
    filas = ""
    for area, lista in T.AREAS.items():
        filas += f'<tr><td class="area" colspan="{len(cols) + 1}">{e(area)}</td></tr>'
        for codigo, nombre, roles, modulo in lista:
            celdas = "".join(f'<td class="c">{"<span class=si>✓</span>" if c in roles else ""}</td>' for c, _ in cols)
            filas += f"<tr><td>{e(nombre)}</td>{celdas}</tr>"
    return (f'<table class="matriz"><tr><th>Tarea</th>{cab}</tr>{filas}</table>'
            "<p class='nota'>Esta es la configuración por defecto. El superadministrador(a) la ajusta al editar cada establecimiento "
            "y la administración del establecimiento en «Configuración y permisos». El superadministrador(a) tiene todas las tareas. "
            "Profesores y educadoras trabajan además con sus propias asignaturas y, si son jefes, con su curso, sin necesidad de tareas.</p>")


def cargos_html():
    filas = ""
    for clave, nombre in [("SUPERADMIN", "Superadministrador(a) de la plataforma")] + [(r["rol"], r["titulo"]) for r in R]:
        if clave == "SUPERADMIN":
            desc = "Administra toda la plataforma: sostenedores, establecimientos, módulos y primeras cuentas. Puede entrar a cualquier establecimiento con todas las tareas."
        else:
            desc = next(r["intro"] for r in R if r["titulo"] == nombre)
        filas += f"<tr><td><b>{e(nombre)}</b></td><td>{e(desc)}</td></tr>"
    return f"<table><tr><th style='width:30%'>Cargo</th><th>Qué hace en Pupitre</th></tr>{filas}</table>"


def manual_superadmin():
    cuerpo, indice = "", '<ul class="partes">'
    n = 0
    # Parte 0: niveles y cargos
    cuerpo += '<h2 class="parte" id="p-0">Parte 1. Cómo está organizado Pupitre</h2>'
    cuerpo += ('<p>Pupitre tiene tres niveles de administración: el <b>superadministrador(a)</b> de la plataforma, el <b>sostenedor</b> '
               '(con su administrador(a) de plataforma y su sostenedor(a), que trabajan con todos sus establecimientos) y cada '
               '<b>establecimiento</b> (con su administrador(a) de plataforma, su equipo directivo, sus equipos de apoyo y sus docentes). '
               'Cada cargo ve en el menú solo lo que puede usar, y nadie ve datos de otro establecimiento.</p>'
               '<p>Este manual reúne todo: primero lo que hace usted como superadministrador(a), y luego cada módulo tal como lo usan los '
               'demás cargos, de modo que pueda acompañar y capacitar a cualquier usuario. Al final están la matriz completa de tareas por '
               'cargo y una guía rápida de cada cargo.</p>')
    n += 1
    cuerpo += f'<h2 class="cap" id="s-cargos">{n}. Cargos de la plataforma</h2>{cargos_html()}'
    indice += f'<li>Parte 1. Cómo está organizado Pupitre<ol><li value="1"><a href="#s-cargos">Cargos de la plataforma</a></li></ol></li>'
    for p, (titulo, secs) in enumerate(SUPERADMIN_PARTES, start=2):
        cuerpo += f'<h2 class="parte" id="p-{p}">Parte {p}. {e(titulo)}</h2>'
        indice += f"<li>Parte {p}. {e(titulo)}<ol>"
        for clave in secs:
            n += 1
            cuerpo += seccion_html(clave, n)
            indice += f'<li value="{n}"><a href="#s-{clave}">{e(M[clave]["titulo"])}</a></li>'
        indice += "</ol></li>"
    p = len(SUPERADMIN_PARTES) + 2
    cuerpo += f'<h2 class="parte" id="p-matriz">Parte {p}. Tareas por cargo</h2>'
    n += 1
    cuerpo += f'<h2 class="cap" id="s-matriz">{n}. Matriz de tareas por cargo</h2>{matriz_html()}'
    indice += f'<li>Parte {p}. Tareas por cargo<ol><li value="{n}"><a href="#s-matriz">Matriz de tareas por cargo</a></li></ol></li>'
    p += 1
    cuerpo += f'<h2 class="parte" id="p-guia">Parte {p}. Guía rápida de cada cargo</h2>'
    cuerpo += '<p>Resumen de cada cargo: qué hace, su trabajo habitual y lo que ve en el menú. Cada cargo tiene además su propio manual.</p>'
    indice += f"<li>Parte {p}. Guía rápida de cada cargo<ol>"
    for r in R:
        n += 1
        rutina = "".join(f"<li>{e(x)}</li>" for x in r["rutina"])
        cuerpo += (f'<div class="ficha-rol"><h2 class="cap" id="g-{r["clave"]}">{n}. {e(r["titulo"])}</h2><p>{e(r["intro"])}</p>'
                   f'<h4>Trabajo habitual</h4><ol>{rutina}</ol><h4>Menú</h4><div class="caja">{menu_html(menu_de(r))}</div></div>')
        indice += f'<li value="{n}"><a href="#g-{r["clave"]}">{e(r["titulo"])}</a></li>'
    indice += "</ol></li></ul>"
    bajada = ("Manual completo de la plataforma: administración de sostenedores y establecimientos, todos los módulos y todos "
              "los cargos, desde el sostenedor hasta los docentes de Educación Parvularia, Básica, Media HC y TP, y EPJA.")
    return documento("Manual Pupitre · Superadministrador(a)", "Superadministrador(a) · Manual completo", e(bajada), cuerpo, indice)


if __name__ == "__main__":
    lista = []
    nombre = "00-superadministrador-manual-completo"
    open(os.path.join(OUT, nombre + ".html"), "w").write(manual_superadmin())
    lista.append([nombre, "Superadministrador(a) · Manual completo"])
    for i, r in enumerate(R, start=1):
        nombre = f"{r.get('num', i):02d}-{r['clave']}"  # el 20 es protección de datos (fuentes aparte)
        open(os.path.join(OUT, nombre + ".html"), "w").write(manual_cargo(r))
        lista.append([nombre, r["titulo"]])
    json.dump(lista, open(os.path.join(OUT, "lista.json"), "w"), ensure_ascii=False)
    print(len(lista), "manuales")
