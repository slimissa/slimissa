"""Offline tests for scripts/gen_profile.py. Standard library only: python3 -m unittest discover -s tests -v

Every run happens in a temporary copy, with a fixture instead of the GitHub API and a pinned clock.
"""
import json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "gen_profile.py")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")     # ISO-8601 UTC, second precision
KEYS = ("version", "since", "from", "status", "pushed_days_ago")


def contract_errors(doc):
    """The shape slimissa.github.io reads. Extra keys are allowed; none of these may go or change type."""
    errs = []
    if not isinstance(doc, dict): return ["top level is not an object"]
    if not (isinstance(doc.get("generated_at"), str) and STAMP.match(doc["generated_at"])):
        errs.append('"generated_at" is missing or not ISO-8601 UTC (YYYY-MM-DDTHH:MM:SSZ)')
    if not isinstance(doc.get("repos"), dict): errs.append('"repos" is not an object')
    if not isinstance(doc.get("bumps"), list): errs.append('"bumps" is not a list')
    for name, rec in (doc.get("repos") or {}).items():
        for k in KEYS:
            if k not in rec: errs.append(f"{name}: missing {k}")
        for k in ("version", "from", "status"):
            if rec.get(k) is not None and not isinstance(rec[k], str): errs.append(f"{name}.{k}: not a string")
        if rec.get("since") is not None and not (isinstance(rec["since"], str) and DATE.match(rec["since"])):
            errs.append(f"{name}.since: not YYYY-MM-DD")
        p = rec.get("pushed_days_ago")
        if p is not None and (not isinstance(p, int) or isinstance(p, bool)): errs.append(f"{name}.pushed_days_ago: not an int")
    for i, b in enumerate(doc.get("bumps") or []):
        for k in ("repo", "from", "to", "date"):
            if k not in b: errs.append(f"bumps[{i}]: missing {k}")
        if not isinstance(b.get("repo"), str) or not isinstance(b.get("to"), str): errs.append(f"bumps[{i}]: repo/to not strings")
        if b.get("from") is not None and not isinstance(b["from"], str): errs.append(f"bumps[{i}].from: not a string")
        if not (isinstance(b.get("date"), str) and DATE.match(b["date"])): errs.append(f"bumps[{i}].date: not YYYY-MM-DD")
    return errs


class Sandbox:
    """A throwaway profile checkout: the script, a README with the markers, and optional saved state."""
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="profile-test-")
        os.makedirs(os.path.join(self.dir, "scripts"))
        shutil.copy(SCRIPT, os.path.join(self.dir, "scripts"))
        with open(os.path.join(self.dir, "README.md"), "w", encoding="utf-8") as f:
            f.write("# t\n<!-- versions:start -->\nx\n<!-- versions:end -->\n")

    def run(self, fixture, today):
        path = os.path.join(self.dir, "fixture.json")
        with open(path, "w", encoding="utf-8") as f: json.dump(fixture, f)
        env = dict(os.environ, PROFILE_FIXTURE=path, PROFILE_TODAY=today)
        env.pop("GITHUB_TOKEN", None)
        out = subprocess.run([sys.executable, "-I", "scripts/gen_profile.py"], cwd=self.dir, env=env,
                             capture_output=True, text=True)
        if out.returncode != 0: raise AssertionError(out.stdout + out.stderr)
        return self.state()

    def state(self):
        with open(os.path.join(self.dir, "data", "versions.json"), encoding="utf-8") as f: return json.load(f)

    def read(self, rel):
        with open(os.path.join(self.dir, rel), encoding="utf-8") as f: return f.read()

    def close(self): shutil.rmtree(self.dir, ignore_errors=True)


def repo(tags, dates=None, age=1):
    return {"tags": tags, "dates": dates or {}, "pushed_days_ago": age}


class Contract(unittest.TestCase):
    def test_committed_versions_json_matches_contract(self):
        with open(os.path.join(ROOT, "data", "versions.json"), encoding="utf-8") as f:
            self.assertEqual(contract_errors(json.load(f)), [])


