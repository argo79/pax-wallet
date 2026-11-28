// MainActivity.kt - PAX Wallet (XRP) — crea/importa/invia/storico/faucet
package org.pax.wallet

import android.content.Intent
import android.os.Bundle
import android.text.InputType
import android.util.Log
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class MainActivity : AppCompatActivity() {

    private lateinit var core: WalletCore
    private lateinit var xrp: XRPManager
    private lateinit var tvAddress: TextView
    private lateinit var tvBalance: TextView
    private lateinit var etSeed: EditText
    private lateinit var tvXlm: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        try {
            java.security.Security.addProvider(org.bouncycastle.jce.provider.BouncyCastleProvider())
        } catch (e: Throwable) {
            Log.e("PAX", "BouncyCastle non registrabile", e)
        }

        core = WalletCore()
        xrp = XRPManager()
        xrp.setNetwork(false) // testnet

        tvAddress = findViewById(R.id.address_label)
        tvBalance = findViewById(R.id.balance_label)
        etSeed = findViewById(R.id.et_seed)
        tvXlm = findViewById(R.id.tv_xlm)

        if (intent.getBooleanExtra("selftest", false)) {
            try {
                val a = core.xlmAddressFromSecret("SBJRAKS32CLVTYP24YME5RRY6WDNNXIHOPTILUU36P6UO5L4LHCR4O2B")
                Log.i("PAX", "XLM selftest -> $a")
            } catch (e: Exception) {
                Log.e("PAX", "XLM selftest errore", e)
            }
        }

        if (intent.getBooleanExtra("selftestxlm", false)) {
            Thread {
                try {
                    val h = core.xlmSend(
                        "SBJRAKS32CLVTYP24YME5RRY6WDNNXIHOPTILUU36P6UO5L4LHCR4O2B",
                        "GAV6OHINPRCRLEPKG76DJMGPSGFNPNYLAHQZF6YPBFPFAEGUH2ZA6O3T",
                        "2", "selftest", false
                    )
                    Log.i("PAX", "XLM send selftest hash=$h")
                } catch (e: Exception) {
                    Log.e("PAX", "XLM send selftest errore", e)
                }
            }.start()
        }

        findViewById<Button>(R.id.btn_new_wallet).setOnClickListener { createNewWallet() }
        findViewById<Button>(R.id.btn_balance).setOnClickListener { updateBalance() }
        findViewById<Button>(R.id.btn_import).setOnClickListener { importWallet() }
        findViewById<Button>(R.id.btn_send).setOnClickListener { showSendDialog() }
        findViewById<Button>(R.id.btn_history).setOnClickListener { openHistory() }
        findViewById<Button>(R.id.btn_faucet).setOnClickListener { fundTestnet() }
        findViewById<Button>(R.id.btn_xlm_addr).setOnClickListener { xlmAddress() }
        findViewById<Button>(R.id.btn_xlm_bal).setOnClickListener { xlmBalance() }
        findViewById<Button>(R.id.btn_xlm_send).setOnClickListener { showXlmSendDialog() }
        findViewById<Button>(R.id.btn_book).setOnClickListener { startActivity(Intent(this, AddressBookActivity::class.java)) }
        findViewById<Button>(R.id.btn_scanner).setOnClickListener { startActivity(Intent(this, ScannerActivity::class.java)) }
    }

    private fun currentAddress(): String =
        tvAddress.text.toString().replace("Indirizzo: ", "").trim()

    private fun toast(msg: String) = Toast.makeText(this, msg, Toast.LENGTH_LONG).show()

    private fun createNewWallet() {
        try {
            val seed = core.generateSeed()
            val address = core.deriveAddress(seed)
            tvAddress.text = "Indirizzo: $address"
            etSeed.setText(seed)
            toast("✅ Wallet creato!")
        } catch (e: Exception) {
            Log.e("PAX", "createNewWallet fallito", e)
            toast("❌ Errore: ${e.message}")
        }
    }

    private fun updateBalance() {
        val raw = currentAddress()
        if (!raw.startsWith("r")) { toast("Crea prima un wallet"); return }
        tvBalance.text = "Saldo: caricamento..."
        lifecycleScope.launch {
            val res = try { xrp.getBalance(raw) } catch (e: Exception) { "0" }
            tvBalance.text = "Saldo: $res XRP"
        }
    }

    private fun importWallet() {
        val seed = etSeed.text.toString().trim()
        if (seed.isEmpty()) { toast("Inserisci il seed"); return }
        try {
            val address = core.deriveAddress(seed)
            tvAddress.text = "Indirizzo: $address"
            toast("✅ Wallet importato!")
        } catch (e: Exception) {
            toast("❌ Seed non valido")
        }
    }

    private fun showSendDialog() {
        val seed = etSeed.text.toString().trim()
        val account = currentAddress()
        if (seed.isEmpty() || !account.startsWith("r")) { toast("Crea o importa prima un wallet"); return }

        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 16, 48, 16)
        }
        val etDest = EditText(this).apply { hint = "Destinatario (r...)" }
        val etAmount = EditText(this).apply {
            hint = "Importo XRP"
            inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL
        }
        val etMemo = EditText(this).apply { hint = "Memo (opzionale)" }
        layout.addView(etDest); layout.addView(etAmount); layout.addView(etMemo)

        AlertDialog.Builder(this)
            .setTitle("Invia XRP")
            .setView(layout)
            .setPositiveButton("Invia") { _, _ ->
                doSend(
                    seed, account,
                    etDest.text.toString().trim(),
                    etAmount.text.toString().trim().toDoubleOrNull(),
                    etMemo.text.toString().trim()
                )
            }
            .setNegativeButton("Annulla", null)
            .show()
    }

    private fun doSend(seed: String, account: String, dest: String, amount: Double?, memo: String) {
        if (dest.isEmpty() || amount == null || amount <= 0) { toast("Dati non validi"); return }
        tvBalance.text = "Invio in corso..."
        lifecycleScope.launch {
            try {
                xrp.setNetwork(false)
                val seq = xrp.getAccountSequence(account)
                val last = xrp.getLastLedgerSequence()
                val res = xrp.sendPayment(seed, account, dest, amount, memo.ifEmpty { null }, 12, seq, last)
                AlertDialog.Builder(this@MainActivity)
                    .setTitle("Esito invio")
                    .setMessage(res)
                    .setPositiveButton("OK", null)
                    .show()
                updateBalance()
            } catch (e: Exception) {
                toast("Errore invio: ${e.message}")
            }
        }
    }

    private fun openHistory() {
        val account = currentAddress()
        if (!account.startsWith("r")) { toast("Crea prima un wallet"); return }
        val i = Intent(this, HistoryActivity::class.java)
        i.putExtra("address", account)
        i.putExtra("isMainnet", false)
        startActivity(i)
    }

    private fun fundTestnet() {
        val account = currentAddress()
        if (!account.startsWith("r")) { toast("Crea prima un wallet"); return }
        tvBalance.text = "Faucet in corso..."
        lifecycleScope.launch {
            try {
                val tx = xrp.fundTestnet(account)
                toast("Faucet: $tx")
                updateBalance()
            } catch (e: Exception) {
                toast("Errore faucet: ${e.message}")
            }
        }
    }

    private fun xlmAddress() {
        val secret = etSeed.text.toString().trim()
        if (secret.isEmpty()) { toast("Inserisci un secret XLM (S...)"); return }
        try {
            val addr = core.xlmAddressFromSecret(secret)
            tvXlm.text = "XLM: $addr"
        } catch (e: Exception) {
            Log.e("PAX", "xlmAddress", e)
            toast("❌ ${e.message}")
        }
    }

    private fun xlmBalance() {
        val addr = tvXlm.text.toString().replace("XLM: ", "").substringBefore(" |").trim()
        if (!addr.startsWith("G")) { toast("Prima ricava l'indirizzo XLM"); return }
        tvXlm.text = "XLM: $addr | caricamento..."
        lifecycleScope.launch {
            val bal = try { core.xlmBalance(addr, false) } catch (e: Exception) { "0" }
            tvXlm.text = "XLM: $addr | saldo $bal XLM"
        }
    }

    private fun showXlmSendDialog() {
        val secret = etSeed.text.toString().trim()
        if (secret.isEmpty()) { toast("Inserisci il secret XLM (S...)"); return }
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 16, 48, 16)
        }
        val etDest = EditText(this).apply { hint = "Destinatario (G...)" }
        val etAmount = EditText(this).apply {
            hint = "Importo XLM"
            inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL
        }
        val etMemo = EditText(this).apply { hint = "Memo (opzionale)" }
        layout.addView(etDest); layout.addView(etAmount); layout.addView(etMemo)
        AlertDialog.Builder(this)
            .setTitle("Invia XLM")
            .setView(layout)
            .setPositiveButton("Invia") { _, _ ->
                doXlmSend(secret, etDest.text.toString().trim(), etAmount.text.toString().trim(), etMemo.text.toString().trim())
            }
            .setNegativeButton("Annulla", null)
            .show()
    }

    private fun doXlmSend(secret: String, dest: String, amount: String, memo: String) {
        tvXlm.text = "XLM: invio in corso..."
        lifecycleScope.launch {
            try {
                val h = withContext(Dispatchers.IO) {
                    core.xlmSend(secret, dest, amount, memo.ifEmpty { null }, false)
                }
                AlertDialog.Builder(this@MainActivity)
                    .setTitle("Esito invio XLM")
                    .setMessage("Hash: $h")
                    .setPositiveButton("OK", null)
                    .show()
            } catch (e: Exception) {
                Log.e("PAX", "xlmSend", e)
                toast("Errore invio XLM: ${e.message}")
            }
        }
    }
}
