# libbox.aar

Native sing-box core (libbox) used through reflection by `LibboxRuntimeInitializer` / `LibboxCommandRuntime`.

* Source: official sing-box **v1.14.6** Android release (SFA APKs).
* Supported Android CPU architectures: **arm64-v8a, armeabi-v7a, x86, x86_64**. The TV APK must include both 32-bit and 64-bit variants.
* The generated AAR contains the Java API once in `classes.jar` and one native `libbox.so` for each selected ABI.
* Rebuild all TV ABIs with:
  `python3 tools/fetch_libbox.py --version 1.14.6 --abis arm64-v8a armeabi-v7a x86 x86_64`
* Verified upstream SFA APK SHA-256 values for sing-box v1.14.6:
  * arm64-v8a: `8b4d39ac747e86ad88b0f45db299e2cff289dfa9b3ba66e16c612b63b0838f16`
  * armeabi-v7a: `899b6f3fd99452a118c4a85a612f7a79852468f52604edfd877edc40f228d69f`
  * x86: `9b2bba433d095eec7d01d81dfa1414471525977d8ea37242cf554ff596bcc41f`
  * x86_64: `d59cefe59463101f189e19f2335d11d8e646567e6dee525d96dfac24938d00f5`
* The ARM64 library in the previously committed AAR was 16 KB page aligned. The CI now rebuilds the AAR from the official v1.14.6 release for all four ABIs; the resulting native libraries still require validation on 16 KB page-size devices before a Play release.
* License: sing-box is GPL-3.0-or-later with the name restriction from its repository; see `THIRD_PARTY_NOTICES.md`.
  Source: https://github.com/SagerNet/sing-box
