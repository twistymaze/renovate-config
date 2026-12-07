"""Exercise the real auto-merge step against mocked GitHub responses.

Run with: python3 -m unittest discover -s tests
"""

import json
import os
from pathlib import Path
import subprocess
import unittest


WORKFLOW = (
    Path(__file__).resolve().parents[1] / ".github/workflows/automerge.yml"
)
BASE, HEAD, CANDIDATE, BASE_TREE, OTHER_TREE = (digit * 40 for digit in "abcde")
OLDER_BASE = "f" * 40


def load_step():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    target = workflow.split("      - name: Enable squash auto-merge\n", 1)[1]
    script = target.split("        run: |\n", 1)[1].split(
        "\n        env:\n", 1
    )[0]
    assert all(not line or line.startswith(" " * 10) for line in script.splitlines())
    return "\n".join(line[10:] for line in script.splitlines())


MOCK_GH = r"""
sleep() { :; }
gh() {
  if [[ "$1" == api ]]; then
    case "$2" in
      "repos/example/repo/pulls/27") printf '%s\n' "$MOCK_PR" ;;
      "repos/example/repo/git/commits/$MOCK_CANDIDATE")
        printf '%s\n' "$MOCK_MERGE" ;;
      "repos/example/repo/git/commits/$MOCK_BASE")
        printf '%s\n' "$MOCK_BASE_COMMIT" ;;
      "repos/example/repo/git/ref/heads/main") printf '%s\n' "$MOCK_LIVE_BASE" ;;
      *) echo "unexpected argument: $2" >&2; return 17 ;;
    esac
  elif [[ "$1 $2" == "pr view" ]]; then
    jq -nr --arg oid "$MOCK_ARMED_HEAD" --argjson armed "$MOCK_ARMED" \
      '{headRefOid: $oid, autoMergeRequest: (if $armed then {} else null end)} | '"$7"
  elif [[ "$1 $2" == "pr merge" ]]; then
    printf 'MERGE %s\n' "$*"
  else
    echo "unexpected gh command: $*" >&2
    return 17
  fi
}
"""


class AutoMergeStepTests(unittest.TestCase):
    def run_step(self, *, branch="renovate/lock-file-maintenance", armed=False,
                 head=HEAD, parents=None, candidate_tree=BASE_TREE,
                 mergeable=True, labels=("automerge",), live_base=BASE,
                 armed_head=HEAD):
        if parents is None:
            parents = (BASE, HEAD)
        env = dict(
            os.environ,
            GITHUB_REPOSITORY="example/repo",
            PR_URL="https://github.com/example/repo/pull/27",
            PR_NUMBER="27",
            PR_HEAD_REF=branch,
            PR_HEAD_SHA=HEAD,
            MOCK_BASE=BASE,
            MOCK_LIVE_BASE=live_base,
            MOCK_CANDIDATE=CANDIDATE,
            MOCK_ARMED=str(armed).lower(),
            MOCK_ARMED_HEAD=armed_head,
            MOCK_PR=json.dumps({
                "state": "open", "head": {"sha": head}, "base": {"sha": BASE, "ref": "main"},
                "mergeable": mergeable, "merge_commit_sha": CANDIDATE,
                "user": {"login": "renovate[bot]"},
                "labels": [{"name": label} for label in labels],
                # This value is not authoritative for the actual merge result.
                "changed_files": 1,
            }),
            MOCK_BASE_COMMIT=json.dumps({"tree": {"sha": BASE_TREE}}),
            MOCK_MERGE=json.dumps({
                "sha": CANDIDATE, "tree": {"sha": candidate_tree},
                "parents": [{"sha": parent} for parent in parents],
            }),
        )
        result = subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail"],
            input=MOCK_GH + "\n" + load_step(), text=True,
            capture_output=True, env=env, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_noop_with_reported_file_change_does_not_arm_or_close(self):
        output = self.run_step()
        self.assertIn("would change no files", output)
        self.assertNotIn("MERGE", output)
        self.assertIn("left the PR open", output)

    def test_verified_noop_disables_previously_armed_automerge(self):
        output = self.run_step(armed=True)
        self.assertIn("MERGE pr merge --disable-auto", output)
        self.assertNotIn("--auto --squash", output)

    def test_different_armed_head_is_not_disarmed(self):
        output = self.run_step(armed=True, armed_head=OTHER_TREE)
        self.assertNotIn("MERGE", output)

    def test_real_lockfile_changes_arm_exact_head(self):
        output = self.run_step(candidate_tree=OTHER_TREE)
        self.assertIn(f"--auto --squash --match-head-commit {HEAD}", output)

    def test_non_lockfile_pr_uses_existing_behavior_even_without_candidate(self):
        output = self.run_step(branch="renovate/some-package", mergeable=None)
        self.assertIn(f"--auto --squash --match-head-commit {HEAD}", output)

    def test_uncomputed_mergeability_does_not_arm(self):
        output = self.run_step(mergeable=None)
        self.assertIn("Could not verify", output)
        self.assertNotIn("MERGE", output)

    def test_stale_test_merge_does_not_disable_even_when_trees_match(self):
        output = self.run_step(parents=(OLDER_BASE, HEAD), armed=True)
        self.assertIn("Could not verify", output)
        self.assertNotIn("MERGE", output)

    def test_base_advanced_after_candidate_does_not_arm(self):
        output = self.run_step(live_base=OLDER_BASE, candidate_tree=OTHER_TREE)
        self.assertIn("Could not verify", output)
        self.assertNotIn("MERGE", output)

    def test_changed_head_does_not_touch_automerge(self):
        output = self.run_step(head=OTHER_TREE, armed=True)
        self.assertIn("no longer eligible", output)
        self.assertNotIn("MERGE", output)

    def test_manual_review_label_is_respected(self):
        output = self.run_step(labels=("automerge", "manual-review"))
        self.assertIn("no longer eligible", output)
        self.assertNotIn("MERGE", output)
