"""Compare findings to the fork point without printing scanner payloads."""
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

BASE = "fa468ea248f776e569b222c939a3c344d6e6346f"


def scan(root, *args):
    result = subprocess.run(args, cwd=root, stdout=subprocess.PIPE, text=True)
    if result.returncode not in (0, 1):
        raise RuntimeError(f"{args[0]} failed with status {result.returncode}")
    return result


def locations(root, records):
    # Count repeated diagnostics independently. Line-only shifts don't change identity.
    sources = {}
    for path, number, rule in records:
        path = Path(path)
        if not path.is_absolute():
            path = root / path
        relative = path.resolve().relative_to(root).as_posix()
        if path not in sources:
            sources[path] = path.read_text(errors="replace").splitlines()
        lines = sources[path]
        line = lines[number - 1].strip() if 0 < number <= len(lines) else ""
        yield (relative, rule, line), f"{relative}:{number}"


def mypy(root):
    result = scan(root, "mypy", "--no-incremental", "--no-color-output", "src")
    errors = re.findall(r"^(.+?\.py):(\d+): error: (.+)$", result.stdout, re.M)
    if result.returncode and (not errors or "prevented further checking" in result.stdout):
        raise RuntimeError("Incomplete mypy report")
    return locations(root, ((p, int(n), rule) for p, n, rule in errors))


def bandit(root):
    result = scan(root, "bandit", "-q", "-r", "src", "-ll", "-ii", "-f", "json")
    report = json.loads(result.stdout)
    if report["errors"] or (result.returncode and not report["results"]):
        raise RuntimeError("Incomplete Bandit report")
    return locations(root, ((r["filename"], r["line_number"], r["test_id"])
                            for r in report["results"]))


def semgrep(root):
    targets = ["src"] + (["tests"] if (root / "tests").is_dir() else [])
    result = scan(root, "semgrep", "scan", "--config", "p/python", "--config",
                  "p/security-audit", "--metrics=off", "--disable-version-check",
                  "--severity", "ERROR", "--strict", "--no-git-ignore", "--json", *targets)
    report = json.loads(result.stdout)
    if result.returncode or not report["paths"]["scanned"]:
        raise RuntimeError("Incomplete Semgrep report")
    return locations(root, ((r["path"], r["start"]["line"], r["check_id"])
                            for r in report["results"]))


def dependencies(root):
    args = ["pip-audit", "-r", "src/requirements.txt", "--format", "json"]
    if (root / "requirements-dev.txt").is_file():
        args.extend(["-r", "requirements-dev.txt"])
    result = scan(root, *args)
    packages = json.loads(result.stdout)["dependencies"]
    if not packages or any("skip_reason" in p for p in packages):
        raise RuntimeError("Incomplete dependency audit")
    findings = {(p["name"], v["id"]) for p in packages for v in p["vulns"]}
    if result.returncode and not findings:
        raise RuntimeError("Dependency audit failed")
    return [(key, " ".join(key)) for key in sorted(findings)]


def compare(before, after):
    remaining = Counter(key for key, _ in before)
    new = []
    for key, label in after:
        if remaining[key]:
            remaining[key] -= 1
        else:
            new.append(label)
    return len(after) - len(new), new, sum(remaining.values())


def summary(text):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
        print(text, file=out)


def history(report):
    commits = set(subprocess.check_output(["git", "rev-list", BASE], text=True).splitlines())
    rows = json.loads(Path(report).read_text()) or []
    inherited = sum(row["Commit"] in commits for row in rows)
    summary(f"### Gitleaks history vs upstream `{BASE[:8]}`\n"
            f"{inherited} upstream matches, {len(rows)-inherited} outside upstream history "
            "(all fetched refs). Review the redacted scan log.")


def main():
    if sys.argv[1] == "history":
        history(sys.argv[2])
        return
    root = Path.cwd().resolve()
    upstream = Path(os.environ["RUNNER_TEMP"]) / "unispy-upstream"
    subprocess.run(["git", "worktree", "add", "--detach", str(upstream), BASE], check=True)
    # Use the same type-checker settings. Avoid a commented-out field being
    # interpreted as a type directive in the old tree. No runtime changes.
    (upstream / "pyproject.toml").write_bytes((root / "pyproject.toml").read_bytes())
    redis = upstream / "src/frontends/gamespy/library/abstractions/redis_objects.py"
    redis.write_text(redis.read_text().replace('#     type: "type"', '#     type : "type"'))
    summary(f"### Comparison with upstream `{BASE[:8]}`\n"
            "Candidate-only findings require review. Full checks remain independent.\n\n"
            "| Scanner | Matched | Candidate only | Upstream only |\n|---|---:|---:|---:|")
    details = []
    failed = False
    for scanner in (mypy, bandit, semgrep, dependencies):
        name = scanner.__name__
        try:
            before = list(scanner(upstream))
            after = list(scanner(root))
            matched, new, gone = compare(before, after)
        except Exception as exc:
            print(f"{name} comparison failed ({type(exc).__name__})", flush=True)
            summary(f"| {name} | Incomplete | — | — |")
            failed = True
            continue
        summary(f"| {name} | {matched} | {len(new)} | {gone} |")
        if new:
            details.append(f"\n**{name} candidate-only locations**\n")
            for location in sorted(set(new)):
                safe = re.sub(r"[^a-zA-Z0-9 ./_:-]", "?", location)
                details.append(f"- `{safe}`")
    summary("\n".join(details))
    if failed:
        raise SystemExit("One or more comparisons were incomplete")


if __name__ == "__main__":
    main()
