package com.moodanchor.app

import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL

data class ChatReply(
    val text: String,
    val conversationId: String? = null,
    val botId: String? = null,
    val sessionId: String? = null,
)

/**
 * Development-only bridge: Android emulator -> local Python (10.0.2.2:6006).
 * Coze credentials remain in the Python process, never in the Android APK.
 * Coze conversation identifiers are managed per persistent chat session by Python.
 */
class CozeGateway(
    private val clientId: String,
    private val sessionId: String,
) {
    fun reply(event: MoodEvent?, userMessage: String, roleId: String): ChatReply {
        if (BackendEnvironment.isCloud) return cloudReply(userMessage, roleId)
        // Old servers automatically persist chats; fail closed before sending any user text.
        val healthConnection = URL("$BASE_URL/health").openConnection(Proxy.NO_PROXY) as HttpURLConnection
        try {
            healthConnection.connectTimeout = 5000; healthConnection.readTimeout = 5000
            healthConnection.instanceFollowRedirects = false
            val health = healthConnection.inputStream.bufferedReader().use { JSONObject(it.readText()) }
            check(health.optBoolean("ephemeral_chat", false)) { "本地服务尚未支持临时聊天，请更新并重启后端，避免自动保存聊天。" }
        } finally { healthConnection.disconnect() }
        val body = JSONObject().put("ephemeral", true)
            .put("request_id", java.util.UUID.randomUUID().toString())
            .put("role_id", roleId)
            .put("message", userMessage)
            .put("provider", "coze")
            .put("client_id", clientId)
            .put("session_id", sessionId)
        val connection = (URL("$BASE_URL/chat").openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            RemoteConnection.authorize(this)
            requestMethod = "POST"
            connectTimeout = 10_000
            readTimeout = 90_000
            doOutput = true
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
            setRequestProperty("Connection", "close")
        }
        return try {
            connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val response = (if (status in 200..299) connection.inputStream else connection.errorStream)
                ?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            if (status !in 200..299) {
                val error = runCatching { JSONObject(response).optString("detail") }.getOrDefault("")
                throw IllegalStateException(error.ifBlank { "后端请求失败（$status）" })
            }
            val data = JSONObject(response)
            ChatReply(
                text = data.getString("reply").trim(),
                conversationId = data.optString("conversation_id").takeIf { it.isNotBlank() },
                botId = data.optString("bot_id").takeIf { it.isNotBlank() },
                sessionId = data.optString("session_id").takeIf { it.isNotBlank() },
            )
        } finally {
            connection.disconnect()
        }
    }

    // Volatile per App session and role; never saved into chat history or notes.
    private val cloudConversations = mutableMapOf<String, String>()
    private fun cloudReply(message: String, roleId: String): ChatReply {
        require(message.isNotBlank() && message.length <= 4000) { "消息需为1至4000字。" }
        val endpoint = BackendEnvironment.cloudChatUrl(roleId)
        val accessCode = CloudAccess.token(roleId)
        val conversation = cloudConversations[roleId]
        // Cloud function falls back to its user_id map; isolate even when no ID is returned.
        val identity = java.security.MessageDigest.getInstance("SHA-256")
            .digest((clientId + ":" + sessionId + ":" + roleId).toByteArray()).joinToString("") { "%02x".format(it) }
        val body = JSONObject().put("message",message).put("provider","coze")
            .put("client_id",identity).put("role_id",roleId).put("new_conversation",conversation == null)
        if (conversation != null) body.put("conversation_id",conversation)
        val connection = (URL(endpoint).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            requestMethod="POST"; connectTimeout=10000; readTimeout=90000; doOutput=true
            instanceFollowRedirects=false
            setRequestProperty("Content-Type","application/json; charset=utf-8")
            setRequestProperty("Accept","application/json")
            setRequestProperty("Connection","close")
            if (!accessCode.isNullOrBlank()) setRequestProperty("Authorization","Bearer " + accessCode)
        }
        return try {
            connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            val status=connection.responseCode
            val raw=(if(status in 200..299) connection.inputStream else connection.errorStream)?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            android.util.Log.i("MoodCloud","role_id=$roleId http_status=$status")
            if(status !in 200..299) throw IllegalStateException(when(status) {
                401 -> "该云函数仍要求有效访问码，请联系项目负责人确认其鉴权配置。"
                429 -> "请求过于频繁，请稍后再试。"
                502 -> "云函数已收到请求，但模型服务调用失败，请联系项目负责人检查函数日志。"
                503 -> "云端访问配置尚未就绪，请联系项目负责人。"
                else -> "云端请求失败（HTTP $status），请勿连续重复发送。"
            })
            val data=JSONObject(raw)
            check(data.optString("provider") == "coze") { "云端返回的模型提供方不符合配置。" }
            check(data.optString("bot_id") == BackendEnvironment.expectedBotId(roleId)) { "云端返回的角色身份不符合配置。" }
            val text=data.getString("reply").trim()
            val id=data.optString("conversation_id")
            check(text.isNotEmpty() && id.isNotBlank()) { "云端返回的回复或会话标识不完整。" }
            cloudConversations[roleId]=id
            ChatReply(text,id,data.getString("bot_id"),sessionId)
        } finally { connection.disconnect() }
    }

    private companion object { val BASE_URL get() = RemoteConnection.baseUrl() }
}
