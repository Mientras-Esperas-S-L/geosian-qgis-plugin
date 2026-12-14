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
from qgis.PyQt.QtWidgets import QMenu

from geosian.core import ajustar_capa as A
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
