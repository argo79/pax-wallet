"""
Address Book View - Rubrica indirizzi per PAX Wallet GUI
"""

import json
from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *

from .base_view import ListViewWithDetail
from wallet_backend import format_time_ago
from .translations import get_translation


class AddressBookView(ListViewWithDetail):
    """View per la gestione della rubrica"""
    
    def __init__(self, main_window):
        self.main = main_window
        self.language = getattr(main_window, 'current_language', 'it')
        super().__init__()
        self.contacts = []
        self.setup_controls()
        self.setup_list()
        self.refresh_contacts()
    
    def tr(self, key):
        """Restituisce la stringa tradotta per la lingua corrente."""
        return get_translation(self.language, key)
    
    def update_language(self, language):
        """Aggiorna i testi quando cambia la lingua - NON tocca la grafica"""
        self.language = language
        
        self.title_label.setText(self.tr("address_book"))
        self.legend_label.setText(f"📌 AUTO = {self.tr('auto_contact')} | MANUAL = {self.tr('manual_contact')}")
        self.refresh_btn.setText(self.tr("refresh"))
        self.search_label.setText(self.tr("search") + ":")
        self.search_input.setPlaceholderText(self.tr("search"))
        self.sort_label.setText(self.tr("sort_by") + ":")
        
        current_sort = self.sort_combo.currentData()
        self.sort_combo.blockSignals(True)
        self.sort_combo.clear()
        self.sort_combo.addItem(self.tr("sort_name"), "name")
        self.sort_combo.addItem(self.tr("sort_last_used"), "last_used")
        self.sort_combo.addItem(self.tr("sort_transactions"), "tx_count")
        index = self.sort_combo.findData(current_sort)
        if index >= 0:
            self.sort_combo.setCurrentIndex(index)
        self.sort_combo.blockSignals(False)
        
        self.add_btn.setText(self.tr("add_contact"))
        self.edit_btn.setText(self.tr("edit_contact"))
        self.delete_btn.setText(self.tr("delete_contact"))
        self.fav_btn.setText(self.tr("toggle_favorite"))
        self.send_btn.setText(self.tr("send_to"))
        self.info_btn.setText(self.tr("address_info"))
        
        self.refresh_contacts()
        self.clear_detail()
        super().update_language(language)
    
    def setup_controls(self):
        layout = self.controls_layout

        self.title_label = QLabel(self.tr("address_book"))
        self.title_label.setObjectName("view_title")
        layout.addWidget(self.title_label)

        self.legend_label = QLabel(f"📌 AUTO = {self.tr('auto_contact')} | MANUAL = {self.tr('manual_contact')}")
        self.legend_label.setObjectName("status")
        self.legend_label.setStyleSheet("color: #8892b0; font-size: 11px;")
        layout.addWidget(self.legend_label)

        # Riga 1: Refresh, Cerca, Ordinamento
        row = QHBoxLayout()

        self.refresh_btn = QPushButton(self.tr("refresh"))
        self.refresh_btn.clicked.connect(self.refresh_contacts)
        row.addWidget(self.refresh_btn)

        row.addSpacing(5)
        self.search_label = QLabel(self.tr("search") + ":")
        row.addWidget(self.search_label)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(self.tr("search"))
        self.search_input.textChanged.connect(self.search_contacts)
        row.addWidget(self.search_input)

        row.addSpacing(5)
        self.sort_label = QLabel(self.tr("sort_by") + ":")
        row.addWidget(self.sort_label)
        self.sort_combo = QComboBox()
        self.sort_combo.addItem(self.tr("sort_name"), "name")
        self.sort_combo.addItem(self.tr("sort_last_used"), "last_used")
        self.sort_combo.addItem(self.tr("sort_transactions"), "tx_count")
        self.sort_combo.setCurrentIndex(0)
        self.sort_combo.currentIndexChanged.connect(self.refresh_contacts)
        row.addWidget(self.sort_combo)

        row.addStretch()
        layout.addLayout(row)

        # Riga 2: Bottoni azioni PRIMA FILA
        btn_layout1 = QHBoxLayout()

        self.add_btn = QPushButton(self.tr("add_contact"))
        self.add_btn.clicked.connect(self.add_contact)
        btn_layout1.addWidget(self.add_btn)

        self.edit_btn = QPushButton(self.tr("edit_contact"))
        self.edit_btn.clicked.connect(self.edit_contact)
        btn_layout1.addWidget(self.edit_btn)

        self.delete_btn = QPushButton(self.tr("delete_contact"))
        self.delete_btn.clicked.connect(self.delete_contact)
        btn_layout1.addWidget(self.delete_btn)

        self.fav_btn = QPushButton(self.tr("toggle_favorite"))
        self.fav_btn.clicked.connect(self.toggle_favorite)
        btn_layout1.addWidget(self.fav_btn)

        btn_layout1.addStretch()
        layout.addLayout(btn_layout1)

        # Riga 3: Bottoni azioni SECONDA FILA
        btn_layout2 = QHBoxLayout()

        self.send_btn = QPushButton(self.tr("send_to"))
        self.send_btn.setStyleSheet("background-color: #00ff41; color: #0a0a0a; font-weight: bold;")
        self.send_btn.clicked.connect(self.send_to_contact)
        btn_layout2.addWidget(self.send_btn)

        self.info_btn = QPushButton(self.tr("address_info"))
        self.info_btn.setStyleSheet("background-color: #3498db; color: white; font-weight: bold;")
        self.info_btn.clicked.connect(self.show_address_info)
        btn_layout2.addWidget(self.info_btn)

        btn_layout2.addStretch()
        layout.addLayout(btn_layout2)

        self.count_label = QLabel()
        self.count_label.setObjectName("status")
        self.count_label.setWordWrap(True)
        layout.addWidget(self.count_label)

    def setup_list(self):
        self.contact_list = QListWidget()
        self.contact_list.setObjectName("contact_list")
        self.contact_list.setFont(QFont("Courier New", 10))
        self.contact_list.itemClicked.connect(self.on_contact_clicked)
        self.contact_list.setAlternatingRowColors(True)
        self.output_layout.addWidget(self.contact_list)

    def show_address_info(self):
        """Mostra tutte le info dell'indirizzo del contatto selezionato usando il routing del backend"""
        current = self.contact_list.currentItem()
        if not current:
            QMessageBox.warning(self, self.tr("error"), self.tr("select_contact_first"))
            return

        contact = current.data(Qt.UserRole)
        if not contact:
            return

        address = contact.get('address', '')
        crypto = contact.get('crypto', 'XRP')
        
        if not address:
            QMessageBox.warning(self, self.tr("error"), self.tr("invalid_address"))
            return

        routing_info = ""
        if self.main.backend:
            if hasattr(self.main.backend, 'use_tor') and self.main.backend.use_tor:
                routing_info = f"🧅 {self.tr('tor')}"
            elif hasattr(self.main.backend, 'use_internet') and not self.main.backend.use_internet:
                routing_info = f"📡 {self.tr('reticulum')}"
            else:
                routing_info = f"🌐 {self.tr('internet')}"
        
        self.set_detail_html(f"⏳ <b>{self.tr('querying_ledger')} {address}</b><br><i>{self.tr('routing')}: {routing_info}</i>")
        QApplication.processEvents()

        QTimer.singleShot(100, lambda: self._fetch_address_info(address, crypto))

    def _fetch_address_info(self, address, crypto):
        """Fetch info usando il backend (che gestisce Internet/TOR/Reticulum)"""
        try:
            if not self.main.backend:
                self.set_detail_html(f"❌ <b>{self.tr('backend_not_available')}</b>")
                return
            
            result = self.main.backend.get_account_info(address, crypto)
            
            if result and result.get("success"):
                self._display_account_info(result.get("account", {}), crypto)
            else:
                msg = result.get('message', self.tr('unknown_error')) if result else self.tr('unknown_error')
                self.set_detail_html(f"❌ <b>{self.tr('error')}:</b> {msg}")
                
        except Exception as e:
            self.set_detail_html(f"❌ <b>{self.tr('error')}:</b> {str(e)}")

    def _query_ledger_fallback(self, address, crypto):
        """Fallback: prova a interrogare direttamente se il backend non ha il metodo"""
        try:
            if crypto == "XRP":
                if hasattr(self.main.backend, 'xrp_client'):
                    client = self.main.backend.xrp_client
                elif hasattr(self.main.backend, 'get_xrp_client'):
                    client = self.main.backend.get_xrp_client()
                else:
                    return {"success": False, "message": self.tr("no_xrp_client")}
                
                from xrpl.models.requests import AccountInfo
                req = AccountInfo(account=address)
                response = client.request(req)
                
                if response.is_successful():
                    account_data = response.result.get('account_data', {})
                    
                    domain_hex = account_data.get('Domain', '')
                    domain = ''
                    if domain_hex:
                        try:
                            domain = bytes.fromhex(domain_hex).decode('ascii')
                        except:
                            domain = domain_hex
                    
                    return {
                        "success": True,
                        "account": {
                            "address": address,
                            "balance": int(account_data.get('Balance', 0)) / 1000000,
                            "domain": domain,
                            "email_hash": account_data.get('EmailHash', ''),
                            "message_key": account_data.get('MessageKey', ''),
                            "sequence": account_data.get('Sequence', 0),
                            "flags": account_data.get('Flags', 0),
                            "owner_count": account_data.get('OwnerCount', 0),
                            "previous_txn_id": account_data.get('PreviousTxnID', ''),
                            "previous_txn_lgr_seq": account_data.get('PreviousTxnLgrSeq', 0),
                        }
                    }
                else:
                    return {"success": False, "message": self.tr("ledger_error")}
            
            elif crypto == "XLM":
                if hasattr(self.main.backend, 'stellar_server'):
                    return {"success": False, "message": self.tr("xlm_info_not_implemented")}
                else:
                    return {"success": False, "message": self.tr("no_stellar_server")}
            
            return {"success": False, "message": f"{self.tr('unsupported_crypto')}: {crypto}"}
            
        except ImportError as e:
            return {"success": False, "message": f"{self.tr('missing_library')}: {e}"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def _display_account_info(self, account, crypto):
        """Mostra le info dell'account in HTML"""
        if crypto == "XRP":
            flags = account.get('flags', 0)
            flag_list = []
            if flags & 0x00000001:
                flag_list.append("lsfPasswordSpent")
            if flags & 0x00000002:
                flag_list.append("lsfRequireDestTag")
            if flags & 0x00000004:
                flag_list.append("lsfRequireAuth")
            if flags & 0x00000008:
                flag_list.append("lsfDisallowXRP")
            if flags & 0x00000010:
                flag_list.append("lsfDisableMaster")
            if flags & 0x00000020:
                flag_list.append("lsfNoFreeze")
            if flags & 0x00000040:
                flag_list.append("lsfGlobalFreeze")
            if flags & 0x00010000:
                flag_list.append("lsfDepositAuth")
            if flags & 0x00020000:
                flag_list.append("lsfDisallowXRP")
            if flags & 0x00040000:
                flag_list.append("lsfRequireDestTag")
            if flags & 0x00080000:
                flag_list.append("lsfRequireAuth")
            if flags & 0x00100000:
                flag_list.append("lsfDisallowIncomingNFTokenOffer")
            if flags & 0x00200000:
                flag_list.append("lsfDisallowIncomingCheck")
            if flags & 0x00400000:
                flag_list.append("lsfDisallowIncomingPayChan")
            if flags & 0x00800000:
                flag_list.append("lsfDefaultRipple")

            flags_str = ', '.join(flag_list) if flag_list else self.tr("no_special_flags")

            # CONVERSIONI SICURE
            try:
                balance = float(account.get('balance', 0))
            except:
                balance = 0.0

            try:
                sequence = int(account.get('sequence', 0))
            except:
                sequence = 0

            try:
                owner_count = int(account.get('total_objects', account.get('owner_count', 0)))
            except:
                owner_count = 0

            domain = account.get('domain', '') or 'N/A'
            email_hash = account.get('email_hash', '') or 'N/A'
            message_key = account.get('message_key', '') or 'N/A'
            regular_key = account.get('regular_key', '') or 'N/A'
            tick_size = account.get('tick_size', '') or 'N/A'
            transfer_rate = account.get('transfer_rate', '') or 'N/A'
            prev_txn = account.get('previous_txn_id', '') or 'N/A'
            prev_lgr = account.get('previous_txn_lgr_seq', 0) or 0

            # OGGETTI
            object_counts = account.get('object_counts', {})
            nft_count = account.get('nft_count', 0)
            nft_ids = account.get('nft_ids', [])
            nft_uris = account.get('nft_uris', [])
            trustlines = account.get('trustlines', [])

            # Costruisci la parte oggetti
            objects_html = ""
            if object_counts:
                objects_html += f"<b>📦 {self.tr('objects')}:</b><br>"
                for obj_type, count in sorted(object_counts.items()):
                    icon = "🏷️"
                    if obj_type == "NFTokenPage":
                        icon = "🖼️"
                    elif obj_type == "Check":
                        icon = "✅"
                    elif obj_type == "Escrow":
                        icon = "🔒"
                    elif obj_type == "PayChannel":
                        icon = "💳"
                    elif obj_type == "RippleState":
                        icon = "🔗"
                    objects_html += f"&nbsp;&nbsp;{icon} {obj_type}: {count}<br>"

                if nft_count > 0:
                    objects_html += f"&nbsp;&nbsp;🖼️ NFT totali: {nft_count}<br>"

                if nft_ids:
                    objects_html += f"<b>🖼️ NFT IDs:</b><br>"
                    for nft_id in nft_ids[:10]:
                        objects_html += f"&nbsp;&nbsp;{nft_id}<br>"

                if nft_uris:
                    objects_html += f"<b>🔗 NFT URIs:</b><br>"
                    for uri in nft_uris[:10]:
                        objects_html += f"&nbsp;&nbsp;{uri}<br>"

            # Trustlines
            trustlines_html = ""
            if trustlines:
                trustlines_html = f"<b>🔗 {self.tr('trustlines')} ({len(trustlines)}):</b><br>"
                for tl in trustlines[:5]:
                    currency = tl.get('currency', '?')
                    issuer = tl.get('issuer', 'N/A')
                    balance_tl = tl.get('balance', '0')
                    limit_tl = tl.get('limit', '0')
                    flags_tl = tl.get('flags', '')

                    trustlines_html += f"&nbsp;&nbsp;{currency} - {issuer}<br>"
                    trustlines_html += f"&nbsp;&nbsp;&nbsp;&nbsp;Balance: {balance_tl} | Limit: {limit_tl}"

                    if flags_tl:
                        trustlines_html += f" | Flags: {flags_tl}"

                    trustlines_html += "<br>"

            html = f"""
            <b>📋 {self.tr('address_info_title')} XRP</b><br>
            <hr>
            <b>🏦 {self.tr('address')}:</b> {account.get('address', 'N/A')}<br>
            <b>💰 {self.tr('balance')}:</b> {balance:.6f} XRP<br>
            <b>📊 {self.tr('sequence')}:</b> {sequence}<br>
            <br>
            <b>🌐 {self.tr('domain')}:</b> {domain}<br>
            <b>📧 {self.tr('email_hash')}:</b> {email_hash}<br>
            <b>🔑 {self.tr('message_key')}:</b> {message_key}<br>
            <b>🔑 {self.tr('regular_key')}:</b> {regular_key}<br>
            <br>
            <b>🚩 {self.tr('flags')}:</b> {flags_str}<br>
            <b>📦 {self.tr('owner_count')}:</b> {owner_count}<br>
            <b>📊 {self.tr('tick_size')}:</b> {tick_size}<br>
            <b>📊 {self.tr('transfer_rate')}:</b> {transfer_rate}<br>
            <br>
            {objects_html}
            {trustlines_html}
            <br>
            <b>🕐 {self.tr('last_transaction')}:</b> {prev_txn}<br>
            <b>📚 {self.tr('ledger_index')}:</b> {prev_lgr}<br>
            <hr>
            <i>{self.tr('ledger_data')}</i>
            """
            self.set_detail_html(html)

        elif crypto == "XLM":
            try:
                balance = float(account.get('balance', 0))
            except:
                balance = 0.0

            try:
                signers_count = int(account.get('signers_count', 0))
            except:
                signers_count = 0

            try:
                subentry_count = int(account.get('subentry_count', 0))
            except:
                subentry_count = 0

            domain = account.get('domain', '') or 'N/A'
            last_modified = account.get('last_modified_time', '') or 'N/A'

            html = f"""
            <b>📋 {self.tr('address_info_title')} XLM</b><br>
            <hr>
            <b>🏦 {self.tr('address')}:</b> {account.get('address', 'N/A')}<br>
            <b>💰 {self.tr('balance')}:</b> {balance:.7f} XLM<br>
            <b>📊 {self.tr('sequence')}:</b> {account.get('sequence', 'N/A')}<br>
            <br>
            <b>🌐 {self.tr('domain')}:</b> {domain}<br>
            <b>🔑 {self.tr('signers_count')}:</b> {signers_count}<br>
            <b>📦 {self.tr('subentry_count')}:</b> {subentry_count}<br>
            <b>🕐 {self.tr('last_modified')}:</b> {last_modified}<br>
            <hr>
            <i>{self.tr('ledger_data')}</i>
            """
            self.set_detail_html(html)

    def refresh_contacts(self):
        """Aggiorna la lista contatti"""
        if not self.main.backend:
            return

        sort_by = self.sort_combo.currentData() or "name"
        search = self.search_input.text().strip() or None

        result = self.main.backend.get_contacts(sort_by=sort_by, search=search)

        if not result.get("success"):
            self.contact_list.clear()
            self.contact_list.addItem(f"❌ {result.get('message', self.tr('error'))}")
            return

        self.contacts = result.get("contacts", [])
        self.contact_list.clear()

        if not self.contacts:
            self.contact_list.addItem(self.tr("no_contacts"))
            self.count_label.setText(self.tr("zero_contacts"))
            return

        stats = result.get("stats", {})

        header = f"{'⭐':<3} {self.tr('name'):<22} {self.tr('address'):<40} {self.tr('crypto'):<6} {self.tr('source'):<8} {'TX':<6} {self.tr('last_transaction')}"
        header_item = QListWidgetItem(header)
        header_item.setData(Qt.UserRole, None)
        header_item.setForeground(QColor("#00ff41"))
        header_item.setBackground(QColor("#0a0a0a"))
        font = QFont("Courier New", 10, QFont.Bold)
        header_item.setFont(font)
        self.contact_list.addItem(header_item)

        sep = "-" * 110
        sep_item = QListWidgetItem(sep)
        sep_item.setData(Qt.UserRole, None)
        sep_item.setForeground(QColor("#003b00"))
        self.contact_list.addItem(sep_item)

        for c in self.contacts:
            name = c.get("name", self.tr("unknown"))
            address = c.get("address", self.tr("unknown"))
            crypto = c.get("crypto", "XRP")
            star = "⭐" if c.get("is_favorite") else "  "
            source = c.get("source", "auto")
            source_label = self.tr("source_auto") if source == "auto" else self.tr("source_manual")
            tx_count = c.get("tx_count", 0)
            last_used = c.get("last_used", 0)
            last_str = format_time_ago(last_used) if last_used else self.tr("never")

            item_text = f"{star:<3} {name[:20]:<22} {address:<40} {crypto:<6} {source_label[:8]:<8} {tx_count:<6} {last_str}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.UserRole, c)
            self.contact_list.addItem(item)

        self.count_label.setText(
            f"{len(self.contacts)} {self.tr('contacts_count')} "
            f"({self.tr('total')}: {stats.get('total', 0)} | "
            f"{self.tr('favorites')}: {stats.get('favorites', 0)})"
        )

        self.clear_detail()

    def search_contacts(self):
        self.refresh_contacts()

    def on_contact_clicked(self, item):
        """Mostra dettaglio contatto"""
        contact = item.data(Qt.UserRole)
        if not contact:
            return

        source_text = self.tr("source_manual_yes") if contact.get('source') == 'manual' else self.tr("source_auto_yes")
        fav_text = self.tr("yes_star") if contact.get('is_favorite') else self.tr("no_cross")
        tags_text = ', '.join(contact.get('tags', [])) or self.tr("none")
        notes_text = contact.get('notes', '') or self.tr("none")

        html = f"""
        <b>📇 {self.tr('contact_details')}</b><br><br>
        <b>{self.tr('name')}:</b> {contact.get('name', self.tr('unknown'))}<br>
        <b>{self.tr('address')}:</b> {contact.get('address', self.tr('unknown'))}<br>
        <b>{self.tr('crypto')}:</b> {contact.get('crypto', 'XRP')}<br>
        <b>{self.tr('network')}:</b> {contact.get('network', 'mainnet').upper()}<br>
        <b>{self.tr('source')}:</b> {source_text}<br>
        <b>{self.tr('favorite')}:</b> {fav_text}<br>
        <b>{self.tr('tags')}:</b> {tags_text}<br>
        <b>{self.tr('notes')}:</b> {notes_text}<br>
        <hr>
        <b>{self.tr('first_transaction')}:</b> {format_time_ago(contact.get('first_seen', 0)) or self.tr('never')}<br>
        <b>{self.tr('last_transaction')}:</b> {format_time_ago(contact.get('last_used', 0)) or self.tr('never')}<br>
        <b>{self.tr('transactions')}:</b> {contact.get('tx_count', 0)}<br>
        """
        self.set_detail_html(html)

    def send_to_contact(self):
        """Invia al contatto selezionato"""
        current = self.contact_list.currentItem()
        if not current:
            QMessageBox.warning(self, self.tr("error"), self.tr("select_contact_first"))
            return

        contact = current.data(Qt.UserRole)
        if not contact:
            return

        address = contact.get('address', '')
        if not address:
            QMessageBox.warning(self, self.tr("error"), self.tr("invalid_address"))
            return

        name = contact.get('name', '')
        crypto = contact.get('crypto', 'XRP')

        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(self.tr("confirm"))
        msg_box.setIcon(QMessageBox.Question)
        msg_box.setText(f"{self.tr('send_to')} '{name}' ({crypto})?\n\n{self.tr('address')}: {address}")
        yes_button = msg_box.addButton(self.tr("yes"), QMessageBox.YesRole)
        no_button = msg_box.addButton(self.tr("no"), QMessageBox.NoRole)
        msg_box.setDefaultButton(yes_button)
        msg_box.exec()

        if msg_box.clickedButton() == yes_button:
            self.main.switch_view(1)

            if hasattr(self.main, 'send_view'):
                self.main.send_view.address_input.setText(address)
                self.main.send_view.address_input.setFocus()

                if name:
                    self.main.send_view.status_label.setText(f"📇 {self.tr('recipient')}: {name} ({crypto})")
                else:
                    self.main.send_view.status_label.setText(f"📇 {self.tr('recipient')}: {address[:16]}...")

    def add_contact(self):
        """Aggiungi nuovo contatto"""
        if not self.main.backend:
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("add_contact"))
        dialog.setMinimumWidth(400)
        dialog.setModal(True)

        layout = QVBoxLayout(dialog)
        form = QFormLayout()

        address_input = QLineEdit()
        address_input.setPlaceholderText(self.tr("address"))
        form.addRow(self.tr("contact_address") + ":", address_input)

        name_input = QLineEdit()
        name_input.setPlaceholderText(self.tr("contact_name"))
        form.addRow(self.tr("contact_name") + ":", name_input)

        crypto_combo = QComboBox()
        crypto_combo.addItems(["XRP", "XLM"])
        form.addRow(self.tr("crypto") + ":", crypto_combo)

        network_combo = QComboBox()
        network_combo.addItems(["mainnet", "testnet"])
        form.addRow(self.tr("network") + ":", network_combo)

        tags_input = QLineEdit()
        tags_input.setPlaceholderText(self.tr("tags"))
        form.addRow(self.tr("tags") + ":", tags_input)

        notes_input = QTextEdit()
        notes_input.setMaximumHeight(80)
        form.addRow(self.tr("notes") + ":", notes_input)

        fav_check = QCheckBox(self.tr("favorite"))
        form.addRow("", fav_check)

        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(self.tr("save_contact"))
        buttons.button(QDialogButtonBox.Cancel).setText(self.tr("cancel_contact"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec() == QDialog.Accepted:
            address = address_input.text().strip()
            name = name_input.text().strip() or address[:12]
            crypto = crypto_combo.currentText()
            network = network_combo.currentText()
            tags = [t.strip() for t in tags_input.text().split(",") if t.strip()]
            notes = notes_input.toPlainText().strip()
            is_favorite = fav_check.isChecked()

            if not address:
                QMessageBox.warning(self, self.tr("error"), self.tr("address_required"))
                return

            result = self.main.backend.add_contact(
                address, name, crypto, network, tags, notes, is_favorite
            )

            if result.get("success"):
                QMessageBox.information(self, self.tr("success"), self.tr("contact_added"))
                self.refresh_contacts()
            else:
                QMessageBox.critical(self, self.tr("error"), result.get("message", self.tr("unknown_error")))

    def edit_contact(self):
        """Modifica contatto selezionato"""
        current = self.contact_list.currentItem()
        if not current:
            QMessageBox.warning(self, self.tr("error"), self.tr("select_contact_first"))
            return

        contact = current.data(Qt.UserRole)
        if not contact:
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("edit_contact"))
        dialog.setMinimumWidth(400)
        dialog.setModal(True)

        layout = QVBoxLayout(dialog)
        form = QFormLayout()

        address_label = QLabel(contact.get('address', self.tr("unknown")))
        form.addRow(self.tr("contact_address") + ":", address_label)

        name_input = QLineEdit(contact.get('name', ''))
        form.addRow(self.tr("contact_name") + ":", name_input)

        crypto_combo = QComboBox()
        crypto_combo.addItems(["XRP", "XLM"])
        crypto_combo.setCurrentText(contact.get('crypto', 'XRP'))
        form.addRow(self.tr("crypto") + ":", crypto_combo)

        tags_input = QLineEdit(', '.join(contact.get('tags', [])))
        tags_input.setPlaceholderText(self.tr("tags"))
        form.addRow(self.tr("tags") + ":", tags_input)

        notes_input = QTextEdit(contact.get('notes', ''))
        notes_input.setMaximumHeight(80)
        form.addRow(self.tr("notes") + ":", notes_input)

        fav_check = QCheckBox(self.tr("favorite"))
        fav_check.setChecked(contact.get('is_favorite', False))
        form.addRow("", fav_check)

        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(self.tr("save_contact"))
        buttons.button(QDialogButtonBox.Cancel).setText(self.tr("cancel_contact"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec() == QDialog.Accepted:
            name = name_input.text().strip() or contact.get('address', 'N/A')[:12]
            crypto = crypto_combo.currentText()
            tags = [t.strip() for t in tags_input.text().split(",") if t.strip()]
            notes = notes_input.toPlainText().strip()
            is_favorite = fav_check.isChecked()

            result = self.main.backend.add_contact(
                contact.get('address'),
                name, crypto, None, tags, notes, is_favorite
            )

            if result.get("success"):
                QMessageBox.information(self, self.tr("success"), self.tr("contact_updated"))
                self.refresh_contacts()
            else:
                QMessageBox.critical(self, self.tr("error"), result.get("message", self.tr("unknown_error")))

    def delete_contact(self):
        """Elimina contatto selezionato"""
        current = self.contact_list.currentItem()
        if not current:
            QMessageBox.warning(self, self.tr("error"), self.tr("select_contact_first"))
            return

        contact = current.data(Qt.UserRole)
        if not contact:
            return

        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(self.tr("confirm"))
        msg_box.setIcon(QMessageBox.Question)
        msg_box.setText(f"{self.tr('delete_contact_confirm')}: '{contact.get('name')}'?")
        yes_button = msg_box.addButton(self.tr("yes"), QMessageBox.YesRole)
        no_button = msg_box.addButton(self.tr("no"), QMessageBox.NoRole)
        msg_box.setDefaultButton(yes_button)
        msg_box.exec()

        if msg_box.clickedButton() == yes_button:
            result = self.main.backend.delete_contact(contact.get('address'))
            if result.get("success"):
                QMessageBox.information(self, self.tr("success"), self.tr("contact_deleted"))
                self.refresh_contacts()
            else:
                QMessageBox.critical(self, self.tr("error"), result.get("message", self.tr("unknown_error")))

    def toggle_favorite(self):
        """Toggle preferito per contatto selezionato"""
        current = self.contact_list.currentItem()
        if not current:
            QMessageBox.warning(self, self.tr("error"), self.tr("select_contact_first"))
            return

        contact = current.data(Qt.UserRole)
        if not contact:
            return

        result = self.main.backend.toggle_favorite(contact.get('address'))
        if result.get("success"):
            self.refresh_contacts()
            self.status_label.setText(self.tr("favorite_updated"))
        else:
            QMessageBox.critical(self, self.tr("error"), result.get("message", self.tr("unknown_error")))

    def clear_detail(self):
        self.set_detail_html(self.tr("select_contact_to_view"))