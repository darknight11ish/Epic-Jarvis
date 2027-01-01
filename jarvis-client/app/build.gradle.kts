plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.plugin.serialization")
}

/**
 * The commit this build is made from: CI's GITHUB_SHA, else `git rev-parse`,
 * else "unknown". Through `providers`, so the configuration cache
 * (gradle.properties) knows what it depends on. Only ever hex or "unknown",
 * because it is pasted into generated Java as a string.
 */
fun gitSha(): String {
    val fromCi = providers.environmentVariable("GITHUB_SHA").orNull?.trim().orEmpty()
    val sha = fromCi.ifEmpty {
        runCatching {
            providers.exec {
                commandLine("git", "rev-parse", "HEAD")
                isIgnoreExitValue = true
            }.standardOutput.asText.get().trim()
        }.getOrDefault("")
    }
    return if (Regex("^[0-9a-f]{7,40}$").matches(sha)) sha else "unknown"
}

/**
 * What every versionCode this app builds starts from: one billion.
 *
 * THE COLLISION THIS EXISTS FOR. `versionCode` used to BE CI's run number.
 * The owner's phone (CPH2419, over adb) held `com.jarvis.client`
 * versionCode=10009 / versionName=0.2.10009, while the published
 * `client-latest` APK (`jarvis-client-8518e53.apk`) was versionCode=1299 /
 * versionName=0.2.1299. A workflow run number climbs by one per run, so every
 * release CI could produce for years was BELOW what the phone already had:
 * `adb install -r` answers INSTALL_FAILED_VERSION_DOWNGRADE, and the only way
 * past it is an uninstall - which wipes the app's data and with it the
 * pairing token, the exact outcome the release comments below say must not
 * happen.
 *
 * 10009 did not come from this workflow. `.github/workflows/jarvis-client.yml`
 * has been present since it was first added and its run number has never been
 * reset in this repository's history (`git log --diff-filter=AD` over that
 * path shows one add and no rename or delete) - so a counter that reached
 * 10009 came from a build made OUTSIDE GitHub Actions with GITHUB_RUN_NUMBER
 * set in its environment. `docs/AUDIT-2026-10-11-MACHINE-VS-REPO.md` section 3
 * reached the same reading from the phone alone: "0.2.10008 is a local build
 * counter, not a main commit".
 *
 * THE SCHEME. versionCode = this base + the CI run number, and a build made
 * anywhere else gets the base itself. So:
 *
 *   * every CI release is above 1,000,000,000, which clears the 10009 the
 *     phone held by about 999,990,000 - and a locally built APK can never
 *     overtake it again, because a local build is the base and a CI build is
 *     the base PLUS at least 1;
 *   * the run number still only goes up, so an older build still cannot
 *     replace a newer one (security audit L3). Before this, a versionCode was
 *     pinned at 1 and ANY build replaced any other, a debuggable one
 *     included;
 *   * a re-run of the same workflow run keeps GITHUB_RUN_NUMBER, and so keeps
 *     its versionCode - which Android accepts as equal;
 *   * the base is a constant, so moving it is a deliberate edit, and the
 *     VERSION file (0.2.<run> as the versionName) is untouched.
 *
 * WHY ONE BILLION. It is about 100,000x the 10009 that caused this, so no
 * counter from an earlier build system can reach it; and with the run number
 * capped by VERSION_CODE_MAX_RUN the highest number this can produce is
 * 2,000,000,000 - inside Android's 2,100,000,000 ceiling with 100,000,000 to
 * spare.
 */
val VERSION_CODE_BASE = 1_000_000_000

/**
 * The largest CI run number [buildVersionCode] will add to
 * [VERSION_CODE_BASE]. One billion, which puts the highest reachable
 * versionCode at 2,000,000,000 - under Android's 2,100,000,000 ceiling.
 *
 * A run number outside 1..this is refused rather than folded back to the
 * base, because a silent fallback would hand a CI build a LOWER number than
 * the build before it: the downgrade this whole scheme exists to prevent.
 */
val VERSION_CODE_MAX_RUN = 1_000_000_000

