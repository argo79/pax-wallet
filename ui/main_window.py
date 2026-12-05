"""
PAX Wallet - Main Window (COMPLETE MULTI-LANGUAGE SUPPORT)
LOGICA: IDENTICA ALLA CLI - NESSUNA richiesta automatica!
L'utente decide cosa fare, cliccando sui pulsanti.
TUTTE le chiamate al backend usano gli STESSI metodi della CLI.
"""

import json
import time
import base64
from pathlib import Path
from datetime import datetime
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *

from wallet_backend import WalletBackend, create_backend, VERSION, format_time_ago
from .base_view import ListViewWithDetail
from .history_view import HistoryView
from .reticulum_view import ReticulumView
from .address_book_view import AddressBookView
from .trustline_view import TrustlineView
from .send_token_view import SendTokenView
from .settings_view import SettingsView
from .translations import get_translation, get_available_languages, TRANSLATIONS

# ============================================================
# MAIN WINDOW
# ============================================================

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PAX WALLET")
        self.setMinimumSize(1200, 750)
        
        self.backend = None
        self._password = None
        self.unlock_widget = None
        
        # Carica le impostazioni PRIMA di definire la lingua
        self.settings = QSettings("HOPE", "PAX Wallet")
        # Leggi la lingua salvata (default: inglese)
        self.language = self.settings.value("language", "en")
        
        self.show_unlock()
    
    def show_unlock(self):
        self.unlock_widget = UnlockWidget(self, language=self.language)
        self.setCentralWidget(self.unlock_widget)
        self.unlock_widget.unlock_signal.connect(self.on_unlocked)
    
    def on_unlocked(self, backend, password):
        self.backend = backend
        self._password = password
        self.setup_main_ui()
        
        saved_language = self.settings.value("language", "en")
        self.apply_language(saved_language)
    
    def setup_main_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        self.sidebar = self.create_sidebar()
        main_layout.addWidget(self.sidebar, 1)
        
        self.content_stack = QStackedWidget()
        self.content_stack.setObjectName("content_stack")
        main_layout.addWidget(self.content_stack, 4)
        
        self.dashboard_view = DashboardView(self)
        self.send_view = SendView(self)
        self.send_token_view = SendTokenView(self)
        self.history_view = HistoryView(self)
        self.trustline_view = TrustlineView(self)
        self.wallet_view = WalletView(self)
        self.reticulum_view = ReticulumView(self)
        self.address_book_view = AddressBookView(self)
        self.settings_view = SettingsView(self)
        
        self.content_stack.addWidget(self.dashboard_view)      # 0
        self.content_stack.addWidget(self.send_view)           # 1
        self.content_stack.addWidget(self.send_token_view)     # 2
        self.content_stack.addWidget(self.history_view)        # 3
        self.content_stack.addWidget(self.trustline_view)      # 4
        self.content_stack.addWidget(self.wallet_view)         # 5
        self.content_stack.addWidget(self.reticulum_view)      # 6
        self.content_stack.addWidget(self.address_book_view)   # 7
        self.content_stack.addWidget(self.settings_view)       # 8
        
        self.content_stack.setCurrentIndex(0)
        self.highlight_sidebar(0)
        
        if self.unlock_widget:
            self.unlock_widget.deleteLater()
            self.unlock_widget = None
    
    def create_sidebar(self):
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(15, 20, 15, 20)
        layout.setSpacing(5)
        
        logo = QLabel("⿻ PAX WALLET")
        logo.setObjectName("logo")
        logo.setAlignment(Qt.AlignCenter)
        layout.addWidget(logo)
        layout.addSpacing(20)
        
        self.wallet_name_label = QLabel(get_translation(self.language, "no_wallet"))
        self.wallet_name_label.setObjectName("wallet_name")
        self.balance_label = QLabel("--.--")
        self.balance_label.setObjectName("balance")
        
        wallet_info = QWidget()
        wallet_info.setObjectName("wallet_info")
        wi_layout = QVBoxLayout(wallet_info)
        wi_layout.addWidget(self.wallet_name_label)
        wi_layout.addWidget(self.balance_label)
        layout.addWidget(wallet_info)
        layout.addSpacing(20)
        
        nav_keys = [
            "dashboard",
            "send",
            "send_token",
            "history",
            "trustline",
            "wallet",
            "reticulum",
            "address_book",
            "settings",
        ]
        
        self.nav_buttons = []
        for i, key in enumerate(nav_keys):
            btn = QPushButton(get_translation(self.language, key))
            btn.setObjectName("nav_button")
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, idx=i: self.switch_view(idx))
            layout.addWidget(btn)
            self.nav_buttons.append(btn)
        
        layout.addStretch()
        
        version = QLabel(f"v{VERSION}")
        version.setObjectName("version")
        version.setAlignment(Qt.AlignCenter)
        layout.addWidget(version)
        
        return sidebar
    
    def switch_view(self, index):
        self.content_stack.setCurrentIndex(index)
        self.highlight_sidebar(index)
    
    def highlight_sidebar(self, index):
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)
    
    def change_language(self, language: str):
        self.language = language
        self.settings.setValue("language", language)
        self.apply_language(language)
    
    def apply_language(self, language: str):
        self.language = language
        
        nav_keys = [
            "dashboard",
            "send",
            "send_token",
            "history",
            "trustline",
            "wallet",
            "reticulum",
            "address_book",
            "settings",
        ]
        
        for i, key in enumerate(nav_keys):
            if i < len(self.nav_buttons):
                self.nav_buttons[i].setText(get_translation(language, key))
        
        if hasattr(self, 'wallet_name_label'):
            try:
                active = self.backend.get_active_wallet() if self.backend else None
                if active and active.get("name"):
                    self.wallet_name_label.setText(f"{active['name']} ({active['network'].upper()})")
                else:
                    self.wallet_name_label.setText(get_translation(language, "no_wallet"))
            except:
                self.wallet_name_label.setText(get_translation(language, "no_wallet"))
        
        views = [
            'dashboard_view', 'send_view', 'send_token_view', 'history_view',
            'trustline_view', 'wallet_view', 'reticulum_view', 
            'address_book_view', 'settings_view'
        ]
        for view_name in views:
            if hasattr(self, view_name):
                view = getattr(self, view_name)
                if view and hasattr(view, 'update_language'):
                    view.update_language(language)
        
        if hasattr(self, 'unlock_widget') and self.unlock_widget is not None:
            try:
                self.unlock_widget.update_language(language)
            except RuntimeError:
                self.unlock_widget = None
    
    def reset_all_views(self):
        lang = self.language
        if hasattr(self, 'dashboard_view'):
            self.dashboard_view.balance_label.setText(f"--.-- {self.get_crypto() if self.backend else 'XRP'}")
            self.dashboard_view.address_label.setText("")
            self.dashboard_view.tx_list.clear()
            self.dashboard_view.tx_list.addItem(get_translation(lang, "click_refresh_to_load"))
        
        if hasattr(self, 'send_token_view'):
            self.send_token_view.address_input.clear()
            self.send_token_view.token_input.clear()
            self.send_token_view.amount_input.clear()
            self.send_token_view.issuer_input.clear()
            self.send_token_view.dest_tag_input.clear()
            self.send_token_view.status_label.setText("")
        
        if hasattr(self, 'history_view'):
            self.history_view.tx_list.clear()
            self.history_view.transactions = []
            self.history_view.filtered_transactions = []
            self.history_view.tx_list.addItem(get_translation(lang, "click_refresh_to_load_history"))
            self.history_view.clear_detail()
            self.history_view.count_label.setText("")
            self.history_view.status_label.setText(get_translation(lang, "ready"))
        
        if hasattr(self, 'trustline_view'):
            self.trustline_view.tx_list.clear()
            self.trustline_view.tx_list.addItem(get_translation(lang, "click_refresh_to_load_trustlines"))
            self.trustline_view.clear_detail()
            self.trustline_view.status_label.setText("")
        
        if hasattr(self, 'reticulum_view'):
            self.reticulum_view.clear_output()
            self.reticulum_view.output(f"▶ PAX WALLET - {get_translation(lang, 'reticulum_management')}")
            self.reticulum_view.output(f"▶ {get_translation(lang, 'use_buttons_above')}")
            self.reticulum_view.clear_detail()
            self.reticulum_view.status_label2.setText("")
        
        if hasattr(self, 'wallet_view'):
            self.wallet_view.wallet_list.clear()
            self.wallet_view.wallet_list.addItem(get_translation(lang, "click_refresh_to_load"))
            self.wallet_view.clear_detail()
            self.wallet_view.status_label.setText("")
        
        if hasattr(self, 'address_book_view'):
            self.address_book_view.refresh_contacts()
        
        self.balance_label.setText("--.--")
        self.update_wallet_name()

    def apply_skin(self, skin_name: str):
        style_path = Path(__file__).parent.parent / "ui" / "resources" / "styles" / f"{skin_name}.qss"
        if style_path.exists():
            with open(style_path, 'r') as f:
                QApplication.instance().setStyleSheet(f.read())
            self.settings.setValue("skin", skin_name)
            return True
        return False
    
    def get_available_skins(self):
        styles_dir = Path(__file__).parent.parent / "ui" / "resources" / "styles"
        skins = []
        if styles_dir.exists():
            for f in styles_dir.glob("style_*.qss"):
                name = f.stem
                skins.append(name)
        if not skins:
            skins = ["style_dark"]
        return skins
    
    def update_wallet_name(self):
        if not self.backend:
            return
        try:
            active = self.backend.get_active_wallet()
            if active.get("name"):
                self.wallet_name_label.setText(f"{active['name']} ({active['network'].upper()})")
            else:
                self.wallet_name_label.setText(get_translation(self.language, "no_wallet"))
                self.balance_label.setText("--.--")
        except Exception as e:
            self.wallet_name_label.setText(get_translation(self.language, "error"))
    
    def update_balance_label(self, balance, crypto):
        if not self.backend:
            return
        try:
            self.balance_label.setText(f"{balance:.6f} {crypto}")
        except Exception as e:
            self.balance_label.setText(f"⚠️ {get_translation(self.language, 'error')[:20]}")
    
    def get_crypto(self):
        if self.backend:
            try:
                manager = self.backend.wallet._xrp_manager
                return manager.crypto_type
            except:
                pass
        return "XRP"

