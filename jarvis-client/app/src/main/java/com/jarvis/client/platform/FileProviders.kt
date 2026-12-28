package com.jarvis.client.platform

import androidx.core.content.FileProvider

/*
 * One class per `<provider>` in the manifest, and nothing in any of them.
 *
 * Android finds a content provider by its CLASS name, so three providers that
 * all named androidx's own `FileProvider` were one provider to it: the first
 * (the app update). A file handed over under either of the other two addresses
 * was looked up in the update's folder, and the app that was meant to open it
 * was refused. `ManifestGuardTest` holds every provider to its own name.
 */

/** The downloaded app update, handed to Android's installer (`res/xml/update_file_paths.xml`). */
class UpdateFileProvider : FileProvider()

/** The one file the PC sent, handed to a viewer app (`res/xml/send_file_paths.xml`). */
class SendFileProvider : FileProvider()

/** The picture card shared from an answer (`res/xml/card_share_paths.xml`). */
class CardFileProvider : FileProvider()
