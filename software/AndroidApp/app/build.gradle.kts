plugins { id("com.android.application"); id("org.jetbrains.kotlin.android") }

android {
    buildFeatures { buildConfig = true }
    namespace = "com.moodanchor.app"
    compileSdk = 35

    defaultConfig {
        val backendMode = providers.gradleProperty("MOODANCHOR_ENV").getOrElse("CLOUD").uppercase()
        require(backendMode in listOf("LOCAL", "CLOUD")) { "MOODANCHOR_ENV must be LOCAL or CLOUD" }
        buildConfigField("String", "BACKEND_MODE", "\"$backendMode\"")
        val backendUrl = providers.gradleProperty("MOODANCHOR_BACKEND_URL").getOrElse("http://10.0.2.2:6006").trimEnd('/')
        require(backendUrl == "http://10.0.2.2:6006" || (backendUrl.startsWith("https://") && !backendUrl.contains('"') && !backendUrl.contains('\\'))) { "Backend must use HTTPS" }
        buildConfigField("String", "BACKEND_URL", "\"$backendUrl\"")
        applicationId = "com.moodanchor.app"
        minSdk = 26
        targetSdk = 35
        versionCode = 13
        versionName = "0.8.1"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.material:material:1.12.0")
    implementation("androidx.activity:activity-ktx:1.10.0")
}
