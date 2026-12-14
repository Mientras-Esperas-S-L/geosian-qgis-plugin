"""El aspecto de la geometría del editor nuevo de LAD de la web.

Claves de ``ladGeometryStyles.js`` (las que ofrece) y ``getGeometryStyleColors`` (las que
lee el mapa): borde del polígono (``outline``, ``outline-color``, ``outline-width``),
grosor de la línea (``lineStyle.width``) y borde del punto (``pointStyle.stroke-color``).
Sin ellas, el borde sigue siendo el relleno oscurecido de las teselas.
"""

import pytest

pytest.importorskip("qgis.core")

from qgis.core import QgsSingleSymbolRenderer

from geosian.core import styles, symbology


def lad(**geometrias):
    return {"styles": {"geometries": geometrias}}


# El símbolo es del renderizador: si este se libera, su capa de símbolo queda colgando.
_VIVOS = []


def simbolo(schema, tipo):
    renderizador, _ = symbology.base_renderer(schema, tipo, lambda nombre: nombre)
    assert isinstance(renderizador, QgsSingleSymbolRenderer)
    _VIVOS.append(renderizador)
    return renderizador.symbol().symbolLayer(0)


def rgba(qcolor):
    return (qcolor.red(), qcolor.green(), qcolor.blue(), qcolor.alpha())


class TestPoligono:
    def test_sin_claves_de_borde_como_siempre(self, app):
        capa = simbolo(lad(polyStyle={"fill-color": "#27ce2a", "fill-opacity": 0.7}), "multi_polygons")

        assert rgba(capa.strokeColor()) == styles.stroke_of(styles.geometry_default(
            lad(polyStyle={"fill-color": "#27ce2a", "fill-opacity": 0.7}), "multi_polygons"))
        assert capa.strokeWidth() == symbology.OUTLINE_WIDTH_PX

    def test_color_y_grosor_del_borde(self, app):
        capa = simbolo(
            lad(polyStyle={"fill-color": "#27ce2a", "outline-color": "#000000", "outline-width": 3}), "multi_polygons"
        )

        assert rgba(capa.strokeColor()) == (0, 0, 0, 255)
        assert capa.strokeWidth() == 3

    def test_solo_el_grosor_pone_el_borde_negro(self, app):
        capa = simbolo(lad(polyStyle={"fill-color": "#27ce2a", "outline-width": 2}), "multi_polygons")

        assert rgba(capa.strokeColor()) == (0, 0, 0, 255)
        assert capa.strokeWidth() == 2

    def test_sin_borde(self, app):
        from qgis.PyQt.QtCore import Qt

        capa = simbolo(lad(polyStyle={"fill-color": "#27ce2a", "outline": False}), "multi_polygons")

        assert capa.strokeStyle() == Qt.PenStyle.NoPen

    def test_el_borde_vale_tambien_con_reglas_de_color(self, app):
        schema = lad(polyStyle={"outline-color": "#ff0000"})
        schema["styles"]["colors"] = [{"attribute": "tipo", "allowed_values": {"A": "#00ff00"}}]

        renderizador, _ = symbology.base_renderer(schema, "multi_polygons", lambda nombre: nombre)
        _VIVOS.append(renderizador)

        for regla in renderizador.rootRule().children():
            assert rgba(regla.symbol().symbolLayer(0).strokeColor()) == (255, 0, 0, 255)


class TestLinea:
    def test_grosor_de_la_linea(self, app):
        capa = simbolo(lad(lineStyle={"color": "#123456", "width": 4}), "multi_lines")

        assert capa.width() == 4
        assert not capa.dataDefinedProperties().property(symbology.QgsSymbolLayer.PropertyStrokeWidth).isActive()

    def test_el_color_tal_cual_como_la_web(self, app):
        # Desde la 559 la web no oscurece la línea; aquí tampoco (530: si no, cada viaje la oscurecía).
        for schema in (lad(lineStyle={"color": "#123456"}), lad(lineStyle={"color": "#123456", "width": 4})):
            assert rgba(simbolo(schema, "multi_lines").color())[:3] == (0x12, 0x34, 0x56)

    def test_sin_grosor_como_siempre(self, app):
        capa = simbolo(lad(lineStyle={"color": "#123456"}), "multi_lines")

        assert capa.dataDefinedProperties().property(symbology.QgsSymbolLayer.PropertyStrokeWidth).isActive()


class TestPunto:
    def test_borde_del_punto(self, app):
        capa = simbolo(lad(pointStyle={"fill-color": "#ffcc00", "stroke-color": "#0000ff"}), "points")

        assert rgba(capa.strokeColor()) == (0, 0, 255, 255)

    def test_sin_stroke_el_color_de_linea(self, app):
        capa = simbolo(lad(pointStyle={"fill-color": "#ffcc00"}, lineStyle={"color": "#00ff00"}), "points")

        assert rgba(capa.strokeColor()) == (0, 255, 0, 255)


def test_sin_bloque_de_geometrias_nada():
    assert styles.geometry_outline({}, "multi_polygons") is None
    assert styles.geometry_outline(lad(polyStyle={"fill-color": "#27ce2a"}), "multi_polygons") is None
