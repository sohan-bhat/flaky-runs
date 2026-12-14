"""Run the six FlakeSync goals on each test in subjects/flakesync.csv.

Per test: build the module, run the goals in order, copy the FlakeSync output
files to work/out/flakesync/<subject>/<test>/ and save goals.json with the exit
code and seconds of every goal. When FlakeSync writes patch files, apply the
patches, run the test RERUNS times and restore the sources. A rerun stops at
RERUN_LIMIT seconds and counts as a timeout.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from common import OUT, checkout, read_subjects, run, surefire

PLUGIN = "edu.utexas.ece:flakesync-maven-plugin:1.0-SNAPSHOT:"
GOALS = ["concurrentfind", "delaylocs", "deltadebug", "critsearch", "barrierpointsearch", "patch"]
LIMIT = 45 * 60
RERUNS = 10
RERUN_LIMIT = 5 * 60
# uniffle needs a snapshot jar that Apache no longer hosts, so that build step is skipped
SKIP = "-Dremoteresources.skip=true"


def reruns(folder, pl, test, out, label):
    """Run one test up to RERUNS times, return the pass, fail and timeout counts."""
    counts = {"pass": 0, "fail": 0, "timeout": 0}
    for i in range(RERUNS):
        for old in glob.glob(os.path.join(folder, "**", "surefire-reports"), recursive=True):
            shutil.rmtree(old, ignore_errors=True)
        cmd = ["mvn", "-B", "test", "-Dtest=" + test, "-DfailIfNoTests=false",
               "-Dsurefire.failIfNoSpecifiedTests=false", "-Dmaven.test.failure.ignore=true", SKIP] + pl
        code, _ = run(cmd, folder, os.path.join(out, "%s%02d.log" % (label, i + 1)), RERUN_LIMIT)
        found = []
        for reports in glob.glob(os.path.join(folder, "**", "target", "surefire-reports"), recursive=True):
            found += surefire(reports).values()
        if code == "timeout":
            counts["timeout"] += 1
        elif "pass" in found and "fail" not in found:
            counts["pass"] += 1
        else:
            counts["fail"] += 1
        if counts["timeout"] == 3:
            break
    return counts


def patched_runs(record, folder, pl, out):
    """Apply the FlakeSync patch files, run the test RERUNS times, restore the sources."""
    subprocess.call(["git", "-C", folder, "checkout", "-q", "."])
    record["patched_files"] = []
    for patch in sorted(glob.glob(os.path.join(out, "flakesync", "patch", "*.patch"))):
        target = next(line[4:].split("\t")[0].strip() for line in open(patch) if line.startswith("+++ "))
        if subprocess.call(["patch", "-s", target, "-i", patch]) == 0:
            record["patched_files"].append(os.path.basename(target))
    if len(record["patched_files"]) == len(record["patches"]):
        record["patched"] = reruns(folder, pl, record["test"], out, "patched")
    subprocess.call(["git", "-C", folder, "checkout", "-q", "."])


def one_test(row):
    folder = checkout(row["slug"], row["sha"])
    module = row["module"]
    pl = [] if module == "." else ["-pl", module]
    test = row["test"]
    out = os.path.join(OUT, "flakesync", row["slug"].replace("/", "__"), test.replace("#", "."))
    saved = os.path.join(out, "goals.json")
    if os.path.exists(saved):
        record = json.load(open(saved))
        if record["patches"] and "patched" not in record:
            patched_runs(record, folder, pl, out)
            json.dump(record, open(saved, "w"), indent=1)
            print(json.dumps(record), flush=True)
        return
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    record = {"slug": row["slug"], "test": test, "goals": {}}
    subprocess.call(["git", "-C", folder, "checkout", "-q", "."])
    subprocess.call(["git", "-C", folder, "clean", "-fdq"])
    data = os.path.join(folder, module, ".flakesync")
    shutil.rmtree(data, ignore_errors=True)

    # mercury runs tests in the build even with skipTests, so test failures do not stop the build
    cmd = ["mvn", "-B", "clean", "install", "-U", "-DskipTests", "-Dmaven.test.failure.ignore=true", SKIP] + (pl + ["-am"] if pl else [])
    code, seconds = run(cmd, folder, os.path.join(out, "install.log"), LIMIT)
    record["install"] = {"exit": code, "seconds": seconds}
    if code == 0:
        record["plain"] = reruns(folder, pl, test, out, "plain")
        for goal in GOALS:
            cmd = ["mvn", "-B", PLUGIN + goal, "-Dflakesync.testName=" + test, SKIP] + pl
            code, seconds = run(cmd, folder, os.path.join(out, goal + ".log"), LIMIT)
            record["goals"][goal] = {"exit": code, "seconds": seconds}
            print("%s %s exit=%s seconds=%s" % (test, goal, code, seconds), flush=True)
            if code != 0:
                break

    for path in glob.glob(os.path.join(data, "**", "*"), recursive=True):
        rel = os.path.relpath(path, data)
        if os.path.isfile(path) and not rel.startswith("clean_") and os.path.getsize(path) < 2_000_000:
            os.makedirs(os.path.dirname(os.path.join(out, "flakesync", rel)), exist_ok=True)
            shutil.copy(path, os.path.join(out, "flakesync", rel))

    patches = sorted(glob.glob(os.path.join(data, "**", "*.patch"), recursive=True))
    record["patches"] = [os.path.basename(p) for p in patches]
    if patches:
        patched_runs(record, folder, pl, out)
    record["reruns"] = RERUNS
    with open(saved, "w") as f:
        json.dump(record, f, indent=1)
    print(json.dumps(record), flush=True)


def one_repo(rows):
    for row in rows:
        one_test(row)


if __name__ == "__main__":
    repos = {}
    for row in read_subjects("flakesync.csv"):
        if not sys.argv[1:] or any(arg in row["test"] for arg in sys.argv[1:]):
            repos.setdefault(row["slug"], []).append(row)
    # Tests of one repo share a folder, so each repo runs in order on one thread.
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(one_repo, repos.values()))
