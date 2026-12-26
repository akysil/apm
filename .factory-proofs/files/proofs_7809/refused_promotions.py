"""Promotions prune refuses outside the alias-drawn case, run through an apm binary.

usage: python refused_promotions.py <apm binary> <workdir>

Each graph installs ./vendor/d (d -> e -> f) and then has apm.yml declare f
itself, in a way prune does not promote:

- alias:      f is declared with an alias its lock row lacks; d is dropped.
- selection:  f is declared with a skill selection its lock row lacks; d is dropped.
- kept:       f is declared with an alias while d stays; an unrelated ./vendor/x is pruned.
- dropped:    as alias, and apm.yml also declares b (nested under a kept k). The
              refused f keeps the only removable chain, so b is not promoted either.

Prints each command's exit code and output. Exits 0 when, in every graph, prune
and prune --dry-run each name every such package once with the step, the
printed step runs and install --frozen then passes; 1 otherwise.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

APM, WORK = sys.argv[1], Path(sys.argv[2]).resolve()
STEP = "apm install --no-frozen"
ALIAS = "- path: ./vendor/f\n      alias: tools"
SELECTION = "- path: ./vendor/f\n      skills: [f-skill]"
GRAPHS = {
    "alias": (["- ./vendor/d"], [ALIAS], ["./vendor/f"]),
    "selection": (["- ./vendor/d"], [SELECTION], ["./vendor/f"]),
    "kept": (["- ./vendor/x", "- ./vendor/d"], ["- ./vendor/d", ALIAS], ["./vendor/f"]),
    "dropped": (
        ["- ./vendor/d", "- ./vendor/k"],
        [ALIAS, "- ./vendor/b", "- ./vendor/k"],
        ["./vendor/b", "./vendor/f"],
    ),
}


def package(vendor: Path, name: str, *deps: str) -> None:
    skill = vendor / name / ".apm" / "skills" / f"{name}-skill" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(f"---\nname: {name}-skill\ndescription: Skill of {name}\n---\n# {name}\n")
    manifest = f"name: {name}\nversion: 1.0.0\n"
    if deps:
        manifest += "dependencies:\n  apm:\n" + "".join(f"    - {dep}\n" for dep in deps)
    (vendor / name / "apm.yml").write_text(manifest)


def project(root: Path, deps: list[str]) -> None:
    lines = "".join(f"    {dep}\n" for dep in deps)
    (root / "apm.yml").write_text(
        f"name: proj\nversion: 1.0.0\ntargets: [claude]\ndependencies:\n  apm:\n{lines}"
    )


def apm(root: Path, *args: str) -> tuple[int, str]:
    home = root.parent / "home"
    env = {
        **os.environ,
        "HOME": str(home),
        "APM_HOME": str(home / ".apm"),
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


def named(out: str) -> list[str]:
    return sorted(re.findall(rf"\[!\] Left (\S+) recorded under its parent[^\[]*Run '{STEP}'", out))


shutil.rmtree(WORK, ignore_errors=True)
failures = []
for graph, (before, after, expected) in GRAPHS.items():
    print(f"=== {graph} ===")
    proj = WORK / graph / "proj"
    (proj / ".claude").mkdir(parents=True)
    (WORK / graph / "home").mkdir()
    vendor = proj / "vendor"
    for name, deps in (
        ("x", ()),
        ("f", ()),
        ("e", ("../f",)),
        ("d", ("../e",)),
        ("b", ()),
        ("k", ("../b",)),
    ):
        package(vendor, name, *deps)
    project(proj, before)
    code, _ = apm(proj, "install")
    if code != 0:
        sys.exit(f"{graph}: setup: install failed")
    project(proj, after)
    lock = (proj / "apm.lock.yaml").read_bytes()
    for args in (("prune", "--dry-run"), ("prune",)):
        code, out = apm(proj, *args)
        if code != 0 or named(out) != expected or out.count(STEP) != len(expected):
            failures.append(f"{graph}: {' '.join(args)} does not name {expected} once each")
        if not out.isascii():
            failures.append(f"{graph}: {' '.join(args)} output is not ASCII")
        if "--dry-run" in args and (proj / "apm.lock.yaml").read_bytes() != lock:
            failures.append(f"{graph}: prune --dry-run changed apm.lock.yaml")
    code, _ = apm(proj, "install", "--frozen")
    if code != 1:
        failures.append(f"{graph}: setup: install --frozen did not refuse the pruned project")
    code, _ = apm(proj, *STEP.split()[1:])
    if code != 0:
        failures.append(f"{graph}: the printed step failed")
    code, _ = apm(proj, "install", "--frozen")
    if code != 0:
        failures.append(f"{graph}: install --frozen fails after the printed step")
    code, out = apm(proj, "prune")
    if code != 0 or STEP in out:
        failures.append(f"{graph}: a prune that refuses nothing still prints the step")
print("\n".join(failures) or "OK")
sys.exit(1 if failures else 0)
