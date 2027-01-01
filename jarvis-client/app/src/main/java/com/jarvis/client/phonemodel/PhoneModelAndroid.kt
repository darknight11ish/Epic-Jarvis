package com.jarvis.client.phonemodel

import android.content.Context
import com.jarvis.client.localai.BenchmarkAndroid
import com.jarvis.client.localai.BenchmarkResult
import com.jarvis.client.localai.ConnectedHelpSettings
import com.jarvis.client.localai.DeviceTiers
import com.jarvis.client.localai.DeviceTiersAndroid
import com.jarvis.client.localai.LocalAiModel
import com.jarvis.client.localai.LocalAiSettings
import com.jarvis.client.localai.ModelStore
import com.jarvis.client.localai.ModelStoreAndroid
import com.jarvis.client.localai.PhoneEngine
import com.jarvis.client.localai.SharedPrefsLocalAiFlags
import com.jarvis.client.modeldl.ModelDownloadAndroid
import com.jarvis.client.modeldl.ModelDownloadWords
import com.jarvis.client.modeldl.RecommendedModels
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.withContext

/**
 * The real phone behind [PhoneModelChat]: its memory and storage, its models
 * folder, the one-tap download the Local AI screen already uses, and the speed
 * test. Nothing here talks to the network itself.
 */
class PhoneModelAndroid(
    private val app: Context,
    private val speedTester: suspend (String) -> TestOutcome,
    private val turnOn: () -> Unit,
    private val isPhoneOnly: () -> Boolean,
    private val askPc: (String) -> Unit,
) : PhoneModelHost {

    private val choices = PhoneModelChoices(app)
    private fun flags() = SharedPrefsLocalAiFlags(app)

    override fun tier(): DeviceTiers.Tier = DeviceTiersAndroid.read(app)

    override fun freeBytes(): Long = ModelStoreAndroid.forApp(app).freeBytes()

    override suspend fun models(): List<LocalAiModel> = withContext(Dispatchers.IO) {
        val tier = tier()
        ModelStoreAndroid.forApp(app).list().map { it.toModel(tier) }
    }

    private fun ModelStore.StoredModel.toModel(tier: DeviceTiers.Tier) = LocalAiModel(
        name = name,
        file = file,
        bytes = bytes,
        info = info,
        quant = quant,
        quantFromName = quantFromName,
        verdict = if (PhoneEngine.isLiteRt(name)) tier.verdictForLiteRt(bytes) else tier.verdict(info),
    )

    override suspend fun history(): List<BenchmarkResult> = withContext(Dispatchers.IO) {
        BenchmarkAndroid.history(app).all()
    }

    override fun chosen(purpose: Purpose): String? = choices.get(purpose)

    override fun choose(purpose: Purpose, fileName: String) = choices.set(purpose, fileName)

    override fun localAiOn(): Boolean = LocalAiSettings(flags()).enabled

    override fun turnOnLocalAi() = turnOn()

    override fun quickAnswersOn(): Boolean = ConnectedHelpSettings(flags()).quickAnswers

    override fun phoneOnly(): Boolean = isPhoneOnly()

    override fun download(entry: RecommendedModels.Entry): Flow<DownloadNews> = flow {
        // A finished download from earlier must not be read as this one's end.
        ModelDownloadAndroid.reset()
        val before = ModelDownloadAndroid.state.value
        if (before is ModelDownloadAndroid.State.Downloading || before == ModelDownloadAndroid.State.Checking) {
            emit(DownloadNews.Failed(ModelDownloadWords.BUSY))
            return@flow
        }
        ModelDownloadAndroid.getRecommended(app, entry)
        ModelDownloadAndroid.state.collect { state ->
            when (state) {
                is ModelDownloadAndroid.State.Downloading ->
                    emit(DownloadNews.Progress(ModelDownloadWords.progressWithPace(state.copied, state.total, state.pace)))
                is ModelDownloadAndroid.State.Done -> emit(DownloadNews.Done(state.words))
                is ModelDownloadAndroid.State.Failed -> emit(DownloadNews.Failed(state.words))
                else -> Unit
            }
        }
    }

    override suspend fun speedTest(fileName: String): TestOutcome = speedTester(fileName)

    override fun sendToPc(words: String) = askPc(words)
}
