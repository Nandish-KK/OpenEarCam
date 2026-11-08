plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.example.camlink"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.example.camlink"
        minSdk = 26
        // Keep at 34: apps targeting 37+ need the ACCESS_LOCAL_NETWORK runtime permission.
        targetSdk = 34
        versionCode = 1
        versionName = "0.1"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}
