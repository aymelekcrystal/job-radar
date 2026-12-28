#!/usr/bin/env python3
"""Job Radar v2: company career sites first.

Usage: python radar.py [--dry-run] [--only fast,workday,wide,topup] [--max-boards N]
"""
import functools, hashlib, json, os, re, sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import math, random, time
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from jr import filters, lists, notify, platforms, resolve, sources, wide
from jr.common import ET, NOW, BotCheck, NotFound, age_hours, iso, to_lines

ROOT = Path(__file__).parent
JOBS, DESC, STATE = ROOT / "docs/jobs.json", ROOT / "docs/desc.json", ROOT / "data/state.json"
STAMP = NOW.isoformat(timespec="seconds")
ARGS = sys.argv[1:]


def arg(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS and ARGS.index(name) + 1 < len(ARGS) else default


def load(p, default):
    """A missing file is a first run. A file that is there but cut off or unreadable stops the run: starting from
    nothing would forget every posting already judged and announce the whole list as new."""
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text())
    except Exception as ex:
        raise SystemExit(f"{p.name} cannot be read ({type(ex).__name__}); nothing was changed") from None


def read_list(p):
    return [l.strip() for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def bucket(s, n):
    return int(hashlib.md5(s.encode()).hexdigest()[:8], 16) % n


def slot_due(times, last_iso, now_et):
    """True if a scheduled time of day has passed today (ET) and we have not run since it."""
    last = datetime.fromisoformat(last_iso).astimezone(ET) if last_iso else None
    for t in times:
        h, m = map(int, t.split(":"))
        s = now_et.replace(hour=h, minute=m, second=0, microsecond=0)
        if now_et >= s and (last is None or last < s):
            return True
    return False


def norm(s):
    return re.sub(r"\W+", "", (s or "").lower())


TEXT_MAX = 7000


def put(path, text):
    """Write a state file whole or not at all: a run killed in the middle of a write left a cut file that stopped every later run."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


# a name that stands for "some employer on this career system": two boards with it are two companies
_NO_NAME = re.compile(r"(?i)^(paylocity|adp|paycom|ukg|ultipro) employer$|^[A-Z][a-z]{2}\d{4}[A-Z][a-z]{2,4}$")


def ckey(j):
    return (norm(j["title"]), normc(j["company"]) + ("@" + j.get("board", "") if _NO_NAME.match(j.get("company") or "") else ""))


def normc(s):
    """A company's name for comparing: "NVIDIA" and "NVIDIA Corporation" are one company."""
    return norm(re.sub(r"(?i)[,.]?\s+\b(inc|llc|l\.l\.c|ltd|corp|corporation|co|company|incorporated|gmbh|plc|holdings)\b\.?", " ", s or ""))


def show_loc(locs):
    seen, out = set(), []
    for t, c in locs:
        t = t or c
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out[0] + (f" (+{len(out) - 1} more)" if len(out) > 1 else "") if out else ""


RULE_KEYS = ("include", "exclude", "exclude_soft", "strong", "ai_terms", "ai_roles", "senior", "other_profession", "ece_include",
             "ece_exclude", "skip_companies", "consulting_companies", "consulting_keep", "max_age_days", "other_states")
SEARCH_READ = {"oracle", "ukg", "jibe", "icims", "paycom", "amazon"}
_WD_JOB = re.compile(r"https://([^./]+)\.wd\d+\.myworkdayjobs\.com/.*_([A-Za-z0-9\-]+)$")
_ORA_JOB = re.compile(r"https://([a-z0-9.\-]+oraclecloud\.com)/.*/job/(\d+)", re.I)


def posting_key(url):
    """The posting itself, however it was reached: Workday tenant + requisition number, Oracle host + job number
    (one job is listed on several sites of a host: .../sites/CX_1/job/92440 and .../sites/CX_6001/job/92440)."""
    u = (url or "").split("?")[0].rstrip("/")
    m = _WD_JOB.match(u)
    if m:
        return ("workday", m.group(1).lower(), m.group(2).lower())
    m = _ORA_JOB.match(u)
    return ("oracle", m.group(1).lower(), m.group(2)) if m else None


def closed_key(title, company, url, place=""):
    """How a closed posting is remembered: by the posting itself (Workday / Oracle requisition), else by title, company
    and place. Title and company alone held back every other open posting with that title at the company."""
    rk = posting_key(url)
    if rk:
        return "k:" + "|".join(rk)
    return "|".join((norm(title), normc(company), norm(re.sub(r"\s*\(\+\d+ more\)$", "", place or ""))))


_TAIL = re.compile(r"(group|technologies|technology|tech|inc|llc|corp|corporation|careers|career|jobs|usa|us|global|holdings|company|co|ltd|external|\d+)$")


def board_names(board):
    """Names a company's address may be known by: "icwgroup|wd5|ICW" -> icwgroup, icw; "CognizantTechnologies2" ->
    cognizanttechnologies2, cognizant. Used to match a company seen on a job platform with its own career site."""
    k = norm(re.split(r"[|.]", board.replace("careers-", ""))[0])
    out, cur = set(), k
    for _ in range(4):
        if len(cur) >= 4 or (len(cur) == 3 and cur != k):
            out.add(cur)
        nxt = _TAIL.sub("", cur)
        if nxt == cur or len(nxt) < 3:
            break
        cur = nxt
    return out


class Radar:
    def __init__(self):
        self.cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
        self.titles = filters.Titles(self.cfg)
        self.state = load(STATE, {})
        self.state.setdefault("dead", {})
        self.state.setdefault("seen", {})
        self.state["run"] = self.state.get("run", 0) + 1
        # only the rules themselves: a change of rotation, tabs or times does not bring old postings back
        rule_cfg = json.dumps({k: self.cfg.get(k) for k in RULE_KEYS}, sort_keys=True, default=str).encode()
        rules = hashlib.md5(rule_cfg + (ROOT / "jr/filters.py").read_bytes()).hexdigest()
        if self.state.get("rules") != rules:          # rules changed: postings rejected under the old rules get a fresh look
            # ... except those the model judged "not remote US" and those that only grew too old: no rule decided them
            keep = {k: v for k, v in self.state.get("keep", {}).items() if v >= (NOW - timedelta(days=120)).isoformat()[:10]}
            self.state["keep"] = keep
            self.state["seen"], self.state["rules"] = dict(keep), rules
            self.rules_changed = True
        self.jobs = {j["id"]: j for j in load(JOBS, {}).get("jobs", []) if j.get("v") == 2}
        self.desc = load(DESC, {})
        self.report, self.cands, self.present = [], [], {}
        self.max_boards = int(arg("--max-boards", 0) or 0)
        self.now_et = NOW.astimezone(ET)

    # ---------- stage 1: read boards ----------
    def _read(self, ats, board, terms=None):
        try:
            if ats == "workday":
                cs, ids = sources.workday(board, terms or self.cfg["workday_terms"], self.titles.ok)
            elif ats in sources.SEARCH:
                cs, ids = sources.SEARCH[ats](board, terms or self.cfg["search_terms"], self.titles.ok)
            else:
                cs, ids = sources.SIMPLE[ats](board)
            keep = []
            for c in cs:
                if self.titles.ok(c["title"]):
                    keep.append(c)
                elif (c["desc"] and c["id"] not in self.jobs and c["id"] not in self.state["seen"]
                      and self.titles.maybe(c["title"]) and filters.testing_text(c["desc"])):
                    c["by_req"] = True                 # title says something else, the description is about testing
                    keep.append(c)
            return ats, board, "ok", keep, ids, len(cs)
        except NotFound:
            return ats, board, "404", [], None, 0
        except BotCheck:
            return ats, board, "bot check", [], None, 0
        except Exception as ex:
            return ats, board, f"{type(ex).__name__}: {str(ex)[:40]}", [], None, 0

    def scan(self, ats, boards, workers, total=None, terms=None, label=None):
        day = NOW.toordinal()
        boards = [b for b in boards if self.state["dead"].get(f"{ats}/{b}", 0) < 3 or bucket(f"{ats}/{b}", 7) == day % 7]
        if self.max_boards:
            boards = boards[: self.max_boards]
        st, hits = Counter(), set()
        random.shuffle(boards)                         # if time runs out, a different part is left for next time
        deadline = time.time() + self.cfg.get("system_seconds", 420)
        ex = ThreadPoolExecutor(workers)
        futs = [ex.submit(self._read, ats, b, terms) for b in boards]
        try:
            for f in as_completed(futs, timeout=max(1, deadline - time.time())):
                a, b, status, cs, ids, n = f.result()
                if "429" in status:
                    st["throttled"] += 1
                    # the pacer already slows this system down after each 429; stop only when it keeps refusing
                    # more often than it answers, so one busy minute no longer leaves ~1,000 companies unread
                    if st["throttled"] >= 25 and st["throttled"] > st["ok"]:
                        break
                key = f"{a}/{b}"
                if status == "ok":
                    st["ok"] += 1; st["jobs"] += n; st["match"] += len(cs)
                    if any(self.titles.qa(c["title"]) for c in cs):
                        hits.add(b)
                    self.state["dead"].pop(key, None)
                    # undated system: on a company's first read, age is unknown. A board that was read before with no
                    # matching title is known too: its first QA posting is new, not "already open"
                    read_before = self.state.setdefault("read_boards", {})
                    if cs and cs[0].get("nodate"):
                        known = self.state.setdefault("nodate_boards", [])
                        if key not in known:
                            known.append(key)
                            if key not in read_before:
                                for c in cs:
                                    c["newboard"] = True
                    read_before.setdefault(key, STAMP[:10])
                    self.cands.extend(cs)
                    if ids is not None:
                        self.present[key] = ids
                elif status == "404":
                    st["gone"] += 1
                    self.miss(key)
                else:
                    st["err"] += 1; st["e:" + status.replace("RuntimeError: ", "")[:22]] += 1
                    # a board that keeps answering 4xx is treated like a missing one; a refusal (401/403) is a block, not a missing board
                    if "HTTP 4" in status and not any(x in status for x in ("429", "401", "403")):
                        self.miss(key)
        except TimeoutError:
            st["timeout"] = 1
        left = sum(1 for f in futs if not f.done())
        ex.shutdown(wait=False, cancel_futures=True)
        if st["ok"]:
            self.read_ok(ats)
        errs = ", ".join(f"{k[2:]}×{v}" for k, v in st.items() if k.startswith("e:"))
        added = self.promote({ats: hits}) if hits else {}      # companies seen hiring for these roles are read more often
        self.report.append({"source": label or ats, "companies": total or len(boards), "scanned": len(boards) - left, "not_reached": left, "watch_added": added.get(ats, 0), "ok": st["ok"], "gone": st["gone"],
                            "errors": st["err"], "throttled": st["throttled"], "error_types": errs, "postings": st["jobs"], "title_match": st["match"]})

    def fast(self):
        """All career systems at once (each system keeps its own polite limit). Workday's two passes stay in one task."""
        run = self.state["run"]
        hourly = run % self.cfg.get("hourly_every_runs", 4) == 0 or "--all" in ARGS
        tasks = []
        for ats, n in self.cfg["rotation"].items():
            def t(ats=ats, n=n):
                watch = set(read_list(ROOT / f"data/watch/{ats}.txt"))
                allb = read_list(ROOT / f"data/boards/{ats}.txt")
                self.scan(ats, sorted(watch | {b for b in allb if bucket(b, n) == run % n}), 16, total=len(set(allb) | watch))
            tasks.append(t)
        caps = self.cfg.get("per_run_cap", {})
        for ats, n in self.cfg.get("rotation_wide", {}).items():
            def t(ats=ats, n=n):
                watch = set(read_list(ROOT / f"data/watch/{ats}.txt")) if hourly else set()
                allb = read_list(ROOT / f"data/boards/{ats}.txt")
                n = max(n, math.ceil(len(allb) / caps.get(ats, caps.get("default", 700))))   # big lists rotate over more runs
                self.scan(ats, sorted(watch | {b for b in allb if bucket(b, n) == run % n}), self.cfg.get("workers", {}).get(ats, 10), total=len(allb))
            tasks.append(t)

        def workday_all():
            wn = self.cfg.get("workday_watch_runs", 4)
            wlist = read_list(ROOT / "data/watch/workday.txt")
            self.scan("workday", [b for b in wlist if bucket(b, wn) == run % wn], self.cfg.get("workers", {}).get("workday", 6),
                      total=len(wlist), label="workday (companies hiring QA)")
            if hourly:
                self.workday_verify()
            n = self.cfg.get("workday_universe_runs", 48)
            wwatch = {b.lower() for b in wlist}
            allw = read_list(ROOT / "data/boards/workday.txt")
            self.scan("workday", [b for b in allw if bucket(b, n) == run % n and b.lower() not in wwatch], 5, total=len(allw),
                      terms=self.cfg.get("workday_universe_terms"), label="workday (all companies, rotating)")
        tasks.append(workday_all)

        def amazon():
            try:
                cs, _ = sources.amazon(self.cfg["amazon_terms"])
                keep = [c for c in cs if self.titles.ok(c["title"])]
                self.cands.extend(keep)
                self.read_ok("amazon")
                self.report.append({"source": "amazon", "companies": 1, "scanned": 1, "ok": 1, "postings": len(cs), "title_match": len(keep)})
            except Exception as ex:
                self.report.append({"source": "amazon", "companies": 1, "scanned": 1, "ok": 0, "errors": 1, "error_types": type(ex).__name__})
        if hourly:
            tasks.append(amazon)
        with ThreadPoolExecutor(self.cfg.get("parallel_systems", 8)) as ex:
            for f in [ex.submit(t) for t in tasks]:
                try:
                    f.result()
                except Exception as e:
                    self.report.append({"source": "scan task", "ok": 0, "errors": 1, "error_types": f"{type(e).__name__}: {str(e)[:60]}"})
        self.report.sort(key=lambda r: r.get("source", ""))

    def read_ok(self, ats):
        """This career system answered in this run: the time, and the day (search-read postings age by such days)."""
        self.state.setdefault("ats_ok", {})[ats] = STAMP
        days = self.state.setdefault("read_days", {}).setdefault(ats, [])
        if STAMP[:10] not in days:
            days.append(STAMP[:10])
            del days[:-40]

    def down(self):
        """Systems whose own reader has not answered for half a day."""
        since = self.state.setdefault("ats_ok_since", STAMP)
        ok = self.state.get("ats_ok", {})
        return {a for a in set(wide.WATCHED) | {"icims"} if age_hours(since) > 12 and age_hours(ok.get(a, since)) > 12}

    def miss(self, key):
        """One more day on which this board was not there. Three misses within one hour (a passing outage) used to
        drop a company for a week; now it takes three different days."""
        days = self.state.setdefault("dead_day", {})
        if days.get(key) != STAMP[:10]:
            days[key] = STAMP[:10]
            self.state["dead"][key] = self.state["dead"].get(key, 0) + 1

    def workday(self):                      # manual full pass: python radar.py --only workday
        self.scan("workday", read_list(ROOT / "data/watch/workday.txt"), 5)
        self.workday_verify()

    def workday_verify(self):
        gone = 0
        for j in [j for j in self.jobs.values() if j["ats"] == "workday" and j["via"] == "direct"]:   # dataset copies close with the dataset
            tenant, wd, site = j["board"].split("/", 1)[1].split("|")
            # the site's name is written in another case in the link than in the board list
            path = re.split(re.escape(f".myworkdayjobs.com/{site}"), j["url"], maxsplit=1, flags=re.I)[-1]
            if path.startswith("http"):
                continue                               # not this site's link: nothing to ask
            if sources.workday_open(f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}", path) is False:
                # remembered as closed, or the dataset's copy of it comes back as a new posting
                self.state.setdefault("closed", {})[closed_key(j["title"], j["company"], j["url"], j.get("location"))] = STAMP[:10]
                self.drop(j["id"]); gone += 1
        self.report.append({"source": "workday (still open check)", "closed": gone, "ok": 1})

    def promote(self, promote):
        added = {}
        for ats, boards in promote.items():
            p = ROOT / f"data/watch/{ats}.txt"
            cur = set(read_list(p))
            low = {b.lower() for b in cur}
            new = {b for b in boards if b.lower() not in low and re.fullmatch(r"[A-Za-z0-9_.|\-]+", b)}
            if new and "--dry-run" not in ARGS:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("\n".join(sorted(cur | new)) + "\n")
                added[ats] = len(new)
        return added

    def sync_lists(self, man):
        """python radar.py --sync-lists : pull every open company list again (run by the loop once a day, in the background)."""
        found = defaultdict(set)
        steps = [("open lists", lists.from_open_lists), ("other lists", lists.from_other_lists), ("startups", lists.from_startups)]
        if man:
            steps.append(("dataset companies", lambda: lists.from_dataset(man)))
        done = []
        for name, fn in steps:
            try:
                for ats, ids in fn().items():
                    found[ats] |= ids
                done.append(name)
            except Exception as ex:
                done.append(f"{name} failed ({type(ex).__name__})")
        added = lists.add(found)
        sizes = {f.stem: len(read_list(f)) for f in sorted((ROOT / "data/boards").glob("*.txt"))}
        rep = {"source": "company lists sync", "ok": 1, "when": STAMP, "steps": ", ".join(done), "added": added,
               "companies_total": sum(sizes.values()), "per_system": sizes}
        (ROOT / "data/lists_report.json").write_text(json.dumps(rep, indent=1))
        print(json.dumps(rep))

    def wide(self):
        last = load(ROOT / "data/lists_report.json", None)
        if last:
            self.report.append(last)
        wide.DOWN = self.down()
        wide.DEAD = {k for k, v in self.state.get("dead", {}).items() if v >= 3}
        try:
            man = wide.stapply_generated()
            if man.get("generated_at") != self.state.get("stapply_gen") or "--force" in ARGS:
                cs, promote, ids, counts = wide.stapply(man, self.cfg, self.titles)
                for c in cs:
                    c["boot"] = not self.state.get("stapply_gen")     # first snapshot: undated postings have unknown age
                self.cands += cs
                self.present["via:stapply"] = ids
                self.report.append({"source": "open dataset A (60+ career systems)", "companies": man.get("stats", {}).get("total_companies"),
                                    "postings": man.get("stats", {}).get("total_jobs"), "title_match": sum(counts.values()),
                                    "by_system": dict(sorted(counts.items(), key=lambda kv: -kv[1])),
                                    "watch_added": self.promote(promote), "snapshot": man.get("generated_at"), "ok": 1})
                self.state["stapply_gen"] = man.get("generated_at")
                if wide.ORACLE_NAMES:
                    self.state.setdefault("oracle_names", {}).update(wide.ORACLE_NAMES)
        except Exception as ex:
            self.report.append({"source": "open dataset A (60+ career systems)", "ok": 0, "errors": 1, "error_types": f"{type(ex).__name__}: {str(ex)[:80]}"})
        try:
            upd = wide.feashliaa_updated()
            if upd != self.state.get("feash_upd") or "--force" in ARGS:
                cs, promote, ids = wide.feashliaa(self.titles)
                for c in cs:
                    c["boot"] = not self.state.get("feash_upd")
                self.cands += cs
                self.present["via:feashliaa"] = ids
                self.report.append({"source": "open dataset B (28k companies)", "title_match": len(cs), "watch_added": self.promote(promote),
                                    "snapshot": upd, "ok": 1})
                self.state["feash_upd"] = upd
        except Exception as ex:
            self.report.append({"source": "open dataset B (28k companies)", "ok": 0, "errors": 1, "error_types": f"{type(ex).__name__}: {str(ex)[:80]}"})

    # ---------- stage 2: decide ----------
    def judge(self, c, platform=False):
        """Returns a job record, or a rejection reason string."""
        if norm(c["company"]) in {norm(s) for s in self.titles.skip} or c["board"].split("/", 1)[-1].lower() in self.titles.skip:
            return "recruiter"
        if self.consulting.why(c["company"]):
            return "consulting"
        if c["posted"] and not c["date_est"] and age_hours(c["posted"]) > self.cfg["max_age_days"] * 24:
            return "old"
        move = bool(self.cfg.get("other_states")) and not platform
        kind, why = filters.classify(c["locs"], c["remote"], c["title"], " ".join(to_lines(c["desc"])) if c["desc"] else "", move)
        # a blank place ("Multiple Locations", none at all) is judged after the posting's own page was read
        blank = filters.place_unknown(c["locs"]) and bool(c.get("detail")) and not c["desc"]
        if kind == "drop" and not c.get("multi") and not blank:
            return "location"
        if kind == "move" and c.get("_later"):
            return "later"                             # other-state office jobs: a limited number per run
        if c.get("detail") and not c["desc"]:
            try:
                c["detail"](c)
            except Exception:
                return "detail error"                 # e.g. 429: not remembered, so the posting is read again next time
            c["_detailed"] = True
            if c.get("closed"):
                return "closed"
        elif c.get("refine") and kind != "drop":           # dataset text is flattened: try the real posting page
            before = c["desc"]
            try:
                c["refine"](c)
            except Exception:
                pass
            if len(c["desc"] or "") < 300 <= len(before or ""):
                c["desc"] = before
        lines = to_lines(c["desc"])
        text = " ".join(lines)
        kind, why = filters.classify(c["locs"], c["remote"], c["title"], text, move)
        if kind == "drop":
            return "location"
        if kind == "move":
            why = "Relocation: office in " + show_loc(c["locs"])[:60]
        ece = not platform and not self.titles.qa(c["title"])
        if ece:
            if kind == "move" or (kind == "check" and not why.startswith("Remote")):
                return "location"                      # related roles: only remote US / Raleigh, no office-city guesses
            if not filters.software_role(False, text):
                return "not software"
            if not filters.ece_fit(lines, strict=bool(c.get("by_req"))):
                return "not a fit"                     # requirements must be testing work, nothing else
        elif not filters.software_role(self.titles.is_strong(c["title"]) and not self.titles.ai_only(c["title"]), text) \
                or not filters.testing_role(c["title"], text):
            return "not software"
        if c["posted"] and not c["date_est"] and age_hours(c["posted"]) > self.cfg["max_age_days"] * 24:
            return "old"
        deg = filters.degree(lines)
        if deg == "required":
            return "degree"
        if filters.clearance(c["title"], lines):
            return "clearance"
        if self.consulting.why(c["company"], text):
            return "consulting"
        unread = not lines and not platform
        if unread and kind == "move":
            why = why + " (description could not be read)"
        elif unread:
            kind, why = "check", (why + "; " if why and kind == "check" else "") + "Description could not be read"
        posted = c["posted"] or STAMP
        return {"v": 2, "id": c["id"], "ats": c["ats"], "src": sources.LABEL.get(c["ats"]) or platforms.NAMES.get(c["ats"]) or c["ats"].title(),
                "via": "platform" if platform else c.get("via", "direct"), "board": c["board"], "title": c["title"], "company": c["company"],
                "location": show_loc(sorted(c["locs"], key=lambda l: filters.classify([l], c["remote"], c["title"])[0] != "ok")), "url": c["url"], "posted": posted, "date_est": bool(c["date_est"] or not c["posted"]),
                "first_seen": STAMP, "salary": filters.tidy_salary(c["salary"]) or filters.salary_from(text), "reqs": filters.requirements(lines),
                "kind": "platform" if platform else "ece" if ece else kind, "why": "" if platform else why, "ai": self.titles.is_ai(c["title"]),
                "degree": deg, "stale": bool((c.get("boot") or c.get("newboard")) and (c["date_est"] or not c["posted"])),
                # notify: 31-45 day postings are page only, no alert
                "notify": "hold" if ece else "skip" if kind == "move" or unread or (posted and age_hours(posted) > 30 * 24) else "pending",
                "fit": 2 if ece else None, "by_req": bool(c.get("by_req")), "direct_link": bool(c.get("direct_link")), "link_ats": c.get("link_ats"),
                "loc": kind, "locs": [list(l) for l in sorted(c["locs"], key=lambda l: {"ok": 0, "check": 1}.get(filters.classify([l], c["remote"], c["title"])[0], 0 if filters.is_raleigh(l[0] or "") else 2))[:40]],
                "locs_cut": len(c["locs"]) > 40, "remote": c["remote"] if isinstance(c["remote"], bool) else None,
                "_text": "\n".join(lines)[:TEXT_MAX]}

    def decide(self, cands, platform=False):
        keys = {ckey(j): j["id"] for j in self.jobs.values()}
        rank = {"ok": 0, "ece": 0, "check": 1, "move": 2}
        closed_before = self.state.setdefault("closed", {})
        urls = {j["url"].split("?")[0].rstrip("/").lower() for j in self.jobs.values()}
        reqs = {posting_key(j["url"]): j["id"] for j in self.jobs.values() if posting_key(j["url"])}
        names = self.state.get("oracle_names", {})
        for c in list(cands) + list(self.jobs.values()):      # Oracle: the pod code is not a company name
            if c["ats"] == "oracle" and c.get("via", "direct") == "direct" and c["board"].startswith("oracle/"):
                b = c["board"].split("/", 1)[1]
                c["company"] = names.get(b) or names.get(b.split("|")[0]) or c["company"]
        todo, seen_ids = [], set()
        for c in cands:
            if c["id"] in self.jobs:
                self.jobs[c["id"]]["last_seen"] = STAMP
                continue
            if c["id"] in self.state["seen"] or c["id"] in seen_ids or not c["url"]:
                continue
            seen_ids.add(c["id"])
            todo.append(c)
        if self.cfg.get("other_states") and not platform:      # other-state office jobs: newest first, a limited number per run
            far = [c for c in todo if filters.classify(c["locs"], c["remote"], c["title"], "", True)[0] == "move"]
            far.sort(key=lambda c: c["posted"] or "", reverse=True)
            for c in far[int(self.cfg.get("other_states_per_run", 150)):]:
                c["_later"] = True
            for c in far[:int(self.cfg.get("other_states_per_run", 150))]:
                c["_far"] = True                       # judged now: whatever comes out is remembered, or the same ones fill the quota every run
        stats = Counter()
        with ThreadPoolExecutor(16) as ex:
            def one(c):
                try:
                    return self.judge(c, platform)
                except Exception as e:                 # one odd posting must not end the whole scan
                    return f"error {type(e).__name__}"
            for c, res in zip(todo, ex.map(one, todo)):
                if isinstance(res, str):
                    stats[res] += 1
                    if res == "closed":
                        closed_before[closed_key(c["title"], c["company"], c["url"], show_loc(c["locs"]))] = STAMP[:10]
                    if res.startswith("error "):
                        continue
                    if res not in ("detail error", "later") and (c.get("_detailed") or res in ("degree", "clearance") or c.get("by_req") or c.get("_far")):
                        self.state["seen"][c["id"]] = STAMP[:10]
                    continue
                k, u = ckey(res), res["url"].split("?")[0].rstrip("/").lower()
                # closed on the company's own site: a dataset copy that still carries it is not a new posting
                # (one posted after that closing is a new opening of the role)
                # (records from before 2026-12-26 hold title and company only: they still count where the posting has no number of its own)
                shut = closed_before.get(closed_key(res["title"], res["company"], res["url"], res.get("location"))) or \
                    (None if posting_key(res["url"]) else closed_before.get("|".join((norm(res["title"]), normc(res["company"])))))
                if res["via"] in ("stapply", "feashliaa") and shut and not ((res.get("posted") or "")[:10] >= str(shut)[:10] and not res.get("date_est")):
                    stats["closed before"] += 1
                    self.state["seen"][res["id"]] = STAMP[:10]
                    continue
                rk = posting_key(res["url"])
                old = self.jobs.get(keys.get(k, "")) or self.jobs.get(reqs.get(rk, ""))
                same = bool(old) and ((rk and reqs.get(rk) == old["id"]) or old["url"].split("?")[0].rstrip("/").lower() == u or old["kind"] == res["kind"])
                if platform and (k in keys or u in urls or (rk and rk in reqs)):
                    stats["duplicate"] += 1            # a platform copy never replaces or hides a company posting
                    continue
                if old and old["kind"] == "platform":
                    urls.discard(old["url"].split("?")[0].rstrip("/").lower())
                    for rk0 in [x for x, v in reqs.items() if v == old["id"]]:
                        reqs.pop(rk0, None)
                    self.drop(old["id"])               # the company's own posting takes the place of the platform copy
                    keys.pop(k, None)
                    old = None
                    stats["replaces platform copy"] += 1
                if old and old["via"] in ("stapply", "feashliaa") and res["via"] == "direct" and same:
                    # the same posting, now read from the company's system itself: keep its history, switch the source
                    res.update(notify=old["notify"], first_seen=old["first_seen"], stale=old.get("stale", False))
                    self.drop(old["id"])
                    stats["now direct"] += 1
                    stats["accepted"] -= 1          # not a new posting, only a better source for a known one
                elif k in keys and u not in urls and not (rk and rk in reqs) and old and rank.get(res["kind"], 1) < rank.get(old["kind"], 1):
                    # the same role at a better place (remote, after an office posting of it was listed): the better one stays
                    res.update(first_seen=old["first_seen"])
                    self.drop(old["id"])
                    stats["better place"] += 1
                    stats["accepted"] -= 1
                elif k in keys or u in urls or (rk and rk in reqs):
                    stats["duplicate"] += 1
                    continue
                keys[k] = res["id"]; urls.add(u)
                if rk:
                    reqs[rk] = res["id"]
                self.desc[res["id"]] = res.pop("_text")
                self.jobs[res["id"]] = res
                stats["accepted"] += 1
        return stats

    @functools.cached_property
    def consulting(self):
        return filters.Consulting(self.cfg)

    def drop(self, jid):
        self.jobs.pop(jid, None)
        self.desc.pop(jid, None)

    def prune(self):
        closed = 0
        if getattr(self, "rules_changed", False):      # listed postings get the new degree / clearance rules too
            for j in list(self.jobs.values()):
                lines = (self.desc.get(j["id"]) or "").split("\n")
                if j["kind"] == "platform":
                    continue
                text = " ".join(lines)
                # a stored text that was cut at its limit may end in the middle of the degree sentence: not re-judged
                whole = len(self.desc.get(j["id"]) or "") < TEXT_MAX
                # (for the clearance rule the cut last line is left out: "... active Secret clearance is not r")
                gone = filters.clearance(j["title"], lines if whole else lines[:-1]) or (self.desc.get(j["id"]) and whole and filters.degree(lines) == "required")
                # the software / fit checks need the whole text too: the requirements often come after 7,000 characters
                if not gone and j["kind"] != "platform" and self.consulting.why(j["company"], text):
                    gone = True                        # a consulting / staffing firm (name, list or "for our client" text)
                if not gone and j["kind"] == "ece" and text.strip():
                    gone = (whole and (not filters.software_role(False, text) or not filters.ece_fit(lines, strict=False))) \
                        or not (self.titles.ok(j["title"]) or j.get("by_req"))
                # the location rule too. Postings from before places were stored are judged on the place shown; a list
                # of places that was cut (old records kept 12) can only show a plain foreign place, never a downgrade
                locs = [tuple(l) for l in j.get("locs") or []]
                cut = bool(j.get("locs_cut")) or len(locs) == 12 or (not locs and "more)" in (j.get("location") or ""))
                if not locs and (j.get("location") or "").strip():
                    locs = [(re.sub(r"\s*\(\+\d+ more\)$", "", j["location"]), "")]
                if not locs and not j.get("locs") and whole and filters.abroad_desc(text[:8000]):
                    locs = [("", "")]                  # no place stored at all: the posting's own words may still name one abroad
                if not gone and locs:
                    k = filters.classify(locs, j.get("remote"), j["title"], text, bool(self.cfg.get("other_states")))[0]
                    up = False
                    if j.get("locs") and not whole:
                        # the sentence that names the US may stand after the cut: only a plainly foreign place counts
                        gone = not cut and k == "drop" and all(filters.classify([l], j.get("remote"), j["title"], "", True)[0] == "drop" for l in locs)
                    elif j.get("locs"):
                        gone = not cut and (k == "drop" or (j["kind"] == "ece" and k == "move"))
                        up = not gone and not cut and j["kind"] == "move" and k == "ok"
                        # an "ok" posting that today's rules read as an office job in another state stays, as that
                        if not gone and not cut and j["kind"] == "ok" and k == "move":
                            if self.cfg.get("other_states"):
                                j["kind"], j["loc"], j["why"] = "move", "move", "Relocation: office in " + show_loc(locs)[:60]
                                if j.get("notify") == "pending":
                                    j["notify"] = "skip"
                            else:
                                gone = True
                    else:                              # no stored places or remote mark: only a place that names another country
                        gone = not cut and k == "drop" and (bool(filters.FOREIGN.search(locs[0][0])) or (whole and filters.abroad_desc(text[:8000])))
                        up = not gone and not cut and j["kind"] == "move" and k == "ok"
                    # a place the old rules misread as an office ("Work\xa0at Home, ..., United States"): the place alone says remote US
                    if up and filters.classify(locs, j.get("remote"), j["title"], "", True)[0] == "ok":
                        j["kind"], j["loc"], j["why"] = "ok", "ok", ""
                        if j.get("notify") == "skip" and age_hours(j["posted"]) <= 30 * 24:
                            j["notify"] = "pending"
                if not gone and not j.get("locs") and j["kind"] == "ok" and not filters.is_raleigh(j.get("location") or ""):
                    place = f'{j.get("location") or ""} {j["title"]}'
                    if filters.OFFICE.search(place) and not filters.REMOTE.search(j.get("location") or "") and not filters.REMOTE_TITLE.search(j["title"]):
                        self.drop(j["id"])             # not remembered: read again from its board with every detail
                        continue
                if not gone and j["kind"] != "ece" and text.strip() and whole:
                    gone = not filters.software_role(self.titles.is_strong(j["title"]) and not self.titles.ai_only(j["title"]), text) \
                        or not filters.testing_role(j["title"], text)
                if gone:
                    self.state["seen"][j["id"]] = STAMP[:10]
                    self.drop(j["id"])
        # one posting listed twice (a dataset copy beside the company's own, the same requisition on two career sites)
        first = {}
        for j in sorted(self.jobs.values(), key=lambda x: (x["via"] != "direct", x.get("first_seen") or "")):
            k = ckey(j) + ((j.get("location") or "").strip().lower(),)
            if j["kind"] == "platform":
                continue
            rk = posting_key(j["url"])                 # one requisition on two career sites, under two titles
            if k in first or (rk and ("req", rk) in first):
                self.state["seen"][j["id"]] = STAMP[:10]
                self.drop(j["id"])
            else:
                first[k] = j["id"]
                if rk:
                    first[("req", rk)] = j["id"]
        allowed = {platforms.NAMES.get(s, s) for s in self.cfg["platform_order"]}
        empties = {}
        for j in list(self.jobs.values()):
            if (j["kind"] == "platform" and j["src"] not in allowed) or (j["kind"] == "ece" and j.get("fit") != 2):
                self.drop(j["id"])                     # also: related-role postings accepted under the old, looser rule
                continue
            ids = self.present.get(j["board"]) if j["via"] == "direct" else self.present.get("via:" + j["via"])
            lim = 3 * 24 if j["kind"] == "platform" else self.cfg["max_age_days"] * 24
            if ids is not None and not ids and j["via"] != "direct":
                ids = None                             # an empty dataset snapshot is a broken download, not 200 closed postings
            if ids is not None and not ids and j["via"] == "direct":
                # a board that suddenly lists nothing at all: believed only the second time in a row (one empty
                # answer used to close every posting of that company)
                empties[j["board"]] = self.state.get("empty", {}).get(j["board"], 0) + 1
                if empties[j["board"]] < 2:
                    ids = None
            if ids is not None and j["id"] not in ids and j.get("first_seen") != STAMP:
                if j["via"] == "direct":
                    self.state.setdefault("closed", {})[closed_key(j["title"], j["company"], j["url"], j.get("location"))] = STAMP[:10]
                self.drop(j["id"]); closed += 1
            elif ids is None and j["via"] == "direct" and j["kind"] != "platform" and j["ats"] in SEARCH_READ \
                    and age_hours(j.get("last_seen") or j.get("first_seen") or STAMP) > 7 * 24 \
                    and sum(1 for d in self.state.get("read_days", {}).get(j["ats"], []) if d > (j.get("last_seen") or j.get("first_seen") or STAMP)[:10]) >= 5:
                # systems read by search give no list of what is open: a posting not met on five days on which the
                # system did answer is taken as closed (a week of outage used to close every posting of the system)
                # ... unless its own page still shows it: newer hits only pushed it out of the search's first page
                if sources.page_open(j["url"], j["title"]) is True:
                    j["last_seen"] = STAMP
                    continue
                self.state.setdefault("closed", {})[closed_key(j["title"], j["company"], j["url"], j.get("location"))] = STAMP[:10]
                self.drop(j["id"]); closed += 1
            elif j["via"] == "direct" and self.state["dead"].get(j["board"], 0) >= 3:
                self.drop(j["id"]); closed += 1        # the company's board is gone: its postings cannot be checked any more
            elif age_hours(j["posted"]) > lim or not (self.titles.ok(j["title"]) or j.get("by_req")):
                self.state["seen"][j["id"]] = STAMP[:10]   # too old: not taken again as new while it stays on the board
                self.state.setdefault("keep", {})[j["id"]] = STAMP[:10]
                self.drop(j["id"])
        # boards not read in this run keep their count (it used to start again, so "empty twice in a row" never came)
        self.state["empty"] = {**{k: v for k, v in self.state.get("empty", {}).items() if k not in self.present}, **empties}
        cut = iso(NOW - timedelta(days=45))[:10]
        self.state["closed"] = {k: v for k, v in self.state.get("closed", {}).items() if v >= cut}
        still = set().union(*[v for v in self.present.values() if v]) if self.present else set()
        # a rejected posting that is still on its board keeps its mark (it used to be judged again every 45 days)
        self.state["seen"] = {k: (STAMP[:10] if k in still else v) for k, v in self.state["seen"].items() if v >= cut or k in still}
        return closed

    # ---------- platforms ----------
    def discover(self, cs):
        """Platform postings reveal which companies are hiring right now: read those companies' own sites more often."""
        if not hasattr(self, "_names"):
            self._names = defaultdict(set)
            for f in (ROOT / "data/boards").glob("*.txt"):
                for b in read_list(f):
                    for k in board_names(b):
                        self._names[k].add((f.stem, b))
        found = defaultdict(set)
        for c in cs:
            for ats in wide.WATCHED + ("oracle", "icims"):
                b = wide.board_of(ats, c.get("url") or "")
                if b:
                    found[ats].add(b)
            k = norm(re.sub(r"(?i)\b(inc|llc|corp(oration)?|co|ltd|group|technologies|solutions|services|north america|usa)\b\.?", "", c["company"]))
            for ats, b in self._names.get(k, ()):
                found[ats].add(b)
        for ats, bs in found.items():                 # a board seen for the first time also joins the full list
            f = ROOT / f"data/boards/{ats}.txt"
            if f.exists():
                cur = set(read_list(f))
                new = {b for b in bs if b not in cur and re.fullmatch(r"[A-Za-z0-9_.|\-]+", b)}
                if new:
                    f.write_text("\n".join(sorted(cur | new)) + "\n")
        return self.promote(found)

    def topup(self):
        today = self.now_et.date()
        boot = self.state.get("boot_done", "")
        have = sum(1 for j in self.jobs.values() if j["kind"] in ("ok", "check") and j["first_seen"] > boot
                   and datetime.fromisoformat(j["first_seen"]).astimezone(ET).date() == today)
        sent = sum(1 for j in self.jobs.values() if j["kind"] == "platform" and j["notify"] in ("sent", "pending")
                   and datetime.fromisoformat(j["first_seen"]).astimezone(ET).date() == today)
        need = max(0, self.cfg["daily_target"] - have - sent)
        for site in self.cfg.get("discovery_sites", []):      # read, never listed or sent
            try:
                cs = [c for c in platforms.SITES[site](self.cfg) if self.titles.qa(c["title"])]
                self.report.append({"source": f"discovery: {platforms.NAMES[site]}", "ok": 1, "title_match": len(cs), "watch_added": self.discover(cs)})
            except Exception as ex:
                self.report.append({"source": f"discovery: {platforms.NAMES[site]}", "ok": 0, "errors": 1, "error_types": f"{type(ex).__name__}: {str(ex)[:70]}"})
        got = []
        for site in self.cfg["platform_order"]:
            try:
                cs = [c for c in platforms.SITES[site](self.cfg) if self.titles.qa(c["title"])]
                self.discover(cs)
                before = set(self.jobs)
                self.decide(cs, platform=True)
                new = [self.jobs[i] for i in list(self.jobs) if i not in before]
                for j in [j for j in new if age_hours(j["posted"]) > 36]:
                    self.drop(j["id"])
                new = [j for j in new if j["id"] in self.jobs]
                got += new
                self.report.append({"source": f"platform: {platforms.NAMES[site]}", "ok": 1, "title_match": len(cs), "accepted": len(new)})
            except Exception as ex:
                self.report.append({"source": f"platform: {platforms.NAMES[site]}", "ok": 0, "errors": 1, "error_types": f"{type(ex).__name__}: {str(ex)[:70]}"})
        for i, j in enumerate(got):       # "hold": listed on the web page, not sent to Telegram
            j["notify"] = "hold"          # notify.process releases these when a Platforms tab exists
        self.state["topup_last"] = STAMP
        self.report.append({"source": "platform top-up", "company_postings_today": have, "platform_sent_today": sent + min(need, len(got)),
                            "target": self.cfg["daily_target"], "new_this_run": len(got), "ok": 1})

    # ---------- trace: why is a posting (not) here? ----------
    def trace(self, spec):
        loose = re.compile(r"(?i)\b(qa|qe|sdet|test|tester|testing|quality|eval\w*|automation|validation)\b")
        for item in [s.strip() for s in spec.split(",") if s.strip()]:
            if item.startswith("http"):
                ats = next((a for a in wide.WATCHED + ("oracle", "icims", "ukg", "jibe") if wide.board_of(a, item)), None)
                board = wide.board_of(ats, item) if ats else None
            else:
                ats, _, board = item.partition("/")
            print(f"\n=== TRACE {item} -> system={ats} company={board}")
            if not ats or not board:
                print("  cannot tell which career system this link belongs to"); continue
            lists = [f.stem for f in (ROOT / "data").glob("*/" + ats + ".txt") if board.lower() in {b.lower() for b in read_list(f)}]
            print("  in company lists:", lists or "NO (the bot does not know this company)")
            try:
                if ats == "workday" or ats in sources.SEARCH:
                    ok_all = lambda t: True
                    cs, _ = (sources.workday if ats == "workday" else sources.SEARCH[ats])(board, self.cfg.get("workday_terms" if ats == "workday" else "search_terms"), ok_all)
                else:
                    cs, _ = sources.SIMPLE[ats](board)
            except Exception as ex:
                print(f"  could not read this company: {type(ex).__name__}: {str(ex)[:80]}"); continue
            print(f"  postings read: {len(cs)}")
            for c in cs:
                if not loose.search(c["title"]):
                    continue
                if not self.titles.ok(c["title"]):
                    print(f"  TITLE FILTER  | {c['title'][:70]}"); continue
                self.state["seen"] = {}
                res = self.judge(dict(c))
                why = res if isinstance(res, str) else f"ACCEPTED as {res['kind']} {res['why']}".strip()
                listed = "  (already listed)" if c["id"] in self.jobs else ""
                print(f"  {why:22} | {c['title'][:60]} | {show_loc(c['locs'])[:50]} | posted {c['posted'][:10] or '?'}{listed}")

    # ---------- run ----------
    def ping(self):
        """python radar.py --ping : sends a test message to every configured chat and prints what Telegram says."""
        import os
        tok = os.getenv("TELEGRAM_TOKEN", "").strip()
        chats = [c.strip() for c in os.getenv("TELEGRAM_CHAT_ID", "").replace(";", ",").split(",") if c.strip()]
        print("chats configured:", len(chats))
        me = notify.api(tok, "getMe").get("result", {})
        for i, c in enumerate(chats, 1):
            info = notify.api(tok, "getChat", chat_id=c).get("result", {})
            mem = notify.api(tok, "getChatMember", chat_id=c, user_id=me.get("id", 0)).get("result", {})
            print(f"chat {i}: type={info.get('type')} title={'set' if info.get('title') else 'none'} topics={info.get('is_forum')} "
                  f"bot_status={mem.get('status')} can_manage_topics={mem.get('can_manage_topics')}")
            for label, thread in (("main", None), ("tab", (notify.topics_for(tok, c, self.state) or {}).get("platform"))):
                if label == "tab" and not thread:
                    continue
                ok = notify.send(f"🔔 Job Radar test message ({label}). If you can read this, notifications reach this chat.", tok, c, thread=thread)
                print(f"   send to {label}: {'OK' if ok else 'FAILED ' + notify.LAST_ERROR[0]}")

    # ---------- gap report: LinkedIn's last-24h remote postings vs. what we decide on the company's own site ----------
    def gap(self):
        cs = [c for c in platforms.SITES["linkedin"](self.cfg) if self.titles.qa(c["title"])]
        self.discover([])                                  # builds the company-name index
        stop = {"senior", "sr", "staff", "lead", "ii", "iii", "i", "remote", "the", "and", "of", "principal", "jr", "junior"}
        words = lambda t: set(re.findall(r"[a-z0-9]+", t.lower())) - stop
        seen, rows = set(), []
        for c in cs:
            k = (norm(c["title"]), norm(c["company"]))
            if k not in seen:
                seen.add(k); rows.append(c)

        def check(c):
            k = norm(re.sub(r"(?i)\b(inc|llc|corp(oration)?|co|ltd|group|technologies|solutions|services|north america|usa)\b\.?", "", c["company"]))
            boards = sorted(self._names.get(k, ()))[:3]
            if not boards:
                return "NOT IN LISTS", ""
            notes = []
            for ats, b in boards:
                try:
                    if ats == "workday":
                        ps, _ = sources.workday(b, self.cfg["workday_terms"], lambda t: True)
                    elif ats in sources.SEARCH:
                        ps, _ = sources.SEARCH[ats](b, self.cfg["search_terms"], lambda t: True)
                    else:
                        ps, _ = sources.SIMPLE[ats](b)
                except Exception as ex:
                    notes.append(f"{ats}: read failed {type(ex).__name__}"); continue
                w = words(c["title"])
                best = [p for p in ps if len(w & words(p["title"])) >= max(2, round(0.7 * len(w)))]
                if not best:
                    notes.append(f"{ats}/{b}: no such title among {len(ps)}"); continue
                for p in best[:2]:
                    if not self.titles.ok(p["title"]):
                        notes.append(f"{ats}: TITLE FILTER '{p['title'][:40]}'"); continue
                    if p["id"] in self.jobs:
                        notes.append(f"{ats}: LISTED"); continue
                    res = self.judge(dict(p))
                    notes.append(f"{ats}: " + (res if isinstance(res, str) else "WOULD ACCEPT " + res["kind"]) + f" [{show_loc(p['locs'])[:38]} | {p['posted'][:10] or '?'}]")
            verdict = "LISTED" if any("LISTED" in n or "WOULD ACCEPT" in n for n in notes) else "REJECTED/MISSING"
            return verdict, "; ".join(notes)

        self.state["seen"] = {}
        with ThreadPoolExecutor(8) as ex:
            out = list(ex.map(check, rows))
        tally = Counter(v for v, _ in out)
        print("GAP total", len(rows), dict(tally))
        for c, (v, n) in sorted(zip(rows, out), key=lambda x: x[1][0]):
            print(f"GAP {v:17} | {c['title'][:42]:42} | {c['company'][:22]:22} | {show_loc(c['locs'])[:24]:24} | {n[:230]}")

    def run(self):
        if "--gap" in ARGS:
            return self.gap()
        if "--sync-lists" in ARGS:
            man = None
            try:
                man = wide.stapply_generated()
            except Exception:
                pass
            return self.sync_lists(man)
        if "--ping" in ARGS:
            return self.ping()
        if arg("--trace"):
            return self.trace(arg("--trace"))
        only = set((arg("--only") or "").split(",")) - {""}
        dry = "--dry-run" in ARGS
        want = lambda t, due: (t in only) if only else due
        if want("wide", True):
            self.wide()
        if want("fast", True):
            self.fast()
        if want("workday", False):
            self.workday()
        st = self.decide(self.cands)
        closed = self.prune()
        if not dry:
            resolve.resolve(self.jobs, self.desc, self.state, self.cfg, self.report)
        last = self.state.get("topup_last")
        since = (NOW - datetime.fromisoformat(last)).total_seconds() / 60 if last else 1e9
        if want("topup", since >= self.cfg.get("platform_every_minutes", 60) - 2 and not notify.quiet(self.now_et, self.cfg)):
            self.topup()
        if not self.state.get("bootstrapped"):
            for j in self.jobs.values():       # first run: do not send the whole backlog
                if j["kind"] in ("platform", "ece") or j["date_est"] or age_hours(j["posted"]) > 24:
                    j["notify"] = "skip"
            self.state["bootstrapped"] = True
            self.state["boot_done"] = STAMP
        tg = notify.process(list(self.jobs.values()), self.state, self.cfg, dry=dry)
        acc = self.state.setdefault("since_status", {"scans": 0, "companies": 0, "new": 0})
        acc["scans"] += 1
        acc["companies"] += sum(r.get("scanned", 0) for r in self.report if isinstance(r.get("scanned"), int))
        acc["new"] += max(0, st.get("accepted", 0))
        if not dry and not only and slot_due(self.cfg.get("status_times", []), self.state.get("status_last"), self.now_et):
            today = self.now_et.date()
            mine = [j for j in self.jobs.values() if j["kind"] in ("ok", "check") and datetime.fromisoformat(j["first_seen"]).astimezone(ET).date() == today]
            failing = [r["source"] for r in self.report if r.get("ok") == 0 or (r.get("errors", 0) > 20 and "rotating" not in r["source"])]
            text = (f"📡 Job Radar status · {self.now_et:%a %b %-d, %-I:%M %p} ET\n\n"
                    f"Running normally. Since the last status: {acc['scans']} scans, {acc['companies']:,} company career pages read, "
                    f"{acc['new']} new postings.\n"
                    f"Today so far: {len(mine)} company postings ({sum(1 for j in mine if j['kind'] == 'ok')} confirmed, "
                    f"{sum(1 for j in mine if j['kind'] == 'check')} to check)."
                    + (f"\n⚠️ Sources with problems: {', '.join(failing[:6])}" if failing else ""))
            if notify.broadcast(text):
                self.state["status_last"] = STAMP
                self.state["since_status"] = {"scans": 0, "companies": 0, "new": 0}
        for j in self.jobs.values():
            j.pop("applied", None)                    # applied list is private (jr/vault.py): never published here
        jobs = sorted(self.jobs.values(), key=lambda j: j["posted"], reverse=True)
        by = Counter(j["kind"] for j in jobs)
        summary = {"run": self.state["run"], "new": st.get("accepted", 0), "closed": closed, "rejected": {k: v for k, v in st.items() if k != "accepted"},
                   "listed": dict(by), "telegram": tg}
        for r in self.report:
            print(json.dumps(r, ensure_ascii=False))
        print("SUMMARY", json.dumps(summary, ensure_ascii=False))
        if dry:
            for j in jobs[:60]:
                print(f" [{j['kind']}] {j['posted'][:16]} | {j['title'][:50]} | {j['company'][:22]} | {j['location'][:40]} | {j['src']} | {j['salary']} | deg={j['degree']} | reqs={len(j['reqs'])}")
            return
        JOBS.parent.mkdir(exist_ok=True)
        put(JOBS, json.dumps({"updated": STAMP, "summary": summary, "report": self.report, "jobs": jobs}, indent=1, ensure_ascii=False))
        put(DESC, json.dumps({k: v for k, v in sorted(self.desc.items()) if k in self.jobs}, ensure_ascii=False))
        STATE.parent.mkdir(exist_ok=True)
        put(STATE, json.dumps(self.state, indent=1, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    Radar().run()
