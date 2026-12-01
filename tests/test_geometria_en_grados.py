"""Polígonos válidos en metros que se cortan a sí mismos al pasarlos a grados.

Caso real (30/11/2026): una capa de zonas verdes en ETRS89 / UTM 30N con una esquina que
retrocede 9 mm sobre su propio borde. En 25830 GEOS la da por válida; en 4326, que es como
guarda Geosian, se corta a sí misma. El servidor rechazaba el lote entero y la capa nueva
se quedaba vacía, con un «elemento nuevo: Las partes se solapan…» sin decir cuál.
"""

import json

import pytest

qgis_core = pytest.importorskip("qgis.core")

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsGeometry,
    QgsProject,
    QgsVectorLayer,
    QgsWkbTypes,
)

from geosian.core import crear_capa as C
from geosian.core import importar_grande as I
from geosian.core.errors import ApiError
from geosian.provider.edicion import texto_de_error
from geosian.provider.uri import build_uri
from tests.test_crear_capa import crear_y_abrir, memoria
from tests.test_edicion_atributos import CONEXION, servidor  # noqa: F401

# Ribera del Guadalmedina (Plaza), plano 01.63: 0,73 m², tal cual venía en el GeoPackage.
# Con todos sus decimales: redondeado, ya sale roto en metros.
CON_PICO = (
    "POLYGON((372647.1832906225 4065030.062287991,372647.1819617929 4065030.071596543,"
    "372645.8257113378 4065029.877986878,372645.9006114281 4065029.353306045,"
    "372647.2568618829 4065029.54691571,372647.2581907125 4065029.537607158,"
    "372647.1832906225 4065030.062287991))"
)
NORMAL = "POLYGON((372600 4065000, 372610 4065000, 372610 4065010, 372600 4065010, 372600 4065000))"
PAJARITA = "POLYGON((372600 4065000, 372610 4065010, 372610 4065000, 372600 4065010, 372600 4065000))"


def en_metros(*wkts):
    capa = memoria("Polygon?crs=EPSG:25830&field=nombre:string", "Zona verde")
    elementos = []
    for i, wkt in enumerate(wkts):
        f = QgsFeature(capa.fields())
        f.setGeometry(QgsGeometry.fromWkt(wkt))
        f["nombre"] = f"zona {i}"
        elementos.append(f)
    capa.dataProvider().addFeatures(elementos)
    return capa


def a_grados():
    return QgsCoordinateTransform(
        QgsCoordinateReferenceSystem("EPSG:25830"), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance()
    )


class TestValidaEnGrados:
    def test_el_pico_es_valido_en_metros_y_no_en_grados(self, app):
        geometria = QgsGeometry.fromWkt(CON_PICO)
        assert geometria.isGeosValid()

        assert not C.geometria_para_geosian(geometria, a_grados(), True).isGeosValid()

    def test_se_corrige_sin_perder_area_ni_tipo(self, app):
        en_grados = C.geometria_para_geosian(QgsGeometry.fromWkt(CON_PICO), a_grados(), True)

        valida = C.valida_en_grados(en_grados, True)

        assert valida is not None and valida.isGeosValid()
        assert QgsWkbTypes.flatType(valida.wkbType()) == QgsWkbTypes.MultiPolygon
        assert valida.area() == pytest.approx(en_grados.area(), rel=1e-6)
        assert valida.constGet().partCount() == 1  # sin la astilla del pico

    def test_una_valida_no_se_toca(self, app):
        en_grados = C.geometria_para_geosian(QgsGeometry.fromWkt(NORMAL), a_grados(), True)

        assert C.valida_en_grados(en_grados, True) is en_grados

    def test_rotas_en_su_sistema(self, app):
        capa = en_metros(NORMAL, CON_PICO, PAJARITA)

        assert C.rotas_en_su_sistema(capa) == [3]


class TestCapaGrande:
    def test_el_pico_se_corrige_al_empaquetar(self, app, tmp_path):
        origen = en_metros(NORMAL, CON_PICO)
        campos, _, correspondencia = C.campos_de(origen)
        ruta = str(tmp_path / "c.gpkg")

        assert I.empaquetar(origen, campos, correspondencia, "MultiPolygon", ruta) == (2, 0)

        escrita = QgsVectorLayer(f"{ruta}|layername=capa", "c", "ogr")
        assert all(f.geometry().isGeosValid() for f in escrita.getFeatures())


