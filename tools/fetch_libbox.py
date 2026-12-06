#!/usr/bin/env python3
"""Rebuild app/libs/libbox.aar from the official sing-box Android release (SFA APKs).

Packages the native libbox.so files for the requested ABIs and the shared gomobile
classes into one AAR. Works on Windows (uses d2j-dex2jar.bat) and Linux/macOS
(uses d2j-dex2jar.sh).

Requirements: Python 3, Java/JRE 11+, and network access to GitHub.
Usage:
  py -3 tools/fetch_libbox.py --version 1.14.6 --abis arm64-v8a armeabi-v7a x86 x86_64
"""

import argparse
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

DEX2JAR_URL = "https://github.com/pxb1988/dex2jar/releases/download/v2.4/dex-tools-v2.4.zip"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED_V1146 = {
    "arm64-v8a": "8b4d39ac747e86ad88b0f45db299e2cff289dfa9b3ba66e16c612b63b0838f16",
    "armeabi-v7a": "899b6f3fd99452a118c4a85a612f7a79852468f52604edfd877edc40f228d69f",
    "x86": "9b2bba433d095eec7d01d81dfa1414471525977d8ea37242cf554ff596bcc41f",
    "x86_64": "d59cefe59463101f189e19f2335d11d8e646567e6dee525d96dfac24938d00f5",
}
SUPPORTED_ABIS = tuple(EXPECTED_V1146)


def download(url: str, dest: str) -> None:
    print(f"Downloading: {url}", flush=True)
    request = urllib.request.Request(url, headers={"User-Agent": "TornexVPN-libbox-builder"})
    with urllib.request.urlopen(request, timeout=120) as response, open(dest, "wb") as output:
        shutil.copyfileobj(response, output)


