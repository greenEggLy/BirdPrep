"""Build clean macOS ARM and Windows x64 distributions on an Apple Silicon Mac."""

from pathlib import Path
import hashlib
import importlib.metadata as metadata
import json
import os
import plistlib
import shutil
import subprocess
import sys
import sysconfig
import zipfile

BASE = Path(__file__).resolve().parents[1]
WORK = BASE / "dist/build"
RELEASE = BASE / "dist/release"
VERSION = "1.1.1"
ASSETS = WORK / "assets"
PY_URL = "https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip"
PY_SHA = "76f238f606250c87c6beac75dccd35ee99070a13490555936abb6cb64ecce3d0"
PUBLIC = (
    "app.js",
    "prepare.js",
    "prepare.css",
    "style.css",
    "index.html",
    "logo.svg",
    "marsh.svg",
    "icon.png",
    "small.png",
    "icons.js",
    "icons-license.txt",
    "manifest.webmanifest",
)
SCRIPTS = ("build", "desktop", "ebird", "identification", "manage", "media", "sources", "trips", "waves")
DEPS = ("openpyxl", "defusedxml", "et_xmlfile", "xlrd")


def run(*args, **kwargs):
    subprocess.run([str(a) for a in args], check=True, **kwargs)


def fresh(path):
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    return path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resources():
    # Allowlist files. Never copy the workspace, the old library, media or user data.
    fresh(ASSETS)
    web = fresh(ASSETS / "public")
    data = fresh(ASSETS / "data")
    for f in PUBLIC:
        shutil.copyfile(BASE / "public" / f, web / f)
    # Never read the checkout's data/ folder. It may contain personal notes or trips.
    shutil.copyfile(BASE / "skills/bird-id-notes/SKILL.md", data / "bird-id-notes.md")
    from ebird import taxonomy

    fields = ("comName", "sciName", "speciesCode", "category", "order", "familySciName")
    names = [{k: row.get(k, "") for k in fields} for row in taxonomy(allow_packaged=False)]
    if len(names) < 10000 or not any(t["comName"] == "海南山鹧鸪" for t in names):
        raise ValueError("Incomplete eBird reference taxonomy")
    (data / "names.json").write_text(
        json.dumps(names, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    if {p.name for p in data.iterdir()} != {"names.json", "bird-id-notes.md"}:
        raise ValueError("Unexpected file in the release data directory")
    notice = [
        "羽习 " + VERSION,
        "鸟名和分类索引来自 eBird/Clements Checklist v2026，Cornell Lab of Ornithology",
        "https://www.birds.cornell.edu/clementschecklist/download/",
        "https://api.ebird.org/v2/ref/taxonomy/ebird?fmt=json&locale=zh_SIM",
        "Lucide icons (ISC), see icons-license.txt.",
    ]
    for name in DEPS:
        dist = metadata.distribution(name)
        notice.append(name + " " + dist.version)
        for f in dist.files:
            if f.name.startswith(("LICEN", "COPYING")):
                notice.append(f.locate().read_text(encoding="utf-8"))
    (web / "notices.txt").write_text("\n\n".join(notice), encoding="utf-8")


def mac():
    dest = WORK / "mac"
    src = fresh(WORK / "image")
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--log-level",
        "WARN",
        "--windowed",
        "--name",
        "羽习",
        "--osx-bundle-identifier",
        "app.yuxi.bird",
        "--distpath",
        dest,
        "--workpath",
        WORK / "pyi",
        "--specpath",
        WORK,
        "--icon",
        BASE / "public/icon.png",
        "--add-data",
        str(ASSETS) + ":assets",
        "--exclude-module",
        "PIL",
        "--exclude-module",
        "ebird_format",
        "--hidden-import",
        "encodings.gb18030",
        BASE / "scripts/desktop.py",
    )
    app = src / "羽习.app"
    shutil.copytree(dest / "羽习.app", app, symlinks=True)
    plist = app / "Contents/Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info.update(CFBundleShortVersionString=VERSION, CFBundleVersion=VERSION, LSUIElement=True)
    plist.write_bytes(plistlib.dumps(info))
    licenses = app / "Contents/Resources"
    shutil.copyfile(Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", licenses / "Python-LICENSE.txt")
    for f in metadata.files("pyinstaller"):
        if f.name == "COPYING.txt":
            shutil.copyfile(f.locate(), licenses / "PyInstaller-COPYING.txt")
    run("codesign", "--force", "--deep", "--sign", "-", app)
    run("codesign", "--verify", "--strict", "--deep", app)
    (src / "Applications").symlink_to("/Applications", target_is_directory=True)
    file = RELEASE / f"YuXi-{VERSION}-macOS-arm64.dmg"
    run(
        "hdiutil",
        "create",
        "-quiet",
        "-ov",
        "-volname",
        "羽习",
        "-format",
        "UDZO",
        "-fs",
        "HFS+",
        "-srcfolder",
        src,
        file,
    )
    run("hdiutil", "verify", "-quiet", file)
    return file


def windows():
    runtime = WORK / "python-win.zip"
    if not runtime.exists():
        run("curl", "-fsSL", "--retry", "2", PY_URL, "-o", runtime)
    if sha(runtime) != PY_SHA:
        raise ValueError("Unexpected Windows runtime checksum")
    win = fresh(WORK / "windows")
    stage = fresh(win / "runtime")
    with zipfile.ZipFile(runtime) as z:
        z.extractall(stage)
    (stage / "python313._pth").write_text("python313.zip\n.\n", encoding="ascii")
    shutil.copytree(ASSETS, stage / "assets")
    for mod in SCRIPTS:
        shutil.copyfile(BASE / f"scripts/{mod}.py", stage / f"{mod}.py")
    for mod in DEPS:
        shutil.copytree(
            Path(sysconfig.get_path("purelib")) / mod,
            stage / mod,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        )
    goroot = subprocess.check_output(["go", "env", "GOROOT"], text=True).strip()
    shutil.copyfile(Path(goroot) / "LICENSE", stage / "Go-LICENSE.txt")
    with zipfile.ZipFile(win / "payload.zip", "w", compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(stage.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(stage).as_posix())
    shutil.copyfile(BASE / "scripts/windows.go", win / "main.go")
    from PIL import Image

    icon = win / "yuxi.ico"
    with Image.open(BASE / "public/icon.png") as source:
        source.save(icon, sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    rsrc = shutil.which("rsrc") or WORK / "bin/rsrc"
    run(rsrc, "-ico", icon, "-arch", "amd64", "-o", win / "icon.syso")
    file = RELEASE / f"YuXi-{VERSION}-Windows-x64.exe"
    # GOPATH mode embeds the local checkout path as the package name even with -trimpath.
    (win / "go.mod").write_text("module birdprep/launcher\n\ngo 1.21\n", encoding="ascii")
    env = {
        **os.environ,
        "GOOS": "windows",
        "GOARCH": "amd64",
        "CGO_ENABLED": "0",
        "GO111MODULE": "on",
        "GOWORK": "off",
    }
    run(
        "go",
        "build",
        "-trimpath",
        "-buildvcs=false",
        "-ldflags",
        "-H windowsgui -s -w",
        "-o",
        file,
        ".",
        cwd=win,
        env=env,
    )
    binary = file.read_bytes()
    if any(os.fsencode(p) in binary for p in (BASE, Path.home())):
        raise ValueError("Windows executable contains a local build path")
    assert binary.startswith(b"MZ") and (win / "payload.zip").read_bytes() in binary
    with zipfile.ZipFile(win / "payload.zip") as z:
        assert z.testzip() is None
        assert set(z.namelist()) >= {
            "desktop.py",
            "pythonw.exe",
            "python313.zip",
            "python313._pth",
            "assets/public/prepare.js",
            "assets/data/bird-id-notes.md",
            "identification.py",
        }
        assert not any(
            n.endswith(
                (
                    ".env",
                    "xc-key",
                    "id-provider.json",
                    "id-notes.json",
                    "library.js",
                    "courses.json",
                    ".mp3",
                    ".jpg",
                    ".xlsx",
                )
            )
            for n in z.namelist()
        )
    return file


if __name__ == "__main__":
    RELEASE.mkdir(parents=True, exist_ok=True)
    resources()
    if "--win" not in sys.argv:
        print(mac())
    if "--mac" not in sys.argv:
        print(windows())
    files = sorted(RELEASE.glob(f"YuXi-{VERSION}-*"))
    (RELEASE / "SHA256SUMS.txt").write_text("".join(sha(f) + "  " + f.name + "\n" for f in files))
