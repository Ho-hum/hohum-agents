"""Local workflow integration checks using real temporary repositories and fake CLIs."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_scripts import SCRIPTS_DIR, _git, _init_repo, _make_fake_runner, _run_delegate, delegate

FLOW = SCRIPTS_DIR / "workflow.py"


class ReceiptTests(unittest.TestCase):
    def test_explicit_fields_only(self):
        for reply in ("Tests: PASS", "I cannot give this a PASS.", "Previous verdict: PASS",
                      "Verdict: PASS\nCorrection - Verdict: FAIL", "Verdict: PASS\nVerdict: PASS",
                      "~~~\nVerdict: PASS\n~~~", "F1: ADDRESSED", "F1: NOT ADDRESSED\nVerdict: PASS"):
            with self.subTest(reply=reply):
                self.assertIsNone(delegate.extract_checker_verdict(reply))
        self.assertEqual(delegate.extract_checker_verdict("F1: ADDRESSED\nVerdict: PASS"), "PASS")
        self.assertEqual(delegate.extract_checker_verdict("结论：FAIL"), "FAIL")
        self.assertEqual(delegate.extract_builder_status("STATUS: NEEDS_CONTEXT"), "NEEDS_CONTEXT")
        self.assertIsNone(delegate.extract_builder_status("STATUS: DONE\nSTATUS: BLOCKED"))


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.base = _init_repo(self.repo)
        self.agent = self.repo / ".agent"
        self.agent.mkdir()
        self.check = [sys.executable, "-c", "print('ok')"]
        self.plan = {"base": self.base, "level": "M", "fast": self.check,
                     "tasks": {"build": {"owns": ["app.py"], "accept": "print a number"}}}
        self.write_plan()

    def write_plan(self):
        (self.agent / "workflow.json").write_text(json.dumps(self.plan), encoding="utf-8")

    def command(self, *args, rc=0):
        proc = subprocess.run([sys.executable, str(FLOW), "--cwd", str(self.repo), *args],
                              capture_output=True, text=True, encoding="utf-8", timeout=40)
        self.assertEqual(proc.returncode, rc, msg=proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def commit(self, name="app.py", value="print(1)\n"):
        (self.repo / name).write_text(value, encoding="utf-8")
        _git(self.repo, "add", name)
        _git(self.repo, "commit", "-m", "change " + name)
        return _git(self.repo, "rev-parse", "HEAD")

    def review(self, name="build", reply="Verdict: PASS", rc=0):
        fake = _make_fake_runner(self.tmp, "checker", f"""
import json, sys
prompt = sys.stdin.read()
assert "review-" in prompt
print(json.dumps({{"type": "item.completed", "item": {{"type":"agent_message","text":{reply!r}}}}}))
print(json.dumps({{"type":"turn.completed"}}))
""")
        actual, out = _run_delegate(self.repo, "checker", env_extra={"CODEX_BIN": str(fake)},
                                    extra_args=["--task", name])
        self.assertEqual(actual, rc, msg=out)
        return out

    def build(self, body, rc=0):
        fake = _make_fake_runner(self.tmp, "writer", """
import json, sys, subprocess
from pathlib import Path
_ = sys.stdin.read()
""" + body + """
print(json.dumps({"type":"final","sessionId":"builder1","text":"STATUS: DONE"}))
""")
        actual, out = _run_delegate(self.repo, "builder", env_extra={"DSH_BIN": str(fake)},
                                    extra_args=["--task", "build"])
        self.assertEqual(actual, rc, msg=out)
        return out

    def test_handoff_and_stale_head(self):
        out = self.build("""
Path('app.py').write_text('print(2)')
subprocess.run(['git','commit','-am','build'],check=True,capture_output=True)
""")
        self.assertEqual(out["ownership"]["touched"], ["app.py"])
        self.assertEqual(out["task_state"], "built")
        self.review(rc=2)
        self.command("verify", "build", "--", *self.check)
        self.assertFalse(self.command("gate", rc=1)["deliverable"])
        self.assertEqual(self.review()["task_state"], "accepted")
        self.assertTrue(self.command("gate")["deliverable"])
        self.commit()
        self.assertEqual(self.command("gate", rc=1)["tasks"]["build"], "reverify")

    def test_dirty_overlap_before_launch_and_preserve_other_dirty_files(self):
        (self.repo / "app.py").write_text("wip", encoding="utf-8")
        out = self.build("Path('launched').touch()\n", rc=2)
        self.assertIn("overlap", out["error"])
        self.assertFalse((self.repo / "launched").exists())
        self.assertEqual((self.repo / "app.py").read_text(), "wip")
        self.plan["tasks"]["build"]["owns"] = ["other.py"]
        self.write_plan()
        out = self.build("Path('app.py').write_text('different')\n", rc=1)
        self.assertEqual(out["ownership"]["violations"], ["app.py"])
        self.assertEqual(out["task_state"], "blocked")
        self.assertEqual((self.repo / "app.py").read_text(), "different")

    def test_rename_outside_ownership_in_commit(self):
        out = self.build("""
