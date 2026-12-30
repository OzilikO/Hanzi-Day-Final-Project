plugins { id("com.android.application") }

android {
    namespace = "com.oziliko.phonebenchmark"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.oziliko.phonebenchmark"
        minSdk = 28
        targetSdk = 36
        versionCode = 1
        versionName = "1"
        ndk { abiFilters += "arm64-v8a" }
    }
    // Fast code, as in a released app, but signed with the debug key.
    buildTypes { release { signingConfig = signingConfigs.getByName("debug") } }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    // The detector of the HanziDay app itself, not a copy.
    sourceSets["main"].kotlin.directories.add(
        "../../app/android/app/src/main/kotlin/com/oziliko/hanziday/detector",
    )
}

dependencies {
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")
    implementation("com.google.mediapipe:tasks-vision:1.5.0") // as on the server
}
