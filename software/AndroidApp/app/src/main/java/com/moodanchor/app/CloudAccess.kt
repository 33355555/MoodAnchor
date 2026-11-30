package com.moodanchor.app

import android.app.Activity
import android.app.AlertDialog
import android.widget.EditText
import android.widget.LinearLayout
import android.view.WindowManager

/** Temporary test access codes: process memory only, never preferences or logs. */
object CloudAccess {
    private val tokens = mutableMapOf<String, Pair<String, Long>>()
    @Synchronized fun token(roleId: String): String? {
        val value = tokens[roleId]
        if (value == null || android.os.SystemClock.elapsedRealtime() >= value.second) {
            tokens.remove(roleId)
            return null
        }
        return value.first
    }
    @Synchronized private fun save(role: String, text: String) {
        tokens.remove(role)
        if (text.isNotBlank()) tokens[role] = text to (android.os.SystemClock.elapsedRealtime() + 2 * 60 * 60 * 1000L)
    }
    fun configure(activity: Activity) {
        val box = LinearLayout(activity).apply { orientation=LinearLayout.VERTICAL; setPadding(32,16,32,16) }
        box.addView(MoodUi.body(activity,"访问码可留空。云函数关闭校验后无需填写；如需填写，仅在进程内临时保留，不是 Coze Token。",13f))
        val cat = EditText(activity).apply { hint="小猫测试访问码"; inputType=129; isSaveEnabled=false; imeOptions=android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING }
        val ex = EditText(activity).apply { hint="能天使测试访问码"; inputType=129; isSaveEnabled=false; imeOptions=android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING }
        box.addView(cat);box.addView(ex)
        val dialog=AlertDialog.Builder(activity).setTitle("云端访问（可选）").setView(box)
            .setNegativeButton("取消",null).setNeutralButton("清除访问码") { _,_ -> synchronized(this) { tokens.clear() } }
            .setPositiveButton("保存到临时内存") { _,_ -> save("cat",cat.text.toString().trim());save("ark_exusiai",ex.text.toString().trim());cat.text.clear();ex.text.clear() }.create()
        dialog.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        dialog.show()
        dialog.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
    }
}