/**
 * GitHub Actions' run number for this build, or null for a build made
 * anywhere else.
 *
 * BOTH variables are required, not GITHUB_RUN_NUMBER on its own.
 * GITHUB_RUN_NUMBER is an ordinary environment variable that any build can
 * carry - the 10009 described above is what a build carrying one outside
 * GitHub Actions produced - while GITHUB_ACTIONS is set by GitHub's runner
 * and by nothing in this project. Gating on it keeps the release lane for
 * real CI runs, so a build made on someone's PC can never land inside it and
 * overtake a published release.
 *
 * Taken through `providers`, so the configuration cache (gradle.properties)
 * knows what this build's number depends on.
 */
fun ciRunNumber(): Int? {
    val actions = providers.environmentVariable("GITHUB_ACTIONS").orNull?.trim()
    if (actions == null || !actions.equals("true", ignoreCase = true)) return null
    val raw = providers.environmentVariable("GITHUB_RUN_NUMBER").orNull?.trim()
    val run = raw?.toIntOrNull()
    if (run == null || run !in 1..VERSION_CODE_MAX_RUN) {
        throw GradleException(
            "GITHUB_RUN_NUMBER is '$raw', which is not a run number between 1 and " +
                "$VERSION_CODE_MAX_RUN, and GITHUB_ACTIONS is set - so this is a CI " +
                "build. Stopping on purpose instead of falling back to a lower number: " +
                "Android would then refuse to install this APK over the copy already on " +
                "the phone (INSTALL_FAILED_VERSION_DOWNGRADE), and the only way past that " +
                "is an uninstall that wipes the pairing token.",
        )
    }
    return run
}

/**
 * Android's version number for this build: [VERSION_CODE_BASE] plus CI's run
 * number, or [VERSION_CODE_BASE] alone for a build made anywhere else.
 *
 * The full reasoning, and the collision that produced it, is on
 * [VERSION_CODE_BASE] above. In one line: the number only ever goes up (an
 * older build cannot replace a newer one), it starts a billion above anything
 * built outside CI (so a release can always install over one), and the same
 * CI run always produces the same number (so a re-run is accepted as equal).
 */
fun buildVersionCode(): Int = VERSION_CODE_BASE + (ciRunNumber() ?: 0)

/**
 * The version people see (Android's app info, and About in the app): the one
 * version number Atlas shares across the desktop, the phone and the backend,
 * read from the VERSION file at the top of the repository (0.2.0), with the
 * last part replaced by this build's number on CI - the same shape as the
 * desktop installer's version (desktop-release.yml). So a CI build reads
 * "0.2.57", and a build made anywhere else reads what VERSION says. Through
 * `providers`, so the configuration cache knows it depends on the file.
 *
 * The run number comes from [ciRunNumber], so it means the same thing here as
 * it does one function up: a build made outside GitHub Actions reads plain
 * VERSION even if GITHUB_RUN_NUMBER happens to be set in its environment -
 * which is what this comment has always said, and until 2026-10-12 was not
 * true (the phone carried 0.2.10009 from exactly such a build).
 */
fun buildVersionName(): String {
    val base = providers.fileContents(layout.projectDirectory.file("../../VERSION"))
        .asText.orNull?.trim().orEmpty()
    val parts = base.split(".")
    if (parts.size != 3 || parts.any { it.toIntOrNull() == null }) {
        throw GradleException(
            "VERSION at the top of the repository must be major.minor.patch, not '$base'")
    }
    val run = ciRunNumber()
    return if (run != null) "${parts[0]}.${parts[1]}.$run" else base
}

/**
 * Every `/api/...` address written as a text in this app's Kotlin, comment
 * lines left out. The same rule as `backend/test_match.py`, which checks the
 * PC serves every one of them - change both together. `/api/v1/` is left out:
 * those belong to a cloud model service, not to the PC.
 */
fun phoneRoutes(): List<String> {
    val literal = Regex("[\"'](/api/[A-Za-z0-9_\\-/]*)")
    val comment = listOf("*", "//", "/*")
    return layout.projectDirectory.dir("src/main/java").asFileTree
        .matching { include("**/*.kt") }
        .files
        .flatMap { file ->
            providers.fileContents(layout.projectDirectory.file(file.absolutePath))
                .asText.get().lineSequence()
                .filterNot { line -> comment.any { line.trimStart().startsWith(it) } }
                .flatMap { line -> literal.findAll(line).map { it.groupValues[1].trimEnd('/') } }
                .toList()
        }
        .filter { it.startsWith("/api/") && !it.startsWith("/api/v1/") }
        .distinct()
        .sorted()
}

