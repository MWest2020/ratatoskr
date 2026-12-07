#!/usr/bin/env python3
"""Context for the weekly `proposals` job: every open OpenSpec proposal with its
Why, so `claude -p` can summarise without reading a single file itself.

Until 2026-12-07 the job's context_cmd took the line straight after `## Why`.
That line is blank in every proposal, so all 52 came through as name-only. The
job's Claude concluded "every proposal.md is empty", went looking with tools it
does not have, and guessed the rest from the names. It also listed parked and
archived repos (crible, Ops_to_Biz, ...) and ratatoskr twice, because the
listener checkout is a worktree of the same repository.

    python3 jobs/proposals_context.py [root]     # root defaults to /home/agent
"""
import glob
import os
import re
import subprocess
import sys

OWNER = "MWest2020"
WHY_MAX = 140
# Parked on 2026-11-23 (archived on GitHub) plus habitat's test fixture, which
# is never real work. The GitHub archive flag is read live as well; this list is
# the fallback for when gh is unreachable, and the only source for fixtures.
PARKED = {"bubbels2", "crible", "ops_to_biz", "corgistration", "loepie",
          "habitat-testrepo"}

HEADING = re.compile(r"^#{1,6}\s")
WHY = re.compile(r"^#{1,6}\s*why\b", re.I)
COMMENT = re.compile(r"<!--.*?-->", re.S)
# A Why that is only a template stub: "TODO", "TBD", "...", "<describe>",
# "[1-2 sentences on the problem]".
PLACEHOLDER = re.compile(
    r"^(?:todo|tbd|fixme|wip|placeholder|n\.?v\.?t\.?|-+|\.+|…|<[^>]*>|\[[^\]]*\])"
    r"[\s.:!]*$", re.I)
WITHDRAWN = re.compile(r"^(?:this change is withdrawn|withdrawn\b|"
                       r"deze change is ingetrokken|ingetrokken\b)", re.I)
MIN_WHY = 20


def why(text):
    """The Why section as one line: everything between the Why heading and the
    next heading, HTML comments dropped, whitespace collapsed. '' when absent."""
    lines, inside = [], False
    for line in text.splitlines():
        if WHY.match(line):
            inside = True
            continue
        if inside and HEADING.match(line):
            break
        if inside:
            lines.append(line)
    return " ".join(COMMENT.sub(" ", "\n".join(lines)).split())


def soort(w):
    """'open', 'leeg' (empty or a template stub) or 'ingetrokken'."""
    if len(w) < MIN_WHY or PLACEHOLDER.match(w):
        return "leeg"
    if WITHDRAWN.match(w):
        return "ingetrokken"
    return "open"


def kort(w, n=WHY_MAX):
    return w if len(w) <= n else w[:n - 1].rstrip() + "…"


def gearchiveerd():
    """Lower-cased names of OWNER's archived repos, or None when gh fails."""
    try:
        r = subprocess.run(["gh", "repo", "list", OWNER, "--archived", "--limit",
                            "300", "--json", "name", "--jq", ".[].name"],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    return {n.strip().lower() for n in r.stdout.splitlines() if n.strip()}


def repo_van(checkout):
    """(repo name, HEAD commit time) of a checkout. Worktrees of one repository
    share a common git dir, so they get the same name: ratatoskr-listener is
    ratatoskr. Not a git checkout: its own directory name, time 0."""
    def git(*a):
        r = subprocess.run(["git", "-C", checkout, *a], capture_output=True,
                           text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else ""
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir")
    naam = os.path.basename(checkout)
    if common:
        naam = os.path.basename(os.path.dirname(common) if
                                os.path.basename(common) == ".git" else common)
    tijd = git("log", "-1", "--format=%ct")
    return naam, int(tijd) if tijd.isdigit() else 0


def verzamel(root, archief):
    """{repo: [(change, why, soort)]} for the newest checkout of each repo, plus
    the sorted names of the repos skipped as parked or archived."""
    per_checkout = {}
    for p in glob.glob(os.path.join(root, "*", "openspec", "changes", "*", "proposal.md")):
        checkout = p.split(os.sep + "openspec" + os.sep)[0]
        per_checkout.setdefault(checkout, []).append(p)
    gekozen, overgeslagen = {}, set()
    for checkout, paden in per_checkout.items():
        naam, tijd = repo_van(checkout)
        if naam.lower() in PARKED | (archief or set()):
            overgeslagen.add(naam)
            continue
        if naam not in gekozen or tijd > gekozen[naam][0]:
            gekozen[naam] = (tijd, paden)
    repos = {}
    for naam, (_, paden) in gekozen.items():
        for p in sorted(paden):
            change = os.path.basename(os.path.dirname(p))
            with open(p, encoding="utf-8", errors="replace") as f:
                w = why(f.read())
            repos.setdefault(naam, []).append((change, w, soort(w)))
    return repos, sorted(overgeslagen, key=str.lower)


def render(repos, overgeslagen, archief_bekend=True):
    """Notes first, list after: run-job.py cuts the context at 6000 characters,
    and a cut must cost the tail of the list, never what was left out and why."""
    kop, lijst, leeg, ingetrokken = [], [], [], []
    for naam in sorted(repos, key=str.lower):
        open_ = [(c, w) for c, w, s in repos[naam] if s == "open"]
        leeg += [f"{naam}/{c}" for c, _, s in repos[naam] if s == "leeg"]
        ingetrokken += [f"{naam}/{c}" for c, _, s in repos[naam] if s == "ingetrokken"]
        if open_:
            lijst.append(f"== {naam} ==")
            lijst += [f"- {c}: {kort(w)}" for c, w in open_]
    n = sum(1 for r in repos.values() for _, _, s in r if s == "open")
    kop.append(f"{n} open proposals. Elke regel is het begin van de Why-sectie "
               "uit de proposal.md zelf; meer is er niet na te lezen.")
    if overgeslagen:
        kop.append(f"Niet getoond, geparkeerde/gearchiveerde repos: {', '.join(overgeslagen)}.")
    if not archief_bekend:
        kop.append("(gh onbereikbaar: alleen de vaste lijst geparkeerde repos is "
                   "uitgesloten, niet het live GitHub-archief.)")
    if ingetrokken:
        kop.append(f"Niet getoond, ingetrokken: {', '.join(ingetrokken)}.")
    if leeg:
        kop.append(f"Niet getoond, lege of placeholder-Why: {', '.join(leeg)}.")
    return "\n".join(kop + [""] + (lijst or ["(geen open proposals)"]))


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "/home/agent"
    archief = gearchiveerd()
    repos, overgeslagen = verzamel(root, archief)
    print(render(repos, overgeslagen, archief is not None))


if __name__ == "__main__":
    main()
