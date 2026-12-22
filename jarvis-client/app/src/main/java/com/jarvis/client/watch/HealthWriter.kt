// APPLE-WATCH-BRIDGE (docs/APPLE-WATCH-BRIDGE.md). Delete this folder to remove it.
package com.jarvis.client.watch

import android.content.Context
import android.os.Build
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ActiveCaloriesBurnedRecord
import androidx.health.connect.client.records.DistanceRecord
import androidx.health.connect.client.records.FloorsClimbedRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.OxygenSaturationRecord
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.records.RespiratoryRateRecord
import androidx.health.connect.client.records.RestingHeartRateRecord
import androidx.health.connect.client.records.SleepSessionRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.metadata.Device
import androidx.health.connect.client.records.metadata.Metadata
import androidx.health.connect.client.time.TimeRangeFilter
import androidx.health.connect.client.units.Energy
import androidx.health.connect.client.units.Length
import androidx.health.connect.client.units.Percentage
import java.time.Instant
import kotlin.math.roundToLong
import kotlin.reflect.KClass

/**
 * Everything that touches Health Connect (Android's health data store).
 * WRITE permissions only: Atlas never reads anyone's health records.
 * Android 14 and newer, where Health Connect is part of the system.
 */
class HealthWriter(private val context: Context) {

    fun available(): Boolean = Build.VERSION.SDK_INT >= 34 &&
        HealthConnectClient.getSdkStatus(context) == HealthConnectClient.SDK_AVAILABLE

    private fun client(): HealthConnectClient = HealthConnectClient.getOrCreate(context)

    suspend fun granted(): Set<String> =
        if (available()) client().permissionController.getGrantedPermissions() else emptySet()

    /** Saves what the owner has allowed. Returns how many were written. Throws if Health Connect refuses. */
    suspend fun write(readings: List<Reading>, receivedAt: Instant): Int {
        val allowed = granted()
        val records = readings
            .filter { permissionFor(it.kind) in allowed }
            .map { record(it, receivedAt.toEpochMilli()) }
        records.chunked(500).forEach { client().insertRecords(it) }
        return records.size
    }

    /**
     * Removes the health records THIS app wrote. Android only ever lets an app
     * delete its own. Returns the kinds it was not allowed to remove.
     */
    suspend fun deleteAll(): List<Kind> {
        if (!available()) return Kind.entries
        val everything = TimeRangeFilter.between(Instant.EPOCH, Instant.now().plusSeconds(3L * 86_400))
        return Kind.entries.filter { kind ->
            runCatching { client().deleteRecords(typeFor(kind), everything) }.isFailure
        }
    }

    private fun metadata(r: Reading, version: Long): Metadata {
        val id = recordId(r)
        return when (recorderOf(r.source)) {
            Recorder.WATCH -> Metadata.autoRecorded(
                clientRecordId = id,
                clientRecordVersion = version,
                device = Device(type = Device.TYPE_WATCH, manufacturer = "Apple", model = "Watch"),
            )
            Recorder.PHONE -> Metadata.autoRecorded(
                clientRecordId = id,
                clientRecordVersion = version,
                device = Device(type = Device.TYPE_PHONE, manufacturer = "Apple", model = "iPhone"),
            )
            Recorder.UNKNOWN -> Metadata.unknownRecordingMethod(
                clientRecordId = id,
                clientRecordVersion = version,
            )
        }
    }

    private fun record(r: Reading, version: Long): Record {
        val meta = metadata(r, version)
        return when (r.kind) {
            Kind.HEART_RATE -> HeartRateRecord(
                startTime = r.start, startZoneOffset = r.offset, endTime = r.end, endZoneOffset = r.offset,
                samples = listOf(HeartRateRecord.Sample(r.start, r.value.roundToLong())), metadata = meta,
            )
            Kind.RESTING_HEART_RATE -> RestingHeartRateRecord(
                time = r.start, zoneOffset = r.offset, beatsPerMinute = r.value.roundToLong(), metadata = meta,
            )
            Kind.STEPS -> StepsRecord(
                startTime = r.start, startZoneOffset = r.offset, endTime = r.end, endZoneOffset = r.offset,
                count = r.value.toLong(), metadata = meta,
            )
            Kind.DISTANCE -> DistanceRecord(
                startTime = r.start, startZoneOffset = r.offset, endTime = r.end, endZoneOffset = r.offset,
                distance = Length.meters(r.value), metadata = meta,
            )
            Kind.ACTIVE_CALORIES -> ActiveCaloriesBurnedRecord(
                startTime = r.start, startZoneOffset = r.offset, endTime = r.end, endZoneOffset = r.offset,
                energy = Energy.kilocalories(r.value), metadata = meta,
            )
            Kind.FLOORS -> FloorsClimbedRecord(
                startTime = r.start, startZoneOffset = r.offset, endTime = r.end, endZoneOffset = r.offset,
                floors = r.value, metadata = meta,
            )
            Kind.SPO2 -> OxygenSaturationRecord(
                time = r.start, zoneOffset = r.offset, percentage = Percentage(r.value), metadata = meta,
            )
            Kind.RESPIRATORY_RATE -> RespiratoryRateRecord(
                time = r.start, zoneOffset = r.offset, rate = r.value, metadata = meta,
            )
            Kind.SLEEP -> SleepSessionRecord(
                startTime = r.start, startZoneOffset = r.offset, endTime = r.end, endZoneOffset = r.offset,
                metadata = meta,
            )
        }
    }

    companion object {
        private fun typeFor(kind: Kind): KClass<out Record> = when (kind) {
            Kind.HEART_RATE -> HeartRateRecord::class
            Kind.RESTING_HEART_RATE -> RestingHeartRateRecord::class
            Kind.STEPS -> StepsRecord::class
            Kind.DISTANCE -> DistanceRecord::class
            Kind.ACTIVE_CALORIES -> ActiveCaloriesBurnedRecord::class
            Kind.FLOORS -> FloorsClimbedRecord::class
            Kind.SPO2 -> OxygenSaturationRecord::class
            Kind.RESPIRATORY_RATE -> RespiratoryRateRecord::class
            Kind.SLEEP -> SleepSessionRecord::class
        }

        private fun permissionFor(kind: Kind): String = HealthPermission.getWritePermission(typeFor(kind))

        val permissions: Set<String> get() = Kind.entries.map { permissionFor(it) }.toSet()
    }
}
