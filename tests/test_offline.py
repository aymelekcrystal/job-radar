"""Offline tests: rules and parsers, no network. Run: python tests/test_offline.py"""
import json, pathlib, sys
from datetime import datetime, timedelta
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import yaml
from jr import filters as F, notify, sources, wide
from jr.common import to_lines, iso, ld_jobposting, NOW, ET
import radar
import tempfile as _tf
from jr import slack_watch as _sw0
_sw0.MARKS = pathlib.Path(_tf.mkdtemp()) / "watch.json"      # the hand-over note is never written into the repository by a test

cfg = yaml.safe_load(open(pathlib.Path(__file__).parent.parent / "config.yaml"))
T = F.Titles(cfg)
fails = []
def eq(name, got, exp):
    if got != exp: fails.append(f"{name}: got {got!r}, expected {exp!r}")

# ---- same posting through two doors ----
eq("workday key", radar.posting_key("https://acme.wd1.myworkdayjobs.com/en-US/Careers/job/Remote-USA/Senior-QA-Engineer_R-12345?src=x"), ("workday", "acme", "r-12345"))
eq("workday key 2", radar.posting_key("https://acme.wd1.myworkdayjobs.com/Careers/job/Remote/Senior-QA-Engineer_R-12345"), ("workday", "acme", "r-12345"))
eq("oracle key", radar.posting_key("https://edmn.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_6001/job/92440"), ("oracle", "edmn.fa.us2.oraclecloud.com", "92440"))
eq("oracle key 2", radar.posting_key("https://edmn.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/92440/apply/email"), ("oracle", "edmn.fa.us2.oraclecloud.com", "92440"))
eq("no key", radar.posting_key("https://boards.greenhouse.io/acme/jobs/1"), None)
assert "workday" not in wide.PROVEN and "greenhouse" in wide.PROVEN

# ---- mail worth starting the helper for ----
from jr.mail_watch import worth_a_look as _hot
assert _hot("Acme <noreply@applytojob.com>", "Application Status and Next Steps", "Thank you for applying. We have received your application.\n\nWe invite you to complete our challenge.")
assert _hot("A <notifications@recruitment.acme.com>", "Your application: still interested?", "We've tried to get in touch. If you're still interested, please let us know your availability so we can arrange a suitable time for a call.")
assert _hot("Dana <dana@acme.com>", "Re: QA Engineer", "Unfortunately Tuesday no longer works. Are you available Wednesday?")
assert not _hot("Acme <no-reply@acme.com>", "Thank you for applying", "We received your application. If your background is a match, we will reach out to schedule an interview.")
assert not _hot("Acme <no-reply@acme.com>", "Update on your application", "Unfortunately we will not be moving forward at this time.")
assert not _hot("N <n@staffing.com>", "Excellent Opportunity for the position of Tester", "Job Title: Tester\nLocation: Remote\nDuration: 12 months. We can schedule a call.")
assert not _hot("LinkedIn <jobs-noreply@linkedin.com>", "New jobs", "Interview tips")

# ---- titles ----
for _t in ("Cloud Validation & Release Engineer", "UAT Analyst", "Release Engineer", "AI Trainer", "Accessibility Specialist", "Test Lead"):
    assert T.ok(_t), _t
for _t in ("Technical Support Engineer", "Solutions Engineer", "Business Analyst", "Product Owner", "Technical Program Manager",
           "Design Verification Engineer", "Process Validation Engineer", "Software Engineer", "Clinical Quality Specialist"):
    assert not T.ok(_t), _t
_fit = lambda *b: F.ece_fit(["Requirements"] + ["• " + x for x in b])
assert _fit("3+ years in QA / validation / release engineering", "Test-automation skills (Python, CI / CD)", "Experience with regression testing", "Detail-oriented")
assert not _fit("7+ years of experience in customer support", "Experience with Kubernetes", "Debugging code in Java, Python", "Write test cases", "Regression testing")
assert not _fit("Proficient in front-end development using React", "Proficient in testing and debugging techniques", "Write test plans", "Python")
assert not _fit("Gather business requirements", "Stakeholder interviews", "Strong communication", "Support UAT")
assert F.testing_text("Write test cases and test plans, build Selenium and Playwright suites, own regression") and not F.testing_text("Build React apps and write unit tests")
assert T.maybe("Software Engineer II") and not T.maybe("Software Engineer Intern")
assert not F.ece_fit(["Requirements", "• Write test cases", "• Regression testing", "• Python", "• AWS", "• Communication", "• Docker"], strict=True)
assert F.ece_fit(["Requirements", "• Write test cases", "• Regression testing", "• Selenium or Playwright", "• Python", "• Communication"], strict=True)
assert T.qa("QA Engineer") and T.qa("Product Validation Lead")

for t, exp in [("Senior SDET", True), ("QA Automation Engineer", True), ("Software Engineer in Test", True), ("Junior QA Engineer", True),
               ("LLM Evaluation Engineer", True), ("AI Model Evaluator", True), ("API Test Engineer", True), ("UAT Tester", True),
               ("Manual Tester", True), ("Software Quality Engineer II", True), ("Staff Quality Engineer, AI Platform", True),
               ("Automation Test Developer", True), ("Agent Evaluation Engineer", True), ("Evaluation Specialist", True),
               ("QA Intern", False), ("Director of Quality Engineering", False), ("Hardware Test Engineer", False),
               ("Supplier Quality Engineer", False), ("GCP QA Auditor III", False), ("QA and Compliance Manager", False),
               ("Quality Assurance Supervisor (Workforce Compliance)", False), ("Data Quality Engineer", False),
               ("Air Quality Engineer", False), ("Software Engineer", False), ("Manufacturing Quality Engineer", False),
               ("Localization QA Tester - Norwegian", False), ("Clinical Quality Assurance Specialist", False),
               ("Medical Device Software QA Engineer", True), ("Call Center QA Analyst", False), ("QA Analyst", True),
               ("Offensive Cybersecurity Engineers: Build RL Environments", False), ("Sr. QA Manager", True)]:
    eq("title " + t, T.ok(t), exp)

# ---- location ----
C = lambda locs, rem=None, title="", desc="": F.classify(locs, rem, title, desc)[0]
for name, got, exp in [
    ("remote US", C([("Remote - United States", "")]), "ok"), ("remote state", C([("Remote, TX", "")]), "ok"),
    ("any state", C([("Remote (Any State)", "")]), "ok"), ("flag+country", C([("New York", "United States")], True), "ok"),
    ("raleigh onsite", C([("Raleigh, NC", "")]), "ok"), ("durham hybrid", C([("Durham, NC", "")], False), "ok"),
    ("durham uk", C([("Darlington, County Durham, United Kingdom", "GB")]), "drop"),
    ("remote only", C([("Remote", "")]), "check"), ("remote intl", C([("Remote - International", "")]), "drop"),
    ("amer", C([("Remote in AMER", "")]), "drop"), ("latam", C([("LATAM Remote", "")]), "drop"),
    ("canada", C([("Remote, Canada", "")]), "drop"), ("us or canada", C([("Remote - US or Canada", "")]), "ok"),
    ("multi one us", C([("Remote (Canada)", "Canada"), ("Remote (US)", "United States")]), "ok"),
    ("sf onsite", C([("San Francisco, CA", "")], desc="We work from our office."), "drop"),
    ("sf strong remote desc", C([("San Francisco, CA", "")], desc="This is a fully remote role."), "check"),
    ("remote DE", C([("Remote,DE | München", "")]), "drop"), ("remote ambiguous DE", C([("Remote, DE", "")]), "drop"),
    ("india 3part", C([("Remote, KA, IN", "")]), "drop"), ("unknown place", C([("Cheltenham", "")], True), "drop"),
    ("thb", C([("Chiang Mai,Remote (THB)", "")]), "drop"), ("sg", C([("SG, 486018", "")], True), "drop"),
    ("mx", C([("MX Remote Work, MX", "")]), "drop"), ("mexico title", C([("Remote", "")], None, "FBS (Mexico) - Sr. QA Engineer"), "drop"),
    ("remote NY NY US", C([("Remote NY, NY, US", "")]), "ok"), ("virtual US", C([("Virtual, US", "")]), "ok"),
    ("select states", C([("Remote (select US states)", "")]), "ok"), ("zip", C([("Durham, NC, US, 27712", "")]), "ok"),
    ("city CA", C([("Saratoga, CA", "")], True), "ok"), ("not remote desc", C([("United States", "")], True, desc="THIS IS NOT A REMOTE POSITION Stafford"), "drop"),
    ("remote worker na", C([("Remote Worker - N/A", "")]), "check"), ("title US remote", C([("Remote", "")], None, "Senior QA Engineer - US Remote"), "ok"),
    ("title us lowercase word", C([("Remote", "")], None, "QA Engineer, join us"), "check"), ("remote kentucky", C([("Remote Kentucky", "")]), "ok"),
    ("us only no desc", C([("United States", "")]), "check"), ("us only desc no remote", C([("United States", "")], desc="Join us in the office."), "drop"),
    ("us only remote flag", C([("US", "")], True, desc="x"), "ok"), ("bogota flag", C([("Bogotá, Bogota, co", "")], True), "drop"),
    ("kyiv", C([("Kyiv, UA", "")], True), "drop"), ("title remote", C([("United States", "")], None, "QA Engineer (Remote)"), "ok"),
    ("empty", C([]), "drop"), ("poland code", C([("POL Remote - USVP", "")]), "drop"),
    ("no remote", C([("United States - no remote", "")], desc="x"), "drop"), ("india", C([("Remote", "India")]), "drop")]:
    eq("loc " + name, got, exp)

eq("board names", (radar.board_names("icwgroup|wd5|ICW"), radar.board_names("CognizantTechnologies2"), radar.board_names("acme")), ({"icwgroup", "icw"}, {"cognizanttechnologies2", "cognizanttechnologies", "cognizant"}, {"acme"}))

# ---- startups: YC names tried on the startup systems, career links read out of Hacker News comments ----
from jr import lists as _L
_g = _L.startup_guesses([{"slug": "acme-ai"}, {"slug": "x"}, {"slug": None}])
eq("yc guess", (_g["ashby"], _g["lever"]), ({"acme-ai", "acmeai"}, {"acme-ai", "acmeai"}))
_h = _L.links_in('Acme | QA Engineer | Remote (US) <a href="https:&#x2F;&#x2F;jobs.ashbyhq.com&#x2F;acme&#x2F;123">apply</a> or https://boards.greenhouse.io/betaco/jobs/9 and https://gamma.wd5.myworkdayjobs.com/en-US/External/job/1')
eq("hn links", (_h.get("ashby"), _h.get("greenhouse"), _h.get("workday")), ({"acme"}, {"betaco"}, {"gamma|wd5|External"}))

