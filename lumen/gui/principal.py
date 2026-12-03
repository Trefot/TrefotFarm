"""Ventana principal: menu lateral con paginas, barra de estado y actualizaciones obligatorias."""

import sys
import threading

from PyQt5.QtCore import QObject, QProcess, QSize, Qt, QTimer, pyqtSignal, QPropertyAnimation, QEasingCurve
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import lumen
from lumen import accesos, actualizador, admin, config, ventana
from lumen.control import control
from lumen.gui import iconos, tema
from lumen.gui.arranque import EMBLEMA
from lumen.gui.paginas.actualizaciones import PantallaBloqueo
from lumen.gui.paginas.ajustes import PaginaAjustes
from lumen.gui.paginas.ayuda import PaginaAyuda
from lumen.gui.paginas.farmear import PaginaFarmear
from lumen.gui.paginas.equipos import PaginaEquipos
from lumen.gui.paginas.inicio import PaginaInicio
from lumen.gui.paginas.resumen import PaginaResumen, PaginaContenidos, PaginaPlan, PaginaMisEquipos, PaginaObjetivos
from lumen.gui.paginas.laboratorio import PaginaLaboratorio
from lumen.gui.paginas.personajes import PaginaPersonajes
from lumen.gui.paginas.recompensas import PaginaRecompensas
from lumen.gui.puente import Puente
from lumen.rutas import RAIZ

MINUTOS_ENTRE_REVISIONES = 30
SEGUNDOS_PUBLICAR = 20  # al abrir, despues de buscar actualizaciones (los dos usan git)
SEGUNDOS_HEROES = 60  # al abrir, despues de publicar (tambien usa git)
SEGUNDOS_PROPIAS = 120  # al abrir, despues de los heroes (tambien usa git)

# El usuario (2026-11-24): fuera Inicio, Mis equipos y Objetivos (los equipos y las metas ya estan en Sesion en
# directo); Contenidos es la pagina de inicio y la actualizacion va abajo, pequena, junto a la version.
MENU = [
    ("contenidos", "Contenidos"),
    ("farmear", "Sesión en directo"), ("plan", "Plan del día"),
    ("personajes", "Personajes"), ("ajustes", "Ajustes"), ("ayuda", "Ayuda"),
    ("equipos", "Editor de equipos"), ("recompensas", "Botín"),
    ("laboratorio", "Laboratorio"),
]
SOLO_ADMIN = {"equipos", "recompensas", "laboratorio"}  # lo demas esta en Farmear


class _Senales(QObject):
    revision = pyqtSignal(object)  # actualizador.Estado
    progreso = pyqtSignal(str)
    fin_update = pyqtSignal(bool, str)
    publicado = pyqtSignal(object, str)  # publicar.Resultado, error
    heroes = pyqtSignal(object, str, bool)  # heroes_nuevos.Resultado, error, manual
    propias = pyqtSignal(object, str)  # imagenes propias subidas (lista), error


