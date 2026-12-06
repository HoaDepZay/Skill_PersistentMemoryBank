"""Behavioral checks for non-destructive setup and memory constraints."""

import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "full-project-context/scripts/contextctl.py"
spec = importlib.util.spec_from_file_location("contextctl", SCRIPT)
ctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ctl)


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="full-context-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def seed_memory(self):
        for filename in ctl.LIMITS:
            target = self.root / ".ai-context" / filename
            target.parent.mkdir(exist_ok=True)
            target.write_bytes((ctl.SKILL_ROOT / "assets/context" / filename).read_bytes())

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file()}

    def test_init_twice_preserves_user_memory_and_rule_text(self):
        rules = self.root / "AGENTS.md"
        prefix = b"\xef\xbb\xbf# Existing policy\r\nKeep user decisions.\r\n"
        rules.write_bytes(prefix)
        ctl.init_context(self.root)
        memory = self.root / ".ai-context/02-business-logic.md"
        memory.write_text("- USER-CONFIRMED: refunds require review.\n", encoding="utf-8")
        before = self.snapshot()
        self.assertEqual(ctl.init_context(self.root)["changed"], [])
        self.assertEqual(before, self.snapshot())
        self.assertTrue(rules.read_bytes().startswith(prefix))
        self.assertEqual(rules.read_text(encoding="utf-8").count(ctl.BEGIN), 1)
        self.assertTrue((self.root / ".agents/skills/full-project-context/scripts/contextctl.py").is_file())

    def test_bridge_refresh_preserves_prefix_suffix_and_crlf(self):
        rules = self.root / "AGENTS.md"
        prefix, suffix = "# Human rules\r\n\r\n", "\r\n\r\nHuman footer.\r\n"
        rules.write_bytes((prefix + ctl.BEGIN + "\r\nOld managed text.\r\n" + ctl.END + suffix).encode())
        updated = ctl.managed_bridge(rules, "").decode()
        self.assertTrue(updated.startswith(prefix))
        self.assertTrue(updated.endswith(suffix))
        self.assertNotIn("Old managed text.", updated)
        self.assertNotIn("\n", updated.replace("\r\n", ""))

    def test_malformed_markers_abort_before_any_writes(self):
        (self.root / "AGENTS.md").write_text(ctl.BEGIN, encoding="utf-8")
        before = self.snapshot()
        with self.assertRaises(ctl.ContextError):
            ctl.init_context(self.root)
        self.assertEqual(before, self.snapshot())

    def test_conflicting_agent_activation_is_preserved(self):
        rule = self.root / ".cursor/rules/full-project-context.mdc"
        rule.parent.mkdir(parents=True)
        rule.write_text("---\nalwaysApply: false\n---\nUser rule.\n", encoding="utf-8")
        before = self.snapshot()
        with self.assertRaises(ctl.ContextError):
            ctl.init_context(self.root)
        self.assertEqual(before, self.snapshot())

    def test_conflicting_local_skill_is_not_overwritten(self):
        target = self.root / ".agents/skills/full-project-context/SKILL.md"
        target.parent.mkdir(parents=True)
        target.write_text("Human-maintained skill.\n", encoding="utf-8")
        before = self.snapshot()
        with self.assertRaises(ctl.ContextError):
            ctl.init_context(self.root)
        self.assertEqual(before, self.snapshot())

    def test_install_is_repeatable_and_does_not_copy_project_memory(self):
        destination = self.root / "global/full-project-context"
        ctl.apply_plan(ctl.plan_copy(ctl.SKILL_ROOT, destination))
        self.assertEqual(ctl.plan_copy(ctl.SKILL_ROOT, destination), {})
        self.assertFalse((destination / ".ai-context").exists())
        (destination / "SKILL.md").write_text("User customization", encoding="utf-8")
        with self.assertRaises(ctl.ContextError):
            ctl.plan_copy(ctl.SKILL_ROOT, destination)

    def test_linked_skill_bootstrap_uses_existing_package_without_agents_copy(self):
        source = self.root / "full-project-context"
        ctl.apply_plan(ctl.plan_copy(ctl.SKILL_ROOT, source))
        ctl.init_context(self.root, "full-project-context")
        self.assertFalse((self.root / ".agents").exists())
        for relative in ctl.BRIDGES:
            text = (self.root / relative).read_text(encoding="utf-8")
            self.assertIn("`full-project-context/SKILL.md`", text)
            self.assertNotIn("`.agents/skills/full-project-context/SKILL.md`", text)
        self.assertEqual(ctl.init_context(self.root, "full-project-context")["changed"], [])

    def test_linked_skill_must_be_complete_and_inside_project(self):
        with self.assertRaises(ctl.ContextError):
            ctl.init_context(self.root, "../outside-skill")
        with self.assertRaises(ctl.ContextError):
            ctl.init_context(self.root, "missing-skill")
        self.assertFalse((self.root / ".ai-context").exists())

    def test_symlink_escape_cannot_write_outside_project(self):
        outside = self.root / "outside"
        outside.mkdir()
        project = self.root / "project"
        project.mkdir()
        try:
            (project / ".ai-context").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("OS does not permit creating symlinks")
        with self.assertRaises(ctl.ContextError):
            ctl.init_context(project)
        self.assertEqual(list(outside.iterdir()), [])

    def test_missing_memory_and_no_tokenizer_are_reported(self):
        with patch.object(ctl, "offline_token_count", side_effect=ImportError):
            report, code = ctl.check_context(self.root, True)
        self.assertEqual(code, 1)
        self.assertEqual(sum("Missing memory file" in e for e in report["errors"]), 5)
        self.assertTrue(any("--strict-tokens" in e for e in report["errors"]))
        self.assertFalse(report["tokens"]["exact"])

    def test_line_format_and_completed_task_limits_are_enforced(self):
        self.seed_memory()
        (self.root / ".ai-context/01-tech-and-architecture.md").write_text("Paragraph\n" + "- fact\n" * 120, encoding="utf-8")
        (self.root / ".ai-context/05-next-steps.md").write_text("- [x] finished\n" * 6, encoding="utf-8")
        report, code = ctl.check_context(self.root, False)
        self.assertEqual(code, 1)
        self.assertTrue(any("Line limit" in e for e in report["errors"]))
        self.assertTrue(any("bullets" in e for e in report["errors"]))
        self.assertTrue(any("five completed" in e for e in report["errors"]))

    def test_combined_600_lines_fail_even_when_individual_limits_pass(self):
        self.seed_memory()
        for filename, limit in ctl.LIMITS.items():
            first = "- Handoff Summary\n" if filename.startswith("04-") else "- fact\n"
            (self.root / ".ai-context" / filename).write_text(first + "- fact\n" * (limit - 1), encoding="utf-8")
        report, code = ctl.check_context(self.root, False)
        self.assertEqual(code, 1)
        self.assertEqual(report["total_lines"], 600)
        self.assertTrue(any("below 600" in e for e in report["errors"]))
        self.assertFalse(any("Line limit exceeded" in e for e in report["errors"]))

    def test_measured_token_overflow_fails(self):
        self.seed_memory()
        with patch.object(ctl, "offline_token_count", return_value=3001):
            report, code = ctl.check_context(self.root, True)
        self.assertEqual(code, 1)
        self.assertTrue(report["tokens"]["exact"])
        self.assertTrue(any("Token budget exceeded" in e for e in report["errors"]))

    def test_inventory_works_without_git_and_excludes_common_secret_paths(self):
        (self.root / "package.json").write_text("{}", encoding="utf-8")
        (self.root / ".env").write_text("PRIVATE=value", encoding="utf-8")
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules/noise.js").write_text("ignored", encoding="utf-8")
        with patch.object(ctl, "git_output", return_value=None):
            report = ctl.inventory(self.root, 250)
        self.assertFalse(report["git"]["available"])
        self.assertIn("package.json", report["candidates"]["manifests"])
        self.assertNotIn(".env", report["files"])
        self.assertFalse(any("node_modules" in p for p in report["files"]))

    @unittest.skipUnless(shutil.which("git"), "Git unavailable")
    def test_git_inventory_includes_modified_deleted_renamed_and_untracked(self):
        def git(*args):
            return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True,
                                  env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull})
        git("init", "-q")
        for name in ("modify.txt", "delete.txt", "rename.txt"):
            (self.root / name).write_text("before\n", encoding="utf-8")
        git("add", ".")
        git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
        (self.root / "modify.txt").write_text("after\n", encoding="utf-8")
        (self.root / "delete.txt").unlink()
        git("mv", "rename.txt", "renamed.txt")
        (self.root / "new.txt").write_text("new\n", encoding="utf-8")
        report = ctl.inventory(self.root, 250)
        self.assertTrue(report["git"]["available"])
        status = "\n".join(report["git"]["status"])
        for name in ("modify.txt", "delete.txt", "renamed.txt", "new.txt"):
            self.assertIn(name, status)
        self.assertEqual(len(report["git"]["recent_commits"]), 1)

    def test_cli_handles_project_path_with_spaces_and_unicode(self):
        project = self.root / "dự án mẫu"
        project.mkdir()
        result = subprocess.run([sys.executable, str(SCRIPT), "inventory", "--root", str(project)],
                                capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("dự án mẫu", result.stdout)

    def test_combined_install_preflights_project_conflicts(self):
        project = self.root / "project"
        project.mkdir()
        (project / "AGENTS.md").write_text(ctl.BEGIN, encoding="utf-8")
        destination = self.root / "global/full-project-context"
        result = subprocess.run([sys.executable, str(SCRIPT), "install", "--destination", str(destination), "--project-root", str(project)], capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(destination.exists())
        self.assertFalse((project / ".ai-context").exists())

    def test_combined_install_creates_global_and_project_copies(self):
        project = self.root / "project"
        project.mkdir()
        destination = self.root / "global/full-project-context"
        result = subprocess.run([sys.executable, str(SCRIPT), "install", "--destination", str(destination), "--project-root", str(project)], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((destination / "SKILL.md").read_bytes(), (project / ".agents/skills/full-project-context/SKILL.md").read_bytes())
        self.assertTrue((project / ".ai-context/04-current-state.md").is_file())


if __name__ == "__main__":
    unittest.main()
