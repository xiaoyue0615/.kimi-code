from __future__ import annotations

import json
from pathlib import Path
import unittest

from runtime.packaging import build_package
from tests.support import PLUGIN_ROOT


EXPECTED_SKILLS = {"start", "evo", "research-methods", "evidence-rules", "review-policy"}
EXPECTED_AGENTS = {
    "research-lead", "data-researcher", "business-analyst", "financial-analyst", "valuation-analyst",
    "critic-lead", "source-critic", "calculation-critic", "valuation-critic", "analytical-critic",
    "evo-reviewer",
}
ANALYSTS = ["data-researcher", "business-analyst", "financial-analyst", "valuation-analyst"]
CRITICS = ["source-critic", "calculation-critic", "valuation-critic", "analytical-critic"]


def frontmatter(path: Path):
    text = path.read_text(encoding="utf-8")
    self_closing = text.startswith("---\n") and "\n---\n" in text[4:]
    if not self_closing:
        raise AssertionError(f"Missing frontmatter: {path}")
    raw, body = text[4:].split("\n---\n", 1)
    result = {}
    for line in raw.splitlines():
        key, value = line.split(":", 1)
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            value = [item.strip() for item in value[1:-1].split(",") if item.strip()]
        result[key.strip()] = value
    return result, body


class PluginWorkflowContractTests(unittest.TestCase):
    def test_manifest_identity_paths_and_hooks(self):
        manifest = json.loads((PLUGIN_ROOT / "kimi.plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], "zxy")
        self.assertEqual(manifest["interface"]["displayName"], "ZXY Research")
        self.assertEqual(manifest["commands"], "./commands/")
        self.assertEqual(manifest["skills"], "./skills/")
        self.assertEqual(manifest["agents"], "./agents/")
        self.assertEqual([hook["event"] for hook in manifest["hooks"]], ["SubagentStart", "SubagentStop"])
        for hook in manifest["hooks"]:
            self.assertEqual(hook["command"], "python ./runtime/cli.py record-hook")
        self.assertNotIn("host-capability probe", manifest["description"])

    def test_exact_command_stems_and_skill_loading(self):
        command_dir = PLUGIN_ROOT / "commands"
        self.assertEqual({path.stem for path in command_dir.glob("*.md")}, {"start", "evo"})
        for name in ("start", "evo"):
            metadata, body = frontmatter(command_dir / f"{name}.md")
            self.assertTrue(metadata["description"])
            self.assertIn(f"Load the `zxy:{name}` Skill", body)
            self.assertIn("$ARGUMENTS", body)
        self.assertIn("actual current research project root", (command_dir / "start.md").read_text(encoding="utf-8"))
        self.assertIn("explicit evidence manifest", (command_dir / "evo.md").read_text(encoding="utf-8"))

    def test_all_skills_have_directory_contracts(self):
        skill_root = PLUGIN_ROOT / "skills"
        self.assertEqual({path.parent.name for path in skill_root.glob("*/SKILL.md")}, EXPECTED_SKILLS)
        for name in EXPECTED_SKILLS:
            metadata, body = frontmatter(skill_root / name / "SKILL.md")
            self.assertEqual(metadata["name"], name)
            self.assertTrue(metadata["description"])
            self.assertTrue(body.strip())
        start = (skill_root / "start/SKILL.md").read_text(encoding="utf-8")
        self.assertIn('"${KIMI_SKILL_DIR}/../../runtime/cli.py"', start)
        for operation in ("init", "resume", "dispatch", "submit", "integrate", "complete-review", "finalize", "enforce-deadline", "verify-package", "approve", "activate-update"):
            self.assertIn(operation, start)
        self.assertIn("zxy.input-manifest/v1", start)
        self.assertIn("zxy.source-snapshot/v1", start)
        self.assertIn("Never resume a Critic lead", start)
        self.assertNotIn("host-capability probe", start)
        evo = (skill_root / "evo/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("development workspace", evo)
        self.assertIn('"${KIMI_SKILL_DIR}/../../runtime/cli.py"', evo)
        for operation in (
            "evo-capture", "evo-diagnose", "evo-candidate", "evo-evaluate",
            "evo-review", "evo-decide", "evo-rollback",
        ):
            self.assertIn(operation, evo)
        self.assertIn("passing **final** evaluation", evo)
        self.assertIn("Reserved cases cannot be used for diagnosis or tuning", evo)
        self.assertIn("fresh `evo-reviewer`", evo)
        self.assertIn("model_improvement_status` as `pending", evo)
        self.assertIn("Live-model cases require `live` evidence", evo)
        self.assertNotIn("does not implement evaluation", evo)
        self.assertIn("zxy.evo-diagnosis/v2", evo)
        self.assertIn("7–24 changed files", evo)
        self.assertIn("262,144 changed-byte limit", evo)
        self.assertIn("must never automatically trigger Evo", evo)

    def test_normal_start_has_no_automatic_evo_workflow(self):
        start = (PLUGIN_ROOT / "skills/start/SKILL.md").read_text(encoding="utf-8")
        controller = (PLUGIN_ROOT / "runtime/controller.py").read_text(encoding="utf-8")
        manifest = json.loads((PLUGIN_ROOT / "kimi.plugin.json").read_text(encoding="utf-8"))
        for operation in ("evo-capture", "evo-diagnose", "evo-candidate", "evo-evaluate", "evo-review", "evo-decide"):
            self.assertNotIn(operation, start)
            self.assertNotIn(operation, controller)
        self.assertNotIn("EvoManager", controller)
        for hook in manifest["hooks"]:
            self.assertIn("record-hook", hook["command"])
            self.assertNotIn("evo-", hook["command"])

    def test_agent_inventory_allowlists_and_read_only_evo_reviewer(self):
        agent_root = PLUGIN_ROOT / "agents"
        self.assertEqual({path.stem for path in agent_root.glob("*.md")}, EXPECTED_AGENTS)
        parsed = {}
        for name in EXPECTED_AGENTS:
            metadata, body = frontmatter(agent_root / f"{name}.md")
            self.assertTrue(metadata["description"])
            self.assertTrue(metadata["tools"])
            self.assertTrue(body.strip())
            parsed[name] = (metadata, body)
        self.assertEqual(parsed["research-lead"][0]["subagents"], ANALYSTS)
        self.assertEqual(parsed["critic-lead"][0]["subagents"], CRITICS)
        for name in ANALYSTS + CRITICS:
            self.assertNotIn("subagents", parsed[name][0])
            self.assertIn("only the request's `output_path`", parsed[name][1])
        self.assertIn("never invent an ID", parsed["critic-lead"][1])
        self.assertIn("do not submit or invent one", parsed["research-lead"][1])
        evo_tools = set(parsed["evo-reviewer"][0]["tools"])
        self.assertTrue(evo_tools <= {"Read", "Grep", "Glob"})
        self.assertNotIn("subagents", parsed["evo-reviewer"][0])
        self.assertIn("no authority to adopt, retain, install, roll back", parsed["evo-reviewer"][1])

    def test_package_hashes_all_workflow_files_and_readme_documents_interfaces(self):
        release = build_package(PLUGIN_ROOT)
        paths = {item["path"] for item in release["files"]}
        for name in EXPECTED_AGENTS:
            self.assertIn(f"agents/{name}.md", paths)
        for name in EXPECTED_SKILLS:
            self.assertIn(f"skills/{name}/SKILL.md", paths)
        self.assertIn("runtime/inputs.py", paths)
        self.assertEqual([item["path"] for item in release["files"]], sorted(paths))
        readme = (PLUGIN_ROOT / "README.md").read_text(encoding="utf-8")
        for command in ("/zxy:start", "/zxy:evo", "/plugins info zxy"):
            self.assertIn(command, readme)
        self.assertIn("zxy.input-manifest/v1", readme)
        self.assertIn("zxy.source-snapshot/v1", readme)
        self.assertIn("No converted source snapshot is generated", readme)
        self.assertIn("not proof of live delegation", readme)


if __name__ == "__main__":
    unittest.main()
