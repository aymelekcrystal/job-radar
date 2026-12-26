"""Wide nets: two open datasets built from company career pages.

- stapply "jobhive" (MIT): ~60 career systems, millions of postings, with descriptions and dates.
- Feashliaa job-board-aggregator (code MIT, data CC BY-NC 4.0): ~28k companies, daily.
They also tell us which companies hire for these roles, so the direct scanner can watch them closely.
"""
import gzip, json, re
from collections import defaultdict

import requests

from .common import http
from .sources import cand, page_detail, pretty

MANIFEST = "https://storage.stapply.ai/jobhive/v1/manifest.json"
FEASH = "https://raw.githubusercontent.com/Feashliaa/job-board-data/main/data/"
# sources inside the dataset that are job boards / public feeds, not a company's own career site
NOT_COMPANY = {"eures", "bundesagentur", "arbetsformedlingen", "welcometothejungle", "jobbankca", "jobsch", "wanted",
               "programathor", "getonbrd", "ycombinator", "wellfound", "weworkremotely", "builtin", "mercor", "manfred",
               "join_com", "infojobs_es", "jobs_cz", "seek", "thehub", "remoteok", "usajobs"}
WATCHED = ("greenhouse", "lever", "ashby", "workday", "smartrecruiters", "breezy", "rippling", "recruitee",
           "bamboohr", "workable", "pinpoint", "recruiterbox", "teamtailor", "gem", "oracle", "icims", "ukg",
           "paycom", "dayforce", "paylocity", "personio", "jobvite", "jazzhr")
_WD = re.compile(r"https://([^./]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([^/?#]+)")
_URL = {
    "greenhouse": re.compile(r"greenhouse\.io/(?:embed/job_board\?for=)?([A-Za-z0-9_.\-]+)"),
    "lever": re.compile(r"jobs\.(?:eu\.)?lever\.co/([A-Za-z0-9_.\-]+)"),
    "ashby": re.compile(r"jobs\.ashbyhq\.com/([^/?#]+)"),
    "smartrecruiters": re.compile(r"(?:jobs|careers)\.smartrecruiters\.com/([^/?#]+)"),
    "breezy": re.compile(r"https?://([A-Za-z0-9\-]+)\.breezy\.hr"),
    "rippling": re.compile(r"ats\.rippling\.com/([^/?#]+)/jobs"),
    "recruitee": re.compile(r"https?://([A-Za-z0-9\-]+)\.recruitee\.com"),
    "bamboohr": re.compile(r"https?://([A-Za-z0-9\-]+)\.bamboohr\.com"),
    "workable": re.compile(r"apply\.workable\.com/([^/?#]+)"),
    "pinpoint": re.compile(r"https?://([A-Za-z0-9\-]+)\.pinpointhq\.com"),
    "recruiterbox": re.compile(r"https?://([A-Za-z0-9\-]+)\.recruiterbox\.com"),
    "teamtailor": re.compile(r"https?://([A-Za-z0-9\-]+)\.teamtailor\.com"),
    "gem": re.compile(r"jobs\.gem\.com/([^/?#]+)"),
    "jibe": re.compile(r"https?://([a-z0-9.\-]+)/jobs/\d"),
    "paycom": re.compile(r"paycomonline\.(?:net|com)/v4/ats/web\.php/portal/([0-9A-Fa-f]{32})"),
    "paylocity": re.compile(r"recruiting\.paylocity\.com/Recruiting/Jobs/All/([0-9A-Fa-f\-]{36})"),
    "personio": re.compile(r"https?://([a-z0-9\-]+)\.jobs\.personio\.(?:com|de)"),
    "jobvite": re.compile(r"jobs\.jobvite\.com/([A-Za-z0-9_\-]+)"),
    "jazzhr": re.compile(r"https?://([A-Za-z0-9\-]+)\.applytojob\.com"),
}


