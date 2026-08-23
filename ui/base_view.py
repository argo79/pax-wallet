"""
Base View - Widget con layout a split per liste con dettaglio
"""

from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *
from .translations import get_translation


class ListViewWithDetail(QWidget):
    """
    Widget base con layout:
      - Top-left: controlli (filtri, pulsanti)
      - Top-right: dettaglio dell'elemento selezionato
      - Bottom: lista/output (QListWidget)
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.language = "en"
        self.setup_ui()

    def setup_ui(self):
        # Layout principale CON MARGINI UNIFORMI
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(30, 30, 30, 30)
        main_layout.setSpacing(0)
        
        # Splitter verticale
        self.splitter = QSplitter(Qt.Vertical)
        self.splitter.setChildrenCollapsible(False)
        
        # Widget superiore: controlli a sinistra, dettaglio a destra
        top_widget = QWidget()
        top_layout = QHBoxLayout(top_widget)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(10)
        
        # Controlli (sinistra)
        self.controls_widget = QWidget()
        self.controls_layout = QVBoxLayout(self.controls_widget)
        self.controls_layout.setContentsMargins(0, 0, 0, 0)
        self.controls_layout.setAlignment(Qt.AlignTop)
        self.controls_layout.setSpacing(8)
        
        # Dettaglio (destra)
        self.detail_widget = QWidget()
        self.detail_widget.setObjectName("detail_panel")
        self.detail_layout = QVBoxLayout(self.detail_widget)
        self.detail_layout.setContentsMargins(0, 0, 0, 0)
        self.detail_layout.setSpacing(4)
        
        # Titolo del dettaglio (allineato in alto)
        self.detail_title = QLabel(f"◈ {get_translation(self.language, 'details').upper()}")
        self.detail_title.setObjectName("detail_title")
        self.detail_layout.addWidget(self.detail_title, 0, Qt.AlignTop)
        
        # Area di dettaglio: si espande per riempire lo spazio disponibile
        self.detail_text = QTextEdit()
        self.detail_text.setReadOnly(True)
        self.detail_text.setObjectName("detail_text")
        self.detail_text.setFont(QFont("Courier New", 10))
        self.detail_text.setMinimumHeight(100)
        # RIMOSSO il limite massimo: ora il campo usa tutto lo spazio verticale
        # self.detail_text.setMaximumHeight(200)
        self.detail_layout.addWidget(self.detail_text, 1)  # stretch factor 1
        
        # Aggiungi controlli e dettaglio al layout superiore
        top_layout.addWidget(self.controls_widget, 3)
        top_layout.addWidget(self.detail_widget, 2)
        
        # Widget inferiore: lista
        self.output_widget = QWidget()
        self.output_layout = QVBoxLayout(self.output_widget)
        self.output_layout.setContentsMargins(0, 0, 0, 0)
        
        # COMPATIBILITÀ: list_layout come alias
        self.list_layout = self.output_layout
        
        # Aggiungi al splitter
        self.splitter.addWidget(top_widget)
        self.splitter.addWidget(self.output_widget)
        
        # Proporzioni verticali
        self.splitter.setSizes([250, 500])
        
        # Layout principale
        main_layout.addWidget(self.splitter)
    
    def update_language(self, language):
        """Aggiorna la lingua del componente"""
        self.language = language
        self.detail_title.setText(f"◈ {get_translation(language, 'details').upper()}")
    
    def set_detail_text(self, text):
        """Imposta il dettaglio in formato testo semplice"""
        self.detail_text.setPlainText(text)
    
    def set_detail_html(self, html):
        """Imposta il dettaglio in formato HTML"""
        self.detail_text.setHtml(html)
    
    def clear_detail(self):
        """Pulisce il dettaglio"""
        self.detail_text.clear()