class VentanaPrincipal(QMainWindow):
    def __init__(self):
        super().__init__()
        self.version_cargada = lumen.__version__  # la que esta corriendo (la del disco puede ser mas nueva)
        self.setWindowTitle(f"LumenFarm v{self.version_cargada}")
        self.setFixedSize(1100, 800)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, False)
        self.puente = Puente()
        self.senales = _Senales()
        self.estado_update: actualizador.Estado | None = None
        self.update_bloqueante = False
        self.actualizando = False
        self.revisando = False
        self.publicando = False

        central = QWidget()
        raiz = QVBoxLayout(central)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        fila = QHBoxLayout()
        fila.setSpacing(0)

        # ---- menu lateral
        lateral = QFrame(objectName="lateral")
        lateral.setFixedWidth(210)
        capa_lat = QVBoxLayout(lateral)
        capa_lat.setContentsMargins(8, 14, 8, 12)
        capa_lat.setSpacing(4)
        emblema = QLabel(alignment=Qt.AlignCenter)
        emblema.setPixmap(QPixmap(str(EMBLEMA)).scaled(58, 58, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        emblema.setToolTip(f"Lumen Farm v{self.version_cargada}")
        capa_lat.addWidget(emblema)
        capa_lat.addWidget(QLabel("LUMEN", objectName="marca", alignment=Qt.AlignCenter))
        if tema.SKIN.saludo:
            adorno = QLabel(alignment=Qt.AlignCenter)
            adorno.setPixmap(iconos.pixmap(tema.SKIN.icono, 22, tema.ACENTO))
            adorno.setToolTip(tema.SKIN.saludo)
            capa_lat.addWidget(adorno)
        capa_lat.addSpacing(6)
        capa_lat.addWidget(QFrame(objectName="separador_oro"))
        capa_lat.addSpacing(6)
        self.grupo = QButtonGroup(self, exclusive=True)
        self.botones: dict[str, QToolButton] = {}
        self.insignias: dict[str, QLabel] = {}
        self.rotulo_admin = None
        for clave, texto in MENU:
            seccion = {"contenidos": "JUGAR", "personajes": "COLECCIÓN", "ajustes": "APLICACIÓN", "equipos": "ADMINISTRACIÓN"}.get(clave)
            if seccion:
                rotulo = QLabel(seccion, objectName="eyebrow")
                capa_lat.addWidget(rotulo)
                if clave == "equipos":
                    self.rotulo_admin = rotulo
            b = QToolButton(objectName="menu", checkable=True, text=texto)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setIcon(iconos.icono(clave, tema.TENUE, tema.ACENTO))
            b.setIconSize(QSize(24, 24))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _, c=clave: self.navegar(c))
            self.grupo.addButton(b)
            self.botones[clave] = b
            insignia = QLabel(b, objectName="insignia")  # punto rojo en la esquina del boton
            insignia.move(132 if tema.SKIN.moderno else 52, 2)
            insignia.hide()
            self.insignias[clave] = insignia
            capa_lat.addWidget(b)
        capa_lat.addStretch()
        scroll_menu = QScrollArea(widgetResizable=True, frameShape=QFrame.NoFrame)
        scroll_menu.setFixedWidth(212)
        scroll_menu.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_menu.setWidget(lateral)
        fila.addWidget(scroll_menu)

        # ---- paginas
        self.pila = QStackedWidget()
        self.transicion = None
        if tema.SKIN.id == "taberna_viva":
            self.velo = QGraphicsOpacityEffect(self.pila)
            self.velo.setOpacity(1.0)
            self.velo.setEnabled(False)
            self.pila.setGraphicsEffect(self.velo)
            self.transicion = QPropertyAnimation(self.velo, b"opacity", self)
            self.transicion.setDuration(160)
            self.transicion.setEasingCurve(QEasingCurve.OutCubic)
            self.transicion.finished.connect(lambda: self.velo.setEnabled(False))
        self.farmear = PaginaFarmear(self)
        self.paginas = {
            "inicio": PaginaResumen(self),
            "preparar": PaginaInicio(self),
            "contenidos": PaginaContenidos(self),
            "plan": PaginaPlan(self),
            "mis_equipos": PaginaMisEquipos(self),
            "objetivos": PaginaObjetivos(self),
            "farmear": self.farmear,
            "laboratorio": PaginaLaboratorio(self),
            "personajes": PaginaPersonajes(self),
            "equipos": PaginaEquipos(self),
            "recompensas": PaginaRecompensas(self),
            "ayuda": PaginaAyuda(self),
            "ajustes": PaginaAjustes(self),
        }
        for pagina in self.paginas.values():
            self.pila.addWidget(pagina)
        self.bloqueo = PantallaBloqueo(self)
        self.pila.addWidget(self.bloqueo)
        fila.addWidget(self.pila, 1)
        raiz.addLayout(fila, 1)

        # ---- barra inferior
        barra = QFrame(objectName="barra")
        capa_barra = QHBoxLayout(barra)
        capa_barra.setContentsMargins(14, 4, 14, 4)
        self.barra_juego = QLabel()
        self.barra_bot = QLabel()
        self.barra_update = QPushButton(objectName="chico")
        self.barra_update.setFlat(True)
        self.barra_update.setCursor(Qt.PointingHandCursor)
        self.barra_update.clicked.connect(self._clic_version)
        capa_barra.addWidget(self.barra_juego)
        capa_barra.addWidget(QLabel("·"))
        capa_barra.addWidget(self.barra_bot)
        capa_barra.addStretch()
        capa_barra.addWidget(self.barra_update)
        raiz.addWidget(barra)
        self.setCentralWidget(central)

        # ---- senales
        self.senales.revision.connect(self._resultado_revision)
        self.senales.progreso.connect(self.bloqueo.mensaje)
        self.senales.fin_update.connect(self._fin_update)
        self.senales.publicado.connect(self._fin_publicar)
        self.senales.heroes.connect(self._fin_heroes)
        self.senales.propias.connect(self._fin_propias)
        self.puente.terminado.connect(self._bot_terminado)
        self.puente.estado.connect(lambda _: self._barra())

        QTimer(self, timeout=self._barra, interval=2000).start()
        QTimer(self, timeout=self.buscar_updates, interval=MINUTOS_ENTRE_REVISIONES * 60 * 1000).start()
        self.puente.escuchar_teclas()
        self.puente.escucha.aplicar_ajustes()
        self.navegar("contenidos")
        self.refrescar_insignias()
        self.aplicar_modo_admin()
        self._barra()
        self.farmear.escribir("LumenFarm listo.", "ok")
        QTimer.singleShot(300, self.buscar_updates)
        QTimer.singleShot(SEGUNDOS_PUBLICAR * 1000, self.publicar)  # lo que no se pudo subir antes
        # Heroes nuevos de 7dshub: se mira cada hora si toca (un jueves de cada dos), y al abrir tras publicar
        QTimer.singleShot(SEGUNDOS_HEROES * 1000, self.buscar_heroes)
        QTimer(self, timeout=self.buscar_heroes, interval=60 * 60 * 1000).start()
        # Imagenes propias en vez de las ajenas: el admin las sube al abrir y cada hora, sin farmear
        QTimer.singleShot(SEGUNDOS_PROPIAS * 1000, self.subir_propias)
        QTimer(self, timeout=self.subir_propias, interval=60 * 60 * 1000).start()
        accesos.migrar_viejos()
        if not config.obtener("asistente_visto"):
            QTimer.singleShot(700, self.abrir_asistente)
        elif not config.obtener("acceso_ofrecido"):
            QTimer.singleShot(900, self.ofrecer_acceso)

    # ---------------------------------------------------------------- navegacion
    def navegar(self, clave: str):
        if clave in SOLO_ADMIN and not admin.activo():
            return
        if self.update_bloqueante:
            self.mostrar_bloqueo()
            return
        pagina = self.paginas[clave]
        boton = self.botones.get("contenidos" if clave == "preparar" else clave)
        if boton is not None:  # Inicio, Mis equipos y Objetivos ya no estan en el menu (siguen por dentro)
            boton.setChecked(True)
        self.pila.setCurrentWidget(pagina)
        pagina.al_mostrar()
        if self.transicion is not None:
            self.transicion.stop()
            self.velo.setEnabled(True)
            self.transicion.setStartValue(0.72)
            self.transicion.setEndValue(1.0)
            self.transicion.start()

    def refrescar_insignias(self):
        pass  # el aviso de actualizacion esta en el boton de la version, abajo a la derecha

    def _insignia(self, clave: str, texto: str):
        if clave not in self.insignias:
            return
        self.insignias[clave].setText(texto)
        self.insignias[clave].setVisible(bool(texto) and (clave not in SOLO_ADMIN or bool(config.obtener("modo_admin"))))

    def aplicar_modo_admin(self):
        """Muestra u oculta las herramientas de administrador del menu."""
        autorizado = admin.activo()
        self.rotulo_admin.setVisible(autorizado)
        for clave in SOLO_ADMIN:
            self.botones[clave].setVisible(autorizado)
            self.insignias[clave].setVisible(autorizado and bool(self.insignias[clave].text()))
        if not autorizado:
            self.paginas["laboratorio"].revocar()
        if not autorizado and self.pila.currentWidget() in (self.paginas[c] for c in SOLO_ADMIN):
            self.navegar("contenidos")

    def ajustes_guardados(self):
        self.aplicar_modo_admin()
        self.farmear.actualizar_ayuda_teclas()
        self.puente.escucha.aplicar_ajustes()
        self._barra()

    def _barra(self):
        if not admin.activo() and self.pila.currentWidget() in (self.paginas[c] for c in SOLO_ADMIN):
            self.aplicar_modo_admin()
        tam = ventana.tamano_actual()
        if tam is None:
            self.barra_juego.setText(f"<span style='color:{tema.ERROR}'>●</span> Juego cerrado")
        else:
            ok = ventana.tamano_correcto(tam)
            color = tema.OK if ok else tema.AVISO
            self.barra_juego.setText(f"<span style='color:{color}'>●</span> Juego {tam[0]}x{tam[1]}")
        if self.puente.corriendo:
            estado = "en pausa" if control.en_pausa else control.estado_actual
            self.barra_bot.setText(f"<span style='color:{tema.OK}'>●</span> Bot: {estado}")
        else:
            self.barra_bot.setText("Bot detenido")
        est = self.estado_update
        version = self.version_cargada
        aviso = False
        if self.reinicio_pendiente:
            texto, aviso = f"v{actualizador.version_local()} instalada · reiniciar", True
            ayuda = "Reinicia Lumen para usar la versión nueva."
        elif est and est.hay_update:
            texto, aviso = f"⟳ Actualizar a v{est.version_remota}", True
            ayuda = "Hay una versión nueva: clic para instalarla."
        elif est and est.error:
            texto, ayuda = f"v{version} · {est.error}", "Clic para volver a buscar actualizaciones."
        else:
            texto = f"v{version} · al día" if est else f"v{version}"
            ayuda = "Clic para buscar actualizaciones."
        rama = actualizador._rama_aplicada()
        if rama != actualizador.RAMA:  # el administrador esta probando un PR (Ajustes)
            texto, aviso = f"{texto} · probando {rama.removeprefix(actualizador.PREFIJO_PRUEBAS)}", True
            ayuda += f"\nEstás probando la rama {rama}. Para volver: Ajustes → Administrador → Volver a master."
        self.barra_update.setText(texto)
        self.barra_update.setToolTip(ayuda)
        self.barra_update.setStyleSheet(f"color: {tema.AVISO if aviso else tema.TENUE}; border: none;"
                                        f"{' font-weight: 700;' if aviso else ''}")

    # ------------------------------------------------------------ actualizaciones
    @property
    def reinicio_pendiente(self) -> bool:
        """Los archivos del disco son de una version distinta a la que esta corriendo."""
        try:
            return actualizador.version_local() != self.version_cargada
        except OSError:
            return False

    def _clic_version(self):
        """La version de abajo a la derecha: instala la actualizacion si la hay; si no, busca."""
        if self.reinicio_pendiente or (self.estado_update and self.estado_update.hay_update):
            self.accion_actualizar()
        else:
            self.buscar_updates(manual=True)

    def accion_actualizar(self):
        """Boton Actualizar de Inicio: reinicia si la version nueva ya esta en disco; si no, actualiza."""
        if self.reinicio_pendiente:
            if self.puente.corriendo:
                QMessageBox.information(self, "Reiniciar", "Deten el bot antes de reiniciar.")
                return
            self._reiniciar()
        else:
            self.mostrar_bloqueo()

    def _refrescar_actualizaciones(self):
        for clave in ("inicio", "ajustes"):
            self.paginas[clave].actualizaciones.refrescar()

    def buscar_updates(self, manual: bool = False):
        if self.revisando or self.actualizando:
            return
        self.revisando = True
        self._refrescar_actualizaciones()
        if manual:
            self.paginas["inicio"].refrescar()

        def revisar():
            try:
                estado = actualizador.revisar()
            except Exception as e:  # nunca romper la interfaz por esto
                estado = actualizador.Estado(version_local=actualizador.version_local(), error=str(e))
            self.senales.revision.emit(estado)

        threading.Thread(target=revisar, daemon=True).start()

    def publicar(self):
        """Modo administrador: sube solos a la base de todos los equipos, heroes nuevos y retratos de artwork
        de este PC (sin pasar por el chat)."""
        if not config.obtener("modo_admin") or self.publicando or self.actualizando or self.revisando:
            return
        from lumen import publicar

        local = publicar.leer_local()
        if local.vacio():
            return
        self.publicando = True

        def correr():
            try:
                self.senales.publicado.emit(publicar.publicar(local), "")
            except Exception as e:  # sin permiso, sin internet...: se reintenta la proxima vez
                self.senales.publicado.emit(None, str(e))

        threading.Thread(target=correr, daemon=True).start()

    def buscar_heroes(self, manual: bool = False):
        """Modo administrador: heroes nuevos de 7dshub a la base de todos (lumen/heroes_nuevos.py). Solo mira la
        pagina el jueves que toca, o al pulsar "Buscar héroes nuevos" en Ajustes (banners cortos)."""
        if not config.obtener("modo_admin") or self.publicando or self.actualizando or self.revisando:
            if manual:
                QMessageBox.information(self, "Héroes nuevos", "Ahora estoy usando git; prueba en un minuto.")
            return
        from lumen import heroes_nuevos, publicar
        from lumen.rutas import RAIZ

        self.publicando = True
        if manual:
            self.paginas["ajustes"].pintar_heroes("Buscando en 7dshub…")

        def correr():
            try:
                hecho = heroes_nuevos.revisar(RAIZ, publicar.subir_heroes_7dshub, forzar=manual)
                self.senales.heroes.emit(hecho, "", manual)
            except Exception as e:  # sin internet, 7dshub cambio, sin permiso de git...: otro dia
                self.senales.heroes.emit(None, str(e), manual)

        threading.Thread(target=correr, daemon=True).start()

    def _fin_heroes(self, hecho, error: str, manual: bool):
        self.publicando = False
        ajustes = self.paginas["ajustes"]
        if error:
            self.farmear.escribir(f"No pude traer los héroes nuevos de 7dshub (lo reintento otro día): {error}", "aviso")
            ajustes.pintar_heroes(f"Falló: {error}")
            return
        if hecho.nuevos:
            self.farmear.escribir("Héroes nuevos de 7dshub publicados para todos: " + ", ".join(hecho.nuevos)
                                  + ". Llegan con la próxima actualización.", "ok")
            ajustes.pintar_heroes("Publicados: " + ", ".join(hecho.nuevos))
            self.buscar_updates()
        elif hecho.revisado:
            if manual:
                self.farmear.escribir("7dshub no tiene héroes nuevos que falten en Lumen.", "info")
            ajustes.pintar_heroes("Sin héroes nuevos. " + (f"Vuelve a mirar el {hecho.proxima.strftime('%d/%m')}."
                                                          if hecho.proxima else ""))

    def subir_propias(self):
        """Modo administrador: sube las imagenes propias recortadas al farmear (lumen/propias.py). Nunca mientras
        el bot corre ni pide actualizar: llegan a todos con la siguiente actualizacion normal."""
        if (not config.obtener("modo_admin") or self.puente.corriendo or self.publicando or self.actualizando
                or self.revisando):
            return
        from lumen import propias, publicar

        if not propias.pendientes():
            return
        self.publicando = True

        def correr():
            try:
                self.senales.propias.emit(publicar.subir_imagenes_propias(), "")
            except Exception as e:  # sin internet, sin permiso: se reintenta en una hora
                self.senales.propias.emit(None, str(e))

        threading.Thread(target=correr, daemon=True).start()

    def _fin_propias(self, hechas, error: str):
        self.publicando = False
        from lumen import propias

        if error:
            self.farmear.escribir(f"No pude subir las imágenes propias (lo reintento en una hora): {error}", "aviso")
        elif hechas:
            listas, total = propias.progreso()
            self.farmear.escribir(f"Subí {len(hechas)} imágenes propias en lugar de las antiguas "
                                  f"({listas} de {total}).", "ok")

    def _fin_publicar(self, hecho, error: str):
        self.publicando = False
        if error:
            self.farmear.escribir(f"No pude publicar para todos (lo reintento al abrir Lumen): {error}", "aviso")
        elif hecho:
            self.farmear.escribir(f"Publicado para todos: {hecho.texto()}. Llega con la próxima actualización.", "ok")
            self.buscar_updates()

    def _resultado_revision(self, estado):
        self.revisando = False
        self.estado_update = estado
        if estado.aviso:  # p. ej. el PR que se probaba ya esta aprobado: vuelta a master
            self.farmear.escribir(estado.aviso, "aviso")
        self._refrescar_actualizaciones()
        self.refrescar_insignias()
        self._barra()
        self.paginas["inicio"].refrescar()
        self.paginas["contenidos"].refrescar()
        if estado.hay_update and not self.update_bloqueante:
            self.update_bloqueante = True
            if self.puente.corriendo:
                control.parar_en_zona_segura = True
                self.farmear.escribir(
                    f"Hay una actualizacion obligatoria (v{estado.version_remota}). "
                    "Termino la pelea actual y me detengo.", "aviso")
            self.mostrar_bloqueo()

    def mostrar_bloqueo(self):
        if not (self.estado_update and self.estado_update.hay_update):
            return
        self.update_bloqueante = True
        for b in self.botones.values():
            b.setEnabled(False)
        self.bloqueo.refrescar()
        self.pila.setCurrentWidget(self.bloqueo)

    def _bot_terminado(self):
        self._barra()
        QTimer.singleShot(5000, self.subir_propias)
        if self.update_bloqueante:
            self.bloqueo.refrescar()

    def aplicar_update(self):
        if self.puente.corriendo or self.actualizando:
            return
        self.actualizando = True
        self._refrescar_actualizaciones()
        self.bloqueo.boton.setEnabled(False)

        def correr():
            try:
                resumen = actualizador.actualizar(self.senales.progreso.emit)
                self.senales.fin_update.emit(True, resumen)
            except Exception as e:
                self.senales.fin_update.emit(False, str(e))

        threading.Thread(target=correr, daemon=True).start()

    def _fin_update(self, ok: bool, texto: str):
        self.actualizando = False
        self._refrescar_actualizaciones()
        if not ok:
            self.bloqueo.mensaje(f"No se pudo actualizar: {texto}")
            self.bloqueo.boton.setEnabled(True)
            return
        self.bloqueo.mensaje(texto + "  Reiniciando...")
        QTimer.singleShot(1200, self._reiniciar)

    def abrir_asistente(self):
        if self.update_bloqueante or self.actualizando:
            return  # primero la actualizacion obligatoria; el asistente sale al volver a abrir
        from lumen.gui.asistente import Asistente

        asistente = Asistente(self)
        asistente.exec_()
        if asistente.crear_acceso.isVisible() and asistente.crear_acceso.isChecked():
            self.crear_acceso(silencioso=True)
        config.guardar({"acceso_ofrecido": True})
        self.paginas["personajes"].al_mostrar()
        self.navegar("contenidos")

    def ofrecer_acceso(self):
        """Una sola vez, a quien ya tenia el bot antes de que existieran los accesos directos."""
        config.guardar({"acceso_ofrecido": True})
        if self.update_bloqueante or accesos.existen():
            return
        r = QMessageBox.question(self, "Acceso directo",
                                 "¿Creo un acceso directo a Lumen Farm en el escritorio y en el menú Inicio?\n\n"
                                 "Así lo abres con doble clic, con su icono, sin buscar la carpeta.")
        if r == QMessageBox.Yes:
            self.crear_acceso()

    def crear_acceso(self, silencioso: bool = False):
        try:
            accesos.crear()
        except Exception as error:
            QMessageBox.warning(self, "Acceso directo", f"No pude crear el acceso directo: {error}")
            return
        if not silencioso:
            QMessageBox.information(self, "Acceso directo",
                                    "Listo: tienes \"Lumen Farm\" en el escritorio y en el menú Inicio.")

    def _reiniciar(self):
        QProcess.startDetached(sys.executable, [str(RAIZ / "LumenFarm.pyw")], str(RAIZ))
        QApplication.quit()

    def closeEvent(self, evento):
        if self.puente.corriendo:
            r = QMessageBox.question(self, "Cerrar", "El bot esta farmeando. ¿Detenerlo y cerrar?")
            if r != QMessageBox.Yes:
                evento.ignore()
                return
            control.detener()
            self.puente.hilo.join(timeout=3)
        evento.accept()
