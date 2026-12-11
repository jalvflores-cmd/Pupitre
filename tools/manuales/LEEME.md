# Fuentes de los manuales de Pupitre
Propiedad de Javier Álvarez Flores. Regenerados el 11-12-2026.

1. Servidor de prueba: `DEBUG=true MODO_DEMO=true PUPITRE_SEGUNDO_FACTOR=false python manage.py runserver 8000` con `datos_demo` cargado
   (si alguna cuenta demo no entra con demo1234 o pide cambiar la clave, restablecerla en la base local).
2. `node menus.js` vuelca el menú (con pestañas) de cada usuario demo a menus.json.
3. `node capturas.js [nombre…]` toma las capturas de capturas.json en shots/extra; `node pdfs.js` + pdftoppm para doc-pdf-*.jpg.
4. Reducir a shots_small/extra (1000 px, calidad 60), luego `python3 build.py` y `node pdf.js`.

Textos por módulo en modulos.py; cargo → capítulos en roles.py (el 20, protección de datos, tiene fuentes aparte; el inventario es el 21).
cap.js, crawl.js, extra.js, shots2-4.js y plan*.json son del método antiguo (menú numerado) y ya no se usan: capturas.js los reemplaza.
