from __future__ import annotations

import base64
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
REPOSITORY = "Rohan-Dh/omarchy-zoro-theme"
UPSTREAM = "https://github.com/omacom/folio.git"
MARKER = "Wano Archive managed integration"
REQUIREMENTS = ("folio", "cmake", "gcc", "pkgconf", "qt6-base", "qt6-declarative",
                "qt6-svg", "qt6-wayland", "glib2", "fontconfig", "zlib", "wayland", "git",
                "adwaita-fonts", "noto-fonts-cjk")


class WanoError(RuntimeError):
    pass


@dataclass(frozen=True)
class Paths:
    home: Path
    config_home: Path
    data_home: Path
    state_home: Path
    cache_home: Path

    @classmethod
    def current(cls):
        home = Path.home()
        def location(key, fallback):
            value = os.environ.get(key)
            return Path(value).expanduser() if value and Path(value).is_absolute() else home / fallback
        return cls(home, location("XDG_CONFIG_HOME", ".config"), location("XDG_DATA_HOME", ".local/share"),
                   location("XDG_STATE_HOME", ".local/state"), location("XDG_CACHE_HOME", ".cache"))

    @property
    def config(self): return self.config_home / "wano-archive"
    @property
    def data(self): return self.data_home / "wano-archive"
    @property
    def state(self): return self.state_home / "wano-archive"
    @property
    def cache(self): return self.cache_home / "wano-archive"
    @property
    def package(self): return self.data / "package"
    @property
    def assets(self): return self.data / "assets"
    @property
    def binary(self): return self.data / "bin/folio"
    @property
    def bin(self): return self.home / ".local/bin"
    @property
    def command(self): return self.bin / "wano-archive"
    @property
    def registry(self): return self.state / "integrations.json"
    @property
    def omarchy(self): return self.home / ".config/omarchy"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def atomic(path: Path, data: bytes, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".wano-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
        os.chmod(name, mode)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def read_json(path: Path, default=None):
    return json.loads(path.read_text()) if path.is_file() else ({} if default is None else default)


def write_json(path: Path, value):
    atomic(path, (json.dumps(value, indent=2) + "\n").encode(), 0o600)


@contextmanager
def locked(paths: Paths):
    paths.state.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (paths.state / "install.lock").open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise WanoError("Another Wano Archive install or repair is running.") from error
        yield


def run(args, *, cwd=None, paths=None, timeout=900, capture=False):
    environment = dict(os.environ)
    for key in ("FOLIO_THEME_FILE", "FOLIO_ZORO_ASSETS", "FOLIO_DEMO_HOME"):
        environment.pop(key, None)
    if capture:
        result = subprocess.run(args, cwd=cwd, env=environment, capture_output=True, text=True, timeout=timeout)
        if result.returncode:
            raise WanoError(f"Command failed: {shlex.join(map(str, args))}\n{result.stderr.strip()}")
        return result.stdout
    paths.state.mkdir(parents=True, exist_ok=True)
    with (paths.state / "build.log").open("a") as log:
        log.write("\n$ " + shlex.join(map(str, args)) + "\n")
        log.flush()
        process = subprocess.Popen(args, cwd=cwd, env=environment, stdout=log, stderr=log, start_new_session=True)
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            raise WanoError("Build timed out; run 'wano-archive logs' for details.") from error
        if code:
            raise WanoError(f"Command exited {code}; the previous file manager is preserved. Run 'wano-archive logs'.")


def requirement_status():
    if not shutil.which("pacman"):
        raise WanoError("Wano Archive requires Omarchy on Arch Linux with the Folio package.")
    return [name for name in REQUIREMENTS if subprocess.run(["pacman", "-Q", name], capture_output=True).returncode]


def ensure_requirements(paths, install_dependencies=True):
    if sys.version_info < (3, 12):
        raise WanoError("Python 3.12 or newer is required.")
    if not shutil.which("omarchy"):
        raise WanoError("Omarchy is required. This theme is for Folio, not GTK file managers.")
    missing = requirement_status()
    if missing and not install_dependencies:
        raise WanoError("Missing packages: " + ", ".join(missing) + ". Run: omarchy pkg add " + " ".join(missing))
    if missing:
        print("Installing missing build requirements through Omarchy: " + ", ".join(missing), flush=True)
        # Use Omarchy's package helper, including its own privilege handling.
        subprocess.run(["omarchy", "pkg", "add", *missing], check=True)
        if requirement_status():
            raise WanoError("Some build requirements are still missing.")


def package_signature(paths, root=ROOT):
    packages = run(["pacman", "-Q", "folio", "qt6-base", "qt6-declarative"], capture=True)
    version = packages.splitlines()[0].split()[1].split(":")[-1].rsplit("-", 1)[0]
    if not re.fullmatch(r"\d+(?:\.\d+)+", version):
        raise WanoError("Cannot determine Folio's upstream release from its package version.")
    return {"packages": packages.strip(), "folio": version,
            "patch": digest((root / "patches/folio.patch").read_bytes())}


def install_package(paths, root=ROOT):
    if root.resolve() != paths.package.resolve():
        paths.package.mkdir(parents=True, exist_ok=True)
        for name in ("wano_archive", "assets", "config", "patches", "licenses"):
            shutil.copytree(root / name, paths.package / name, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for name in ("main.py", "install.sh", "README.md", "LICENSE", "pyproject.toml"):
            if (root / name).is_file(): shutil.copy2(root / name, paths.package / name)
    paths.assets.mkdir(parents=True, exist_ok=True)
    for file in (root / "assets/artwork").glob("*.png"):
        shutil.copy2(file, paths.assets / file.name)
    shutil.copytree(root / "assets/icons", paths.assets / "icons", dirs_exist_ok=True)
    paths.config.mkdir(parents=True, exist_ok=True)
    colors = paths.config / "colors.toml"
    if not colors.exists():
        legacy_colors = paths.home / ".config/folio/zoro/colors.toml"
        shutil.copy2(legacy_colors if legacy_colors.is_file() else root / "config/colors.toml", colors)


def adopt_legacy(paths, signature, root):
    source = paths.home / ".local/share/zoro-folio/source"
    build = source.parent / "build"
    if not (source / ".git").is_dir() or not (build / "test_zoro").is_file(): return None
    packages = paths.home / ".local/state/zoro-folio/build-packages.txt"
    if not packages.is_file() or packages.read_text().strip() != signature["packages"]: return None
    try:
        tag = run(["git", "-C", str(source), "describe", "--tags", "--exact-match", "HEAD"], capture=True).strip()
        diff = subprocess.check_output(["git", "-C", str(source), "diff", "--binary", "HEAD"])
    except (WanoError, subprocess.CalledProcessError):
        return None
    if tag == "v" + signature["folio"] and diff == (root / "patches/folio.patch").read_bytes():
        print("Reusing and verifying the matching earlier local build.", flush=True)
        return build
    return None


def build(paths, root=ROOT, force=False):
    signature = package_signature(paths, root)
    previous = read_json(paths.state / "build.json")
    if not force and previous.get("signature") == signature and paths.binary.is_file(): return
    print("Preparing Folio " + signature["folio"] + ". First builds can take several minutes.", flush=True)
    legacy = adopt_legacy(paths, signature, root) if not previous else None
    if legacy:
        build_dir = legacy
    else:
        key = signature["folio"] + "-" + digest(json.dumps(signature, sort_keys=True).encode())[:12]
        work = paths.cache / "native" / key
        source, build_dir = work / "source", work / "build"
        if not (source / ".git").is_dir():
            work.mkdir(parents=True, exist_ok=True)
            run(["git", "clone", "--depth", "1", "--branch", "v" + signature["folio"], UPSTREAM, str(source)], paths=paths, timeout=180)
        marker = work / "patch.sha256"
        if not marker.exists():
            patch = root / "patches/folio.patch"
            run(["git", "apply", "--check", str(patch)], cwd=source, paths=paths)
            run(["git", "apply", str(patch)], cwd=source, paths=paths)
            marker.write_text(signature["patch"])
        run(["cmake", "-S", str(source), "-B", str(build_dir), "-DBUILD_TESTING=ON", "-DCMAKE_BUILD_TYPE=Release"], paths=paths)
    jobs = int(os.environ.get("WANO_BUILD_JOBS", min(3, os.cpu_count() or 1)))
    if jobs < 1 or jobs > 32: raise WanoError("WANO_BUILD_JOBS must be between 1 and 32.")
    run(["cmake", "--build", str(build_dir), "-j", str(jobs)], paths=paths)
    print("Running Folio's regression suites and Zoro interaction checks…", flush=True)
    run(["ctest", "--test-dir", str(build_dir), "--output-on-failure", "-j", "2", "--timeout", "240"], paths=paths)
    run([str(build_dir / "folio"), "--help"], capture=True)
    atomic(paths.binary, (build_dir / "folio").read_bytes(), 0o755)
    write_json(paths.state / "build.json", {"signature": signature,
               "binary": digest(paths.binary.read_bytes()), "verified": datetime.now(timezone.utc).isoformat()})


def snapshot(path):
    if path.is_symlink(): return {"kind": "symlink", "target": os.readlink(path)}
    if path.is_file(): return {"kind": "file", "data": base64.b64encode(path.read_bytes()).decode(), "mode": path.stat().st_mode & 0o777}
    if path.exists(): raise WanoError("Expected a file, found a directory: " + str(path))
    return {"kind": "absent"}


def managed(paths, path, content, mode=0o644):
    registry = read_json(paths.registry, {"files": {}, "retired": {}})
    key = str(path)
    if key not in registry["files"]:
        registry["files"][key] = {"before": snapshot(path)}
    data = content.encode()
    if path.is_symlink() or not path.is_file() or path.read_bytes() != data:
        if path.is_file() and key in registry["files"] and registry["files"][key].get("hash"):
            if digest(path.read_bytes()) != registry["files"][key]["hash"]:
                backup = paths.state / "repairs" / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-" + path.name)
                atomic(backup, path.read_bytes(), 0o600)
        atomic(path, data, mode)
    registry["files"][key]["hash"] = digest(data)
    write_json(paths.registry, registry)


def stock_binary(paths):
    result = subprocess.run(["pacman", "-Qlq", "folio"], capture_output=True, text=True)
    for name in result.stdout.splitlines():
        file = Path(name)
        if file.name == "folio" and file.is_file() and os.access(file, os.X_OK): return file
    return Path("/usr/bin/folio")


def exec_quote(path, desktop=False):
    value = str(path).replace("\\", "\\\\").replace('"', '\\"').replace('`', '\\`').replace('$', '\\$')
    return '"' + (value.replace('%', '%%') if desktop else value) + '"'


def integrations(paths):
    q = shlex.quote
    cli = f"#!/bin/sh\n# {MARKER}\nexec python3 {q(str(paths.package / 'main.py'))} \"$@\"\n"
    managed(paths, paths.command, cli, 0o755)
    wrapper = f"#!/bin/sh\n# {MARKER}\nexec {q(str(paths.command))} launch -- \"$@\"\n"
    managed(paths, paths.bin / "folio", wrapper, 0o755)
    # A desktop Exec uses its own quoting rules rather than a shell.
    quoted = exec_quote(paths.bin / "folio", desktop=True)
    desktop = ("[Desktop Entry]\nType=Application\nName=Files\nGenericName=File Manager\n"
               "Comment=Wano Archive — Zoro theme for Omarchy Folio\n"
               f'Exec={quoted} %U\nIcon=folio\nTerminal=false\nCategories=System;FileTools;FileManager;\n'
               "MimeType=inode/directory;\nStartupWMClass=folio\n")
    managed(paths, paths.data_home / "applications/folio.desktop", desktop)
    service = f'[D-BUS Service]\nName=org.freedesktop.FileManager1\nExec={exec_quote(paths.bin / "folio")} --file-manager-service\n'
    managed(paths, paths.data_home / "dbus-1/services/org.freedesktop.FileManager1.service", service)
    for event, arguments in (("theme-set", "repair"), ("post-update", "repair --rebuild-if-needed")):
        hook = f"#!/bin/sh\n# {MARKER}\nexec {q(str(paths.command))} {arguments}\n"
        target = paths.omarchy / "hooks" / (event + ".d") / "95-wano-archive"
        # Register ownership before Omarchy installs the supported user hook.
        managed(paths, target, hook, 0o755)
        staged = paths.state / "95-wano-archive"
        atomic(staged, hook.encode(), 0o755)
        run(["omarchy", "hook", "install", event, str(staged)], capture=True)
    legacy = paths.omarchy / "hooks/post-update.d/95-zoro-folio"
    if legacy.is_file() and ".config/folio/zoro/update.py" in legacy.read_text():
        registry = read_json(paths.registry)
        registry.setdefault("retired", {})[str(legacy)] = snapshot(legacy)
        write_json(paths.registry, registry)
        legacy.unlink()
    registry = read_json(paths.registry)
    if "mime_before" not in registry:
        result = subprocess.run(["xdg-mime", "query", "default", "inode/directory"], capture_output=True, text=True)
        registry["mime_before"] = result.stdout.strip()
        write_json(paths.registry, registry)
    subprocess.run(["xdg-mime", "default", "folio.desktop", "inode/directory"], check=True)
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(paths.data_home / "applications")], check=True)


