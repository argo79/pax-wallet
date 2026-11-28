// WalletCore.kt - Kotlin puro: XRP (xrpl4j) + XLM (BouncyCastle/StrKey/Horizon). Nessuna lib Python.
package org.pax.wallet

import com.google.gson.Gson
import com.google.gson.JsonObject
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.bouncycastle.crypto.params.Ed25519PrivateKeyParameters
import org.xrpl.xrpl4j.codec.addresses.Base58
import org.xrpl.xrpl4j.codec.addresses.Version
import org.xrpl.xrpl4j.crypto.keys.Base58EncodedSecret
import org.xrpl.xrpl4j.crypto.keys.Seed
import org.stellar.sdk.AssetTypeNative
import org.stellar.sdk.KeyPair
import org.stellar.sdk.Memo
import org.stellar.sdk.Network
import org.stellar.sdk.Server
import org.stellar.sdk.TransactionBuilder
import org.stellar.sdk.operations.PaymentOperation
import java.math.BigDecimal
import java.io.ByteArrayOutputStream
import java.util.concurrent.TimeUnit

class WalletCore {
    private val client = OkHttpClient.Builder()
        .connectTimeout(30, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()
    private val gson = Gson()

    // ================= XRP =================
    fun generateSeed(): String {
        val seed = Seed.secp256k1Seed()
        val entropy = seed.decodedSeed().bytes().toByteArray()
        val prefix = Version.FAMILY_SEED.getValuesAsBytes()
        return Base58.encodeChecked(prefix + entropy)
    }

    fun deriveAddress(seedStr: String): String {
        val seed = Seed.fromBase58EncodedSecret(Base58EncodedSecret.of(seedStr.trim()))
        return seed.deriveKeyPair().publicKey().deriveAddress().value()
    }

    fun getBalance(address: String, network: String): String {
        val base = if (network.equals("mainnet", true))
            "https://s1.ripple.com:51234/" else "https://s.altnet.rippletest.net:51234/"
        val payload = """{"method":"account_info","params":[{"account":"$address","strict":true,"ledger_index":"current"}]}"""
        val body = payload.toRequestBody("application/json".toMediaType())
        val req = Request.Builder().url(base).post(body).build()
        client.newCall(req).execute().use { resp ->
            val txt = resp.body?.string() ?: return "0"
            val json = gson.fromJson(txt, JsonObject::class.java)
            val result = json.getAsJsonObject("result") ?: return "0"
            val acc = result.getAsJsonObject("account_data") ?: return "0"
            val drops = acc.get("Balance")?.asString ?: "0"
            return (drops.toDouble() / 1_000_000.0).toString()
        }
    }

    // ================= XLM (Stellar) =================
    private val B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"

    private fun crc16(data: ByteArray): Int {
        var crc = 0
        for (b in data) {
            crc = crc xor ((b.toInt() and 0xFF) shl 8)
            for (i in 0 until 8) {
                crc = if ((crc and 0x8000) != 0) ((crc shl 1) xor 0x1021) else (crc shl 1)
                crc = crc and 0xFFFF
            }
        }
        return crc and 0xFFFF
    }

    private fun b32encode(data: ByteArray): String {
        val sb = StringBuilder()
        var buffer = 0
        var bits = 0
        for (b in data) {
            buffer = (buffer shl 8) or (b.toInt() and 0xFF)
            bits += 8
            while (bits >= 5) {
                sb.append(B32[(buffer shr (bits - 5)) and 0x1F])
                bits -= 5
            }
        }
        if (bits > 0) sb.append(B32[(buffer shl (5 - bits)) and 0x1F])
        return sb.toString()
    }

    private fun b32decode(s: String): ByteArray {
        val out = ByteArrayOutputStream()
        var buffer = 0
        var bits = 0
        for (c in s.uppercase()) {
            val idx = B32.indexOf(c)
            if (idx < 0) continue
            buffer = (buffer shl 5) or idx
            bits += 5
            if (bits >= 8) {
                out.write((buffer shr (bits - 8)) and 0xFF)
                bits -= 8
            }
        }
        return out.toByteArray()
    }

    /** Deriva l'indirizzo Stellar (G...) da un secret 'S...'. */
    fun xlmAddressFromSecret(secret: String): String {
        val decoded = b32decode(secret.trim())
        require(decoded.size == 35) { "Secret StrKey non valido" }
        val version = decoded[0].toInt() and 0xFF
        require(version == 0x90) { "Non è un secret Stellar (S...)" }
        val payload = decoded.copyOfRange(1, 33)
        val crcGiven = (decoded[33].toInt() and 0xFF) or ((decoded[34].toInt() and 0xFF) shl 8)
        require(crc16(decoded.copyOfRange(0, 33)) == crcGiven) { "Checksum StrKey non valido" }

        val pub = Ed25519PrivateKeyParameters(payload, 0).generatePublicKey().encoded
        val accPayload = ByteArray(33)
        accPayload[0] = 0x30.toByte()
        System.arraycopy(pub, 0, accPayload, 1, 32)
        val crc = crc16(accPayload)
        val full = ByteArray(35)
        System.arraycopy(accPayload, 0, full, 0, 33)
        full[33] = (crc and 0xFF).toByte()
        full[34] = ((crc shr 8) and 0xFF).toByte()
        return b32encode(full)
    }

    fun xlmBalance(address: String, mainnet: Boolean): String {
        val base = if (mainnet) "https://horizon.stellar.org" else "https://horizon-testnet.stellar.org"
        val req = Request.Builder().url("$base/accounts/$address").get().build()
        return try {
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) return "0"
                val json = gson.fromJson(resp.body?.string() ?: return "0", JsonObject::class.java)
                val balances = json.getAsJsonArray("balances") ?: return "0"
                for (b in balances) {
                    val o = b.asJsonObject
                    if (o.get("asset_type")?.asString == "native") return o.get("balance")?.asString ?: "0"
                }
                "0"
            }
        } catch (e: Exception) { "0" }
    }

    /** Invia XLM (pagamento nativo). Ritorna l'hash della transazione. */
    fun xlmSend(secret: String, destination: String, amount: String, memo: String?, mainnet: Boolean): String {
        val kp = KeyPair.fromSecretSeed(secret.trim())
        val url = if (mainnet) "https://horizon.stellar.org" else "https://horizon-testnet.stellar.org"
        val server = Server(url)
        val account = server.loadAccount(kp.accountId)
        val op = PaymentOperation.builder()
            .destination(destination.trim())
            .asset(AssetTypeNative())
            .amount(BigDecimal(amount.trim()))
            .build()
        val builder = TransactionBuilder(account, if (mainnet) Network.PUBLIC else Network.TESTNET)
            .addOperation(op)
            .setBaseFee(100)
            .setTimeout(30)
        if (!memo.isNullOrEmpty()) builder.addMemo(Memo.text(memo))
        val tx = builder.build()
        tx.sign(kp)
        val resp = server.submitTransaction(tx)
        return resp.hash
    }
}
