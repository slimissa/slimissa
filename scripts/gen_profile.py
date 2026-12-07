#!/usr/bin/env python3
"""Regenerate the dynamic parts of the profile from live GitHub tags. Standard library only.

Writes:
  assets/hero.svg       alias-cycling banner (LASS / Le P'tit / WassWas) + a ticker tape of live versions
  assets/ecosystem.svg  dependency map, a node glows amber for BUMP_DAYS after its version changes
  data/versions.json    "generated_at" (UTC time of the run), current version per repo, its release date, the previous version, and every
                        release of the last BUMP_WINDOW_DAYS days (read by slimissa.github.io: keep its shape)
  README.md             only the block between <!-- versions:start --> and <!-- versions:end -->

History comes from the tags themselves: "since" is the release date of the current tag (tagger date
for an annotated tag, commit date otherwise), "from" is the previous semver tag, and "bumps" lists the
releases of the last BUMP_WINDOW_DAYS days. Tag dates are cached in data/versions.json ("tag_dates"),
so each tag costs API calls once. If a date cannot be read, a version change seen between two runs is
still recorded, dated the day it was seen.

Safety: a repo that cannot be read keeps its last known record, so a rate limit or an outage never
blanks the profile. Exits 1 without writing if nothing is known at all.

Offline preview: PROFILE_FIXTURE=fixture.json python3 scripts/gen_profile.py
  fixture.json = {"iso4217": {"tags": ["v1.2.0", "v1.3.0"], "dates": {"v1.3.0": "2026-12-01"},
                              "pushed_days_ago": 2}, ...}          ("dates" is optional)
PROFILE_TODAY=YYYY-MM-DD pins the clock (tests).
"""
import datetime as dt, json, os, re, sys, urllib.error, urllib.request

OWNER = "slimissa"
ALIASES = ["LASS", "Le P'tit", "WassWas"]
REAL_NAME = "Mohamed Salim Issa"
TAGLINE = "Lookahead bias should be a compile error."
ROLE = "Founder, QuantOS (project) · Kairouan, Tunisia"
BUMP_DAYS = 7            # how long a new version is flagged with ▲
BUMP_WINDOW_DAYS = 30    # how far back "bumps" goes
MAX_TAGS_DATED = 12      # per repo and run: bounds the API calls spent on dating tags

# name: (x, y, kind) on the map; pos None = not on the map, but still versioned in the README and tape
# kind: live = public, queried · private = drawn on the map, never queried or linked · planned = dashed
REPOS = {
    "iso3166": (30, 70, "live"), "iso10383": (255, 70, "live"),
    "exchange-calendar": (480, 70, "live"), "LAS_Shell": (705, 70, "private"),
    "iso4217": (30, 250, "live"), "asset-identifiers": (255, 250, "live"),
    "corporate-actions": (480, 250, "live"), "Tempus": (705, 250, "private"),
    "fin-conventions": (255, 410, "planned"), "settlement-calendar": (480, 410, "planned"),
    "cagoule": (None, None, "live"), "qlf-sentinel": (None, None, "live"),
}
# shown instead of "unreleased" for a public repo that has no semver tag yet
STATUS_NOTE = {"asset-identifiers": "built, release pending"}
W, H = 170, 56
EDGES = [("iso3166", "iso10383"), ("iso10383", "exchange-calendar"), ("exchange-calendar", "LAS_Shell"),
         ("iso4217", "asset-identifiers"), ("asset-identifiers", "corporate-actions"),
         ("iso10383", "asset-identifiers"), ("iso4217", "Tempus"), ("iso3166", "exchange-calendar")]
MARKET = ["USD 840", "EUR 978", "JPY 392", "TND 788", "XNYS", "XLON", "XTKS", "XPAR",
          "ACT/360", "30/360", "ACT/ACT ISDA", "T+1"]

STATE = "data/versions.json"
NOW = (dt.datetime.fromisoformat(os.environ["PROFILE_TODAY"] + "T12:00:00+00:00")
       if os.environ.get("PROFILE_TODAY") else dt.datetime.now(dt.timezone.utc))
TODAY = NOW.strftime("%Y-%m-%d")
CUTOFF = (NOW.date() - dt.timedelta(days=BUMP_WINDOW_DAYS)).isoformat()
GENERATED_AT = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")                  # ISO-8601 UTC, written on every run
KEYS = ("version", "since", "from", "status", "pushed_days_ago")   # the contract: every repo has all five
SEMVER = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?")


