"""Lo que una capa de QGIS se lleva a GreenCityControl además de campos y elementos.

- **Colores** (``estilos``): la simbología de la capa como ``schema.styles`` del LAD, con
  las claves que ofrece el editor de LAD de la web y lee el mapa
  (``ladGeometryStyles.js``, ``getGeometryStyleColors``). Símbolo único: el aspecto de la
  geometría. Por categorías sobre un campo que se sube: además, una regla de color por
  valor. Lo demás (graduado, por reglas, por expresión) no se lleva y se dice.
- **Carpeta**: los grupos de la capa en el árbol del proyecto, de fuera hacia dentro.

Pedido por Jose (30/11/2026): al subir sus capas se perdían los colores y las carpetas.
"""

from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsLayerTreeGroup,
    QgsProject,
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
        if capa is not None and hasattr(capa, "width"):
            grosor = _px(capa.width(), capa.widthUnit())
            if grosor:
                estilo["width"] = grosor
        return {"lineStyle": estilo} if estilo else None
    estilo = {"fill-color": _hex(color)} if con_relleno else {}
    if capa is not None and hasattr(capa, "strokeColor"):
        estilo["stroke-color"] = _hex(capa.strokeColor())
    return {"pointStyle": estilo} if estilo else None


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