# ============================================================
# UNLOCK WIDGET
# ============================================================

class UnlockWidget(QWidget):
    unlock_signal = Signal(object, object)
    
    def __init__(self, parent=None, language="en"):
        super().__init__(parent)
        self.language = language
        self.setup_ui()
    
    def t(self, key):
        """Helper per la traduzione"""
        return get_translation(self.language, key)
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(20)
        
        logo = QLabel("⿻ PAX WALLET")
        logo.setObjectName("unlock_logo")
        logo.setAlignment(Qt.AlignCenter)
        layout.addWidget(logo)
        
        # Descrizione
        self.desc_label = QLabel(self.t("insert_password"))
        self.desc_label.setObjectName("unlock_desc")
        self.desc_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.desc_label)
        
        # Campo password
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setPlaceholderText(f"> {self.t('password')}")
        self.password_input.setFixedWidth(300)
        self.password_input.returnPressed.connect(self.unlock)
        layout.addWidget(self.password_input, alignment=Qt.AlignCenter)
        
        # Pulsante sblocco
        self.unlock_btn = QPushButton(f"◈ {self.t('unlock').upper()}")
        self.unlock_btn.setFixedWidth(300)
        self.unlock_btn.clicked.connect(self.unlock)
        layout.addWidget(self.unlock_btn, alignment=Qt.AlignCenter)
        
        # Selettore lingua (opzionale ma consigliato)
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["English", "Italiano", "Español", "Русский"])
        lang_map = {
            "en": "English",
            "it": "Italiano",
            "es": "Español",
            "ru": "Русский"
        }
        current_lang_name = lang_map.get(self.language, "English")
        self.lang_combo.setCurrentText(current_lang_name)
        self.lang_combo.currentTextChanged.connect(self.on_language_changed)
        layout.addWidget(self.lang_combo, alignment=Qt.AlignCenter)
        
        # Etichetta errore
        self.error_label = QLabel()
        self.error_label.setObjectName("error")
        self.error_label.setAlignment(Qt.AlignCenter)
        self.error_label.hide()
        layout.addWidget(self.error_label)
    
    def update_language(self, language):
        self.language = language
        self.desc_label.setText(self.t("insert_password"))
        self.password_input.setPlaceholderText(f"> {self.t('password')}")
        self.unlock_btn.setText(f"◈ {self.t('unlock').upper()}")
        # Aggiorna anche il combobox se presente
        if hasattr(self, 'lang_combo'):
            lang_map = {
                "en": "English",
                "it": "Italiano",
                "es": "Español",
                "ru": "Русский"
            }
            self.lang_combo.blockSignals(True)
            self.lang_combo.setCurrentText(lang_map.get(language, "English"))
            self.lang_combo.blockSignals(False)
    
    def on_language_changed(self, language_name):
        lang_map = {
            "English": "en",
            "Italiano": "it",
            "Español": "es",
            "Русский": "ru"
        }
        new_lang = lang_map.get(language_name, "en")
        self.update_language(new_lang)
        # Salva subito la lingua nelle impostazioni
        if self.parent() and hasattr(self.parent(), 'settings'):
            self.parent().settings.setValue("language", new_lang)
            self.parent().language = new_lang
    
    def unlock(self):
        password = self.password_input.text()
        if not password:
            self.show_error(f"> {self.t('error')}: {self.t('password_cannot_be_empty')}")
            return
        
        backend = create_backend(password)
        backend.init()
        
        active = backend.get_active_wallet()
        if active.get("name") and active.get("loaded"):
            self.error_label.hide()
            self.unlock_signal.emit(backend, password)
        else:
            self.show_error(f"> {self.t('error')}: {self.t('incorrect_password')}")
            self.password_input.clear()
            self.password_input.setFocus()
    
    def show_error(self, msg):
        self.error_label.setText(f"❌ {msg}")
        self.error_label.show()


