package com.moodanchor.app

import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL
import java.net.URLEncoder

data class ChatSessionSummary(
    val id: String,
    val title: String,
    val updatedAt: String,
    val messageCount: Int,
)

data class StoredChatMessage(val role: String, val content: String, val roleId: String? = null)

data class ChatSessionDetail(val id: String, val title: String, val messages: List<StoredChatMessage>, val roleId: String? = null)

/** Emulator -> Windows local Python server. Never run these network calls on the UI thread. */
object ChatHistoryApi {
    private val BASE_URL get() = RemoteConnection.baseUrl()

    private fun request(method: String, path: String): JSONObject {
        BackendEnvironment.requireDataApi()
        for (attempt in 0..2) {
            try { return requestOnce(method, path, attempt == 2 && method == "GET") }
            catch (error: java.io.IOException) {
                android.util.Log.w("MoodHistory", "history transport attempt=${attempt + 1} type=${error.javaClass.simpleName}", error)
                if (method != "GET" || attempt == 2) throw error
                Thread.sleep(250L * (attempt + 1))
            }
        }
        error("unreachable")
    }
    private fun requestOnce(method: String, path: String, localFallback: Boolean): JSONObject {
        // Only the emulator development endpoint can use SDK adb reverse as a last GET retry.
        // HTTPS servers and all mutations retain their exact configured endpoint.
        val base = if (localFallback && BASE_URL == "http://10.0.2.2:6006") "http://127.0.0.1:6006" else BASE_URL
        val connection = (URL(base + path).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            RemoteConnection.authorize(this)
            requestMethod = method
            connectTimeout = 10_000
            readTimeout = 20_000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Connection", "close")
        }
        return try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val bytes = java.io.ByteArrayOutputStream()
            try {
                stream?.use { input ->
                    val buffer = ByteArray(8192)
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        bytes.write(buffer, 0, count)
                    }
                }
            } catch (error: java.io.IOException) {
                android.util.Log.w("MoodHistory", "response incomplete expected=${connection.contentLengthLong} received=${bytes.size()} encoding=${connection.contentEncoding}")
                android.util.Log.w("MoodHistory", "partial_json_valid=" + runCatching { JSONObject(bytes.toString("UTF-8")); true }.getOrDefault(false))
                throw error
            }
            val response = bytes.toString("UTF-8")
            if (response.isBlank()) throw java.io.EOFException("empty history response")
            if (code in listOf(502, 503, 504)) throw java.io.IOException("history service unavailable")
            val json = JSONObject(response)
            if (code !in 200..299) {
                throw IllegalStateException(json.optString("detail", "历史记录请求失败（HTTP $code）"))
            }
            json
        } finally {
            connection.disconnect()
        }
    }

    private fun clientParam(clientId: String) = URLEncoder.encode(clientId, "UTF-8")

    fun sessions(clientId: String): List<ChatSessionSummary> {
        val array = request("GET", "/sessions?client_id=${clientParam(clientId)}")
            .getJSONArray("sessions")
        return (0 until array.length()).map { index ->
            val item = array.getJSONObject(index)
            ChatSessionSummary(
                item.getString("id"), item.optString("title", "新的聊天"),
                item.optString("updated_at"), item.optInt("message_count"),
            )
        }
    }

    fun detail(clientId: String, sessionId: String): ChatSessionDetail {
        val json = request("GET", "/sessions/$sessionId?client_id=${clientParam(clientId)}")
        val rows = json.getJSONArray("messages")
        return ChatSessionDetail(
            json.getString("id"), json.optString("title", "聊天记录"),
            (0 until rows.length()).map { index ->
                val item = rows.getJSONObject(index)
                StoredChatMessage(item.getString("role"), item.getString("content"), item.optString("role_id").takeIf { it.isNotBlank() && it != "null" })
            }, json.optString("role_id").takeIf { it.isNotBlank() && it != "null" },
        )
    }

    fun delete(clientId: String, sessionId: String) {
        request("DELETE", "/sessions/$sessionId?client_id=${clientParam(clientId)}")
    }
}