# ---- degree: only a real experience alternative or a wish passes ----
_d = lambda *l: F.degree(list(l))
for ln in ("• Bachelor's degree in Computer Science or a related field and 5 years of experience",
           "• Bachelor's degree with five or more years of relevant experience",
           "• Bachelor's degree required; Master's preferred",
           "• Bachelor's degree in Engineering (Master's preferred)",
           "• Bachelor’s degree, preferably in computer science or a related field",
           "• Bachelor's degree in Engineering, Computer Science, or an equivalent technical degree",
           "• BS in Computer Science or foreign equivalent",
           "• BA/BS and 3 years in QA roles",
           "• University degree required; STEM background preferred. An advanced degree is a plus."):
    eq("deg strict " + ln[:40], _d(ln), "required")
for ln in ("• Bachelor's degree in Computer Science or a related field, or equivalent work experience",
           "• BS in Computer Science or 4+ years of relevant experience",
           "• Bachelor's degree or equivalent",
           "• Bachelor's degree in CS. Equivalent experience may be substituted for the degree.",
           "• Bachelor's degree in CS or related field preferred",
           "• Degree in Computer Science or similar experience",
           "• Bachelor's degree in a technical field; experience will be considered in lieu of a degree",
           "• 5 years of relevant experience and a Bachelor's degree or its equivalent"):
    eq("deg alt " + ln[:40], _d(ln), "alt")
eq("deg alt next line", _d("• Bachelor's degree in Computer Science", "• Additional years of experience may be substituted for education"), "alt")

# ---- clearance: one she must already hold ----
_c = lambda title, *l: F.clearance(title, list(l))
for t, ln in (("Test Engineer", "• Active Secret clearance required."), ("Test Engineer", "• Active or Current DoD Secret Clearance"),
              ("QA Engineer", "Security Clearance Required: Secret"), ("QA Engineer", "Security Clearance: TS/SCI"),
              ("QA Engineer", "Applicants may need to meet eligibility requirements; Secret clearance is required."),
              ("QA Engineer", "• Must possess an active IT-II Non-Critical Sensitive security clearance or Tier 3 (T3) investigation."),
              ("QA Engineer", "• Active Top Secret clearance (interim ok)"), ("Tester Engineer - Secret", ""),
              ("Test Engineer (Clearance Required) - Remote", ""), ("QA Engineer", "We are seeking a Senior Quality Engineer with a Secret Clearance.")):
    eq("clearance yes " + (ln or t)[:40], _c(t, ln), True)
for t, ln in (("QA Engineer", "• Ability to obtain and maintain a Public Trust clearance."), ("QA Engineer", "• Active Secret clearance highly preferred."),
              ("QA Engineer", "• U.S. citizenship and an active DoD SECRET clearance, or the ability to obtain one."),
              ("QA Engineer", "• Must obtain a USMS clearance. An existing clearance is not required."),
              ("QA Engineer", "• Candidates must be able to get a secret clearance."), ("QA Engineer", "The secret ingredients that make us special"),
              ("QA Engineer", "Pay depends on location, applicable security clearance requirements and market conditions."),
              ("QA Tester DHS Public Trust - Remote", "• Active Public Trust Clearance (any agency)"),
              ("QA Engineer", "Department of Defense Secret security clearance obtainable within reasonable time.")):
    eq("clearance no " + ln[:40], _c(t, ln), False)
eq("clearance pref head", _c("QA Engineer", "Preferred Qualifications:", "• Active USA TS/SCI clearance"), False)
eq("clearance heading only", _c("QA Engineer", "## Clearance Required:", "• Ability to obtain a Government security clearance"), False)

# ---- AI roles below senior level; other professions out ----
for t, exp in (("AI Trainer", True), ("Prompt Engineer", True), ("Senior AI Specialist", False), ("AI Engineer", False), ("Lead Prompt Engineer", False),
               ("Tax Specialist (SME) - AI Evaluator", False), ("Operations Training and Stan Eval Specialist (B-52)", False),
               ("QA Engineer, Tax Platform", True), ("Senior AI Quality Engineer", True), ("AI Evaluation Specialist", True),
               ("Research Engineer, AI Evals", False), ("U.S. Real Estate Attorney for AI Evaluation", False)):
    eq("title " + t, T.qa(t), exp)

# ---- office jobs in other states: a third group, only when asked for ----
eq("move off", F.classify([("Austin, TX", "")], None, "QA Engineer", "On site role"), ("drop", ""))
eq("move on", F.classify([("Austin, TX", "")], None, "QA Engineer", "On site role", True)[0], "move")
eq("move remote wins", F.classify([("Austin, TX", ""), ("Remote, US", "")], None, "QA Engineer", "", True)[0], "ok")
eq("move raleigh wins", F.classify([("Austin, TX", ""), ("Durham, NC", "")], None, "QA Engineer", "", True), ("ok", "Raleigh area"))
eq("move foreign", F.classify([("Toronto, Canada", "")], None, "QA Engineer", "", True)[0], "drop")

# ---- degree ----
D = lambda html: F.degree(to_lines(html))
eq("deg required", D("<h3>Requirements</h3><ul><li>Bachelor's degree in Computer Science</li><li>5 years QA</li></ul>"), "required")
eq("deg related field", D("<ul><li>BS in Computer Science or related field</li></ul>"), "required")
eq("deg equivalent", D("<ul><li>Bachelor's degree or equivalent experience</li></ul>"), "alt")
eq("deg or years", D("<ul><li>BS/BA in CS or 4+ years of relevant work experience</li></ul>"), "alt")
eq("deg or work exp", D("<p>Bachelor's degree in engineering or relevant work experience required.</p>"), "alt")
eq("deg preferred", D("<ul><li>Bachelor's degree preferred</li></ul>"), "alt")
eq("deg pref head", D("<h3>Nice to have</h3><ul><li>Master's degree in CS</li></ul><h3>Requirements</h3><ul><li>3 years testing</li></ul>"), "alt")
eq("deg none", D("<ul><li>5 years of test automation</li><li>High degree of ownership</li></ul>"), "none")
eq("deg ms office", D("<ul><li>Experience with MS Office</li><li>BA experience, writing test plans</li></ul>"), "none")
eq("deg unknown", F.degree([]), "unknown")
eq("deg next line or", D("<ul><li>Bachelor's degree in CS</li><li>or equivalent practical experience</li></ul>"), "alt")
eq("deg masters req", D("<ul><li>Master's degree in Statistics required</li></ul>"), "required")

# ---- flattened dataset text ----
flat = ("NTT DATA strives to hire exceptional people. We are seeking a Mobile Test Engineer to join our team in Durham. Job Responsibilities Include: "
        "Use your knowledge of testing to influence better software design. Collaborate with team members on test coverage. Basic Qualifications: "
        "5+ years of testing experience in test automation with Rest Assured and JUnit. Bachelor's degree in Computer Science. Preferred Skills: "
        "Experience in crafting robust QA strategies. Master's degree is a plus. About Us We are a global company with many offices around the world.")
fl = to_lines(flat)
eq("flat degree", F.degree(fl), "required")
eq("flat reqs", F.requirements(fl)[:1], ["5+ years of testing experience in test automation with Rest Assured and JUnit"])
eq("flat alt", F.degree(to_lines(flat.replace("Bachelor's degree in Computer Science.", "Bachelor's degree in Computer Science or equivalent experience."))), "alt")
eq("software generic no", F.software_role(False, "Ensure GMP compliance in our manufacturing plant. Use Minitab software."), False)
eq("software generic yes", F.software_role(False, "Lead software quality assurance and testing strategies for platforms."), True)
eq("software strong", F.software_role(True, "GMP manufacturing"), True)
eq("automation engineer devops", F.testing_role("Platform Automation Engineer", "Terraform, Kubernetes, CI/CD pipelines, Python"), False)
eq("automation engineer testing", F.testing_role("Automation Engineer", "Build Selenium and Playwright test automation; write test cases; regression"), True)
eq("automation engineer qa title", F.testing_role("QA Automation Engineer", ""), True)
eq("tidy salary", [F.tidy_salary("71600.00 to 116550.00"), F.tidy_salary("$150K – $180K"), F.tidy_salary("EUR 50000"), F.tidy_salary("")], ["$71,600 – $116,550", "$150K – $180K", "", ""])
for t, exp in [("Quality Engineer (Chemical)", False), ("QA Engineer, Drug Product - Second Shift", False), ("QA Automation Engineer (m/f/d)", False),
               ("Sterilization Assurance Quality Engineer", False), ("Acoustic and Audio Test Engineer", False)]:
    eq("title " + t, T.ok(t), exp)

# ---- requirements + salary ----
html = ("<p>About us: we build things.</p><h3>What you'll do</h3><ul><li>Write automated tests for the platform</li></ul>"
        "<p><strong>Requirements:</strong></p><ul><li>5+ years of test automation with Playwright or Selenium</li><li>API testing with Postman</li>"
        "<li>CI/CD experience (Jenkins, GitHub Actions)</li><li>Bachelor's degree or equivalent experience</li><li>Strong SQL</li></ul>"
        "<h3>Nice to have</h3><ul><li>Experience with LLM evaluation</li></ul><p>The salary range is $105,000 - $130,000 per year.</p>")
r = F.requirements(to_lines(html))
eq("reqs", r, ["5+ years of test automation with Playwright or Selenium", "API testing with Postman", "CI/CD experience (Jenkins, GitHub Actions)",
               "Bachelor's degree or equivalent experience"])
eq("reqs fallback", F.requirements(["Intro text here.", "• 3+ years experience with Cypress", "• Free lunch"]), ["3+ years experience with Cypress"])
eq("salary", F.salary_from(" ".join(to_lines(html))), "$105,000 – $130,000")
eq("salary k", F.salary_from("Pay: $120k-$150K base"), "$120,000 – $150,000")
eq("salary hourly", F.salary_from("$50.00 - $70.00 per hour"), "$50.00 – $70.00 / hour")
eq("salary none", F.salary_from("We raised $50 million"), "")
eq("greenhouse double-encoded", to_lines("&lt;p&gt;Hello&lt;/p&gt;&lt;ul&gt;&lt;li&gt;One&lt;/li&gt;&lt;/ul&gt;"), ["Hello", "• One"])

# ---- parsers (shapes taken from live responses) ----
class R:
    def __init__(self, d): self.d = d; self.text = d if isinstance(d, str) else ""
    def json(self): return self.d
