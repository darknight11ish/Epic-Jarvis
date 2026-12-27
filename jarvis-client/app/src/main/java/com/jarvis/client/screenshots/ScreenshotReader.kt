package com.jarvis.client.screenshots

import android.Manifest
import android.content.ContentUris
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Paint
import android.net.Uri
import android.provider.MediaStore
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.googlecode.tesseract.android.TessBaseAPI
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.util.concurrent.TimeUnit
import kotlin.coroutines.coroutineContext

/**
 * Finds the pictures in the phone's Screenshots folder and reads the words in
 * the new ones with Tesseract, on the phone. The reading data is part of the
 * app (assets/tessdata/eng.traineddata), so nothing is downloaded.
 */
object ScreenshotReader {

    /** Pictures read before the list is saved, so a stop loses little. */
    private const val SAVE_EVERY = 10
    private const val MAX_SIDE = 3200

    enum class Access { ALL, SOME, NONE }

    fun access(context: Context): Access = when {
        granted(context, Manifest.permission.READ_MEDIA_IMAGES) -> Access.ALL
        android.os.Build.VERSION.SDK_INT >= 34 &&
            granted(context, "android.permission.READ_MEDIA_VISUAL_USER_SELECTED") -> Access.SOME
        else -> Access.NONE
    }

    private fun granted(context: Context, permission: String) =
        ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED

    fun uri(id: Long): Uri = ContentUris.withAppendedId(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, id)

    /** Every picture in a Screenshots folder that this app may see. */
    fun find(context: Context): List<Found>? {
        val cols = arrayOf(
            MediaStore.Images.Media._ID,
            MediaStore.Images.Media.DISPLAY_NAME,
            MediaStore.Images.Media.DATE_TAKEN,
            MediaStore.Images.Media.DATE_ADDED,
            MediaStore.Images.Media.SIZE,
        )
        return runCatching {
            context.contentResolver.query(
                MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
                cols,
                "${MediaStore.Images.Media.RELATIVE_PATH} LIKE ?",
                arrayOf("%Screenshots%"),
                null,
            )?.use { c ->
                buildList {
                    while (c.moveToNext()) {
                        val taken = c.getLong(2).takeIf { it > 0 } ?: (c.getLong(3) * 1000)
                        add(Found(c.getLong(0), c.getString(1).orEmpty(), taken, c.getLong(4)))
                    }
                }
            }
        }.getOrNull()
    }

    data class Progress(val done: Int, val total: Int)

    private val running = Mutex()

    /**
     * Reads the new and changed screenshots, newest first. Returns how many
     * were read, or null when nothing could be looked at (no permission, or the
     * feature is off). Cancel the calling job to stop; what is read is kept.
     */
    suspend fun readNew(context: Context, onProgress: (Progress) -> Unit = {}): Int? = withContext(Dispatchers.IO) {
        running.withLock {
            val app = context.applicationContext
            if (!ScreenshotStore.isOn(app) || access(app) == Access.NONE) return@withLock null
            val found = find(app) ?: return@withLock null
            val kept = ScreenshotStore.load(app)
            // With only some photos allowed, one that is not allowed looks gone: keep it.
            val all = access(app) == Access.ALL
            val (stay, todo) = if (all) {
                ScreenshotBook.plan(kept, found)
            } else {
                val have = kept.map { it.id }.toSet()
                kept to found.filter { it.id !in have }
            }
            val gone = kept.map { it.id }.toSet() - stay.map { it.id }.toSet()
            if (gone.isNotEmpty()) ScreenshotStore.change(app) { list -> list.filter { it.id !in gone } }
            if (todo.isEmpty()) return@withLock 0
            val api = engine(app) ?: return@withLock null
            var done = 0
            val fresh = mutableListOf<Shot>()
            try {
                for (f in todo) {
                    coroutineContext.ensureActive()
                    onProgress(Progress(done, todo.size))
                    val words = runCatching { read(app, api, f.id) }.getOrNull()
                    fresh += Shot(
                        id = f.id,
                        name = f.name,
                        takenAt = f.takenAt,
                        size = f.size,
                        words = words.orEmpty(),
                        failed = words == null,
                    )
                    done++
                    if (fresh.size >= SAVE_EVERY) flush(app, fresh)
                }
            } finally {
                flush(app, fresh)
                api.recycle()
            }
            onProgress(Progress(done, todo.size))
            done
        }
    }

