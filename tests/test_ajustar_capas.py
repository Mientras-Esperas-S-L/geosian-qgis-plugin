"""Colores y carpeta de una capa de GCC ya subida, de QGIS a la web (tarea 530).

Jose (14/12/2026): subió las capas de Hidráulica Málaga con un complemento que aún no llevaba
colores ni carpetas, y luego las coloreó y las ordenó en grupos en QGIS. Nada de eso llegaba
a la web.
"""

import pytest

pytest.importorskip("qgis.core")

from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsGraduatedSymbolRenderer,
    QgsMarkerSymbol,
    QgsProject,
    QgsRendererCategory,
    QgsVectorLayer,
)
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import QMenu

from geosian.core import ajustar_capa as A
from geosian.core import simbologia_lad as L
from tests.fake_server import MAPAS
from tests.test_crear_capa import memoria
from tests.test_edicion_atributos import CONEXION, URI, servidor  # noqa: F401

MAPA = MAPAS[0]["name"]


def de_gcc():
    capa = QgsVectorLayer(URI, "Arbolado", "geosian")
    assert capa.isValid(), capa.dataProvider().error()
    return capa


def por_especie(capa):
    categorias = [
        QgsRendererCategory("Platanus x hispanica", QgsMarkerSymbol.createSimple({"color": "255,0,0,255"}), "Plátano"),
        QgsRendererCategory("Tilia platyphyllos", QgsMarkerSymbol.createSimple({"color": "0,0,255,255"}), "Tilo"),
    ]
    capa.setRenderer(QgsCategorizedSymbolRenderer("especie", categorias))


class EnGrupos:
    """La capa dentro de grupos del proyecto; los quita al salir."""

    def __init__(self, capa, *grupos):
        self.capa, self.grupos = capa, grupos

    def __enter__(self):
        proyecto = QgsProject.instance()
        proyecto.addMapLayer(self.capa, False)
        self.raiz = nodo = proyecto.layerTreeRoot()
        self.primero = None
        for nombre in self.grupos:
            nodo = nodo.addGroup(nombre)
            self.primero = self.primero or nodo
        nodo.addLayer(self.capa)
        return self.capa

    def __exit__(self, *_):
        QgsProject.instance().removeMapLayer(self.capa.id())
        if self.primero is not None:
            self.raiz.removeChildNode(self.primero)


class TestQueSeManda:
    def test_colores_por_categorias_y_la_geometria_de_la_capa(self, servidor):  # noqa: F811
        capa = de_gcc()
        por_especie(capa)
        with EnGrupos(capa, MAPA, "Lote 1"):
            datos, avisos = A.envio(capa, MAPA)

        assert avisos == []
        assert datos["estilos"]["colors"] == [{
            "attribute": "especie",
            "allowed_values": {"Platanus x hispanica": "#ff0000", "Tilia platyphyllos": "#0000ff"},
        }]
        assert datos["geometry_type"] == "Point"
        assert datos["carpeta"] == ["Lote 1"]

    def test_el_grupo_del_mapa_no_es_una_carpeta(self, servidor):  # noqa: F811
        capa = de_gcc()
        with EnGrupos(capa, MAPA):
            assert A.carpeta_en_el_mapa(capa, MAPA) == []

    def test_un_grupo_que_no_es_el_del_mapa_si_cuenta(self, servidor):  # noqa: F811
        capa = de_gcc()
        with EnGrupos(capa, "Hidráulica", "Lote 1"):
            assert A.carpeta_en_el_mapa(capa, MAPA) == ["Hidráulica", "Lote 1"]

    def test_suelta_va_a_la_raiz(self, servidor):  # noqa: F811
        capa = de_gcc()
        with EnGrupos(capa):
            assert A.envio(capa, MAPA, colores=False)[0] == {"carpeta": []}

    def test_el_texto_de_una_seleccion_multiple_es_su_campo(self, servidor):  # noqa: F811
        capa = de_gcc()
        correspondencia = A.correspondencia_de(capa)

        assert correspondencia["especie"] == "especie"
        if "operacion_texto" in correspondencia:
            assert correspondencia["operacion_texto"] == "operacion"

    def test_graduado_no_se_manda_y_se_dice(self, servidor):  # noqa: F811
        capa = de_gcc()
        capa.setRenderer(QgsGraduatedSymbolRenderer("altura", []))
        with EnGrupos(capa, MAPA):
            datos, avisos = A.envio(capa, MAPA)

        assert "estilos" not in datos and datos["carpeta"] == []
        assert "no se llevan" in avisos[0]

    def test_solo_colores(self, servidor):  # noqa: F811
        capa = de_gcc()
        por_especie(capa)
        with EnGrupos(capa, MAPA, "Lote 1"):
            datos, _ = A.envio(capa, MAPA, carpeta=False)

        assert "carpeta" not in datos and "estilos" in datos


