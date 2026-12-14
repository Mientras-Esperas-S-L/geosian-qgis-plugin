"""Lo que una capa de QGIS se lleva a GreenCityControl además de campos y elementos.

- **Colores** (``estilos``): la simbología de la capa como ``schema.styles`` del LAD, con
  las claves que ofrece el editor de LAD de la web y lee el mapa
  (``ladGeometryStyles.js``, ``getGeometryStyleColors``). Símbolo único: el aspecto de la
  geometría. Por categorías sobre un campo que se sube: además, una regla de color por
  valor. Las reglas que pone el complemento al abrir una capa de GCC, también. Lo demás
  (graduado, otras reglas, por expresión) no se lleva y se dice.
- **Carpeta**: los grupos de la capa en el árbol del proyecto, de fuera hacia dentro.

Pedido por Jose (30/11/2026): al subir sus capas se perdían los colores y las carpetas.
"""

import re
from copy import deepcopy

from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsLayerTreeGroup,
    QgsProject,
    QgsRuleBasedRenderer,
    QgsSingleSymbolRenderer,
    QgsUnitTypes,
    QgsWkbTypes,
)

# Los que admite el servidor (services/crear_capa.py).
MAX_VALORES = 500
MAX_GROSOR = 20
MAX_NIVELES = 10
# Milímetros y puntos a píxeles, a 96 ppp como la web.
_PX = {
    QgsUnitTypes.RenderPixels: 1.0,
    QgsUnitTypes.RenderMillimeters: 96 / 25.4,
    QgsUnitTypes.RenderPoints: 96 / 72,
    QgsUnitTypes.RenderInches: 96.0,
}


def extras(capa, correspondencia):
    """``(datos, avisos)``: lo que se añade al cuerpo de crear o importar la capa.

    ``datos`` puede llevar ``estilos`` y ``carpeta``; sin nada que llevar, vacío.
    """
    datos, avisos = {}, []
    estilos, aviso = estilos_de(capa, correspondencia)
    if estilos:
        datos["estilos"] = estilos
    if aviso:
        avisos.append(aviso)
    ruta = carpeta_de(capa)
    if ruta:
        datos["carpeta"] = ruta
    return datos, avisos


def carpeta_de(capa, raiz=None):
    """Los grupos de la capa en el árbol del proyecto, de fuera hacia dentro, o None."""
    raiz = raiz or QgsProject.instance().layerTreeRoot()
    nodo = raiz.findLayer(capa.id())
    ruta = []
    padre = nodo.parent() if nodo is not None else None
    while isinstance(padre, QgsLayerTreeGroup) and padre is not raiz and padre.parent() is not None:
        if padre.name().strip():
            ruta.insert(0, padre.name().strip()[:255])
        padre = padre.parent()
    return ruta[-MAX_NIVELES:] or None


def estilos_de(capa, correspondencia):
    """``(estilos, aviso)``: ``schema.styles`` sacado del renderizador de la capa."""
    renderizador = capa.renderer()
    familia = QgsWkbTypes.geometryType(capa.wkbType())
    if isinstance(renderizador, QgsSingleSymbolRenderer):
        geometria = _de_simbolo(renderizador.symbol(), familia)
        return ({"geometries": geometria} if geometria else None), None
    if isinstance(renderizador, QgsCategorizedSymbolRenderer):
        return _por_categorias(capa, renderizador, familia, correspondencia)
    if isinstance(renderizador, QgsRuleBasedRenderer):
        hecho = _por_reglas_de_la_web(capa, renderizador, familia, correspondencia)
        if hecho is not None:
            return hecho
    tipo = renderizador.type() if renderizador is not None else "ninguna"
    return None, (f"Los colores de «{capa.name()}» no se llevan (simbología «{tipo}»): solo los de "
                  "símbolo único y por categorías. Se ponen después en la web.")


