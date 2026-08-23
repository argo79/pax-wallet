"""
History View - Storico transazioni con cache, filtri e feedback
"""

import base64
from datetime import datetime
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *

from .base_view import ListViewWithDetail
from .translations import get_translation


class HistoryView(ListViewWithDetail):
    def __init__(self, main_window):
        self.main = main_window
        self.language = "en"
        super().__init__()
        self.transactions = []
        self.filtered_transactions = []
        self.is_loading = False
        self.setup_controls()
        
        # CORRETTO: usa output_layout invece di list_layout
        self.tx_list = QListWidget()
        self.tx_list.setObjectName("tx_list")
        self.tx_list.itemClicked.connect(self.on_item_clicked)
        self.tx_list.setFont(QFont("Courier New", 10))
        self.output_layout.addWidget(self.tx_list)
        
        self.tx_list.addItem(get_translation(self.language, "click_refresh_to_load_history"))

    def t(self, key):
        """Helper per la traduzione"""
        return get_translation(self.language, key)

    def setup_controls(self):
        layout = self.controls_layout

        # Titolo con lo STESSO stile delle altre viste
        self.title_label = QLabel(self.t("history"))
        self.title_label.setObjectName("view_title")
        layout.addWidget(self.title_label)

        row = QHBoxLayout()
        self.limit_label = QLabel(f"{self.t('limit')}:")
        row.addWidget(self.limit_label)
        
        self.limit_input = QSpinBox()
        self.limit_input.setRange(5, 100)
        self.limit_input.setValue(10)
        row.addWidget(self.limit_input)
        
        self.refresh_btn = QPushButton(self.t("refresh"))
        self.refresh_btn.clicked.connect(self.load_history)
        row.addWidget(self.refresh_btn)
        row.addStretch()
        layout.addLayout(row)

        row2 = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(self.t("search_placeholder"))
        self.search_input.textChanged.connect(self.apply_filters)
        row2.addWidget(self.search_input)
        
        self.filter_combo = QComboBox()
        self.filter_values = [
            ("all", "all"),
            ("received", "received"),
            ("sent", "sent"),
            ("other", "other"),
            ("trustline", "trustline"),
            ("payment", "payment"),
            ("account_set", "account_set")
        ]
        for value, label in self.filter_values:
            self.filter_combo.addItem(self.t(label), value)
        self.filter_combo.currentIndexChanged.connect(self.apply_filters)
        row2.addWidget(self.filter_combo)
        
        self.clear_btn = QPushButton(self.t("clear_filters"))
        self.clear_btn.clicked.connect(self.clear_filters)
        row2.addWidget(self.clear_btn)
        layout.addLayout(row2)

        self.status_layout = QHBoxLayout()
        self.loading_indicator = QLabel("●")
        self.loading_indicator.hide()
        self.status_layout.addWidget(self.loading_indicator)
        
        self.status_label = QLabel(self.t("ready"))
        self.status_layout.addWidget(self.status_label)
        self.status_layout.addStretch()
        
        self.count_label = QLabel("")
        self.status_layout.addWidget(self.count_label)
        
        layout.addLayout(self.status_layout)

    def update_language(self, language):
        """Aggiorna i testi in base alla lingua"""
        self.language = language
        
        # Titolo
        self.title_label.setText(self.t("history"))
        
        # Etichette e bottoni
        self.limit_label.setText(f"{self.t('limit')}:")
        self.search_input.setPlaceholderText(self.t("search_placeholder"))
        self.refresh_btn.setText(self.t("refresh"))
        self.clear_btn.setText(self.t("clear_filters"))
        self.status_label.setText(self.t("ready"))
        
        # Ricostruisci la combo con i valori tradotti
        current_value = self.filter_combo.currentData()
        self.filter_combo.blockSignals(True)
        self.filter_combo.clear()
        for value, label in self.filter_values:
            self.filter_combo.addItem(self.t(label), value)
        
        # Ripristina la selezione precedente
        index = self.filter_combo.findData(current_value)
        if index >= 0:
            self.filter_combo.setCurrentIndex(index)
        self.filter_combo.blockSignals(False)
        
        # Aggiorna il placeholder della lista se è vuota o contiene il placeholder
        if self.tx_list.count() == 1:
            first_item = self.tx_list.item(0)
            if first_item:
                text = first_item.text()
                # Verifica se è un placeholder
                if any(keyword in text for keyword in ['REFRESH', 'AGGIORNA', 'ACTUALIZAR', 'ОБНОВИТЬ']):
                    self.tx_list.item(0).setText(self.t("click_refresh_to_load_history"))
        
        # Aggiorna il titolo del dettaglio tramite la classe base
        super().update_language(language)
        
        # Se ci sono transazioni, riapplica i filtri
        if self.transactions:
            self.apply_filters()

    def set_loading(self, loading):
        self.is_loading = loading
        if loading:
            self.loading_indicator.show()
            self.refresh_btn.setEnabled(False)
            self.status_label.setText(self.t("loading"))
        else:
            self.loading_indicator.hide()
            self.refresh_btn.setEnabled(True)
            self.status_label.setText(self.t("ready"))

    def load_history(self):
        if self.is_loading:
            return
        
        self.set_loading(True)
        self.tx_list.clear()
        self.tx_list.addItem(f"⏳ {self.t('loading_in_progress')}")
        
        QTimer.singleShot(100, self._do_load_history)

    def _do_load_history(self):
        try:
            if not self.main.backend:
                self.tx_list.clear()
                self.tx_list.addItem(f"❌ {self.t('backend_not_available')}")
                self.set_loading(False)
                return

            limit = self.limit_input.value()
            result = self.main.backend.get_history(limit)

            if not result.get("success"):
                self.tx_list.clear()
                self.tx_list.addItem(f"❌ {result.get('message', self.t('error'))}")
                self.set_loading(False)
                return

            self.transactions = result.get("transactions", [])
            self.address = result.get("address", "")
            self.crypto = result.get("crypto", "XRP")
            
            self.apply_filters()
            self.status_label.setText(f"✅ {self.t('loaded_transactions')}: {len(self.transactions)}")
            
        except Exception as e:
            self.tx_list.clear()
            self.tx_list.addItem(f"⚠️ {self.t('error')}: {str(e)[:50]}")
            self.status_label.setText(f"❌ {self.t('error')}: {str(e)[:30]}")
        finally:
            self.set_loading(False)

    def apply_filters(self):
        if not self.transactions:
            self.tx_list.clear()
            self.tx_list.addItem(f"📭 {self.t('load_data_first')}")
            self.count_label.setText("")
            return
        
        # Ottieni il valore del filtro (non il testo visualizzato)
        filter_value = self.filter_combo.currentData()
        search = self.search_input.text().strip().lower()
        crypto = getattr(self, 'crypto', 'XRP')
        
        filtered = []
        for tx_data in self.transactions:
            if crypto == "XLM":
                ops = tx_data.get('_embedded', {}).get('records', [])
                sender = ops[0].get('from', '') if ops else ''
                destination = ops[0].get('to', '') if ops else ''
                memo = tx_data.get('memo', '').lower()
                tx_hash = tx_data.get('hash', '').lower()
                
                if filter_value == "received" and destination != self.address:
                    continue
                if filter_value == "sent" and sender != self.address:
                    continue
                if filter_value == "other" and (destination == self.address or sender == self.address):
                    continue
                
                if search:
                    search_match = (
                        search in memo or
                        search in sender.lower() or
                        search in destination.lower() or
                        search in tx_hash
                    )
                    if not search_match:
                        continue
            else:
                tx = tx_data.get("tx_json", {})
                sender = tx.get("Account", "unknown")
                destination = tx.get("Destination", "unknown")
                memo = self._parse_memo(tx).lower()
                amount = self._parse_amount(tx).lower()
                tx_hash = tx_data.get('hash', '').lower()
                tx_type = tx.get("TransactionType", "")
                
                if filter_value in ["received", "sent", "other"] and tx_type != "Payment":
                    continue
                
                if filter_value == "received" and destination != self.address:
                    continue
                if filter_value == "sent" and sender != self.address:
                    continue
                if filter_value == "other" and (destination == self.address or sender == self.address):
                    continue
                if filter_value == "trustline" and tx_type != "TrustSet":
                    continue
                if filter_value == "payment" and tx_type != "Payment":
                    continue
                if filter_value == "account_set" and tx_type != "AccountSet":
                    continue
                
                if search:
                    search_match = (
                        search in memo or
                        search in sender.lower() or
                        search in destination.lower() or
                        search in tx_hash or
                        search in amount
                    )
                    if not search_match:
                        continue
            
            filtered.append(tx_data)

        self.filtered_transactions = filtered
        self._display_transactions(filtered)
        
        total = len(self.transactions)
        shown = len(filtered)
        if total == shown:
            self.count_label.setText(f"📊 {shown} {self.t('transactions')}")
        else:
            self.count_label.setText(f"📊 {shown} / {total} {self.t('transactions')}")

    def _display_transactions(self, transactions):
        self.tx_list.clear()
        
        if not transactions:
            self.tx_list.addItem(f"📭 {self.t('no_transactions_found')}")
            return

        crypto = getattr(self, 'crypto', 'XRP')
        
        header = f"{'#':<3} {self.t('date_time'):<20} {self.t('type'):<12} {self.t('amount'):<22} {self.t('fee'):<10} {self.t('from_to'):<70} {self.t('memo'):<25}"
        self.tx_list.addItem("=" * 170)
        self.tx_list.addItem(header)
        self.tx_list.addItem("-" * 170)

        for idx, tx_data in enumerate(transactions, 1):
            if crypto == "XLM":
                self._add_xlm_transaction(idx, tx_data)
            else:
                tx = tx_data.get("tx_json", {})
                if tx:
                    self._add_xrp_transaction(idx, tx, tx_data)

        self.tx_list.addItem("=" * 170)

    def clear_filters(self):
        self.search_input.clear()
        self.filter_combo.setCurrentIndex(0)
        self.apply_filters()
        self.status_label.setText(f"✅ {self.t('filters_cleared')}")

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
                memo_dict = memos[0].get("Memo", {})
                memo_data = memo_dict.get("MemoData", "")
                if memo_data:
                    try:
                        memo_bytes = bytes.fromhex(memo_data)
                        memo_str = memo_bytes.decode('utf-8', errors='ignore')
                    except:
                        try:
                            while len(memo_data) % 4 != 0:
                                memo_data += '='
                            memo_bytes = base64.b64decode(memo_data)
                            memo_str = memo_bytes.decode('utf-8', errors='ignore')
                        except:
                            memo_str = memo_data
                    memo_str = ''.join(c for c in memo_str if c.isprintable() or c == ' ')
                    return memo_str.strip()
            except:
                pass
        return ""

    def on_item_clicked(self, item):
        if not hasattr(self, 'filtered_transactions'):
            return
        idx = self.tx_list.currentRow() - 3
        if idx < 0 or idx >= len(self.filtered_transactions):
            return
        
        crypto = getattr(self, 'crypto', 'XRP')
        tx_data = self.filtered_transactions[idx]
        
        if crypto == "XLM":
            ops = tx_data.get('_embedded', {}).get('records', [])
            op = ops[0] if ops else {}
            op_type = op.get('type', '')
            
            html = f"""
            <b>{self.t('hash')}:</b> {tx_data.get('hash', 'N/A')}<br>
            <b>{self.t('type')}:</b> {op_type}<br>
            <b>{self.t('from')}:</b> {op.get('from', 'N/A')}<br>
            <b>{self.t('to')}:</b> {op.get('to', op.get('account', 'N/A'))}<br>
            <b>{self.t('amount')}:</b> {op.get('amount', 'N/A')}<br>
            <b>{self.t('fee')}:</b> {tx_data.get('fee_charged', 'N/A')} stroops<br>
            <b>{self.t('memo')}:</b> {tx_data.get('memo', '')}<br>
            <b>{self.t('date')}:</b> {tx_data.get('created_at', 'N/A')}
            """
        else:
            tx = tx_data.get("tx_json", {})
            tx_type = tx.get("TransactionType", "")
            
            html = f"""
            <b>{self.t('hash')}:</b> {tx_data.get('hash', 'N/A')}<br>
            <b>{self.t('type')}:</b> {tx_type}<br>
            <b>{self.t('from')}:</b> {tx.get('Account', 'N/A')}<br>
            <b>{self.t('to')}:</b> {tx.get('Destination', 'N/A')}<br>
            <b>{self.t('amount')}:</b> {self._parse_amount(tx)}<br>
            <b>{self.t('fee')}:</b> {self._parse_fee(tx)} XRP<br>
            <b>{self.t('memo')}:</b> {self._parse_memo(tx)}<br>
            <b>Ledger:</b> {tx_data.get('ledger_index', 'N/A')}<br>
            <b>{self.t('date')}:</b> {tx_data.get('close_time_iso', 'N/A')}
            """
        
        self.set_detail_html(html)

    def _add_xlm_transaction(self, idx, tx_data):
        """Aggiunge una transazione XLM alla lista"""
        created_at = tx_data.get('created_at', '')
        date_str = created_at.replace('T', ' ').replace('Z', '')[:19] if created_at else 'N/A'
        
        amount_str = ""
        direction = self.t("other")
        da_a = ""
        memo_str = tx_data.get('memo', '')[:25]
        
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
                if to_acct == self.address:
                    direction = self.t("received")
                    da_a = f"{self.t('from')}: {from_acct}"
                elif from_acct == self.address:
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
                if to_acct == self.address:
                    direction = self.t("received")
                    da_a = f"{self.t('from')}: {from_acct}"
                else:
                    direction = self.t("sent")
                    da_a = f"{self.t('to')}: {to_acct}"
            
            elif op_type == 'account_merge':
                from_acct = op.get('account', '')
                to_acct = op.get('into', '')
                direction = self.t("merge")
                da_a = f"{from_acct} → {to_acct}"
                amount_str = self.t("merge")
        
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
        
        line = f"{idx:<3} {date_str[:19]:<20} {direction:<12} {amount_str:<22} {fee_str:<10} {da_a:<70} {memo_str:<25}"
        self.tx_list.addItem(line)

    def _add_xrp_transaction(self, idx, tx, tx_data):
        """Aggiunge una transazione XRP alla lista"""
        tx_type = tx.get("TransactionType", "Unknown")
        date_str = self._parse_date(tx, tx_data)
        fee_str = self._parse_fee(tx)
        memo_str = self._parse_memo(tx)[:25]

        # Mappa dei tipi di transazione XRP verso le chiavi di traduzione
        type_translation_map = {
            "Payment": self.t("payment"),
            "TrustSet": self.t("trustline"),
            "AccountSet": self.t("account_set"),
            "EscrowCreate": self.t("escrow_create"),
            "EscrowCancel": self.t("escrow_cancel"),
            "EscrowFinish": self.t("escrow_finish"),
            "OfferCreate": self.t("offer_create"),
            "OfferCancel": self.t("offer_cancel"),
            "PaymentChannelCreate": self.t("payment_channel_create"),
            "PaymentChannelFund": self.t("payment_channel_fund"),
            "PaymentChannelClaim": self.t("payment_channel_claim"),
            "SetRegularKey": self.t("set_regular_key"),
            "SignerListSet": self.t("signer_list_set"),
        }

        direction = type_translation_map.get(tx_type, tx_type)
        amount_str = ""
        da_a = ""
        
        if tx_type == "Payment":
            amount_str = self._parse_amount(tx)
            direction, da_a = self._parse_direction(tx, self.address)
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
            direction = self.t("trustline")
            da_a = f"{self.t('issuer')}: {issuer}"
        elif tx_type == "AccountSet":
            direction = self.t("account_set")
            da_a = self.t("account_flags_modified")
        
        if len(da_a) > 68:
            da_a = da_a[:65] + "..."
        
        line = f"{idx:<3} {date_str[:19]:<20} {direction:<12} {amount_str:<22} {fee_str:<10} {da_a:<70} {memo_str:<25}"
        self.tx_list.addItem(line)