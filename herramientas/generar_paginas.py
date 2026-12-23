#!/usr/bin/env python3
"""Genera una página por nota en n/<id>/index.html con la nota completa (para Google)
y la tarjeta con foto, título y bajada (para X, WhatsApp y Facebook). También arma
sitemap.xml y robots.txt para que Google encuentre todas las notas.
No toca la portada ni ningún otro archivo del sitio.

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


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
RE_VIDEO = re.compile(r"^\[video-youtube:\s*([A-Za-z0-9_-]{11})(?:\s*\|\s*([^|\]]+?))?(?:\s*\|\s*([^\]]+?))?\s*\]$")
ISOTIPO = ('<svg viewBox="0 0 64 64" aria-hidden="true"><defs><clipPath id="r"><rect width="64" height="64" rx="14"/></clipPath></defs>'
           '<g clip-path="url(#r)"><rect width="32" height="64" fill="#1f5fbf"/><rect x="32" width="32" height="64" fill="#c62f2f"/></g>'
           '<rect x="13" y="17" width="38" height="6" rx="3" fill="#fff"/><rect x="13" y="29" width="30" height="6" rx="3" fill="#fff"/>'
           '<rect x="13" y="41" width="20" height="6" rx="3" fill="#fff"/></svg>')
ANALYTICS = ("<script type='module' src='https://static.cloudflareinsights.com/beacon.min.js' "
             "data-cf-beacon='{\"token\": \"be354e57230547288ff11411b76c6ecf\"}'></script>")
# Botón "Copiar enlace".
SCRIPT_MG = r"""<script>
(function(){var c=document.querySelector('.mg-copiar');if(c)c.addEventListener('click',function(){if(navigator.clipboard)navigator.clipboard.writeText(location.origin+location.pathname);c.textContent='¡Copiado!'});})();
</script>"""
TODAS = []  # todas las notas válidas, para "Seguí leyendo"


def slug(s):
    import unicodedata
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def fecha_larga(f):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", f or "")
    if not m:
        return ""
    return f"{int(m.group(3))} de {MESES[int(m.group(2)) - 1]} de {m.group(1)}"


def foto_principal(n):
    fotos = n.get("fotos") or []
    return next((x for x in fotos if not x.get("vertical")), None) or (fotos[0] if fotos else None)


def figura(f, e, carga="lazy"):
    if not f or not f.get("src"):
        return ""
    cred = f' <span>{e(f.get("cred"))}</span>' if f.get("cred") else ""
    return (f'<figure><img src="{e(absoluta(f["src"]))}" alt="{e(f.get("epi"))}" loading="{carga}">'
            f'<figcaption>{e(f.get("epi"))}{cred}</figcaption></figure>')


def en_30_html(n, e):
    raw = n.get("en_30_segundos")
    if isinstance(raw, list):
        items = [str(x).strip() for x in raw if str(x or "").strip()]
    elif isinstance(raw, str) and raw.strip():
        items = [raw.strip()]
    else:
        items = []
    if not items:
        return ""
    if len(items) == 1:
        cuerpo = f"<p>{e(items[0])}</p>"
    else:
        cuerpo = "<ul>" + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul>"
    return f'<aside class="np-30" aria-label="En 30 segundos"><div class="np-30-t">EN 30 SEGUNDOS</div>{cuerpo}</aside>'


def cuerpo_html(n, principal, e):
    """El texto de la nota en HTML: párrafos, subtítulos (## ), listas (- ), fotos ([[foto:N]]) y videos."""
    fotos = n.get("fotos") or []
    salida = []
    for bloque in re.split(r"\n\s*\n", n.get("texto") or ""):
        x = bloque.strip()
        if not x:
            continue
        m = re.match(r"^\[\[foto:(\d+)\]\]$", x)
        if m:
            i = int(m.group(1))
            if i < len(fotos) and fotos[i] is not principal:
                salida.append(figura(fotos[i], e))
            continue
        v = RE_VIDEO.match(x)
        if v:
            tit = (v.group(2) or "Ver el video").strip()
            salida.append(f'<p class="np-video"><a href="https://www.youtube.com/watch?v={v.group(1)}" target="_blank" rel="noopener">▶ {e(tit)}</a></p>')
            continue
        if x.startswith("## "):
            salida.append(f"<h2>{e(x[3:])}</h2>")
            continue
        lineas = x.split("\n")
        if all(l.strip().startswith("- ") for l in lineas):
            salida.append("<ul>" + "".join(f"<li>{e(l.strip()[2:])}</li>" for l in lineas) + "</ul>")
            continue
        salida.append(f"<p>{e(x)}</p>")
    return "\n".join(salida)


def seguir_leyendo(n, e):
    # Solo notas anteriores a esta: así, cuando se publica una nota nueva, las páginas viejas no cambian.
    clave = (n.get("f", ""), n["id"])
    otras = [x for x in TODAS if x["id"] != n["id"] and (x.get("f", ""), x["id"]) < clave] or \
            [x for x in TODAS if x["id"] != n["id"]]
    mismo = [x for x in otras if x.get("p") == n.get("p")]
    resto = [x for x in otras if x.get("p") != n.get("p")]
    orden = lambda l: sorted(l, key=lambda x: x.get("f", ""), reverse=True)
    elegidas = (orden(mismo)[:2] + orden(resto))[:3]
    if not elegidas:
        return ""
    def mini(x):
        f = foto_principal(x)
        img = f'<img src="{e(absoluta(f["src"]))}" alt="" loading="lazy">' if f and f.get("src") else ""
        return f'<a class="np-mini" href="/n/{e(x["id"])}/">{img}<span class="np-k">{e(x.get("p"))}</span><b>{e(x.get("titulo"))}</b></a>'
    return f'<section class="np-mas"><h3>Seguí leyendo</h3><div class="np-mas-g">{"".join(mini(x) for x in elegidas)}</div></section>'


def pagina(n, viejo=None):
    e = lambda s: html.escape(s or "", quote=True)
    nid = n["id"]
    titulo = n.get("titulo", "").strip()
    desc = recortar(n.get("bajada", ""), 200)
    img = foto(n)
    card = tarjeta(n, viejo)
    url = f"{SITIO}/n/{nid}/"
    pais = n.get("p", "")
    principal = foto_principal(n)
    seccion = (n.get("seccion") or "").replace(pais + " · ", "") if n.get("seccion") and n.get("seccion") != pais else ""
    palabras = len(re.sub(r"\[\[foto:\d+\]\]", "", n.get("texto") or "").split())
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
    datos = {
        "@context": "https://schema.org", "@type": "NewsArticle",
        "headline": titulo[:110], "description": desc, "inLanguage": "es",
        "mainEntityOfPage": url, "articleSection": pais,
        "author": {"@type": "Organization", "name": n.get("autor") or "Redacción Política Resumida", "url": SITIO},
        "publisher": {"@type": "Organization", "name": "Política Resumida", "url": SITIO},
    }
    if n.get("f"):
        datos["datePublished"] = datos["dateModified"] = n["f"]
    if img:
        datos["image"] = [img]
    migas = f'<a href="/">Portada</a> › <a href="/#{slug(pais)}">{e(pais)}</a>' + (f" › {e(seccion)}" if seccion else "")
    ld = json.dumps(datos, ensure_ascii=False).replace("</", "<\\/")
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
{img_tags}<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,400;8..60,700;8..60,800&family=Libre+Franklin:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/recursos/nota.css">
<script type="application/ld+json">{ld}</script>
</head>
<body>
<header class="w"><a class="cab" href="/" aria-label="Política Resumida, ir a la portada"><b>Política Resumida</b><span class="bar" aria-hidden="true"></span>{ISOTIPO}</a></header>
<main class="w">
<article class="np">
<div class="np-migas">{migas}</div>
<h1 class="np-t">{e(titulo)}</h1>
{f'<p class="np-b">{e(n.get("bajada"))}</p>' if n.get("bajada") else ''}
<div class="np-meta"><span class="np-autor">{('Por ' + e(n['autor'])) if n.get('autor') else 'Redacción Política Resumida'}</span><span class="np-f"><time datetime="{e(n.get('f', ''))}">{fecha_larga(n.get('f'))}</time> · {max(1, round(palabras / 220))} min de lectura</span></div>
{figura(principal, e, "eager")}
<div class="np-cuerpo">
{en_30_html(n, e)}
{cuerpo_html(n, principal, e)}
</div>
<div class="mg-pie"><button type="button" class="mg-copiar">Copiar enlace</button></div>
<p class="np-tags"><a href="/#{slug(pais)}">Más de {e(pais)}</a></p>
</article>
{seguir_leyendo(n, e)}
<p class="portada"><a href="/">Ver la portada completa</a></p>
</main>
<footer class="w">Política Resumida publica notas de su propia redacción sobre la política de cada país.
<div class="pie-enlaces"><a href="/quienes-somos/">Quiénes somos</a> · Contacto: <a href="mailto:contacto@politicaresumida.com">contacto@politicaresumida.com</a> · <a href="https://www.instagram.com/politicaresumidaok/" target="_blank" rel="noopener">Instagram</a></div></footer>
{SCRIPT_MG}
{ANALYTICS}
</body>
</html>
"""


def mapa_del_sitio(notas):
    """sitemap.xml con la portada, /ig y todas las notas; robots.txt que lo anuncia."""
    filas = [f"<url><loc>{SITIO}/</loc><changefreq>hourly</changefreq></url>",
             f"<url><loc>{SITIO}/quienes-somos/</loc></url>"]
    for n in sorted(notas, key=lambda x: x.get("f", ""), reverse=True):
        lm = f"<lastmod>{n['f'][:10]}</lastmod>" if re.match(r"^\d{4}-\d{2}-\d{2}", n.get("f", "")) else ""
        filas.append(f"<url><loc>{SITIO}/n/{n['id']}/</loc>{lm}</url>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           + "\n".join(filas) + "\n</urlset>\n")
    robots = f"User-agent: *\nAllow: /\n\nSitemap: {SITIO}/sitemap.xml\n"
    for nombre, contenido in (("sitemap.xml", xml), ("robots.txt", robots)):
        ruta = os.path.join(RAIZ, nombre)
        viejo = open(ruta, encoding="utf-8").read() if os.path.exists(ruta) else None
        if viejo != contenido:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(contenido)


def datos_livianos(validas):
    """datos/livianas.json: todas las notas SIN el texto (~0,5 MB en vez de 3 MB). La portada lo carga primero
    para aparecer rápido en el navegador de Instagram; el texto completo llega después. Se rehace en cada corrida."""
    livianas = [{k: v for k, v in n.items() if k != "texto"} for n in validas]
    texto = json.dumps(livianas, ensure_ascii=False, separators=(",", ":"))
    os.makedirs(os.path.join(RAIZ, "datos"), exist_ok=True)
    ruta = os.path.join(RAIZ, "datos", "livianas.json")
    if not os.path.exists(ruta) or open(ruta, encoding="utf-8").read() != texto:
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)


def datos_ig(validas):
    """Archivo liviano para la página /ig (la que se abre desde Instagram): ~30 KB en vez de los 3 MB de propias.json,
    servido desde el propio dominio. Incluye las notas más nuevas, las que Roger publicó en Instagram y la apertura."""
    def bajar(nombre, vacio):
        try:
            with urllib.request.urlopen(BASE + nombre, timeout=30) as r:
                return json.load(r)
        except Exception:
            return vacio
    ig = bajar("instagram/publicadas.json", [])
    ig = ig if isinstance(ig, list) else ig.get("publicadas", [])
    portada = bajar("portada.json", {})
    orden = sorted(validas, key=lambda n: n.get("f") or "", reverse=True)
    elegidas = [n["id"] for n in orden[:40]]
    recientes = sorted(ig, key=lambda x: str(x.get("fecha") or ""), reverse=True)[:60]
    for x in recientes:
        notas_x = x.get("nota")
        elegidas += notas_x if isinstance(notas_x, list) else [notas_x]
    if isinstance(portada, dict) and isinstance(portada.get("apertura"), str):
        elegidas.append(portada["apertura"])
    por_id = {n["id"]: n for n in validas}
    vistas, salida = set(), []
    for i in elegidas:
        if i in por_id and i not in vistas:
            vistas.add(i)
            n = por_id[i]
            fotos = [{"src": f.get("src"), "vertical": bool(f.get("vertical"))} for f in (n.get("fotos") or [])[:3] if f.get("src")]
            salida.append({"id": i, "p": n.get("p", ""), "f": n.get("f", ""), "titulo": n.get("titulo", ""), "fotos": fotos})
    datos = {"notas": salida, "publicadas": recientes,
             "apertura": portada.get("apertura") if isinstance(portada, dict) else None}
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    ruta = os.path.join(RAIZ, "ig", "datos.json")
    if not os.path.exists(ruta) or open(ruta, encoding="utf-8").read() != texto:
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)


def main():
    origen = sys.argv[1] if len(sys.argv) > 1 else BASE + "propias.json"
    datos = cargar(origen)
    notas = datos if isinstance(datos, list) else datos.get("notas", [])
    validas = [n for n in notas if ID_VALIDO.match(str(n.get("id", ""))) and n.get("titulo")]
    if not validas:
        sys.exit("No hay notas válidas: no se cambia nada.")
    TODAS[:] = validas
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
    mapa_del_sitio(validas)
    datos_ig(validas)
    datos_livianos(validas)
    print(f"{len(ids)} páginas de notas al día.")


if __name__ == "__main__":
    main()
