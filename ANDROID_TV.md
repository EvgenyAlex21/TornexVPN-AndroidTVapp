# Tornex VPN for Android TV

This is the Android TV build of Tornex VPN, maintained as a separate product flavor in the Android project. The existing mobile build remains the default user experience and keeps its original application ID.

## Shared functionality

The TV flavor reuses the same Kotlin application, encrypted profile storage, subscription manager, routing configuration, diagnostics, libbox runtime, and Android `VpnService` implementation as the mobile flavor. The native engine is packaged for ARM 32-bit, ARM 64-bit, x86 32-bit, and x86 64-bit. The TV build has a separate package suffix (`.tv`) so it can be installed alongside the phone/tablet app.

The TV variant is not a second VPN engine and does not use the Windows desktop runtime.

## Platform compatibility boundaries

| TV platform | Expected compatibility |
|---|---|
| Android TV / Google TV, API 26+ | Target platform; ARM32, ARM64, x86 and x86_64 are packaged |
| AOSP Android TV boxes, API 26+ | Target platform when the device exposes Android `VpnService` and one of the packaged ABIs; TV mode is detected even if Leanback is absent |
| Amazon Fire OS 7+ | Android-based; expected to run, but requires Fire TV hardware tests and Amazon-specific distribution |
| Amazon Fire OS 6 and older | Not supported by the current `minSdk 26` |
| Samsung Tizen | Not an Android APK platform; requires a separate Tizen client |
| LG webOS | Not an Android APK platform; requires a separate webOS client |
| Hisense / Toshiba VIDAA | Not an Android APK platform; requires a VIDAA-specific client or hosted web app |
| Roku OS | Not an Android APK platform; requires a separate Roku channel/client |
| Amazon Vega OS | Not an Android APK platform; requires a separate Vega client |

A TV brand is not enough to determine compatibility. Different models from the same manufacturer can ship with different operating systems, API levels, chip architectures, and firmware VPN restrictions. The exact model and OS version must be checked before declaring that model certified.

## TV-specific behavior

- Adds the Android TV Leanback launcher category and a dedicated 320x180 home-screen banner.
- Adds the Leanback launcher category without hard-filtering non-Leanback Android TV boxes, and marks TV-absent hardware (touchscreen, camera, telephony, NFC, GPS, microphone, sensors, portrait display, and Wi-Fi) as optional.
- Adds visible focus outlines to Tornex's custom clickable cards, buttons, and navigation items.
- Enlarges the main action buttons and the side navigation rail when Leanback is detected.
- Keeps the same five app sections: Home, Servers, Store, Routing, and Settings.
- Uses the image document picker to import a QR code from PNG/JPG/WebP on TV. Phones and tablets retain the Google Play Services live QR scanner.
- Detects television UI mode, Leanback, or a touchless Android device, so generic Android boxes without the Leanback feature still use TV sizing and navigation.
- Lists apps that publish either the normal Android Launcher or the Leanback Launcher category in per-app routing.

The existing wide-screen navigation already switches to a side rail in landscape mode. This is used on TV devices, while the mobile layout remains unchanged.

## Build

Requirements: Python 3, JDK 17, Android SDK Platform 36, and Gradle 8.13. The TV build bundles four sing-box native ABIs: `arm64-v8a`, `armeabi-v7a`, `x86`, and `x86_64`.

The repository currently excludes `gradle-wrapper.jar` via `.gitignore`, so the checked-in `gradlew` scripts cannot start until the wrapper JAR is generated locally. First rebuild the native engine for all supported ABIs:

```bash
python3 tools/fetch_libbox.py --version 1.14.6 --abis arm64-v8a armeabi-v7a x86 x86_64
gradle wrapper --gradle-version 8.13
```

Then build on Linux/macOS:

```bash
./gradlew testTvDebugUnitTest assembleTvDebug
```

On Windows:

```bat
gradlew.bat testTvDebugUnitTest assembleTvDebug
```

The TV build creates ABI-specific APKs in:

```text
app/build/outputs/apk/tv/debug/
```

Gradle generates one APK for each supported CPU architecture (ARM64, ARM32, x86_64, x86). Install only the APK matching the TV/box CPU architecture; do not combine all four APKs. The CI checks that the four splits exist and verifies native ELF and APK ZIP alignment for 16 KB page-size devices.

For Google Play, use an Android App Bundle rather than uploading the ABI-split APKs. Google Play requires AAB for TV apps and, from August 1, 2026, 32-bit + 64-bit support and 16 KB page-size compliance. A release upload key/signing configuration and store approval are still required before publication.

The TV package is `app.tornex.vpn.tv`; the mobile package remains `app.tornex.vpn`. The app supports Android TV/Google TV and Android-based TV boxes using one of the packaged ABIs. Devices running Samsung Tizen, LG webOS, Amazon Vega OS, or another non-Android OS cannot install an Android APK; those platforms need separate native clients or an Android TV stick/box. Minimum supported Android API remains 26 (Android 8.0). In Android Studio, select `tvDebug` for TV or `mobileDebug` for phones/tablets. The matching command for the mobile debug APK is `gradle assembleMobileDebug`.

## Test on a real TV device

Before publishing, verify at minimum:

1. Install and launch from the Android TV home screen.
2. Navigate every page with D-pad Up/Down/Left/Right, OK, and Back.
3. Confirm that focus is visible and never gets trapped in a dialog or list.
4. Import a server via text/file and a QR image.
5. Connect, disconnect, pause/resume, reconnect, and confirm internet access through the tunnel.
6. Verify subscriptions, routing, logs, statistics, backup/restore, and settings.
7. Test on Google TV, at least one AOSP/third-party Android TV device, one 32-bit ARM TV/box, and one x86/x86_64 Android TV device where available. Also test a device without Google Play services.

The CI verifies all four native ABI entries and checks 16 KB ELF segment alignment plus APK zip alignment. A successful APK build is not proof of end-to-end VPN connectivity. Android's system VPN consent, foreground-service policy, OEM background restrictions, and the actual TV device's network stack must be tested on hardware.

## Current limitations / work remaining

This is the first TV adaptation pass, not a claim of 100% verified TV parity. Some pre-existing screens use standard Material controls and still require a full remote-navigation audit. The CI build verifies compilation and creates an APK; it does not prove that every remote-control path or VPN connection works on every OEM. Text entry may depend on the TV's on-screen keyboard or an external input device. The QR image path depends on the system document picker exposing the selected image.

The Android TV build has not yet been certified on physical devices. Complete the test checklist above before distributing it.