class TestSubirElementos:
    def test_el_pico_se_corrige_y_se_dice(self, servidor):  # noqa: F811
        from geosian.gui.crear_capa import subir_elementos

        origen = en_metros(NORMAL, CON_PICO)
        campos, _, correspondencia = C.campos_de(origen)
        capa, nueva = crear_y_abrir(servidor, campos, "MultiPolygon")

        ok, mensaje = subir_elementos(origen, nueva, correspondencia)

        assert ok, mensaje
        assert "Uno se cortaba a sí mismo al pasarlo a grados y se ha corregido." in mensaje
        subidos = servidor.estado.elementos_de_capa[capa["id"]]
        assert len(subidos) == 2
        from geosian.core.compat import geometry_from_geojson

        assert all(geometry_from_geojson(s["geometry"]).isGeosValid() for s in subidos)


class TestDialogo:
    def test_rota_en_origen_no_crea_la_capa(self, app_gui, servidor):  # noqa: F811
        from geosian.gui.crear_capa import CrearCapaDialog

        origen = en_metros(NORMAL, PAJARITA)
        QgsProject.instance().addMapLayer(origen)
        try:
            d = CrearCapaDialog(CONEXION, {"id": 4, "name": "Ciudad de Ejemplo"})
            d.de_qgis.setChecked(True)
            d.capa_qgis.setLayer(origen)
            d.nombre.setText("Zona verde")
            assert d.con_elementos.isChecked()

            d._crear()

            assert d.capa_creada is None
            assert d.estado.text().startswith("No se ha creado la capa. El elemento 2 tiene la geometría rota.")
            assert not any(ruta.endswith("/layers/crear/") for ruta, _ in servidor.peticiones)
        finally:
            QgsProject.instance().removeMapLayer(origen.id())


def test_el_error_del_servidor_dice_donde():
    cuerpo = {"errores": [{
        "op": "crear", "ref": "-7", "error": "Las partes se solapan o el contorno se corta a sí mismo.",
        "code": "invalid_geometry", "reason": "Self-intersection", "location": [-4.4330521736730493, 36.714194757205973],
    }]}

    texto = texto_de_error(ApiError(400, "Bad Request", body=json.dumps(cuerpo).encode()))

    assert texto == (
        "elemento nuevo: Las partes se solapan o el contorno se corta a sí mismo. (en -4.43305, 36.71419)"
    )


class TestEdicionEnMetros:
    """Pegar o dibujar en una capa de GreenCityControl abierta en metros."""

    def abrir_en_metros(self, servidor):  # noqa: F811
        from geosian.gui import edicion

        capa, _ = crear_y_abrir(servidor, [{"name": "nombre", "title": "Nombre", "type": "string"}], "MultiPolygon")
        uri = build_uri(CONEXION, 4, capa["id"])
        uri += ("&" if "?" in uri else "?") + "crs=EPSG:25830"
        metros = QgsVectorLayer(uri, "Zona verde", "geosian")
        assert metros.isValid() and metros.crs().authid() == "EPSG:25830"
        assert edicion.enganchar(metros)
        return metros

    def test_un_alta_con_pico_llega_valida(self, servidor):  # noqa: F811
        from tests.test_edicion_atributos import lotes

        capa = self.abrir_en_metros(servidor)
        nuevo = QgsFeature(capa.fields())
        nuevo.setGeometry(QgsGeometry.fromWkt(CON_PICO))
        assert capa.startEditing()
        assert capa.addFeature(nuevo)
        assert capa.commitChanges(), capa.commitErrors()

        from geosian.core.compat import geometry_from_geojson

        [alta] = lotes(servidor)[-1]["crear"]
        enviada = geometry_from_geojson(alta["geometry"])
        assert enviada.isGeosValid()
        # Sin la astilla de área cero que deja makeValid: una sola parte.
        assert enviada.constGet().partCount() == 1

    def test_lo_roto_en_qgis_se_manda_tal_cual(self, servidor):  # noqa: F811
        from tests.test_edicion_atributos import lotes

        capa = self.abrir_en_metros(servidor)
        nuevo = QgsFeature(capa.fields())
        nuevo.setGeometry(QgsGeometry.fromWkt(PAJARITA))
        assert capa.startEditing()
        assert capa.addFeature(nuevo)
        capa.commitChanges()

        from geosian.core.compat import geometry_from_geojson

        [alta] = lotes(servidor)[-1]["crear"]
        assert not geometry_from_geojson(alta["geometry"]).isGeosValid()
