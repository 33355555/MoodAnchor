package com.moodanchor.app

import org.json.JSONObject
import org.json.JSONArray
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL
import java.net.URLEncoder

data class MemoryCandidate(
    val id: Long,
    val content: String,
    val category: String,
    val createdAt: String,
)

data class SavedMemory(
    val id: Long,
    val content: String,
    val category: String,
    val updatedAt: String,
)

/** Android Emulator -> localhost on Windows. Only for local development. */
object MemoryApi {
    private val BASE_URL get() = RemoteConnection.baseUrl()

    private fun userParam(clientId: String): String =
        URLEncoder.encode(clientId, "UTF-8")

    private fun request(method: String, path: String, payload: JSONObject? = null): JSONObject {
        BackendEnvironment.requireDataApi()
        val connection = (URL(BASE_URL + path).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            RemoteConnection.authorize(this)
            requestMethod = method
            connectTimeout = 10_000
            readTimeout = 20_000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Connection", "close")
            if (payload != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
            }
        }
        return try {
            if (payload != null) {
                connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            }
            val code = connection.responseCode
            val response = (if (code in 200..299) connection.inputStream else connection.errorStream)
                ?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            val json = if (response.isBlank()) JSONObject() else JSONObject(response)
            if (code !in 200..299) {
                throw IllegalStateException(json.optString("detail", "请求失败（HTTP $code）"))
            }
            json
        } finally {
            connection.disconnect()
        }
    }

    fun enabled(clientId: String): Boolean = request(
        "GET", "/memory/settings?client_id=${userParam(clientId)}"
    ).getBoolean("enabled")

    fun setEnabled(clientId: String, enabled: Boolean): Boolean = request(
        "POST", "/memory/settings", JSONObject().put("client_id", clientId).put("enabled", enabled)
    ).getBoolean("enabled")

    fun list(clientId: String): List<SavedMemory> {
        val array: JSONArray = request("GET", "/memories?client_id=${userParam(clientId)}")
            .getJSONArray("memories")
        return (0 until array.length()).map { i ->
            val value = array.getJSONObject(i)
            SavedMemory(
                id = value.getLong("id"),
                content = value.getString("content"),
                category = value.getString("category"),
                updatedAt = value.optString("updated_at"),
            )
        }
    }

    fun add(clientId: String, content: String, category: String) {
        request("POST", "/memories", JSONObject()
            .put("client_id", clientId).put("content", content).put("category", category))
    }

    fun update(clientId: String, id: Long, content: String, category: String) {
        request("PUT", "/memories/$id", JSONObject()
            .put("client_id", clientId).put("content", content).put("category", category))
    }

    fun delete(clientId: String, id: Long) {
        request("DELETE", "/memories/$id?client_id=${userParam(clientId)}")
    }

    fun clear(clientId: String) {
        request("DELETE", "/memories?client_id=${userParam(clientId)}")
    }

    fun autoSuggestEnabled(clientId: String): Boolean = request(
        "GET", "/memory/auto-suggest?client_id=${userParam(clientId)}"
    ).getBoolean("enabled")

    fun setAutoSuggest(clientId: String, enabled: Boolean): Boolean = request(
        "POST", "/memory/auto-suggest",
        JSONObject().put("client_id", clientId).put("enabled", enabled)
    ).getBoolean("enabled")

    fun candidates(clientId: String): List<MemoryCandidate> {
        val array = request("GET", "/memory/candidates?client_id=${userParam(clientId)}")
            .getJSONArray("candidates")
        return (0 until array.length()).map { index ->
            val item = array.getJSONObject(index)
            MemoryCandidate(
                item.getLong("id"), item.getString("content"),
                item.getString("category"), item.optString("created_at"),
            )
        }
    }

    fun reviewCandidate(clientId: String, id: Long, accept: Boolean,
                        content: String? = null, category: String? = null) {
        val payload = JSONObject().put("client_id", clientId).put("accept", accept)
        if (content != null) payload.put("content", content)
        if (category != null) payload.put("category", category)
        request("POST", "/memory/candidates/$id", payload)
    }

}