# ============================================================
# DASHBOARD VIEW
# ============================================================

class DashboardView(QWidget):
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
        layout.setSpacing(20)
        
        header = QHBoxLayout()
        self.title_label = QLabel(self.t("dashboard"))
        self.title_label.setObjectName("view_title")
        header.addWidget(self.title_label)
        header.addStretch()
        
        self.refresh_btn = QPushButton(self.t("refresh"))
        self.refresh_btn.setObjectName("quick_action")
        self.refresh_btn.clicked.connect(self.update_data)
        header.addWidget(self.refresh_btn)
        
        self.exit_btn = QPushButton(self.t("exit"))
        self.exit_btn.setObjectName("exit_btn")
        self.exit_btn.setFixedWidth(80)
        self.exit_btn.clicked.connect(self.exit_app)
        header.addWidget(self.exit_btn)
        
        layout.addLayout(header)
        
        self.welcome_label = QLabel(self.t("welcome"))
        self.welcome_label.setObjectName("welcome_label")
        self.welcome_label.setWordWrap(True)
        layout.addWidget(self.welcome_label)
        
        balance_widget = QWidget()
        balance_widget.setObjectName("balance_card")
        bal_layout = QVBoxLayout(balance_widget)
        
        self.balance_label = QLabel(f"--.-- {self.main.get_crypto() if self.main else 'XRP'}")
        self.balance_label.setObjectName("big_balance")
        bal_layout.addWidget(self.balance_label)
        self.fiat_label = QLabel("")
        bal_layout.addWidget(self.fiat_label)
        
        self.address_label = QLabel("")
        self.address_label.setObjectName("usd_balance")
        bal_layout.addWidget(self.address_label)
        
        _view_row = QHBoxLayout()
        self.eye_btn = QPushButton("👁"); self.eye_btn.clicked.connect(self.toggle_hide_balance); _view_row.addWidget(self.eye_btn)
        self.unit_btn = QPushButton("XRP/XLM"); self.unit_btn.clicked.connect(self.toggle_unit); _view_row.addWidget(self.unit_btn)
        self.cur_btn = QPushButton("EUR/USD"); self.cur_btn.clicked.connect(self.toggle_currency); _view_row.addWidget(self.cur_btn)
        bal_layout.addLayout(_view_row)

        layout.addWidget(balance_widget)
        
        actions = QHBoxLayout()
        action_keys = [
            ("send", 1),
            ("send_token", 2),
            ("history", 3),
            ("wallet", 5),
        ]
        self.action_buttons = []
        for key, index in action_keys:
            btn = QPushButton(self.t(key))
            btn.setObjectName("quick_action")
            btn.clicked.connect(lambda checked, i=index: self.main.switch_view(i))
            actions.addWidget(btn)
            self.action_buttons.append(btn)
        layout.addLayout(actions)
        
        self.tx_label = QLabel(self.t("recent_transactions"))
        self.tx_label.setObjectName("section_title")
        layout.addWidget(self.tx_label)
        
        self.tx_list = QListWidget()
        self.tx_list.setObjectName("tx_list")
        self.tx_list.addItem(self.t("click_refresh_to_load"))
        layout.addWidget(self.tx_list, 1)
    
    def update_language(self, language):
        self.language = language
        self.title_label.setText(self.t("dashboard"))
        self.refresh_btn.setText(self.t("refresh"))
        self.exit_btn.setText(self.t("exit"))
        self.welcome_label.setText(self.t("welcome"))
        self.tx_label.setText(self.t("recent_transactions"))
        
        action_keys = ["send", "send_token", "history", "wallet"]
        for i, btn in enumerate(self.action_buttons):
            if i < len(action_keys):
                btn.setText(self.t(action_keys[i]))
        
        # Aggiorna il placeholder della lista
        if self.tx_list.count() > 0:
            first_item = self.tx_list.item(0)
            if first_item and first_item.text() in [
                "Press 'REFRESH' to load", "Premi 'AGGIORNA' per caricare",
                "Presiona 'ACTUALIZAR' para cargar", "Нажмите 'ОБНОВИТЬ' для загрузки"
            ]:
                self.tx_list.item(0).setText(self.t("click_refresh_to_load"))
    
    def update_data(self):
        if not self.main.backend:
            self.balance_label.setText(f"⚠️ {self.t('backend_not_available')}")
            return
        
        try:
            result = self.main.backend.get_balance()
            if result.get("success"):
                balance = result.get('balance', 0)
                crypto = result.get('crypto', 'XRP')
                try:
                    from prefs_shared import format_balance
                    _txt, _fiat = format_balance(balance, crypto, result.get('rates'))
                except Exception:
                    _txt, _fiat = f"{balance:.6f} {crypto}", ""
                self.balance_label.setText(_txt)
                try:
                    self.fiat_label.setText(_fiat)
                except Exception:
                    pass
                self.main.update_balance_label(balance, crypto)
            else:
                self.balance_label.setText(f"❌ {result.get('message', self.t('error'))}")
        except Exception as e:
            self.balance_label.setText(f"⚠️ {self.t('error')}: {str(e)[:30]}")
        
        try:
            result = self.main.backend.get_address()
            if result.get("success"):
                self.address_label.setText(f"📤 {result.get('address', 'N/A')}")
        except:
            pass
        
        try:
            result = self.main.backend.get_history(5)
            self.tx_list.clear()
            
            if not result.get("success"):
                self.tx_list.addItem(f"❌ {result.get('message', self.t('error'))}")
                return
            
            transactions = result.get("transactions", [])
            crypto = result.get("crypto", "XRP")
            address = result.get("address", "")
            
            if not transactions:
                self.tx_list.addItem(f"📭 {self.t('no_transactions_found')}")
                return
            
            header = f"{'#':<3} {self.t('date_time'):<20} {self.t('type'):<10} {self.t('amount'):<18} {self.t('fee'):<14} {self.t('from_to'):<70} {self.t('memo'):<30}"
            self.tx_list.addItem("=" * 180)
            self.tx_list.addItem(header)
            self.tx_list.addItem("-" * 180)
            
            for idx, tx_data in enumerate(transactions, 1):
                if crypto == "XLM":
                    self._add_xlm_transaction(idx, tx_data, address)
                else:
                    tx = tx_data.get("tx_json", {})
                    if tx:
                        self._add_xrp_transaction(idx, tx, tx_data, address)
            
            self.tx_list.addItem("=" * 180)
            self.tx_list.addItem(f"📊 {self.t('last')} {len(transactions)} {self.t('transactions')}")
            
        except Exception as e:
            self.tx_list.clear()
            self.tx_list.addItem(f"⚠️ {self.t('error')}: {str(e)[:30]}")
    
    def _parse_date(self, tx, tx_data):
        if "date" in tx:
            try:
                ledger_time = tx.get("date", 0)
                if ledger_time:
                    date_obj = datetime.fromtimestamp(ledger_time + 946684800)
                    return date_obj.strftime("%Y-%m-%d %H:%M:%S")
            except:
                pass
        if "close_time_iso" in tx_data:
            try:
                return tx_data.get("close_time_iso", "").replace("T", " ").replace("Z", "")[:19]
            except:
                pass
        return "N/A"
    
    def _parse_amount(self, tx):
        amount = tx.get("Amount", tx.get("DeliverMax", "0"))
        if isinstance(amount, dict):
            token_value = amount.get('value', '0')
            token_currency = amount.get('currency', '???')
            try:
                return f"{float(token_value):.6f} {token_currency}"
            except:
                return f"{token_value[:8]} {token_currency}"
        try:
            return f"{int(amount) / 1_000_000:.6f} XRP"
        except:
            return f"{amount} drops"
    
    def _parse_direction(self, tx, address):
        sender = tx.get("Account", "unknown")
        destination = tx.get("Destination", "unknown")
        if destination == address:
            return self.t("received"), f"{self.t('from')}: {sender}"
        elif sender == address:
            return self.t("sent"), f"{self.t('to')}: {destination}"
        else:
            return self.t("other"), f"{sender} → {destination}"
    
    def _parse_fee(self, tx):
        fee_drops = tx.get("Fee", "0")
        try:
            return f"{int(fee_drops) / 1_000_000:.6f}"
        except:
            return fee_drops
    
    def _parse_memo(self, tx):
        memos = tx.get("Memos", [])
        if memos:
            try:
                memo_data = memos[0].get("Memo", {}).get("MemoData", "")
                if memo_data:
                    try:
                        memo_bytes = bytes.fromhex(memo_data)
                        memo_str = memo_bytes.decode('utf-8', errors='ignore')[:28]
                    except:
                        try:
                            while len(memo_data) % 4 != 0:
                                memo_data += '='
                            memo_bytes = base64.b64decode(memo_data)
                            memo_str = memo_bytes.decode('utf-8', errors='ignore')[:28]
                        except:
                            memo_str = memo_data[:28]
                    return ''.join(c for c in memo_str if c.isprintable() or c == ' ')
            except:
                pass
        return ""
    
    def _add_xlm_transaction(self, idx, tx_data, address):
        created_at = tx_data.get('created_at', '')
        date_str = created_at.replace('T', ' ').replace('Z', '')[:19] if created_at else 'N/A'
        
        amount_str = ""
        direction = self.t("other")
        da_a = ""
        memo_str = tx_data.get('memo', '')[:28]
        
        operations = tx_data.get('_embedded', {}).get('records', [])
        if operations:
            op = operations[0]
            op_type = op.get('type', '')
            
            if op_type == 'payment':
                amount_raw = op.get('amount', 0)
                try:
                    amount = float(amount_raw) if amount_raw else 0.0
                except:
                    amount = 0.0
                asset = "XLM" if op.get('asset_type') == 'native' else op.get('asset_code', '?')
                amount_str = f"{amount:.7f} {asset}"
                
                from_acct = op.get('from', '')
                to_acct = op.get('to', '')
                if to_acct == address:
                    direction = self.t("received")
                    da_a = f"{self.t('from')}: {from_acct}"
                elif from_acct == address:
                    direction = self.t("sent")
                    da_a = f"{self.t('to')}: {to_acct}"
                else:
                    da_a = f"{from_acct} → {to_acct}"
            
            elif op_type == 'create_account':
                amount_raw = op.get('starting_balance', 0)
                try:
                    amount = float(amount_raw) if amount_raw else 0.0
                except:
                    amount = 0.0
                amount_str = f"{amount:.7f} XLM"
                
                to_acct = op.get('account', '')
                from_acct = op.get('funder', '')
                if to_acct == address:
                    direction = self.t("received")
                    da_a = f"{self.t('from')}: {from_acct}"
                else:
                    direction = self.t("sent")
                    da_a = f"{self.t('to')}: {to_acct}"
            
            elif op_type == 'account_merge':
                from_acct = op.get('account', '')
                to_acct = op.get('into', '')
                direction = "MERGE"
                da_a = f"{from_acct} → {to_acct}"
                amount_str = "MERGE"
        
        fee_stroops = tx_data.get('fee_charged', 0)
        try:
            fee_xlm = int(fee_stroops) / 10_000_000
            fee_str = f"{fee_xlm:.8f}".rstrip('0').rstrip('.')
            if not fee_str:
                fee_str = "0"
        except:
            fee_str = str(fee_stroops)
        
        if len(da_a) > 68:
            da_a = da_a[:65] + "..."
        if len(memo_str) > 28:
            memo_str = memo_str[:25] + "..."
        
        line = f"{idx:<3} {date_str[:19]:<20} {direction:<10} {amount_str:<18} {fee_str:<14} {da_a:<70} {memo_str:<30}"
        self.tx_list.addItem(line)

    def _add_xrp_transaction(self, idx, tx, tx_data, address):
        tx_type = tx.get("TransactionType", "Unknown")
        date_str = self._parse_date(tx, tx_data)
        fee_str = self._parse_fee(tx)
        
        direction = tx_type
        amount_str = ""
        da_a = ""
        memo_str = self._parse_memo(tx)
        
        if tx_type == "Payment":
            amount = tx.get("Amount", tx.get("DeliverMax", "0"))
            if isinstance(amount, dict):
                token_value = amount.get('value', '0')
                token_currency = amount.get('currency', '???')
                if len(token_currency) > 3:
                    try:
                        bytes_data = bytes.fromhex(token_currency)
                        while bytes_data and bytes_data[-1] == 0:
                            bytes_data = bytes_data[:-1]
                        decoded = bytes_data.decode('utf-8', errors='ignore').strip()
                        if decoded and all(32 <= ord(c) <= 126 for c in decoded):
                            token_currency = decoded
                    except:
                        pass
                try:
                    amount_str = f"{float(token_value):.6f} {token_currency}"
                except:
                    amount_str = f"{token_value[:8]} {token_currency}"
            else:
                try:
                    amount_xrp = int(amount) / 1_000_000
                    amount_str = f"{amount_xrp:.6f} XRP"
                except:
                    amount_str = str(amount)
            
            sender = tx.get("Account", "unknown")
            destination = tx.get("Destination", "unknown")
            if destination == address:
                direction = self.t("received")
                da_a = f"{self.t('from')}: {sender}"
            elif sender == address:
                direction = self.t("sent")
                da_a = f"{self.t('to')}: {destination}"
            else:
                direction = self.t("other")
                da_a = f"{sender} → {destination}"
        
        elif tx_type == "TrustSet":
            limit = tx.get("LimitAmount", {})
            currency = limit.get("currency", "")
            issuer = limit.get("issuer", "")
            value = limit.get("value", "0")
            if len(currency) > 3:
                try:
                    bytes_data = bytes.fromhex(currency)
                    while bytes_data and bytes_data[-1] == 0:
                        bytes_data = bytes_data[:-1]
                    decoded = bytes_data.decode('utf-8', errors='ignore').strip()
                    if decoded and all(32 <= ord(c) <= 126 for c in decoded):
                        currency = decoded
                except:
                    pass
            amount_str = f"{value} {currency}"
            direction = "TRUSTLINE"
            da_a = f"{self.t('issuer')}: {issuer}"
        
        elif tx_type == "AccountSet":
            direction = "ACCOUNT SET"
            da_a = self.t("account_flags_modified")
        
        if len(da_a) > 68:
            da_a = da_a[:65] + "..."
        if len(memo_str) > 28:
            memo_str = memo_str[:25] + "..."
        
        line = f"{idx:<3} {date_str[:19]:<20} {direction:<10} {amount_str:<18} {fee_str:<14} {da_a:<70} {memo_str:<30}"
        self.tx_list.addItem(line)
    
    def exit_app(self):
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(self.t("confirm"))
        msg_box.setText(self.t("are_you_sure_exit"))
        
        yes_button = msg_box.addButton(self.t("yes"), QMessageBox.YesRole)
        no_button = msg_box.addButton(self.t("no"), QMessageBox.NoRole)
        msg_box.setDefaultButton(no_button)
        
        msg_box.exec()
        
        if msg_box.clickedButton() == yes_button:
            self.main.close()


