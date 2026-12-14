"""Build results/ from work/out and print the table of RESULTS.md."""
import csv
import glob
import json
import os
import shutil

from common import OUT, ROOT, SUBJECTS, read_subjects, surefire
from detect import PLAIN, STRATEGIES
from repair import RERUN_LIMIT

RESULTS = os.path.join(ROOT, "results")
# Table 4 of the ChaosAPI paper: flaky tests from 30 plain reruns, tests failed in single strategy mode
PAPER = {"apache/commons-exec": (0, 5), "tootallnate/java-websocket": (19, 22),
         "jknack/handlebars.java": (0, 5), "ninjaframework/ninja": (1, 1), "zxing/zxing": (0, 6)}


def chaosapi():
    rows, table = [], []
    for subject in read_subjects("chaosapi.csv"):
        base = os.path.join(OUT, "chaosapi", subject["slug"].replace("/", "__"))
        plain = [surefire(os.path.join(base, "plain%02d" % i)) for i in range(1, PLAIN + 1)]
        strategy = {name: surefire(os.path.join(base, name)) for name in list(STRATEGIES) + ["combined"]}
        tests = sorted(set().union(*plain))
        rerun = chaos = both = broken = 0
        for test in tests:
            fails = sum(run.get(test) == "fail" for run in plain)
            hits = [name for name, run in strategy.items() if run.get(test) == "fail"]
            single = [name for name in hits if name != "combined"]
            if fails == PLAIN:
                broken += 1
                kind = "fails in every plain run"
            elif fails and single:
                both += 1
                kind = "rerun and ChaosAPI"
            elif fails:
                rerun += 1
                kind = "rerun"
            elif single:
                chaos += 1
                kind = "ChaosAPI"
            elif hits:
                kind = "combined mode"
            else:
                continue
            rows.append([subject["slug"], test, fails, " ".join(hits), kind])
        table.append([subject["slug"], len(tests) - broken, rerun + both, chaos + both, both,
                      PAPER[subject["slug"]][0], PAPER[subject["slug"]][1]])
    with open(os.path.join(RESULTS, "chaosapi.csv"), "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["project", "test", "plain runs failed of %d" % PLAIN, "strategies failed", "found by"])
        out.writerows(rows)
    return table


def first_line(path):
    if not os.path.exists(path):
        return ""
    lines = [l.strip() for l in open(path) if l.strip() and not l.startswith("#")]
    return lines[0] if lines else ""


def flakesync():
    table = []
    for path in sorted(glob.glob(os.path.join(OUT, "flakesync", "*", "*", "goals.json"))):
        record = json.load(open(path))
        folder = os.path.dirname(path)
        name = record["test"].replace("#", ".")
        data = os.path.join(folder, "flakesync")
        critical = first_line(os.path.join(data, "Results-CritSearch", name + "-CriticalPoints.csv"))
        barrier = first_line(os.path.join(data, "Results-BarrierSearch", name + "-BarrierPoints.csv"))
        keep = os.path.join(RESULTS, "flakesync", name)
        shutil.rmtree(keep, ignore_errors=True)
        for sub in ("Results-CritSearch", "Results-BarrierSearch", "patch"):
            if os.path.isdir(os.path.join(data, sub)):
                shutil.copytree(os.path.join(data, sub), os.path.join(keep, sub))
        minimized = os.path.join(data, name + "-Locations_minimized.txt")
        if os.path.exists(minimized):
            os.makedirs(keep, exist_ok=True)
            shutil.copy(minimized, keep)
        # Patch files hold absolute paths of this machine, so the subject folder prefix is cut.
        prefix = os.path.join(SUBJECTS, record["slug"].replace("/", "__")) + os.sep
        for copied in glob.glob(os.path.join(keep, "**", "*"), recursive=True):
            if os.path.isfile(copied):
                text = open(copied).read()
                open(copied, "w").write(text.replace(prefix, ""))
        goals = record["goals"]
        last = list(goals)[-1] if goals else "build"
        ok = bool(goals) and goals[last]["exit"] == 0
        plain, patched = record.get("plain", {}), record.get("patched", {})
        table.append({
            "project": record["slug"], "test": record["test"].split(".")[-1],
            "plain runs passed": plain.get("pass", ""), "plain runs": sum(plain.values()),
            "stopped at": "" if ok and last == "patch" else last,
            "critical point": critical.split("-")[0].replace("/", ".") if critical else "",
            "barrier point": barrier.split(",")[2] if barrier.count(",") >= 3 else "",
            "patched files": " ".join(os.path.basename(f) for f in record.get("patched_files", [])),
            "patched runs passed": patched.get("pass", ""), "patched runs failed": patched.get("fail", ""),
            "patched runs over %d seconds" % RERUN_LIMIT: patched.get("timeout", ""),
            "goal seconds": sum(g["seconds"] for g in goals.values()),
        })
    with open(os.path.join(RESULTS, "flakesync.csv"), "w", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(table[0]) if table else ["project"])
        out.writeheader()
        out.writerows(table)
    return table


def main():
    os.makedirs(RESULTS, exist_ok=True)
    lines = ["| Tool | Subject | Paper | This run |", "|---|---|---|---|"]
    for slug, tests, rerun, chaos, both, paper_rerun, paper_chaos in chaosapi():
        lines.append("| %d plain reruns | %s | %d flaky of 30 reruns | %d flaky of %d tests |"
                     % (PLAIN, slug, paper_rerun, rerun, tests))
        lines.append("| ChaosAPI, 11 strategies | %s | %d flaky | %d flaky, %d shared with reruns |"
                     % (slug, paper_chaos, chaos, both))
    for row in flakesync():
        mine = "plain %s of %s pass" % (row["plain runs passed"], row["plain runs"])
        over = row["patched runs over %d seconds" % RERUN_LIMIT]
        if row["stopped at"] == "build":
            mine = "build failed"
        elif not row["barrier point"]:
            mine += ", no barrier point"
        elif not row["patched files"]:
            mine += ", no patch file"
        else:
            mine += ", patched %s of %s pass" % (row["patched runs passed"],
                                                 row["patched runs passed"] + row["patched runs failed"] + over)
            if over:
                mine += ", %s stopped at %d seconds" % (over, RERUN_LIMIT)
        lines.append("| FlakeSync | %s %s | | %s |" % (row["project"], row["test"], mine))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
