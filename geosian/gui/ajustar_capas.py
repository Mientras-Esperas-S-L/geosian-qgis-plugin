"""«Enviar colores y carpeta a GreenCityControl…»: lo que se ve en QGIS, a la web.

Para capas de GCC ya subidas (tarea 530): los colores que tengan en QGIS y su sitio en los
grupos del proyecto pasan a la web (``core/ajustar_capa.py``). Sale en el menú de una capa
de GCC y actúa sobre las capas de GCC seleccionadas en el panel de capas, o sobre esa sola.
"""

from qgis.core import QgsProject
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..core import ajustar_capa as A
from ..core import connections
from ..core.errors import GeosianError, NotFoundError

APP = "GreenCityControl"
TITULO = f"Enviar colores y carpeta a {APP}"
COL_CAPA, COL_QUE, COL_AVISO, COL_RESULTADO = range(4)
NO_LO_ADMITE = f"Este servidor de {APP} todavía no admite cambiar capas ya subidas."


def menu_de_ajustar(menu, capa, iface, padre=None):
    """La opción en el menú de una capa de GCC."""
    if not A.es_de_gcc(capa):
        return
    accion = menu.addAction(f"{TITULO}…")
    elegidas = [c.id() for c in iface.layerTreeView().selectedLayers() if A.es_de_gcc(c)]
    if capa.id() not in elegidas:
        elegidas = [capa.id()]
    # Fuera de la acción del menú: QGIS lo borra al cerrarlo (gui/filtro_partes.py).
    accion.triggered.connect(lambda _=False: QTimer.singleShot(0, lambda: abrir(elegidas, padre)))


def abrir(ids, padre=None):
    capas = [c for c in (QgsProject.instance().mapLayer(i) for i in ids) if A.es_de_gcc(c)]
    if not capas:
        return
    dialogo = AjustarCapasDialog(capas, padre)
    try:
        dialogo.exec()
    finally:
        dialogo.deleteLater()


def _nombres_de_mapas(capas):
    """``{(conexión, map_id): nombre}``, para quitar el grupo del mapa de la carpeta."""
    nombres = {}
    for conexion in {c.dataProvider().layer_uri.connection for c in capas}:
        cliente = connections.client_for(conexion)
        if cliente is None:
            continue
        try:
            for mapa in cliente.maps():
                nombres[(conexion, mapa.get("id"))] = mapa.get("name")
        except GeosianError:
            pass
    return nombres


class AjustarCapasDialog(QDialog):
    def __init__(self, capas, parent=None):
        super().__init__(parent)
        self.capas = capas
        self.mapas = _nombres_de_mapas(capas)
        self.setWindowTitle(TITULO)
        self.setMinimumWidth(820)

        explicacion = QLabel(
            f"Las capas de {APP} de la lista se quedan en la web con los colores que tienen aquí "
            "y en la carpeta que les toca por sus grupos en el panel de capas (sin el grupo del "
            "mapa; fuera de todo grupo, en la raíz). Los colores de la web se sustituyen. Solo "
            "se llevan los de símbolo único y por categorías."
        )
        explicacion.setWordWrap(True)

        self.con_colores = QCheckBox("Colores")
        self.con_colores.setChecked(True)
        self.con_carpeta = QCheckBox("Carpeta")
        self.con_carpeta.setChecked(True)
        for casilla in (self.con_colores, self.con_carpeta):
            casilla.toggled.connect(self._rellenar)
        casillas = QHBoxLayout()
        casillas.addWidget(QLabel("Enviar:"))
        casillas.addWidget(self.con_colores)
        casillas.addWidget(self.con_carpeta)
        casillas.addStretch(1)

        self.tabla = QTableWidget(len(capas), 4)
        self.tabla.setHorizontalHeaderLabels(["Capa", "Qué se manda", "Aviso", "Resultado"])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        cabecera = self.tabla.horizontalHeader()
        for col in (COL_QUE, COL_AVISO):
            cabecera.setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)

        self.botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Close)
        self.enviar_boton = self.botones.button(QDialogButtonBox.StandardButton.Ok)
        self.enviar_boton.setText("Enviar")
        self.botones.accepted.connect(self.enviar)
        self.botones.rejected.connect(self.reject)

        caja = QVBoxLayout(self)
        caja.addWidget(explicacion)
        caja.addLayout(casillas)
        caja.addWidget(self.tabla)
        caja.addWidget(self.botones)

        self.envios = []
        self._rellenar()

    def _nombre_mapa(self, capa):
        uri = capa.dataProvider().layer_uri
        return self.mapas.get((uri.connection, uri.map_id))

    def _rellenar(self):
        self.envios = []
        for fila, capa in enumerate(self.capas):
            datos, avisos = A.envio(capa, self._nombre_mapa(capa),
                                    colores=self.con_colores.isChecked(), carpeta=self.con_carpeta.isChecked())
            self.envios.append(datos)
            for col, texto in ((COL_CAPA, capa.name()), (COL_QUE, A.describir(datos) or "nada"),
                               (COL_AVISO, " ".join(avisos)), (COL_RESULTADO, "")):
                item = QTableWidgetItem(texto)
                item.setToolTip(texto)
                self.tabla.setItem(fila, col, item)
        self.tabla.resizeColumnToContents(COL_CAPA)
        self.enviar_boton.setEnabled(any(self._con_algo(d) for d in self.envios))

    @staticmethod
    def _con_algo(datos):
        return "estilos" in datos or "carpeta" in datos

    def enviar(self):
        """Una petición por capa; el resultado de cada una en su fila."""
        self.enviar_boton.setEnabled(False)
        self.con_colores.setEnabled(False)
        self.con_carpeta.setEnabled(False)
        hechas = 0
        for fila, (capa, datos) in enumerate(zip(self.capas, self.envios)):
            if not self._con_algo(datos):
                self._resultado(fila, "Nada que mandar")
                continue
            uri = capa.dataProvider().layer_uri
            cliente = connections.client_for(uri.connection)
            if cliente is None:
                self._resultado(fila, "Sin sesión en la conexión: vuelve a entrar.")
                continue
            try:
                cliente.ajustar_capa(uri.map_id, uri.layer_id, datos)
            except NotFoundError as exc:
                # Un servidor sin el endpoint responde 404 sin el «error» de la API.
                self._resultado(fila, str(exc.args[0]) if b'"error"' in (exc.body or b"") else NO_LO_ADMITE)
                continue
            except GeosianError as exc:
                self._resultado(fila, str(exc.args[0]) if exc.args else str(exc))
                continue
            hechas += 1
            self._resultado(fila, "Hecho")
        self.botones.button(QDialogButtonBox.StandardButton.Close).setFocus()
        return hechas

    def _resultado(self, fila, texto):
        item = QTableWidgetItem(texto)
        item.setToolTip(texto)
        self.tabla.setItem(fila, COL_RESULTADO, item)
