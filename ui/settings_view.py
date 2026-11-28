"""
Settings View - Impostazioni completo
Include: password, network, gateway config, wallet config, sync, skin, lingua
"""

from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *
from .translations import get_translation
import json
from pathlib import Path
from paths import config_path as app_config_path


class SettingsView(QWidget):
    def __init__(self, main_window):
        super().__init__()
        self.main = main_window
        self.language = "en"
        self.setup_ui()
    
    def t(self, key):
        """Helper per la traduzione"""
        return get_translation(self.language, key)
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)
        
        self.title_label = QLabel(self.t("settings"))
        self.title_label.setObjectName("view_title")
        layout.addWidget(self.title_label)
        
        # Scroll area per contenere tutto
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        scroll_layout.setSpacing(15)
        
        # ========================================
        # CAMBIA PASSWORD
        # ========================================
        self.pwd_group = QGroupBox(f"◈ {self.t('change_password')}")
        self.pwd_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        pwd_layout = QFormLayout(self.pwd_group)
        
        # Etichette memorizzate per aggiornamento
        self.old_pwd_label = QLabel(f"{self.t('old_password').upper()}:")
        self.new_pwd_label = QLabel(f"{self.t('new_password').upper()}:")
        self.confirm_pwd_label = QLabel(f"{self.t('confirm_password').upper()}:")
        
        self.old_pwd = QLineEdit()
        self.old_pwd.setEchoMode(QLineEdit.Password)
        self.old_pwd.setPlaceholderText(f"> {self.t('old_password')}")
        self.new_pwd = QLineEdit()
        self.new_pwd.setEchoMode(QLineEdit.Password)
        self.new_pwd.setPlaceholderText(f"> {self.t('new_password')}")
        self.confirm_pwd = QLineEdit()
        self.confirm_pwd.setEchoMode(QLineEdit.Password)
        self.confirm_pwd.setPlaceholderText(f"> {self.t('confirm_password')}")
        
        pwd_layout.addRow(self.old_pwd_label, self.old_pwd)
        pwd_layout.addRow(self.new_pwd_label, self.new_pwd)
        pwd_layout.addRow(self.confirm_pwd_label, self.confirm_pwd)
        
        self.change_btn = QPushButton(f"◈ {self.t('change').upper()}")
        self.change_btn.clicked.connect(self.change_password)
        pwd_layout.addRow("", self.change_btn)
        
        scroll_layout.addWidget(self.pwd_group)
        
        # ========================================
        # RETE - INTERNET / TOR
        # ========================================
        self.net_group = QGroupBox(f"◈ {self.t('network')}")
        self.net_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        net_layout = QVBoxLayout(self.net_group)
        
        # Internet
        internet_layout = QHBoxLayout()
        self.internet_label = QLabel(f"{self.t('internet').upper()}:")
        internet_layout.addWidget(self.internet_label)
        self.internet_status = QLabel("?")
        self.internet_status.setObjectName("status")
        internet_layout.addWidget(self.internet_status)
        internet_layout.addStretch()
        self.internet_toggle = QPushButton(f"◈ {self.t('toggle')}")
        self.internet_toggle.clicked.connect(self.toggle_internet)
        internet_layout.addWidget(self.internet_toggle)
        net_layout.addLayout(internet_layout)
        
        # TOR
        tor_layout = QHBoxLayout()
        self.tor_label = QLabel(f"{self.t('tor').upper()}: ")
        tor_layout.addWidget(self.tor_label)
        self.tor_status = QLabel("?")
        self.tor_status.setObjectName("status")
        tor_layout.addWidget(self.tor_status)
        tor_layout.addStretch()
        self.tor_toggle = QPushButton(f"◈ {self.t('toggle')}")
        self.tor_toggle.clicked.connect(self.toggle_tor)
        tor_layout.addWidget(self.tor_toggle)
        net_layout.addLayout(tor_layout)
        
        # TOR Port
        tor_port_layout = QHBoxLayout()
        self.tor_port_label = QLabel(f"{self.t('tor_port')}:")
        tor_port_layout.addWidget(self.tor_port_label)
        self.tor_port_input = QLineEdit()
        self.tor_port_input.setPlaceholderText("9050")
        self.tor_port_input.setFixedWidth(80)
        tor_port_layout.addWidget(self.tor_port_input)
        tor_port_layout.addStretch()
        self.tor_port_btn = QPushButton(f"◈ {self.t('apply')}")
        self.tor_port_btn.clicked.connect(self.set_tor_port)
        tor_port_layout.addWidget(self.tor_port_btn)
        net_layout.addLayout(tor_port_layout)
        
        scroll_layout.addWidget(self.net_group)
        
        # ========================================
        # CONFIGURAZIONE GATEWAY
        # ========================================
        self.gw_group = QGroupBox(f"◈ {self.t('gateway_config')}")
        self.gw_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        gw_layout = QFormLayout(self.gw_group)
        
        # Etichette memorizzate
        self.gw_name_label = QLabel(f"{self.t('gateway_name')}:")
        self.announce_interval_label = QLabel(f"{self.t('announce_interval')}:")
        self.ledger_check_interval_label = QLabel(f"{self.t('ledger_check_interval')}:")
        self.ledger_timeout_label = QLabel(f"{self.t('ledger_timeout')}:")
        self.query_interval_label = QLabel(f"{self.t('query_interval')}:")
        self.max_peers_to_query_label = QLabel(f"{self.t('max_peers_to_query')}:")
        self.max_hops_for_query_label = QLabel(f"{self.t('max_hops_for_query')}:")
        self.query_timeout_label = QLabel(f"{self.t('query_timeout')}:")
        self.discover_since_label = QLabel(f"{self.t('discover_since')}:")
        
        self.gw_name = QLineEdit()
        self.gw_name.setPlaceholderText("gateway-TEST")
        gw_layout.addRow(self.gw_name_label, self.gw_name)
        
        self.announce_interval = QSpinBox()
        self.announce_interval.setRange(10, 3600)
        self.announce_interval.setSuffix(" sec")
        gw_layout.addRow(self.announce_interval_label, self.announce_interval)
        
        self.ledger_check_interval = QSpinBox()
        self.ledger_check_interval.setRange(60, 86400)
        self.ledger_check_interval.setSuffix(" sec")
        gw_layout.addRow(self.ledger_check_interval_label, self.ledger_check_interval)
        
        self.ledger_timeout = QSpinBox()
        self.ledger_timeout.setRange(1, 60)
        self.ledger_timeout.setSuffix(" sec")
        gw_layout.addRow(self.ledger_timeout_label, self.ledger_timeout)
        
        self.query_interval = QSpinBox()
        self.query_interval.setRange(60, 86400)
        self.query_interval.setSuffix(" sec")
        gw_layout.addRow(self.query_interval_label, self.query_interval)
        
        self.max_peers_to_query = QSpinBox()
        self.max_peers_to_query.setRange(1, 50)
        gw_layout.addRow(self.max_peers_to_query_label, self.max_peers_to_query)
        
        self.max_hops_for_query = QSpinBox()
        self.max_hops_for_query.setRange(1, 10)
        gw_layout.addRow(self.max_hops_for_query_label, self.max_hops_for_query)
        
        self.query_timeout = QSpinBox()
        self.query_timeout.setRange(5, 300)
        self.query_timeout.setSuffix(" sec")
        gw_layout.addRow(self.query_timeout_label, self.query_timeout)
        
        self.discover_since = QSpinBox()
        self.discover_since.setRange(60, 604800)
        self.discover_since.setSuffix(" sec")
        gw_layout.addRow(self.discover_since_label, self.discover_since)
        
        scroll_layout.addWidget(self.gw_group)
        
        # ========================================
        # CONFIGURAZIONE WALLET
        # ========================================
        self.w_group = QGroupBox(f"◈ {self.t('wallet_config')}")
        self.w_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        w_layout = QFormLayout(self.w_group)
        
        # Etichette memorizzate
        self.wallet_name_label = QLabel(f"{self.t('wallet_name')}:")
        self.wallet_announce_label = QLabel(f"{self.t('wallet_announce')}:")
        self.wallet_discover_label = QLabel(f"{self.t('wallet_discover')}:")
        
        self.wallet_name = QLineEdit()
        self.wallet_name.setPlaceholderText("wallet")
        w_layout.addRow(self.wallet_name_label, self.wallet_name)
        
        self.wallet_announce = QSpinBox()
        self.wallet_announce.setRange(10, 3600)
        self.wallet_announce.setSuffix(" sec")
        w_layout.addRow(self.wallet_announce_label, self.wallet_announce)
        
        self.wallet_discover = QSpinBox()
        self.wallet_discover.setRange(60, 604800)
        self.wallet_discover.setSuffix(" sec")
        w_layout.addRow(self.wallet_discover_label, self.wallet_discover)
        
        scroll_layout.addWidget(self.w_group)
        
        # ========================================
        # SYNC
        # ========================================
        self.sync_group = QGroupBox(f"◈ {self.t('sync')}")
        self.sync_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        sync_layout = QFormLayout(self.sync_group)
        
        # Etichette memorizzate
        self.peers_per_cycle_label = QLabel(f"{self.t('peers_per_cycle')}:")
        self.sync_timeout_label = QLabel(f"{self.t('sync_timeout')}:")
        
        self.peers_per_cycle = QSpinBox()
        self.peers_per_cycle.setRange(1, 20)
        sync_layout.addRow(self.peers_per_cycle_label, self.peers_per_cycle)
        
        self.sync_timeout = QSpinBox()
        self.sync_timeout.setRange(1, 60)
        self.sync_timeout.setSuffix(" sec")
        sync_layout.addRow(self.sync_timeout_label, self.sync_timeout)
        
        scroll_layout.addWidget(self.sync_group)
        
        # ========================================
        # BACKGROUND
        # ========================================
        self.bg_group = QGroupBox(f"◈ {self.t('background')}")
        self.bg_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        bg_layout = QHBoxLayout(self.bg_group)
        self.background_check = QCheckBox(self.t("background_mode"))
        bg_layout.addWidget(self.background_check)
        bg_layout.addStretch()
        scroll_layout.addWidget(self.bg_group)
        
        # ========================================
        # SKIN SELECTOR
        # ========================================
        self.skin_group = QGroupBox(f"🎨 {self.t('skin')}")
        self.skin_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        skin_layout = QHBoxLayout(self.skin_group)
        
        self.skin_label = QLabel(f"{self.t('theme')}:")
        self.skin_combo = QComboBox()

        available_skins = self.main.get_available_skins()
        for skin in available_skins:
            display_name = skin.capitalize()
            self.skin_combo.addItem(display_name, skin)

        current_skin = self.main.settings.value("skin", "dark")
        index = self.skin_combo.findData(current_skin)
        if index >= 0:
            self.skin_combo.setCurrentIndex(index)

        self.skin_combo.currentIndexChanged.connect(self.change_skin)
        skin_layout.addWidget(self.skin_label)
        skin_layout.addWidget(self.skin_combo)
        skin_layout.addStretch()
        scroll_layout.addWidget(self.skin_group)
        
        # ========================================
        # LINGUA
        # ========================================
        self.lang_group = QGroupBox(f"🌍 {self.t('language')}")
        self.lang_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        lang_layout = QHBoxLayout(self.lang_group)
        
        self.language_label = QLabel(f"{self.t('language')}:")
        self.lang_combo = QComboBox()
        # Solo lingue supportate
        self.lang_combo.addItems(["English", "Italiano", "Español", "Русский"])
        
        current_lang = self.main.settings.value("language", "en")
        lang_map = {
            "en": "English",
            "it": "Italiano",
            "es": "Español",
            "ru": "Русский"
        }
        self.lang_combo.setCurrentText(lang_map.get(current_lang, "English"))
        self.lang_combo.currentTextChanged.connect(self.change_language)
        
        lang_layout.addWidget(self.language_label)
        lang_layout.addWidget(self.lang_combo)
        lang_layout.addStretch()
        
        scroll_layout.addWidget(self.lang_group)
        
        # ========================================
        # BOTTONI SALVA E RICARICA
        # ========================================
        btn_layout = QHBoxLayout()
        self.save_btn = QPushButton(f"◈ {self.t('save_config')}")
        self.save_btn.clicked.connect(self.save_config)
        self.reload_btn = QPushButton(f"◈ {self.t('reload_config')}")
        self.reload_btn.clicked.connect(self.load_config)
        btn_layout.addWidget(self.save_btn)
        btn_layout.addWidget(self.reload_btn)
        scroll_layout.addLayout(btn_layout)
        
        # ========================================
        # CONFIG DISPLAY
        # ========================================
        self.config_display = QTextEdit()
        self.config_display.setReadOnly(True)
        self.config_display.setFont(QFont("Courier New", 9))
        self.config_display.setFixedHeight(300)
        scroll_layout.addWidget(self.config_display)
        
        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)
        
        # Status
        self.status_label = QLabel()
        self.status_label.setObjectName("status")
        layout.addWidget(self.status_label)
        
        # Carica config e status
        self.load_config()
        self.update_network_status()
    
    def update_language(self, language):
        """Aggiorna i testi in base alla lingua"""
        self.language = language
        
        # Titolo
        self.title_label.setText(self.t("settings"))
        
        # Password group
        self.pwd_group.setTitle(f"◈ {self.t('change_password')}")
        self.old_pwd_label.setText(f"{self.t('old_password').upper()}:")
        self.new_pwd_label.setText(f"{self.t('new_password').upper()}:")
        self.confirm_pwd_label.setText(f"{self.t('confirm_password').upper()}:")
        self.old_pwd.setPlaceholderText(f"> {self.t('old_password')}")
        self.new_pwd.setPlaceholderText(f"> {self.t('new_password')}")
        self.confirm_pwd.setPlaceholderText(f"> {self.t('confirm_password')}")
        self.change_btn.setText(f"◈ {self.t('change').upper()}")
        
        # Network group
        self.net_group.setTitle(f"◈ {self.t('network')}")
        self.internet_label.setText(f"{self.t('internet').upper()}:")
        self.tor_label.setText(f"{self.t('tor').upper()}: ")
        self.tor_port_label.setText(f"{self.t('tor_port')}:")
        self.internet_toggle.setText(f"◈ {self.t('toggle')}")
        self.tor_toggle.setText(f"◈ {self.t('toggle')}")
        self.tor_port_btn.setText(f"◈ {self.t('apply')}")
        
        # Gateway config
        self.gw_group.setTitle(f"◈ {self.t('gateway_config')}")
        self.gw_name_label.setText(f"{self.t('gateway_name')}:")
        self.announce_interval_label.setText(f"{self.t('announce_interval')}:")
        self.ledger_check_interval_label.setText(f"{self.t('ledger_check_interval')}:")
        self.ledger_timeout_label.setText(f"{self.t('ledger_timeout')}:")
        self.query_interval_label.setText(f"{self.t('query_interval')}:")
        self.max_peers_to_query_label.setText(f"{self.t('max_peers_to_query')}:")
        self.max_hops_for_query_label.setText(f"{self.t('max_hops_for_query')}:")
        self.query_timeout_label.setText(f"{self.t('query_timeout')}:")
        self.discover_since_label.setText(f"{self.t('discover_since')}:")
        
        # Wallet config
        self.w_group.setTitle(f"◈ {self.t('wallet_config')}")
        self.wallet_name_label.setText(f"{self.t('wallet_name')}:")
        self.wallet_announce_label.setText(f"{self.t('wallet_announce')}:")
        self.wallet_discover_label.setText(f"{self.t('wallet_discover')}:")
        
        # Sync
        self.sync_group.setTitle(f"◈ {self.t('sync')}")
        self.peers_per_cycle_label.setText(f"{self.t('peers_per_cycle')}:")
        self.sync_timeout_label.setText(f"{self.t('sync_timeout')}:")
        
        # Background
        self.bg_group.setTitle(f"◈ {self.t('background')}")
        self.background_check.setText(self.t("background_mode"))
        
        # Skin
        self.skin_group.setTitle(f"🎨 {self.t('skin')}")
        self.skin_label.setText(f"{self.t('theme')}:")
        
        # Language
        self.lang_group.setTitle(f"🌍 {self.t('language')}")
        self.language_label.setText(f"{self.t('language')}:")
        
        # Bottoni
        self.save_btn.setText(f"◈ {self.t('save_config')}")
        self.reload_btn.setText(f"◈ {self.t('reload_config')}")
    
    def change_language(self, language_name):
        """Cambia lingua"""
        lang_map = {
            "English": "en",
            "Italiano": "it",
            "Español": "es",
            "Русский": "ru"
        }
        code = lang_map.get(language_name, "en")
        self.main.change_language(code)
        self.status_label.setText(f"✅ {get_translation(code, 'language_changed')}: {language_name}")
    
    def change_skin(self, index):
        skin_name = self.skin_combo.itemData(index)
        if skin_name:
            if self.main.apply_skin(skin_name):
                self.status_label.setText(f"✅ {self.t('skin_changed')}: {skin_name}")
            else:
                self.status_label.setText(f"❌ {self.t('skin_not_found')}: {skin_name}")
    
    def load_config(self):
        """Carica e mostra il config"""
        try:
            config_path = app_config_path()
            if config_path.exists():
                with open(config_path) as f:
                    config = json.load(f)
                
                gw = config.get("gateway", {})
                w = config.get("wallet", {})
                sync = config.get("sync", {})
                bg = config.get("background", False)
                
                self.gw_name.setText(gw.get("name", ""))
                self.announce_interval.setValue(gw.get("announce_interval", 300))
                self.ledger_check_interval.setValue(gw.get("ledger_check_interval", 1800))
                self.ledger_timeout.setValue(gw.get("ledger_timeout_seconds", 5))
                self.query_interval.setValue(gw.get("query_interval", 3600))
                self.max_peers_to_query.setValue(gw.get("max_peers_to_query", 10))
                self.max_hops_for_query.setValue(gw.get("max_hops_for_query", 7))
                self.query_timeout.setValue(gw.get("query_timeout_seconds", 30))
                self.discover_since.setValue(gw.get("discover_since_seconds", 86400))
                
                self.wallet_name.setText(w.get("name", ""))
                self.wallet_announce.setValue(w.get("announce_interval", 1800))
                self.wallet_discover.setValue(w.get("discover_since_seconds", 86400))
                
                self.peers_per_cycle.setValue(sync.get("peers_per_cycle", 2))
                self.sync_timeout.setValue(sync.get("timeout_seconds", 5))
                
                self.background_check.setChecked(bg)
                
                self.config_display.setText(json.dumps(config, indent=4))
                self.status_label.setText(f"✅ {self.t('config_loaded')}")
            else:
                self.config_display.setText(f"⚠️ {self.t('config_not_found')}")
                self.status_label.setText(f"⚠️ {self.t('config_not_found')}")
        except Exception as e:
            self.config_display.setText(f"❌ {self.t('error')}: {e}")
            self.status_label.setText(f"❌ {self.t('error')}: {e}")
    
    def save_config(self):
        """Salva la configurazione"""
        try:
            config = {
                "gateway": {
                    "name": self.gw_name.text() or "gateway-TEST",
                    "announce_interval": self.announce_interval.value(),
                    "internet": "on" if self.main.backend.use_internet else "off",
                    "use_tor": "on" if self.main.backend.use_tor else "off",
                    "tor_socks_port": int(self.tor_port_input.text() or 9050),
                    "tor_timeout_seconds": 30,
                    "ledger_check_interval": self.ledger_check_interval.value(),
                    "ledger_timeout_seconds": self.ledger_timeout.value(),
                    "query_interval": self.query_interval.value(),
                    "max_peers_to_query": self.max_peers_to_query.value(),
                    "max_hops_for_query": self.max_hops_for_query.value(),
                    "query_timeout_seconds": self.query_timeout.value(),
                    "discover_since_seconds": self.discover_since.value()
                },
                "wallet": {
                    "name": self.wallet_name.text() or "wallet",
                    "announce_interval": self.wallet_announce.value(),
                    "discover_since_seconds": self.wallet_discover.value()
                },
                "sync": {
                    "peers_per_cycle": self.peers_per_cycle.value(),
                    "timeout_seconds": self.sync_timeout.value()
                },
                "background": self.background_check.isChecked()
            }
            
            config_path = app_config_path()
            with open(config_path, 'w') as f:
                json.dump(config, f, indent=4)
            
            self.config_display.setText(json.dumps(config, indent=4))
            self.status_label.setText(f"✅ {self.t('config_saved')}")
            
        except Exception as e:
            self.status_label.setText(f"❌ {self.t('error_saving')}: {e}")
    
    def update_network_status(self):
        """Aggiorna status di Internet e TOR"""
        if not self.main.backend:
            return
        try:
            internet_on = self.main.backend.use_internet
            self.internet_status.setText("🌐 ON" if internet_on else "📡 OFF")
            self.internet_status.setStyleSheet("color: #00ff41;" if internet_on else "color: #ff6b6b;")
            
            tor_on = self.main.backend.use_tor
            self.tor_status.setText("🧅 ON" if tor_on else "OFF")
            self.tor_status.setStyleSheet("color: #00ff41;" if tor_on else "color: #ff6b6b;")
            
            self.tor_port_input.setText(str(self.main.backend.tor_socks_port))
            
        except Exception as e:
            self.status_label.setText(f"❌ {self.t('error')}: {e}")
    
    def toggle_internet(self):
        """Toggle Internet ON/OFF"""
        if not self.main.backend:
            return
        current = self.main.backend.use_internet
        self.main.backend.set_use_internet(not current)
        self.update_network_status()
        if hasattr(self.main, 'reticulum_view'):
            QTimer.singleShot(500, self.main.reticulum_view.update_status)
        status_text = self.t("internet") + " " + (self.t("enabled") if not current else self.t("disabled"))
        self.status_label.setText(f"🌐 {status_text}")
    
    def toggle_tor(self):
        """Toggle TOR ON/OFF"""
        if not self.main.backend:
            return
        current = self.main.backend.use_tor
        self.main.backend.set_use_tor(not current)
        self.update_network_status()
        if hasattr(self.main, 'reticulum_view'):
            QTimer.singleShot(500, self.main.reticulum_view.update_status)
        status_text = self.t("tor") + " " + (self.t("enabled") if not current else self.t("disabled"))
        self.status_label.setText(f"🧅 {status_text}")
    
    def set_tor_port(self):
        """Imposta TOR port"""
        if not self.main.backend:
            return
        try:
            port = int(self.tor_port_input.text())
            self.main.backend.tor_socks_port = port
            self.main.backend._update_proxy()
            self.status_label.setText(f"✅ {self.t('tor_port_set')}: {port}")
        except ValueError:
            self.status_label.setText(f"❌ {self.t('invalid_port')}")
    
    def change_password(self):
        """Cambia password"""
        old = self.old_pwd.text()
        new = self.new_pwd.text()
        confirm = self.confirm_pwd.text()
        
        if new != confirm:
            self.status_label.setText(f"❌ > {self.t('passwords_do_not_match')}")
            return
        
        if len(new) < 4:
            self.status_label.setText(f"❌ > {self.t('password_too_short')}")
            return
        
        try:
            result = self.main.backend.change_password(old, new)
            if result.get("success"):
                self.status_label.setText(f"✅ > {self.t('password_changed')}")
                self.old_pwd.clear()
                self.new_pwd.clear()
                self.confirm_pwd.clear()
            else:
                self.status_label.setText(f"❌ > {result.get('message', self.t('unknown_error'))}")
        except Exception as e:
            self.status_label.setText(f"❌ > {e}")