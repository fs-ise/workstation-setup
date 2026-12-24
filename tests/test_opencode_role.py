"""Focused checks for the OpenCode role's Fedora prerequisites."""

import hashlib
import json
import re
import subprocess
import sys
import tempfile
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
MAIN_TASKS = yaml.safe_load(TASKS)
PLUGIN_CHECK_SCRIPT = ROOT / "roles/opencode/files/opencode_plugin_configured.py"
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
DEFAULTS_TEXT = (ROOT / "roles/opencode/defaults/main.yml").read_text(encoding="utf-8")
SHARED_SKILLS_TASKS = yaml.safe_load(
    (ROOT / "roles/opencode/tasks/shared_skills.yml").read_text(encoding="utf-8")
)
SKILLS_DIR = ROOT / "roles/opencode/files/skills"
SKILL_ID_PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# Unmodified upstream skills: ID -> (upstream commit, SHA-256 of SKILL.md).
UPSTREAM_SKILLS = {
    # skills/git-commit/SKILL.md in github/awesome-copilot.
    "git-commit": (
        "a8940549dcf7258a2cdaa0b7fc9a9ac7fceec466",
        "a95bb7e996516a1c73df745b0598ba650d7161eb1da559712e8fabb5dacb7c5c",
    ),
    # plugin/skills/citation-check/SKILL.md in scdenney/open-science-skills.
    "citation-check": (
        "e7c76a60bc72a234c0982850b43f54b3e085b55d",
        "7f97ce99656c3cb6cda983d052245f4540d4aad972a657917982ecf2bf01791c",
    ),
}
SYSTEM_CONFIG_PATH = ROOT / "roles/opencode/files/system-opencode.json"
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

    def test_opencode_2_replaces_the_opencode_1_npm_package(self):
        self.assertEqual("@opencode/cli", DEFAULTS["opencode_npm_package"])
        self.assertEqual("opencode-ai", DEFAULTS["opencode_legacy_npm_package"])

        npm_tasks = [
            task["community.general.npm"]
            for task in MAIN_TASKS
            if "community.general.npm" in task
        ]
        self.assertEqual(
            [
                ("{{ opencode_legacy_npm_package }}", "absent"),
                ("{{ opencode_npm_package }}", "present"),
            ],
            [(npm["name"], npm["state"]) for npm in npm_tasks],
        )
        for npm in npm_tasks:
            self.assertTrue(npm["global"])

        self.assertIn("`@opencode/cli`", DOCS)
        self.assertIn("`opencode-ai`", DOCS)

    def test_voice_plugin_is_added_only_when_missing(self):
        tasks = {task["name"]: task for task in MAIN_TASKS}

        check = tasks["Check OpenCode global configuration for the Voice plugin"]
        script = check["ansible.builtin.script"]
        self.assertTrue(script["cmd"].startswith("opencode_plugin_configured.py "))
        self.assertIn("target_home ~ '/.config/opencode'", script["cmd"])
        self.assertIn("opencode_voice_plugin | quote", script["cmd"])
        self.assertEqual("python3", script["executable"])
        self.assertFalse(check["changed_when"])
        self.assertEqual(
            "opencode_voice_plugin_configured.rc not in [0, 1]", check["failed_when"]
        )
        self.assertEqual("{{ target_user }}", check["become_user"])

        install = tasks["Install OpenCode Voice plugin for the target user"]
        self.assertEqual(
            ["opencode", "plugin", "add", "{{ opencode_voice_plugin }}"],
            install["ansible.builtin.command"]["argv"],
        )
        self.assertEqual("opencode_voice_plugin_configured.rc == 1", install["when"])
        self.assertEqual("{{ target_user }}", install["become_user"])
        self.assertIn("opencode plugin add", DOCS)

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

    def test_shared_skill_list_matches_the_vendored_skill_directories(self):
        shared = DEFAULTS["opencode_shared_skills"]
        retired = DEFAULTS["opencode_retired_shared_skills"]
        self.assertEqual(len(shared), len(set(shared)))
        self.assertEqual(
            sorted(shared),
            sorted(path.name for path in SKILLS_DIR.iterdir() if path.is_dir()),
        )
        self.assertEqual([], [path.name for path in SKILLS_DIR.iterdir() if path.is_file()])
        for skill_id in retired:
            with self.subTest(retired=skill_id):
                self.assertIsNotNone(SKILL_ID_PATTERN.fullmatch(skill_id))
                self.assertNotIn(skill_id, shared)

    def test_shared_skills_have_portable_frontmatter(self):
        for skill_id in DEFAULTS["opencode_shared_skills"]:
            with self.subTest(skill=skill_id):
                self.assertIsNotNone(SKILL_ID_PATTERN.fullmatch(skill_id))
                self.assertLessEqual(len(skill_id), 64)

                text = (SKILLS_DIR / skill_id / "SKILL.md").read_text(encoding="utf-8")
                self.assertTrue(text.startswith("---\n"))
                frontmatter = yaml.safe_load(text.split("---\n", 2)[1])
                self.assertEqual(skill_id, frontmatter["name"])
                self.assertIsInstance(frontmatter["description"], str)
                self.assertTrue(frontmatter["description"].strip())
                self.assertLessEqual(len(frontmatter["description"]), 1024)

    def test_upstream_skills_are_pinned_to_the_upstream_files(self):
        for skill_id, (commit, sha256) in UPSTREAM_SKILLS.items():
            with self.subTest(skill=skill_id):
                self.assertEqual(
                    sha256,
                    hashlib.sha256(
                        (SKILLS_DIR / skill_id / "SKILL.md").read_bytes()
                    ).hexdigest(),
                )
                self.assertIn(commit, DEFAULTS_TEXT)
                self.assertIn(commit, DOCS)
                self.assertIn(sha256, DOCS)

    def test_shared_skills_are_installed_for_opencode_and_claude_code(self):
        self.assertIn("import_tasks: shared_skills.yml", TASKS)
        self.assertEqual("/etc/opencode", DEFAULTS["opencode_system_config_dir"])
        self.assertEqual("/etc/claude-code", DEFAULTS["opencode_claude_code_managed_dir"])

        for task in SHARED_SKILLS_TASKS:
            with self.subTest(task=task["name"]):
                self.assertNotIn("become_user", task)

        directory = next(
            task
            for task in SHARED_SKILLS_TASKS
            if task.get("ansible.builtin.file", {}).get("state") == "directory"
        )
        self.assertEqual(
            {"state": "directory", "owner": "root", "group": "root", "mode": "0755"},
            {key: directory["ansible.builtin.file"][key] for key in ("state", "owner", "group", "mode")},
        )
        self.assertEqual(
            [
                "{{ opencode_system_config_dir }}",
                "{{ opencode_system_config_dir }}/skills",
                "{{ opencode_claude_code_managed_dir }}",
                "{{ opencode_claude_code_managed_dir }}/.claude",
                "{{ opencode_claude_code_managed_dir }}/.claude/skills",
            ],
            directory["loop"],
        )

        install = next(
            task
            for task in SHARED_SKILLS_TASKS
            if task.get("ansible.builtin.copy", {}).get("src") == "skills/{{ item }}/"
        )
        self.assertEqual("{{ opencode_shared_skills }}", install["loop"])
        self.assertEqual(
            {
                "src": "skills/{{ item }}/",
                "dest": "{{ opencode_system_config_dir }}/skills/{{ item }}/",
                "owner": "root",
                "group": "root",
                "mode": "0644",
                "directory_mode": "0755",
            },
            install["ansible.builtin.copy"],
        )

        link = next(
            task
            for task in SHARED_SKILLS_TASKS
            if task.get("ansible.builtin.file", {}).get("state") == "link"
        )
        self.assertEqual("{{ opencode_shared_skills }}", link["loop"])
        self.assertEqual(
            {
                "src": "{{ opencode_system_config_dir }}/skills/{{ item }}",
                "path": "{{ opencode_claude_code_managed_dir }}/.claude/skills/{{ item }}",
                "state": "link",
                "owner": "root",
                "group": "root",
            },
            link["ansible.builtin.file"],
        )

    def test_retired_skills_are_validated_before_removal_from_both_directories(self):
        names = [task["name"] for task in SHARED_SKILLS_TASKS]
        id_check = SHARED_SKILLS_TASKS[0]
        overlap_check = SHARED_SKILLS_TASKS[1]

        self.assertEqual(
            "{{ opencode_shared_skills + opencode_retired_shared_skills }}",
            id_check["loop"],
        )
        self.assertIn(
            "item is match('^[a-z0-9]+(-[a-z0-9]+)*$')",
            id_check["ansible.builtin.assert"]["that"],
        )
        self.assertIn(
            "opencode_shared_skills | intersect(opencode_retired_shared_skills) | length == 0",
            overlap_check["ansible.builtin.assert"]["that"],
        )

        removals = [
            task
            for task in SHARED_SKILLS_TASKS
            if task.get("ansible.builtin.file", {}).get("state") == "absent"
        ]
        self.assertEqual(
            [
                "{{ opencode_claude_code_managed_dir }}/.claude/skills/{{ item }}",
                "{{ opencode_system_config_dir }}/skills/{{ item }}",
            ],
            [task["ansible.builtin.file"]["path"] for task in removals],
        )
        for task in removals:
            with self.subTest(task=task["name"]):
                self.assertEqual("{{ opencode_retired_shared_skills }}", task["loop"])
                self.assertGreater(names.index(task["name"]), 1)

    def test_system_config_is_installed_with_a_backup(self):
        config = next(
            task
            for task in SHARED_SKILLS_TASKS
            if task.get("ansible.builtin.copy", {}).get("src") == "system-opencode.json"
        )
        self.assertEqual(
            {
                "src": "system-opencode.json",
                "dest": "{{ opencode_system_config_dir }}/opencode.json",
                "owner": "root",
                "group": "root",
                "mode": "0644",
                "backup": True,
            },
            config["ansible.builtin.copy"],
        )

    def test_system_config_only_asks_before_git_commit(self):
        config = json.loads(SYSTEM_CONFIG_PATH.read_text(encoding="utf-8"))

        self.assertEqual({"$schema", "permissions"}, set(config))
        self.assertEqual("https://opencode.ai/config.json", config["$schema"])
        self.assertEqual(
            [
                {"action": "shell", "resource": "git commit *", "effect": "ask"},
                {"action": "shell", "resource": "git -C * commit *", "effect": "ask"},
            ],
            config["permissions"],
        )

    def test_docs_explain_the_shared_skills(self):
        for expected in (
            "## Shared skills",
            "/etc/opencode/skills/<id>/",
            "/etc/claude-code/.claude/skills/<id>",
            "/etc/opencode/opencode.json",
            "opencode_shared_skills",
            "opencode_retired_shared_skills",
            "roles/opencode/files/skills/<id>/SKILL.md",
            "opencode api get /api/skill",
            "claude plugin validate",
            "@git-commit",
            "Conventional Commits",
            '"agents"',
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, DOCS)

        for skill_id in DEFAULTS["opencode_shared_skills"]:
            with self.subTest(skill=skill_id):
                self.assertIn(f"`{skill_id}`", DOCS)


