"""A promotion blocked at the shared-parent-identity site is named like any other.

usage: python any_block_site.py <workdir>

The reachability pass blocks a re-key in three places and reruns without it.
Two of them (a child that cannot follow, an alias-drawn child) have generated
graphs; the third (another row shares the survivor's parent identity) is forced
here: on a graph where the promotion of ./vendor/f would stand (d -> e -> f,
apm.yml drops ./vendor/x and declares ./vendor/f), the pass is wrapped to return
f as blocked exactly as that site does. Everything after the pass is the real
code, run in-process through the CLI.

Exits 0 when prune and prune --dry-run each name ./vendor/f once with the step,
the printed step runs and install --frozen then passes; 1 otherwise.
"""

import os
import re
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner

import apm_cli.deps.reachability as reachability
from apm_cli.cli import cli
from apm_cli.models.apm_package import clear_apm_yml_cache

WORK = Path(sys.argv[1]).resolve()
STEP = "apm install --no-frozen"
real_pass = reachability._alias_anchor_pass


def blocking_pass(lockfile, removed_keys, walk, rekeys, gone, blocked):
    anchors, block = real_pass(lockfile, removed_keys, walk, rekeys, gone, blocked)
    promoted = [key for key in rekeys or () if key.endswith("/f") and key not in blocked]
    return (anchors, promoted[0]) if block is None and promoted else (anchors, block)


def package(vendor: Path, name: str, *deps: str) -> None:
    skill = vendor / name / ".apm" / "skills" / f"{name}-skill" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(f"---\nname: {name}-skill\ndescription: Skill of {name}\n---\n# {name}\n")
    manifest = f"name: {name}\nversion: 1.0.0\n"
    if deps:
        manifest += "dependencies:\n  apm:\n" + "".join(f"    - {dep}\n" for dep in deps)
    (vendor / name / "apm.yml").write_text(manifest)


def project(root: Path, *deps: str) -> None:
    lines = "".join(f"    - {dep}\n" for dep in deps)
    (root / "apm.yml").write_text(
        f"name: proj\nversion: 1.0.0\ntargets: [claude]\ndependencies:\n  apm:\n{lines}"
    )


def apm(*args: str, blocking: bool = False) -> tuple[int, str]:
    clear_apm_yml_cache()
    with (
        patch("apm_cli.commands._helpers.check_for_updates", return_value=None, create=True),
        patch.object(
            reachability, "_alias_anchor_pass", blocking_pass if blocking else real_pass
        ),
    ):
        done = CliRunner().invoke(cli, list(args))
    out = " ".join(done.output.split())
    print(f"$ apm {' '.join(args)} -> {done.exit_code}\n  {out}\n")
    return done.exit_code, out


def named(out: str) -> list[str]:
    return re.findall(rf"\[!\] Left (\S+) recorded under its parent[^\[]*Run '{STEP}'", out)


shutil.rmtree(WORK, ignore_errors=True)
proj = WORK / "proj"
(proj / ".claude").mkdir(parents=True)
(WORK / "home").mkdir()
os.environ.update(HOME=str(WORK / "home"), APM_HOME=str(WORK / "home" / ".apm"), NO_COLOR="1")
os.environ.pop("CI", None)
vendor = proj / "vendor"
for name, deps in (("x", ()), ("f", ()), ("e", ("../f",)), ("d", ("../e",))):
    package(vendor, name, *deps)
project(proj, "./vendor/x", "./vendor/d")
os.chdir(proj)
if apm("install")[0] != 0:
    sys.exit("setup: install failed")
project(proj, "./vendor/d", "./vendor/f")
failures = []
lock = (proj / "apm.lock.yaml").read_bytes()
for args in (("prune", "--dry-run"), ("prune",)):
    code, out = apm(*args, blocking=True)
    if code != 0 or named(out) != ["./vendor/f"] or out.count(STEP) != 1:
        failures.append(f"{' '.join(args)} does not name ./vendor/f once with the step")
    if "--dry-run" in args and (proj / "apm.lock.yaml").read_bytes() != lock:
        failures.append("prune --dry-run changed apm.lock.yaml")
if apm("install", "--frozen")[0] != 1:
    failures.append("setup: install --frozen did not refuse the blocked promotion")
if apm(*STEP.split()[1:])[0] != 0:
    failures.append("the printed step failed")
if apm("install", "--frozen")[0] != 0:
    failures.append("install --frozen fails after the printed step")
print("\n".join(failures) or "OK")
sys.exit(1 if failures else 0)
