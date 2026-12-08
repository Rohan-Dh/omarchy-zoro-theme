import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from wano_archive import core
from wano_archive.cli import parser


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.paths = core.Paths(root / "user", root / "config", root / "data", root / "state", root / "cache")

    def tearDown(self):
        self.temporary.cleanup()

    def test_atomic_write_replaces_link_without_modifying_its_target(self):
        root = Path(self.temporary.name)
        target = root / "target"
        target.write_text("original")
        link = root / "link"
        link.symlink_to(target)
        core.atomic(link, b"new", 0o755)
        self.assertEqual(target.read_text(), "original")
        self.assertFalse(link.is_symlink())
        self.assertEqual(link.stat().st_mode & 0o777, 0o755)

    def test_managed_write_is_idempotent_and_preserves_original_backup(self):
        file = self.paths.bin / "folio"
        file.parent.mkdir(parents=True)
        file.write_text("previous launcher")
        core.managed(self.paths, file, "managed", 0o755)
        stamp = file.stat().st_mtime_ns
        core.managed(self.paths, file, "managed", 0o755)
        self.assertEqual(file.stat().st_mtime_ns, stamp)
        record = core.read_json(self.paths.registry)["files"][str(file)]
        self.assertEqual(core.base64.b64decode(record["before"]["data"]), b"previous launcher")
        self.assertEqual(self.paths.registry.stat().st_mode & 0o777, 0o600)

    def test_repair_backs_up_manual_integration_edits(self):
        file = self.paths.bin / "folio"
        core.managed(self.paths, file, "first")
        file.write_text("custom edit")
        core.managed(self.paths, file, "repaired")
        backups = list((self.paths.state / "repairs").iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "custom edit")

    def test_uninstall_restores_original_file_and_link(self):
        first = self.paths.bin / "first"
        second = self.paths.bin / "second"
        target = Path(self.temporary.name) / "original"
        target.write_text("target")
        first.parent.mkdir(parents=True)
        first.write_text("before")
        second.symlink_to(target)
        core.managed(self.paths, first, "managed")
        core.managed(self.paths, second, "managed")
        third = self.paths.bin / "new"
        core.managed(self.paths, third, "managed")
        with contextlib.redirect_stdout(io.StringIO()): core.uninstall(self.paths)
        self.assertEqual(first.read_text(), "before")
        self.assertTrue(second.is_symlink())
        self.assertEqual(second.resolve(), target)
        self.assertFalse(third.exists())

    def test_uninstall_keeps_later_user_changes(self):
        file = self.paths.bin / "folio"
        core.managed(self.paths, file, "managed")
        file.write_text("user changed it")
        with contextlib.redirect_stdout(io.StringIO()): core.uninstall(self.paths)
        self.assertEqual(file.read_text(), "user changed it")

    def test_second_install_keeps_custom_palette(self):
        root = Path(self.temporary.name) / "distribution"
        for name in ("assets/artwork", "assets/icons", "config", "wano_archive", "patches", "licenses"):
            (root / name).mkdir(parents=True)
        (root / "config/colors.toml").write_text("default")
        (root / "assets/artwork/serious.png").write_bytes(b"sample")
        core.install_package(self.paths, root)
        (self.paths.config / "colors.toml").write_text("my palette")
        core.install_package(self.paths, root)
        self.assertEqual((self.paths.config / "colors.toml").read_text(), "my palette")
        self.assertEqual((self.paths.assets / "serious.png").read_bytes(), b"sample")

    def test_signature_handles_package_epochs_and_revisions(self):
        output = "folio 2:0.8.4-2\nqt6-base 6.12.1-1\nqt6-declarative 6.12.1-1\n"
        with patch.object(core, "run", return_value=output):
            signature = core.package_signature(self.paths)
        self.assertEqual(signature["folio"], "0.8.4")
        self.assertEqual(len(signature["patch"]), 64)

    def test_signature_rejects_unexpected_version_syntax(self):
        with patch.object(core, "run", return_value="folio unusual-version\n"):
            with self.assertRaises(core.WanoError): core.package_signature(self.paths)

    def test_failed_build_does_not_activate_integrations(self):
        with patch.object(core, "ensure_requirements"), patch.object(core, "install_package"), \
             patch.object(core, "build", side_effect=core.WanoError("build failed")), patch.object(core, "integrations") as activate:
            with self.assertRaises(core.WanoError): core.install(self.paths)
            activate.assert_not_called()

    def test_unchanged_verified_build_skips_rebuild(self):
        signature = {"folio": "0.8.4", "patch": "hash", "packages": "same"}
        core.atomic(self.paths.binary, b"binary", 0o755)
        core.write_json(self.paths.state / "build.json", {"signature": signature})
        with patch.object(core, "package_signature", return_value=signature), patch.object(core, "run") as execute:
            core.build(self.paths)
            execute.assert_not_called()

    def test_invalid_binary_health_does_not_raise(self):
        core.atomic(self.paths.binary, b"not an executable", 0o755)
        self.assertFalse(core.binary_healthy(self.paths.binary))

    def test_launch_falls_back_to_stock_without_losing_arguments(self):
        fallback = Path("/usr/bin/folio")
        with patch.object(core, "stock_binary", return_value=fallback), patch.object(core.os, "execv") as execute, \
             contextlib.redirect_stderr(io.StringIO()):
            core.launch(self.paths, ["--", "a folder with spaces"])
        execute.assert_called_once_with(fallback, [str(fallback), "a folder with spaces"])

    def test_desktop_and_dbus_exec_quote_spaces_and_percent_correctly(self):
        file = Path('/example/a "name" $value/100%/folio')
        self.assertIn('100%%', core.exec_quote(file, desktop=True))
        self.assertIn('100%', core.exec_quote(file))
        self.assertNotIn('100%%', core.exec_quote(file))
        self.assertIn('\\$', core.exec_quote(file))
        self.assertTrue(core.exec_quote(file).startswith('"'))

    def test_status_reports_deleted_or_modified_integrations(self):
        file = self.paths.bin / "folio"
        core.managed(self.paths, file, "generated")
        self.assertEqual(core.status(self.paths)["changed_integrations"], [])
        file.write_text("modified")
        self.assertEqual(core.status(self.paths)["changed_integrations"], [str(file)])
        file.unlink()
        self.assertEqual(core.status(self.paths)["changed_integrations"], [str(file)])

    def test_cli_forwards_native_flags(self):
        args = parser().parse_args(["launch", "--", "--file-manager-service"])
        self.assertEqual(args.arguments, ["--", "--file-manager-service"])

    def test_install_lock_prevents_two_repairs(self):
        with core.locked(self.paths):
            with self.assertRaises(core.WanoError):
                with core.locked(self.paths): pass


if __name__ == "__main__": unittest.main()