def fake(mapping):
    def http(url, method="GET", **kw):
        for k, v in mapping.items():
            if k in url: return R(v)
        raise AssertionError("unexpected url " + url)
    return http

sources.http = fake({"/jobs/77": {"content": "&lt;ul&gt;&lt;li&gt;3 years QA&lt;/li&gt;&lt;/ul&gt;", "offices": [{"name": "US Remote", "location": "United States"}]},
                     "boards/acme/jobs": {"jobs": [{"id": 77, "title": "QA Engineer", "location": {"name": "Remote"}, "absolute_url": "https://acme.com/j/77",
                                                    "first_published": "2026-11-11T10:00:00-05:00", "company_name": "Acme"}]}})
cs, ids = sources.greenhouse("acme")
eq("gh id", cs[0]["id"], "greenhouse:acme:77"); eq("gh posted", cs[0]["posted"], "2026-11-11T15:00:00+00:00"); eq("gh ids", ids, {"greenhouse:acme:77"})
cs[0]["detail"](cs[0]); eq("gh detail locs", cs[0]["locs"][-1], ("US Remote United States", "")); eq("gh desc", to_lines(cs[0]["desc"]), ["• 3 years QA"])

sources.http = fake({"lever.co": [{"id": "a1", "text": "SDET", "categories": {"location": "Remote", "allLocations": ["Remote", "Austin, TX"]}, "country": "US",
                                    "workplaceType": "remote", "createdAt": 1786469891368, "hostedUrl": "https://jobs.lever.co/acme/a1", "description": "<p>Hi</p>",
                                    "lists": [{"text": "Requirements", "content": "<li>3+ years of Python test automation</li>"}], "salaryRange": {"min": 100000, "max": 140000, "currency": "USD", "interval": "per-year-salary"}}]})
c = sources.lever("acme")[0][0]
eq("lever", (c["remote"], c["locs"][0], c["salary"], F.requirements(to_lines(c["desc"]))), (True, ("Remote", "United States"), "$100,000 – $140,000", ["3+ years of Python test automation"]))
eq("lever class", F.classify(c["locs"], c["remote"])[0], "ok")

sources.http = fake({"ashbyhq": {"jobs": [{"id": "u1", "title": "Senior Quality Engineer", "location": "New York, NY (HQ)", "isListed": True, "workplaceType": "Remote",
    "address": {"postalAddress": {"addressCountry": "United States"}}, "secondaryLocations": [{"location": "Remote (Canada)", "address": {"postalAddress": {"addressCountry": "Canada"}}}],
    "publishedAt": "2026-11-10T12:00:00.000+00:00", "jobUrl": "https://jobs.ashbyhq.com/acme/u1", "descriptionHtml": "<p>x</p>",
    "compensation": {"compensationTierSummary": "$150K – $180K"}}, {"id": "u2", "title": "Hidden", "isListed": False}]}})
cs, ids = sources.ashby("acme")
eq("ashby", (len(cs), cs[0]["remote"], cs[0]["salary"], F.classify(cs[0]["locs"], cs[0]["remote"])[0]), (1, True, "$150K – $180K", "ok"))

eq("wd age", [sources.workday_age(x) for x in ("Posted Today", "Posted Yesterday", "Posted 3 Days Ago", "Posted 30+ Days Ago", "")], [0, 1, 3, 31, None])
sources.http = fake({"/job/Remote/QA_R1": {"jobPostingInfo": {"startDate": "2026-10-20", "location": "Remote - United States", "additionalLocations": ["Durham, NC"],
    "country": {"descriptor": "United States of America"}, "jobDescription": "<p>d</p>", "externalUrl": "https://t.wd1.myworkdayjobs.com/S/job/Remote/QA_R1", "canApply": True}},
    "/jobs": {"total": 2, "jobPostings": [{"title": "QA Engineer", "externalPath": "/job/Remote/QA_R1", "locationsText": "2 Locations", "postedOn": "Posted 3 Days Ago"},
                                          {"title": "Chef", "externalPath": "/job/x/Chef_R2", "locationsText": "Austin", "postedOn": "Posted Today"},
                                          {"title": "QA Lead", "externalPath": "/job/x/QA_R3", "locationsText": "Austin", "postedOn": "Posted 30+ Days Ago"}]}})
cs, ids = sources.workday("t|wd1|S", ["QA"], T.ok)
eq("wd list", (len(cs), cs[0]["multi"], ids, cs[0]["id"]), (1, True, None, "workday:t|wd1|S:QA_R1"))
cs[0]["detail"](cs[0])
eq("wd detail", (cs[0]["locs"], cs[0]["posted"][:10], cs[0]["date_est"]), ([("Remote - United States", "United States of America"), ("Durham, NC", "United States of America")], "2026-10-20", False))

sources.http = fake({"/careers/5/detail": {"result": {"jobOpening": {"description": "<ul><li>4 years of QA automation</li></ul>", "datePosted": "2026-11-09", "locationType": "1"}}},
                     "/careers/list": {"result": [{"id": 5, "jobOpeningName": "QA Engineer", "location": {"city": "Austin", "state": "Texas"}, "atsLocation": {"country": "United States"}, "locationType": "1"}]}})
c = sources.bamboohr("acme")[0][0]; c["detail"](c)
eq("bamboo", (c["id"], c["remote"], c["locs"][0], c["posted"][:10], c["date_est"]), ("bamboohr:acme:5", True, ("Austin, Texas", "United States"), "2026-11-09", False))
sources.http = fake({"widget/accounts/acme": {"name": "Acme Inc", "jobs": [{"title": "SDET", "shortcode": "AB12", "url": "https://apply.workable.com/acme/j/AB12/", "published_on": "2026-11-10",
    "telecommuting": True, "locations": [{"country": "United States", "countryCode": "US", "city": "Denver", "region": "Colorado"}], "description": "<p>d</p>"}]}})
c = sources.workable("acme")[0][0]
eq("workable", (c["company"], c["remote"], c["locs"], F.classify(c["locs"], c["remote"])[0]), ("Acme Inc", True, [("Denver, Colorado", "United States")], "ok"))
sources.http = fake({"postings.json": {"data": [{"id": 9, "title": "Test Engineer", "description": "<p>x</p>", "skills_knowledge_expertise": "<ul><li>3 years of software testing</li></ul>",
    "location": {"name": "Remote - US"}, "workplace_type": "remote", "url": "https://acme.pinpointhq.com/postings/9", "first_published_at": "2026-11-10T10:00:00Z"}]}})
c = sources.pinpoint("acme")[0][0]
eq("pinpoint", (c["remote"], c["date_est"], F.requirements(to_lines(c["desc"]))), (True, False, ["3 years of software testing"]))
class RC:
    content = b'<rss xmlns:tt="https://teamtailor.com/locations"><channel><item><title>QA Lead</title><link>https://a.teamtailor.com/jobs/1</link><guid>g1</guid><pubDate>Tue, 10 Nov 2026 12:00:00 +0000</pubDate><description>d</description><remoteStatus>fully</remoteStatus><tt:locations><tt:location><tt:name>New York</tt:name><tt:country>United States</tt:country></tt:location></tt:locations></item></channel></rss>'
sources.http = lambda url, **kw: RC()
c = sources.teamtailor("a")[0][0]
eq("teamtailor", (c["title"], c["remote"], c["locs"], c["posted"][:10]), ("QA Lead", True, [("New York", "United States")], "2026-11-10"))
sources.http = fake({"graphql": [{"data": {"oatsExternalJobPostings": {"jobPostings": [{"id": "i", "extId": "e1", "title": "QA Engineer", "locations": [{"name": "Remote", "isoCountry": "US", "isRemote": True}], "job": {"locationType": "REMOTE"}}]}}}]})
c = sources.gem("acme")[0][0]
eq("gem", (c["id"], c["remote"], c["locs"], c["url"]), ("gem:acme:e1", True, [("Remote", "United States")], "https://jobs.gem.com/acme/e1"))

jp = ld_jobposting('<html><script type="application/ld+json">{"@context":"http://schema.org","@type":"JobPosting","description":"<p>desc</p>","datePosted":"2026-11-09","jobLocationType":"TELECOMMUTE","applicantLocationRequirements":{"@type":"Country","name":"USA"}}</script></html>')
eq("ldjson", (jp or {}).get("datePosted"), "2026-11-09")

eq("board_of", [wide.board_of("workday", "https://availity.wd1.myworkdayjobs.com/en-US/Availity_Careers_US/job/x"), wide.board_of("greenhouse", "https://job-boards.greenhouse.io/covar/jobs/5"),
                wide.board_of("smartrecruiters", "https://jobs.smartrecruiters.com/CrownInnovationsInc/744"), wide.board_of("breezy", "https://zact-inc.breezy.hr/p/ad4"),
                wide.board_of("rippling", "https://ats.rippling.com/rovia/jobs/c8"), wide.board_of("ashby", "https://jobs.ashbyhq.com/credo.ai/37")],
   ["availity|wd1|Availity_Careers_US", "covar", "CrownInnovationsInc", "zact-inc", "rovia", "credo.ai"])
eq("host_company", [wide.host_company("jobs.thermofisher.com"), wide.host_company("Zact Inc.")], ["Thermofisher", "Zact Inc."])

# ---- schedule ----
et = lambda h, m: datetime(2026, 11, 11, h, m, tzinfo=ET)
eq("slot before", radar.slot_due(["09:30", "15:00"], None, et(9, 0)), False)
eq("slot first", radar.slot_due(["09:30", "15:00"], None, et(9, 45)), True)
eq("slot done", radar.slot_due(["09:30", "15:00"], et(9, 40).isoformat(), et(11, 0)), False)
eq("slot second", radar.slot_due(["09:30", "15:00"], et(9, 40).isoformat(), et(15, 5)), True)
eq("slot yesterday", radar.slot_due(["09:30"], (et(9, 40) - timedelta(days=1)).isoformat(), et(9, 31)), True)
eq("quiet", [notify.quiet(et(h, 0), cfg) for h in (22, 23, 3, 6, 7)], [False, True, True, True, False])

# ---- message ----
j = {"kind": "ok", "src": "Workday", "title": "Senior QA Automation Engineer", "company": "Availity", "location": "Remote - United States", "why": "",
     "salary": "$105,000 – $130,000", "reqs": ["5+ years test automation", "API testing"], "url": "https://x/y", "posted": iso(NOW - timedelta(minutes=40)),
     "first_seen": iso(NOW), "date_est": False}