# ============================================================
# SEND VIEW
# ============================================================

    def _refresh_after_pref(self):
        try:
            from prefs_shared import load_prefs
            _p = load_prefs()
            self.eye_btn.setText("🙈" if _p.get('hide_balance') else "👁")
            self.unit_btn.setText("drops/stroops" if _p.get('balance_unit') in ('drops','stroops') else "XRP/XLM")
            _c = _p.get('balance_currency','none')
            self.cur_btn.setText(_c.upper() if _c != 'none' else "EUR/USD")
        except Exception:
            pass
        try:
            self.update_data()
        except Exception:
            pass

    def toggle_hide_balance(self):
        from prefs_shared import load_prefs, save_prefs
        _p = load_prefs(); _p['hide_balance'] = not bool(_p.get('hide_balance', False)); save_prefs(_p)
        self._refresh_after_pref()

    def toggle_unit(self):
        from prefs_shared import load_prefs, save_prefs
        _p = load_prefs(); _p['balance_unit'] = 'unit' if _p.get('balance_unit') in ('drops','stroops') else 'drops'; save_prefs(_p)
        self._refresh_after_pref()

    def toggle_currency(self):
        from prefs_shared import load_prefs, save_prefs
        _p = load_prefs(); _order = ['none','eur','usd']; _c = _p.get('balance_currency','none')
        _p['balance_currency'] = _order[(_order.index(_c)+1) % 3] if _c in _order else 'none'; save_prefs(_p)
        self._refresh_after_pref()

