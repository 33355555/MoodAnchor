package com.moodanchor.app

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import com.moodanchor.app.MoodUi.dp
import java.util.UUID

/** Session list, separate from approved long-term memories. */
class ChatHistoryActivity : AppCompatActivity() {
    private lateinit var clientId: String
    private lateinit var listContainer: LinearLayout
    private lateinit var stateText: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences("chat_preferences", MODE_PRIVATE)
        clientId = prefs.getString("client_id", null) ?: UUID.randomUUID().toString().also {
            prefs.edit().putString("client_id", it).apply()
        }
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(26), dp(18), dp(16))
            setBackgroundColor(Color.parseColor(MoodUi.BACKGROUND))
        }
        root.addView(MoodUi.title(this, "历史聊天", 25f))
        root.addView(MoodUi.space(this, 8))
        root.addView(MoodUi.button(this, "开启新对话").apply {
            setOnClickListener {
                startActivity(Intent(this@ChatHistoryActivity, ChatActivity::class.java))
                finish()
            }
        })
        root.addView(MoodUi.space(this, 12))
        stateText = MoodUi.body(this, "正在读取历史聊天…", 14f)
        root.addView(stateText)
        root.addView(MoodUi.button(this, "重试", false).apply { setOnClickListener { refresh() } })
        listContainer = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(ScrollView(this).apply { addView(listContainer) }, LinearLayout.LayoutParams(-1, 0, 1f))
        setContentView(root)
    }

    override fun onResume() {
        super.onResume()
        refresh()
    }

    private fun refresh() {
        Thread {
            val result = runCatching { ChatHistoryApi.sessions(clientId) }
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                result.onSuccess { sessions ->
                    listContainer.removeAllViews()
                    stateText.text = if (sessions.isEmpty()) "还没有聊天记录。发送第一条消息后会自动保存。" else "最近的聊天"
                    sessions.forEach { addSessionRow(it) }
                }.onFailure {
                    android.util.Log.w("MoodHistory", "history list failure type=${it.javaClass.simpleName}")
                    stateText.text = "历史聊天加载失败，请点击重试。"
                }
            }
        }.start()
    }

    private fun addSessionRow(item: ChatSessionSummary) {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(13), dp(12), dp(13), dp(10))
            background = MoodUi.rounded(MoodUi.SURFACE, 15, this@ChatHistoryActivity)
        }
        val title = MoodUi.body(this, item.title, 17f).apply {
            setTextColor(Color.parseColor(MoodUi.INK))
            setOnClickListener { openSession(item.id) }
            contentDescription = "继续聊天：${item.title}"
        }
        row.addView(title)
        row.addView(MoodUi.body(this, "${item.updatedAt} · ${item.messageCount} 条消息", 12f))
        val actions = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.END }
        actions.addView(Button(this).apply {
            text = "继续聊天"
            setOnClickListener { openSession(item.id) }
        })
        actions.addView(Button(this).apply {
            text = "删除"
            setOnClickListener {
                AlertDialog.Builder(this@ChatHistoryActivity)
                    .setTitle("删除这段本地聊天？")
                    .setMessage("删除后无法恢复。本操作不删除 Coze 云端数据，也不删除已经确认的长期记忆。")
                    .setNegativeButton("取消", null)
                    .setPositiveButton("删除") { _, _ ->
                        Thread {
                            val outcome = runCatching { ChatHistoryApi.delete(clientId, item.id) }
                            runOnUiThread {
                                outcome.onSuccess { refresh() }.onFailure { showMessage(it.message ?: "删除失败") }
                            }
                        }.start()
                    }.show()
            }
        })
        row.addView(actions)
        listContainer.addView(row, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(10) })
    }

    private fun openSession(sessionId: String) {
        startActivity(Intent(this, ChatActivity::class.java).putExtra(ChatActivity.EXTRA_SESSION_ID, sessionId))
        finish()
    }

    private fun showMessage(text: String) = Toast.makeText(this, text, Toast.LENGTH_LONG).show()
}