class TestMenu:
    def test_sale_en_una_capa_de_gcc(self, app_gui, servidor):  # noqa: F811
        from geosian.gui.ajustar_capas import TITULO, menu_de_ajustar

        capa = de_gcc()
        menu = QMenu()
        with EnGrupos(capa, MAPA):
            menu_de_ajustar(menu, capa, _Iface([capa]))

        assert [a.text() for a in menu.actions()] == [f"{TITULO}…"]

    def test_no_sale_en_una_capa_de_qgis(self, app_gui):
        from geosian.gui.ajustar_capas import menu_de_ajustar

        capa = memoria("Point?crs=EPSG:4326&field=tipo:string", "Local")
        menu = QMenu()
        menu_de_ajustar(menu, capa, _Iface([capa]))

        assert menu.actions() == []


class TestDialogo:
    def test_manda_cada_capa_y_dice_como_fue(self, app_gui, servidor):  # noqa: F811
        from geosian.gui.ajustar_capas import COL_QUE, COL_RESULTADO, AjustarCapasDialog

        capa = de_gcc()
        por_especie(capa)
        with EnGrupos(capa, MAPA, "Lote 1", "Jardines Históricos"):
            d = AjustarCapasDialog([capa])
            assert "colores por «especie» (2 valores)" in d.tabla.item(0, COL_QUE).text()
            assert "carpeta: Lote 1 › Jardines Históricos" in d.tabla.item(0, COL_QUE).text()

            assert d.enviar() == 1

        cuerpo = next(datos for ruta, datos in servidor.peticiones if ruta == "/api/v1/maps/4/layers/11/ajustar/")
        assert cuerpo["carpeta"] == ["Lote 1", "Jardines Históricos"]
        assert cuerpo["estilos"]["colors"][0]["attribute"] == "especie"
        assert d.tabla.item(0, COL_RESULTADO).text() == "Hecho"

    def test_sin_carpeta_no_la_manda(self, app_gui, servidor):  # noqa: F811
        from geosian.gui.ajustar_capas import AjustarCapasDialog

        capa = de_gcc()
        por_especie(capa)
        with EnGrupos(capa, MAPA, "Lote 1"):
            d = AjustarCapasDialog([capa])
            d.con_carpeta.setChecked(False)
            d.enviar()

        cuerpo = next(datos for ruta, datos in servidor.peticiones if ruta.endswith("/ajustar/"))
        assert "carpeta" not in cuerpo

    def test_un_servidor_que_aun_no_lo_admite(self, app_gui, servidor):  # noqa: F811
        from geosian.gui.ajustar_capas import (
            COL_RESULTADO,
            NO_LO_ADMITE,
            AjustarCapasDialog,
        )

        servidor.estado.sin_ajustar = True
        capa = de_gcc()
        with EnGrupos(capa, MAPA, "Lote 1"):
            d = AjustarCapasDialog([capa])
            assert d.enviar() == 0

        assert d.tabla.item(0, COL_RESULTADO).text() == NO_LO_ADMITE