class SendView(QWidget):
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
        
        self.title_label = QLabel(self.t("send_payment"))
        self.title_label.setObjectName("view_title")
        layout.addWidget(self.title_label)
        
        form = QWidget()
        form_layout = QFormLayout(form)
        form_layout.setSpacing(15)
        form_layout.setLabelAlignment(Qt.AlignRight)
        
        self.address_label = QLabel(f"{self.t('address')}:")
        self.amount_label = QLabel(f"{self.t('amount')}:")
        self.memo_label = QLabel(f"{self.t('memo')}:")
        self.dest_tag_label = QLabel(f"{self.t('dest_tag')}:")
        
        self.address_input = QLineEdit()
        self.address_input.setPlaceholderText(f"> {self.t('address_placeholder')}")
        form_layout.addRow(self.address_label, self.address_input)
        
        self.amount_input = QLineEdit()
        self.amount_input.setPlaceholderText("> 0.00")
        form_layout.addRow(self.amount_label, self.amount_input)
        
        self.memo_input = QLineEdit()
        self.memo_input.setPlaceholderText(f"> {self.t('memo_optional')}")
        form_layout.addRow(self.memo_label, self.memo_input)
        
        self.dest_tag_input = QLineEdit()
        self.dest_tag_input.setPlaceholderText(f"> {self.t('dest_tag_optional')}")
        form_layout.addRow(self.dest_tag_label, self.dest_tag_input)

        layout.addWidget(form)
        
        self.net_group = QGroupBox(f"◈ {self.t('send_mode')}")
        net_layout = QHBoxLayout(self.net_group)
        self.internet_radio = QRadioButton(f"◈ {self.t('internet')}")
        self.reticulum_radio = QRadioButton(f"◈ {self.t('reticulum')}")
        self.reticulum_radio.setChecked(True)
        net_layout.addWidget(self.internet_radio)
        net_layout.addWidget(self.reticulum_radio)
        layout.addWidget(self.net_group)
        
        self.send_btn = QPushButton(self.t("send_btn"))
        self.send_btn.setObjectName("send_btn")
        self.send_btn.clicked.connect(self.send_payment)
        layout.addWidget(self.send_btn)
        
        self.status_label = QLabel()
        self.status_label.setObjectName("status")
        layout.addWidget(self.status_label)
        
        layout.addStretch()
    
    def update_language(self, language):
        self.language = language
        self.title_label.setText(self.t("send_payment"))
        self.send_btn.setText(self.t("send_btn"))
        self.address_label.setText(f"{self.t('address')}:")
        self.amount_label.setText(f"{self.t('amount')}:")
        self.memo_label.setText(f"{self.t('memo')}:")
        self.dest_tag_label.setText(f"{self.t('dest_tag')}:")
        
        self.address_input.setPlaceholderText(f"> {self.t('address_placeholder')}")
        self.memo_input.setPlaceholderText(f"> {self.t('memo_optional')}")
        self.dest_tag_input.setPlaceholderText(f"> {self.t('dest_tag_optional')}")
        
        self.net_group.setTitle(f"◈ {self.t('send_mode')}")
        self.internet_radio.setText(f"◈ {self.t('internet')}")
        self.reticulum_radio.setText(f"◈ {self.t('reticulum')}")
    
    def send_payment(self):
        address = self.address_input.text().strip()
        if not address:
            self.status_label.setText(f"❌ > {self.t('insert_address')}")
            return

        try:
            amount = float(self.amount_input.text().strip())
        except:
            self.status_label.setText(f"❌ > {self.t('invalid_amount')}")
            return

        memo = self.memo_input.text().strip()

        destination_tag = None
        tag_text = self.dest_tag_input.text().strip()
        if tag_text:
            try:
                destination_tag = int(tag_text)
            except:
                self.status_label.setText(f"❌ > {self.t('invalid_dest_tag')}")
                return

        # --- Anteprima fee prima dell'invio ---
        est = {}
        try:
            est = self.main.backend.get_fee_estimate() or {}
        except Exception as e:
            est = {"success": False, "message": str(e)}
        unit = est.get("fee_unit") or "XRP"
        if est.get("success") and est.get("fee") is not None:
            try:
                fee_val = float(est.get("fee"))
            except Exception:
                fee_val = 0.0
            fee_line = f"{fee_val:.6f} {unit}"
            try:
                total_line = f"{(amount + fee_val):.6f} {unit}"
            except Exception:
                total_line = "-"
        else:
            fee_line = f"{self.t('fee_unknown')} ({str(est.get('message', ''))[:40]})"
            total_line = "-"
        summary = (
            f"{self.t('destination')}: {address}\n"
            f"{self.t('amount')}: {amount}\n"
            f"{self.t('fee')} ({self.t('estimated')}): {fee_line}\n"
            f"{self.t('total')}: {total_line}\n"
            f"Tag: {destination_tag if destination_tag is not None else '-'}\n"
            f"{self.t('memo')}: {memo or '-'}"
        )
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(self.t("confirm"))
        msg_box.setText(summary)
        yes_button = msg_box.addButton(self.t("yes"), QMessageBox.YesRole)
        msg_box.addButton(self.t("no"), QMessageBox.NoRole)
        msg_box.exec_()
        if msg_box.clickedButton() is not yes_button:
            return

        self._do_send(address, amount, memo, destination_tag)

    def _do_send(self, address, amount, memo, destination_tag):
        self.send_btn.setEnabled(False)
        self.status_label.setText(f"⏳ > {self.t('sending')}")

        try:
            # Forza la modalità scelta dall'utente (Internet o Reticulum)
            use_reticulum = self.reticulum_radio.isChecked()
            self.main.backend.use_internet = not use_reticulum

            # Usa SOLO il metodo pubblico esistente, come fa la CLI
            result = self.main.backend.send_payment(
                address,
                amount,
                memo,
                encrypt_memo=False,
                destination_tag=destination_tag
            )

            if result.get("success"):
                self.status_label.setText(f"✅ > {self.t('sent')} HASH: {result.get('tx_hash', 'N/A')}")
                self.address_input.clear()
                self.amount_input.clear()
                self.memo_input.clear()
                self.dest_tag_input.clear()
            else:
                self.status_label.setText(f"❌ > {self.t('error')}: {result.get('message', 'UNKNOWN')}")
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.status_label.setText(f"❌ > {self.t('error')}: {str(e)}")

        self.send_btn.setEnabled(True)


