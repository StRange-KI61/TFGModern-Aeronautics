# TFG Modern + Aeronautics
**Minecraft Java 1.20.1 · Forge 47.4.13 · TerraFirmaGreg 0.13.19**

[Русский](README.md) | English

> **Status: installation manifest, not a fully downloadable public release.** The current local client contains 274 pinned JARs. 267 are obtainable from official downloads, local case-only patches, or legally redistributable bundled files. **Seven exact local prerequisites are unavailable for public distribution.** Installation fails closed before it writes or downloads anything if any of them is missing. This is not a request to obtain them from unauthorized mirrors.

## Features

TFG combines TerraFirmaCraft, GregTech and Create progression, survival, metallurgy, steam/electric machinery and automation. This unofficial experimental client uses local Forge 1.20.1 backports of Aeronautics / Simulated / Offroad 1.3.3 and Sable 2.0.6, integrations for TFG progression recipes, item/energy transfer and rendering compatibility, Distant Horizons 3.4.1 and Freecam 1.2.1. Long Seasons defaults: 16 days/month, 48 days/season, food decay multiplier 0.4, modified snow and Ambiental settings.

## Requirements

- A legitimate Minecraft Java Edition account, Minecraft **1.20.1**, Forge **47.4.13**, current patched 64-bit **Java 17**.
- Python **3.14** (zlib 1.3.1 was used to reproduce the pinned case-patch byte hashes).
- JVM heap 8–12 GB on a system with sufficient RAM. The local profile used up to 12 GB. Keep RAM available for the OS and avoid running two full clients.
- At least 5 GB of free storage for setup and initial game launch, with additional space for worlds and LOD caches. Modern OpenGL driver.

## Installation

1. Create a **new** Minecraft 1.20.1 / Forge 47.4.13 instance in a legitimate launcher such as [Prism Launcher](https://prismlauncher.org/). Select Java 17.
2. Clone/download this repository. Prepare the seven exact required local files listed below, from a lawful, authorized source.
3. Build a clean, previously nonexistent game folder.

Windows:

```powershell
py -3.14 install.py --destination "$HOME\TFGModern-Aeronautics-game" --local-jars ".\local-jars"
```

Linux/macOS (platform-specific native physics not validated):

```sh
python3.14 install.py --destination "$HOME/TFGModern-Aeronautics-game" --local-jars ./local-jars
```

The installer obtains the pinned official [TFG 0.13.19 archive](https://github.com/TerraFirmaGreg-Team/Modpack-Modern/releases/tag/0.13.19), exact mods via their official CurseForge/Modrinth publisher endpoints, applies two case-only resource path corrections without redistributing the underlying assets, installs the four original KubeJS overlays, and verifies all 274 mod SHA-256 hashes. The seven local prerequisites are checked before any writes or downloads.

4. Select the generated game directory in the new launcher profile, or copy its contents into the new, empty instance game folder. The installer does **not** distribute Java, Minecraft, or Forge. Never overwrite an existing world/profile.
5. Launch, wait for initialization, then create a new world. Back up previous worlds before any upgrade.

For already acquired official files:

```powershell
py -3.14 install.py --destination "$HOME\TFGModern-Aeronautics-game" --local-jars ".\local-jars" --base-archive ".\TerraFirmaGreg-Modern-0.13.19-curseforge.zip" --cache ".\official-mod-cache" --offline
```

Use the official launcher to acquire any files whose official CDN cannot be reached. Multiple `--cache` options are supported. `--standard-seasons` keeps stock climate, `--stock-visuals` retrieves the official stock texture/shader packs, `--rebuild-case-patches` forces the two case-only repacks from their official originals. Verify without writing: `python install.py --verify PATH`.

## Required local files (not distributed)

| Filename | Reason |
|---|---|
| `aeronautics-1.3.3-tfg01319-forge1201-client2.jar` | Local Forge backport; MIT code but upstream assets all rights reserved. |
| `simulated-1.3.3-tfg01319-forge1201-client2.jar` | Same upstream asset restrictions. |
| `TFG-Offroad-1.3.3-FORGE-1.20.1-TEST1.jar` | Same upstream asset restrictions. |
| `sable-2.0.6-forge1201-client-dev2-LOCAL-TEST.jar` | PolyForm Shield and other dependency obligations not fully verified for this local artifact. |
| `TFG-Propulsion-Port-0.6.0-FORGE-1.20.1.jar` | GPL/CC BY-NC-SA; complete corresponding source and artwork provenance not confirmed. |
| `veil-forge1201-oculus-PLAY-CANDIDATE.jar` | LGPL and nested dependencies; corresponding source not fully confirmed. |
| `vektor-nav-1.0.0-forge-1.20.1.jar` | Local all-rights-reserved artifact; exact source provenance not confirmed. |

See [pack.lock.json](pack.lock.json) for exact sizes and SHA-256. **Do not substitute official Minecraft 1.21.1 NeoForge releases.** They are incompatible with this Forge 1.20.1 client.

## Controls and scope

Use Minecraft's Controls menu to inspect each mod binding. Freecam used **F4** in the original local profile; confirm in your fresh instance. Standard Aeronautics/Create mechanisms depend on the constructed vehicle, not a universal control scheme. No worlds, blueprints, account files, keys, private data, logs, LOD caches, Java runtime, base game files, personal settings or unauthorized third-party media are included.

The public repo provides a reproducible installation manifest; it does not claim a complete public client download. The offline installer was tested in a separate clean folder on 2026-12-27 using lawfully held exact files: 274/274 mod hashes and 4/4 overlay hashes matched; both case-only patches reproduced the expected bytes; missing prerequisite validation refused installation before creating a directory. The reconstructed client was not launched after that build; gameplay, multiplayer and non-Windows platforms are not exhaustively tested. See [Third-party notices](THIRD-PARTY-NOTICES.md).

