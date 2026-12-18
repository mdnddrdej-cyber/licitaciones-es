# Licitaciones federales en español

Script de Python que arma un resumen semanal, en español, de las licitaciones federales de EE. UU. publicadas en [SAM.gov](https://sam.gov) para un rubro, por ejemplo limpieza o jardinería.

Para cada licitación muestra:
- qué es
- quién compra
- dónde es el trabajo
- la fecha límite y cuántos días quedan
- quién puede ofertar (abierta a todos, solo pequeñas empresas, veteranos, etc.)

Quita las ya adjudicadas, las vencidas y las repetidas, y ordena por fecha límite. El resumen sale en HTML, listo para enviar por correo, y en Markdown.

## Uso

1. Pide tu clave gratis de la API en SAM.gov (Account Details → API Key).
2. Crea un archivo `.env` en esta carpeta con una línea: `SAM_API_KEY=tu_clave`.
3. Ejecuta:

```
python licitaciones.py                       # últimos 7 días, limpieza y jardinería
python licitaciones.py --dias 14
python licitaciones.py --naics 238220 238320 # plomería y pintura
```

El resultado queda en `salida/`. No hace falta instalar nada aparte de Python 3.10 o más nuevo.

Las claves personales de SAM.gov permiten pocos pedidos por día. Por eso el script hace un solo pedido por rubro y guarda la respuesta en `salida/cache` para reutilizarla ese mismo día.

## Pruebas

```
python -m unittest test_licitaciones
```
