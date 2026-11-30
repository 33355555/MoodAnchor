package com.moodanchor.app

import android.content.Context
import android.app.AlertDialog
import android.widget.EditText
import android.widget.LinearLayout
import java.net.HttpURLConnection

object RemoteConnection {
    private var context: Context? = null
    fun init(value: Context) { context = value.applicationContext }
    private fun prefs() = requireNotNull(context).getSharedPreferences("remote_connection", Context.MODE_PRIVATE)
    fun baseUrl(): String = prefs().getString("url", null) ?: BuildConfig.BACKEND_URL
    fun authorize(connection: HttpURLConnection) {
        if (baseUrl().startsWith("https://")) {
            connection.setRequestProperty("Authorization", "Bearer " + prefs().getString("token", ""))
        }
        connection.instanceFollowRedirects = false
    }
    fun configure(activity: android.app.Activity) {
        val layout = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL; setPadding(32, 16, 32, 16) }
        val url = EditText(activity).apply { hint = "HTTPS 服务地址（留空恢复本地）"; setText(prefs().getString("url", "")) }
        val token = EditText(activity).apply { hint = "个人测试凭据"; inputType = 129 }
        layout.addView(url); layout.addView(token)
        AlertDialog.Builder(activity).setTitle("远程测试连接").setView(layout)
            .setNegativeButton("取消", null).setPositiveButton("保存") { _, _ ->
                val value = url.text.toString().trim().trimEnd('/')
                if (value.isEmpty() || (value.startsWith("https://") && runCatching { val uri = java.net.URI(value); uri.host != null && uri.userInfo == null && uri.rawQuery == null && uri.rawFragment == null }.getOrDefault(false))) {
                    prefs().edit().putString("url", value.ifEmpty { null }).putString("token", token.text.toString().trim()).apply()
                } else android.widget.Toast.makeText(activity, "请输入有效 HTTPS 地址", 1).show()
            }.show()
    }
}