_ORA = re.compile(r"https://([a-z0-9.\-]+oraclecloud\.com)/hcmUI/CandidateExperience/[A-Za-z_\-]+/sites/([A-Za-z0-9_\-]+)")
_ICI = re.compile(r"https?://([a-z0-9.\-]+\.icims\.com)", re.I)
_UKG = re.compile(r"https://([a-z0-9.\-]+)/([A-Za-z0-9]+)/JobBoard/([0-9a-fA-F\-]{36})")


# direct readers that replace the dataset copy entirely. Workday is not one of them any more: its own reader is
# refused by a bot check for ~90% of companies since 2026-11-15 (see sources.workday), so the dataset copy is kept
# and the same posting from both sources is merged in radar.decide (same tenant + requisition).
PROVEN = set(WATCHED) - {"workday", "oracle", "icims", "ukg", "paycom", "dayforce", "paylocity", "personio", "jobvite", "jazzhr"}
# Oracle addresses carry a pod code, not the company ("edmn.fa.us2.oraclecloud.com"): the dataset knows the names
ORACLE_NAMES = {}
# systems whose own reader has not answered for half a day (set by radar): their dataset copies are kept meanwhile
DOWN = set()
# boards the direct reader has given up on ("greenhouse/acme", three misses or more): their dataset copies are kept too
DEAD = set()


def board_of(ats, url):
    url = url or ""
    if ats == "oracle":
        m = _ORA.search(url)
        return f"{m.group(1).lower()}|{m.group(2)}" if m else None
    if ats == "icims":
        m = _ICI.search(url)
        return m.group(1).lower() if m else None
    if ats == "ukg":
        m = _UKG.search(url)
        return f"{m.group(1).lower()}|{m.group(2)}|{m.group(3).lower()}" if m else None
    if ats == "jibe":
        return None
    if ats == "dayforce":
        m = re.search(r"dayforcehcm\.com/(?:[a-z]{2}-[A-Z]{2}/)?([A-Za-z0-9_\-]+)/([A-Za-z0-9_\-]+)", url)
        return f"{m.group(1).lower()}|{m.group(2)}" if m else None
    if ats == "workday":
        m = _WD.match(url)
        return "|".join(m.groups()) if m else None
    m = _URL[ats].search(url) if ats in _URL else None
    if not m:
        return None
    b = requests.utils.unquote(m.group(1))
    return b if ats in ("smartrecruiters", "jobvite") else b.lower()


# Career systems with no direct reader here that still host the company's own application form.
_OTHER_ATS = {
    "oracle": re.compile(r"oraclecloud\.com(?::\d+)?/hcmUI/CandidateExperience/"),
    "manatal": re.compile(r"careers-page\.com/|manatal\.com/"),
    "join": re.compile(r"join\.com/companies/"),
    "zoho_recruit": re.compile(r"\.zohorecruit\.(?:com|eu|in)/"),
    "catsone": re.compile(r"\.catsone\.com/"),
    "adp": re.compile(r"(?:recruiting|workforcenow|myjobs)\.adp\.com/"),
    "successfactors": re.compile(r"successfactors\.(?:com|eu)/|jobs\.sap\.com/|career\d*\.successfactors"),
    "taleo": re.compile(r"\.taleo\.net/"),
    "darwinbox": re.compile(r"\.darwinbox\.(?:com|in)/"),
    "clearcompany": re.compile(r"apply\.clearcompany\.com/"),
    "careerplug": re.compile(r"\.careerplug\.com/"),
    "applicantpro": re.compile(r"\.applicantpro\.com/"),
    "hirebridge": re.compile(r"hirebridge\.com/"),
    "isolved": re.compile(r"\.isolvedhire\.com/"),
}


def ats_of(url):
    """Which applicant tracking system hosts this posting link, or None (job boards, staffing sites, short links).
    Used for job platform postings: AutoApply only takes ones that lead to the employer's own system."""
    url = url or ""
    for ats in WATCHED:
        if board_of(ats, url):
            return ats
    if _URL["jibe"].search(url) and "jibe" in url:
        return "jibe"
    return next((ats for ats, rx in _OTHER_ATS.items() if rx.search(url)), None)


