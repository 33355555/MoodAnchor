package com.moodanchor.app

import android.graphics.Color
import android.os.Bundle
import android.view.Gravity
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.SwitchCompat
import com.moodanchor.app.MoodUi.dp
import java.util.UUID

/** User-controlled, explicit-save long-term memory panel (Android local demo). */
class MemoryActivity : AppCompatActivity() {
    private val categories = arrayOf("偏好", "有效方法", "提醒偏好", "其他")
    private lateinit var clientId: String
    private lateinit var toggle: SwitchCompat
    private lateinit var note: TextView
    private lateinit var autoToggle: SwitchCompat
    private lateinit var candidatesList: LinearLayout
    private var autoSuggestEnabled = false
    private lateinit var memoryList: LinearLayout
    private lateinit var input: EditText
    private lateinit var categorySpinner: Spinner
    private lateinit var saveButton: Button
    private var consentEnabled = false
    private var ignoreSwitchEvent = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences("chat_preferences", MODE_PRIVATE)
        clientId = prefs.getString("client_id", null) ?: UUID.randomUUID().toString().also {
            prefs.edit().putString("client_id", it).apply()
        }

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(24), dp(18), dp(16))
            setBackgroundColor(Color.parseColor(MoodUi.BACKGROUND))
        }
        val title = MoodUi.title(this, "长期记忆管理", 25f)
        root.addView(title)
        root.addView(MoodUi.space(this, 10))
        root.addView(MoodUi.body(this,
            "长期记忆只保存经你确认的内容。开启后，相关记忆会提供给 Coze 生成个性化回复。", 14f))
        root.addView(MoodUi.space(this, 12))

        toggle = SwitchCompat(this).apply {
            text = "启用长期记忆"
            textSize = 17f
            setOnCheckedChangeListener { _, checked ->
                if (ignoreSwitchEvent) return@setOnCheckedChangeListener
                if (checked && !consentEnabled) {
                    setToggleSilently(false)
                    AlertDialog.Builder(this@MemoryActivity)
                        .setTitle("允许使用长期记忆？")
                        .setMessage("你主动保存的记忆将保存在 Windows 本地 SQLite 数据库；匹配到当前问题时，相关内容会通过后端发送给 Coze 生成个性化回答。\n\n这是开发演示版本，SQLite 文件尚未加密。请勿录入身份证、病历等敏感个人信息。")
                        .setNegativeButton("取消", null)
                        .setPositiveButton("同意并开启") { _, _ -> changeEnabled(true) }
                        .show()
                } else if (!checked && consentEnabled) {
                    changeEnabled(false)
                }
            }
        }
        root.addView(toggle)
        note = MoodUi.body(this, "正在读取设置…", 12f)
        root.addView(note)
        root.addView(MoodUi.space(this, 10))
        autoToggle = SwitchCompat(this).apply {
            text = "自动发现值得记住的信息（待我确认）"
            textSize = 15f
            setOnCheckedChangeListener { _, checked ->
                if (ignoreSwitchEvent) return@setOnCheckedChangeListener
                if (checked && !consentEnabled) {
                    showMessage("请先开启长期记忆")
                    setAutoToggleSilently(false)
                } else if (checked && !autoSuggestEnabled) {
                    setAutoToggleSilently(false)
                    AlertDialog.Builder(this@MemoryActivity)
                        .setTitle("开启 AI 记忆建议？")
                        .setMessage("开启后，后端可能把你对话中明确表达的习惯或偏好，再发送给 Coze 进行提取。候选记忆只会等待你审核，不会未经确认就加入长期记忆。处理过程可能产生额外的模型调用。\n\n本地开发数据库未加密；不要输入不希望保存或传给云端的敏感信息。")
                        .setNegativeButton("取消", null)
                        .setPositiveButton("同意开启") { _, _ -> changeAutoSuggest(true) }
                        .show()
                } else if (!checked && autoSuggestEnabled) {
                    changeAutoSuggest(false)
                }
            }
        }
        root.addView(autoToggle)
        root.addView(MoodUi.body(this, "只有明确、相对稳定的偏好才可能生成建议。模型提取可能遗漏或出错，请逐条审核。", 12f))
        root.addView(MoodUi.space(this, 18))

        val scroll = ScrollView(this)
        memoryList = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        scroll.addView(content)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        content.addView(MoodUi.title(this, "新增一条记忆", 19f))
        content.addView(MoodUi.space(this, 8))
        input = EditText(this).apply {
            hint = "例如：我心烦时更喜欢先散步，不希望被连续追问。"
            textSize = 15f
            minLines = 2
            maxLines = 4
        }
        content.addView(input)
        categorySpinner = Spinner(this)
        categorySpinner.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, categories)
        content.addView(categorySpinner)
        saveButton = Button(this).apply {
            text = "确认保存"
            setOnClickListener {
                val value = input.text.toString().trim()
                if (value.length < 2 || value.length > 240) {
                    showMessage("记忆内容需要 2～240 个字符")
                } else if (!consentEnabled) {
                    showMessage("请先开启长期记忆")
                } else {
                    perform({ MemoryApi.add(clientId, value, categories[categorySpinner.selectedItemPosition]) }) {
                        input.setText("")
                        loadData()
                        showMessage("记忆已保存")
                    }
                }
            }
        }
        content.addView(saveButton)
        content.addView(MoodUi.space(this, 20))
        content.addView(MoodUi.title(this, "待确认的 AI 记忆建议", 19f))
        content.addView(MoodUi.space(this, 7))
        candidatesList = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        content.addView(candidatesList)
        content.addView(MoodUi.space(this, 20))
        content.addView(MoodUi.title(this, "已保存的记忆", 19f))
        content.addView(MoodUi.space(this, 10))
        content.addView(memoryList)
        content.addView(MoodUi.space(this, 18))
        val clear = Button(this).apply {
            text = "删除全部记忆"
            setOnClickListener {
                AlertDialog.Builder(this@MemoryActivity)
                    .setTitle("删除全部长期记忆？")
                    .setMessage("这会删除 Windows 本地数据库中当前用户保存的全部记忆，无法撤销。已发送到 Coze 的历史对话不在此删除范围。")
                    .setNegativeButton("取消", null)
                    .setPositiveButton("全部删除") { _, _ ->
                        perform({ MemoryApi.clear(clientId) }) { loadData(); showMessage("已删除全部记忆") }
                    }.show()
            }
        }
        content.addView(clear)
        setContentView(root)
        loadData()
    }

    private fun setToggleSilently(value: Boolean) {
        ignoreSwitchEvent = true
        toggle.isChecked = value
        ignoreSwitchEvent = false
    }

    private fun setAutoToggleSilently(value: Boolean) {
        ignoreSwitchEvent = true
        autoToggle.isChecked = value
        ignoreSwitchEvent = false
    }

    private fun changeAutoSuggest(value: Boolean) {
        perform({ MemoryApi.setAutoSuggest(clientId, value) }) {
            autoSuggestEnabled = value
            setAutoToggleSilently(value)
            showMessage(if (value) "已开启 AI 记忆建议" else "已关闭 AI 记忆建议")
            loadData()
        }
    }

    private fun changeEnabled(value: Boolean) {
        perform({ MemoryApi.setEnabled(clientId, value) }) {
            consentEnabled = value
            setToggleSilently(value)
            if (!value) {
                autoSuggestEnabled = false
                setAutoToggleSilently(false)
            }
            renderState()
            showMessage(if (value) "长期记忆已开启" else "长期记忆已关闭，已存资料暂时保留")
        }
    }

    private fun renderState() {
        note.text = if (consentEnabled)
            "当前已开启：仅匹配到的话题会使用你确认保存的记忆。"
        else "当前已关闭：不保存新内容，也不会向 Coze 发送已存记忆。"
        saveButton.isEnabled = consentEnabled
        autoToggle.isEnabled = consentEnabled
    }

    private fun loadData() {
        Thread {
            val result = runCatching {
                val enabled = MemoryApi.enabled(clientId)
                val items = MemoryApi.list(clientId)
                val autoEnabled = MemoryApi.autoSuggestEnabled(clientId)
                val candidates = MemoryApi.candidates(clientId)
                MemoryPanelData(enabled, autoEnabled, items, candidates)
            }
            runOnUiThread {
                result.onSuccess { panel ->
                    val enabled = panel.enabled
                    val items = panel.items
                    consentEnabled = enabled
                    autoSuggestEnabled = panel.autoEnabled
                    setToggleSilently(enabled)
                    setAutoToggleSilently(panel.autoEnabled)
                    renderState()
                    candidatesList.removeAllViews()
                    if (panel.candidates.isEmpty()) {
                        candidatesList.addView(MoodUi.body(this, "暂无待审核的建议。开启后可尝试在聊天中明确表达长期偏好。", 13f))
                    } else {
                        panel.candidates.forEach { addCandidateRow(it) }
                    }
                    memoryList.removeAllViews()
                    if (items.isEmpty()) {
                        memoryList.addView(MoodUi.body(this, "暂无记忆。可以从一条稳定偏好开始。", 14f))
                    } else {
                        items.forEach { item -> addMemoryRow(item) }
                    }
                }.onFailure { showMessage("读取记忆失败：${it.message ?: "网络错误"}") }
            }
        }.start()
    }

    private data class MemoryPanelData(
        val enabled: Boolean,
        val autoEnabled: Boolean,
        val items: List<SavedMemory>,
        val candidates: List<MemoryCandidate>,
    )

    private fun addCandidateRow(item: MemoryCandidate) {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(10), dp(12), dp(10))
            background = MoodUi.rounded(MoodUi.SURFACE, 14, this@MemoryActivity)
        }
        row.addView(MoodUi.body(this, "${item.category} · AI 建议，尚未保存", 12f))
        row.addView(MoodUi.body(this, item.content, 16f))
        val actions = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.END }
        actions.addView(Button(this).apply {
            text = "编辑并保存"
            setOnClickListener {
                val editor = EditText(this@MemoryActivity).apply {
                    setText(item.content); minLines = 2; maxLines = 5
                }
                val container = LinearLayout(this@MemoryActivity).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(dp(18), dp(8), dp(18), 0)
                    addView(editor)
                }
                AlertDialog.Builder(this@MemoryActivity)
                    .setTitle("审核并确认保存")
                    .setView(container)
                    .setNegativeButton("取消", null)
                    .setPositiveButton("保存") { _, _ ->
                        perform({ MemoryApi.reviewCandidate(clientId, item.id, true,
                            editor.text.toString().trim(), item.category) }) {
                            loadData(); showMessage("记忆已确认保存")
                        }
                    }.show()
            }
        })
        actions.addView(Button(this).apply {
            text = "忽略"
            setOnClickListener {
                perform({ MemoryApi.reviewCandidate(clientId, item.id, false) }) {
                    loadData(); showMessage("已忽略此建议")
                }
            }
        })
        row.addView(actions)
        candidatesList.addView(row, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(10) })
    }

    private fun addMemoryRow(item: SavedMemory) {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(10), dp(12), dp(10))
            background = MoodUi.rounded(MoodUi.SURFACE, 14, this@MemoryActivity)
        }
        row.addView(MoodUi.body(this, "${item.category} · ${item.updatedAt}", 12f))
        row.addView(MoodUi.space(this, 3))
        row.addView(MoodUi.body(this, item.content, 16f))
        val actions = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.END }
        val edit = Button(this).apply {
            text = "编辑"
            setOnClickListener { editMemory(item) }
        }
        val delete = Button(this).apply {
            text = "删除"
            setOnClickListener {
                AlertDialog.Builder(this@MemoryActivity)
                    .setTitle("删除这条记忆？")
                    .setMessage(item.content)
                    .setNegativeButton("取消", null)
                    .setPositiveButton("删除") { _, _ ->
                        perform({ MemoryApi.delete(clientId, item.id) }) { loadData() }
                    }.show()
            }
        }
        actions.addView(edit)
        actions.addView(delete)
        row.addView(actions)
        val params = LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(10) }
        memoryList.addView(row, params)
    }

    private fun editMemory(item: SavedMemory) {
        if (!consentEnabled) { showMessage("请先开启长期记忆再编辑"); return }
        val editor = EditText(this).apply { setText(item.content); minLines = 2; maxLines = 5 }
        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(8), dp(20), 0)
            addView(editor)
        }
        AlertDialog.Builder(this)
            .setTitle("编辑记忆（${item.category}）")
            .setView(container)
            .setNegativeButton("取消", null)
            .setPositiveButton("保存") { _, _ ->
                perform({ MemoryApi.update(clientId, item.id, editor.text.toString(), item.category) }) {
                    loadData(); showMessage("记忆已更新")
                }
            }.show()
    }

    private fun perform(action: () -> Unit, onSuccess: () -> Unit) {
        Thread {
            val result = runCatching { action() }
            runOnUiThread {
                result.onSuccess { onSuccess() }
                    .onFailure { showMessage("操作失败：${it.message ?: "网络异常"}") }
            }
        }.start()
    }

    private fun showMessage(message: String) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show()
    }
}
