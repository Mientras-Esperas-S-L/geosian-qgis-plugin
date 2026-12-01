"""Lo que una capa de QGIS se lleva al subirla: sus colores y sus grupos como carpetas.

Jose (30/11/2026): al subir sus capas desde QGIS se perdían los colores de su proyecto y
los grupos del árbol no salían como carpetas en la web.
"""

import pytest

pytest.importorskip("qgis.core")

from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsFeature,
    QgsFillSymbol,
    QgsGeometry,
    QgsGraduatedSymbolRenderer,
    QgsProject,
    QgsRendererCategory,
    QgsSingleSymbolRenderer,
)

from geosian.core import crear_capa as C
from geosian.core import simbologia_lad as L
from tests.test_crear_capa import memoria
from tests.test_edicion_atributos import CONEXION, servidor  # noqa: F401


def poligonos():
    capa = memoria("Polygon?crs=EPSG:4326&field=tipo:string&field=lista:stringlist", "Zonas verdes")
    f = QgsFeature(capa.fields())
    f.setGeometry(QgsGeometry.fromWkt("POLYGON((0 0, 1 0, 1 1, 0 0))"))
    f["tipo"] = "Césped"
    capa.dataProvider().addFeatures([f])
    return capa


def relleno(**props):
    return QgsFillSymbol.createSimple({"color": "39,206,42,255", "outline_color": "0,0,0,255",
                                      "outline_width": "0.5", "outline_width_unit": "MM", **props})


class TestColores:
    def test_simbolo_unico(self, app):
        capa = poligonos()
        simbolo = relleno()
        simbolo.setOpacity(0.7)
        capa.setRenderer(QgsSingleSymbolRenderer(simbolo))
        _, _, correspondencia = C.campos_de(capa)

        estilos, aviso = L.estilos_de(capa, correspondencia)

        assert aviso is None
        assert estilos == {"geometries": {"polyStyle": {
            "fill-color": "#27ce2a", "fill-opacity": 0.7, "outline-color": "#000000", "outline-width": 1.9,
        }}}

    def test_sin_borde(self, app):
        capa = poligonos()
        capa.setRenderer(QgsSingleSymbolRenderer(relleno(outline_style="no")))

        estilos, _ = L.estilos_de(capa, C.campos_de(capa)[2])

        assert estilos["geometries"]["polyStyle"]["outline"] is False
        assert "outline-color" not in estilos["geometries"]["polyStyle"]

    def test_por_categorias(self, app):
        capa = poligonos()
        categorias = [
            QgsRendererCategory("Césped", relleno(color="0,255,0,255"), "Césped"),
            QgsRendererCategory("Arena", relleno(color="245,222,179,255"), "Arena"),
            QgsRendererCategory(None, relleno(color="136,136,136,255"), "Otros"),
        ]
        capa.setRenderer(QgsCategorizedSymbolRenderer("tipo", categorias))

        estilos, aviso = L.estilos_de(capa, C.campos_de(capa)[2])

        assert aviso is None
        assert estilos["colors"] == [{
            "attribute": "tipo", "allowed_values": {"Césped": "#00ff00", "Arena": "#f5deb3"}, "default": "#888888",
        }]
        # Del símbolo, el borde y la opacidad; el relleno lo ponen las reglas.
        assert "fill-color" not in estilos["geometries"]["polyStyle"]
        assert estilos["geometries"]["polyStyle"]["outline-color"] == "#000000"

    def test_categorias_numericas_como_las_compara_la_web(self, app):
        assert L._clave(3.0) == "3"
        assert L._clave(2.5) == "2.5"
        assert L._clave(True) == "true"

    def test_por_un_campo_que_no_se_sube(self, app):
        capa = poligonos()
        capa.setRenderer(QgsCategorizedSymbolRenderer("upper(tipo)", [
            QgsRendererCategory("CÉSPED", relleno(), "Césped"),
        ]))

        estilos, aviso = L.estilos_de(capa, C.campos_de(capa)[2])

        assert estilos is None
        assert "no es un campo que se suba" in aviso

    def test_graduado_no_se_lleva_y_se_dice(self, app):
        capa = poligonos()
        capa.setRenderer(QgsGraduatedSymbolRenderer("tipo", []))

        estilos, aviso = L.estilos_de(capa, C.campos_de(capa)[2])

        assert estilos is None
        assert "no se llevan" in aviso and "símbolo único y por categorías" in aviso


class TestCarpeta:
    def test_los_grupos_de_fuera_hacia_dentro(self, app):
        capa = poligonos()
        proyecto = QgsProject.instance()
        proyecto.addMapLayer(capa, False)
        lote = proyecto.layerTreeRoot().addGroup("Lote 1")
        lote.addGroup("Zonas verdes").addLayer(capa)
        try:
            assert L.carpeta_de(capa) == ["Lote 1", "Zonas verdes"]
        finally:
            proyecto.removeMapLayer(capa.id())
            proyecto.layerTreeRoot().removeChildNode(lote)

    def test_suelta_sin_carpeta(self, app):
        capa = poligonos()
        QgsProject.instance().addMapLayer(capa)
        try:
            assert L.carpeta_de(capa) is None
        finally:
            QgsProject.instance().removeMapLayer(capa.id())


class TestAlCrear:
    def test_el_cuerpo_lleva_colores_y_carpeta(self, app_gui, servidor):  # noqa: F811
        from geosian.gui.crear_capa import CrearCapaDialog

        capa = poligonos()
        capa.setRenderer(QgsSingleSymbolRenderer(relleno()))
        proyecto = QgsProject.instance()
        proyecto.addMapLayer(capa, False)
        lote = proyecto.layerTreeRoot().addGroup("Lote 1")
        lote.addLayer(capa)
        try:
            d = CrearCapaDialog(CONEXION, {"id": 4, "name": "Ciudad de Ejemplo"})
            d.de_qgis.setChecked(True)
            d.capa_qgis.setLayer(capa)
            d.nombre.setText("Zonas verdes")
            d.con_elementos.setChecked(False)

            d._crear()

            cuerpo = next(datos for ruta, datos in servidor.peticiones if ruta.endswith("/layers/crear/"))
            assert cuerpo["carpeta"] == ["Lote 1"]
            assert cuerpo["estilos"]["geometries"]["polyStyle"]["fill-color"] == "#27ce2a"
            assert "Carpeta: Lote 1." in d.resumen.text()
        finally:
            proyecto.removeMapLayer(capa.id())
            proyecto.layerTreeRoot().removeChildNode(lote)
