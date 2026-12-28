package com.jarvis.client.car

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.BluetoothStatusCodes
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanResult
import android.content.Context
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeoutOrNull
import java.util.UUID

/**
 * The Bluetooth Low Energy link to the plug. It connects when asked, sends only
 * what [CarObd.ALLOWED] names, and disconnects: nothing is read in the
 * background. The caller has already checked the Bluetooth permission.
 */
@SuppressLint("MissingPermission")
object CarLink {

    data class Plug(val address: String, val name: String)

    private val oneAtATime = Mutex()

    /** Plugs in range that have a name, for the owner to pick from. */
    suspend fun find(context: Context, millis: Long = 8_000): List<Plug> {
        val scanner = context.getSystemService(BluetoothManager::class.java)
            ?.adapter?.bluetoothLeScanner ?: return emptyList()
        val found = LinkedHashMap<String, Plug>()
        val seen = object : ScanCallback() {
            override fun onScanResult(callbackType: Int, result: ScanResult) {
                val name = result.scanRecord?.deviceName ?: result.device.name ?: return
                found[result.device.address] = Plug(result.device.address, name)
            }
        }
        scanner.startScan(seen)
        try {
            delay(millis)
        } finally {
            runCatching { scanner.stopScan(seen) }
        }
        return found.values.toList()
    }

    /**
     * Connects to [address], runs [talk] with a "send one command" function,
     * and always disconnects. Null when the plug could not be reached.
     */
    suspend fun <T> visit(
        context: Context,
        address: String,
        stillOn: () -> Boolean,
        talk: suspend (suspend (String) -> String?) -> T,
    ): T? = oneAtATime.withLock {
        val adapter = context.getSystemService(BluetoothManager::class.java)?.adapter
        if (adapter == null || !adapter.isEnabled) return@withLock null
        val session = Session()
        val gatt = adapter.getRemoteDevice(address).connectGatt(context, false, session, BluetoothDevice.TRANSPORT_LE)
            ?: return@withLock null
        try {
            if (withTimeoutOrNull(15_000) { session.ready.await() } != true) return@withLock null
            talk { command ->
                require(command in CarObd.ALLOWED) { "not a read-only command: $command" }
                if (stillOn()) session.ask(gatt, command) else null
            }
        } finally {
            gatt.disconnect()
            gatt.close()
        }
    }

    private class Session : BluetoothGattCallback() {
        val ready = CompletableDeferred<Boolean>()
        private var write: BluetoothGattCharacteristic? = null
        private val heard = StringBuilder()

        @Volatile private var reply: CompletableDeferred<String?>? = null

        override fun onConnectionStateChange(gatt: BluetoothGatt, status: Int, newState: Int) {
            if (newState == BluetoothProfile.STATE_CONNECTED) {
                gatt.discoverServices()
            } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                ready.complete(false)
                reply?.complete(null)
            }
        }

        override fun onServicesDiscovered(gatt: BluetoothGatt, status: Int) {
            // These plugs offer one "serial port" service: one characteristic
            // that sends to the phone and one that takes writes (often one and
            // the same). Picked by what they can do, not by a maker's number.
            for (service in gatt.services) {
                val notify = service.characteristics.firstOrNull {
                    it.properties and BluetoothGattCharacteristic.PROPERTY_NOTIFY != 0
                } ?: continue
                val writer = service.characteristics.firstOrNull {
                    it.properties and (
                        BluetoothGattCharacteristic.PROPERTY_WRITE or
                            BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE
                        ) != 0
                } ?: continue
                val config = notify.getDescriptor(CLIENT_CONFIG) ?: continue
                write = writer
                gatt.setCharacteristicNotification(notify, true)
                gatt.writeDescriptor(config, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE)
                return
            }
            ready.complete(false)
        }

        override fun onDescriptorWrite(gatt: BluetoothGatt, descriptor: BluetoothGattDescriptor, status: Int) {
            ready.complete(status == BluetoothGatt.GATT_SUCCESS)
        }

        override fun onCharacteristicChanged(
            gatt: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic,
            value: ByteArray,
        ) {
            synchronized(heard) {
                heard.append(value.toString(Charsets.US_ASCII))
                // The plug ends every reply with ">".
                if (heard.contains('>')) {
                    reply?.complete(heard.toString())
                    heard.setLength(0)
                }
            }
        }

        suspend fun ask(gatt: BluetoothGatt, command: String): String? {
            val target = write ?: return null
            val waiting = CompletableDeferred<String?>()
            synchronized(heard) { heard.setLength(0) }
            reply = waiting
            val type = if (target.properties and BluetoothGattCharacteristic.PROPERTY_WRITE != 0) {
                BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT
            } else {
                BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE
            }
            val sent = gatt.writeCharacteristic(target, "$command\r".toByteArray(Charsets.US_ASCII), type)
            if (sent != BluetoothStatusCodes.SUCCESS) return null
            return withTimeoutOrNull(5_000) { waiting.await() }
        }
    }

    private val CLIENT_CONFIG: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
}
