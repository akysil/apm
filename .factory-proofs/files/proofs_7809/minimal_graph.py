"""A minimal hand-built blocked promotion, run through an apm binary.

usage: python minimal_graph.py <apm binary> <workdir>

./vendor/p depends on q and r. Both declare s: q as ../s, r through the symlink
../s-link, and the lock records s under q. apm.yml then drops ./vendor/x and
declares ./vendor/r itself. Prune removes x but cannot prove where install
records s once r is direct, so it leaves r recorded under p.

Prints each command's exit code and output. Exits 0 when prune names the
blocked promotion once (real run and dry run), the printed step runs, and
install --frozen then passes; 1 otherwise.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

APM, WORK = sys.argv[1], Path(sys.argv[2]).resolve()
STEP = "apm install --no-frozen"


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


def apm(root: Path, *args: str) -> tuple[int, str]:
    env = {
        **os.environ,
        "HOME": str(WORK / "home"),
        "APM_HOME": str(WORK / "home" / ".apm"),
        "NO_COLOR": "1",
        "COLUMNS": "400",
    }
    env.pop("CI", None)
    done = subprocess.run(  # noqa: S603
        [APM, *args], cwd=root, env=env, capture_output=True, text=True, check=False
    )
    out = " ".join((done.stdout + done.stderr).split())
    print(f"$ apm {' '.join(args)} -> {done.returncode}\n  {out}\n")
    return done.returncode, out


def lines_naming(out: str, name: str) -> int:
    return len(re.findall(rf"\[!\] [^\[]*{re.escape(name)}[^\[]*Run '{STEP}'", out))


shutil.rmtree(WORK, ignore_errors=True)
proj = WORK / "proj"
(proj / ".claude").mkdir(parents=True)
(WORK / "home").mkdir()
vendor = proj / "vendor"
package(vendor, "x")
package(vendor, "p", "../q", "../r")
package(vendor, "q", "../s")
package(vendor, "r", "../s-link")
package(vendor, "s")
(vendor / "s-link").symlink_to("s", target_is_directory=True)
project(proj, "./vendor/x", "./vendor/p")
failures = []
code, _ = apm(proj, "install")
if code != 0:
    sys.exit("setup: install failed")
# apm.yml drops ./vendor/x and now declares ./vendor/r, a nested dependency of p.
project(proj, "./vendor/r", "./vendor/p")
dry = WORK / "dry"
shutil.copytree(proj, dry, symlinks=True)
lock = (dry / "apm.lock.yaml").read_bytes()
code, out = apm(dry, "prune", "--dry-run")
if code != 0 or lines_naming(out, "./vendor/r") != 1 or out.count(STEP) != 1:
    failures.append("prune --dry-run does not name ./vendor/r once with the step")
if (dry / "apm.lock.yaml").read_bytes() != lock:
    failures.append("prune --dry-run changed apm.lock.yaml")
code, out = apm(proj, "prune")
if code != 0 or lines_naming(out, "./vendor/r") != 1 or out.count(STEP) != 1:
    failures.append("prune does not name ./vendor/r once with the step")
if not out.isascii():
    failures.append("prune output is not ASCII")
code, _ = apm(proj, "install", "--frozen")
if code != 1:
    failures.append("setup: install --frozen did not refuse the blocked promotion")
code, _ = apm(proj, *STEP.split()[1:])
if code != 0:
    failures.append("the printed step failed")
code, _ = apm(proj, "install", "--frozen")
if code != 0:
    failures.append("install --frozen fails after the printed step")
code, out = apm(proj, "prune")
if code != 0 or STEP in out:
    failures.append("a prune that blocks nothing still prints the step")
print("\n".join(failures) or "OK")
sys.exit(1 if failures else 0)