def _por_categorias(capa, renderizador, familia, correspondencia):
    campo = renderizador.classAttribute()
    if campo not in correspondencia:
        return None, (f"Los colores por categorías de «{capa.name()}» van por «{campo}», que no es un campo "
                      "que se suba: no se llevan. Se ponen después en la web.")
    valores, otros, primero = {}, None, None
    for categoria in renderizador.categories():
        if not categoria.renderState() or categoria.symbol() is None:
            continue
        # Un clon: ``categories()`` da copias, y su símbolo se libera con ellas.
        primero = primero or categoria.symbol().clone()
        valor = categoria.value()
        if valor is None or valor == "" or (hasattr(valor, "isNull") and valor.isNull()):
            # «Todos los demás valores»: el color de lo que no casa.
            otros = _hex(categoria.symbol().color())
            continue
        if isinstance(valor, (list, tuple)):
            # Una categoría con varios valores juntos: cada uno con su color.
            for uno in valor:
                valores[_clave(uno)] = _hex(categoria.symbol().color())
        else:
            valores[_clave(valor)] = _hex(categoria.symbol().color())
    if not valores:
        geometria = _de_simbolo(primero, familia) if primero else None
        return ({"geometries": geometria} if geometria else None), None
    if len(valores) > MAX_VALORES:
        return None, (f"«{capa.name()}» tiene {len(valores)} categorías y caben {MAX_VALORES}: sus colores "
                      "no se llevan. Se ponen después en la web.")
    regla = {"attribute": correspondencia[campo], "allowed_values": valores}
    if otros:
        regla["default"] = otros
    estilos = {"colors": [regla]}
    # El borde y la opacidad, del primer símbolo: en QGIS suelen ser iguales en todos.
    geometria = _de_simbolo(primero, familia, con_relleno=False) if primero else None
    if geometria:
        estilos["geometries"] = geometria
    return estilos, None


# Lo que escribe ``styles.match_expression`` en cada regla de color de la web (``symbology``).
_REGLA_DE_LA_WEB = re.compile(
    r"""^try\(array_to_string\("((?:[^"]|"")+)", ','\), to_string\("(?:[^"]|"")+"\)\) = '((?:[^']|'')*)'(?: AND |$)"""
)


def _por_reglas_de_la_web(capa, renderizador, familia, correspondencia):
    """Las reglas que pone el complemento al abrir una capa coloreada en la web, con los
    colores que tengan ahora. ``None`` si las reglas no son esas (las ha cambiado alguien).

    Al abrir una capa de GCC, sus colores por valor llegan como reglas (``symbology.
    _rules_renderer``), no por categorías: sin esto no se podían retocar y mandar de vuelta.
    """
    from .styles import match_expression

    reglas, otros = [], None
    for regla in renderizador.rootRule().children():
        if regla.children() or regla.symbol() is None:
            return None
        if not regla.active():
            continue
        if regla.isElse():
            otros = regla.symbol().clone()
            continue
        filtro = regla.filterExpression() or ""
        casa = _REGLA_DE_LA_WEB.match(filtro)
        if casa is None:
            return None
        campo, valor = casa.group(1).replace('""', '"'), casa.group(2).replace("''", "'")
        if not filtro.startswith(match_expression(campo, valor)):
            return None
        if campo not in correspondencia:
            return None
        reglas.append((correspondencia[campo], valor, _hex(regla.symbol().color())))
    if not reglas:
        return None
    # Una regla del LAD por atributo, en el orden en que se evalúan; la primera, con el resto.
    colores, por_atributo = [], {}
    for atributo, valor, color in reglas:
        if atributo not in por_atributo:
            por_atributo[atributo] = {"attribute": atributo, "allowed_values": {}}
            colores.append(por_atributo[atributo])
        por_atributo[atributo]["allowed_values"][valor] = color
    if sum(len(r["allowed_values"]) for r in colores) > MAX_VALORES:
        return None, (f"«{capa.name()}» tiene más de {MAX_VALORES} colores por valor: no se llevan. "
                      "Se ponen después en la web.")
    if len(colores) > 1:
        for prioridad, regla in enumerate(colores, start=1):
            regla["priority"] = prioridad
    estilos = {"colors": colores}
    # El aspecto de la geometría, el que ya tiene en la web: el servidor lo sustituye entero, y
    # QGIS no lo pinta todo igual (los colores por valor van siempre a 0,9 de opacidad en la
    # web, la de la capa es solo para «Otros»). Solo cambia lo que se ha tocado de «Otros».
    proveedor = capa.dataProvider()
    esquema = getattr(proveedor, "schema", None) or {}
    tipo = getattr(getattr(proveedor, "layer_uri", None), "geometry_type", None)
    geometrias = deepcopy(((esquema.get("styles") or {}).get("geometries")) or {})
    con_defecto = any(isinstance(r, dict) and r.get("default")
                      for r in ((esquema.get("styles") or {}).get("colors") or []))
    if otros is not None and con_defecto:
        colores[0]["default"] = _hex(otros.color())
    elif otros is not None and tipo:
        _otros_en_la_geometria(geometrias, otros, familia, esquema, tipo)
    if geometrias:
        estilos["geometries"] = geometrias
    return estilos, None


