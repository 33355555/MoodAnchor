package com.moodanchor.app

import android.content.Context
import android.app.AlertDialog
import android.widget.ImageView
import android.widget.LinearLayout
import android.view.Gravity
import com.moodanchor.app.MoodUi.dp

enum class CompanionState(val label: String) {
    THINKING("思考"), RESPONDING("回应"), DAILY("日常"), LISTENING("倾听"), CARING("关心"), ENCOURAGING("鼓励"), RESTING("休息")
}

data class CompanionRole(val id: String, val name: String, val description: String,
    val images: Map<CompanionState, Int>,
    // Reserved integration metadata only: never sent to Coze in this version.
    val personaKey: String? = null) {
    fun image(state: CompanionState) = images[state] ?: images[if (state == CompanionState.THINKING) CompanionState.LISTENING else CompanionState.ENCOURAGING] ?: images.getValue(CompanionState.DAILY)
}

object CompanionCatalog {
    val roles = listOf(
        CompanionRole("cat", "小猫", "来自启动图标的猫咪伙伴", mapOf(
            CompanionState.DAILY to R.drawable.moodanchor_logo,
            CompanionState.LISTENING to R.drawable.ip_cat_listening,
            CompanionState.CARING to R.drawable.ip_cat_caring,
            CompanionState.ENCOURAGING to R.drawable.ip_cat_encouraging,
            CompanionState.RESTING to R.drawable.ip_cat_resting,
            CompanionState.THINKING to R.drawable.ip_cat_thinking,
            CompanionState.RESPONDING to R.drawable.ip_cat_responding)),
        CompanionRole("sprout", "钟芽", "带着嫩芽的小钟", mapOf(
            CompanionState.DAILY to R.drawable.ip_sprout_daily,
            CompanionState.LISTENING to R.drawable.ip_sprout_listening,
            CompanionState.CARING to R.drawable.ip_sprout_caring,
            CompanionState.ENCOURAGING to R.drawable.ip_sprout_encouraging,
            CompanionState.RESTING to R.drawable.ip_sprout_resting)),
        CompanionRole("moon", "苔铃", "安静柔和的苔色伙伴", mapOf(
            CompanionState.DAILY to R.drawable.ip_moon_daily,
            CompanionState.LISTENING to R.drawable.ip_moon_listening,
            CompanionState.CARING to R.drawable.ip_moon_caring,
            CompanionState.ENCOURAGING to R.drawable.ip_moon_encouraging,
            CompanionState.RESTING to R.drawable.ip_moon_resting)),
        CompanionRole("ark_amiya", "阿米娅", "", emptyMap()),
        CompanionRole("ark_texas", "德克萨斯", "", emptyMap()),
        CompanionRole("ark_exusiai", "能天使", "", emptyMap()))
    // Keep the full catalog and resources for future re-enablement.
    private val availableIds = listOf("cat", "ark_exusiai")
    val availableRoles: List<CompanionRole> get() = availableIds.map { id -> roles.first { it.id == id } }
    fun selected(context: Context): CompanionRole {
        val prefs = context.getSharedPreferences("companion", Context.MODE_PRIVATE)
        val id = prefs.getString("role_id", "cat")
        val selected = availableRoles.firstOrNull { it.id == id } ?: availableRoles.first()
        if (id != selected.id) prefs.edit().putString("role_id", selected.id).apply()
        return selected
    }
    fun choose(context: Context, onChanged: () -> Unit) {
        val current = selected(context)
        val choices = availableRoles
        val adapter = object : android.widget.BaseAdapter() {
            override fun getCount() = choices.size
            override fun getItem(position: Int) = choices[position]
            override fun getItemId(position: Int) = position.toLong()
            override fun getView(position: Int, convertView: android.view.View?, parent: android.view.ViewGroup): android.view.View {
                val role = choices[position]
                return LinearLayout(context).apply {
                    orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
                    setPadding(context.dp(20),context.dp(8),context.dp(20),context.dp(8))
                    minimumHeight = context.dp(64)
                    addView(ImageView(context).apply {
                        setImageDrawable(CompanionArtwork.drawable(context, role, CompanionState.DAILY, CompanionImageUse.LIST))
                        contentDescription = "${role.name}列表图像"
                    }, LinearLayout.LayoutParams(context.dp(48),context.dp(48)).apply { marginEnd=context.dp(14) })
                    addView(MoodUi.body(context, role.name + if (role.id == current.id) " ✓" else "",16f))
                }
            }
        }
        AlertDialog.Builder(context).setTitle("选择陪伴形象")
            .setAdapter(adapter) { dialog, index ->
                context.getSharedPreferences("companion", Context.MODE_PRIVATE).edit().putString("role_id", choices[index].id).apply()
                onChanged(); dialog.dismiss()
            }.setNegativeButton("取消", null).show()
    }
}

