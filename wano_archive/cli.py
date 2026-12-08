import argparse
import json
from pathlib import Path
import subprocess
import sys

from . import __version__
from . import core


def parser():
    result = argparse.ArgumentParser(prog="wano-archive", description="Wano Archive — Zoro theme for Omarchy's Folio file manager")
    result.add_argument("--version", action="version", version=__version__)
    commands = result.add_subparsers(dest="command")
    install = commands.add_parser("install", help="Install and verify the theme; save existing integration backups")
    install.add_argument("--no-deps", action="store_true", help="Report missing packages instead of installing them")
    install.add_argument("--force", action="store_true", help="Rebuild even if the installed version matches")
    repair = commands.add_parser("repair", help="Restore launchers and Omarchy hooks, preserving your palette")
    repair.add_argument("--rebuild-if-needed", action="store_true", help="Rebuild after Folio, Qt, or the presentation patch changed")
    commands.add_parser("update", help="Download the latest theme manager and compatible presentation patch")
    commands.add_parser("rebuild", help="Rebuild and test the personal Folio binary")
    for name, help_text in (("status", "Show installed paths, build versions and changed integrations"),
                            ("doctor", "Check dependencies, binary health and integration files")):
        commands.add_parser(name, help=help_text).add_argument("--json", action="store_true", help="Output machine-readable results")
    commands.add_parser("demo", help="Open a sample-folder demo with private sidebar/device information hidden")
    commands.add_parser("config", help="Print the editable palette path")
    commands.add_parser("logs", help="Print the latest build log lines")
    commands.add_parser("uninstall", help="Restore pre-install integrations; keep config and cache for reinstall")
    launch = commands.add_parser("launch", help="Open themed Folio; safely fall back to the packaged app if needed")
    launch.add_argument("arguments", nargs=argparse.REMAINDER)
    commands.add_parser("help", help="Show this help")
    return result


def main(argv=None):
    argument_parser = parser()
    args = argument_parser.parse_args(argv)
    paths = core.Paths.current()
    try:
        if args.command == "install": core.install(paths, dependencies=not args.no_deps, force=args.force)
        elif args.command == "repair": core.repair(paths, args.rebuild_if_needed)
        elif args.command == "update": core.update(paths)
        elif args.command == "rebuild": core.install(paths, force=True)
        elif args.command == "uninstall": core.uninstall(paths)
        elif args.command == "launch": core.launch(paths, args.arguments)
        elif args.command == "demo": core.demo(paths)
        elif args.command == "config": print(paths.config / "colors.toml")
        elif args.command == "logs":
            log = paths.state / "build.log"
            print("\n".join(log.read_text(errors="replace").splitlines()[-100:]) if log.exists() else "No build log yet.")
        elif args.command in ("status", "doctor"):
            data = core.status(paths)
            healthy = data["installed"] and not data["changed_integrations"]
            if args.command == "doctor":
                data["missing_packages"] = core.requirement_status()
                data["binary_healthy"] = core.binary_healthy(paths.binary)
                data["omarchy_available"] = bool(core.shutil.which("omarchy"))
                data["palette_exists"] = (paths.config / "colors.toml").is_file()
                data["artwork_complete"] = all((paths.assets / name).is_file() for name in
                    ("serious.png", "enma.png", "santoryu.png", "king-of-hell.png", "nothing-happened.png", "wano-night.png"))
                data["hooks_registered"] = all((paths.omarchy / "hooks" / (event + ".d") / "95-wano-archive").is_file()
                                               for event in ("theme-set", "post-update"))
                data["build_matches_packages"] = core.package_signature(paths) == data["build"].get("signature")
                healthy = healthy and not data["missing_packages"] and all(data[k] for k in
                    ("binary_healthy", "omarchy_available", "palette_exists", "artwork_complete", "hooks_registered", "build_matches_packages"))
            data["healthy"] = bool(healthy)
            if args.json: print(json.dumps(data, indent=2))
            else:
                print("Wano Archive: " + ("ready" if healthy else "needs attention"))
                print("Palette: " + str(paths.config / "colors.toml"))
                print("Build/logs: " + str(paths.state))
                if data["changed_integrations"]: print("Changed integrations: " + ", ".join(data["changed_integrations"]))
                if data.get("missing_packages"): print("Missing packages: " + ", ".join(data["missing_packages"]))
                if not healthy: print("Try: wano-archive repair --rebuild-if-needed")
            return 0 if healthy else 1
        else: argument_parser.print_help()
    except (core.WanoError, OSError, ValueError, subprocess.SubprocessError) as error:
        print("wano-archive: " + str(error), file=sys.stderr)
        return 1
    return 0
