#!/usr/bin/env python3
"""Regenerate assets/ecosystem.svg from live GitHub data. Standard library only.
Exits 1 without writing if no repo is readable, so a good SVG is never replaced by an empty one."""
import datetime as dt, json, os, re, sys, urllib.error, urllib.request

OWNER = "slimissa"
NODES = {  # name: (x, y, kind); "planned" nodes are drawn dashed and never queried
    "iso3166": (30, 70, "live"), "iso10383": (255, 70, "live"),
    "exchange-calendar": (480, 70, "live"), "LAS_Shell": (705, 70, "live"),
    "iso4217": (30, 250, "live"), "asset-identifiers": (255, 250, "live"),
    "corporate-actions": (480, 250, "live"), "Tempus": (705, 250, "live"),
    "fin-conventions": (255, 410, "planned"), "settlement-calendar": (480, 410, "planned"),
}
W, H = 170, 56
EDGES = [("iso3166", "iso10383"), ("iso10383", "exchange-calendar"), ("exchange-calendar", "LAS_Shell"),
         ("iso4217", "asset-identifiers"), ("asset-identifiers", "corporate-actions"),
         ("iso10383", "asset-identifiers"), ("iso4217", "Tempus"), ("iso3166", "exchange-calendar")]

def api(path):
    req = urllib.request.Request(f"https://api.github.com{path}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "profile-readme"})
    if os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def latest(repo):
    tags = api(f"/repos/{OWNER}/{repo}/tags?per_page=100")
    vers = [(tuple(map(int, m.groups())), t["name"]) for t in tags
            if (m := re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", t["name"]))]
    pushed = api(f"/repos/{OWNER}/{repo}")["pushed_at"]
    age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(pushed.replace("Z", "+00:00"))).days
    return (max(vers)[1] if vers else "no tag"), age

def esc(s): return s.replace("&", "&amp;").replace("<", "&lt;")

def main():
    info, ok = {}, 0
    for name, (_, _, kind) in NODES.items():
        if kind == "planned": continue
        try: info[name] = latest(name); ok += 1
        except urllib.error.HTTPError as e:
            print(f"warn: {name}: {e}", file=sys.stderr)
            info[name] = ("not public" if e.code == 404 else "n/a", None)
        except Exception as e: print(f"warn: {name}: {e}", file=sys.stderr); info[name] = ("n/a", None)
    if ok == 0: sys.exit("error: no repository readable; leaving assets/ecosystem.svg untouched")
    edges = []
    for a, b in EDGES:
        ax, ay, _ = NODES[a]; bx, by, _ = NODES[b]
        if (a, b) == ("iso3166", "exchange-calendar"): d = f"M{ax+W/2} {ay} C{ax+W/2} 18 {bx+W/2} 18 {bx+W/2} {by}"
        elif (a, b) == ("iso4217", "Tempus"): d = f"M{ax+W/2} {ay+H} C{ax+W/2} 392 {bx+W/2} 392 {bx+W/2} {by+H}"
        elif ay == by: d = f"M{ax+W} {ay+H/2} L{bx} {by+H/2}"
        else: d = f"M{ax+W/2} {ay+H} L{bx+W/2} {by}"
        edges.append(f'<path class="flow" d="{d}"/>')
    nodes = []
    for name, (x, y, kind) in NODES.items():
        v, age = info.get(name, ("planned", None))
        if kind == "planned": sub = "planned"
        elif age is None: sub = v
        else: sub = f"{v} · {'today' if age == 0 else str(age) + 'd ago'}"
        cls = "node planned" if kind == "planned" else "node"
        nodes.append(f'<g class="{cls}"><a href="https://github.com/{OWNER}/{name}"><rect x="{x}" y="{y}" width="{W}" height="{H}" rx="8"/>'
                     f'<text class="n" x="{x+12}" y="{y+23}">{esc(name)}</text><text class="v" x="{x+12}" y="{y+43}">{esc(sub)}</text></a></g>')
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 520" role="img" aria-label="Dependency map of the QuantOS registries with their latest versions">
<style>
text{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}}
.node rect{{fill:#111b2e;stroke:#2c3d5e}} .node .n{{font-size:14px;font-weight:700;fill:#eef2f8}} .node .v{{font-size:12px;fill:#9fb2d3}}
.planned rect{{fill:none;stroke:#44567a;stroke-dasharray:4 4}} .planned .n,.planned .v{{fill:#6f86ad}}
.flow{{fill:none;stroke:#7aa2ff;stroke-width:1.6;stroke-dasharray:5 9;opacity:.8;animation:d 1.4s linear infinite}}
@keyframes d{{to{{stroke-dashoffset:-14}}}}
.cap{{font-size:12px;fill:#6f86ad}}
@media (prefers-reduced-motion:reduce){{.flow{{animation:none}}}}
</style>
<rect width="920" height="520" rx="14" fill="#0b1220"/><rect x=".5" y=".5" width="919" height="519" rx="13.5" fill="none" stroke="#24324d"/>
{chr(10).join(edges)}
{chr(10).join(nodes)}
<text class="cap" x="40" y="504">standards flow right to the tools that consume them · refreshed {stamp} from the GitHub API</text>
</svg>
'''
    os.makedirs("assets", exist_ok=True)
    open("assets/ecosystem.svg", "w", encoding="utf-8").write(svg)
    print(f"wrote assets/ecosystem.svg ({ok} repos read)")

if __name__ == "__main__": main()