    /** Adds what was just read, keeping anything changed meanwhile (a note, a collection). */
    private fun flush(context: Context, fresh: MutableList<Shot>) {
        if (fresh.isEmpty()) return
        ScreenshotStore.change(context) { list ->
            if (ScreenshotStore.isOn(context)) ScreenshotBook.merge(list, fresh) else list
        }
        fresh.clear()
    }

    private fun engine(context: Context): TessBaseAPI? = runCatching<TessBaseAPI?> {
        val dir = File(context.noBackupFilesDir, "tess")
        val data = File(dir, "tessdata/eng.traineddata")
        context.assets.open("tessdata/eng.traineddata").use { from ->
            // Copied once; again only when the app ships different reading data.
            if (!data.isFile || data.length() != from.available().toLong()) {
                data.parentFile?.mkdirs()
                val part = File(data.parentFile, data.name + ".part")
                part.outputStream().use { from.copyTo(it) }
                if (!part.renameTo(data)) {
                    data.delete()
                    part.renameTo(data)
                }
            }
        }
        val api = TessBaseAPI()
        if (api.init(dir.absolutePath, "eng")) {
            api
        } else {
            api.recycle()
            null
        }
    }.getOrNull()

    private fun read(context: Context, api: TessBaseAPI, id: Long): String? {
        val picture = load(context, id, MAX_SIDE) ?: return null
        val grey = grey(picture)
        picture.recycle()
        return try {
            api.setImage(grey)
            val text = api.getUTF8Text().orEmpty()
            api.clear()
            ScreenshotSecrets.hide(tidy(text)).take(ScreenshotBook.MAX_WORDS)
        } finally {
            grey.recycle()
        }
    }

    private fun tidy(text: String): String =
        text.lineSequence().map { it.trim() }.filter { line -> line.any(Char::isLetterOrDigit) }.joinToString("\n")

    fun load(context: Context, id: Long, maxSide: Int): Bitmap? {
        val uri = uri(id)
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
        if (bounds.outWidth <= 0) return null
        var sample = 1
        while (maxOf(bounds.outWidth, bounds.outHeight) / sample > maxSide) sample *= 2
        val opts = BitmapFactory.Options().apply {
            inSampleSize = sample
            inPreferredConfig = Bitmap.Config.ARGB_8888
        }
        return context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, opts) }
    }

    /** Grey, and turned the other way round when the screen was dark: Tesseract reads dark on light best. */
    private fun grey(picture: Bitmap): Bitmap {
        var sum = 0L
        var n = 0
        for (y in 0 until picture.height step maxOf(1, picture.height / 40)) {
            for (x in 0 until picture.width step maxOf(1, picture.width / 40)) {
                val c = picture.getPixel(x, y)
                sum += (((c shr 16) and 0xff) * 3 + ((c shr 8) and 0xff) * 6 + (c and 0xff)) / 10
                n++
            }
        }
        val dark = n > 0 && sum / n < 110
        val matrix = ColorMatrix().apply { setSaturation(0f) }
        if (dark) {
            matrix.postConcat(
                ColorMatrix(
                    floatArrayOf(
                        -1f, 0f, 0f, 0f, 255f,
                        0f, -1f, 0f, 0f, 255f,
                        0f, 0f, -1f, 0f, 255f,
                        0f, 0f, 0f, 1f, 0f,
                    ),
                ),
            )
        }
        val out = Bitmap.createBitmap(picture.width, picture.height, Bitmap.Config.ARGB_8888)
        Canvas(out).drawBitmap(picture, 0f, 0f, Paint().apply { colorFilter = ColorMatrixColorFilter(matrix) })
        return out
    }
}

/** Reads new screenshots while the phone charges, when that switch is on. */
class ScreenshotWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        ScreenshotReader.readNew(applicationContext)
        return Result.success()
    }

    companion object {
        private const val NAME = "screenshots-while-charging"

        /** Starts or stops the background reading to match the two switches. */
        fun sync(context: Context) {
            runCatching {
                val work = WorkManager.getInstance(context.applicationContext)
                if (ScreenshotStore.isOn(context) && ScreenshotStore.readWhileCharging(context)) {
                    val request = PeriodicWorkRequestBuilder<ScreenshotWorker>(6, TimeUnit.HOURS)
                        .setConstraints(
                            Constraints.Builder().setRequiresCharging(true).setRequiresBatteryNotLow(true).build(),
                        )
                        .build()
                    work.enqueueUniquePeriodicWork(NAME, ExistingPeriodicWorkPolicy.KEEP, request)
                } else {
                    work.cancelUniqueWork(NAME)
                }
            }
        }
    }
}
