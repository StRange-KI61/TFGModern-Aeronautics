#!/usr/bin/env python3
"""Build a clean Forge game directory from verified official files and local prerequisites.

No Minecraft/Java binaries, accounts, worlds, cache, or user profile are copied.
The existing source/launcher directories are never modified.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile
import tomllib
import urllib.parse
import urllib.request
import uuid
import zipfile

ROOT = Path(__file__).resolve().parent
LOCK = json.loads((ROOT / "pack.lock.json").read_text(encoding="utf-8"))
SHA = re.compile(r"^[0-9a-f]{64}$")
DENIED_DIRS = {"saves", "world", "worlds", "backups", "backup", "cache", "caches", ".cache", "logs",
               "screenshots", "playerdata", "stats", "crash-reports", "credentials", "secrets", "private",
               ".git", ".gradle", "local", "xaero", "xaerowaypoints", "schematics"}
DENIED_FILES = {".env", "options.txt", "servers.dat", "servers.dat_old", "usercache.json", "usernamecache.json",
                "username-cache.json", "launcher_accounts.json", "launcher_profiles.json", "tlauncherprofiles.json",
                "accounts.json", "token.json", "tokens.json", "credentials.json", "secrets.json", "server.properties",
                "ops.json", "whitelist.json", "banned-ips.json", "banned-players.json"}
DENIED_SUFFIXES = {".log", ".pem", ".key", ".pfx", ".p12", ".tmp", ".bak"}
OFFICIAL_HOSTS = {"edge.forgecdn.net", "mediafilez.forgecdn.net", "media.forgecdn.net", "cdn.modrinth.com",
                  "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}

class InstallError(RuntimeError):
    pass

def digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()

def verified(path: Path, expected: str) -> bool:
    return path.is_file() and not path.is_symlink() and digest(path) == expected

def verify_file(path: Path, expected: str) -> None:
    if not SHA.fullmatch(expected) or not verified(path, expected):
        raise InstallError(f"Missing file or SHA-256 mismatch: {path.name}")

def safe_relative(text: str) -> Path:
    if "\\" in text or ":" in text or not text:
        raise InstallError("Unsafe path in manifest/archive")
    p = PurePosixPath(text)
    if p.is_absolute() or any(x in (".", "..") for x in p.parts):
        raise InstallError("Unsafe relative path in manifest/archive")
    return Path(*p.parts)

def safe_filename(text: str) -> str:
    p = safe_relative(text)
    if len(p.parts) != 1 or p.name != text:
        raise InstallError("Expected plain filename")
    return text

def allowed_override(rel: str, visuals: bool) -> bool:
    p = safe_relative(rel)
    permitted = {"config", "defaultconfigs", "kubejs", "tacz"}
    if visuals:
        permitted |= {"resourcepacks", "shaderpacks"}
    if not p.parts or p.parts[0] not in permitted:
        return False
    # The official TFG stock config can contain settings files, never local accounts,
    # worlds or saved state. Exclude user-config filenames even if present upstream.
    if any(v.lower() in DENIED_DIRS for v in p.parts[1:-1]):
        return False
    name = p.name.lower()
    return name not in DENIED_FILES and not name.startswith(".env.") and p.suffix.lower() not in DENIED_SUFFIXES

def official_url(url: str) -> str:
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in OFFICIAL_HOSTS or p.username or p.password or p.port not in (None, 443):
        raise InstallError("Disallowed download host or URL")
    return url

class OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        official_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def download(url: str, dest: Path, expected: str, maximum: int | None = None) -> None:
    official_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": "TFGModern-Aeronautics-Manifest/1.0"})
    opener = urllib.request.build_opener(OfficialRedirect)
    try:
        written = 0
        with opener.open(req, timeout=60) as response, dest.open("xb") as file:
            official_url(response.geturl())
            while chunk := response.read(1024 * 1024):
                written += len(chunk)
                if maximum is not None and written > maximum:
                    raise InstallError("Downloaded file exceeds pinned size")
                file.write(chunk)
        verify_file(dest, expected)
        if maximum is not None and written != maximum:
            raise InstallError("Downloaded file size differs")
    except Exception as exc:
        # Keep the error useful without printing redirect URL queries.
        raise InstallError(f"Official download failed for {dest.name}: {type(exc).__name__}. "
                           "Use the official launcher to acquire the exact file and retry with --cache.") from exc

def find_cache(filename: str, expected: str, caches: list[Path], folder: str = "mods") -> Path | None:
    safe_filename(filename)
    for cache in caches:
        for p in (cache / filename, cache / folder / filename, cache / ".minecraft" / folder / filename):
            if verified(p, expected):
                return p
    return None

def obtain(filename: str, expected: str, url: str, caches: list[Path], work: Path,
           offline: bool, folder: str = "mods", maximum: int | None = None) -> Path:
    hit = find_cache(filename, expected, caches, folder)
    if hit is not None:
        return hit
    if offline:
        raise InstallError(f"Offline cache does not contain a verified copy of {filename}")
    # Separate temporary download paths prevent same-name collision.
    sub = work / uuid.uuid4().hex
    sub.mkdir()
    target = sub / safe_filename(filename)
    download(url, target, expected, maximum)
    return target

def jar_tree_digest(path: Path) -> str:
    result = hashlib.sha256()
    with zipfile.ZipFile(path) as jar:
        for entry in jar.infolist():
            if not entry.is_dir():
                result.update(entry.filename.encode() + b"\0" + hashlib.sha256(jar.read(entry)).digest())
    return result.hexdigest()

def case_patch(source: Path, dest: Path, spec: dict, expected: str) -> None:
    """Rename only known case-sensitive resource paths; all bytes come from official local download."""
    verify_file(source, spec["origin"]["sha256"])
    renames = spec["renames"]
    if not renames or not all(a.lower() == b.lower() and a != b for a, b in renames.items()):
        raise InstallError("Invalid case-only patch")
    names = set()
    changed = set()
    with zipfile.ZipFile(source) as raw, zipfile.ZipFile(dest, "x", compression=zipfile.ZIP_DEFLATED,
                                                          compresslevel=6) as out:
        for entry in raw.infolist():
            name = renames.get(entry.filename, entry.filename)
            if name in names:
                raise InstallError("Patch produced a duplicate archive entry")
            names.add(name)
            safe_relative(name.rstrip("/"))
            if name != entry.filename:
                changed.add(entry.filename)
            new = zipfile.ZipInfo(name, tuple(spec["zipTimestamp"]))
            # Reproduce the original local repack byte for byte with fixed metadata.
            new.create_system = 0
            new.external_attr = (0o40775 << 16 | 0x10) if name.endswith("/") else (0o600 << 16)
            out.writestr(new, raw.read(entry), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    if changed != set(renames) or jar_tree_digest(dest) != spec["entryTreeSha256"]:
        raise InstallError("Case patch content mismatch")
    if digest(dest) != expected:
        raise InstallError("Case patch bytes differ; use Python 3.14 with zlib 1.3.1 or supply "
                           "the separately verified finished patch through the cache.")

def preflight(local: Path | None) -> dict[str, Path]:
    missing: list[str] = []
    supplied: dict[str, Path] = {}
    seen = set()
    for entry in LOCK["mods"]:
        name = safe_filename(entry["filename"])
        if name.lower() in seen or not SHA.fullmatch(entry["sha256"]):
            raise InstallError("Duplicate or invalid mod lock entry")
        seen.add(name.lower())
        source = entry["source"]
        if source["kind"] == "user_supplied":
            path = local / name if local else None
            if path is None or not verified(path, entry["sha256"]):
                missing.append(f"  {name}\n    SHA-256: {entry['sha256']}")
            else:
                supplied[name] = path
        elif source["kind"] == "bundled":
            path = ROOT / safe_relative(source["file"])
            verify_file(path, entry["sha256"])
    if missing:
        raise InstallError("Required local ports are missing or do not match:\n" + "\n".join(missing) +
                           "\nNo output directory or downloads were created. "
                           "Obtain these exact files from a lawful, authorized source.")
    for item in LOCK["overlays"]:
        verify_file(ROOT / "overlay" / safe_relative(item["path"]), item["sha256"])
    return supplied

def extract_overrides(archive: zipfile.ZipFile, dest: Path, visuals: bool) -> int:
    count = 0
    for member in archive.infolist():
        if member.is_dir() or not member.filename.startswith("overrides/"):
            continue
        rel = member.filename[len("overrides/"):]
        if not allowed_override(rel, visuals):
            continue
        if stat.S_ISLNK(member.external_attr >> 16):
            raise InstallError("Unexpected symbolic link in official archive")
        out = dest / safe_relative(rel)
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists():
            raise InstallError(f"Duplicate official override: {rel}")
        with archive.open(member) as a, out.open("xb") as b:
            shutil.copyfileobj(a, b)
        count += 1
    return count

def apply_long_seasons(dest: Path) -> None:
    for patch in LOCK["longSeasons"]:
        p = dest / safe_relative(patch["path"])
        text = p.read_text(encoding="utf-8-sig")
        a = tomllib.loads(text)
        group = a
        for section in patch["section"].split("."):
            if section:
                group = group[section]
        if group[patch["key"]] != patch["before"]:
            raise InstallError(f"Stock config value changed: {patch['path']} / {patch['key']}")
        current_section = ""
        changed = 0
        lines = []
        for line in text.splitlines(keepends=True):
            section_match = re.match(r"^\s*\[([^]]+)\]", line)
            if section_match:
                current_section = section_match.group(1).strip()
            key_match = re.match(r"^(\s*" + re.escape(patch["key"]) + r"\s*=\s*)([^#\r\n]+)(.*)$", line.rstrip("\r\n"))
            if key_match and current_section == patch["section"]:
                eol = line[len(line.rstrip("\r\n")):]
                line = key_match.group(1) + str(patch["after"]) + key_match.group(3) + eol
                changed += 1
            lines.append(line)
        if changed != 1:
            raise InstallError(f"Could not apply exact stock config change: {patch['key']}")
        out = "".join(lines)
        result = tomllib.loads(out)
        group = result
        for section in patch["section"].split("."):
            if section:
                group = group[section]
        if group[patch["key"]] != patch["after"]:
            raise InstallError("Config verification failed")
        p.write_text(out, encoding="utf-8")

def verify_pack(dest: Path) -> dict:
    expected = {entry["filename"]: entry for entry in LOCK["mods"]}
    files = {f.name: f for f in (dest / "mods").glob("*.jar")}
    missing = sorted(set(expected) - set(files))
    extra = sorted(set(files) - set(expected))
    bad = sorted(n for n, p in files.items() if n in expected and not verified(p, expected[n]["sha256"]))
    invalid_overlays = [i["path"] for i in LOCK["overlays"]
                        if not verified(dest / safe_relative(i["path"]), i["sha256"])]
    if missing or extra or bad or invalid_overlays:
        raise InstallError("Verification failed: " + json.dumps(
            {"missing": missing, "extra": extra, "checksumMismatch": bad, "invalidOverlay": invalid_overlays},
            ensure_ascii=False))
    return {"verifiedMods": len(files), "verifiedOverlays": len(LOCK["overlays"]),
            "minecraft": LOCK["minecraft"], "forge": LOCK["forge"],
            "sourceCounts": LOCK["sourceCounts"]}

def install(args: argparse.Namespace) -> None:
    dest = args.destination.expanduser().absolute()
    if dest.exists() or dest.is_symlink():
        raise InstallError("Destination must be new; no existing installations are changed.")
    if not dest.parent.is_dir():
        raise InstallError("Destination parent directory must exist.")
    if dest.parent.is_symlink():
        raise InstallError("Destination parent cannot be a symbolic link.")
    local = args.local_jars.expanduser().absolute() if args.local_jars else None
    supplied = preflight(local)  # fail closed before creating any files/downloads
    caches = [p.expanduser().absolute() for p in args.cache]
    with tempfile.TemporaryDirectory(prefix="tfg-stage-", dir=dest.parent) as temp:
        work = Path(temp)
        fresh = work / "game"
        fresh.mkdir()
        (fresh / "mods").mkdir()
        base = LOCK["basePack"]
        if args.base_archive:
            official_archive = args.base_archive.expanduser().absolute()
            verify_file(official_archive, base["sha256"])
        else:
            official_archive = obtain(base["filename"], base["sha256"], base["url"], caches, work,
                                      args.offline, folder="", maximum=base["bytes"])
        with zipfile.ZipFile(official_archive) as archive:
            stock_manifest = json.loads(archive.read("manifest.json"))
            if stock_manifest["version"] != base["version"] or stock_manifest["minecraft"]["version"] != LOCK["minecraft"]:
                raise InstallError("Official pack version mismatch")
            if not any(x["id"] == "forge-" + LOCK["forge"] for x in stock_manifest["minecraft"]["modLoaders"]):
                raise InstallError("Official Forge version mismatch")
            count = extract_overrides(archive, fresh, args.stock_visuals)
            for index, entry in enumerate(LOCK["mods"], 1):
                name = safe_filename(entry["filename"])
                target = fresh / "mods" / name
                src = entry["source"]
                kind = src["kind"]
                if kind in ("curseforge", "modrinth"):
                    p = obtain(name, entry["sha256"], src["url"], caches, work, args.offline,
                               maximum=entry["bytes"])
                    shutil.copyfile(p, target)
                elif kind == "base_archive":
                    with archive.open(src["member"]) as a, target.open("xb") as b:
                        shutil.copyfileobj(a, b)
                elif kind == "case_patch":
                    exact = find_cache(name, entry["sha256"], caches)
                    if exact is not None and not args.rebuild_case_patches:
                        shutil.copyfile(exact, target)
                    else:
                        p = obtain(name, src["origin"]["sha256"], src["origin"]["url"], caches, work, args.offline)
                        case_patch(p, target, src, entry["sha256"])
                elif kind == "bundled":
                    shutil.copyfile(ROOT / safe_relative(src["file"]), target)
                elif kind == "user_supplied":
                    shutil.copyfile(supplied[name], target)
                else:
                    raise InstallError(f"Unknown source kind: {kind}")
                verify_file(target, entry["sha256"])
                if index % 20 == 0 or index == len(LOCK["mods"]):
                    print(f"Verified mods {index}/{len(LOCK['mods'])}", flush=True)
        if args.stock_visuals:
            for item in LOCK["optionalStockVisualFiles"]:
                p = obtain(item["filename"], item["sha256"], item["url"], caches, work,
                           args.offline, folder=item["directory"])
                target = fresh / safe_relative(item["directory"]) / safe_filename(item["filename"])
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    verify_file(target, item["sha256"])
                else:
                    shutil.copyfile(p, target)
                    verify_file(target, item["sha256"])
        for item in LOCK["overlays"]:
            target = fresh / safe_relative(item["path"])
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise InstallError("Local progression overlay unexpectedly replaces upstream content")
            shutil.copyfile(ROOT / "overlay" / safe_relative(item["path"]), target)
        if not args.standard_seasons:
            apply_long_seasons(fresh)
        report = verify_pack(fresh)
        report.update({"stockOverrideFiles": count, "longSeasons": not args.standard_seasons,
                       "stockVisuals": bool(args.stock_visuals),
                       "gameStarted": False, "localProfileCopied": False})
        (fresh / "TFG-INSTALL-REPORT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        if dest.exists():
            raise InstallError("Destination appeared during installation; nothing overwritten.")
        fresh.rename(dest)
        print(json.dumps(report, indent=2))
        print(f"Clean game directory: {dest}")

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, help="Fresh game directory")
    parser.add_argument("--local-jars", type=Path, help="Folder holding the seven verified local prerequisites")
    parser.add_argument("--base-archive", type=Path, help="Exact official TFG 0.13.19 archive already downloaded")
    parser.add_argument("--cache", type=Path, action="append", default=[], help="Verified local download cache; can repeat")
    parser.add_argument("--offline", action="store_true", help="Never contact network")
    parser.add_argument("--rebuild-case-patches", action="store_true", help="Recreate from original official files rather than using exact patched cache")
    parser.add_argument("--standard-seasons", action="store_true", help="Keep stock climate and decay instead of Long Seasons")
    parser.add_argument("--stock-visuals", action="store_true", help="Include official baseline resource/shader packs")
    parser.add_argument("--verify", type=Path, help="Verify an existing game directory; no writes")
    args = parser.parse_args()
    try:
        if args.verify:
            print(json.dumps(verify_pack(args.verify.expanduser().absolute()), indent=2))
        elif args.destination:
            install(args)
        else:
            parser.error("--destination or --verify is required")
        return 0
    except (InstallError, OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(f"ERROR: {exc}")
        return 1

if __name__ == "__main__":
    raise SystemExit(main())

