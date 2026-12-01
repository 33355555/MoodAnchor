package com.moodanchor.app

/** Cloud chat and local Python data APIs are deliberately separate contracts. */


object BackendEnvironment {
    val isCloud: Boolean get() = BuildConfig.BACKEND_MODE == "CLOUD"
    private val cloudFunctions = mapOf(
        "cat" to "https://1490328656-fj1mh44onq.ap-beijing.tencentscf.com",
        "ark_exusiai" to "https://1490328656-gnmpd80yl2.ap-beijing.tencentscf.com",
    )
    fun cloudFunctionUrl(roleId: String): String = cloudFunctions[roleId]
        ?: throw IllegalArgumentException("不支持的陪伴形象")
    fun cloudChatUrl(roleId: String): String = cloudFunctionUrl(roleId) + "/chat"
    fun expectedBotId(roleId: String): String = when(roleId) {
        "cat" -> "7706420388145774592"
        "ark_exusiai" -> "7713942601443360768"
        else -> throw IllegalArgumentException("不支持的陪伴形象")
    }
    fun requireDataApi() {
        if (isCloud) throw IllegalStateException("当前云函数尚未提供已验证的历史聊天和长期记忆接口。请使用 LOCAL 本地开发版本。")
    }
}
