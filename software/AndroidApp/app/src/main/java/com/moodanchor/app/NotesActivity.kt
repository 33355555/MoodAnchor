package com.moodanchor.app

import android.os.Bundle
import android.widget.*
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AlertDialog
import com.moodanchor.app.MoodUi.dp

class NotesActivity : AppCompatActivity() {
    private lateinit var store: NoteStore
    private lateinit var list: LinearLayout
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
        store = NoteStore(this)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(18),dp(32),dp(18),dp(18)); setBackgroundColor(android.graphics.Color.parseColor(MoodUi.BACKGROUND)) }
        root.addView(MoodUi.title(this,"我的情绪笔记",25f))
        root.addView(MoodUi.space(this,8))
        root.addView(MoodUi.body(this,"记录此刻的心情、想法，或想留给未来自己的提醒。",15f))
        root.addView(MoodUi.space(this,6))
        root.addView(MoodUi.body(this,"笔记仅保存在这台手机，不会自动发送给 AI。",12f))
        root.addView(MoodUi.space(this,14))
        root.addView(MoodUi.button(this,"新增笔记").apply { setOnClickListener { edit(null) } })
        root.addView(MoodUi.space(this,12))
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(ScrollView(this).apply { addView(list) },LinearLayout.LayoutParams(-1,0,1f))
        root.addView(MoodUi.body(this,"笔记数据说明",13f).apply {
            setPadding(0,dp(12),0,dp(12)); minimumHeight=dp(48)
            setOnClickListener {
                AlertDialog.Builder(this@NotesActivity).setTitle("笔记数据说明")
                    .setMessage("笔记正文使用手机密钥加密保存；创建和修改日期不加密。应用已关闭系统标准备份，并排除数据库迁移。\n\n卸载应用、重置手机或密钥丢失可能导致笔记无法恢复。目前不提供云同步或导出，请谨慎清理应用数据。")
                    .setPositiveButton("知道了",null).show()
            }
        })
        setContentView(root); refresh()
    }
    private fun failure() { Toast.makeText(this,"笔记暂时无法读取或保存，请保留数据并稍后重试。",Toast.LENGTH_LONG).show() }
    private fun refresh() {
        runCatching { store.list() }.onSuccess { notes ->
            list.removeAllViews()
            if (notes.isEmpty()) list.addView(MoodUi.body(this,"还没有笔记，想记下什么时再写。"))
            notes.forEach { note ->
                val card = MoodUi.card(this)
                card.addView(MoodUi.body(this,note.text,16f))
                val format=java.text.SimpleDateFormat("yyyy-MM-dd HH:mm",java.util.Locale.CHINA)
                card.addView(MoodUi.body(this,"创建：${format.format(java.util.Date(note.created))}\n修改：${format.format(java.util.Date(note.updated))}",12f))
                card.addView(MoodUi.button(this,"编辑",false).apply { setOnClickListener { edit(note) } })
                card.addView(MoodUi.button(this,"删除",false).apply { setOnClickListener {
                    AlertDialog.Builder(this@NotesActivity).setTitle("删除这条笔记？").setMessage("删除后无法恢复。").setNegativeButton("取消",null)
                        .setPositiveButton("删除") { _,_ -> runCatching { store.delete(note.id) }.onSuccess { refresh() }.onFailure { failure() } }.show()
                } })
                list.addView(card); list.addView(MoodUi.space(this,12))
            }
        }.onFailure { failure() }
    }
    private fun edit(note: EmotionNote?) {
        val input=EditText(this).apply { hint="记录此刻的想法"; isSaveEnabled=false; inputType=android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE or android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS; imeOptions=android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING; minLines=5; maxLines=12; gravity=android.view.Gravity.TOP; setText(note?.text.orEmpty()); filters=arrayOf(android.text.InputFilter.LengthFilter(10000)) }
        val dialog=AlertDialog.Builder(this).setTitle(if(note==null) "新增笔记" else "编辑笔记").setView(input).setNegativeButton("取消",null).setPositiveButton("保存",null).create()
        dialog.setOnShowListener { dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val text=input.text.toString().trim()
            if(text.isBlank()) { input.error="请先写下内容"; return@setOnClickListener }
            runCatching { store.save(note?.id,text) }.onSuccess { dialog.dismiss(); refresh() }.onFailure { failure() }
        } }; dialog.show()
    }
    override fun onDestroy() { store.close(); super.onDestroy() }
}