def install(paths, root=ROOT, dependencies=True, force=False):
    with locked(paths):
        ensure_requirements(paths, dependencies)
        install_package(paths, root)
        build(paths, root, force)
        integrations(paths)
    print("Wano Archive installed. Open a fresh Files window (Super+Shift+F).")


def repair(paths, rebuild=False):
    if not paths.binary.is_file(): raise WanoError("No installed build. Run the one-command installer again.")
    with locked(paths):
        install_package(paths, ROOT)
        if rebuild:
            ensure_requirements(paths)
            build(paths, ROOT)
        integrations(paths)
    print("Wano Archive integrations repaired.")


def status(paths):
    registry = read_json(paths.registry, {"files": {}})
    changed = [name for name, item in registry["files"].items()
               if not Path(name).is_file() or Path(name).is_symlink() or digest(Path(name).read_bytes()) != item.get("hash")]
    return {"installed": paths.binary.is_file(), "config": str(paths.config), "assets": str(paths.assets),
            "changed_integrations": changed, "build": read_json(paths.state / "build.json"), "logs": str(paths.state / "build.log")}


def restore(path, record):
    if record["kind"] == "absent": path.unlink(missing_ok=True)
    elif record["kind"] == "file": atomic(path, base64.b64decode(record["data"]), record["mode"])
    else:
        path.unlink(missing_ok=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(record["target"])


def uninstall(paths):
    with locked(paths):
        registry = read_json(paths.registry, {"files": {}, "retired": {}})
        for name, item in registry["files"].items():
            path = Path(name)
            if path.is_file() and not path.is_symlink() and digest(path.read_bytes()) == item.get("hash"):
                restore(path, item["before"])
            elif path.exists() or path.is_symlink():
                print("Kept modified integration: " + name)
            elif item["before"]["kind"] != "absent":
                restore(path, item["before"])
        for name, record in registry.get("retired", {}).items():
            path = Path(name)
            if not path.exists() and not path.is_symlink(): restore(path, record)
        previous = registry.get("mime_before")
        if previous:
            current = subprocess.run(["xdg-mime", "query", "default", "inode/directory"], capture_output=True, text=True).stdout.strip()
            if current == "folio.desktop": subprocess.run(["xdg-mime", "default", previous, "inode/directory"], check=True)
        paths.registry.unlink(missing_ok=True)
    print("Removed active integrations and restored backups. Config, artwork and build cache are kept for reinstall.")


def binary_healthy(path):
    try:
        return path.is_file() and subprocess.run([str(path), "--help"], capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def launch(paths, arguments):
    arguments = arguments[1:] if arguments[:1] == ["--"] else arguments
    executable = paths.binary
    healthy = binary_healthy(executable)
    if healthy:
        os.environ["FOLIO_THEME_FILE"] = str(paths.config / "colors.toml")
        os.environ["FOLIO_ZORO_ASSETS"] = str(paths.assets)
    else:
        executable = stock_binary(paths)
        print("Wano Archive needs a rebuild; opening stock Folio. Run: wano-archive repair --rebuild-if-needed", file=sys.stderr)
    os.execv(executable, [str(executable), *arguments])


def demo(paths):
    if not paths.binary.is_file(): raise WanoError("Install Wano Archive before opening its demo.")
    root = paths.state / "demo"
    home = root / "Home"
    for name in ("Documents", "Downloads", "Music", "Pictures", "Projects", "Videos"):
        (home / name).mkdir(parents=True, exist_ok=True)
    (home / "Welcome.txt").write_text("Wano Archive — One Piece Zoro theme for Omarchy Folio.\n")
    shutil.copy2(paths.assets / "wano-night.png", home / "Moonlit Wano.png")
    config = root / "config"
    (config / "folio").mkdir(parents=True, exist_ok=True)
    (config / "folio/folio.conf").write_text("[General]\nviewMode=grid\nzoom=1\n[Zoro]\nscene=1\nautomatic=false\n")
    empty = root / "empty-plugins"
    empty.mkdir(exist_ok=True)
    environment = dict(os.environ, FOLIO_DEMO_HOME=str(home), FOLIO_THEME_FILE=str(paths.config / "colors.toml"),
                       FOLIO_ZORO_ASSETS=str(paths.assets), XDG_CONFIG_HOME=str(config),
                       XDG_DATA_HOME=str(root / "data"), FOLIO_PLUGINS_PATH=str(empty))
    with (root / "demo.log").open("a") as log:
        process = subprocess.Popen([str(paths.binary), str(home)], env=environment, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=log, start_new_session=True)
    print("Demo window opened (PID " + str(process.pid) + "). Demo files: " + str(home))


def update(paths):
    print("Downloading the latest Wano Archive installer…", flush=True)
    request = urllib.request.Request(f"https://api.github.com/repos/{REPOSITORY}/tarball/main", headers={"User-Agent": "Wano-Archive"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(64 * 1024 * 1024 + 1)
    if len(data) > 64 * 1024 * 1024: raise WanoError("Unexpectedly large update archive.")
    paths.cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="update-", dir=paths.cache) as temporary:
        work = Path(temporary)
        with tarfile.open(fileobj=io.BytesIO(data)) as archive: archive.extractall(work, filter="data")
        roots = list(work.iterdir())
        if len(roots) != 1 or not (roots[0] / "main.py").is_file(): raise WanoError("Invalid update archive.")
        # Run the new manager so compatibility fixes in its code take effect too.
        subprocess.run([sys.executable, str(roots[0] / "main.py"), "install"], check=True)