# ============================================================
# WALLET VIEW
# ============================================================

class WalletView(ListViewWithDetail):
    def __init__(self, main_window):
        self.main = main_window
        self.language = "en"
        super().__init__()
        self.wallets = []
        self.setup_controls()
        self.wallet_list = QListWidget()
        self.wallet_list.setObjectName("wallet_list")
        self.wallet_list.itemClicked.connect(self.on_item_clicked)
        self.wallet_list.setFont(QFont("Courier New", 10))
        self.output_layout.addWidget(self.wallet_list)
        self.refresh_list()
    
    def t(self, key):
        """Helper per la traduzione"""
        return get_translation(self.language, key)

    def setup_controls(self):
        layout = self.controls_layout

        self.title_label = QLabel(self.t("wallet_management"))
        self.title_label.setObjectName("view_title")
        layout.addWidget(self.title_label)

        row = QHBoxLayout()
        self.refresh_btn = QPushButton(self.t("refresh"))
        self.refresh_btn.clicked.connect(self.refresh_list)
        row.addWidget(self.refresh_btn)
        row.addStretch()
        layout.addLayout(row)

        btn_layout = QHBoxLayout()
        self.create_btn = QPushButton(self.t("create_wallet"))
        self.create_btn.clicked.connect(self.create_wallet)
        self.import_btn = QPushButton(self.t("import_wallet"))
        self.import_btn.clicked.connect(self.import_wallet)
        self.switch_btn = QPushButton(self.t("switch_wallet"))
        self.switch_btn.clicked.connect(self.switch_wallet)
        self.remove_btn = QPushButton(self.t("remove_wallet"))
        self.remove_btn.clicked.connect(self.remove_wallet)
        btn_layout.addWidget(self.create_btn)
        btn_layout.addWidget(self.import_btn)
        btn_layout.addWidget(self.switch_btn)
        btn_layout.addWidget(self.remove_btn)
        layout.addLayout(btn_layout)

        row2 = QHBoxLayout()
        self.derive_btn = QPushButton(self.t("derive_addresses"))
        self.derive_btn.clicked.connect(self.derive_addresses)
        self.info_btn = QPushButton(self.t("wallet_info"))
        self.info_btn.clicked.connect(self.wallet_info)
        self.fund_btn = QPushButton(self.t("fund_testnet"))
        self.fund_btn.clicked.connect(self.fund_testnet)
        self.export_btn = QPushButton(self.t("export_wallet"))
        self.export_btn.clicked.connect(self.export_wallet)
        row2.addWidget(self.derive_btn)
        row2.addWidget(self.info_btn)
        row2.addWidget(self.fund_btn)
        row2.addWidget(self.export_btn)
        layout.addLayout(row2)

        row3 = QHBoxLayout()
        self.net_label = QLabel(f"{self.t('network')}:")
        row3.addWidget(self.net_label)
        
        self.network_combo = QComboBox()
        self.network_combo.addItems(["testnet", "mainnet"])
        self.network_combo.currentTextChanged.connect(self.change_network)
        row3.addWidget(self.network_combo)
        
        row3.addSpacing(20)
        
        self.crypto_label = QLabel(f"{self.t('crypto')}:")
        row3.addWidget(self.crypto_label)
        
        self.crypto_combo = QComboBox()
        self.crypto_combo.addItems(["XRP", "XLM"])
        self.crypto_combo.currentTextChanged.connect(self.change_crypto)
        row3.addWidget(self.crypto_combo)
        
        row3.addStretch()
        layout.addLayout(row3)

        self.status_label = QLabel()
        self.status_label.setObjectName("status")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

    def update_language(self, language):
        self.language = language
        self.title_label.setText(self.t("wallet_management"))
        self.refresh_btn.setText(self.t("refresh"))
        self.create_btn.setText(self.t("create_wallet"))
        self.import_btn.setText(self.t("import_wallet"))
        self.switch_btn.setText(self.t("switch_wallet"))
        self.remove_btn.setText(self.t("remove_wallet"))
        self.derive_btn.setText(self.t("derive_addresses"))
        self.info_btn.setText(self.t("wallet_info"))
        self.fund_btn.setText(self.t("fund_testnet"))
        self.export_btn.setText(self.t("export_wallet"))
        self.net_label.setText(f"{self.t('network')}:")
        self.crypto_label.setText(f"{self.t('crypto')}:")
        
        # Aggiorna il titolo del dettaglio
        super().update_language(language)
    
    def refresh_list(self):
        self.wallet_list.clear()
        if not self.main.backend:
            self.wallet_list.addItem(f"⚠️ {self.t('backend_not_available')}")
            return

        try:
            self.wallets = self.main.backend.list_wallets()
            if not self.wallets:
                self.wallet_list.addItem(self.t("no_wallets_saved"))
                return
            for w in self.wallets:
                marker = "▶ " if w.get("is_active") else "  "
                self.wallet_list.addItem(f"{marker}{w['name']} ({w['crypto']} - {w['network']})")
            self.update_network_status()
            self.show_status(f"{len(self.wallets)} {self.t('wallets_found')}")
        except Exception as e:
            self.wallet_list.addItem(f"⚠️ {self.t('error')}: {e}")
            self.show_status(f"{self.t('error')}: {e}", True)

    def update_network_status(self):
        if not self.main.backend:
            return
        try:
            manager = self.main.backend.wallet._xrp_manager
            self.network_combo.setCurrentText(manager.network)
            self.crypto_combo.setCurrentText(manager.crypto_type)
        except:
            pass

    def get_selected_wallet(self):
        current = self.wallet_list.currentItem()
        if not current:
            return None
        text = current.text()
        if text.startswith("▶ "):
            text = text[2:]
        text = text.lstrip()
        pos = text.find(" (")
        if pos > 0:
            return text[:pos]
        return text

    def show_status(self, msg, is_error=False):
        if is_error:
            self.status_label.setText(f"❌ {msg}")
        else:
            self.status_label.setText(f"✅ {msg}")

    def on_item_clicked(self, item):
        name = self.get_selected_wallet()
        if not name:
            return
        for w in self.wallets:
            if w.get('name') == name:
                status_text = self.t("active") if w.get('is_active') else self.t("inactive")
                status_icon = "✅" if w.get('is_active') else "⏳"
                html = f"""
                <b>{self.t('wallet_name')}:</b> {w.get('name', 'N/A')}<br>
                <b>{self.t('crypto')}:</b> {w.get('crypto', 'N/A')}<br>
                <b>{self.t('network')}:</b> {w.get('network', 'N/A').upper()}<br>
                <b>{self.t('address')}:</b> {w.get('address', 'N/A')}<br>
                <b>{self.t('status')}:</b> {status_icon} {status_text}
                """
                self.set_detail_html(html)
                break

    def create_wallet(self):
        name, ok = QInputDialog.getText(self, self.t("create_wallet"), 
                                        f"{self.t('wallet_name')}:")
        if not ok or not name:
            return
        
        crypto, ok = QInputDialog.getItem(self, self.t("crypto"), 
                                          f"{self.t('select_crypto')}:", 
                                          ["XRP", "XLM"], 0, False)
        if not ok:
            return
        
        network, ok = QInputDialog.getItem(self, self.t("network"), 
                                          f"{self.t('select_network')}:", 
                                          ["testnet", "mainnet"], 0, False)
        if not ok:
            return
        
        strength_choice, ok = QInputDialog.getItem(self, self.t("security"), 
                                                  self.t("word_count"), 
                                                  ["12", "24"], 0, False)
        strength = 128 if strength_choice == "12" else 256
        
        passphrase, ok = QInputDialog.getText(self, self.t("passphrase"), 
                                             f"{self.t('passphrase_optional')}:")
        if not ok:
            return
        
        result = self.main.backend.create_wallet(name, crypto, network, strength, passphrase)
        if result.get("success"):
            self.show_status(f"{self.t('wallet_created')} '{name}'! {self.t('address')}: {result.get('address', 'N/A')[:16]}...")
            self.refresh_list()
            self.main.update_wallet_name()
            self.main.reset_all_views()
        else:
            self.show_status(result.get("error", self.t("unknown_error")), True)

    def import_wallet(self):
        seed, ok = QInputDialog.getText(self, self.t("import_wallet"), 
                                        f"{self.t('seed_mnemonic_numbers')}:")
        if not ok or not seed:
            return
        
        name, ok = QInputDialog.getText(self, self.t("wallet_name"), 
                                        f"{self.t('wallet_name')} (imported):")
        if not ok:
            return
        if not name:
            name = "imported"
        
        crypto, ok = QInputDialog.getItem(self, self.t("crypto"), 
                                          f"{self.t('select_crypto')}:", 
                                          ["auto", "XRP", "XLM"], 0, False)
        if not ok:
            return
        
        network, ok = QInputDialog.getItem(self, self.t("network"), 
                                          f"{self.t('select_network')}:", 
                                          ["testnet", "mainnet"], 0, False)
        if not ok:
            return
        
        words = seed.strip().split()
        is_mnemonic = len(words) in [12, 24]
        passphrase = ""
        if is_mnemonic:
            passphrase, ok = QInputDialog.getText(self, self.t("passphrase"), 
                                                 f"{self.t('passphrase_optional')}:")
            if not ok:
                return
        
        result = self.main.backend.import_wallet(seed, name, crypto, network, passphrase)
        if result.get("success"):
            self.show_status(f"{self.t('wallet_imported')} '{name}'! {self.t('address')}: {result.get('address', 'N/A')[:16]}...")
            self.refresh_list()
            self.main.update_wallet_name()
            self.main.reset_all_views()
        else:
            self.show_status(result.get("error", self.t("unknown_error")), True)

    def remove_wallet(self):
        name = self.get_selected_wallet()
        if not name:
            self.show_status(self.t("select_wallet_first"), True)
            return
        
        active = self.main.backend.get_active_wallet()
        if active.get("name") == name:
            self.show_status(self.t("cannot_remove_active"), True)
            return
        
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(self.t("confirm"))
        msg_box.setText(f"{self.t('remove_wallet_confirm')} '{name}'?")
        
        yes_button = msg_box.addButton(self.t("yes"), QMessageBox.YesRole)
        no_button = msg_box.addButton(self.t("no"), QMessageBox.NoRole)
        msg_box.setDefaultButton(no_button)
        
        msg_box.exec()
        
        if msg_box.clickedButton() == yes_button:
            result = self.main.backend.remove_wallet(name)
            if result.get("success"):
                self.show_status(f"{self.t('wallet_removed')} '{name}'")
                self.refresh_list()
                self.main.update_wallet_name()
                self.main.reset_all_views()
            else:
                self.show_status(result.get("message", self.t("unknown_error")), True)

    def switch_wallet(self):
        name = self.get_selected_wallet()
        if not name:
            self.show_status(self.t("select_wallet_first"), True)
            return
        
        result = self.main.backend.switch_wallet(name)
        if result.get("success"):
            self.show_status(f"{self.t('wallet_switched_to')}: {name}")
            self.refresh_list()
            self.main.reset_all_views()
        else:
            self.show_status(result.get("message", self.t("unknown_error")), True)

    def derive_addresses(self):
        keyword, ok = QInputDialog.getText(self, self.t("derive_addresses"), 
                                          f"{self.t('keyword_default')}:")
        if not ok:
            return
        if not keyword:
            keyword = "default"
        
        count, ok = QInputDialog.getInt(self, self.t("derive_addresses"), 
                                       self.t("number"), 5, 1, 20, 1)
        if not ok:
            return
        
        result = self.main.backend.derive_addresses(keyword, count)
        if not result.get("success"):
            self.show_status(result.get("message", self.t("error")), True)
            return
        
        addresses = result.get("addresses", [])
        if not addresses:
            self.show_status(self.t("no_addresses_derived"), True)
            return
        
        msg = f"📤 {self.t('derived_addresses')} ({keyword}: 0-{len(addresses)-1})\n"
        msg += "=" * 80 + "\n"
        for addr in addresses:
            idx = addr.get("index", 0)
            address = addr.get("address", "N/A")
            priv = addr.get("private_key", "")
            pub = addr.get("public_key", "")
            msg += f"{idx}: {address}\n"
            msg += f"   Priv: {priv[:30]}...\n"
            msg += f"   Pub:  {pub[:30]}...\n\n"
        
        QMessageBox.information(self, self.t("derived_addresses"), msg)
        self.show_status(f"{self.t('derived')} {len(addresses)} {self.t('addresses')}")

    def wallet_info(self):
        result = self.main.backend.get_wallet_info()
        if not result.get("success"):
            self.show_status(result.get("message", self.t("error")), True)
            return
        
        msg = f"📊 {self.t('wallet_info')}\n"
        msg += "=" * 60 + "\n"
        msg += f"  {self.t('wallet_name')}:       {self.main.backend._get_active_wallet_name()}\n"
        msg += f"  {self.t('crypto')}:     {result.get('crypto', 'N/A')}\n"
        msg += f"  {self.t('network')}:    {result.get('network', 'N/A').upper()}\n"
        msg += f"  {self.t('address')}:    {result.get('address', 'N/A')}\n"
        msg += f"  {self.t('seed_type')}:  {result.get('seed_type', 'N/A')}\n"
        if result.get('balance') is not None:
            msg += f"  {self.t('balance')}:    {result.get('balance', 0):.6f} {result.get('crypto', 'XRP')}\n"
        
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(self.t("wallet_info"))
        msg_box.setText(self.t("show_private_keys"))
        
        yes_button = msg_box.addButton(self.t("yes"), QMessageBox.YesRole)
        no_button = msg_box.addButton(self.t("no"), QMessageBox.NoRole)
        msg_box.setDefaultButton(no_button)
        
        msg_box.exec()
        
        show_private = (msg_box.clickedButton() == yes_button)
        
        if show_private:
            if result.get('mnemonic'):
                msg += f"\n  Mnemonic:   {result.get('mnemonic')}\n"
            if result.get('secret_numbers'):
                msg += f"  Secret Numbers: {result.get('secret_numbers')}\n"
            if result.get('xrp_seed'):
                msg += f"  XRP Seed:   {result.get('xrp_seed')}\n"
            if result.get('stellar_seed'):
                msg += f"  Stellar Seed: {result.get('stellar_seed')}\n"
            if result.get('private_key'):
                msg += f"  Private Key: {result.get('private_key')}\n"
        
        if result.get('derived_wallets'):
            msg += f"\n  📂 {self.t('derived_wallets')}: {len(result.get('derived_wallets', []))}\n"
            for w in result.get('derived_wallets', [])[:5]:
                msg += f"     - {w.get('address', 'N/A')} ({w.get('keyword', 'default')}:{w.get('index', 0)})\n"
        
        QMessageBox.information(self, self.t("wallet_info"), msg)

    def fund_testnet(self):
        result = self.main.backend.fund_testnet()
        if result.get("success"):
            self.show_status(result.get("message", self.t("testnet_funded")))
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def export_wallet(self):
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(self.t("export_wallet"))
        msg_box.setText(self.t("include_private_key"))
        
        yes_button = msg_box.addButton(self.t("yes"), QMessageBox.YesRole)
        no_button = msg_box.addButton(self.t("no"), QMessageBox.NoRole)
        msg_box.setDefaultButton(no_button)
        
        msg_box.exec()
        
        include_private = (msg_box.clickedButton() == yes_button)
        
        result = self.main.backend.export_wallet(include_private)
        if result.get("success"):
            data = result.get("data", {})
            msg = json.dumps(data, indent=2, default=str)
            QMessageBox.information(self, self.t("export_wallet"), 
                f"📤 {self.t('wallet_data')}\n\n{msg[:2000]}\n\n" + 
                ("... troncato" if len(msg) > 2000 else ""))
            self.show_status(self.t("wallet_exported"))
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def change_network(self, network):
        if not self.main.backend:
            return
        try:
            manager = self.main.backend.wallet._xrp_manager
            manager.set_network(network)
            self.show_status(f"{self.t('network_changed_to')}: {network.upper()}")
            self.main.update_wallet_name()
        except Exception as e:
            self.show_status(f"{self.t('error')}: {e}", True)
            self.update_network_status()

    def change_crypto(self, crypto):
        if not self.main.backend:
            return
        try:
            manager = self.main.backend.wallet._xrp_manager
            manager.set_crypto(crypto)
            self.show_status(f"{self.t('crypto_changed_to')}: {crypto}")
            self.main.update_wallet_name()
        except Exception as e:
            self.show_status(f"{self.t('error')}: {e}", True)
            self.update_network_status()