/** When [gitSha]'s commit was made, in seconds since 1970, or 0 when git cannot say. */
fun gitCommitTime(): Long = runCatching {
    providers.exec {
        commandLine("git", "log", "-1", "--format=%ct", "HEAD")
        isIgnoreExitValue = true
    }.standardOutput.asText.get().trim().toLong()
}.getOrDefault(0L)

/**
 * `-Pjarvis.abiSplits=true`: build one APK per ABI instead of one holding both.
 * Only CI's release build sets it. The arm64 APK is the one published (about a
 * third smaller, as no real phone uses the x86_64 libraries); the x86_64 one is
 * what the emulator installs and starts. Both come out of one R8 run, and
 * tools/check_apk_abi_split.py checks they differ in native libraries only.
 */
val abiSplits = providers.gradleProperty("jarvis.abiSplits").orNull == "true"

android {
    namespace = "com.jarvis.client"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.jarvis.client"
        // 33, not 30: RuntimeShader/AGSL for the Nucleus face needs 33, and
        // taking 30 would mean a GLES fallback branch carried forever.
        minSdk = 33
        targetSdk = 36
        versionCode = buildVersionCode()
        // Cosmetic - versionCode above is what Android compares - but it is
        // the number the owner reads in About and quotes in a bug report, so
        // it is the shared version (buildVersionName), not a fixed "0.1".
        versionName = buildVersionName()

        // There was no instrumentation runner, so there was nowhere to put a
        // test that actually starts the app. That is the gap that let a crash
        // in onCreate ship green: the suite compiled the APK and ran unit
        // tests, and never once launched it.
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"

        // Native code (ONNX Runtime, LiteRT, llama.cpp) for two ABIs: arm64
        // for the phone, x86_64 for the CI emulator. 32-bit ARM and x86 are
        // for devices this app will never be installed on (minSdk 33 phones
        // are 64-bit). Not set when the APK is split (see `splits` below):
        // AGP refuses both at once.
        if (!abiSplits) {
            ndk {
                abiFilters += listOf("arm64-v8a", "x86_64")
            }
        }

        // Which commit this build is, for "a newer version is available"
        // (net/UpdateCheck.kt): the phone compares it with the name of the
        // APK on the client-latest release, jarvis-client-<first 7>.apk
        // (.github/workflows/jarvis-client.yml). CI's own GITHUB_SHA first -
        // it is the commit that release step names - and git otherwise.
        // "unknown" if neither answers, and the phone then says it cannot
        // compare rather than guessing.
        buildConfigField("String", "GIT_SHA", "\"${gitSha()}\"")
        // When that commit was made, in seconds. A release published before
        // it is older than this build, not newer. 0 when unknown.
        buildConfigField("long", "GIT_COMMIT_TIME", "${gitCommitTime()}L")
        // Every /api/ address this app can call. Sent to the PC after each
        // connection so it can say if it is older than this phone
        // (net/VersionMatch.kt). Read from the sources, so it is never a list
        // somebody has to remember to update.
        buildConfigField(
            "String[]",
            "PHONE_ROUTES",
            phoneRoutes().joinToString(", ", "new String[]{", "}") { "\"$it\"" },
        )
    }

    // The shared debug key, at keystore/debug.keystore - written there by CI from
    // the DEBUG_KEYSTORE_B64 secret, never committed (keystore/README.md). Without it AGP mints
    // ~/.android/debug.keystore per machine, and a CI runner is a fresh machine
    // every run - so each build was signed with a different certificate and
    // `adb install -r` over the previous one failed with
    // INSTALL_FAILED_UPDATE_INCOMPATIBLE. The only way through was `adb uninstall`,
    // which wipes the pairing secret, the auth token, the device id and anything
    // still queued offline.
    //
    // Guarded on existence rather than assumed: a checkout of this module alone,
    // without the repository around it, falls back to AGP's generated key and still
    // builds. EXCEPT a release build in CI: see verifyReleaseSigningKey below,
    // which stops it rather than let it quietly sign with a throwaway key.
    signingConfigs {
        getByName("debug") {
            val shared = rootProject.file("../keystore/debug.keystore")
            if (shared.exists()) {
                storeFile = shared
                storePassword = "android"
                keyAlias = "androiddebugkey"
                keyPassword = "android"
            }
        }
    }

    splits {
        abi {
            isEnable = abiSplits
            if (abiSplits) {
                reset()
                include("arm64-v8a", "x86_64")
                isUniversalApk = false
            }
        }
    }

    buildTypes {
        debug { isMinifyEnabled = false }
        release {
            // On, finally. The blocker recorded here for months was "this needs
            // the kotlinx-serialization keep rules" — and the library has
            // shipped them since 1.5: kotlinx-serialization-core 1.7.3, the
            // exact version declared below, carries
            // META-INF/com.android.tools/r8/kotlinx-serialization-r8.pro, and
            // OkHttp 4.12.0 carries META-INF/proguard/okhttp3.pro. R8 consumes
            // both without being asked. Checked by unzipping the artifacts, not
            // by reading about them.
            //
            // This mattered more than a smaller APK, and it is now settled:
            // the workflow publishes THIS build, not the debug one. It gates
            // on an emulator actually installing and starting the shrunk APK
            // before the release is cut, so a shrinker fault cannot ship
            // green. A debuggable build would have ART's optimisations off and
            // every class interpreted — app and libraries alike, including the
            // reactor's frame loop — and would leave `adb shell run-as` open
            // on the data directory, where hardware Keystore binding stops a
            // key being EXTRACTED but not USED by anything running as the app.
            //
            // (This paragraph used to assert the published artifact WAS the
            // debug one. That stopped being true when the release gate landed,
            // and an audit caught the comment still arguing for a decision
            // already made — which would leave a reader thinking the shipped
            // APK is debuggable when it is not.)
            //
            // Signed with the same shared debug key as the debug build, so
            // `adb install -r` over an existing install still works: the
            // certificate is what has to match, not the build type.
            //
            // THE TRIPWIRE ON THAT KEY, recorded here because this is where
            // someone will be standing when it matters. Android decides
            // whether an APK may replace an installed app by CERTIFICATE, and
            // a same-signature update inherits the existing data directory and
            // the Keystore alias - so anyone holding this key can build an app
            // the phone accepts as an update to this one and simply ask the
            // Keystore to decrypt the pairing token. No root, no `run-as`.
            //
            // That door was open once: the first shared key WAS committed
            // here, in a repository that was public. It was replaced on
            // 2026-09-19 and removed from history. The key now lives only in
            // the DEBUG_KEYSTORE_B64 repository secret, and CI writes it to
            // keystore/debug.keystore for the build (see keystore/README.md).
            // Never commit it again. The replacement cost one uninstall and a
            // re-pair on the phone, because the new certificate did not match
            // the installed one - which is what any future rotation costs too.
            isMinifyEnabled = true
            isShrinkResources = true
            signingConfig = signingConfigs.getByName("debug")
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
    }

    testOptions {
        unitTests {
            // The pattern engine is pure maths over androidx Color, but a stray
            // android.* call in a transitive would otherwise throw "not mocked"
            // rather than returning something the test can assert on.
            isReturnDefaultValues = true
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = true
        // ICloseService: the one-method door to the Shizuku helper process.
        aidl = true
    }

    packaging {
        // Two libraries each carry these licence copies at the same path, and
        // an APK holds only one file per path. They used to be EXCLUDED,
        // which left the APK with no copy at all; now the first one is kept.
        // The full notices (every library, with the Apache text) are in
        // assets/licenses/NOTICES.txt, shown under FAQ -> About.
        resources { pickFirsts += "/META-INF/{AL2.0,LGPL2.1}" }
        // Compressed in the APK and unpacked at install, rather than stored
        // uncompressed: ONNX Runtime's library is ~15 MB per ABI raw and
        // ~7 MB compressed, and a sideloaded APK's download size is the one
        // the owner waits for.
        //
        // 16 KB page sizes (Android 15+). "Checked" above used to mean a
        // one-off reading, with nothing keeping it true. Measured again on
        // 2026-10-09 over the ten libraries this actually packages: every
        // PT_LOAD of every one of them has p_align = 16384, so they load on a
        // 16 KB device, and `tools/check_apk_16kb.py` now says so on every CI
        // run. Note which half of "16 KB alignment" that is: the ELF's own
        // p_align is what decides whether the library loads, and it is
        // unchanged by this setting. The zip-entry alignment `zipalign -P 16`
        // checks only matters for libraries stored UNCOMPRESSED
        // (`extractNativeLibs="false"`), which is not what this line does -
        // useLegacyPackaging = true means extractNativeLibs="true", so the
        // .so files are unpacked at install and no zip offset is load-bearing.
        jniLibs { useLegacyPackaging = true }
    }
}

// A RELEASE build in CI without the shared key fails, instead of quietly
// signing with a key this machine just made (security audit H1). That quiet
// fallback is exactly what happened: from 19 Sep 2026 the smoke job rebuilt
// the release APK on a machine with no key restored, and every published
// build carried a different throwaway certificate, so none would install
// over the one before it without an uninstall that wipes the pairing.
//
// Only release, only CI. Debug builds (the unit tests, the emulator tests)
// still fall back to a generated key, because nothing signed that way is
// published, and a local release build outside CI still works for anyone
// building the module on its own. GitHub Actions sets CI=true on every run.
//
// Checked when the task RUNS, not while Gradle reads this file, so an
// `assembleDebug` in a job without the key is not stopped by it. The values
// are captured as a File and a Provider, which the configuration cache
// (gradle.properties) can store.
val releaseKeyFile = rootProject.file("../keystore/debug.keystore")
val onCi = providers.environmentVariable("CI")
val verifyReleaseSigningKey = tasks.register("verifyReleaseSigningKey") {
    val keyFile = releaseKeyFile
    val ci = onCi
    doLast {
        if (ci.orNull.equals("true", ignoreCase = true) && !keyFile.exists()) {
            throw GradleException(
                "The shared signing key is missing at ${keyFile.path}, and this is a " +
                    "release build in CI. Stopping on purpose: without it the build tools " +
                    "would sign with a throwaway key, and the phone would refuse to install " +
                    "the APK over the copy it already has. Restore the key from the " +
                    "DEBUG_KEYSTORE_B64 secret first (see keystore/README.md).",
            )
        }
    }
}
// configureEach, not named(): AGP registers preReleaseBuild later than this
// line runs, and configureEach also reaches tasks registered afterwards.
tasks.configureEach {
    if (name == "preReleaseBuild") dependsOn(verifyReleaseSigningKey)
}

dependencies {
    // NOT the 2026.08.00 the brief pins. That BOM resolves Compose 1.12.0,
    // whose every artifact declares minCompileSdk 37, and CheckAarMetadata
    // enforces that as a hard error. §3 also forbids compiling against 37
    // because it is Beta, so the two requirements cannot both be met.
    //
    // Surveying the BOMs by the minCompileSdk in their own AAR metadata:
    // 1.12.x needs 37, everything from 1.11.3 back to 1.9.1 needs 35. Compose
    // never required 36, so 2026.06.00 is the newest BOM usable here.
    //
    // The brief gives a reason for compileSdk 36 and none for this particular
    // BOM, so the BOM is the constraint that yields.
    implementation(platform("androidx.compose:compose-bom:2026.06.00"))

    implementation("androidx.core:core-ktx:1.15.0")
    // The phone's own quiet "Coming up" nudge (PR-S2): periodic, inexact work -
    // NOT an exact alarm. work-runtime-ktx 2.7.1 is the version in the local cache.
    implementation("androidx.work:work-runtime-ktx:2.7.1")
    // 1.1.1 is what this PC's cache carries (WorkManager 2.7.1 asks for 1.0.0,
    // which the offline build does not have; 1.1.1 is backward-compatible).
    implementation("androidx.startup:startup-runtime:1.1.1")
    // 1.12.4, not 1.9.3. androidx.activity is not managed by the Compose BOM, so
    // that pin was real rather than decorative: resolving the graph in CI shows
    // core-ktx and lifecycle floating up to 1.16.0 and 2.9.4 on their own, while
    // activity stayed at a November 2024 release hosting a 2026 Compose runtime
    // under targetSdk 36 — where edge-to-edge enforcement changed and
    // MainActivity calls enableEdgeToEdge(). 1.12.4 is the last patch of the
    // generation contemporaneous with Compose 1.11.3; 1.13.0 is stable but newer
    // than the BOM, and 1.14.x is alpha.
    implementation("androidx.activity:activity-compose:1.12.4")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")

    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.material3:material3")
    // Used directly (LazyColumn, background, KeyboardOptions) rather than relied on
    // as a material3 transitive.
    implementation("androidx.compose.foundation:foundation")

    // The home-screen approval widget. 1.1.1, not a newer release: it is the
    // exact version the retired jarvis-android/ module already compiled
    // successfully against (compileSdk 35, Compose BOM 2024.10.01) - the only
    // real precedent for this dependency working anywhere in this monorepo,
    // and this project has no local build to verify a different choice
    // against. compileSdk 36 here is a ceiling raised from that module's 35,
    // never lowered, so its own minCompileSdk requirement is still satisfied.
    implementation("androidx.glance:glance-appwidget:1.1.1")
    implementation("androidx.glance:glance:1.1.1")

    // The serialization compiler plugin is applied in build.gradle.kts but no
    // runtime was declared, so the first @Serializable anyone wrote would have
    // failed to resolve rather than working. Step 2's event models need it.
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.7.3")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")

    // The transport. OkHttp rather than Ktor because the SSE stream wants a
    // socket held open for an hour with no read timeout, and chat wants a
    // chunked body cancelled mid-flight to interrupt generation - both are
    // one-liners here.
    // A fingerprint instead of a tap for irreversible and outbound decisions -
    // the one item on the brief's list a browser genuinely cannot do.
    implementation("androidx.biometric:biometric:1.1.0")
    // Not used directly - this app has no fragments of its own and is pure
    // Compose. It is here to raise a floor that biometric:1.1.0 sets too low:
    // it depends on androidx.fragment 1.2.5, and `registerForActivityResult`
    // needs 1.3.0 or newer. Gradle takes the highest, so declaring the minimum
    // is all this does.
    //
    // Found by building the release variant for the first time. The check is
    // `InvalidFragmentVersionForActivityResult`, and it is fatal only under
    // lintVitalRelease - which runs on release builds and nothing else - so it
    // had never run at all. That is the whole argument for building this
    // variant in CI: the failure was latent, not new.
    //
    // It is also not merely a lint nag. MainActivity registers two permission
    // contracts at construction, and BiometricPrompt - the gate that rule 4
    // leans on for irreversible approvals - drives a fragment internally.
    implementation("androidx.fragment:fragment:1.3.0")

    // "Close apps" (the owner, 2026-12-31): Shizuku's app library, Apache-2.0.
    implementation("dev.rikka.shizuku:api:13.1.5")
    implementation("dev.rikka.shizuku:provider:13.1.5")

    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.squareup.okio:okio:3.6.0")

    // Runs the "hey Atlas" spotter (voice/OrtWakeModels.kt) on the phone.
    // Microsoft's official build, from Maven Central. PINNED to 1.22.0 and
    // not to be bumped without unzipping the new AAR first: 1.30.0's
    // AndroidManifest adds INTERNET, ACCESS_NETWORK_STATE and a
    // TelemetryInitializer content provider that starts at app launch, with
    // an HTTP client under ai.onnxruntime.telemetry - a phone-home this app
    // must not carry. 1.22.0, 1.24.3, 1.26.0 and 1.28.0 have none of it
    // (checked 2026-09-23); 1.22.0 is also the smallest (6.5 MB arm64).
    // Its AAR ships no R8 rules; proguard-rules.pro keeps ai.onnxruntime.
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.22.0")

    // Google's LiteRT-LM (Apache-2.0), for `.litertlm` models such as Gemma
    // 4 E2B on the Local AI screen (localai/LiteRtEngine.kt; the owner's
    // pick of 2026-12-18, option 3). PINNED to 0.20.1, the newest release
    // published on Maven (Google tagged v0.20.2 on GitHub but published only up
    // to 0.20.1; CI could not find 0.20.2, 2026-12-19). The Kotlin API is the
    // same in both tags: v0.20.1..v0.20.2 changes only C and Metal files. Before any bump, unzip the AAR and
    // check its AndroidManifest adds no permission, provider or telemetry,
    // the same rule as ONNX Runtime above.
    implementation("com.google.ai.edge.litertlm:litertlm-android:0.20.1")

    // Tesseract4Android (Apache-2.0): reads the words in the phone's own
    // screenshots, on the phone (screenshots/ScreenshotReader.kt, 2026-12-27).
    // No Google service and no network code; its English reading data is in
    // assets/tessdata. The single-threaded build, from JitPack (settings file).
    implementation("cz.adaptech.tesseract4android:tesseract4android:4.9.0")

    // Scanning the pairing QR code on the PC (docs/PAIRING-DESIGN.md §8.3,
    // ui/screens/QrScanScreen.kt). CameraX (Apache-2.0) shows the camera
    // and hands over frames; it does not need Google Play Services. 1.4.2,
    // a stable release of 2025 - picked so its compileSdk floor sits under
    // this app's 36; NOT checked here (Google's Maven is blocked in the dev
    // container), so CI's first build is the check. camera-core comes with
    // camera-camera2.
    implementation("androidx.camera:camera-camera2:1.4.2")
    implementation("androidx.camera:camera-lifecycle:1.4.2")
    implementation("androidx.camera:camera-view:1.4.2")
    // ZXing's core library (Apache-2.0), plain Java, from Maven Central:
    // finds the QR code in a camera frame, on the phone, with nothing
    // online. Not ML Kit (closed, Google's terms) and not
    // zxing-android-embedded (the old camera API, no longer developed).
    implementation("com.google.zxing:core:3.5.3")

    // APPLE-WATCH-BRIDGE: writes readings into Android's health data store.
    implementation("androidx.health.connect:connect-client:1.1.0")

    testImplementation("junit:junit:4.13.2")

    // ONNX Runtime for a desktop JVM, TEST ONLY, the same 1.22.0 as the phone's
    // (2026-12-14). MoonshineSpeechTest runs the phone's port of Moonshine's
    // decoding loop (offline/speech/MoonshineSpeech.kt) for real, on stand-in
    // models and, when MOONSHINE_DIR names its files, on the real model (the app
    // downloads those on a tap since 2026-12-19), instead of trusting it until a phone is
    // in hand. The Android AAR above carries the same ai.onnxruntime classes
    // but only Android's native library; this jar adds the desktop one. Checked
    // with both on one classpath (the AAR's classes.jar first) before pushing.
    // Never in the APK: test dependencies are not packaged. About 139 MB, one
    // download per cold Gradle cache.
    testImplementation("com.microsoft.onnxruntime:onnxruntime:1.22.0")

    // The REAL org.json, for the JVM tests. `testOptions.unitTests
    // isReturnDefaultValues = true` (below) makes every method in android.jar's
    // stub return null/0 instead of throwing "not mocked". That is right for a
    // stray android.* call in a transitive, and wrong for org.json, which this
    // app really does parse with: on a device org.json is a real
    // implementation, on the JVM it was the stub, so JSONObject.opt* and
    // JSONArray.length() answered null and the three contract suites read every
    // reply as empty - eight of them failed for exactly that reason on the
    // first JVM run (2026-11-15). Same lineage as Android's, test-only, and it
    // wins over the stub because AGP puts the mockable android.jar last.
    testImplementation("org.json:json:20240303")

    // Deliberately just enough to launch the activity and read its lifecycle
    // state. No Compose test rule: the reactor runs an unbounded
    // withFrameNanos loop, and Compose's test clock treats a running animation
    // as "not idle", so a ComposeTestRule would sit waiting for a face that is
    // never going to stop. ActivityScenario has no such coupling.
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test:core-ktx:1.6.1")
    androidTestImplementation("androidx.test:runner:1.6.2")

    // A server that answers, for the contract tests. Pinned to the same 4.12.0
    // as OkHttp itself: MockWebServer 5.x replaced MockResponse's setters with
    // a builder, so the version is load-bearing, not incidental.
    //
    // testImplementation, not androidTestImplementation, since 2026-11-15. The
    // three API-contract suites (ApiContractTest, EventStreamContractTest,
    // PicturesConfirmContractTest) used to need the emulator because JarvisApi
    // took ClientSettings and TokenStore directly, and both want an Android
    // Context. JarvisApi now takes two one-method interfaces instead -
    // HostSource and TokenSource, which those two classes implement - so the
    // suites run on the JVM against ContractFakes.
    //
    // That is the point of the move, not a tidy-up: the JVM suites run in the
    // required `phone-unit-tests` job, which always runs, while the emulator
    // job (smoke, in `Atlas client`) is path-filtered and can sit "Expected"
    // forever on a pull request that does not touch the phone. A contract
    // break now fails a check that is required to merge.
    testImplementation("com.squareup.okhttp3:mockwebserver:4.12.0")
}
