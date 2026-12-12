"""Focused checks for the OpenCode role's Fedora prerequisites."""

import hashlib
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = yaml.safe_load(
    (ROOT / "roles/opencode/defaults/main.yml").read_text(encoding="utf-8")
)
THUNDERBIRD_MCP_DEFAULTS = yaml.safe_load(
    (ROOT / "roles/thunderbird_mcp/defaults/main.yml").read_text(encoding="utf-8")
)
TASKS = (ROOT / "roles/opencode/tasks/main.yml").read_text(encoding="utf-8")
GUIDELINE_TASKS = yaml.safe_load(
    (ROOT / "roles/opencode/tasks/agent_guidelines.yml").read_text(encoding="utf-8")
)
GUIDELINES_PATH = ROOT / "roles/opencode/files/karpathy-guidelines.md"
GUIDELINES = GUIDELINES_PATH.read_text(encoding="utf-8")
# SHA-256 of CLAUDE.md in multica-ai/andrej-karpathy-skills at commit
# 2c606141936f1eeef17fa3043a72095b4765b9c2.
UPSTREAM_GUIDELINES_SHA256 = (
    "694a2d721e41c385f3db492838c23299826df5ba9809e3b0721aac70021e196a"
)
DOCS = (ROOT / "docs/opencode.qmd").read_text(encoding="utf-8")


class OpenCodeRoleTests(unittest.TestCase):
    def test_uses_the_versioned_nodejs_runtime_shared_with_thunderbird_mcp(self):
        expected_runtime_packages = [
            "nodejs22",
            "nodejs22-bin",
            "nodejs22-npm",
        ]
        opencode_runtime_packages = [
            package
            for package in DEFAULTS["opencode_dependencies"]
            if package.startswith("nodejs") or package == "npm"
        ]
        thunderbird_runtime_packages = [
            package
            for package in THUNDERBIRD_MCP_DEFAULTS[
                "thunderbird_mcp_managed_dnf_packages"
            ]
            if package.startswith("nodejs")
        ]

        self.assertEqual(expected_runtime_packages, opencode_runtime_packages)
        self.assertEqual(expected_runtime_packages, thunderbird_runtime_packages)
        self.assertNotIn("nodejs", DEFAULTS["opencode_dependencies"])
        self.assertNotIn("npm", DEFAULTS["opencode_dependencies"])

    def test_dnf_audit_tracks_the_opencode_dependency_list(self):
        self.assertEqual(
            "{{ opencode_dependencies + [opencode_claude_code_package] }}",
            DEFAULTS["opencode_managed_dnf_packages"],
        )
        self.assertIn("patchutils", DEFAULTS["opencode_dependencies"])
        self.assertEqual("claude-code", DEFAULTS["opencode_claude_code_package"])
        self.assertIn("patchutils", DOCS)

    def test_opencode_is_installed_globally_through_npm(self):
        self.assertIn("community.general.npm:", TASKS)
        self.assertIn('name: "{{ opencode_npm_package }}"', TASKS)
        self.assertIn("global: true", TASKS)
        self.assertIn("versioned Node.js 22 runtime and npm packages", DOCS)

    def test_claude_code_is_installed_from_anthropics_signed_dnf_repo(self):
        self.assertIn("ansible.builtin.rpm_key:", TASKS)
        self.assertIn(
            'fingerprint: "{{ opencode_claude_code_signing_key_fingerprint }}"',
            TASKS,
        )
        self.assertIn("ansible.builtin.yum_repository:", TASKS)
        self.assertIn("gpgcheck: true", TASKS)
        self.assertIn("ansible.builtin.dnf:", TASKS)
        self.assertIn('name: "{{ opencode_claude_code_package }}"', TASKS)
        self.assertIn("claude --version", TASKS)
        self.assertEqual(
            "https://downloads.claude.ai/claude-code/rpm/stable",
            DEFAULTS["opencode_claude_code_repo_baseurl"],
        )

    def test_docs_explain_claude_agent_login_and_verification(self):
        for expected in (
            "2.1.248 or later",
            "claude auth login",
            "Claude Agent",
            "`/connect`",
            "`/models`",
            "claude doctor",
            "sudo dnf upgrade claude-code",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, DOCS)

    def test_global_agent_guidelines_are_deployed_for_target_user(self):
        self.assertIn("import_tasks: agent_guidelines.yml", TASKS)

        copy_tasks = [
            task for task in GUIDELINE_TASKS if "ansible.builtin.copy" in task
        ]
        self.assertEqual(2, len(copy_tasks))
        self.assertEqual(
            {
                "{{ opencode_guidelines_home }}/.config/opencode/AGENTS.md",
                "{{ opencode_guidelines_home }}/.claude/CLAUDE.md",
            },
            {task["ansible.builtin.copy"]["dest"] for task in copy_tasks},
        )

        for task in copy_tasks:
            copy = task["ansible.builtin.copy"]
            self.assertEqual("karpathy-guidelines.md", copy["src"])
            self.assertEqual("{{ target_user }}", copy["owner"])
            self.assertEqual("{{ target_user }}", copy["group"])
            self.assertEqual("0644", copy["mode"])
            self.assertTrue(copy["backup"])
            self.assertEqual("{{ target_user }}", task["become_user"])

        for principle in (
            "Think Before Coding",
            "Simplicity First",
            "Surgical Changes",
            "Goal-Driven Execution",
        ):
            with self.subTest(principle=principle):
                self.assertIn(principle, GUIDELINES)

        self.assertEqual(
            UPSTREAM_GUIDELINES_SHA256,
            hashlib.sha256(GUIDELINES_PATH.read_bytes()).hexdigest(),
        )

        self.assertIn("target_user", DOCS)
        self.assertIn(".config/opencode/AGENTS.md", DOCS)
        self.assertIn(".claude/CLAUDE.md", DOCS)


if __name__ == "__main__":
    unittest.main()
