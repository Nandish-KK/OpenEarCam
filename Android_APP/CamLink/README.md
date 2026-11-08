# CamLink

Android viewer for the cheap TXW816 WiFi otoscope cameras: live video, battery, temperature,
orientation (gyro-style auto-rotate), link stats. No location / Bluetooth / nearby-devices permissions.

## Build
1. Android Studio: **File > Open** this folder. Accept the Gradle sync / "upgrade" prompts if offered.
   (If sync complains about the wrapper, let Studio use the Gradle version it suggests.)
2. Plug in the phone (USB debugging on) and press Run.

Fallback if the project will not sync: create a new project (*No Activity*, Kotlin, min SDK 26,
package `com.example.camlink`), then copy `app/src/main/AndroidManifest.xml` and the five
`.kt` files from `app/src/main/java/com/example/camlink/` over the generated ones.

## Use
1. Join the camera's WiFi in Android settings (keep mobile data on if you like; the app binds to the WiFi).
2. Open CamLink. Video should start in a second or two.
3. Buttons: Gyro on/off, View normal/circle, Info overlay on/off, Settings.

## Settings (for other camera units)
IP, control port (status/info), video port, keep-alive interval, and the three request packets as hex.
Battery/temperature offsets and the IMU layout are fixed in `Protocol.kt`.

## Notes
- targetSdk is 34 on purpose: apps targeting 37+ must request ACCESS_LOCAL_NETWORK at runtime.
- "Gyro" is really an accelerometer (gravity direction): roll only, no yaw.
- TEMP is the raw byte (unit "Celsius"). FLAG10 is status byte 10.
