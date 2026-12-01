package com.moodanchor.app

import android.content.Context
import android.graphics.*
import android.graphics.drawable.Drawable

/** Original cat is retained for daily; generated expression sheet is decoded once. */
enum class CompanionImageUse { TOP, AVATAR, LIST }

object CompanionArtwork {
    // Third-party game artwork is intentionally excluded until redistribution permission is confirmed.
    private var sheet: Bitmap? = null
    private val paperFilter = ColorMatrixColorFilter(ColorMatrix(floatArrayOf(
        1f,0f,0f,0f,0f, 0f,1f,0f,0f,0f, 0f,0f,1f,0f,0f, -1f,0f,0f,0f,255f)))
    fun drawable(context: Context, role: CompanionRole, state: CompanionState, use: CompanionImageUse = CompanionImageUse.TOP): Drawable {
        if (role.images.isEmpty()) return object : Drawable() {
            private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
            override fun draw(canvas: Canvas) {
                val rect = RectF(bounds)
                paint.color = Color.rgb(221,234,229); canvas.drawRoundRect(rect, rect.width()/4, rect.height()/4, paint)
                paint.color = Color.rgb(65,107,97); paint.textAlign = Paint.Align.CENTER
                paint.textSize = rect.width() * .25f
                canvas.drawText(role.name.take(2), rect.centerX(), rect.centerY(), paint)
                paint.textSize = rect.width() * .16f
                canvas.drawText("临时", rect.centerX(), rect.centerY() + rect.height() * .24f, paint)
            }
            override fun setAlpha(alpha: Int) { }
            override fun setColorFilter(filter: ColorFilter?) { }
            @Deprecated("Deprecated in Java") override fun getOpacity() = PixelFormat.TRANSLUCENT
        }
        if (role.id != "cat" || state == CompanionState.DAILY) {
            return requireNotNull(androidx.core.content.ContextCompat.getDrawable(context, role.image(state))).mutate().apply {
                if (role.id == "cat") colorFilter = paperFilter
            }
        }
        val bitmap = sheet ?: BitmapFactory.decodeResource(context.resources, R.drawable.ip_cat_expressions).also { sheet = it }
        val index = when (state) {
            CompanionState.LISTENING -> 0
            CompanionState.THINKING -> 1
            CompanionState.CARING -> 2
            CompanionState.ENCOURAGING -> 3
            CompanionState.RESTING -> 4
            else -> 5
        }
        val cellW = bitmap.width / 3
        val cellH = bitmap.height / 2
        // Preserve the complete cell, including the collar bell.
        val top = (index / 3) * cellH
        val src = Rect((index % 3) * cellW, top, (index % 3 + 1) * cellW, top + cellH)
        return object : Drawable() {
            private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG).apply { colorFilter = paperFilter }
            override fun draw(canvas: Canvas) { val width = bounds.height() * cellW.toFloat() / cellH; val left = bounds.exactCenterX() - width / 2; canvas.drawBitmap(bitmap, src, RectF(left, bounds.top.toFloat(), left + width, bounds.bottom.toFloat()), paint) }
            override fun setAlpha(alpha: Int) { paint.alpha = alpha; invalidateSelf() }
            override fun setColorFilter(filter: ColorFilter?) { paint.colorFilter = filter }
            @Deprecated("Deprecated in Java") override fun getOpacity() = PixelFormat.TRANSLUCENT
        }
    }
}