subprocess.run(['git','mv','app.py','new.py'],check=True)
subprocess.run(['git','commit','-m','rename'],check=True,capture_output=True)
""", rc=1)
        self.assertEqual(out["ownership"]["violations"], ["new.py"])
        self.assertFalse(self.command("gate", rc=1)["deliverable"])

    def test_interrupted_builder_commit_is_kept(self):
        out = self.build("""
Path('app.py').write_text('print(2)')
subprocess.run(['git','commit','-am','build'],check=True,capture_output=True)
sys.exit(1)
""", rc=1)
        self.assertEqual(out["task_state"], "interrupted")
        self.build("raise AssertionError()\n", rc=2)
        result = self.command("recover", "build", "--confirm-stopped")
        self.assertNotEqual(result["head"], self.base)
        self.assertEqual(result["state"], "built")
        self.command("verify", "build", "--", *self.check)

    def test_review_failure_and_malformed_reply(self):
        self.commit()
        self.command("adopt", "build", "--base", self.base)
        self.command("verify", "build", "--", *self.check)
        bad = self.review(reply="Tests: PASS", rc=1)
        self.assertEqual(bad["task_state"], "interrupted")
        self.assertEqual(self.command("recover", "build", "--confirm-stopped")["state"], "verified")
        fail = self.review(reply="Verdict: FAIL")
        self.assertTrue(fail["ok"])
        self.assertEqual(fail["task_state"], "fix")
        self.command("verify", "build", "--", *self.check, rc=2)
        self.command("gate", rc=1)
        failed_head = _git(self.repo, "rev-parse", "HEAD")
        fixed = self.commit(value="print(3)")
        result = self.command("verify", "build", "--", *self.check)
        self.assertEqual(result["verification"]["fix_range"], f"{failed_head}..{fixed}")
        self.assertTrue((self.repo / result["prior_findings"]).is_file())
        self.review(reply="F1: ADDRESSED\nVerdict: PASS")
        self.assertTrue(self.command("gate")["deliverable"])

    def test_runtime_evidence_must_be_fresh(self):
        folder = self.agent / "evidence"
        folder.mkdir()
        (folder / "run.txt").write_text("old evidence")
        self.plan["tasks"]["build"]["evidence"] = [".agent/evidence/run.txt"]
        self.write_plan()
        self.commit()
        self.command("adopt", "build", "--base", self.base)
        self.assertIn("fresh", self.command("verify", "build", "--", *self.check, rc=2)["error"])
        self.plan["fast"] = [sys.executable, "-c",
                             "from pathlib import Path; Path('.agent/evidence/run.txt').write_text('new')"]
        self.write_plan()
        self.command("verify", "build", "--", *self.plan["fast"])
        self.review()
        self.assertTrue(self.command("gate")["deliverable"])
        (folder / "run.txt").write_text("altered")
        self.assertFalse(self.command("gate", rc=1)["deliverable"])

    def test_failed_command_and_evidence_tamper(self):
        self.plan["fast"] = [sys.executable, "-c", "raise SystemExit(5)"]
        self.write_plan()
        self.commit()
        self.command("adopt", "build", "--base", self.base)
        self.command("verify", "build", "--", *self.check, rc=2)
        self.command("verify", "build", "--", *self.plan["fast"], rc=2)
        self.assertEqual(self.command("status")["tasks"]["build"], "fix")
        self.plan["fast"] = self.check
        self.write_plan()
        result = self.command("verify", "build", "--", *self.check)
        self.review()
        (self.repo / result["verification"]["log"]).write_text("edited")
        self.assertEqual(self.command("gate", rc=1)["tasks"]["build"], "reverify")

    def test_dependencies_context_and_whole_branch(self):
        brief = self.agent / "brief.md"
        brief.write_text("original")
        self.plan.update(level="L", flows=["source to output"], full=self.check)
        self.plan["tasks"]["build"]["context"] = [".agent/brief.md"]
        self.plan["tasks"]["ship"] = {"needs": ["build"], "owns": ["output.txt"], "accept": "result"}
        self.write_plan()
        self.assertEqual(self.command("status")["tasks"]["ship"], "waiting")
        first = self.commit()
        self.command("adopt", "build", "--base", self.base)
        self.command("verify", "build", "--", *self.check)
        self.review()
        self.commit("output.txt", "1")
        self.command("adopt", "ship", "--base", first)
        self.command("verify", "ship", "--", *self.check)
        self.review("ship")
        self.command("gate", rc=1)
        meta = self.command("verify", "final", "--", *self.check)
        packet = (self.repo / meta["verification"]["packet"]).read_text(encoding="utf-8")
        self.assertIn("WHOLE-BRANCH", packet)
        self.assertIn(self.base, packet)
        self.review("final", rc=1)
        self.command("recover", "final", "--confirm-stopped")
        self.review("final", "Coverage Scope: app.py and output.txt\nVerdict: PASS")
        self.assertTrue(self.command("gate")["deliverable"])
        brief.write_text("changed")
        self.assertEqual(self.command("gate", rc=1)["tasks"],
                         {"build": "reverify", "ship": "waiting", "final": "waiting"})

    def test_dependencies_and_closeout(self):
        self.plan.update(level="L", flows=["input to output"], full=self.check)
        self.plan["tasks"]["other"] = {"owns": ["src/"], "watch": ["app.py"], "accept": "ok"}
        self.write_plan()
        self.assertEqual(self.command("status")["conflicts"], [["build", "other"]])
        (self.agent / "ledger.md").write_text("Ruling: [architecture] contracts\ndeferred minor: later\n")
        (self.repo / "AGENTS.md").write_text("Rule[path]: a\nRule[path]: b\n[old](gone.md)\n")
        result = self.command("closeout")
        self.assertEqual(len(result["adr_candidates"]), 1)
        self.assertEqual(len(result["review_conflicts"]), 1)
        self.assertEqual(result["stale_links"], ["AGENTS.md:3 -> gone.md"])
        self.plan["tasks"]["other"]["needs"] = ["build"]
        self.plan["tasks"]["build"]["needs"] = ["other"]
        self.write_plan()
        self.assertIn("cycle", self.command("status", rc=2)["error"])

    def test_outside_paths_rejected(self):
        for bad in ["../other", "C:/external", "src/*.py", ".agent/", "/etc"]:
            self.plan["tasks"]["build"]["owns"] = [bad]
            self.write_plan()
            self.command("status", rc=2)

    def test_lock_and_abandoned_run(self):
        # Use a separate interpreter so the lock check also covers process exit.
        program = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from workflow import Workflow, exclusive
root = Path.cwd()
with exclusive(root):
    Workflow(root).begin("build", "builder", "abandoned")
    print("started", flush=True)
    sys.stdin.readline()
"""
        with subprocess.Popen([sys.executable, "-c", program, str(SCRIPTS_DIR)], cwd=self.repo,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
            try:
                self.assertEqual(proc.stdout.readline().strip(), "started")
                self.assertIn("busy", self.command("gate", rc=2)["error"])
                self.assertIn("busy", self.command("recover", "build", "--confirm-stopped", rc=2)["error"])
            finally:
                proc.communicate("\n", timeout=15)
        self.assertEqual(self.command("status")["tasks"]["build"], "running")
        self.build("raise AssertionError()\n", rc=2)
        self.assertEqual(self.command("recover", "build", "--confirm-stopped")["state"], "ready")

    def test_approved_slice_invalidated_when_caller_changes(self):
        self.plan.update(level="L", flows=["call to result"], full=self.check)
        self.plan["tasks"]["build"]["watch"] = ["caller.py"]
        self.write_plan()
        self.commit()
        self.command("adopt", "build", "--base", self.base)
        self.command("verify", "build", "--", *self.check)
        self.review()
        self.commit("caller.py")
        report = self.command("gate", rc=1)
        self.assertIn("caller.py", report["outside_plan"])
        self.assertEqual(report["impact"]["build"], ["caller.py"])
        self.assertEqual(report["tasks"]["build"], "reverify")
