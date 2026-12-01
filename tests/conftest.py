"""Configuración común de las pruebas.

Solo puede haber **una** QgsApplication por proceso: crear una segunda tumba el
intérprete con un volcado, no con una excepción. Por eso vive aquí, con alcance
de sesión, y todos los módulos de prueba la comparten.

Se crea con interfaz gráfica activada aunque no se vea nada (``offscreen``),
porque las pruebas de la interfaz construyen widgets de verdad.
"""

import os
import tempfile

import pytest

# La base de autenticación de las pruebas, aparte: nunca la del perfil de quien las
# corre. QGIS la lee de aquí al arrancar.
os.environ.setdefault("QGIS_AUTH_DB_DIR_PATH", tempfile.mkdtemp(prefix="geosian-auth-"))
# Y los ajustes (conexiones, subidas abiertas…), en un perfil nuevo en cada ejecución. Con
# el perfil de quien las corre, una prueba que se cae sin limpiar deja una conexión que
# sale la primera en el panel, y las que miran la primera conexión fallan después.
# QGIS lo pone bajo la carpeta de datos del usuario (XDG_DATA_HOME), así que se cambia esa.
os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(prefix="geosian-perfil-")

qgis_core = pytest.importorskip("qgis.core")

from qgis.core import QgsApplication


@pytest.fixture(scope="session")
def app():
    QgsApplication.setPrefixPath("/usr", True)
    aplicacion = QgsApplication([], True)
    aplicacion.initQgis()
    # Contraseña maestra de esa base temporal, para poder guardar credenciales.
    QgsApplication.authManager().setMasterPassword("pruebas", True)
    # Los tipos de campo de QGIS (texto, lista…). La aplicación de QGIS los
    # registra sola; aquí no, y una ficha con un campo sin tipo se cae.
    from qgis.gui import QgsGui

    QgsGui.editorWidgetRegistry().initEditors()

    from geosian.provider.metadata import register_provider

    register_provider()

    yield aplicacion
    aplicacion.exitQgis()


@pytest.fixture(scope="session")
def app_gui(app):
    """Alias: las pruebas de interfaz necesitan lo mismo que las demás."""
    return app


@pytest.fixture(autouse=True)
def sin_dialogos(monkeypatch):
    """Ninguna prueba abre un diálogo de verdad: esperaría a alguien y colgaría la batería.

    Un 409 programa el de conflictos para después de confirmar, y saltaría en la
    prueba siguiente que procese eventos. Las que los prueban los sustituyen.
    """
    from geosian.gui import edicion

    monkeypatch.setattr(edicion, "preguntar_conflictos", lambda capa, conflictos: None)
    monkeypatch.setattr(edicion, "preguntar_retirada", lambda capa, cuantos: True)
    monkeypatch.setattr(edicion, "preguntar_vaciado", lambda capa, vaciados: True)
    yield
    # Lo que quedó programado (el diálogo tras un 409) salta aquí, aún sustituido,
    # y no en la prueba siguiente.
    from qgis.PyQt.QtCore import QCoreApplication

    QCoreApplication.processEvents()


@pytest.fixture(autouse=True)
def estado_aparte(tmp_path, monkeypatch):
    """Las definiciones guardadas, en una carpeta de la prueba y no en el perfil.

    Y sin la pausa por falta de red que haya dejado otra prueba: dura 30 s y la
    siguiente que use la misma conexión no descargaría nada.
    """
    from geosian.core import connections, definitions

    monkeypatch.setattr(definitions, "DIRECTORIO", str(tmp_path / "definiciones"))
    connections._sin_red.clear()
    from geosian.provider import provider

    provider._avisado_sin_red.clear()
