"""Mandar a GreenCityControl los colores y la carpeta que una capa de GCC tiene en QGIS.

Tarea 530 (Jose, 14/12/2026): subió las capas de Hidráulica Málaga con un complemento que
aún no llevaba colores ni carpetas, y luego las coloreó y las ordenó en grupos en QGIS.
Al subir ya viajan (``simbologia_lad.extras``); esto es lo mismo para una capa que ya está
en GCC, con ``maps/<id>/layers/<capa>/ajustar/`` del servidor.

- **Colores**: los de ``simbologia_lad.estilos_de``, con los campos de la capa de GCC tal
  cual (``<campo>_texto``, el de texto de una selección múltiple, cuenta como su campo).
  Sustituyen los de la web.
- **Carpeta**: los grupos de la capa en el proyecto, sin el del mapa que crea el panel al
  abrirlo entero (``browser_dock``): una capa suelta dentro de él va a la raíz del árbol.
"""

from ..provider.provider import _GEOMETRY_TYPE_TO_LAD
from . import simbologia_lad


def es_de_gcc(capa):
    """Si es una capa de elementos de GCC (no una tabla de partes)."""
    if capa is None or not capa.isValid() or capa.providerType() != "geosian":
        return False
    return not capa.dataProvider().layer_uri.info_name


def correspondencia_de(capa):
    """Campo de QGIS -> campo de GCC: el mismo, y ``<campo>_texto`` -> ``<campo>``."""
    nombres = [campo.name() for campo in capa.fields()]
    correspondencia = {nombre: nombre for nombre in nombres}
    for nombre in nombres:
        if nombre.endswith("_texto") and nombre[: -len("_texto")] in correspondencia:
            correspondencia[nombre] = nombre[: -len("_texto")]
    return correspondencia


def carpeta_en_el_mapa(capa, nombre_mapa=None, raiz=None):
    """La ruta de grupos de la capa sin el grupo del mapa; ``[]`` es la raíz del árbol."""
    ruta = simbologia_lad.carpeta_de(capa, raiz) or []
    if ruta and nombre_mapa and ruta[0] == str(nombre_mapa).strip()[:255]:
        ruta = ruta[1:]
    return ruta


def sin_cambios(capa):
    """Si la simbología es la que el complemento le puso al abrirla con los colores de la web.

    Entonces no hay nada que mandar, y mandarla podría cambiar algo sin querer: QGIS no
    pinta todo exactamente igual que la web (grosores, bordes por omisión).
    """
    from . import symbology

    proveedor = capa.dataProvider()
    actual = capa.renderer()
    if actual is None or getattr(proveedor, "view", None) is not None:
        return False
    try:
        resolver = symbology.field_resolver(proveedor.fields(), proveedor.attr_map)
        esperado, _ = symbology.base_renderer(proveedor.schema, proveedor.layer_uri.geometry_type, resolver)
    except Exception:
        return False
    return _xml(esperado) == _xml(actual)


def _xml(renderizador):
    """El renderizador como XML, sin las claves al azar de cada regla y cada capa de símbolo."""
    import re

    from qgis.core import QgsReadWriteContext
    from qgis.PyQt.QtXml import QDomDocument

    documento = QDomDocument()
    documento.appendChild(renderizador.save(documento, QgsReadWriteContext()))
    return re.sub(r' (?:key|id)="\{[^"]*\}"', "", documento.toString())


def envio(capa, nombre_mapa=None, colores=True, carpeta=True):
    """``(datos, avisos)``: el cuerpo de ``ajustar/`` para esta capa.

    Sin colores que llevar (graduado, por reglas…), ``datos`` no lleva ``estilos`` y el
    aviso lo dice; sin nada que mandar, ``datos`` queda vacío.
    """
    datos, avisos = {}, []
    if colores and capa.dataProvider().layer_uri.view_id:
        avisos.append(f"«{capa.name()}» está abierta con una vista: sus colores son los de la vista y no se "
                      "mandan. Para cambiar los de la capa, ábrela sin vista.")
    elif colores and sin_cambios(capa):
        avisos.append("Sus colores son los que tiene en la web: no se mandan.")
    elif colores:
        estilos, aviso = simbologia_lad.estilos_de(capa, correspondencia_de(capa))
        if estilos:
            datos["estilos"] = estilos
            tipo = _GEOMETRY_TYPE_TO_LAD.get(capa.dataProvider().layer_uri.geometry_type)
            if tipo:
                datos["geometry_type"] = tipo
        if aviso:
            avisos.append(aviso)
    if carpeta:
        datos["carpeta"] = carpeta_en_el_mapa(capa, nombre_mapa)
    return datos, avisos


def describir(datos):
    """Lo que se va a mandar, en una línea para la tabla del diálogo."""
    partes = []
    estilos = datos.get("estilos") or {}
    if estilos.get("colors"):
        regla = estilos["colors"][0]
        partes.append(f"colores por «{regla['attribute']}» ({len(regla['allowed_values'])} valores)")
    elif estilos.get("geometries"):
        partes.append("un color")
    if "carpeta" in datos:
        partes.append("carpeta: " + (" › ".join(datos["carpeta"]) if datos["carpeta"] else "raíz del mapa"))
    return "; ".join(partes)