def _otros_en_la_geometria(geometrias, simbolo, familia, esquema, tipo):
    """El color (y en polígonos la opacidad) de «Otros», si no es el que ya pinta la web."""
    from .styles import geometry_default

    try:
        r, g, b, a = geometry_default(esquema, tipo)
    except Exception:
        return
    color = simbolo.color()
    nuevo = _hex(color)
    clave, campo = {QgsWkbTypes.PolygonGeometry: ("polyStyle", "fill-color"),
                    QgsWkbTypes.LineGeometry: ("lineStyle", "color")}.get(familia, ("pointStyle", "fill-color"))
    if nuevo != f"#{r:02x}{g:02x}{b:02x}":
        geometrias.setdefault(clave, {})[campo] = nuevo
    if familia == QgsWkbTypes.PolygonGeometry:
        opacidad = round(max(0.0, min(1.0, simbolo.opacity() * color.alphaF())), 2)
        if abs(opacidad - a / 255) >= 0.01:
            geometrias.setdefault(clave, {})["fill-opacity"] = opacidad


def _de_simbolo(simbolo, familia, con_relleno=True):
    """``styles.geometries`` de un símbolo de QGIS, o None."""
    if simbolo is None:
        return None
    capa = simbolo.symbolLayer(0) if simbolo.symbolLayerCount() else None
    color = simbolo.color()
    if familia == QgsWkbTypes.PolygonGeometry:
        estilo = {}
        if con_relleno:
            estilo["fill-color"] = _hex(color)
        estilo["fill-opacity"] = round(max(0.0, min(1.0, simbolo.opacity() * color.alphaF())), 2)
        if capa is not None and hasattr(capa, "strokeStyle"):
            from qgis.PyQt.QtCore import Qt

            if capa.strokeStyle() == Qt.PenStyle.NoPen:
                estilo["outline"] = False
            else:
                estilo["outline-color"] = _hex(capa.strokeColor())
                grosor = _px(capa.strokeWidth(), capa.strokeWidthUnit())
                if grosor:
                    estilo["outline-width"] = grosor
        return {"polyStyle": estilo}
    if familia == QgsWkbTypes.LineGeometry:
        estilo = {"color": _hex(color)} if con_relleno else {}
        # Un grosor que crece con el zoom es el de la web por omisión: no se manda.
        if capa is not None and hasattr(capa, "width") and not _grosor_variable(capa):
            grosor = _px(capa.width(), capa.widthUnit())
            if grosor:
                estilo["width"] = grosor
        return {"lineStyle": estilo} if estilo else None
    estilo = {"fill-color": _hex(color)} if con_relleno else {}
    if capa is not None and hasattr(capa, "strokeColor"):
        estilo["stroke-color"] = _hex(capa.strokeColor())
    return {"pointStyle": estilo} if estilo else None


def _grosor_variable(capa):
    from qgis.core import QgsSymbolLayer

    return capa.dataDefinedProperties().property(QgsSymbolLayer.PropertyStrokeWidth).isActive()


def _hex(qcolor):
    return f"#{qcolor.red():02x}{qcolor.green():02x}{qcolor.blue():02x}"


def _px(valor, unidad):
    """Un grosor de QGIS en píxeles, entre 1 y el máximo del servidor; None si no se sabe."""
    factor = _PX.get(unidad)
    if factor is None or not valor:
        return None
    return round(max(1.0, min(MAX_GROSOR, valor * factor)), 1)


def _clave(valor):
    """El valor como lo compara la web con las claves de la regla (``String(valor)``)."""
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor)
