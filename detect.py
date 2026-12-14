"""Run ChaosAPI on each subject in subjects/chaosapi.csv.

Per subject: PLAIN plain runs, then one run per strategy S1 to S11 from Table 2
of the ChaosAPI paper, then one combined run. Surefire reports of every run are
copied to work/out/chaosapi/<subject>/<run>/.
"""
import glob
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

from common import OUT, WORK, checkout, read_subjects, run

PLAIN = 12
LIMIT = 30 * 60
OFF = {"random": "OFF", "time": "OFF", "date": "OFF", "sleep": "OFF",
       "concurrency": "OFF", "socket": "OFF", "clock": "OFF"}
STRATEGIES = {
    "S1": {"random": "MAX"},
    "S2": {"time": "INCREMENT", "timeValue": 5000},
    "S3": {"time": "ROUND", "timeValue": 10000},
    "S4": {"time": "SPEED", "timeValue": 10},
    "S5": {"time": "SPEED", "timeValue": -10},
    "S6": {"date": "FIX", "dateValue": 32503680000000},
    "S7": {"locale": "FIX", "localeValue": "tr-TR"},
    "S8": {"sleep": "INCREASE", "sleepValue": 2000},
    "S9": {"sleep": "DECREASE", "sleepValue": 2000},
    "S10": {"concurrency": "FACTOR", "concurrencyValue": 20},
    "S11": {"socket": "FACTOR", "socketValue": 0.01},
}
COMBINED = ["S1", "S2", "S6", "S7", "S8", "S10", "S11"]


def agent_args(names, out):
    merged = dict(OFF)
    for name in names:
        merged.update(STRATEGIES[name])
    parts = []
    for key, value in merged.items():
        parts.append(key + "=" + str(value) if key.endswith("Value") else key + "Strategy=" + str(value))
    # No event log, because zxing with S1 wrote 5.4 GB of events in one run.
    parts += ["json=false", "console=false", "log=/dev/null"]
    return ",".join(parts)


def one_run(target, out, names):
    if os.path.exists(os.path.join(out, "done")):
        return
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    if names:
        script = os.path.join(WORK, "ChaosAPI", "scripts", "run-on-project.sh")
        cmd = ["bash", script, target, agent_args(names, out)]
    else:
        cmd = ["mvn", "-B", "clean", "test", "-Dmaven.test.failure.ignore=true"]
    code, seconds = run(cmd, target, os.path.join(out, "mvn.log"), LIMIT)
    for path in glob.glob(os.path.join(target, "**", "target", "surefire-reports", "TEST-*.xml"), recursive=True):
        module = os.path.relpath(os.path.dirname(os.path.dirname(os.path.dirname(path))), target)
        shutil.copy(path, os.path.join(out, module.replace(".", "root").replace(os.sep, "_") + "__" + os.path.basename(path)))
    with open(os.path.join(out, "done"), "w") as f:
        f.write("%s %s\n" % (code, seconds))
    print("%s exit=%s seconds=%s" % (os.path.relpath(out, OUT), code, seconds), flush=True)


def subject(row):
    folder = checkout(row["slug"], row["sha"])
    target = os.path.join(folder, row["module"]) if row["module"] else folder
    base = os.path.join(OUT, "chaosapi", row["slug"].replace("/", "__"))
    os.makedirs(base, exist_ok=True)
    if row["module"] and not os.path.exists(os.path.join(base, "installed")):
        cmd = ["mvn", "-B", "install", "-DskipTests", "-pl", row["module"], "-am"]
        code, _ = run(cmd, folder, os.path.join(base, "install.log"), LIMIT)
        if code != 0:
            print("%s install failed, see %s" % (row["slug"], os.path.join(base, "install.log")), flush=True)
            return
        open(os.path.join(base, "installed"), "w").close()
    for i in range(1, PLAIN + 1):
        one_run(target, os.path.join(base, "plain%02d" % i), [])
    for name in STRATEGIES:
        one_run(target, os.path.join(base, name), [name])
    one_run(target, os.path.join(base, "combined"), COMBINED)


if __name__ == "__main__":
    rows = [r for r in read_subjects("chaosapi.csv") if not sys.argv[1:] or r["slug"] in sys.argv[1:]]
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(subject, rows))
