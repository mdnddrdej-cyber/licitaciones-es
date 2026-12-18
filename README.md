# Licitaciones federales en español · US federal bids digest in Spanish

[Español](#español) · [English](#english)

![Ejemplo del resumen / Digest example](docs/ejemplo.png)

## Español

Script de Python que arma un resumen semanal, en español, de las licitaciones federales de EE. UU. publicadas en [SAM.gov](https://sam.gov) para un rubro, por ejemplo limpieza o jardinería.

Muchos dueños de pequeñas empresas hispanas podrían venderle al gobierno, pero SAM.gov está solo en inglés y es difícil de recorrer. Este resumen les muestra lo importante en su idioma.

Para cada licitación muestra:
- qué es
- quién compra
- dónde es el trabajo
- la fecha límite y cuántos días quedan
- quién puede ofertar (abierta a todos, solo pequeñas empresas, veteranos, etc.)

Quita las adjudicadas, las vencidas y las repetidas, y ordena por fecha límite. El resumen sale en HTML, listo para enviar por correo, y en Markdown.

### Uso

1. Pide tu clave gratis de la API en SAM.gov (Account Details → API Key).
2. Crea un archivo `.env` en esta carpeta con una línea: `SAM_API_KEY=tu_clave`.
3. Ejecuta:

```
python licitaciones.py                       # últimos 7 días, limpieza y jardinería
python licitaciones.py --dias 14
python licitaciones.py --naics 238220 238320 # plomería y pintura
```

El resultado queda en `salida/`. Solo necesitas Python 3.10 o más nuevo, sin otras librerías.

Las claves personales de SAM.gov permiten pocos pedidos por día. Por eso el script hace un solo pedido por rubro y guarda la respuesta en `salida/cache` para reutilizarla ese mismo día.

## English

A Python script that builds a weekly digest, in Spanish, of US federal contract opportunities posted on [SAM.gov](https://sam.gov) for a given industry (NAICS code), such as janitorial or landscaping services.

What it does:
- Calls the SAM.gov Get Opportunities API (one request per NAICS code, cached per day to respect the low rate limit of personal API keys).
- Drops awards, expired and duplicate notices, and sorts by response deadline.
- Translates the key fields into plain Spanish: notice type, buying agency, place of performance, deadline with days left, and set-aside eligibility.
- Outputs an email-ready HTML page and a Markdown file.

Tech: Python 3.10+, standard library only (`urllib`, `json`, `argparse`, `html`), unit tests with `unittest`. The API key is read from a local `.env` file and is never committed or printed.

```
python licitaciones.py --dias 7 --naics 561720 561730
python -m unittest test_licitaciones
```

## Pruebas · Tests

```
python -m unittest test_licitaciones
```

Las pruebas usan avisos de ejemplo y no necesitan conexión ni clave. · Tests use sample notices and need no network access or API key.