m = notify.fmt(j)
assert "🟢 NEW · posted 40 min ago" in m and "<b>Senior QA Automation Engineer</b>" in m and "Availity · Company site (Workday)" in m and "• API testing" in m and "Apply: https://x/y" in m, m
m2 = notify.fmt(dict(j, kind="check", why="Remote, but country not stated", date_est=True, salary="", reqs=[]))
assert "🟡 CHECK LOCATION · first seen" in m2 and "⚠️ Remote, but country not stated" in m2 and "Requirements" not in m2, m2
m3 = notify.fmt(dict(j, kind="platform", src="Indeed", direct_link=True))
assert "🔵 FROM INDEED" in m3 and "Indeed → company link" in m3, m3

# ---- several chats ----
calls = []
notify.send = lambda text, tok, c, thread=None, markup=None: (calls.append((c, thread)), True)[1]
notify.api = lambda tok, method, **p: ({"ok": True, "result": {"is_forum": p.get("chat_id") == "-100222"}} if method == "getChat"
                                         else {"ok": True, "result": {"message_thread_id": {"🟢": 5, "🟡": 6, "🔵": 7}[p["name"][0]]}})
notify.TG_FILE = pathlib.Path("/nonexistent/tg.json")
import os
os.environ["TELEGRAM_TOKEN"], os.environ["TELEGRAM_CHAT_ID"] = "t", "111, -100222"
stt = {"tg_hello": True, "tg_welcomed": ["*"]}
jj = [dict(j, id="x1", notify="pending")]
old_quiet = notify.quiet; notify.quiet = lambda *a: False; old_sleep = notify.time.sleep; notify.time.sleep = lambda s: None
res = notify.process(jj, stt, cfg)
eq("multi chat status", res, "sent 1 of 1")
eq("multi chat calls", calls, [("-100222", None), ("111", None), ("-100222", 5)])
calls.clear()
pj = [dict(j, id="p1", kind="platform", src="LinkedIn", notify="hold"), dict(j, id="c1", kind="check", why="x", notify="pending")]
eq("topics status", notify.process(pj, stt, cfg), "sent 2 of 2")
eq("topics routing", calls, [("111", None), ("-100222", 6), ("-100222", 7)])
stt2 = {"tg_hello": True, "tg_welcomed": ["111", "0222"], "tg_named": {"100222": {"linkedin": 42}}}
eq("named tab new", notify.topics_for("t", "-100222", stt2), {"ok": 5, "check": 6, "platform": 42})
deny = notify.api
notify.api = lambda tok, method, **p: {"ok": True, "result": {"is_forum": True}} if method == "getChat" else {"ok": False, "description": "not enough rights"}
stt3 = {"tg_named": {"100333": {"linkedin": 111}}}
eq("tabs denied -> only own tab", notify.topics_for("t", "-100333", stt3), {"platform": 111})
calls.clear(); os.environ["TELEGRAM_CHAT_ID"] = "-100333"; stt3.update(tg_hello=True, tg_welcomed=["0333"])
pj3 = [dict(j, id="p3", kind="platform", src="LinkedIn", notify="hold"), dict(j, id="c3", notify="pending")]
notify.process(pj3, stt3, cfg); eq("denied routing", calls, [("-100333", None), ("-100333", 111)])
notify.api = deny; os.environ["TELEGRAM_CHAT_ID"] = "111, -100222"
stt["tg_named"] = {"100222": {"linkedin": 42}}
eq("named tab override", notify.topics_for("t", "-100222", stt)["platform"], 42)
stt.pop("tg_named")
eq("button", json.loads(notify.button("x"))["inline_keyboard"][0][0]["callback_data"], "ap:" + notify.hid("x"))
os.environ["TELEGRAM_CHAT_ID"] = "111"
pj2 = [dict(j, id="p2", kind="platform", src="LinkedIn", notify="pending")]
notify.process(pj2, stt, cfg); eq("platform held without tabs", pj2[0]["notify"], "hold")
os.environ["TELEGRAM_CHAT_ID"] = "111, -100222"
eq("multi chat welcomed", stt["tg_welcomed"], ["111", "0222"])
notify.quiet, notify.time.sleep = old_quiet, old_sleep
del os.environ["TELEGRAM_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]

# ---- consulting / staffing firms ----
K = F.Consulting({"consulting_companies": ["wipro", "ntt data", "cgi"], "consulting_keep": ["acme consulting"]})
eq("consulting list", K.why("Wipro Limited"), "list")
eq("consulting list two words", K.why("NTT DATA, Inc."), "list")
eq("consulting name", K.why("Lucid Consulting Group"), "name")
eq("consulting staffing", K.why("ZipStaff Staffing LLC"), "name")
eq("consulting keep", K.why("Acme Consulting"), "")
eq("consulting whole word", K.why("Magic Inc"), "")
eq("consulting text c2c", K.why("Bright", "Open to C2C and H1B transfer"), "text")
eq("consulting text client", K.why("X", "Join our client's QA team in Austin"), "text")
eq("consulting not client team", K.why("PlayStation", "join our Client QA team"), "")
eq("consulting not clients", K.why("Code and Theory", "value to our clients and partners"), "")
eq("consulting product co", K.why("Apple", "Build tests for our customers"), "")

# ---- end-to-end decision ----
rd = radar.Radar.__new__(radar.Radar)
rd.cfg, rd.titles, rd.state, rd.jobs, rd.desc, rd.present = cfg, T, {"seen": {}, "dead": {}}, {}, {}, {}
mk = lambda i, title, locs, desc, **kw: dict(sources.cand("lever", "acme", i, title, "Acme", locs, f"https://jobs.lever.co/acme/{i}", iso(NOW - timedelta(hours=5)), desc=desc), **kw)
st = rd.decide([mk("1", "QA Engineer", [("Remote", "United States")], "<h3>Requirements</h3><ul><li>3 years of QA experience</li></ul>", remote=True),
                mk("2", "QA Engineer II", [("Remote", "United States")], "<ul><li>Bachelor's degree in CS required</li></ul>", remote=True),
                mk("3", "SDET", [("Berlin", "Germany")], "<p>x</p>"), mk("4", "Test Engineer", [("Remote", "")], "<p>Test our software from anywhere.</p>"),
                mk("5", "QA Engineer", [("Remote", "United States")], "<p>dup</p>", remote=True), mk("6", "Senior SDET", [("Raleigh, NC", "")], "")])
eq("decide stats", dict(st), {"accepted": 3, "degree": 1, "location": 1, "duplicate": 1})
eq("decide kinds", {k.split(":")[-1]: v["kind"] for k, v in rd.jobs.items()}, {"1": "ok", "4": "check", "6": "check"})
eq("decide why", rd.jobs["lever:acme:6"]["why"], "Description could not be read")
eq("decide seen", list(rd.state["seen"]), ["lever:acme:2"])
rd.present = {"lever/acme": {"lever:acme:4"}}
for v in rd.jobs.values(): v["first_seen"] = "2026-01-01T00:00:00+00:00"
eq("prune closed", (rd.prune(), sorted(rd.jobs)), (2, ["lever:acme:4"]))

# ---- review 6 (2026-12-25) ----
D = lambda *ls: F.degree(["## Requirements", *ls])
for t in ["• Bachelor's degree and 2 years of experience OR High School Diploma and 6 years of experience",
          "• HS diploma/GED and 6+ years of experience, or Bachelor's degree and 2+ years",
          "• Bachelor's degree or four years of experience", "• Bachelor's degree in Computer Science; relevant experience will be considered"]:
    eq("degree alt: " + t[:40], D(t), "alt")
eq("degree alt next line", D("• Bachelor's degree in a related field", "Equivalent experience will be considered."), "alt")
for t in ["Typically requires a Bachelor's degree in a technical discipline, and a minimum of 5-8 years related experience or Master's degree and 2-5 years equivalent industry experience",
          "• Bachelor's degree in Computer science, Information technology or similar 3+ years of Quality Engineering experience",
          "• Bachelor's Degree in Computer Science, Information Technology, or equivalent STEM degree Experience with wireless communications"]:
    eq("degree required: " + t[:40], D(t), "required")
US_D = "This is a fully remote role. You must be located in the United States to apply."
for loc, flag in [("Work at Home, Connecticut, United States", None), ("Telework, VA", None), ("Remote - Multiple Locations", None), ("Remote First", None),
                  ("Multiple Locations", True), ("Raleigh, In Office", None), ("Remote, US, NC", None)]:
    eq("place ok: " + loc, F.classify([(loc, "")], flag, "QA Engineer", US_D, True)[0], "ok")
for loc in ["Remote - Lagos", "Remote, Bangalore", "Perth, WA"]:
    eq("place drop: " + loc, F.classify([(loc, "")], None, "QA Engineer", US_D, True)[0], "drop")
eq("sqa title", [T.ok(x) for x in ("SQA Engineer", "Senior SQA Analyst")], [True, True])
eq("plural professions", [T.ok(x) for x in ("Specialist Physicians - Clinical AI Evaluation", "OB/GYNs & Neurologists - Clinical AI Evaluation", "Nurses - AI Evaluation")], [False] * 3)
eq("clearance + degree wish", F.clearance("Tester", ["• Active TS/SCI with Polygraph Bachelor's degree in Computer Science, or a related technical discipline preferred."]), True)
eq("clearance eligible title", F.clearance("QA Tester - Secret Clearance Eligible", []), False)
eq("dash bullets", len([l for l in to_lines("<p>-Knowledge of Selenium<br>-Experience with UAT<br>We are well-known - really.</p>") if l.startswith("• ")]), 2)
long = "Our warehouse team packs and ships fitness machines to customers every day. " * 10
eq("one 'software' word", F.software_role(False, long + "You will log results in our software."), False)
eq("software + test words", F.software_role(False, long + "You will write test cases for our software."), True)
# a rules change keeps what it cannot judge better than before
rd2 = radar.Radar.__new__(radar.Radar)
rd2.cfg, rd2.titles, rd2.state, rd2.present, rd2.rules_changed = cfg, T, {"seen": {}, "dead": {}}, {}, True
base = dict(v=2, ats="lever", via="direct", board="lever/acme", company="Acme", url="https://jobs.lever.co/acme/x", posted=iso(NOW - timedelta(hours=5)), first_seen="2026-01-01T00:00:00+00:00", remote=None)
many = [["Atlanta, GA", ""], ["Austin, TX", ""], ["Boston, MA", ""], ["Charlotte, NC", ""], ["Chicago, IL", ""], ["Dallas, TX", ""], ["Denver, CO", ""], ["Detroit, MI", ""],
        ["Houston, TX", ""], ["Los Angeles, CA", ""], ["Miami, FL", ""], ["Minneapolis, MN", ""]]
rd2.jobs = {"a": dict(base, id="a", title="QA Engineer", kind="ok", why="Raleigh area", location="Atlanta, GA (+15 more)", locs=many),
            "b": dict(base, id="b", title="Software Engineer II, Product Integrity", kind="ece", fit=2, by_req=True, location="Remote, US", locs=[["Remote, US", ""]], url="https://jobs.lever.co/acme/y"),
            "c": dict(base, id="c", title="Associate Sr. SDET", kind="move", location="India (Noida)", url="https://jobs.lever.co/acme/z")}
reqs = "## Requirements\n• 3 years of test automation with Selenium\n• Write test plans and test cases\n• API testing with Postman\n• Regression testing"
rd2.desc = {"a": reqs, "b": reqs, "c": reqs}
rd2.prune()
eq("rules change keeps cut places, by_req; drops a foreign place", sorted(rd2.jobs), ["a", "b"])

# ---- encrypted applied list ----
import os, tempfile
from cryptography.fernet import Fernet
from jr import vault
_p = pathlib.Path(tempfile.mkdtemp()) / "applied.enc"
os.environ["APPLIED_KEY"] = Fernet.generate_key().decode()
eq("vault empty", vault.load_applied(_p), [])
vault.save_applied([{"id": "x", "company": "Acme"}], _p)
eq("vault roundtrip", vault.load_applied(_p), [{"id": "x", "company": "Acme"}])
assert b"Acme" not in _p.read_bytes()
for _k in ("", Fernet.generate_key().decode()):          # missing or wrong key: refuse, never pretend the list is empty
    os.environ["APPLIED_KEY"] = _k
    try: vault.load_applied(_p); fails.append(f"vault key {_k!r} accepted")
    except Exception: pass
os.environ["APPLIED_KEY"] = ""
try: vault.save_applied([], _p); fails.append("vault saved without key")
except Exception: pass

# ---- AutoApply feed: Raleigh area, platform links, check resolver, pacer ----
for loc, exp in [("Clayton, NC", "Raleigh area"), ("Knightdale, North Carolina", "Raleigh area"), ("Fuquay-Varina, NC", "Raleigh area"),
                 ("USA - NC - Durham - Hamlin Rd", "Raleigh area")]:
    eq("raleigh " + loc, F.classify([(loc, "")]), ("ok", exp))
for loc in ("Clayton, MO", "Hillsborough, NJ", "Smithfield, RI"):
    eq("not raleigh " + loc, F.classify([(loc, "")])[0], "drop")
eq("remote US beats Raleigh office", F.classify([("Raleigh, NC", ""), ("Remote - US", "")]), ("ok", ""))
eq("raleigh onsite-only title", F.classify([("Raleigh, NC", "")], title="QA Engineer (On-site only)")[0], "ok")
assert T.qa("QA Engineer (On-site only)")
eq("onsite-only elsewhere", F.classify([("Austin, TX", "")], title="QA Engineer (On-site only)")[0], "drop")
for u, exp in [("https://acme.wd1.myworkdayjobs.com/en-US/Ext/job/US-Remote/QA_R1", "workday"),
               ("https://jobs.ashbyhq.com/acme/6ee373f1-0118-440e-9c63-05b4fe433d89?utm_source=x", "ashby"),
               ("https://job-boards.greenhouse.io/acme/jobs/1", "greenhouse"), ("https://acme.applytojob.com/apply/x", "jazzhr"),
               ("https://x.fa.ocs.oraclecloud.com:443/hcmUI/CandidateExperience/en/job/37194", "oracle"),
               ("https://ht-jobs.net/da25m1u?s=in", None), ("https://careers.example.com/jobs/1", None), ("", None)]:
    eq("ats_of " + u, wide.ats_of(u), exp)
from jr import resolve
_d = "We are hiring. This is a fully remote role open to candidates anywhere in the United States. Apply now."
eq("resolve yes", resolve.verify({"us_remote": "yes", "quote": "open to candidates anywhere in the United States"}, _d), "yes")
eq("resolve made-up quote", resolve.verify({"us_remote": "yes", "quote": "remote for US residents only"}, _d), "unclear")
eq("resolve short quote", resolve.verify({"us_remote": "yes", "quote": "remote"}, _d), "unclear")
eq("resolve bad value", resolve.verify({"us_remote": "maybe", "quote": "fully remote role open to candidates"}, _d), "unclear")
eq("resolve not dict", resolve.verify(None, _d), "unclear")
# review 2026-12-25: a yes needs the United States in the posting's own words, not only "remote"
eq("resolve yes on the pronoun us", resolve.verify({"us_remote": "yes", "quote": "Join us: this role is fully remote."}, "We are in Warsaw and Lisbon. Join us: this role is fully remote. Apply."), "unclear")
eq("resolve yes without the US", resolve.verify({"us_remote": "yes", "quote": "This is a fully remote role with flexible hours."}, "About us. This is a fully remote role with flexible hours. Apply."), "unclear")
_j2 = {"a": {"id": "a", "kind": "ok", "why": "Remote US (confirmed from the description)", "loc": "ok", "posted": "2026-12-01", "title": "QA", "location": "Remote"}}
_s2 = {"resolved": {"a": "yes"}}
os.environ["GROQ_API_KEY"] = "k"
resolve.resolve(_j2, {"a": _d}, _s2, {"check_resolver": {"per_run": 0}}, [])
eq("old unverified yes goes back to Check once", (_j2["a"]["kind"], _s2["resolved"], _s2["resolved_v"]), ("check", {}, 3))
eq("region of the US is the US", F.classify([("Remote - North America", "")], title="QA Engineer")[0], "ok")
eq("AMER is not a foreign place", F.classify([("Remote, AMER", "")], title="QA Engineer")[0], "check")
eq("country code beside a foreign city", F.classify([("Berlin, DE", "")], True, "QA Engineer")[0], "drop")
eq("wrong country field", F.classify([("India (Noida)", "United States")], None, "SDET", "", True)[0], "drop")
eq("town of the same name elsewhere", F.classify([("Cary, IL", "")], None, "QA Engineer", "", True)[0], "move")
eq("hybrid beats the remote flag", F.classify([("Austin, TX (Hybrid)", "")], True, "QA Engineer", "", True)[0], "move")
eq("virtual in a title is not remote", F.classify([("Austin, TX", "")], None, "Virtual Reality QA Tester", "", True)[0], "move")
eq("degree as a benefit", F.degree(["We offer tuition reimbursement for bachelor's degree programs."]), "none")
eq("no degree, no problem", F.degree(["No degree? No problem."]), "none")
eq("clearance required", F.clearance("QA Engineer", ["Security clearance required."]), True)
eq("clearance to obtain", F.clearance("QA Engineer", ["Ability to obtain a security clearance is required."]), False)
from jr import slack_watch as _sw
import calendar as _cal
eq("mail slots in winter", _sw.mail_slots(_cal.timegm((2026, 12, 25, 12, 0, 0))), ((15, 0), (19, 30), (21, 45)))
eq("mail slots in summer", _sw.mail_slots(_cal.timegm((2027, 7, 1, 12, 0, 0))), ((14, 0), (18, 30), (20, 45)))
_jobs = {"a": {"id": "a", "kind": "check", "why": resolve.REASONS[0], "posted": "2026-12-01", "title": "QA", "location": "Remote"}}
_st, _rep = {"resolved": {"a": "yes"}, "resolved_v": 3}, []
os.environ["GROQ_API_KEY"] = "k"
resolve.resolve(_jobs, {"a": _d}, _st, {"check_resolver": {"per_run": 0}}, _rep)
eq("resolve applies cached yes", (_jobs["a"]["kind"], _jobs["a"]["loc"]), ("ok", "ok"))
# a posting the model keeps failing on no longer blocks the queue; a 429 stops the run at once
_real_ask, _calls = resolve.ask, []
def _fail(t, *a):
    _calls.append(t)
    if t == "bad":
        raise RuntimeError("HTTP 400")
    return {"us_remote": "yes", "quote": "open to candidates anywhere in the United States"}
resolve.ask = _fail
_jobs = {i: {"id": i, "kind": "check", "why": resolve.REASONS[0], "posted": p, "title": i, "location": "Remote"}
         for i, p in (("bad", "2026-12-09"), ("good", "2026-12-01"))}
_st = {}
for _ in range(4):
    resolve.resolve(_jobs, {"bad": _d, "good": _d}, _st, {"check_resolver": {"per_run": 1}}, [])
eq("resolve failing posting retried then parked", (_st["resolved"].get("bad"), _st.get("resolve_fails", {}).get("bad")), ("unclear", None))
eq("resolve failing posting goes last", _calls, ["bad", "good", "bad", "bad"])
eq("resolve good one confirmed", _jobs["good"]["kind"], "ok")
_calls.clear(); _jobs["bad"]["kind"], _rep = "check", []
resolve.ask = lambda *a: (_ for _ in ()).throw(RuntimeError("HTTP 429"))
resolve.resolve({"x": dict(_jobs["bad"], id="x"), "y": dict(_jobs["bad"], id="y")}, {"x": _d, "y": _d}, {}, {"check_resolver": {"per_run": 5}}, _rep)
eq("resolve 429 stops", (_rep[0]["errors"], _rep[0]["error_types"]), (1, "HTTP 429×1"))
resolve.ask = _real_ask
os.environ["GROQ_API_KEY"] = ""
from jr.common import Pacer
_pc = Pacer()
eq("pacer key", _pc.key("https://acme.wd1.myworkdayjobs.com/x"), "myworkdayjobs.com")
_pc.throttled("https://boards-api.greenhouse.io/v1/x"); _pc.throttled("https://boards-api.greenhouse.io/v1/y")
eq("pacer doubles", _pc.gap_of("https://boards-api.greenhouse.io/"), 0.5)
for _ in range(20): _pc.ok("https://boards-api.greenhouse.io/")
eq("pacer recovers", _pc.gap_of("https://boards-api.greenhouse.io/"), 0.0)

_page = '<html><nav>Menu Home Jobs</nav><div class="job-description"><p>' + "We test software every day. " * 20 + '</p><div><ul><li>Playwright</li></ul></div></div><footer>x</footer></html>'
_bt = sources.box_text(_page)
assert "Playwright" in _bt and "Menu" not in _bt and "footer" not in _bt, _bt[:80]
eq("box_text short", sources.box_text('<div class="description">tiny</div>'), "")

# the helper's clock (its repo has no schedule): one start per slot, however often the loop asks (real clock times
# are fractional), and none when the run list shows one already started
import calendar as _cal
from unittest import mock as _mock
from jr import slack_watch as _sw
def _watch():
    w = _sw.Watch.__new__(_sw.Watch); w.gh = "x"; w.repo = "o/r"; w.mail_done = None; w.slot_done = None
    w.lock = _sw.threading.Lock(); w.send_lock = _sw.threading.Lock(); w.presses = []; w.first_press = w.last_press = 0.0
    w.parts = None; w.seen = set()
    return w
_w = _watch()
_starts = []
_w.dispatch = lambda inputs=None, workflow="quick.yml": _starts.append((workflow, inputs))
_runs = []
_resp = _mock.Mock(status_code=200); _resp.json = lambda: {"workflow_runs": _runs}
_t0 = _cal.timegm((2026, 12, 12, 22, 0, 0))
with _mock.patch.object(_sw.requests, "get", return_value=_resp), _mock.patch("builtins.print"):
    for _k in range(12): _w.mail_slot(_t0 + 0.37 + _k * 120.013)
eq("mail check once per slot", _starts, [("quick.yml", {"act": "mail"})])
# a restarted loop (fresh memory) sees the run named "mail check" and starts none
_w2 = _watch(); _w2.dispatch = _w.dispatch; _starts.clear()
_runs[:] = [{"created_at": "2026-12-12T21:47:10Z", "display_title": "mail check"}]
with _mock.patch.object(_sw.requests, "get", return_value=_resp), _mock.patch("builtins.print"):
    _w2.mail_slot(_t0 + 600)
eq("mail check not twice after a restart", _starts, [])
_runs[:] = [{"created_at": "2026-12-12T21:47:10Z", "display_title": "inbox"}]   # another quick run is no mail check
with _mock.patch.object(_sw.requests, "get", return_value=_resp), _mock.patch("builtins.print"):
    _w2.mail_done = None; _w2.mail_slot(_t0 + 600)
eq("other quick runs do not count as the mail check", _starts, [("quick.yml", {"act": "mail"})])
_runs.clear()

# health: two failed full runs in a row -> one warning in the helper's busiest channel, not repeated the same day
def _health(runs, history):
    posted = []
    w = _watch()
    def s(method, **p):
        if method == "conversations.list": return {"channels": [{"id": "C1", "is_member": True}, {"id": "C2", "is_member": True}, {"id": "C3", "is_member": False}]}
        if method == "conversations.history": return {"messages": history.get(p["channel"], [])}
        if method == "chat.postMessage": posted.append(p["channel"]); return {"ok": True}
        raise AssertionError(method)
    w._s = s
    resp = _mock.Mock(status_code=200); resp.json = lambda: {"workflow_runs": runs}
    now = _cal.timegm((2026, 12, 22, 15, 0, 0))
    with _mock.patch.object(_sw.requests, "get", return_value=resp), _mock.patch("builtins.print"):
        w.health(now); w.health(now + 60)          # the second call is inside the hour: nothing
    return posted
_now = _cal.timegm((2026, 12, 22, 15, 0, 0))
_fail = [{"created_at": "2026-12-22T14:19:00Z", "display_title": "slot run", "conclusion": "failure"},
         {"created_at": "2026-12-22T09:19:00Z", "display_title": "slack", "conclusion": "failure"},
         {"created_at": "2026-12-22T02:19:00Z", "display_title": "slot run", "conclusion": "failure"}]
_hist = {"C1": [{"ts": str(_now - 9000), "text": "review"}], "C2": [{"ts": str(_now - 90000), "text": "old"}]}
eq("two failed runs: one warning in the busiest channel", _health(_fail, _hist), ["C1"])
eq("a good run in between: no warning", _health([_fail[0], {**_fail[2], "conclusion": "success"}], _hist), [])
eq("already warned in the last 3 days: quiet", _health(_fail, {**_hist, "C2": [{"ts": str(_now - 3600), "text": ":warning: *" + _sw.ALERT_MARK + ".*"}]}), [])
eq("old failures (helper idle for days): no warning", _health([{**x, "created_at": "2026-12-19T02:19:00Z"} for x in _fail], _hist), [])

# the helper's repository is found when it is private (the only one the token sees) and also after it was made public
def _find(private, owned, with_workflows):
    w = _sw.Watch.__new__(_sw.Watch); w.gh = "x"
    def get(url, params=None, headers=None, timeout=None):
        m = _mock.Mock()
        if url.endswith("/user/repos"):
            m.json = lambda: private if (params or {}).get("visibility") == "private" else owned
        else:
            m.status_code = 200 if any(f"/repos/{n}/" in url for n in with_workflows) else 404
        return m
    with _mock.patch.object(_sw.requests, "get", side_effect=get), _mock.patch.dict(_sw.os.environ, {"GITHUB_REPOSITORY": "o/radar"}):
        try: return w._repo()
        except RuntimeError as e: return "error: " + str(e)[:40]
_owned = [{"full_name": "o/radar"}, {"full_name": "o/helper"}, {"full_name": "o/site"}, {"full_name": "o/fork", "fork": True}]
eq("helper repo: the one private repo", _find([{"full_name": "o/helper", "private": True}], _owned, []), "o/helper")
eq("helper repo: found by its workflows once public", _find([], _owned, ["o/helper", "o/radar", "o/fork"]), "o/helper")
eq("helper repo: none found is an error", _find([], _owned, [])[:6], "error:")
eq("helper repo: two candidates is an error", _find([], _owned, ["o/helper", "o/site"])[:6], "error:")

# helper run: starts 1 minute after the slot, once, as a slot run
_w.slot_done = None; _starts.clear()
_t1 = _cal.timegm((2026, 12, 13, 14, 17, 0))
with _mock.patch.object(_sw.requests, "get", return_value=_resp), _mock.patch("builtins.print"):
    _w.run_slot(_t1 + 30.5)
    eq("run waits until a minute after the slot", _starts, [])
    for _k in range(10): _w.run_slot(_t1 + 60.37 + _k * 120.013)
eq("run once per slot", _starts, [("run.yml", {"slot": "yes"})])
_w.slot_done = None; _starts.clear()
with _mock.patch.object(_sw.requests, "get", return_value=_resp), _mock.patch("builtins.print"):
    _w.run_slot(_cal.timegm((2026, 12, 13, 8, 19, 0)))
    _w.run_slot(_cal.timegm((2026, 12, 13, 20, 19, 0)))
eq("no run outside the two slots", _starts, [])
# a run already started for the slot (by hand, or before a loop restart): none started
_runs[:] = [{"created_at": "2026-12-14T02:18:00Z", "display_title": "slot run"}]
with _mock.patch.object(_sw.requests, "get", return_value=_resp), _mock.patch("builtins.print"):
    _w.run_slot(_cal.timegm((2026, 12, 14, 2, 40, 0)))
eq("run not twice", _starts, [])
# just after midnight UTC, the 14:17 slot of the day before is still the latest one (up to 4 hours)
_runs.clear(); _w.slot_done = None
with _mock.patch.object(_sw.requests, "get", return_value=_resp), _mock.patch("builtins.print"):
    _w.run_slot(_cal.timegm((2026, 12, 14, 0, 30, 0)))
eq("no run 10 hours after a slot", _starts, [])

# only what people do starts a quick run: the bot's own posts, edits and deletions do not
_w3 = _watch()
eq("first look starts nothing", _w3.changed({"C/1": "a"}), [])
_w3.remember({"C/1": "a"}); _w3.parts = {"C/1": "a"}
eq("bot posts/deletions are not actions", _w3.changed({}), [])
eq("a message coming back unchanged is not new", _w3.changed({"C/1": "a"}), [])
eq("her new reaction is new", _w3.changed({"C/1": "a", "C/2": "b"}), ["C/2"])
eq("still new until remembered (a failed check must not lose it)", _w3.changed({"C/1": "a", "C/2": "b"}), ["C/2"])
_w3.remember({"C/1": "a", "C/2": "b"})
eq("her changed reaction is new", _w3.changed({"C/1": "a2", "C/2": "b"}), ["C/1"])

# her reply in a thread is an action; the bot's own later replies in that thread are not
_w6 = _watch(); _w6.bot = "B"
_w6._s = lambda method, **p: {"messages": [{"ts": "1.0"}, {"ts": "5.0", "user": "B"}]}
_o = json.dumps([[], ["U1"], "4.0"]); _n = json.dumps([[], ["U1"], "5.0"])
eq("bot reply in her thread is not an action", _w6.bot_only("C/1.0", _o, _n), True)
_w6._s = lambda method, **p: {"messages": [{"ts": "1.0"}, {"ts": "5.0", "user": "B"}, {"ts": "6.0", "user": "U1"}]}
eq("her new reply is an action", _w6.bot_only("C/1.0", _o, json.dumps([[], ["U1"], "6.0"])), False)
eq("a new reaction is an action", _w6.bot_only("C/1.0", _o, json.dumps([["ok:U1"], ["U1"], "4.0"])), False)
# her press is kept even when someone else pressed the same job first
_w7 = _watch(); _w7.press("job:a", "OTHER", now=1); _w7.press("job:a", "U1", now=2)
eq("presses kept per presser", _w7.presses, [("job:a", "OTHER"), ("job:a", "U1")])
# a manual check/poll run does not count as the slot's run
_w8 = _watch(); _s8 = []
_w8.dispatch = lambda inputs=None, workflow="quick.yml": _s8.append(workflow)
_runs[:] = [{"created_at": "2026-12-14T02:10:00Z", "display_title": "check"}]
_busy = _mock.Mock(status_code=200); _busy.json = lambda: {"workflow_runs": _runs, "total_count": 0}
with _mock.patch.object(_sw.requests, "get", return_value=_busy), _mock.patch("builtins.print"):
    _w8.run_slot(_cal.timegm((2026, 12, 14, 2, 20, 0)))
eq("a manual check run is not the slot run", _s8, ["run.yml"])
# no mail check start while a full run is going (it reads mail itself); retried on the next tick
_busy.json = lambda: {"workflow_runs": [{"created_at": "2026-12-14T14:17:00Z", "display_title": "recheck"}]}
with _mock.patch.object(_sw.requests, "get", return_value=_busy), _mock.patch("builtins.print"):
    _w8.mail_slot(_cal.timegm((2026, 12, 14, 15, 2, 0)))
eq("a manual recheck does not hold the mail check", _s8, ["run.yml", "quick.yml"])
_s8[:] = ["run.yml"]; _w8.mail_done = None
_busy.json = lambda: {"workflow_runs": [{"created_at": "2026-12-14T14:17:00Z", "display_title": "slot run"}]}
with _mock.patch.object(_sw.requests, "get", return_value=_busy), _mock.patch("builtins.print"):
    _w8.mail_slot(_cal.timegm((2026, 12, 14, 15, 2, 0)))
eq("mail check waits for a full run", (_s8, _w8.mail_done), (["run.yml"], None))
_runs.clear()

# tick: a new action of hers waits while a full run goes, then starts one quick run; a slot failure does not block it
_w9 = _watch(); _w9.on = True; _w9.next = 0; _w9.pending = False; _w9.last_dispatch = 0.0; _s9 = []
_w9.dispatch = lambda inputs=None, workflow="quick.yml": _s9.append(workflow)
def _boom(*a, **k): raise RuntimeError("run list failed: HTTP 500")
_w9.run_slot = _boom; _w9.mail_slot = lambda: None
_views = iter([{}, {"C/1": "x"}, {"C/1": "x"}])
_w9.touched = lambda: next(_views)
_states = iter([True, False])
_w9.full_run_busy = lambda: next(_states)
with _mock.patch("builtins.print"):
    _w9.tick(); _w9.next = 0
    eq("tick: busy full run holds the start", (_w9.tick(), _s9, _w9.pending), (False, [], True))
    _w9.next = 0
    eq("tick: started after the full run", (_w9.tick(), _s9, _w9.pending), (True, ["quick.yml"], False))

# a failed thread-reply check keeps her action for the next tick
_w10 = _watch(); _w10.on = True; _w10.next = 0; _w10.pending = False; _w10.last_dispatch = 0.0; _s10 = []
_w10.dispatch = lambda inputs=None, workflow="quick.yml": _s10.append(workflow)
_w10.run_slot = _w10.mail_slot = lambda: None; _w10.full_run_busy = lambda: False
_o1 = json.dumps([[], ["U1"], "4.0"]); _n1 = json.dumps([[], ["U1"], "6.0"])
_v10 = iter([{"C/1.0": _o1}, {"C/1.0": _n1}, {"C/1.0": _n1}])
_w10.touched = lambda: next(_v10)
_calls10 = []
def _bo(k, o, n):
    _calls10.append(1)
    if len(_calls10) == 1: raise RuntimeError("slack conversations.replies: ratelimited")
    return False
_w10.bot_only = _bo
with _mock.patch("builtins.print"):
    _w10.tick(); _w10.next = 0; _w10.tick(); _w10.next = 0
    eq("reply kept after a failed check", (_w10.tick(), _s10), (True, ["quick.yml"]))

# Atla presses close together go out as one run per presser, ids one per line
_w4 = _watch(); _sent = []
_w4.dispatch = lambda inputs=None, workflow="quick.yml": _sent.append(inputs)
with _mock.patch("builtins.print"):
    _w4.press("job:a", "U1", now=1000); _w4.press("job:b", "U1", now=1010); _w4.press("job:a", "U1", now=1012)
    eq("presses wait for a quiet moment", _w4.flush_presses(now=1030), 0)
    eq("then go out together", _w4.flush_presses(now=1060), 1)
eq("one run, both ids", _sent, [{"job": "job:a\njob:b", "act": "ds_skip", "user": "U1"}])
_sent.clear()
with _mock.patch("builtins.print"):
    for _k in range(30): _w4.press(f"job:{_k:03d}:" + "x" * 60, "U1", now=2000 + _k * 30)   # one every 30 s
    _w4.flush_presses(now=2000 + 29 * 30)                       # first press 3+ minutes ago: sent anyway
eq("a long row is split under 900 characters", (len(_sent) >= 2, all(len(x["job"]) <= 900 for x in _sent),
   sum(len(x["job"].split("\n")) for x in _sent)), (True, True, 30))
# a failed start keeps the presses for the next flush
_w5 = _watch(); _calls = []
def _fail(inputs=None, workflow="quick.yml"):
    _calls.append(inputs)
    if len(_calls) == 1: raise RuntimeError("dispatch failed: HTTP 500")
_w5.dispatch = _fail
with _mock.patch("builtins.print"):
    _w5.press("job:z", "U1", now=100); _w5.flush_presses(now=200); _w5.flush_presses(now=300)
eq("retry after a failed start", [c["job"] for c in _calls], ["job:z", "job:z"])

# ---- review 7 (2026-12-26) ----
_R = ["Requirements:"]
# J1: a non-breaking space is a space
eq("nbsp place", F.classify([("Work\xa0at Home, Connecticut, United States", "")], None, "SDET")[0], "ok")
eq("nbsp tidy", sources.cand("x", "b", "1", "QA\xa0Engineer", "Acme", [("Remote -\xa0United\xa0States", "")], "u")["locs"], [("Remote - United States", "")])
# J3: a blank place is judged on the posting's own words
_us = "This is a fully remote role. Candidates must be located in the United States."
eq("blank place, plain remote US text", F.classify([("", "")], None, "QA Engineer", _us)[0], "ok")
eq("blank place, generic words", F.classify([("Multiple Locations", "")], None, "QA Engineer", _us)[0], "ok")
eq("blank place, no text", F.classify([("", "")], None, "QA Engineer", "")[0], "drop")
eq("blank place, abroad text", F.classify([("", "")], None, "QA Engineer", "This is a fully remote role. Job Location: Bangalore. US clients.")[0], "drop")
# J5: a closed posting is remembered by itself
eq("closed key by requisition", radar.closed_key("QA Engineer", "Acme", "https://acme.wd1.myworkdayjobs.com/Careers/job/Boston/QA-Engineer_R100"), "k:workday|acme|r100")
eq("closed key by place", radar.closed_key("QA Engineer", "Acme Inc", "https://boards.greenhouse.io/acme/jobs/1", "Boston, MA (+2 more)"), "qaengineer|acme|bostonma")
# J7 / J15 / J18: clearance wordings
for _t in ("Ability to attain a Secret clearance", "Must qualify for a Secret clearance", "An active Secret clearance is helpful.",
           "A current security clearance is an asset", "An active clearance is not a requirement",
           "Secret clearance is required for this position; the company will sponsor your clearance",
           "We work with customers who hold security clearances", "Candidates with an active clearance are encouraged to apply"):
    eq("no clearance asked: " + _t, F.clearance("QA Engineer", _R + ["• " + _t]), False)
for _t in ("Must have active DoD Secret", "Active Secret required", "Must be cleared at the Secret level", "Active TS with SCI eligibility",
           "Must be eligible for SCI and hold an active Top Secret clearance", "Active Secret clearance required"):
    eq("clearance asked: " + _t, F.clearance("QA Engineer", _R + ["• " + _t]), True)
for _t in ("QA Engineer (No Clearance Required)", "SDET, Secret Manager", "QA Analyst, Victoria's Secret Digital", "Test Engineer, Poly Studio"):
    eq("title asks no clearance: " + _t, F.clearance(_t, []), False)
for _t in ("QA Engineer - Secret Clearance", "Software Tester (Secret)", "Test Engineer, TS/SCI with Poly"):
    eq("title asks clearance: " + _t, F.clearance(_t, []), True)
eq("cannot sponsor", F.clearance("QA", _R + ["• Requires an existing Secret clearance; we cannot sponsor clearances"]), True)
eq("obtain and maintain", F.clearance("QA", _R + ["• Upon hire, you will be required to obtain and maintain an active Secret clearance"]), False)
eq("degree (preferred)", (F.degree(_R + ["• Education: Bachelor's degree (preferred)"]), F.degree(_R + ["• Bachelor's (Preferred)"])), ("alt", "alt"))
# J8: software words are not factory words
_sw_text = ("You will write test cases and regression suites in Python for our web application. " * 8)
for _t in ("You are a strong collaborator.", "You will maintain our test harness.", "We use pytest test fixtures.", "Rater calibration sessions.",
           "Our pharmacy customers.", "A battery of regression tests."):
    eq("still software: " + _t, sum(bool(p.search(_t)) for p in F.NONSW), 0)
for _t in ("wire harness assembly", "laboratory equipment", "pharmaceutical batch", "battery pack testing", "equipment calibration"):
    eq("still not software: " + _t, sum(bool(p.search(_t)) for p in F.NONSW) >= 1, True)
# J11 / J24: the degree and a wish about something else
for _t in ("Bachelor's degree in Computer Science or Engineering with experience in software testing",
           "Bachelor's degree in Computer Science, ISTQB certification preferred",
           "Bachelor's degree in Computer Science and ideally 3 years of QA experience",
           "Bachelor's degree in CS, 3+ years experience in testing, experience with Jira preferred",
           "Bachelor's degree in Computer Science, Information Technology, or related ●5-7 years of experience in Software Testing",
           "BSc in Mathematics", "Graduation from an accredited four-year college or university"):
    eq("degree required: " + _t, F.degree(_R + ["• " + _t]), "required")
for _t in ("Bachelor's degree in Computer Science preferred", "Bachelor's degree preferred", "Preferred: Bachelor's degree in Computer Science",
           "Bachelor's degree or equivalent experience", "Bachelor's degree is a plus", "Ideally a Bachelor's degree in a technical field",
           "Bachelor's degree or 4 years of experience"):
    eq("degree not required: " + _t, F.degree(_R + ["• " + _t]), "alt")
eq("required education after preferred", F.degree(["Requirements", "• 5 years of QA experience", "Preferred Skills", "• Playwright", "Required Education", "• Bachelor's degree in Computer Science"]), "required")
eq("ideal candidate heading", F.degree(["The ideal candidate will have:", "• Bachelor's degree in Computer Science"]), "required")
# J12 / J13: the description puts the work abroad
eq("check + location abroad", F.classify([("Remote", "")], True, "Quality Analyst", "Job Location: Bangalore (Remote) Shift Time : 11 AM- 8 PM IST")[0], "drop")
eq("check + candidates abroad", F.classify([("Remote", "")], True, "QA", "Fully remote and seeking candidates from Argentina, Chile, Colombia and Peru.")[0], "drop")
eq("check stays", F.classify([("Remote", "")], True, "QA", "Our studio is based in Hamburg, Germany. You will test our games.")[0], "check")
eq("remote from LATAM", F.abroad_desc("You will work with dev teams. 100% remote from LATAM. We offer"), True)
eq("remote in the US", F.abroad_desc("This role is remote in the United States."), False)
# J14 / J20: titles
eq("red team tester", T.qa("Red Team Tester"), False)
eq("ai red team stays", T.ok("AI Red Team Tester"), True)
for _t in ("Software Test Developer, Payroll Platform", "Test Specialist - Tax Software", "Quality Analyst (Medical Software)"):
    eq("qa title: " + _t, T.ok(_t), True)
# J16 / J17 / J22: places
for _t in ("Hamburg, DE", "Noida, IN", "Edmonton, CA", "Haifa, IL", "Cali, CO", "Jakarta, ID"):
    eq("abroad: " + _t, (F.classify([(_t, "")], None, "QA", "", True)[0], F.classify([(_t, "")], True, "QA", "", True)[0]), ("drop", "drop"))
for _t in ("Wilmington, DE", "Indianapolis, IN", "San Diego, CA", "Chicago, IL", "Denver, CO"):
    eq("US city: " + _t, F.classify([(_t, "")], None, "QA", "", True)[0], "move")
eq("international in title", F.classify([("Remote", "")], True, "QA Engineer, International Payments", "This role is remote within the United States.")[0], "ok")
for _c in ("U.S.A", "USA / Canada", "United States; Canada", "North America", "US & Canada"):
    eq("country field: " + _c, F.classify([("Remote - US", _c)], True, "QA")[0], "ok")
eq("country field abroad", F.classify([("Remote", "Canada")], True, "QA")[0], "drop")
# J2: Lever's country belongs to the first place
class _Rsp:
    def __init__(s, d): s.d = d
    def json(s): return s.d
_keep = sources.http
sources.http = lambda url, **kw: _Rsp([{"id": "1", "text": "QA Engineer", "country": "CA", "categories": {"allLocations": ["Toronto, ON", "Remote - United States"]},
                                        "workplaceType": "remote", "hostedUrl": "https://jobs.lever.co/acme/1", "createdAt": 1766000000000, "descriptionPlain": "x"}])
try:
    _lv = sources.lever("acme")
    _lv = _lv[0] if isinstance(_lv, tuple) else _lv
    eq("lever country on first place only", _lv[0]["locs"], [("Toronto, ON", "CA"), ("Remote - United States", "")])
finally:
    sources.http = _keep
# J4: Workday reads on past the first page
_all = [{"title": f"Inspector {i}", "externalPath": f"/job/P/I_{i}", "postedOn": "Posted Today"} for i in range(45)]
_all[30] = {"title": "Senior QA Automation Engineer", "externalPath": "/job/Remote-USA/Senior-QA-Automation-Engineer_R1", "postedOn": "Posted Today", "locationsText": "Remote - USA"}
_asked = []
def _wd(url, method="GET", json=None, **kw):
    _asked.append(json["offset"]); return _Rsp({"total": len(_all) if json["offset"] == 0 else 0, "jobPostings": _all[json["offset"]:json["offset"] + json["limit"]]})
sources.http = _wd
try:
    _cs = sources.workday("bigco|wd12|External", ["QA"], T.ok)
    _cs = _cs[0] if isinstance(_cs, tuple) else _cs
    eq("workday page 2 read", ([c["title"] for c in _cs], _asked), (["Senior QA Automation Engineer"], [0, 20, 40]))
finally:
    sources.http = _keep
# J21: a posting whose own page still shows it is not closed
sources.http = lambda url, **kw: type("R", (), {"text": "<h1>Quality Assurance Engineer</h1> Apply now"})()
try:
    eq("page shows the posting", sources.page_open("https://x/1", "Quality Assurance Engineer"), True)
    eq("page shows something else", sources.page_open("https://x/1", "Senior SDET"), None)
finally:
    sources.http = _keep
# J23: what happened between two processes is seen by the next one
import os as _os
_a = _sw0.Watch.__new__(_sw0.Watch); _a.slack, _a.parts, _a.seen = "xoxb-test", None, set()
_n1 = {"C1/1.0": json.dumps([["+1"], [], ""])}
eq("first process, no note yet", _a.changed(_n1), [])
_a.parts = _n1; _a.remember(_n1)
_b = _sw0.Watch.__new__(_sw0.Watch); _b.slack, _b.parts, _b.seen = "xoxb-test", None, set()
_n2 = dict(_n1); _n2["C1/2.0"] = json.dumps([["eyes"], [], ""])
eq("next process sees the gap", _b.changed(_n2), ["C1/2.0"])
eq("the note holds no ids", "C1" in _sw0.MARKS.read_text(), False)

# ---- eighth review ----
_d0 = "We are hiring a QA Automation Engineer. %s Selenium, Java, TestNG."
for _s in ("This is a remote role for candidates based in India working in the US shift.", "Willing to work in the US timings (6:30 PM to 3:30 AM IST).",
           "Should be flexible to work in the US time zone (EST).", "Experience working in the US healthcare domain.", "You will support clients located in the United States."):
    eq("F1 US hours or clients are not a US home: " + _s, F.classify([("Remote", "")], None, "QA Automation Engineer", _d0 % _s, True)[0] in ("check", "drop"), True)
eq("F1 a real US home still counts", F.us_desc(_d0 % "This role is remote within the United States."), True)
_gd = "Type of Requisition: Regular Clearance Level Must Currently Possess: %s Clearance Level Must Be Able to Obtain: %s Public Trust/Other Required: NACI (T1)"
eq("F3 header, none held", F.clearance("Test Engineer", [_gd % ("None", "None")]), False)
eq("F3 header, held Secret", F.clearance("Test Engineer", [_gd % ("Secret", "Top Secret/SCI")]), True)
eq("F3 header, held and nothing to obtain", F.clearance("Test Engineer", [_gd % ("Secret", "None")]), True)
eq("F6 Q clearance", F.clearance("Test Engineer", ["• Active Q clearance required."]), True)
for _l in ("• Ability to obtain a U.S. Secret clearance.", "• Must be eligible to obtain a U.S. Top Secret clearance.", "• Active Secret clearance (preferred)",
           "• Active Secret clearance, preferred", "• Must have an active Secret clearance or be able to obtain one.", "• An active security clearance isn't required for this role.",
           "• Must be willing to go through the Secret clearance process.", "• Ability to be cleared at the Secret level."):
    eq("F4-F6 no held clearance asked: " + _l, F.clearance("QA Engineer", [_l]), False)
eq("F6 heading form, only obtain", F.clearance("QA Engineer", ["Clearance:", "• Secret (ability to obtain)"]), False)
eq("F5 held one still drops", F.clearance("QA Engineer", ["• Must have an active Secret clearance."]), True)
for _l in ("• Bachelor's degree in Engineering, Computer Science, or related discipline, ISTQB a plus", "• Bachelor's degree in Computer Science, healthcare experience a plus",
           "• Bachelor's degree in Computer Science, fintech background preferred", "• Bachelor's degree is required. Equivalent experience will not be considered."):
    eq("F7 degree asked: " + _l, F.degree(["Requirements:", _l]), "required")
for _h, _l in (("Responsibilities:", "• Verify that degree requirements display correctly in the student portal."), ("Responsibilities:", "• Validate degree-audit and transcript features."),
               ("What you'll do:", "• Test features that help students track progress toward their degree.")):
    eq("F8 a duty about degrees is not a demand: " + _l, F.degree([_h, _l]), "none")
eq("F8 education and experience together", F.degree(["Requirements:", "• Bachelor's degree or a combination of education and experience."]), "alt")
from jr import resolve as _rs
_tx = "Senior QA Engineer\nWe build scheduling software for clinics.\nThis is a fully remote position open to candidates across North America.\n• 5+ years of test automation"
eq("F13 a no without a reason in its quote", _rs.verify({"us_remote": "no", "quote": "We build scheduling software for clinics."}, _tx), "unclear")
eq("F13 a no with a remote quote", _rs.verify({"us_remote": "no", "quote": "This is a fully remote position open to candidates across North America."}, _tx), "unclear")
_tx2 = _tx + "\nThis role is hybrid: three days a week in our Denver office."
eq("F13 a no that shows the office", _rs.verify({"us_remote": "no", "quote": "This role is hybrid: three days a week in our Denver office."}, _tx2), "no")
for _f, _s, _t in (("jane@acme.example", "Acme QA role", "Hi, thank you for your application. When would be a good time to connect this week?"),
                   ("jane@acme.example", "Quick question about your application", "Hi, are you still looking? If so, I'd like to hop on a call tomorrow."),
                   ("jane@acme.example", "Acme QA role - phone call", "Hi, I'd like to discuss the role with you over the phone. What's the best number to reach you?"),
                   ("talent@acme.example", "Acme application", "We would like to proceed with your application. Please reply with your earliest start date and salary expectations."),
                   ("talent@acme.example", "Your Acme application: action required", "Please complete the attached questionnaire so we can continue processing your application."),
                   ("notifications@smartrecruiters.com", "Message from Acme", "Jane from Acme sent you a message: Hi, are you open to a conversation about the QA position? Let me know a time."),
                   ("hr@acme.example", "Thank you for applying to Acme", "Thank you for applying to Acme. We'd like to learn more: please record a short video introduction using the link below.")):
    eq("F16 recruiter mail: " + _s, _hot(_f, _s, _t), True)
eq("F16 a plain receipt stays quiet", _hot("hr@acme.example", "Thank you for applying to Acme", "Thank you for applying to Acme. We have received your application and will review it."), False)
_fin = "You will run the capital planning program of the bank and present results to the board. " * 6 + "You use AI tools and generative AI prompts daily. "
eq("F11 finance text with one AI line", F.software_role(False, _fin + "You will build the models, run the tests, and set the stress-testing calendar."), False)
eq("F11 software testing without a tool name", F.software_role(False, _fin + "You do exploratory testing of our mobile app, test new releases and report what testers find in the software."), True)
# F18: a board longer than what was read closes nothing
class _SR:
    def __init__(self, off): self.off = off
    def json(self): return {"totalFound": 9000, "content": [{"id": str(self.off + i), "name": "Accountant", "location": {"city": "Austin", "region": "TX", "country": "us"}, "releasedDate": iso(NOW)} for i in range(100)]}
import re as _re
sources.http = lambda url, **kw: _SR(int((_re.search(r"offset=(\d+)", url) or [0, 0])[1]))
try:
    eq("F18 long board gives no open list", sources.smartrecruiters("bigco")[1], None)
finally:
    sources.http = _keep
# F15: only an older run counts as "already looping"
eq("F15 loop counts older runs only", "select(.id < $GITHUB_RUN_ID)" in (pathlib.Path(__file__).parent.parent / "scripts" / "loop.sh").read_text(), True)
# F14: the Slack look reads to the end of its days
import inspect as _insp
eq("F14 slack pages", _insp.signature(_sw0.Watch._history).parameters["pages"].default >= 30, True)

print("FAILED:\n  " + "\n  ".join(fails) if fails else "offline tests ok")
sys.exit(1 if fails else 0)
