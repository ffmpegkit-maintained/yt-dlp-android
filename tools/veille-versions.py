#!/usr/bin/env python3
"""What we pin, against what upstream publishes.

MEASURED, 2026-12-01
--------------------
Nothing watched these versions. Not a stale watcher -- no watcher at all. The result,
read out of the AAR published on Maven Central rather than out of the build file:

    yt_dlp-2026.6.9.dist-info        upstream that day: 2026.11.23

Five and a half months, in the one dependency whose entire value is being current: a
yt-dlp extractor breaks when a site changes, which is weekly. And it was not pinned, so
the shipped version was simply whatever existed on the day someone compiled -- not
reproducible, and invisible from the repository.

WHAT THIS REPORTS
-----------------
Every pin read from `library/build.gradle` (never transcribed into this file), compared
to the version PyPI publishes today. Exit code 1 when something is behind, so the
workflow can open an issue.

⚠️ WHAT THIS DOES NOT DO: it does not read the published AAR. A pin that is current
proves the recipe is current, not the artifact -- the two were five months apart here
precisely because nobody compared them. `--aar <path>` adds that comparison when a built
AAR is available.
"""

import argparse
import io
import json
import os
import re
import sys
import urllib.request
import zipfile

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
GRADLE = os.path.join(RACINE, "library", "build.gradle")


def pins_du_depot():
    """Reads `install "paquet==version"` lines. Unpinned packages are reported too."""
    s = io.open(GRADLE, encoding="utf-8", errors="replace").read()
    pins = {}
    for m in re.finditer(r'install\s+"([A-Za-z0-9_.\-]+)(?:==([^"]+))?"', s):
        pins[m.group(1)] = m.group(2)
    return pins


def publie(paquet):
    url = f"https://pypi.org/pypi/{paquet}/json"
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)["info"]["version"]


def version_dans_aar(aar, paquet):
    """Reads the version actually shipped, out of Chaquopy's nested archives."""
    motif = re.compile(
        r"^" + re.escape(paquet.replace("-", "_")) + r"-([^/]+)\.dist-info/METADATA$",
        re.I,
    )
    with zipfile.ZipFile(aar) as z:
        internes = [n for n in z.namelist() if n.endswith(".imy")]
        for n in internes:
            try:
                zi = zipfile.ZipFile(io.BytesIO(z.read(n)))
            except Exception:
                continue
            for e in zi.namelist():
                m = motif.match(e)
                if m:
                    return m.group(1)
    return None


def main():
    # La console Windows est en cp1252 et refusait le rapport. Un outil ne doit pas
    # dependre de l'encodage du terminal ou il tourne.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser()
    p.add_argument("--aar", help="also read what the built AAR actually ships")
    a = p.parse_args()

    pins = pins_du_depot()
    if not pins:
        print("::error::no `install` line found in library/build.gradle")
        return 1

    retards = []
    print(f"{'package':<14}{'pinned':<16}{'published':<16}{'in the AAR':<16}")
    for paquet, pin in sorted(pins.items()):
        try:
            amont = publie(paquet)
        except Exception as e:
            print(f"{paquet:<14}{pin or '(unpinned)':<16}{'unreachable':<16}  {e}")
            retards.append(f"{paquet}: PyPI unreachable ({e})")
            continue

        livre = version_dans_aar(a.aar, paquet) if a.aar else None
        print(f"{paquet:<14}{pin or '(unpinned)':<16}{amont:<16}{livre or '-':<16}")

        if pin is None:
            retards.append(
                f"`{paquet}` is **not pinned**: what ships depends on the day it was "
                f"compiled. PyPI currently publishes {amont}."
            )
        elif pin != amont:
            retards.append(f"`{paquet}` is pinned at {pin}, PyPI publishes **{amont}**.")

        if livre and pin and livre != pin:
            retards.append(
                f"⚠️ `{paquet}`: the AAR ships {livre} while the recipe pins {pin}. "
                f"The artifact and the recipe disagree."
            )

    print()
    if retards:
        for r in retards:
            print("- " + re.sub(r"[`*]", "", r))
        chemin = os.environ.get("GITHUB_OUTPUT")
        if chemin:
            with io.open(chemin, "a", encoding="utf-8") as f:
                f.write("retard=true\n")
                f.write("rapport<<FIN\n" + "\n".join("- " + r for r in retards) + "\nFIN\n")
        return 1

    print("OK: every pin matches what upstream publishes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