class _Iface:
    """Lo justo de ``iface`` para el menú: las capas seleccionadas en el panel."""

    def __init__(self, seleccionadas):
        self._vista = _Vista(seleccionadas)

    def layerTreeView(self):
        return self._vista


class _Vista:
    def __init__(self, seleccionadas):
        self._seleccionadas = seleccionadas

    def selectedLayers(self):
        return list(self._seleccionadas)


# Prueba en QGIS contra devel (14/12/2026): abrir el mapa y reenviar sin tocar nada oscurecía
# las líneas, y los colores por valor de la web (reglas) no se podían reenviar.

WEB = {"styles": {"colors": [{"attribute": "especie", "allowed_values": {
    "Platanus x hispanica": "#ff0000", "Tilia platyphyllos": "#0000ff"}, "default": "#888888"}]}}


def con_colores_de_la_web(capa, schema=WEB):
    from geosian.core import symbology

    renderizador, _ = symbology.base_renderer(schema, "points", lambda nombre: nombre)
    capa.setRenderer(renderizador)
    return renderizador


class TestLaVuelta:
    def test_abierta_tal_cual_no_manda_colores(self, servidor):  # noqa: F811
        from geosian.core import symbology

        capa = de_gcc()
        proveedor = capa.dataProvider()
        renderizador, _ = symbology.base_renderer(
            proveedor.schema, proveedor.layer_uri.geometry_type,
            symbology.field_resolver(proveedor.fields(), proveedor.attr_map))
        capa.setRenderer(renderizador)
        with EnGrupos(capa, MAPA):
            datos, avisos = A.envio(capa, MAPA)

        assert "estilos" not in datos and datos["carpeta"] == []
        assert avisos == ["Sus colores son los que tiene en la web: no se mandan."]

    def test_las_reglas_de_la_web_retocadas_se_mandan(self, servidor):  # noqa: F811
        capa = de_gcc()
        renderizador = con_colores_de_la_web(capa)
        tilo = next(r for r in renderizador.rootRule().children() if "Tilia" in (r.filterExpression() or ""))
        tilo.symbol().setColor(QColor("#00aa00"))

        estilos, aviso = L.estilos_de(capa, A.correspondencia_de(capa))

        assert aviso is None
        assert estilos["colors"][0]["attribute"] == "especie"
        assert estilos["colors"][0]["allowed_values"] == {"Platanus x hispanica": "#ff0000", "Tilia platyphyllos": "#00aa00"}

    def test_lo_que_no_se_toca_queda_como_en_la_web(self, servidor, monkeypatch):  # noqa: F811
        # Devel, 14/12: retocar un color por valor cambiaba la opacidad de la capa (0,9 de los
        # colores por valor) y añadía un color por defecto que no tenía.
        web = {"styles": {
            "geometries": {"pointStyle": {"fill-color": "#ffcc00", "stroke-color": "#232323"}},
            "colors": [{"attribute": "especie", "allowed_values": {"Platanus x hispanica": "#4caf50"}}]}}
        capa = de_gcc()
        monkeypatch.setattr(type(capa.dataProvider()), "schema", property(lambda self: web))
        from geosian.core import symbology

        renderizador, _ = symbology.base_renderer(web, "points", lambda nombre: nombre)
        capa.setRenderer(renderizador)
        renderizador.rootRule().children()[0].symbol().setColor(QColor("#ff9800"))

        estilos, _ = L.estilos_de(capa, A.correspondencia_de(capa))

        assert estilos == {"colors": [{"attribute": "especie", "allowed_values": {"Platanus x hispanica": "#ff9800"}}],
                           "geometries": web["styles"]["geometries"]}

    def test_con_color_por_defecto_en_la_web_sigue_ahi(self, servidor, monkeypatch):  # noqa: F811
        capa = de_gcc()
        monkeypatch.setattr(type(capa.dataProvider()), "schema", property(lambda self: WEB))
        renderizador = con_colores_de_la_web(capa)
        next(r for r in renderizador.rootRule().children() if r.isElse()).symbol().setColor(QColor("#123456"))

        estilos, _ = L.estilos_de(capa, A.correspondencia_de(capa))

        assert estilos["colors"][0]["default"] == "#123456" and "geometries" not in estilos

    def test_unas_reglas_hechas_a_mano_no(self, servidor):  # noqa: F811
        from qgis.core import QgsRuleBasedRenderer

        capa = de_gcc()
        raiz = QgsRuleBasedRenderer.Rule(None)
        raiz.appendChild(QgsRuleBasedRenderer.Rule(QgsMarkerSymbol.createSimple({}), filterExp='"altura" > 10'))
        capa.setRenderer(QgsRuleBasedRenderer(raiz))

        estilos, aviso = L.estilos_de(capa, A.correspondencia_de(capa))

        assert estilos is None and "no se llevan" in aviso

    def test_una_regla_apagada_no_se_manda(self, servidor):  # noqa: F811
        capa = de_gcc()
        renderizador = con_colores_de_la_web(capa)
        next(r for r in renderizador.rootRule().children() if "Tilia" in (r.filterExpression() or "")).setActive(False)

        estilos, _ = L.estilos_de(capa, A.correspondencia_de(capa))

        assert list(estilos["colors"][0]["allowed_values"]) == ["Platanus x hispanica"]

    def test_con_una_vista_no_se_mandan_sus_colores(self, servidor):  # noqa: F811
        capa = de_gcc()
        por_especie(capa)
        capa.dataProvider().layer_uri.view_id = 7
        with EnGrupos(capa, MAPA, "Lote 1"):
            datos, avisos = A.envio(capa, MAPA)

        assert "estilos" not in datos and datos["carpeta"] == ["Lote 1"]
        assert "abierta con una vista" in avisos[0]

    def test_la_linea_va_y_vuelve_con_su_color(self, app):
        from geosian.core import symbology

        capa = memoria("LineString?crs=EPSG:4326&field=firme:string", "Caminos")
        renderizador, _ = symbology.base_renderer({"styles": {"geometries": {"lineStyle": {"color": "#91522d"}}}},
                                                  "multi_lines", lambda nombre: nombre)
        capa.setRenderer(renderizador)

        estilos, _ = L.estilos_de(capa, {"firme": "firme"})

        # El color, el mismo; y sin grosor: el de la web por omisión crece con el zoom.
        assert estilos == {"geometries": {"lineStyle": {"color": "#91522d"}}}


