#!/usr/bin/env python3
"""Genera una página por nota en n/<id>/index.html para que X, WhatsApp y Facebook
muestren la tarjeta con foto, título y bajada. Cada página lleva al lector a la nota
de siempre (/#nota/<id>). No toca la portada ni ningún otro archivo del sitio.

Uso: python3 herramientas/generar_paginas.py [ruta-o-url-de-propias.json]
"""
import html
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request

BASE = "https://raw.githubusercontent.com/ceta10/politicaresumida-notas/main/"
SITIO = "https://politicaresumida.com"
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETA = os.path.join(RAIZ, "n")
ID_VALIDO = re.compile(r"^[a-z0-9-]{1,200}$")
CARDS = BASE + "instagram/x-cards/"  # tarjetas horizontales 1200x630 para fotos verticales


def cargar(origen):
    if re.match(r"^https?://", origen):
        with urllib.request.urlopen(origen, timeout=60) as r:
            return json.load(r)
    with open(origen, encoding="utf-8") as f:
        return json.load(f)


def absoluta(src):
    if not src:
        return ""
    if re.match(r"^https?://", src):
        return src
    return BASE + src.lstrip("/")


def foto(n):
    fotos = n.get("fotos") or []
    f = next((x for x in fotos if not x.get("vertical")), None) or (fotos[0] if fotos else None)
    return absoluta(f.get("src")) if f else ""


def foto_vertical(n):
    fotos = n.get("fotos") or []
    f = next((x for x in fotos if not x.get("vertical")), None) or (fotos[0] if fotos else None)
    return bool(f and f.get("vertical"))


def existe_tarjeta(url):
    """True/False si la tarjeta existe; None si no se pudo saber (error de red, etc.)."""
    try:
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.status == 200
    except urllib.error.HTTPError as e:
        return False if e.code == 404 else None
    except Exception:
        return None


def tarjeta(n, viejo):
    """URL de la tarjeta horizontal si la nota tiene foto vertical y la tarjeta existe.
    Si no se puede comprobar, se conserva lo que ya tenía la página (nunca rompe la generación)."""
    if os.environ.get("SIN_TARJETAS") or not foto_vertical(n):
        return ""
    url = f"{CARDS}{n['id']}.jpg"
    try:
        hay = existe_tarjeta(url)
    except Exception:
        hay = None
    if hay is None:
        hay = bool(viejo) and url in viejo
    return url if hay else ""


def recortar(texto, largo):
    texto = re.sub(r"\s+", " ", texto or "").strip()
    return texto if len(texto) <= largo else texto[: largo - 1].rsplit(" ", 1)[0] + "…"


def pagina(n, viejo=None):
    e = lambda s: html.escape(s or "", quote=True)
    nid = n["id"]
    titulo = n.get("titulo", "").strip()
    desc = recortar(n.get("bajada", ""), 200)
    img = foto(n)
    card = tarjeta(n, viejo)
    url = f"{SITIO}/n/{nid}/"
    destino = f"/#nota/{nid}"
    pais = n.get("p", "")
    if card:
        img_tags = (
            f'<meta property="og:image" content="{e(card)}">\n'
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            f'<meta name="twitter:image" content="{e(card)}">\n'
            f'<meta name="twitter:card" content="summary_large_image">\n'
        )
    else:
        img_tags = (
            f'<meta property="og:image" content="{e(img)}">\n'
            f'<meta name="twitter:image" content="{e(img)}">\n'
            f'<meta name="twitter:card" content="summary_large_image">\n'
            if img
            else '<meta name="twitter:card" content="summary">\n'
        )
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titulo)} | Política Resumida</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(url)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Política Resumida">
<meta property="og:locale" content="es_AR">
<meta property="og:url" content="{e(url)}">
<meta property="og:title" content="{e(titulo)}">
<meta property="og:description" content="{e(desc)}">
<meta property="article:section" content="{e(pais)}">
<meta property="article:published_time" content="{e(n.get('f', ''))}">
<meta name="twitter:site" content="@PoliticaResu">
<meta name="twitter:title" content="{e(titulo)}">
<meta name="twitter:description" content="{e(desc)}">
{img_tags}<script>location.replace({json.dumps(destino)});</script>
<style>body{{font:17px/1.5 Georgia,serif;max-width:620px;margin:40px auto;padding:0 16px;color:#111}}a{{color:#1f5fbf}}</style>
</head>
<body>
<p>{e(pais)}</p>
<h1>{e(titulo)}</h1>
<p>{e(desc)}</p>
<p><a href="{e(destino)}">Leer la nota completa en Política Resumida</a></p>
</body>
</html>
"""


def main():
    origen = sys.argv[1] if len(sys.argv) > 1 else BASE + "propias.json"
    datos = cargar(origen)
    notas = datos if isinstance(datos, list) else datos.get("notas", [])
    validas = [n for n in notas if ID_VALIDO.match(str(n.get("id", ""))) and n.get("titulo")]
    if not validas:
        sys.exit("No hay notas válidas: no se cambia nada.")
    ids = set()
    for n in validas:
        ids.add(n["id"])
        dest = os.path.join(CARPETA, n["id"])
        os.makedirs(dest, exist_ok=True)
        ruta = os.path.join(dest, "index.html")
        viejo = open(ruta, encoding="utf-8").read() if os.path.exists(ruta) else None
        nuevo = pagina(n, viejo)
        if viejo != nuevo:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(nuevo)
    # Borra solo páginas de notas que ya no existen (por ejemplo, una nota despublicada).
    for nombre in os.listdir(CARPETA):
        if nombre not in ids and ID_VALIDO.match(nombre):
            shutil.rmtree(os.path.join(CARPETA, nombre))
    print(f"{len(ids)} páginas de notas al día.")


if __name__ == "__main__":
    main()
