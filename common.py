"""Shared paths, tool environment and a command runner with a time limit."""
import csv
import glob
import os
import signal
import subprocess
import time
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, "work")
SUBJECTS = os.path.join(WORK, "subjects")
OUT = os.path.join(WORK, "out")


def tool_env():
    """Environment with the JDK 8 and Maven from setup.sh first on PATH."""
    env = dict(os.environ)
    jdk = os.path.join(WORK, "tools", "jdk8")
    home = os.path.join(jdk, "Contents", "Home")
    if not os.path.isdir(home):
        home = jdk
    mvn = glob.glob(os.path.join(WORK, "tools", "apache-maven-*", "bin"))
    if os.path.isdir(home) and mvn:
        env["JAVA_HOME"] = home
        env["PATH"] = os.pathsep.join([mvn[0], os.path.join(home, "bin"), env["PATH"]])
    return env


def run(cmd, cwd, log, limit, env=None):
    """Run cmd, write output to log, stop the whole process group at the limit.

    Returns (exit code or 'timeout', seconds).
    """
    start = time.time()
    with open(log, "w") as out:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT,
                                env=env or tool_env(), start_new_session=True)
        try:
            code = proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            code = "timeout"
    return code, round(time.time() - start)


def read_subjects(name):
    with open(os.path.join(ROOT, "subjects", name)) as f:
        return [r for r in csv.DictReader(f) if not r["slug"].startswith("#")]


def checkout(slug, sha):
    """Clone slug at sha under work/subjects, return the folder."""
    folder = os.path.join(SUBJECTS, slug.replace("/", "__"))
    if not os.path.isdir(folder):
        os.makedirs(SUBJECTS, exist_ok=True)
        subprocess.check_call(["git", "clone", "-q", "https://github.com/" + slug, folder])
        subprocess.check_call(["git", "-C", folder, "checkout", "-q", sha])
        subprocess.check_call(["git", "-C", folder, "submodule", "update", "-q", "--init", "--recursive"])
    return folder


def surefire(folder):
    """Map test id to 'pass', 'fail' or 'skip' from every surefire XML under folder."""
    result = {}
    paths = [os.path.join(top, name) for top, _, names in os.walk(folder)
             for name in names if "TEST-" in name and name.endswith(".xml")]
    for path in paths:
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        for case in root.iter("testcase"):
            test = case.get("classname", "") + "#" + case.get("name", "")
            if any(case.find(tag) is not None for tag in ("failure", "error", "flakyFailure", "flakyError")):
                result[test] = "fail"
            elif case.find("skipped") is not None:
                result.setdefault(test, "skip")
            else:
                result.setdefault(test, "pass")
    return result