def host_company(name):
    n = (name or "").strip()
    if n and n == n.lower() and " " not in n and "." not in n:
        return pretty(n)
    if "." in n and " " not in n:
        n = re.sub(r"^(jobs|careers|career|www|apply)\.", "", n.lower())
        n = n.split(".")[0]
        return pretty(n)
    return n


def stapply_generated():
    return http(MANIFEST).json()


def stapply(manifest, cfg, titles):
    """Returns (candidates, promote {ats: set(boards)}, ids of all title matches, per-ATS counts)."""
    import duckdb
    url = manifest["all"]["parquet"]
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    pat = "(?i)" + "|".join(f"(?:{p})" for p in cfg["include"] + (cfg.get("ece_include") or []))
    rows = con.execute(
        "SELECT url,title,company,ats_type,ats_id,location,country_iso,is_remote,salary_summary,posted_at,apply_url,description "
        "FROM read_parquet(?) WHERE regexp_matches(title, ?)", [url, pat]).fetchall()
    cands, promote, ids, counts = [], defaultdict(set), set(), defaultdict(int)
    for u, title, company, ats, ats_id, loc, ctry, rem, sal, posted, apply_url, desc in rows:
        ats = (ats or "").lower()
        if ats in NOT_COMPANY or not titles.ok(title):
            continue
        counts[ats] += 1
        if ats == "oracle" and company:
            ob = board_of("oracle", u) or board_of("oracle", apply_url)
            if ob and company.strip().lower() != ob.split(".")[0]:
                ORACLE_NAMES[ob] = ORACLE_NAMES[ob.split("|")[0]] = host_company(company)
        if ats in WATCHED:
            b = board_of(ats, u) or board_of(ats, apply_url)
            if b:
                if titles.qa(title):
                    promote[ats].add(b)
                if ats in PROVEN and ats not in DOWN and f"{ats}/{b}" not in DEAD:
                    # the direct scanner reads this company itself. The row is still open in the dataset: a copy
                    # listed while that reader was down stays until the board itself was read ("now direct" merges it)
                    ids.add(f"{ats}:{ats_id or u}")
                    continue
        if ats == "amazon":
            continue
        c = cand(ats, host_company(company) or "x", ats_id or u, title, host_company(company),
                 [(loc, "United States" if (ctry or "").upper() == "US" else (ctry or ""))], u or apply_url, posted,
                 remote=True if str(rem).lower() == "true" else None, salary=sal or "", desc=desc or "",
                 date_est=not posted)
        c["id"] = f"{ats}:{ats_id or u}"
        c["via"] = "stapply"
        c["refine"] = page_detail
        c["weak_company"] = " " not in (company or "").strip()
        ids.add(c["id"])
        cands.append(c)
    return cands, promote, ids, dict(counts)


def feashliaa_updated():
    return http(FEASH + "metadata.json").json().get("last_updated")


def feashliaa(titles):
    cands, promote, ids = [], defaultdict(set), set()
    names = http(FEASH + "chunks/jobs_manifest.json").json().get("chunks", [])
    for name in names:
        for j in json.loads(gzip.decompress(http(FEASH + "chunks/" + name, timeout=180).content)):
            title = j.get("title") or ""
            if j.get("is_recruiter") or not titles.ok(title):
                continue
            ats, u = (j.get("ats") or "").lower(), j.get("url") or ""
            if ats in WATCHED:
                b = board_of(ats, u) or (j.get("company") or "").lower() if ats != "workday" else board_of(ats, u)
                if b:
                    promote[ats].add(b)
                if ats not in DOWN and not (b and f"{ats}/{b}" in DEAD):
                    ids.add(f"{ats}:{u}")              # still open in the dataset (see above)
                    continue
            c = cand(ats, (j.get("company") or "x"), u, title, pretty(j.get("company") or ""), [(j.get("location"), "")], u,
                     j.get("first_seen"), date_est=True, detail=page_detail)
            c["id"] = f"{ats}:{u}"
            c["via"] = "feashliaa"
            ids.add(c["id"])
            cands.append(c)
    return cands, promote, ids