class CompanionView(context: Context) : LinearLayout(context) {
    private val portrait = ImageView(context)
    private val label = MoodUi.body(context, "", 13f)
    private var state = CompanionState.DAILY
    private var locked = false
    private var holdUntil = 0L
    private val handler = android.os.Handler(android.os.Looper.getMainLooper())
    var onChanged: (() -> Unit)? = null
    private val tick = object : Runnable {
        override fun run() {
            if (!locked && android.os.SystemClock.elapsedRealtime() >= holdUntil) {
                state = CompanionState.entries.filter { it != state && it != CompanionState.THINKING }.random()
                refresh()
            }
            handler.postDelayed(this, kotlin.random.Random.nextLong(8000, 15001))
        }
    }
    private val observer = object : androidx.lifecycle.DefaultLifecycleObserver {
        override fun onResume(owner: androidx.lifecycle.LifecycleOwner) { handler.removeCallbacks(tick); handler.postDelayed(tick, 8000); refresh() }
        override fun onPause(owner: androidx.lifecycle.LifecycleOwner) { handler.removeCallbacks(tick); portrait.animate().cancel() }
    }
    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        (context as? androidx.lifecycle.LifecycleOwner)?.lifecycle?.addObserver(observer)
    }
    override fun onDetachedFromWindow() {
        handler.removeCallbacks(tick)
        (context as? androidx.lifecycle.LifecycleOwner)?.lifecycle?.removeObserver(observer)
        portrait.animate().cancel()
        super.onDetachedFromWindow()
    }
    init {
        orientation = HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
        addView(portrait, LayoutParams(context.dp(64), context.dp(64)))
        addView(label, LayoutParams(0, -2, 1f))
        contentDescription = "陪伴形象，点击选择角色，长按切换展示状态"
        setOnClickListener { CompanionCatalog.choose(context) { refresh(); onChanged?.invoke() } }
        setOnLongClickListener {
            AlertDialog.Builder(context).setTitle("形象展示状态")
                .setItems(CompanionState.entries.map { it.label }.toTypedArray()) { _, index -> setState(CompanionState.entries[index]) }.show()
            true
        }
        refresh()
    }
    fun setState(value: CompanionState) {
        if (locked) return
        holdUntil = android.os.SystemClock.elapsedRealtime() + 30000
        state = value; refresh()
    }
    fun conversation(waiting: Boolean) {
        locked = waiting
        state = if (waiting) CompanionState.THINKING else CompanionState.RESPONDING
        holdUntil = android.os.SystemClock.elapsedRealtime() + 12000
        refresh()
    }
    fun refresh() {
        val role = CompanionCatalog.selected(context)
        portrait.animate().cancel()
        portrait.animate().alpha(0.35f).setDuration(140).withEndAction {
            portrait.setImageDrawable(CompanionArtwork.drawable(context, role, state))
            portrait.animate().alpha(1f).setDuration(220).start()
        }.start()
        portrait.contentDescription = "${role.name} · ${state.label}"
        label.text = "${role.name} · ${state.label}\n轻触更换形象 · 长按切换状态"
    }
}
