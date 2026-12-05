#!/usr/bin/env python3
"""Rebuilds app/libs/libbox.aar from the official sing-box Android release (SFA APKs).

The APK ships the exact libbox JNI library plus its generated gomobile Java classes. We repackage
them as an AAR (classes.jar + jni/<abi>/libbox.so), the same shape the official client consumes.

Requirements: python3, java (JRE 11+). Network access to github.com.
Usage: python3 tools/fetch_libbox.py [--version 1.14.6] [--abis arm64-v8a armeabi-v7a x86 x86_64]
"""
import argparse, hashlib, io, os, shutil, subprocess, sys, tempfile, urllib.request, zipfile

DEX2JAR = "https://github.com/pxb1988/dex2jar/releases/download/v2.4/dex-tools-v2.4.zip"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def download(url, dest):
    print("download", url)
    with urllib.request.urlopen(url) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="1.14.6")
    ap.add_argument("--abis", nargs="+", default=["arm64-v8a", "armeabi-v7a", "x86", "x86_64"])
    args = ap.parse_args()
    work = tempfile.mkdtemp(prefix="libbox-")
    d2j_zip = os.path.join(work, "d2j.zip")
    download(DEX2JAR, d2j_zip)
    zipfile.ZipFile(d2j_zip).extractall(work)
    d2j = os.path.join(work, "dex-tools-v2.4", "d2j-dex2jar.sh")
    os.chmod(d2j, 0o755)

    classes_written = False
    out = os.path.join(ROOT, "app", "libs", "libbox.aar")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as aar:
        for abi in args.abis:
            apk = os.path.join(work, f"sfa-{abi}.apk")
            download(f"https://github.com/SagerNet/sing-box/releases/download/v{args.version}/SFA-{args.version}-{abi}.apk", apk)
            apk_sha256 = hashlib.sha256(open(apk, "rb").read()).hexdigest()
            print("sha256", abi, apk_sha256)
            expected_v1146 = {
                "arm64-v8a": "8b4d39ac747e86ad88b0f45db299e2cff289dfa9b3ba66e16c612b63b0838f16",
                "armeabi-v7a": "899b6f3fd99452a118c4a85a612f7a79852468f52604edfd877edc40f228d69f",
                "x86": "9b2bba433d095eec7d01d81dfa1414471525977d8ea37242cf554ff596bcc41f",
                "x86_64": "d59cefe59463101f189e19f2335d11d8e646567e6dee525d96dfac24938d00f5",
            }
            if args.version == "1.14.6" and abi in expected_v1146:
                if apk_sha256 != expected_v1146[abi]:
                    raise RuntimeError(f"SHA-256 mismatch for {abi}: expected {expected_v1146[abi]}, got {apk_sha256}")
            with zipfile.ZipFile(apk) as z:
                aar.writestr(f"jni/{abi}/libbox.so", z.read(f"lib/{abi}/libbox.so"))
                if not classes_written:
                    dex = os.path.join(work, "classes.dex")
                    open(dex, "wb").write(z.read("classes.dex"))
                    jar = os.path.join(work, "all.jar")
                    subprocess.check_call([d2j, "--force", "-o", jar, dex])
                    buf = io.BytesIO()
                    with zipfile.ZipFile(jar) as src, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as dst:
                        for n in src.namelist():
                            if (n.startswith("go/") or n.startswith("io/nekohasekai/libbox/")) and not n.startswith("go/libbox/") and not n.endswith("/"):
                                dst.writestr(n, src.read(n))
                    aar.writestr("classes.jar", buf.getvalue())
                    classes_written = True
        aar.writestr("AndroidManifest.xml",
                     '<?xml version="1.0" encoding="utf-8"?>\n<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="go.libbox.gojni" />\n')
        aar.writestr("R.txt", "")
        aar.writestr("proguard.txt", "-keep class go.** { *; }\n-keep class io.nekohasekai.libbox.** { *; }\n")
    print("wrote", out, os.path.getsize(out) // 1024 // 1024, "MB")
    print("sha256", hashlib.sha256(open(out, "rb").read()).hexdigest())


if __name__ == "__main__":
    sys.exit(main())