# ---------------------------------------------------------------- data
def api(path):
    req = urllib.request.Request(f"https://api.github.com{path}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "profile-readme"})
    if os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def semver_key(name):
    m = SEMVER.fullmatch(name)
    if not m: return None
    major, minor, patch, pre = m.groups()
    # a stable release sorts above any prerelease of the same number
    return (int(major), int(minor), int(patch), pre is None, pre or "")

def chain(tags):
    """Semver tags, newest first. Stable releases only, unless there is no stable release at all."""
    keyed = [(k, t) for t in tags if (k := semver_key(t))]
    stable = [kt for kt in keyed if kt[0][3]]
    return [t for _, t in sorted(stable or keyed, reverse=True)]

def pick(tags):
    c = chain(tags)
    return c[0] if c else None

def fetch(repo, fixture):
    """-> (semver chain newest first, days since last push or None). Raises on failure."""
    if fixture is not None:
        f = fixture[repo]
        return chain(f.get("tags", [])), f.get("pushed_days_ago")
    tags, page = [], 1
    while page <= 5:                       # the API does not sort tags by semver: read them all
        batch = api(f"/repos/{OWNER}/{repo}/tags?per_page=100&page={page}")
        tags += [t["name"] for t in batch]
        if len(batch) < 100: break
        page += 1
    pushed = api(f"/repos/{OWNER}/{repo}")["pushed_at"]
    age = (NOW - dt.datetime.fromisoformat(pushed.replace("Z", "+00:00"))).days
    return chain(tags), age

def tag_date(repo, tag, cache, fixture):
    """Release date of a tag (YYYY-MM-DD), or None if it cannot be read. Cached across runs."""
    c = cache.setdefault(repo, {})
    if tag in c: return c[tag]
    try:
        if fixture is not None:
            d = fixture[repo].get("dates", {}).get(tag)
        else:
            obj = api(f"/repos/{OWNER}/{repo}/git/ref/tags/{tag}")["object"]
            if obj["type"] == "tag":       # annotated: the tagger date is the release date
                d = api(f"/repos/{OWNER}/{repo}/git/tags/{obj['sha']}")["tagger"]["date"]
            else:                          # lightweight: the tagged commit's date
                d = api(f"/repos/{OWNER}/{repo}/git/commits/{obj['sha']}")["committer"]["date"]
            d = d[:10]
    except Exception as e:
        print(f"warn: {repo} {tag}: cannot date tag: {e}", file=sys.stderr)
        return None
    if d: c[tag] = d
    return d

def history(repo, tags, cache, fixture):
    """-> (since, from, bumps) for one repo, from its tags. bumps: releases on or after CUTOFF."""
    since = tag_date(repo, tags[0], cache, fixture)
    frm = tags[1] if len(tags) > 1 else None
    bumps = []
    for i, tag in enumerate(tags[:MAX_TAGS_DATED]):
        d = since if i == 0 else tag_date(repo, tag, cache, fixture)
        if d is None or d < CUTOFF: break
        bumps.append({"repo": repo, "from": tags[i + 1] if i + 1 < len(tags) else None, "to": tag, "date": d})
    return since, frm, bumps

def load_state():
    try:
        with open(STATE, encoding="utf-8") as f: return json.load(f)
    except FileNotFoundError:
        return {"repos": {}, "bumps": [], "tag_dates": {}}

def days_since(date):
    return (NOW.date() - dt.date.fromisoformat(date)).days if date else None


# ---------------------------------------------------------------- render
def esc(s): return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "&#39;")

def hot(rec):
    d = days_since(rec.get("since"))
    return d is not None and d <= BUMP_DAYS and rec.get("from") is not None