def convert_dex_to_jar(dex2jar_dir: str, dex_path: str, jar_path: str) -> None:
    """Run the correct dex2jar launcher for the current host OS."""
    if os.name == "nt":
        launcher = os.path.join(dex2jar_dir, "d2j-dex2jar.bat")
        if not os.path.isfile(launcher):
            raise FileNotFoundError(f"Windows dex2jar launcher not found: {launcher}")

        # Run the batch file through cmd's CALL command. Passing a quoted .bat
        # path as the first token of `cmd /c` is parsed incorrectly by cmd.exe
        # when the path contains spaces (the previous implementation failed
        # on Windows PowerShell installations under AppData\Local\Temp).
        command = f'call "{launcher}" --force -o "{jar_path}" "{dex_path}"'
        subprocess.check_call(command, cwd=dex2jar_dir, shell=True)
    else:
        launcher = os.path.join(dex2jar_dir, "d2j-dex2jar.sh")
        if not os.path.isfile(launcher):
            raise FileNotFoundError(f"Unix dex2jar launcher not found: {launcher}")
        os.chmod(launcher, 0o755)
        subprocess.check_call([launcher, "--force", "-o", jar_path, dex_path], cwd=dex2jar_dir)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build multi-ABI libbox.aar for Tornex Android TV")
    parser.add_argument("--version", default="1.14.6", help="sing-box / SFA release version")
    parser.add_argument("--abis", nargs="+", default=list(SUPPORTED_ABIS), choices=SUPPORTED_ABIS)
    args = parser.parse_args()

    work = tempfile.mkdtemp(prefix="tornex-libbox-")
    try:
        d2j_zip = os.path.join(work, "dex-tools-v2.4.zip")
        download(DEX2JAR_URL, d2j_zip)
        with zipfile.ZipFile(d2j_zip) as archive:
            archive.extractall(work)

        d2j_dir = os.path.join(work, "dex-tools-v2.4")
        if not os.path.isdir(d2j_dir):
            raise RuntimeError("Unexpected dex2jar archive layout: dex-tools-v2.4 directory was not found")

        output_aar = os.path.join(ROOT, "app", "libs", "libbox.aar")
        os.makedirs(os.path.dirname(output_aar), exist_ok=True)
        classes_written = False

        # Create a new AAR. If any download/conversion fails, delete the partial file
        # so Gradle cannot mistake it for a complete runtime on the next build.
        try:
            with zipfile.ZipFile(output_aar, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as aar:
                for abi in args.abis:
                    apk_path = os.path.join(work, f"SFA-{args.version}-{abi}.apk")
                    apk_url = f"https://github.com/SagerNet/sing-box/releases/download/v{args.version}/SFA-{args.version}-{abi}.apk"
                    download(apk_url, apk_path)

                    digest = hashlib.sha256()
                    with open(apk_path, "rb") as apk_file:
                        for chunk in iter(lambda: apk_file.read(1024 * 1024), b""):
                            digest.update(chunk)
                    apk_sha256 = digest.hexdigest()
                    print(f"SHA-256 {abi}: {apk_sha256}", flush=True)
                    if args.version == "1.14.6" and abi in EXPECTED_V1146:
                        if apk_sha256 != EXPECTED_V1146[abi]:
                            raise RuntimeError(
                                f"SHA-256 mismatch for {abi}: expected {EXPECTED_V1146[abi]}, got {apk_sha256}"
                            )

                    with zipfile.ZipFile(apk_path) as apk:
                        native_path = f"lib/{abi}/libbox.so"
                        if native_path not in apk.namelist():
                            raise RuntimeError(f"{native_path} not found inside {apk_path}")
                        aar.writestr(f"jni/{abi}/libbox.so", apk.read(native_path))

                        if not classes_written:
                            dex_path = os.path.join(work, "classes.dex")
                            jar_path = os.path.join(work, "libbox-classes.jar")
                            if "classes.dex" not in apk.namelist():
                                raise RuntimeError(f"classes.dex not found inside {apk_path}")
                            with open(dex_path, "wb") as dex_file:
                                dex_file.write(apk.read("classes.dex"))

                            convert_dex_to_jar(d2j_dir, dex_path, jar_path)
                            buffer = io.BytesIO()
                            with zipfile.ZipFile(jar_path) as source, zipfile.ZipFile(
                                buffer, "w", zipfile.ZIP_DEFLATED
                            ) as target:
                                for name in source.namelist():
                                    keep = name.startswith(("go/", "io/nekohasekai/libbox/"))
                                    if keep and not name.startswith("go/libbox/") and not name.endswith("/"):
                                        target.writestr(name, source.read(name))
                            aar.writestr("classes.jar", buffer.getvalue())
                            classes_written = True

                aar.writestr(
                    "AndroidManifest.xml",
                    '<?xml version="1.0" encoding="utf-8"?>\n'
                    '<manifest xmlns:android="http://schemas.android.com/apk/res/android" '
                    'package="go.libbox.gojni" />\n',
                )
                aar.writestr("R.txt", "")
                aar.writestr(
                    "proguard.txt",
                    "-keep class go.** { *; }\n-keep class io.nekohasekai.libbox.** { *; }\n",
                )
        except Exception:
            if os.path.exists(output_aar):
                os.remove(output_aar)
            raise

        # Verify the finished AAR before returning success.
        required = {f"jni/{abi}/libbox.so" for abi in args.abis}
        with zipfile.ZipFile(output_aar) as aar:
            missing = required.difference(aar.namelist())
            if missing:
                raise RuntimeError(f"Generated AAR is missing entries: {sorted(missing)}")
            if "classes.jar" not in aar.namelist():
                raise RuntimeError("Generated AAR is missing classes.jar")

        final_hash = hashlib.sha256()
        with open(output_aar, "rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                final_hash.update(chunk)
        print(f"Created: {output_aar}", flush=True)
        print(f"Size: {os.path.getsize(output_aar) / (1024 * 1024):.1f} MB", flush=True)
        print(f"AAR SHA-256: {final_hash.hexdigest()}", flush=True)
        print("Included ABIs: " + ", ".join(args.abis), flush=True)
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
