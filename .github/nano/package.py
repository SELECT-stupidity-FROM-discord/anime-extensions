#!/usr/bin/env python3
"""Turns built extension classes into signed jars Nano can load, and keeps the repo's index.json current.

Each artifact folder is <lang>.<extension>/ with extension.jar, keiyoushi-source-info.json and AndroidManifest.xml,
as left by the nanoJar Gradle task. The manifest gets the package it was missing, the jar is signed with the repo's
key, and the index lists it. Index shape is the keiyoushi one Nano reads: signingKey + extensionList.extensions[].
"""
import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ALIAS = "nano-anime"
PASSWORD = "nano-anime"


def run(*cmd):
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"failed: {' '.join(cmd)}\n{res.stdout}{res.stderr}")
    return res.stdout


def signing_key(keystore: Path, temp_ok: bool) -> str:
    seeded = os.environ.get("NANO_ANIME_KEYSTORE", "")
    if not keystore.exists() and seeded:
        keystore.write_bytes(base64.b64decode(seeded))
    if not keystore.exists():
        if not temp_ok:
            sys.exit("no signing key: set the NANO_ANIME_KEYSTORE secret (base64 of the .jks), or pass --temp-key for a test run")
        print("::warning::signing with a throwaway key, so this repo can't be pinned")
        run("keytool", "-genkeypair", "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", "CN=nano-anime-test",
            "-alias", ALIAS, "-storepass", PASSWORD, "-keypass", PASSWORD, "-keystore", str(keystore))
    der = keystore.with_suffix(".der")
    run("keytool", "-exportcert", "-alias", ALIAS, "-storepass", PASSWORD, "-keystore", str(keystore), "-file", str(der))
    return hashlib.sha256(der.read_bytes()).hexdigest()


def build_jar(folder: Path, dest: Path, keystore: Path) -> dict:
    info = json.loads((folder / "keiyoushi-source-info.json").read_text())
    manifest = (folder / "AndroidManifest.xml").read_text()
    nsfw = re.search(r'tachiyomi\.(?:anime)?extension\.nsfw"\s+android:value="(\d)"', manifest)
    # The generated manifest has no package, which the host needs to resolve ".ExtensionGenerated".
    manifest = manifest.replace("<manifest ", f'<manifest package="{info["packageName"]}" ', 1)
    jar = dest / f"{info['packageName']}-{info['versionName']}.jar"
    shutil.copy(folder / "extension.jar", jar)
    with zipfile.ZipFile(jar, "a") as z:
        z.writestr("AndroidManifest.xml", manifest)
    run("jarsigner", "-storepass", PASSWORD, "-keystore", str(keystore), str(jar), ALIAS)
    return {
        "name": info["name"],
        "packageName": info["packageName"],
        "versionName": info["versionName"],
        "contentWarning": "CONTENT_WARNING_NSFW" if nsfw and nsfw.group(1) == "1" else "CONTENT_WARNING_SAFE",
        "sources": [{"id": str(s["id"]), "name": s["name"], "language": s["lang"], "baseUrl": s["baseUrl"]} for s in info["sources"]],
        "resources": {"jarUrl": jar.name, "iconUrl": ""},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--artifacts", required=True, type=Path)
    ap.add_argument("--repo-dir", required=True, type=Path)
    ap.add_argument("--base-url", required=True, help="where the repo is served, e.g. https://raw.githubusercontent.com/o/r/repo")
    ap.add_argument("--delete", default="[]", help='JSON list of "lang.extension" to drop from the index')
    ap.add_argument("--full", action="store_true", help="start the index from scratch")
    ap.add_argument("--name", default="Nano anime extensions")
    ap.add_argument("--temp-key", action="store_true")
    args = ap.parse_args()

    keystore = Path(tempfile.mkdtemp()) / "anime.jks"
    key = signing_key(keystore, args.temp_key)
    jars = args.repo_dir / "jars"
    icons = args.repo_dir / "icon"
    index_path = args.repo_dir / "index.json"

    index = {"signingKey": key, "name": args.name, "extensionList": {"extensions": []}}
    if index_path.exists() and not args.full:
        existing = json.loads(index_path.read_text())
        if existing.get("signingKey") == key:
            index = existing
    if args.full or not any(index["extensionList"]["extensions"]):
        shutil.rmtree(jars, ignore_errors=True)
    jars.mkdir(parents=True, exist_ok=True)
    icons.mkdir(parents=True, exist_ok=True)
    entries = index["extensionList"]["extensions"]

    def drop(pkg_suffix: str) -> None:
        for e in [e for e in entries if e["packageName"].endswith("." + pkg_suffix)]:
            entries.remove(e)
            (jars / Path(e["resources"]["jarUrl"]).name).unlink(missing_ok=True)
            (icons / f"{e['packageName']}.png").unlink(missing_ok=True)

    for gone in json.loads(args.delete):
        drop(gone)

    built = 0
    folders = sorted(p for p in args.artifacts.iterdir() if (p / "extension.jar").exists()) if args.artifacts.is_dir() else []
    for folder in folders:
        drop(folder.name)
        entry = build_jar(folder, jars, keystore)
        entry["resources"]["jarUrl"] = f"{args.base_url}/jars/{entry['resources']['jarUrl']}"
        if (folder / "icon.png").exists():
            shutil.copy(folder / "icon.png", icons / f"{entry['packageName']}.png")
            entry["resources"]["iconUrl"] = f"{args.base_url}/icon/{entry['packageName']}.png"
        entries.append(entry)
        built += 1
    entries.sort(key=lambda e: e["name"].lower())
    # Only jars the index lists stay on disk.
    listed = {Path(e["resources"]["jarUrl"]).name for e in entries}
    for jar in jars.glob("*.jar"):
        if jar.name not in listed:
            jar.unlink()
    # Only icons the index lists stay on disk.
    shown = {Path(e["resources"]["iconUrl"]).name for e in entries if e["resources"].get("iconUrl")}
    for icon in icons.glob("*.png"):
        if icon.name not in shown:
            icon.unlink()
    index_path.write_text(json.dumps(index, indent=1))
    print(f"signing key {key}\n{built} jars built, {len(entries)} listed")


if __name__ == "__main__":
    main()
