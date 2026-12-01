package com.moodanchor.app

import android.graphics.Color
import android.content.Intent
import android.os.Bundle
import android.view.Gravity
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.moodanchor.app.MoodUi.dp
import java.util.UUID

/** Current conversation is transient; user-owned notes are a separate encrypted store. */
class ChatActivity : AppCompatActivity() {
    companion object { const val EXTRA_SESSION_ID = "session_id" }

    private lateinit var gateway: CozeGateway
    private lateinit var messages: LinearLayout
    private lateinit var scroll: ScrollView
    private lateinit var clientId: String
    private lateinit var activeSessionId: String
    private lateinit var send: TextView
    private var busy = false
    private val avatars = mutableListOf<android.widget.ImageView>()
    private fun refreshAvatars() { /* Message identities are immutable, not global selection. */ }

    private lateinit var companion: CompanionView
    override fun onResume() { super.onResume(); if (::companion.isInitialized) companion.refresh(); refreshAvatars() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences("chat_preferences", MODE_PRIVATE)
        clientId = prefs.getString("client_id", null) ?: UUID.randomUUID().toString().also {
            prefs.edit().putString("client_id", it).apply()
        }
        // Old Coze conversation_id preferences remain untouched; the new history model
        // deliberately uses session UUIDs so fresh chats never inherit an unknown old one.
        activeSessionId = UUID.randomUUID().toString()
        gateway = CozeGateway(clientId, activeSessionId)
        window.statusBarColor = Color.parseColor(MoodUi.BACKGROUND)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(30), dp(18), dp(18))
            setBackgroundColor(Color.parseColor(MoodUi.BACKGROUND))
        }
        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val bottomInset = maxOf(
                insets.getInsets(WindowInsetsCompat.Type.ime()).bottom,
                insets.getInsets(WindowInsetsCompat.Type.systemBars()).bottom,
            )
            view.setPadding(dp(18), dp(30), dp(18), maxOf(dp(18), bottomInset + dp(8)))
            insets
        }
        val header = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        val back = TextView(this).apply {
            text = "‹"; textSize = 38f; gravity = Gravity.CENTER
            setTextColor(Color.parseColor(MoodUi.INK))
            contentDescription = "返回"
            setOnClickListener { if (!busy) finish() }
        }
        val headings = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(MoodUi.body(this@ChatActivity, "安心空间", 13f))
            addView(MoodUi.title(this@ChatActivity, "陪伴对话", 27f))
        }
        header.addView(back, LinearLayout.LayoutParams(dp(34), dp(54)))
        header.addView(headings, LinearLayout.LayoutParams(0, -2, 1f))
        val memoryButton = MoodUi.body(this, "我的笔记", 14f).apply {
            setTextColor(Color.parseColor(MoodUi.PRIMARY))
            setPadding(dp(6), dp(10), dp(4), dp(10))
            setOnClickListener {
                if (!busy) startActivity(Intent(this@ChatActivity, NotesActivity::class.java))
            }
        }
        header.addView(memoryButton)
        root.addView(header)
        companion = CompanionView(this)
        companion.onChanged = { refreshAvatars() }
        root.addView(companion)
        val toolbar = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.END or Gravity.CENTER_VERTICAL }
        toolbar.addView(MoodUi.body(this, "新对话", 14f).apply {
            setTextColor(Color.parseColor(MoodUi.PRIMARY))
            setPadding(dp(7), dp(7), dp(2), dp(7))
            setOnClickListener { if (!busy) startNewChat() }
        })
        if (BackendEnvironment.isCloud) toolbar.addView(MoodUi.body(this,"云端访问",14f).apply {
            setPadding(dp(8),dp(7),dp(8),dp(7)); setOnClickListener { if(!busy) CloudAccess.configure(this@ChatActivity) }
        })
        root.addView(toolbar)
        root.addView(MoodUi.space(this, 8))
        messages = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(4), 0, dp(12)) }
        scroll = ScrollView(this).apply { isFillViewport = true; addView(messages) }
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))

        val composer = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(8), dp(10), dp(10))
            background = MoodUi.rounded(MoodUi.SURFACE, 24, this@ChatActivity, "#E2E7E4")
            elevation = dp(2).toFloat()
        }
        val input = EditText(this).apply {
            hint = "随心输入"; textSize = 16f; minLines = 2; maxLines = 4; gravity = Gravity.TOP
            setTextColor(Color.parseColor(MoodUi.INK)); setHintTextColor(Color.parseColor("#A6AEAA"))
            setPadding(dp(4), dp(7), dp(4), dp(4)); background = null
        }
        val actionRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(2), dp(3), 0, 0)
        }
        val providerLabel = MoodUi.body(this, "陪伴对话", 13f).apply {
            setPadding(dp(10), dp(9), dp(10), dp(9))
            background = MoodUi.rounded("#F5F7F4", 16, this@ChatActivity)
        }
        send = TextView(this).apply {
            text = "↑"; textSize = 25f; gravity = Gravity.CENTER
            setTextColor(Color.WHITE)
            background = MoodUi.rounded(MoodUi.PRIMARY, 22, this@ChatActivity)
            contentDescription = "发送"
            isClickable = true
        }
        actionRow.addView(MoodUi.body(this, "", 1f), LinearLayout.LayoutParams(0, 1, 1f))
        actionRow.addView(providerLabel)
        actionRow.addView(MoodUi.space(this, 8), LinearLayout.LayoutParams(dp(8), 1))
        actionRow.addView(send, LinearLayout.LayoutParams(dp(44), dp(44)))
        composer.addView(input, LinearLayout.LayoutParams(-1, -2))
        composer.addView(actionRow, LinearLayout.LayoutParams(-1, -2))
        root.addView(composer)
        setContentView(root)
        ViewCompat.requestApplyInsets(root)

        showWelcome()
        send.setOnClickListener {
            if (busy) return@setOnClickListener
            val message = input.text.toString().trim()
            if (message.isEmpty()) return@setOnClickListener
            addBubble(message, true)
            input.setText("")
            setBusy(true)
            val selectedRoleId = CompanionCatalog.selected(this).id
            val pending = addBubble("正在认真听你说…", false, selectedRoleId)
            Thread {
                val result = runCatching { gateway.reply(EventStore(this).latest(), message, selectedRoleId) }
                runOnUiThread {
                    if (isFinishing || isDestroyed) return@runOnUiThread
                    result.onSuccess {
                        pending.text = it.text
                    }.onFailure {
                        companion.setState(CompanionState.CARING)
                        pending.text = "发送失败：${it.message ?: "网络异常，请检查连接"}"
                    }
                    setBusy(false)
                    scroll.post { scroll.fullScroll(ScrollView.FOCUS_DOWN) }
                }
            }.start()
        }
    }

    private fun setBusy(value: Boolean) {
        busy = value
        companion.conversation(value)
        send.isEnabled = !value
        send.alpha = if (value) 0.45f else 1f
    }

    private fun startNewChat() {
        activeSessionId = UUID.randomUUID().toString()
        gateway = CozeGateway(clientId, activeSessionId)
        messages.removeAllViews(); avatars.clear()
        showWelcome()
        Toast.makeText(this, "已开始新对话，当前临时内容已清空", Toast.LENGTH_SHORT).show()
    }

    private fun showWelcome() {
        addBubble("我在这里。你不需要立刻变好，可以慢慢说。", false)
    }

    private fun addBubble(text: String, fromUser: Boolean, roleId: String? = CompanionCatalog.selected(this).id): TextView {
        val line = LinearLayout(this).apply {
            gravity = if (fromUser) Gravity.END else Gravity.START or Gravity.TOP
            setPadding(0, dp(5), 0, dp(5))
        }
        val bubble = TextView(this).apply {
            this.text = text; textSize = 16f; setLineSpacing(0f, 1.15f)
            maxWidth = if (fromUser) (resources.displayMetrics.widthPixels * .76f).toInt() else resources.displayMetrics.widthPixels - dp(114)
            setTextIsSelectable(true)
            setTextColor(Color.parseColor(if (fromUser) "#FFFFFF" else MoodUi.INK))
            setPadding(dp(16), dp(12), dp(16), dp(12))
            background = MoodUi.rounded(if (fromUser) MoodUi.PRIMARY else MoodUi.SURFACE, 19, this@ChatActivity)
        }
        if (!fromUser) {
            val avatar = android.widget.ImageView(this).apply {
                val role = CompanionCatalog.roles.firstOrNull { it.id == roleId }
                if (role != null) setImageDrawable(CompanionArtwork.drawable(this@ChatActivity, role, CompanionState.DAILY, CompanionImageUse.AVATAR))
                else setImageResource(android.R.drawable.ic_menu_help)
                contentDescription = "AI 助手头像"
            }
            avatars.add(avatar)
            line.addView(avatar, LinearLayout.LayoutParams(dp(38), dp(38)).apply { marginEnd = dp(10); topMargin = dp(2) })
        }
        line.addView(bubble, LinearLayout.LayoutParams(-2, -2))
        messages.addView(line)
        scroll.post { scroll.fullScroll(ScrollView.FOCUS_DOWN) }
        return bubble
    }
}
