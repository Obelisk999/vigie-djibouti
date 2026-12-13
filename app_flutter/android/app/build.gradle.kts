import java.io.FileInputStream
import java.util.Properties

// La clé de signature (android/key.properties, jamais envoyée) : toutes les versions sont signées pareil,
// ce qui permet d'installer chaque mise à jour par-dessus la précédente.
val cle = Properties().apply {
    val f = rootProject.file("key.properties")
    if (f.exists()) FileInputStream(f).use { load(it) }
}

plugins {
    id("com.android.application")
    id("kotlin-android")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

android {
    namespace = "dj.vigie.vigie_djibouti"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = JavaVersion.VERSION_17.toString()
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "dj.vigie.vigie_djibouti"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    signingConfigs {
        if (!cle.isEmpty) {
            create("vigie") {
                keyAlias = cle.getProperty("keyAlias")
                keyPassword = cle.getProperty("keyPassword")
                storeFile = file(cle.getProperty("storeFile"))
                storePassword = cle.getProperty("storePassword")
            }
        }
    }

    buildTypes {
        release {
            // Sans key.properties (autre PC), on retombe sur la clé de débogage : l'APK s'installe, mais pas par-dessus l'officiel
            signingConfig = if (cle.isEmpty) signingConfigs.getByName("debug") else signingConfigs.getByName("vigie")
        }
    }
}

flutter {
    source = "../.."
}