class OpenCodePluginCheckTests(unittest.TestCase):
    PACKAGE = "@hxnnxs/opencode-voice"

    def check(self, files):
        with tempfile.TemporaryDirectory() as config_dir:
            for name, content in files.items():
                (Path(config_dir) / name).write_text(content, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-I", str(PLUGIN_CHECK_SCRIPT), config_dir, self.PACKAGE],
                capture_output=True,
                text=True,
                check=False,
            )
        return result.returncode

    def test_listed_plugins_are_detected(self):
        cases = {
            "opencode 2 json": {"opencode.json": '{"plugins": ["@hxnnxs/opencode-voice"]}'},
            "jsonc with comments and trailing commas": {
                "opencode.jsonc": (
                    "{\n"
                    "  // user comment\n"
                    '  "$schema": "https://opencode.ai/config.json", /* block */\n'
                    '  "plugins": ["@hxnnxs/opencode-voice",],\n'
                    "}\n"
                )
            },
            "opencode 1 plugin key": {"opencode.json": '{"plugin": ["@hxnnxs/opencode-voice"]}'},
            "pinned version": {"opencode.json": '{"plugins": ["@hxnnxs/opencode-voice@1.0.0"]}'},
            "object entry": {
                "opencode.json": (
                    '{"plugins": [{"package": "@hxnnxs/opencode-voice", "options": {}}]}'
                )
            },
            "opencode 1 tuple entry": {
                "opencode.json": '{"plugin": [["@hxnnxs/opencode-voice", {}]]}'
            },
            "listed only in jsonc": {
                "opencode.json": '{"plugins": []}',
                "opencode.jsonc": '{"plugins": ["@hxnnxs/opencode-voice"]}',
            },
        }
        for name, files in cases.items():
            with self.subTest(name):
                self.assertEqual(0, self.check(files))

    def test_missing_plugins_are_reported(self):
        cases = {
            "no configuration": {},
            "other plugin": {"opencode.json": '{"plugins": ["opencode-other"]}'},
            "similar package name": {
                "opencode.json": '{"plugins": ["@hxnnxs/opencode-voice-extra"]}'
            },
            "url in a string is not a comment": {
                "opencode.jsonc": '{"$schema": "https://opencode.ai/config.json"}'
            },
            "commented-out entry": {
                "opencode.jsonc": (
                    '{\n  // "plugins": ["@hxnnxs/opencode-voice"]\n  "plugins": []\n}\n'
                )
            },
        }
        for name, files in cases.items():
            with self.subTest(name):
                self.assertEqual(1, self.check(files))

    def test_unparseable_configuration_fails(self):
        self.assertEqual(2, self.check({"opencode.json": '{"plugins": ['}))


if __name__ == "__main__":
    unittest.main()
