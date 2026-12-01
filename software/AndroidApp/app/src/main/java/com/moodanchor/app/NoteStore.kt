package com.moodanchor.app

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class EmotionNote(val id: Long, val text: String, val created: Long, val updated: Long)
class NoteStore(context: Context) : SQLiteOpenHelper(context, "private_emotion_notes.db", null, 1) {
    override fun onCreate(db: SQLiteDatabase) { db.execSQL("CREATE TABLE notes(id INTEGER PRIMARY KEY AUTOINCREMENT, body BLOB NOT NULL, iv BLOB NOT NULL, created INTEGER NOT NULL, updated INTEGER NOT NULL)") }
    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit
    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey("moodanchor_notes_v1", null) as? SecretKey)?.let { return it }
        // Never replace a missing key when encrypted notes already exist.
        readableDatabase.rawQuery("SELECT COUNT(*) FROM notes", null).use { it.moveToFirst(); check(it.getInt(0) == 0) { "笔记密钥不可用" } }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
            init(KeyGenParameterSpec.Builder("moodanchor_notes_v1", KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        }.generateKey()
    }
    fun list(): List<EmotionNote> {
        val rows = mutableListOf<EmotionNote>()
        readableDatabase.rawQuery("SELECT id,body,iv,created,updated FROM notes ORDER BY updated DESC,id DESC", null).use { c ->
            while (c.moveToNext()) {
                val cipher = Cipher.getInstance("AES/GCM/NoPadding")
                cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, c.getBlob(2)))
                cipher.updateAAD("moodanchor-note-v1".toByteArray())
                rows.add(EmotionNote(c.getLong(0), cipher.doFinal(c.getBlob(1)).toString(Charsets.UTF_8), c.getLong(3), c.getLong(4)))
            }
        }
        return rows
    }
    fun save(id: Long?, text: String) {
        require(text.isNotBlank() && text.length <= 10000)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding"); cipher.init(Cipher.ENCRYPT_MODE, key())
        cipher.updateAAD("moodanchor-note-v1".toByteArray())
        val now = System.currentTimeMillis()
        val values = android.content.ContentValues().apply {
            put("body",cipher.doFinal(text.toByteArray(Charsets.UTF_8))); put("iv",cipher.iv); put("updated",now)
        }
        if (id == null) { values.put("created",now); writableDatabase.insertOrThrow("notes",null,values) }
        else check(writableDatabase.update("notes",values,"id=?",arrayOf(id.toString())) == 1)
    }
    fun delete(id: Long) { writableDatabase.delete("notes","id=?",arrayOf(id.toString())) }
}
