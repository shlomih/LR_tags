"""Copies the licences of everything in the installed app. Stops the build if a
library's licence would not allow keeping the app's own code private."""
import shutil
import sys
from importlib.metadata import distributions
from pathlib import Path

BUILD_ONLY = {"pip", "setuptools", "packaging", "altgraph", "pefile", "pywin32-ctypes",
              "pyinstaller-hooks-contrib"}
target = Path(sys.argv[1])
shutil.rmtree(target, ignore_errors=True)
shutil.copytree(Path(__file__).resolve().parent / "licenses", target)
shutil.copy(Path(sys.base_prefix, "LICENSE.txt"), target / "Python.txt")

lines, problems, versions = [], [], {}
for dist in sorted(distributions(), key=lambda d: d.name.lower()):
    name = dist.name.lower().replace("_", "-")
    if name in BUILD_ONLY:
        continue
    versions[name] = dist.version
    meta = dist.metadata
    classifiers = [c.split(" :: ")[-1] for c in meta.get_all("Classifier") or [] if c.startswith("License")]
    license_name = (meta.get("License-Expression") or (meta.get("License") or "").split("\n")[0]
                    or ", ".join(classifiers))
    # PyInstaller's start-up code has an exception that allows any licence for the app
    if "GPL" in license_name and "LGPL" not in license_name and name != "pyinstaller":
        problems.append(f"{dist.name}: {license_name}")
    files = [f for f in dist.files or []
             if any(w in f.name.upper() for w in ("LICEN", "COPYING", "NOTICE"))
             and f.suffix.lower() not in (".py", ".pyc")]
    if not files:
        problems.append(f"{dist.name}: no licence file found")
    for f in files:
        place = target / f"{dist.name}-{dist.version}"
        place.mkdir(exist_ok=True)
        shutil.copy(dist.locate_file(f), place / f.name)
    lines.append(f"{dist.name} {dist.version}: {license_name}")

(target / "README.txt").write_text(f"""Stock Tagger uses these open-source parts. Their licences are in this folder.

Qt {versions["pyside6-essentials"]}, PySide6 and Shiboken6 are used under the GNU Lesser General
Public License version 3 (LGPL-3.0.txt, which builds on GPL-3.0.txt). Their source code is at
https://download.qt.io/official_releases/qt/ and
https://download.qt.io/official_releases/QtForPython/
You may replace them with your own versions: they are the separate files in the
_internal\\PySide6 and _internal\\shiboken6 folders. You may also study how the app
works with them, as the LGPL allows.

Python {sys.version.split()[0]}: Python.txt
""" + "\n".join(lines) + "\n", encoding="utf-8")
if problems:
    sys.exit("Licence problems:\n" + "\n".join(problems))
print(f"{len(lines)} licences collected")