def hero_svg(info):
    # tape: live versions first, then the market codes; ▲ in green for a fresh bump
    items = []
    for repo, rec in info.items():
        if rec.get("version"):
            items.append((f"{repo} {rec['version']}" + (" ▲" if hot(rec) else ""), hot(rec)))
    items += [(m, False) for m in MARKET]
    seg = "  ·  ".join(t for t, _ in items) + "  ·  "
    seg_w = round(len(seg) * 7.2)           # 12px monospace ≈ 7.2px/char; textLength makes it exact
    copies = 900 // seg_w + 2
    spans = "".join(f'<tspan fill="#3fd17a">{esc(t)}</tspan>  ·  ' if h else f"{esc(t)}  ·  " for t, h in items)
    tape = "\n".join(f'<text y="21" x="{12 + i * seg_w}" textLength="{seg_w}" lengthAdjust="spacingAndGlyphs" '
                     f'xml:space="preserve">{spans}</text>' for i in range(copies))
    speed = max(20, seg_w // 22)            # ~22px/s whatever the tape length

    n, period = len(ALIASES), 3            # each alias holds the stage for `period` seconds
    total = n * period
    on = 100 / n
    aliases = "\n".join(
        f'<text class="sans alias" x="36" y="96" font-size="40" font-weight="800" letter-spacing="-.5" '
        f'style="animation-delay:{i * period}s">{esc(a)}</text>' for i, a in enumerate(ALIASES))
    akas = " · ".join(esc(a) for a in ALIASES)
    raw = "@09:30 universe SPY | momentum_filter | risk_filter ?> risk_check.py | execute ~> 2020:2023"
    cmd, chars = esc(raw), len(raw)
    cmd_w = chars * 7.8                    # 13px monospace ≈ 7.8px/char
    label = f"{' / '.join(ALIASES)}, {REAL_NAME}. {TAGLINE}"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 230" role="img" aria-label="{esc(label)}">
<style>
.mono{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}}
.sans{{font-family:system-ui,-apple-system,"Segoe UI",Helvetica,Arial,sans-serif}}
.tape{{animation:tape {speed}s linear infinite}}
@keyframes tape{{to{{transform:translateX(-{seg_w}px)}}}}
.alias{{fill:#eef2f8;opacity:0;animation:alias {total}s infinite}}
@keyframes alias{{0%{{opacity:0;transform:translateY(8px)}}{on*0.12:.2f}%{{opacity:1;transform:none}}{on*0.88:.2f}%{{opacity:1;transform:none}}{on:.2f}%{{opacity:0;transform:translateY(-8px)}}100%{{opacity:0}}}}
.typer{{animation:type 9s steps({chars}) infinite}}
@keyframes type{{0%{{transform:none}}60%,100%{{transform:translateX({cmd_w + 6:.0f}px)}}}}
.cur{{animation:blink 1s steps(1) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
.tick{{animation:pulse 3s ease-in-out infinite}}
@keyframes pulse{{0%,100%{{opacity:.35}}50%{{opacity:1}}}}
@media (prefers-reduced-motion:reduce){{.tape,.typer,.cur,.tick,.alias{{animation:none}}.alias{{opacity:0}}.alias:first-of-type{{opacity:1}}.typer{{transform:translateX({cmd_w + 6:.0f}px)}}}}
</style>
<rect width="900" height="230" rx="14" fill="#0b1220"/>
<rect x=".5" y=".5" width="899" height="229" rx="13.5" fill="none" stroke="#24324d"/>
<clipPath id="tapeclip"><rect x="0" y="0" width="900" height="34" rx="14"/></clipPath>
<g clip-path="url(#tapeclip)"><rect width="900" height="34" fill="#111b2e"/>
<g class="tape mono" font-size="12" fill="#6f86ad">
{tape}
</g></g>
<rect x="860" y="0" width="40" height="34" fill="#111b2e"/><circle class="tick" cx="880" cy="17" r="4" fill="#f2b84b"/>
<g>
{aliases}
</g>
<text class="sans" x="38" y="124" font-size="15" fill="#9fb2d3">{esc(REAL_NAME)} · aka {akas} · {esc(ROLE)}</text>
<text class="sans" x="38" y="152" font-size="17" fill="#f2b84b">{esc(TAGLINE)}</text>
<text class="mono" x="38" y="192" font-size="13" fill="#7aa2ff">{cmd}</text>
<g class="typer"><rect x="38" y="172" width="{cmd_w + 20:.0f}" height="30" fill="#0b1220"/><rect class="cur" x="38" y="180" width="8" height="15" fill="#7aa2ff"/></g>
</svg>
'''

def fit(text, max_chars, size):
    """Shrink the font of a label that would overflow a node box (W minus padding)."""
    return "" if len(text) <= max_chars else f' style="font-size:{size * max_chars / len(text):.1f}px"'

def ecosystem_svg(info):
    edges = []
    for a, b in EDGES:
        ax, ay, _ = REPOS[a]; bx, by, _ = REPOS[b]
        if (a, b) == ("iso3166", "exchange-calendar"): d = f"M{ax+W/2} {ay} C{ax+W/2} 18 {bx+W/2} 18 {bx+W/2} {by}"
        elif (a, b) == ("iso4217", "Tempus"): d = f"M{ax+W/2} {ay+H} C{ax+W/2} 392 {bx+W/2} 392 {bx+W/2} {by+H}"
        elif ay == by: d = f"M{ax+W} {ay+H/2} L{bx} {by+H/2}"
        else: d = f"M{ax+W/2} {ay+H} L{bx+W/2} {by}"
        edges.append(f'<path class="flow" d="{d}"/>')
    nodes = []
    for name, (x, y, kind) in REPOS.items():
        if x is None: continue
        rec = info.get(name, {})
        if kind == "planned":
            sub, cls = "planned", "node planned"
        elif kind == "private":
            sub, cls = "private · in dev", "node private"
        else:
            v = rec.get("version") or rec.get("status") or "n/a"
            age = rec.get("pushed_days_ago")
            sub = v if age is None else f"{v} · {'today' if age == 0 else str(age) + 'd ago'}"
            if len(sub) > 19: sub = v  # a long prerelease tag drops the age so it stays in its box
            cls = "node"
            if hot(rec): sub, cls = f"▲ {sub}", "node hot"
        nodes.append(f'<g class="{cls}"><rect x="{x}" y="{y}" width="{W}" height="{H}" rx="8"/>'
                     f'<text class="n" x="{x+12}" y="{y+23}"{fit(name, 17, 14)}>{esc(name)}</text><text class="v" x="{x+12}" y="{y+43}"{fit(sub, 21, 12)}>{esc(sub)}</text></g>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 520" role="img" aria-label="Dependency map of the QuantOS registries with their latest versions">
<style>
text{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}}
.node rect{{fill:#111b2e;stroke:#2c3d5e}} .node .n{{font-size:14px;font-weight:700;fill:#eef2f8}} .node .v{{font-size:12px;fill:#9fb2d3}}
.hot rect{{stroke:#f2b84b;animation:glow 2.4s ease-in-out infinite}} .hot .v{{fill:#f2b84b}}
@keyframes glow{{0%,100%{{stroke-opacity:.35}}50%{{stroke-opacity:1}}}}
.planned rect{{fill:none;stroke:#44567a;stroke-dasharray:4 4}} .planned .n,.planned .v{{fill:#6f86ad}}
.private rect{{fill:#0e1626;stroke:#3a4a6b;stroke-dasharray:1 3}} .private .v{{fill:#6f86ad;font-style:italic}}
.flow{{fill:none;stroke:#7aa2ff;stroke-width:1.6;stroke-dasharray:5 9;opacity:.8;animation:d 1.4s linear infinite}}
@keyframes d{{to{{stroke-dashoffset:-14}}}}
.cap{{font-size:12px;fill:#6f86ad}}
@media (prefers-reduced-motion:reduce){{.flow,.hot rect{{animation:none}}}}
</style>
<rect width="920" height="520" rx="14" fill="#0b1220"/><rect x=".5" y=".5" width="919" height="519" rx="13.5" fill="none" stroke="#24324d"/>
{chr(10).join(edges)}
{chr(10).join(nodes)}
<text class="cap" x="40" y="504">standards flow right to the tools that consume them · ▲ = new version in the last {BUMP_DAYS} days · refreshed {TODAY}</text>
</svg>
'''

def readme_block(info, bumps):
    rows = ["| Project | Version | Since | Previous |", "|---|---|---|---|"]
    for name, (_, _, kind) in REPOS.items():
        if kind != "live": continue
        rec = info.get(name, {})
        v = rec.get("version")
        cell = f"`{v}`" + (" 🟢 ▲" if hot(rec) else "") if v else (rec.get("status") or "n/a")
        rows.append(f"| [{name}](https://github.com/{OWNER}/{name}) | {cell} | {rec.get('since') or '–'} | "
                    f"{('`' + rec['from'] + '`') if rec.get('from') else '–'} |")
    tape = " · ".join(f"`{b['date']}` **{b['repo']}** {b['from'] or '∅'} → {b['to']}" for b in bumps[:6])
    out = "\n".join(rows)
    if tape: out += f"\n\n**Release tape:** {tape}"
    out += f"\n\n<sub>Refreshed {TODAY} from the GitHub API by `scripts/gen_profile.py`. ▲ = new version in the last {BUMP_DAYS} days.</sub>"
    return out

def patch_readme(block):
    try:
        text = open("README.md", encoding="utf-8").read()
    except FileNotFoundError:
        print("warn: README.md missing", file=sys.stderr); return
    pat = re.compile(r"(<!-- versions:start -->\n).*?(\n<!-- versions:end -->)", re.S)
    if not pat.search(text):
        print("warn: README.md has no versions markers; left untouched", file=sys.stderr); return
    open("README.md", "w", encoding="utf-8").write(pat.sub(lambda m: m.group(1) + block + m.group(2), text))


# ---------------------------------------------------------------- main
def main():
    fixture = None
    if os.environ.get("PROFILE_FIXTURE"):
        fixture = json.load(open(os.environ["PROFILE_FIXTURE"], encoding="utf-8"))
    state = load_state()
    old, old_bumps = state.get("repos", {}), state.get("bumps", [])
    cache = state.get("tag_dates", {})
    info, new_bumps, read_ok = {}, [], set()
    for name, (_, _, kind) in REPOS.items():
        if kind != "live": continue
        prev = {k: old.get(name, {}).get(k) for k in KEYS}
        try:
            tags, age = fetch(name, fixture)
        except urllib.error.HTTPError as e:
            print(f"warn: {name}: {e}", file=sys.stderr)
            if not prev["version"]: prev["status"] = "not public" if e.code == 404 else "n/a"
            info[name] = prev; continue
        except Exception as e:
            print(f"warn: {name}: {e}", file=sys.stderr); info[name] = prev; continue
        read_ok.add(name)
        rec = {"version": None, "since": None, "from": None, "status": None, "pushed_days_ago": age}
        if not tags:
            rec["status"] = STATUS_NOTE.get(name, "unreleased")
        else:
            v = rec["version"] = tags[0]
            since, frm, bumps = history(name, tags, cache, fixture)
            rec["since"], rec["from"] = since, frm
            new_bumps += bumps
            if since is None:                       # tag date unreadable: fall back to what runs saw
                if prev["version"] and v != prev["version"]:
                    rec["since"], rec["from"] = TODAY, prev["version"]
                    new_bumps.append({"repo": name, "from": prev["version"], "to": v, "date": TODAY})
                elif v == prev["version"]:
                    rec["since"] = prev["since"]
            if prev["version"] and v != prev["version"]:
                print(f"bump: {name} {prev['version']} -> {v}")
            cache[name] = {t: d for t, d in cache.get(name, {}).items() if t in tags[:MAX_TAGS_DATED]}
        info[name] = rec
    if not read_ok and not any(r.get("version") for r in info.values()):
        sys.exit("error: no repository readable and no saved state; nothing written")

    # releases of the window: fresh ones from the tags, plus remembered ones not re-derived this run
    seen = {(b["repo"], b["to"]) for b in new_bumps}
    bumps = new_bumps + [b for b in old_bumps if (b["repo"], b["to"]) not in seen]
    bumps = sorted((b for b in bumps if b["date"] >= CUTOFF), key=lambda b: (b["date"], b["repo"], b["to"]), reverse=True)

    os.makedirs("assets", exist_ok=True); os.makedirs("data", exist_ok=True)
    open("assets/hero.svg", "w", encoding="utf-8").write(hero_svg(info))
    open("assets/ecosystem.svg", "w", encoding="utf-8").write(ecosystem_svg(info))
    patch_readme(readme_block(info, bumps))
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump({"generated_at": GENERATED_AT, "repos": info, "bumps": bumps, "tag_dates": cache},
                  f, indent=2, sort_keys=True); f.write("\n")
    print(f"ok: {len(read_ok)} repos read live, {len(bumps)} releases in the last {BUMP_WINDOW_DAYS} days")

if __name__ == "__main__": main()
