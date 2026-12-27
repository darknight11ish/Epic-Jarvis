package com.jarvis.client.cloud

import com.jarvis.client.offline.PhoneOffline
import com.jarvis.client.offline.PhoneOfflineAndroid
import okhttp3.CookieJar
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * The one network call of the free cloud backup ([PhoneCloudBackup]): a POST
 * of [CloudRequest.body] to [CloudRoute.url] with the owner's key for THAT
 * service as the bearer.
 *
 * The key reaches no other host (CLAUDE.md rule 3): the address is a constant
 * of the route, redirects are never followed, and a network interceptor drops
 * any request whose host or scheme is not the route's own before it is sent.
 * It takes a [CloudPermit], which only the one check can make.
 *
 * No cookies, no cache, no retries, nothing logged, and none of Atlas's own
 * headers: the pairing token and the client header are for the PC alone.
 */
class PhoneCloudClient(private val keys: CloudKeyStore) {

    private val http: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(45, TimeUnit.SECONDS)
            .callTimeout(60, TimeUnit.SECONDS)
            .followRedirects(false)
            .followSslRedirects(false)
            .retryOnConnectionFailure(false)
            .cookieJar(CookieJar.NO_COOKIES)
            .cache(null)
            .addNetworkInterceptor(ownHostOnly)
            // The phone's Offline switch (offline/PhoneOffline.kt): no "allow once" for the cloud.
            // Before DNS and the connection, so a refused request never connects.
            .addInterceptor(PhoneOfflineAndroid.guard(PhoneOffline.Use.CLOUD))
            .addNetworkInterceptor(PhoneOfflineAndroid.guard(PhoneOffline.Use.CLOUD))
            .build()
    }

    private val ownHostOnly = Interceptor { chain ->
        val url = chain.request().url
        val route = CloudRoutes.ALL.firstOrNull { it.host == url.host }
        if (url.scheme != "https" || route == null || !CloudNever.allowed(route)) {
            throw IOException("refused: not a free cloud service's own address")
        }
        chain.proceed(chain.request())
    }

    suspend fun send(permit: CloudPermit): CloudOutcome = withContext(Dispatchers.IO) {
        val route = permit.route
        val question = permit.question
        if (!CloudNever.allowed(route)) return@withContext CloudOutcome.Failed("not allowed")
        val key = keys.key(route.id) ?: return@withContext CloudOutcome.KeyRefused
        val request = Request.Builder()
            .url(route.url)
            .header("Authorization", "Bearer $key")
            .header("Content-Type", "application/json")
            .post(CloudRequest.body(route, question).toRequestBody(JSON))
            .build()
        runCatching {
            http.newCall(request).execute().use { r ->
                when {
                    r.code == 401 || r.code == 403 -> CloudOutcome.KeyRefused
                    r.code == 429 -> CloudOutcome.TooMany
                    !r.isSuccessful -> CloudOutcome.Failed("HTTP ${r.code}")
                    else -> CloudRequest.parse(r.body?.string().orEmpty())
                        ?.let { CloudOutcome.Answered(it) }
                        ?: CloudOutcome.Failed("no answer in the reply")
                }
            }
        }.getOrElse { CloudOutcome.Failed(it.javaClass.simpleName) }
    }

    companion object {
        private val JSON = "application/json; charset=utf-8".toMediaType()
    }
}
