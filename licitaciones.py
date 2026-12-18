"""Resumen semanal en español de licitaciones federales de EE. UU. (SAM.gov).

Uso:
    python licitaciones.py                 # últimos 7 días, rubros por defecto
    python licitaciones.py --dias 14
    python licitaciones.py --naics 561720 561730 238220
    python licitaciones.py --sin-cache     # fuerza pedir de nuevo a SAM.gov

La clave va en el archivo .env (SAM_API_KEY=...), que no se sube a GitHub.
Las claves personales de SAM.gov tienen un límite bajo de pedidos por día,
así que cada respuesta se guarda en salida/cache y se reutiliza ese día.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
SALIDA = CARPETA / "salida"
CACHE = SALIDA / "cache"
URL_API = "https://api.sam.gov/opportunities/v2/search"

# Rubros por defecto (código NAICS -> nombre en español).
RUBROS = {
    "561720": "Limpieza de edificios",
    "561730": "Jardinería y paisajismo",
}

# Otros rubros que se pueden pedir con --naics.
RUBROS_CONOCIDOS = {
    **RUBROS,
    "236220": "Construcción comercial",
    "238160": "Techos",
    "238210": "Electricidad",
    "238220": "Plomería, calefacción y aire acondicionado",
    "238320": "Pintura",
    "238990": "Otros trabajos de construcción",
    "561210": "Mantenimiento de instalaciones",
    "561612": "Seguridad y vigilancia",
    "722310": "Servicio de comidas (catering institucional)",
    "722320": "Catering",
}

TIPOS = {
    "Solicitation": "Pedido de ofertas",
    "Combined Synopsis/Solicitation": "Pedido de ofertas (resumen y pedido juntos)",
    "Presolicitation": "Aviso previo (todavía no piden ofertas)",
    "Sources Sought": "Buscan proveedores (sondeo)",
    "Special Notice": "Aviso especial",
    "Sale of Surplus Property": "Venta de bienes sobrantes",
    "Award Notice": "Adjudicada",
    "Justification": "Justificación",
    "Intent to Bundle Requirements (DoD-Funded)": "Intención de agrupar contratos",
}

# Tipos que no sirven para ofertar.
TIPOS_EXCLUIDOS = {"Award Notice", "Justification", "Sale of Surplus Property"}

RESERVAS = {
    "NONE": "Abierta a todas las empresas",
    "SBA":"Solo pequeñas empresas",
    "SBP": "Parte reservada a pequeñas empresas",
    "8A": "Solo empresas del programa 8(a)",
    "8AN": "Solo empresas 8(a), sin competencia",
    "HZC": "Solo empresas HUBZone",
    "HZS": "Solo empresas HUBZone, sin competencia",
    "SDVOSBC": "Solo empresas de veteranos con discapacidad por servicio",
    "SDVOSBS": "Empresa de veterano con discapacidad, sin competencia",
    "WOSB": "Solo empresas de mujeres (WOSB)",
    "WOSBSS": "Empresa de mujer (WOSB), sin competencia",
    "EDWOSB": "Solo empresas de mujeres en desventaja económica (EDWOSB)",
    "EDWOSBSS": "Empresa EDWOSB, sin competencia",
    "VSA": "Solo empresas de veteranos (VA)",
    "VSS": "Empresa de veterano (VA), sin competencia",
    "IEE": "Solo empresas indígenas (Indian Economic Enterprise)",
    "ISBEE": "Solo pequeñas empresas indígenas",
    "BICiv": "Empresas de Buy Indian (civil)",
}


# ---------------------------------------------------------------- utilidades

def leer_clave() -> str:
    archivo = CARPETA / ".env"
    if archivo.exists():
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            if linea.startswith("SAM_API_KEY="):
                return linea.split("=", 1)[1].strip()
    sys.exit("Falta la clave: crea el archivo .env con SAM_API_KEY=tu_clave")


def fecha_sam(d: date) -> str:
    return d.strftime("%m/%d/%Y")


def leer_fecha(texto: str | None) -> datetime | None:
    """Convierte las fechas de SAM.gov (ISO, con o sin zona) a datetime."""
    if not texto:
        return None
    t = texto.strip()
    for formato in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M%z", "%Y-%m-%d"):
        try:
            return datetime.strptime(t, formato)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(t)
    except ValueError:
        return None


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def fecha_bonita(d: datetime | None) -> str:
    if d is None:
        return "sin fecha"
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


# ---------------------------------------------------------------- datos

def pedir_rubro(clave: str, naics: str, desde: date, hasta: date,
                usar_cache: bool) -> list[dict]:
    """Devuelve los avisos de un rubro. Un pedido a la API por rubro y día."""
    CACHE.mkdir(parents=True, exist_ok=True)
    archivo = CACHE / f"{hasta.isoformat()}_{naics}_{(hasta - desde).days}d.json"
    if usar_cache and archivo.exists():
        return json.loads(archivo.read_text(encoding="utf-8")).get("opportunitiesData", [])

    parametros = {
        "api_key": clave,
        "postedFrom": fecha_sam(desde),
        "postedTo": fecha_sam(hasta),
        "ncode": naics,
        "limit": "1000",
        "offset": "0",
    }
    url = URL_API + "?" + urllib.parse.urlencode(parametros)
    pedido = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=60) as r:
            datos = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8", "replace")[:300]
        # Nunca mostrar la URL completa: lleva la clave.
        raise SystemExit(f"SAM.gov respondió {e.code} para el rubro {naics}: {cuerpo}")
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    return datos.get("opportunitiesData", [])


def limpiar(avisos: list[dict], hoy: datetime) -> list[dict]:
    """Quita adjudicadas, vencidas y repetidas; ordena por fecha límite."""
    vistos: set[str] = set()
    utiles = []
    for a in avisos:
        aid = a.get("noticeId") or a.get("solicitationNumber") or a.get("title")
        if aid in vistos:
            continue
        vistos.add(aid)
        if a.get("type") in TIPOS_EXCLUIDOS or a.get("baseType") in TIPOS_EXCLUIDOS:
            continue
        if str(a.get("active", "Yes")).lower() == "no":
            continue
        limite = leer_fecha(a.get("responseDeadLine"))
        if limite is not None:
            comparar = limite if limite.tzinfo else limite.replace(tzinfo=timezone.utc)
            if comparar < hoy:
                continue
        a["_limite"] = limite
        utiles.append(a)
    utiles.sort(key=lambda a: con_zona(a["_limite"]))
    return utiles


def con_zona(d: datetime | None) -> datetime:
    """Fecha comparable: sin fecha va al final; sin zona se toma como UTC."""
    if d is None:
        return datetime(9999, 1, 1, tzinfo=timezone.utc)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def lugar(a: dict) -> str:
    """Lugar del trabajo; si falta, el código postal o la oficina que compra."""
    p = a.get("placeOfPerformance") or {}
    ciudad = ((p.get("city") or {}).get("name") or "").title()
    estado = (p.get("state") or {}).get("code") or ""
    pais = (p.get("country") or {}).get("code") or ""
    texto = ", ".join(x for x in (ciudad, estado) if x)
    if texto:
        if pais and pais != "USA":
            texto += " (fuera de EE. UU.)"
        return texto
    calle = (p.get("streetAddress") or "").strip()
    if calle:
        return calle
    o = a.get("officeAddress") or {}
    oficina = ", ".join(x for x in ((o.get("city") or "").title(), o.get("state") or "") if x)
    cp = p.get("zip") or ""
    if cp and oficina:
        return f"Código postal {cp} (oficina en {oficina})"
    if cp:
        return f"Código postal {cp}"
    if oficina:
        return f"No indicado (oficina en {oficina})"
    return "No indicado"


PALABRAS_MENORES = {"Of", "The", "And", "For", "On", "In", "At", "To"}
SIGLAS = {"Us": "US", "Usa": "USA", "Va": "VA", "Dod": "DoD", "Gsa": "GSA", "Nasa": "NASA",
          "Faa": "FAA", "Usda": "USDA", "Tsa": "TSA", "Nps": "NPS", "Hq": "HQ", "Afb": "AFB",
          "Usace": "USACE", "Navfac": "NAVFAC", "Fema": "FEMA", "Ihs": "IHS", "Nih": "NIH",
          "Noaa": "NOAA", "Ocp": "OCP", "Csa": "CSA", "Usda-Fs": "USDA-FS", "Dept": "Dept.",
          "Svcs": "Services", "Div": "Division"}


def nombre_oficina(texto: str) -> str:
    """'STATE, DEPARTMENT OF' -> 'Department of State'; mayúsculas razonables."""
    t = texto.strip()
    for sufijo in (", DEPARTMENT OF THE", ", DEPARTMENT OF"):
        if t.upper().endswith(sufijo):
            t = sufijo[2:] + " " + t[: -len(sufijo)]
            break
    palabras = []
    for i, p in enumerate(t.title().split()):
        limpio = p.strip("(),")
        if limpio in SIGLAS:
            p = p.replace(limpio, SIGLAS[limpio])
        elif i > 0 and limpio in PALABRAS_MENORES:
            p = p.lower()
        palabras.append(p)
    return " ".join(palabras)


def agencia(a: dict) -> str:
    ruta = a.get("fullParentPathName") or ""
    partes = [nombre_oficina(x) for x in ruta.split(".") if x.strip()]
    if not partes:
        return "No indicada"
    return partes[0] if len(partes) == 1 else f"{partes[0]} ({partes[-1]})"


def resumir(a: dict, hoy: datetime) -> dict:
    limite = a.get("_limite")
    dias = None
    if limite is not None:
        comparar = limite if limite.tzinfo else limite.replace(tzinfo=timezone.utc)
        dias = (comparar - hoy).days
    reserva_cod = a.get("typeOfSetAside") or ""
    reserva = RESERVAS.get(reserva_cod) or (a.get("typeOfSetAsideDescription") or "Abierta a todas las empresas")
    return {
        "titulo": (a.get("title") or "Sin título").strip(),
        "tipo": TIPOS.get(a.get("type") or "", a.get("type") or "Aviso"),
        "agencia": agencia(a),
        "lugar": lugar(a),
        "limite": fecha_bonita(limite),
        "dias": dias,
        "reserva": reserva,
        "numero": a.get("solicitationNumber") or "",
        "enlace": a.get("uiLink") or "",
        "naics": a.get("naicsCode") or "",
    }


# ---------------------------------------------------------------- salida

def texto_dias(dias: int | None) -> str:
    if dias is None:
        return ""
    if dias <= 0:
        return " (vence hoy)"
    if dias == 1:
        return " (queda 1 día)"
    return f" (quedan {dias} días)"


def hacer_markdown(por_rubro: dict[str, list[dict]], desde: date, hasta: date) -> str:
    lineas = [
        f"# Licitaciones federales en español: {fecha_bonita(datetime.combine(desde, datetime.min.time()))}"
        f" al {fecha_bonita(datetime.combine(hasta, datetime.min.time()))}",
        "",
        "Avisos publicados en SAM.gov que todavía aceptan ofertas. "
        "Los títulos quedan en inglés, como los publica el gobierno.",
        "",
    ]
    for naics, items in por_rubro.items():
        nombre = RUBROS_CONOCIDOS.get(naics, f"NAICS {naics}")
        lineas += [f"## {nombre} (NAICS {naics}): {len(items)}", ""]
        if not items:
            lineas += ["No hubo avisos nuevos esta semana.", ""]
        for r in items:
            lineas += [
                f"### {r['titulo']}",
                f"- **Qué es:** {r['tipo']}",
                f"- **Quién compra:** {r['agencia']}",
                f"- **Dónde:** {r['lugar']}",
                f"- **Fecha límite:** {r['limite']}{texto_dias(r['dias'])}",
                f"- **Quién puede ofertar:** {r['reserva']}",
                f"- **Número:** {r['numero']}" if r["numero"] else "",
                f"- [Ver en SAM.gov]({r['enlace']})" if r["enlace"] else "",
                "",
            ]
    return "\n".join(l for l in lineas if l is not None).replace("\n\n\n", "\n\n")


def hacer_html(por_rubro: dict[str, list[dict]], desde: date, hasta: date) -> str:
    e = html.escape
    total = sum(len(v) for v in por_rubro.values())
    partes = [
        "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        "<title>Licitaciones federales en español</title>",
        "<style>body{font-family:Arial,sans-serif;max-width:680px;margin:auto;padding:16px;color:#1f2933}"
        "h1{font-size:22px}h2{font-size:18px;border-bottom:2px solid #d9e2ec;padding-bottom:4px;margin-top:28px}"
        ".aviso{border:1px solid #d9e2ec;border-radius:8px;padding:12px;margin:12px 0}"
        ".aviso h3{font-size:15px;margin:0 0 8px}.dato{margin:2px 0;font-size:14px}"
        ".urgente{color:#b42318;font-weight:bold}a{color:#0b69a3}</style></head><body>",
        f"<h1>Licitaciones federales en español</h1>",
        f"<p>Del {e(fecha_bonita(datetime.combine(desde, datetime.min.time())))} al "
        f"{e(fecha_bonita(datetime.combine(hasta, datetime.min.time())))}: {total} avisos que todavía aceptan ofertas. "
        "Los títulos quedan en inglés, como los publica el gobierno.</p>",
    ]
    for naics, items in por_rubro.items():
        nombre = RUBROS_CONOCIDOS.get(naics, f"NAICS {naics}")
        partes.append(f"<h2>{e(nombre)} ({len(items)})</h2>")
        if not items:
            partes.append("<p>No hubo avisos nuevos esta semana.</p>")
        for r in items:
            urgente = r["dias"] is not None and r["dias"] <= 7
            clase = " class='urgente'" if urgente else ""
            partes.append("<div class='aviso'>")
            partes.append(f"<h3>{e(r['titulo'])}</h3>")
            partes.append(f"<p class='dato'><b>Qué es:</b> {e(r['tipo'])}</p>")
            partes.append(f"<p class='dato'><b>Quién compra:</b> {e(r['agencia'])}</p>")
            partes.append(f"<p class='dato'><b>Dónde:</b> {e(r['lugar'])}</p>")
            partes.append(f"<p class='dato'><b>Fecha límite:</b> <span{clase}>{e(r['limite'] + texto_dias(r['dias']))}</span></p>")
            partes.append(f"<p class='dato'><b>Quién puede ofertar:</b> {e(r['reserva'])}</p>")
            if r["enlace"]:
                partes.append(f"<p class='dato'><a href='{e(r['enlace'])}'>Ver en SAM.gov</a></p>")
            partes.append("</div>")
    partes.append("<p style='font-size:12px;color:#627d98'>Datos de SAM.gov. Revisa siempre el aviso original antes de ofertar.</p>")
    partes.append("</body></html>")
    return "\n".join(partes)


# ---------------------------------------------------------------- principal

def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dias", type=int, default=7, help="días hacia atrás (por defecto 7)")
    p.add_argument("--naics", nargs="+", default=list(RUBROS), help="códigos NAICS de los rubros")
    p.add_argument("--sin-cache", action="store_true", help="no reutilizar respuestas guardadas")
    args = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # acentos bien en la consola de Windows

    clave = leer_clave()
    hasta = date.today()
    desde = hasta - timedelta(days=args.dias)
    ahora = datetime.now(timezone.utc)

    por_rubro: dict[str, list[dict]] = {}
    for naics in args.naics:
        crudos = pedir_rubro(clave, naics, desde, hasta, usar_cache=not args.sin_cache)
        por_rubro[naics] = [resumir(a, ahora) for a in limpiar(crudos, ahora)]
        print(f"{RUBROS_CONOCIDOS.get(naics, naics)}: {len(crudos)} avisos, {len(por_rubro[naics])} útiles")

    SALIDA.mkdir(exist_ok=True)
    base = SALIDA / f"resumen_{hasta.isoformat()}"
    base.with_suffix(".md").write_text(hacer_markdown(por_rubro, desde, hasta), encoding="utf-8")
    base.with_suffix(".html").write_text(hacer_html(por_rubro, desde, hasta), encoding="utf-8")
    print(f"Listo: {base.with_suffix('.html')}")


if __name__ == "__main__":
    main()