class History(unittest.TestCase):
    def setUp(self): self.sb = Sandbox()
    def tearDown(self): self.sb.close()

    def test_every_run_writes_generated_at(self):
        s = self.sb.run({"iso4217": repo(["v1.0.0"])}, "2026-12-08")
        self.assertEqual(s["generated_at"], "2026-12-08T12:00:00Z")      # PROFILE_TODAY pins noon UTC
        s = self.sb.run({"iso4217": repo(["v1.0.0"])}, "2026-12-09")     # nothing else changed: still refreshed
        self.assertEqual(s["generated_at"], "2026-12-09T12:00:00Z")

    def test_first_run_backfills_history_from_tag_dates(self):
        s = self.sb.run({"iso4217": repo(["v1.0.0", "v1.1.0", "v1.2.0", "junk"],
                                         {"v1.0.0": "2026-10-01", "v1.1.0": "2026-11-20", "v1.2.0": "2026-12-05"})},
                        "2026-12-08")
        self.assertEqual(contract_errors(s), [])
        r = s["repos"]["iso4217"]
        self.assertEqual((r["version"], r["since"], r["from"], r["status"]), ("v1.2.0", "2026-12-05", "v1.1.0", None))
        self.assertEqual([(b["from"], b["to"], b["date"]) for b in s["bumps"]],
                         [("v1.1.0", "v1.2.0", "2026-12-05"), ("v1.0.0", "v1.1.0", "2026-11-20")])  # v1.0.0 is > 30 days old

    def test_new_release_between_runs_is_recorded(self):
        d = {"v1.0.0": "2026-11-01"}
        self.sb.run({"iso4217": repo(["v1.0.0"], d)}, "2026-12-01")
        d2 = dict(d, **{"v1.1.0": "2026-12-08"})
        s = self.sb.run({"iso4217": repo(["v1.0.0", "v1.1.0"], d2)}, "2026-12-08")
        r = s["repos"]["iso4217"]
        self.assertEqual((r["version"], r["since"], r["from"]), ("v1.1.0", "2026-12-08", "v1.0.0"))
        self.assertIn({"repo": "iso4217", "from": "v1.0.0", "to": "v1.1.0", "date": "2026-12-08"}, s["bumps"])
        self.assertIn("▲", self.sb.read("assets/hero.svg"))

    def test_change_is_recorded_even_when_tag_dates_are_unreadable(self):
        self.sb.run({"iso4217": repo(["v1.0.0"])}, "2026-12-01")
        s = self.sb.run({"iso4217": repo(["v1.0.0", "v1.1.0"])}, "2026-12-08")
        r = s["repos"]["iso4217"]
        self.assertEqual((r["since"], r["from"]), ("2026-12-08", "v1.0.0"))
        self.assertIn({"repo": "iso4217", "from": "v1.0.0", "to": "v1.1.0", "date": "2026-12-08"}, s["bumps"])
        s = self.sb.run({"iso4217": repo(["v1.0.0", "v1.1.0"])}, "2026-12-09")   # next run: kept, not re-dated
        self.assertEqual(s["repos"]["iso4217"]["since"], "2026-12-08")
        self.assertEqual(len([b for b in s["bumps"] if b["to"] == "v1.1.0"]), 1)

    def test_bumps_older_than_30_days_expire(self):
        self.sb.run({"iso4217": repo(["v1.0.0", "v1.1.0"], {"v1.0.0": "2026-11-01", "v1.1.0": "2026-12-01"})}, "2026-12-08")
        s = self.sb.run({"iso4217": repo(["v1.0.0", "v1.1.0"])}, "2027-01-15")
        self.assertEqual(s["bumps"], [])
        self.assertEqual(s["repos"]["iso4217"]["since"], "2026-12-01")   # from the cache, no API call needed

    def test_unreadable_repo_keeps_its_last_record(self):
        self.sb.run({"iso4217": repo(["v1.0.0"], {"v1.0.0": "2026-12-01"}), "iso3166": repo(["v2.0.0"])}, "2026-12-08")
        s = self.sb.run({"iso3166": repo(["v2.0.0"])}, "2026-12-09")       # iso4217 missing = API failure
        self.assertEqual(contract_errors(s), [])
        self.assertEqual((s["repos"]["iso4217"]["version"], s["repos"]["iso4217"]["since"]), ("v1.0.0", "2026-12-01"))

    def test_prerelease_only_and_status_note(self):
        s = self.sb.run({"cagoule": repo(["v0.1.0-alpha.1", "v0.1.0-alpha.2"]), "asset-identifiers": repo([])}, "2026-12-08")
        self.assertEqual(s["repos"]["cagoule"]["version"], "v0.1.0-alpha.2")
        self.assertEqual(s["repos"]["asset-identifiers"]["status"], "built, release pending")
        self.assertEqual(contract_errors(s), [])


class Wording(unittest.TestCase):
    def test_no_cto_title_anywhere(self):
        for rel in ("README.md", "assets/hero.svg", "assets/ecosystem.svg", "scripts/gen_profile.py"):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                self.assertIsNone(re.search(r"\bcto\b", f.read(), re.I), rel)

    def test_generated_hero_says_founder_project(self):
        sb = Sandbox()
        try:
            sb.run({"iso4217": repo(["v1.0.0"])}, "2026-12-08")
            hero = sb.read("assets/hero.svg")
            self.assertIn("Founder, QuantOS (project)", hero)
            self.assertIsNone(re.search(r"\bcto\b", hero, re.I))
        finally:
            sb.close()


if __name__ == "__main__": unittest.main()
