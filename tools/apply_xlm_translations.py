#!/usr/bin/env python3
"""tools/apply_xlm_translations.py — traduzioni EN per commands.xlm (R5c)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NL = chr(10)

EN = {
    "check_stellar_available.installa_con_pip_install_stellar_sdk": "   Install with: pip install stellar-sdk",
    "check_stellar_available.stellar_sdk_non_installato": "❌ stellar-sdk not installed!",
    "faucet_xlm.controlla_il_saldo_con_balance": "💰 Check the balance with 'balance'",
    "faucet_xlm.dettaglio_error_data_get_detail_n_a": "   Detail: {arg1}",
    "faucet_xlm.errore_di_connessione_a_friendbot": "❌ Connection error to Friendbot",
    "faucet_xlm.errore_response_status_code": "❌ Error: {arg1}",
    "faucet_xlm.il_faucet_xlm_funziona_solo_su_testnet": "❌ The XLM faucet works ONLY on TESTNET!",
    "faucet_xlm.n_faucet_xlm_richiesta_xlm_di_test": NL + "💰 FAUCET XLM - TEST XLM REQUEST",
    "faucet_xlm.nessun_wallet_caricato_crea_un_wallet_pr": "❌ No wallet loaded. Create a wallet first.",
    "faucet_xlm.nuovo_saldo_balance_7f_xlm": "💰 New balance: {balance:.7f} XLM",
    "faucet_xlm.richiesta_per_address": "📤 Request for: {address}",
    "faucet_xlm.risposta_response_text_200": "   Response: {arg1}",
    "faucet_xlm.timeout_nella_richiesta_a_friendbot": "❌ Timeout in the request to Friendbot",
    "faucet_xlm.xlm_di_test_ricevuti": "✅ TEST XLM RECEIVED!",
    "history_xlm.errore_di_connessione_a_horizon": "❌ Connection error to Horizon",
    "history_xlm.errore_e": "❌ Error: {e}",
    "history_xlm.errore_horizon_response_status_code": "❌ Horizon error: {arg1}",
    "history_xlm.indirizzo_address": "Address: {address}",
    "history_xlm.limite_limit_transazioni": "Limit:     {limit} transactions",
    "history_xlm.limite_massimo_200_transazioni": "⚠️  Maximum 200 transactions",
    "history_xlm.mostrate_min_len_transactions_limit_di_l": "📊 Showing {arg1} of {arg2} transactions",
    "history_xlm.n_storico_transazioni_xlm": NL + "📜 XLM TRANSACTION HISTORY",
    "history_xlm.n_visualizza_tutto_explorer": NL + "🔗 View all: {explorer}",
    "history_xlm.nessun_wallet_caricato": "❌ No wallet loaded!",
    "history_xlm.nessuna_transazione_trovata": "❌ No transactions found.",
    "history_xlm.saldo_attuale_balance_7f_xlm": "💰 Current balance: {balance:.7f} XLM",
    "history_xlm.timeout_nella_richiesta_a_horizon": "❌ Timeout in the request to Horizon",
    "history_xlm.wallet_wallet_name": "Wallet:    {wallet_name}",
    "info_xlm.crypto_xlm": "Crypto:    XLM",
    "info_xlm.frase_info_get_seed_phrase": "Phrase: {arg1}",
    "info_xlm.indirizzo_address": "🏠 Address: {address}",
    "info_xlm.n_info_account_stellar": NL + "📊 Stellar Account Info:",
    "info_xlm.n_info_wallet_xlm": NL + "📋 XLM WALLET INFO",
    "info_xlm.nindirizzi_derivati_len_derived": NL + "Derived addresses: {arg1}",
    "info_xlm.parole_info_get_word_count": "Words: {arg1}",
    "info_xlm.passphrase_info_get_passphrase": "🔐 Passphrase: {arg1}",
    "info_xlm.rete_rete": "Network:   {rete}",
    "info_xlm.saldo_balance_7f_xlm": "💰 Balance: {balance:.7f} XLM",
    "info_xlm.saldo_e": "💰 Balance: ❌ {e}",
    "info_xlm.seed_stellar_info_get_seed_stellar": "Stellar seed: {arg1}",
    "info_xlm.sequence_account_info_get_sequence_n_a": "   Sequence: {arg1}",
    "info_xlm.signers_len_account_info_get_signers": "   Signers: {arg1}",
    "info_xlm.tipo_seed_info_get_seed_type": "Seed type: {arg1}",
    "send_xlm.a_destination": "To:        {destination}",
    "send_xlm.da_source_address": "From:      {source_address}",
    "send_xlm.errore_nella_transazione_response": "❌ Transaction error: {response}",
    "send_xlm.errore_richiesta_e": "❌ Request error: {e}",
    "send_xlm.esempio_send_g_10": "Example: send G... 10",
    "send_xlm.hai_balance_7f_xlm": "   You have: {balance:.7f} XLM",
    "send_xlm.hash_response_get_hash_unknown": "Hash:   {arg1}",
    "send_xlm.importo_amount_xlm": "Amount:    {amount} XLM",
    "send_xlm.importo_non_valido": "❌ Invalid amount.",
    "send_xlm.l_importo_deve_essere_maggiore_di_0": "❌ Amount must be greater than 0",
    "send_xlm.ledger_response_get_ledger_0": "Ledger: {arg1}",
    "send_xlm.manager_stellar_non_inizializzato": "❌ Stellar manager not initialized",
    "send_xlm.memo_memo_text": "📝 Memo:    {memo_text}",
    "send_xlm.n_invio_xlm_rete": NL + "📤 SENDING XLM ({rete})",
    "send_xlm.n_transazione_inviata": NL + "✅ TRANSACTION SENT!",
    "send_xlm.nuovo_saldo_new_balance_7f_xlm": "💰 New balance: {new_balance:.7f} XLM",
    "send_xlm.saldo_insufficiente_inclusa_fee_minima": "❌ Insufficient balance (including minimum fee)!",
    "send_xlm.saldo_insufficiente_per_la_transazione_i": "   Insufficient balance for the transaction (including fee)",
    "send_xlm.servono_total_needed_7f_xlm_importo_fee": "   Needed:  {total_needed:.7f} XLM (amount + fee)",
    "send_xlm.specifica_destinatario_e_importo": "❌ Specify recipient and amount.",
}


def main():
    path = ROOT / "translations" / "en.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    xlm = data["commands"]["xlm"]
    applied = missing = 0
    for full, en_text in EN.items():
        section, slug = full.split(".", 1)
        if section in xlm and slug in xlm[section]:
            xlm[section][slug] = en_text
            applied += 1
        else:
            missing += 1
            print(f"⚠️ mancante: {full}")
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"applicate={applied} mancanti={missing}")


if __name__ == "__main__":
    main()