POLIGONO_WEB = {"styles": {"geometries": {"polyStyle": {"fill-opacity": 1.0, "outline-color": "#1e3c1e"}}}}


class TestOtrosEnPoligonos:
    """La opacidad de la capa es la de «Otros», no la de los colores por valor (0,9 en la web)."""

    def otros(self):
        from geosian.core import styles, symbology

        return symbology.make_symbol("polygon", styles.geometry_default(POLIGONO_WEB, "multi_polygons"))

    def test_sin_tocar_no_cambia_nada(self, app):
        from qgis.core import QgsWkbTypes

        geometrias = {"polyStyle": {"fill-opacity": 1.0, "outline-color": "#1e3c1e"}}
        L._otros_en_la_geometria(geometrias, self.otros(), QgsWkbTypes.PolygonGeometry, POLIGONO_WEB, "multi_polygons")

        assert geometrias == POLIGONO_WEB["styles"]["geometries"]

    def test_su_color_y_su_opacidad_si(self, app):
        from qgis.core import QgsWkbTypes

        simbolo = self.otros()
        simbolo.setColor(QColor(255, 0, 0, 128))
        geometrias = {"polyStyle": {"fill-opacity": 1.0, "outline-color": "#1e3c1e"}}
        L._otros_en_la_geometria(geometrias, simbolo, QgsWkbTypes.PolygonGeometry, POLIGONO_WEB, "multi_polygons")

        assert geometrias == {"polyStyle": {"fill-opacity": 0.5, "outline-color": "#1e3c1e", "fill-color": "#ff0000"}}
