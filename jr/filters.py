"""Title, location, degree, requirements and salary rules. Pure functions, no network."""
import re

# ---------- location ----------
STATES = ("alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|georgia|hawaii|idaho|illinois|"
          "indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|"
          "montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|"
          "oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|"
          "west virginia|wisconsin|wyoming|district of columbia")
ST2 = "A[LKZR]|C[AOT]|DE|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY]|DC"
US_RE = re.compile(r"\b(usa|u\.s\.a?\.?|united states|any state|nationwide|us[- ]based|us only|us states|north america|"
                   r"conus|lower 48|contiguous|continental us|midwest|southeast|southwest|northeast|northwest|"
                   r"(east|west) coast|(eastern|central|mountain|pacific) (standard )?time( zone)?|"
                   r"new york city|nyc|san francisco|bay area|los angeles|chicago|boston|seattle|austin|denver|atlanta|dallas|houston|miami|"
                   r"philadelphia|phoenix|san diego|san jose|minneapolis|detroit|nashville|salt lake city|pittsburgh|" + STATES + r")\b|\bUS\b|\bU\.S\b|"
                   r"(?-i:\b(?:EST|EDT|CST|CDT|MST|MDT|PST|PDT)\b)|(?-i:\b[Rr]emote\s*[-–(,]\s*(?:ET|CT|MT|PT)\b)", re.I)
AMBIG = {"DE", "IN", "CA", "CO", "AR", "IL", "ID", "MA", "PA", "ME", "AL", "GA", "SC", "MD", "MT", "NE", "TN"}   # also country codes
_CITY_ST = re.compile(r"([A-Za-z.]+)\s*,\s*(" + ST2 + r")\b")
_REM_W = r"(?i:remote(?:\s+worker)?|virtual|wfh|wah|work(?:ing)?\s+(?:from|at)\s+home|home\s+office|telecommute|telework\w*|home[- ]based)"
_REM_ST = re.compile(_REM_W + r"\s*(?:,|-|–|/|\(|:|\||;|\s|\s(?i:in)\s|\s*[-–]\s*(?i:must\s+(?:live|reside|be(?:\s+located)?)\s+in)\s)\s*(" + ST2 + r")\b|"
                     r"\b(" + ST2 + r")\s*(?:,|-|–|/|\s)\s*" + _REM_W + r"\b")
_ST_ONLY = re.compile(r"^\s*(" + ST2 + r")\s*$")
_ST_US = re.compile(r"\b(?:" + ST2 + r")\s*,\s*(?:US|USA)\b")
_ST_LIST = re.compile(r",\s*(?:" + ST2 + r"),\s*(?:" + ST2 + r")(?:,|\s|$)")     # "Remote - AZ, FL, GA, NC, TX": states, not "City, KA, IN"
_3PART = re.compile(r",\s*(?!US,)[A-Z]{2},\s*([A-Z]{2})(?:,|\s|$)")
FOREIGN_CODE = re.compile(r"\b(MX|SG|GB|BR|PH|TR|JP|KR|CN|AU|NZ|IE|NL|PL|ES|FR|IT|SE|CH|AT|BE|PT|RO|UA|ZA|AE|TH|VN|MY|HK|TW|THB|EUR)\b")
# Raleigh area = the Triangle and the towns around it; any commute is fine (onsite and hybrid included).
# Town names that also exist in other states count only when NC is named next to them.
RALEIGH = re.compile(r"\b(raleigh|durham|cary|morrisville|chapel hill|carrboro|research triangle|rtp|apex|wake forest|holly springs|garner|"
                     r"fuquay[- ]varina|knightdale|rolesville|mebane|wake county|"
                     r"(clayton|smithfield|hillsborough|wendell|youngsville|zebulon|pittsboro)\W{1,3}(nc|north carolina))\b", re.I)
NOT_RALEIGH = re.compile(r"\b(county durham|durham,? (uk|england|on|ontario|nh)|darlington)\b", re.I)
REMOTE = re.compile(r"\b(remote|work(ing)? (from|at) home|wfh|telecommut\w*|telework\w*|virtual|home[- ]based|anywhere|distributed)\b|(?-i:\bWAH\b)", re.I)
NOT_REMOTE = re.compile(r"\b(no remote|not (a )?remote|non[- ]remote|on[- ]?site only|100% on[- ]?site|remote (not|is not) (available|an option))\b", re.I)
FOREIGN = re.compile(
    r"\b(coimbatore|florian[oó]polis|milano|panaji|trento|chennai|canada|uk|u\.k\.|united kingdom|england|scotland|europe|emea|apac|latam|eu|india|germany|deutschland|france|spain|ireland|"
    r"poland|brazil|brasil|mexico|méxico|australia|japan|singapore|israel|netherlands|portugal|argentina|colombia|philippines|"
    r"romania|serbia|ukraine|turkey|türkiye|italy|sweden|denmark|norway|finland|hungary|czech|bulgaria|greece|macedonia|armenia|"
    r"peru|chile|costa rica|vietnam|china|korea|pakistan|egypt|nigeria|kenya|south africa|uae|dubai|malaysia|indonesia|thailand|"
    r"taiwan|new zealand|switzerland|austria|belgium|lithuania|latvia|estonia|croatia|slovakia|slovenia|puerto rico|international|"
    r"british columbia|ontario|quebec|alberta|london|berlin|munich|münchen|paris|dublin|toronto|vancouver|montreal|bangalore|"
    r"tbilisi|tijuana|bengaluru|hyderabad|pune|chennai|mumbai|delhi|tokyo|sydney|melbourne|amsterdam|prague|warsaw|krakow|kraków|lisbon|madrid|"
    r"barcelona|bogot[aá]|medell[ií]n|buenos aires|s[aã]o paulo|manila|kyiv|cairo|tel aviv|guadalajara|ciudad de m[eé]xico|"
    r"cet|cest|gmt|martinique|m/w/d|m/f/d)\b", re.I)
US_NAMES = {"us", "usa", "united states", "united states of america", "u.s.", "u.s.a."}
STRONG_REMOTE_DESC = re.compile(
    r"\b(fully remote|100% remote|remote[- ]first|this (is a|role is|position is)( \w+){0,2} remote|remote (role|position|opportunity)|"
    r"work remotely from anywhere in the (us|u\.s\.|united states)|work location:? remote|(position|role|job) is (fully |100% )?remote|"
    r"you will work from home|100% telework)\b", re.I)


def strong_remote(text):
    """The description itself says the job is remote, and does not say "not remote" or "hybrid remote" in those words."""
    for m in STRONG_REMOTE_DESC.finditer(text or ""):
        # the same sentence only: "This is a fully remote role. Not eligible for relocation." is remote
        before = re.split(r"[.!?]\s", text[max(0, m.start() - 12):m.start()])[-1]
        after = re.split(r"[.!?]\s", text[m.end():m.end() + 12])[0]
        if not re.search(r"(?i)\b(not|non|no|isn't|hybrid)\b", before + " " + m.group(0) + " " + after):
            return True
    return False


_US_NEG = re.compile(r"(?i)\b(cannot|can't|can not|not|unable|outside( of)?|except|excluding|other than)\b")
HYBRID_DESC = re.compile(r"(?i)\bhybrid\b[^.]{0,60}\b(office|on[- ]?site|days?)\b|\b(\d|one|two|three|four|five) days? (a|per|each) week (in|at|on)[- ]?(the |our )?(office|site)\b|"
                         r"\bdays? (a|per) week in (the|our) [a-z ]{0,20}office\b|\bin[- ]office (\d|one|two|three|four) days\b")


def us_desc(text):
    """The description names the US as the place to work from; "we cannot hire in the United States" does not count."""
    for m in US_DESC.finditer(text or ""):
        # "working in the US shift / timings / time zone / healthcare domain", "clients located in the United States":
        # hours, customers or a line of business, not where she would sit
        if _US_AFTER.match(text[m.end():m.end() + 40]) or _US_WHO.search(text[max(0, m.start() - 40):m.start()]):
            continue
        if not _US_NEG.search(text[max(0, m.start() - 50):m.start()]) and \
                not re.search(r"(?i)^[^.!?]{0,30}\b(not eligible|ineligible|not (be )?considered|cannot|can't|not accepted|excluded)\b", text[m.end():m.end() + 60]):
            return True
    return False
_US_AFTER = re.compile(r"(?i)[\s,-]*(?:\(?(?:east|west|eastern|central|pacific|mountain|est|edt|cst|pst|et|pt)\)?[\s-]*)?(shifts?|timings?|time[- ]?zones?|hours|business hours|working hours|"
                       r"healthcare|health care|market|domain|mortgage|banking|insurance|tax|payroll|clients?|customers?|regulat\w+|compliance|gaap|accounting|retail|pharma\w*)\b")
_US_WHO = re.compile(r"(?i)\b(clients?|customers?|stakeholders?|teams?|counterparts?|offices?|headquarter\w*|company|users?|partners?|vendors?|accounts?)\s+(?:are |is |who are |that are )?$")
US_DESC = re.compile(
    r"(?i)\b((anywhere|located|based|resid\w+|live|living|candidates?|applicants?|remote(ly)?|work(ing)?) (with)?in the (contiguous |continental |lower 48 )?"
    r"(united states|u\.s\.a?\.?|usa?\b)|(authorized|eligible|eligibility|authorization) to work in the (united states|u\.s\.a?\.?|usa?\b)|"
    r"(u\.s\.|us|usa)[- ]based (candidates?|applicants?|remote|only)|remote \(?(us|usa|u\.s\.|united states)\b)")
_GENERIC = re.compile(r"(?i)remote|work(?:ing)? (?:from|at) home|wfh|\bwah\b|telework\w*|multiple|flexible|various|opportunit\w+|\bfirst\b|\bjobs?\b|\bteam\b|employees?|\bstaff\b|\boffice\b|\bhq\b|headquarters|corporate|\bhome\b|online|contract\w*|part[- ]?time|national|domestic|all states|see (?:job )?description|\bopen\b|\btbd\b|virtual|anywhere|fully|telecommut\w*|home[- ]?based|home office|eligible|optional|friendly|any location|100%|worldwide|global|worker|role|work|position|n/?a|full[- ]?time|only|based|locations?|not specified|unavailable|americas|amer\b")
# a title is not a place: "Virtual Reality QA" and "Distributed Systems Test Engineer" are not remote jobs
REMOTE_TITLE = re.compile(r"\b(remote|work from home|wfh|telecommut\w*|home[- ]based)\b", re.I)
# the place itself says the job is tied to an office, whatever the career system's remote flag says
OFFICE = re.compile(r"\b(hybrid|on[- ]?site|in[- ]office|in[- ]person)\b", re.I)


_TITLE_US = re.compile(r"\b(?:US|USA|U\.S\.?|United States)\b")


def is_raleigh(t):
    """A Raleigh-area town, unless the text itself puts it in another state ("Cary, IL", "Durham, New Hampshire")."""
    if NOT_RALEIGH.search(t):
        return False
    for m in RALEIGH.finditer(t):
        if re.match(r"\s+(street|st\b|road|rd\b|avenue|ave\b|drive|dr\b|boulevard|blvd|lane|university|college|parkway|pkwy|way\b)", t[m.end():], re.I):
            continue
        after = re.match(r"\s*,\s*(?:(" + ST2 + r")\b|((?i:" + STATES + r"))\b)", t[m.end():])      # "Raleigh, In Office" names no state
        if not after or (after.group(1) or "").upper() == "NC" or (after.group(2) or "").lower() == "north carolina":
            return True
    return False


# a US word that describes hours or customers, not the place: "India (US hours)", "QA Engineer - US Shift"
_US_HOURS = re.compile(r"(?i)(?:\bU\.S\.?|\b(?:US|USA|american|eastern|central|pacific|mountain|EST|EDT|CST|CDT|MST|MDT|PST|PDT|ET|PT|CT)\b)[\s-]*"
                       r"(?:based\s+)?(?:working\s+|business\s+|standard\s+)?(?:hours?|shifts?|time(?:\s*zones?)?|timings?|clients?|customers?|market|accounts?|overlap|projects?)\b|"
                       r"(?-i:\b(?:EST|EDT|CST|CDT|MST|MDT|PST|PDT)\b)")
# places abroad whose name holds a US name
_ABROAD = re.compile(r"(?i)\bsan jos[eé]\s*,?\s*(?:costa rica|cr\b)|\bbaja california\b|\b(?:tbilisi|batumi|kutaisi)\s*,?\s*georgia\b|\bgeorgia\s*\((?:country|ge)\)|"
                     r"\bnew south wales\b|\bwestern australia\b|\bperth\s*,\s*WA\b|\b(?:madurai|chennai|coimbatore)\s*,\s*TN\b|\bjoinville\s*,\s*SC\b|"
                     # "City, XX" where XX is the country and also a US state code
                     r"\b(?:hamburg|frankfurt|cologne|k[oö]ln|stuttgart|d[uü]sseldorf|leipzig|dresden|nuremberg|n[uü]rnberg|hannover|bremen|essen|dortmund|bonn|karlsruhe|mannheim|"
                     r"heidelberg|darmstadt|walldorf|potsdam|aachen|m[uü]nster|regensburg|erlangen)\s*,\s*DE\b|"
                     r"\b(?:noida|gurgaon|gurugram|kolkata|ahmedabad|jaipur|kochi|cochin|indore|chandigarh|mohali|thiruvananthapuram|trivandrum|nagpur|lucknow|surat|vadodara|"
                     r"bhubaneswar|visakhapatnam|mysore|mysuru|thane|secunderabad|madurai|mangalore|mangaluru|vijayawada|kanpur)\s*,\s*IN\b|"
                     r"\b(?:edmonton|winnipeg|halifax|kitchener|saskatoon|regina|markham|burnaby|surrey|laval|gatineau|kelowna|fredericton|moncton|oakville|brampton|"
                     r"richmond hill|quebec city|qu[eé]bec)\s*,\s*CA\b|"
                     r"\b(?:haifa|herzliya|jerusalem|ra'?anana|petah tikva|netanya|be'?er sheva|ramat gan|rehovot|yokneam|hod hasharon|kfar saba)\s*,\s*IL\b|"
                     r"\b(?:cali|barranquilla|cartagena|bucaramanga|pereira|manizales)\s*,\s*CO\b|\b(?:rosario|c[oó]rdoba|mendoza|la plata|mar del plata)\s*,\s*AR\b|"
                     r"\b(?:jakarta|bandung|surabaya|bali|yogyakarta|medan)\s*,\s*ID\b|\b(?:casablanca|rabat|marrakech|marrakesh|tangier|fez)\s*,\s*MA\b|"
                     r"\b(?:valletta|sliema|st\.? julian'?s)\s*,\s*MT\b|\b(?:tunis|sfax|sousse)\s*,\s*TN\b|\bchi[sș]in[aă]u\s*,\s*MD\b|\btirana\s*,\s*AL\b|"
                     r"\blibreville\s*,\s*GA\b|\bpodgorica\s*,\s*ME\b|\bniamey\s*,\s*NE\b|\bciudad de panam[aá]\s*,\s*PA\b")
# US towns whose name is also a place abroad
_US_TWIN = re.compile(r"(?i)(?:^|[;|/]\s*)(?:dublin|ontario|melbourne|paris|athens|london|berlin|delhi|manila|warsaw|lisbon|madrid|amsterdam|toronto|sydney)\s*,\s*"
                      r"(?:CA|California|OH|Ohio|GA|FL|Florida|TX|Texas|KY|Kentucky|NY|New York|IN|Indiana|IL|Illinois|WI|ME|TN|AR|ID)\b(?!\s*,)")


_NOT_PLACE = {"international", "gmt", "cet", "cest", "eu", "m/w/d", "m/f/d"}


def foreign_title(title):
    """A country or city abroad in the title. "QA Engineer, International Payments" names none."""
    return any(m.group(0).lower() not in _NOT_PLACE for m in FOREIGN.finditer(title or ""))


# the posting's own text puts the work abroad: "Job Location: Bangalore (Remote)", "seeking candidates from Argentina, Chile ...",
# "Shift Timing - 9 AM to 6 PM IST"
_ABROAD_LEAD = re.compile(r"(?i)\b(?:job |work )?location\s*[:\-–]\s*|\bcandidates?\s+(?:must be\s+|should be\s+)?(?:from|in|based in|located in|residing in|living in)\s+|"
                          r"\bremote\s+(?:from|in|within|across)\s+|"
                          # the applicant, not the company: "our studio is based in Hamburg" says nothing about the work
                          r"\b(?:you|candidates?|applicants?)\s+(?:must\s+|should\s+|need to\s+|will\s+)?(?:be\s+)?(?:based|located|reside|residing|live|living)\s+in\s+")
_SHIFT_ABROAD = re.compile(r"(?i)\b(?:shift|timings?|working hours|work hours)\b[^.;]{0,40}\d{1,2}(?::\d\d)?\s*(?:am|pm)?\s*(?:-|–|to)\s*\d{1,2}(?::\d\d)?\s*(?:am|pm)?\s*\(?(?-i:IST|CET|CEST|GMT|BST|SGT|AEST)\b|"
                           r"\b\d{1,2}(?::\d\d)?\s*(?:am|pm)\s*(?:-|–|to)\s*\d{1,2}(?::\d\d)?\s*(?:am|pm)\s*\(?(?-i:IST|CET|CEST|SGT|AEST)\b")


def abroad_desc(text):
    """The description names a place abroad as where the work or the applicant is, and no US place beside it."""
    text = text or ""
    for m in _ABROAD_LEAD.finditer(text):
        seg = re.split(r"[.;!?]\s|\s{2,}", text[m.end():m.end() + 80])[0]
        if foreign_title(seg) and not US_RE.search(_US_HOURS.sub(" ", seg)) and not _US_TWIN.search(seg):
            return True
    return bool(_SHIFT_ABROAD.search(text))


def us_evidence(t):
    if US_RE.search(t) or _ST_US.search(t):
        return True
    for m in _CITY_ST.finditer(t):
        if m.group(2) not in AMBIG:
            return True
        # "Berlin, DE", "Bangalore, IN", "Toronto, CA": the code is a country here
        if m.group(1).lower() not in ("remote", "virtual", "hybrid", "wfh", "telework") and not FOREIGN.search(t):
            return True
    return any((m.group(1) or m.group(2)) not in AMBIG for m in _REM_ST.finditer(t))


def _one(text, country, remote_flag, title):
    """Classify one location. Returns 'ok' | 'raleigh' | 'check' | 'uscity' | 'usonly' | 'drop'."""
    t = (text or "").strip()
    title = title or ""
    c = (country or "").strip().lower()
    # "USA / Canada", "U.S.A", "North America": a country field that names the US among others is not foreign
    is_us_c = c in US_NAMES or bool(re.search(r"(?i)\b(usa|u\.s\.a?\.?|united states|north america)(?!\w)|(?-i:\bUS\b)", country or ""))
    t = re.sub(r"\s+", " ", t.replace("\u200b", ""))          # a non-breaking space is a space
    if re.search(r"(?i)\b(toronto|vancouver|montr[eé]al|ottawa|calgary|mississauga|waterloo)\s*,\s*CA\b", t) and not is_us_c:
        return "drop"                                   # Canada's code, not California
    if _US_TWIN.search(t) and not re.search(r"(?i)canada|ireland|australia|france|greece|\bUK\b", t):
        t = _US_TWIN.sub(lambda m: re.sub(r"(?i)dublin|ontario|melbourne|paris|athens|london|berlin|delhi|manila|warsaw|lisbon|madrid|amsterdam|toronto|sydney", "Springfield", m.group(0)), t)
    abroad = bool(FOREIGN.search(t)) or bool(_ABROAD.search(t))
    if abroad:
        # the place names another country: US hours, a US shift or a US name inside the foreign name are not the US
        t_us = _US_HOURS.sub(" ", _ABROAD.sub(" ", t))
        title_us = _US_HOURS.sub(" ", title)
        if not is_us_c and not us_evidence(t_us) and not _TITLE_US.search(title_us):
            return "drop"
    us = is_us_c or us_evidence(t) or bool(_TITLE_US.search(_US_HOURS.sub(" ", title)))
    # the career system says "remote" and the place is a bare state code ("NC", "TX")
    if not us and remote_flag is True and _ST_ONLY.match(t) and _ST_ONLY.match(t).group(1) not in AMBIG:
        us = True
    three = _3PART.search(t)
    foreign = (bool(c) and not is_us_c) or (bool(three) and three.group(1) != "US" and not _ST_LIST.search(t) and not is_us_c) or \
              ((bool(FOREIGN.search(t)) or bool(FOREIGN_CODE.search(t)) or foreign_title(title)) and not us)
    # the place names another country and nothing in it names the US: a wrong country field does not make it American
    if not foreign and FOREIGN.search(t) and not us_evidence(t) and not _TITLE_US.search(title or "") and not (is_us_c and _CITY_ST.search(t)):
        foreign = True
    if foreign:
        return "drop"
    if is_raleigh(t):
        return "raleigh"
    both = re.compile(r"(?i)hybrid[\s/-]*remote|remote[\s/-]*hybrid")       # "Hybrid Remote in Austin": an office job
    office = (bool(OFFICE.search(t)) and not REMOTE.search(t)) or (bool(OFFICE.search(title or "")) and not REMOTE_TITLE.search(title or "")) \
        or bool(both.search(t)) or bool(both.search(title))
    remote = (remote_flag is True or bool(REMOTE.search(t)) or bool(REMOTE_TITLE.search(title or ""))) and not office \
        and not NOT_REMOTE.search(t) and not NOT_REMOTE.search(title or "")
    if remote and us:
        return "ok"
    if remote:
        rest = re.sub(r"[^a-z]", "", _GENERIC.sub(" ", t.lower()))
        if rest and rest.upper() in AMBIG - {"DE", "IN"} and not FOREIGN.search(t):
            return "check"
        return "check" if not rest else "drop"         # a place we cannot recognise is not evidence of the US
    if us:
        bare = re.sub(r"[^a-z]", "", t.lower()) in ("", "us", "usa", "unitedstates", "unitedstatesofamerica")
        return "usonly" if bare else "uscity"
    return "drop"


def place_unknown(locs):
    """No place given at all, or only a word like "Multiple Locations": nothing to judge the country by."""
    locs = [(t, c) for t, c in (locs or []) if (t or c)]
    return all(not (c or "").strip() and not REMOTE.search(t or "") and not re.sub(r"[^a-z]", "", _GENERIC.sub(" ", (t or "").lower())) for t, c in locs)


def classify(locs, remote_flag=None, title="", desc_text="", move=False):
    """locs: list of (text, country). Returns (kind, why). kind: 'ok' | 'check' | 'move' | 'drop'.
    move=True keeps office jobs in other US states as 'move' (used last: she would have to relocate)."""
    locs = [(t, c) for t, c in (locs or []) if (t or c)] or [("", "")]
    denied = bool(desc_text and NOT_REMOTE.search(desc_text[:400]))
    if denied:
        remote_flag = False
    res = [_one(t, c, remote_flag, title) for t, c in locs]
    hybrid = bool(desc_text) and bool(HYBRID_DESC.search(desc_text[:6000])) and not strong_remote(desc_text[:6000])
    if "ok" in res and hybrid and not any(REMOTE.search(t or "") for t, _ in locs) and not REMOTE_TITLE.search(title or ""):
        if "raleigh" in res or any(is_raleigh(t or "") for t, _ in locs):
            return "ok", "Raleigh area"
        return "check", "Marked remote, but the description says hybrid"
    if "ok" in res:
        return "ok", ""                                   # remote US wins over an office in the Raleigh area
    if "raleigh" in res:
        return "ok", "Raleigh area"
    if "check" in res:
        if desc_text and "raleigh" not in res and abroad_desc(desc_text[:8000]):
            return "drop", ""                             # "Remote", and the description puts the work abroad
        if desc_text and not denied and us_desc(desc_text[:8000]):
            return "ok", ""                               # location only says "Remote", the description names the US
        return "check", "Remote, but country not stated"
    if "usonly" in res and not denied and desc_text and strong_remote(desc_text[:6000]):
        return "ok", ""                                   # "United States" + the description itself says the role is remote
    if "usonly" in res and not denied and not desc_text:
        return "check", "US location, remote not confirmed"
    if "usonly" in res and not denied and (us_desc(desc_text[:8000]) or re.search(r"(?i)\b(remote(ly)?|work(ing)? from home|wfh|telecommut\w*|distributed team)\b", desc_text[:6000])) \
            and not HYBRID_DESC.search(desc_text[:6000]):
        return "check", "US location, the description mentions remote work"
    if "uscity" in res and not denied and desc_text and strong_remote(desc_text[:6000]):
        return "check", "Office city listed, but the description says remote"
    if move and "uscity" in res:
        return "move", "Office in another state (relocation)"
    # the career system gave no place: the posting's own words decide, and only plain ones
    if place_unknown(locs) and desc_text and not denied and us_desc(desc_text[:8000]) and not abroad_desc(desc_text[:8000]) \
            and not HYBRID_DESC.search(desc_text[:6000]):
        if strong_remote(desc_text[:6000]):
            return "ok", ""
        if remote_flag is True:
            return "check", "Remote, but country not stated"
    return "drop", ""


SW = [r"selenium", r"playwright", r"cypress", r"appium", r"test automation|automat(ed|ion) test", r"api test", r"postman|rest ?assured",
      r"\bsoftware\b", r"\bsdlc\b", r"\bagile\b|\bscrum\b", r"\bjira\b", r"\bpython\b", r"\bjava(script)?\b|typescript", r"ci/cd|jenkins|github|gitlab",
      r"regression", r"test (cases?|plans?|scripts?)", r"web application|mobile app", r"\bllm\b|machine learning", r"\bsql\b", r"\bsdet\b",
      r"\bprompts?\b|generative ai|\bgenai\b|artificial intelligence|\bai (tools?|models?|agents?|workflows?|solutions?)\b"]
NONSW = [r"\bc?gmp\b", r"\bfda\b", r"iso ?13485|iso ?9001|as9100", r"manufactur", r"sterili", r"\bpharma(ceuticals?)?\b", r"\bcapa\b", r"batch record",
         r"six sigma", r"supplier quality", r"gd&t", r"clinical trial", r"\blaborator(y|ies)\b", r"assembly line|production floor", r"\bppap\b|\bfmea\b",
         r"(equipment|instruments?|gauges?|gages?|sensors?|tools?) calibration|calibrat\w+ (of )?(equipment|instruments?|gauges?|gages?|sensors?|tools)|calibration (lab|technician|procedures?|records?|standards?)", r"nuclear", r"welding", r"chemical", r"call (center|centre)|call monitoring", r"food safety",
         # device, vehicle and aerospace testing (review 2026-12-25: 65 such postings passed on "software" + "test plans")
         r"propulsion|thermal|avionics|spacecraft|satellite|flight test|aircraft", r"\brf\b|antenna|radar|phased array|microwave", r"oscilloscope|multimeter|soldering|\bpcb\b|circuit",
         r"\bwiring\b|(wir(e|ing)|cable) harness|hydraulic|pneumatic|vibration|environmental test", r"test (stands?|benches|rigs?)|labview", r"hardware[- ]in[- ]the[- ]loop|\bhil\b|\bdvt\b|\bevt\b",
         r"powertrain|\b(battery|batteries)\b(?! of)|vehicle|automotive", r"semiconductor|wafer|photonic|optical|metrology|cleanroom", r"mechanical engineering|electrical engineering|electromechanical"]
SW = [re.compile(p, re.I) for p in SW]
NONSW = [re.compile(p, re.I) for p in NONSW]


_TEST_TITLE = re.compile(r"(?i)\b(s?qa|qe|sdet|test|tester|testing|quality|eval\w*)\b")
_TEST_WORDS = [re.compile(p, re.I) for p in (r"selenium", r"playwright", r"cypress", r"appium", r"test automation|automated test",
               r"test (cases?|plans?|scripts?|framework)", r"regression", r"\bqa\b", r"quality assurance", r"\bsdet\b", r"unit tests?|integration tests?")]


def testing_role(title, text):
    """'Automation Engineer' without a testing word in the title must be about testing in its description."""
    if _TEST_TITLE.search(title or "") or not re.search(r"(?i)\bautomation (engineer|developer)\b", title or ""):
        return True
    return sum(bool(p.search(text or "")) for p in _TEST_WORDS) >= 3


# a plain word of testing; "stress testing" of a bank's capital, a drug test or an A/B test is not one, and one lone
# "run the tests" or "the testing calendar" in a finance text is not enough: three are asked for
_TEST_WORD = re.compile(r"(?i)(?<!stress )(?<!stress-)(?<!drug )(?<!a/b )(?<!covid )\b(tests?|testing|testers?|tested)\b(?! (positive|negative)\b)")


def software_role(strong, text):
    """Generic titles ('Quality Engineer') must look like software work in the description."""
    if not text:
        return True
    sw, non = sum(bool(p.search(text)) for p in SW), sum(bool(p.search(text)) for p in NONSW)
    if strong:
        return not (non >= 3 and sw <= 1)              # "QA Engineer" at a factory: the text is all manufacturing
    if sw <= non:
        return False
    # a title that only may be QA ("Capital Management & Stress Testing Manager") needs a word of testing software in
    # its text as well: one mention of "AI tools" made a finance job pass
    if len(text) >= 600 and not _TEST_TERMS.search(text[:20000]) and len(_TEST_WORD.findall(text[:20000])) < 3:
        return False
    # the bare word "software" alone ("uses our software") does not make a warehouse or claims job a software job:
    # a second software word, or one that is not just "software", is asked for
    # (a text of a few lines is too short to judge that way)
    return sw >= 2 or len(text) < 600 or any(p.search(text) for p in SW if p.pattern != r"\bsoftware\b")


# ---------- title ----------
# a title that is plainly a QA role ("... AI Agent Testing" for business professionals is not one)
_CORE_QA = re.compile(r"(?i)\b(s?qa|sdet|qe|quality (assurance|engineer\w*)|tester|test (engineer|automation|lead|analyst|architect|manager)|"
                      r"testing (engineer|specialist|lead|analyst)|in test|automation (engineer|tester)|test (developer|specialist|consultant|coordinator)|"
                      r"software test\w*|software quality analyst|quality analyst\b(?=.*\bsoftware\b))\b")
_AI_EVAL = re.compile(r"(?i)\b(ai|llm|ml|model|genai|agent)\b.{0,20}\b(evals?|evaluation|evaluator|red[- ]team\w*)\b|\beval(s|uation)? (engineer|specialist|analyst|lead)\b")


class Titles:
    def __init__(self, cfg):
        j = lambda k: re.compile("|".join(f"(?:{p})" for p in cfg.get(k) or ["(?!)"]), re.I)
        self.inc, self.hard, self.soft, self.strong = j("include"), j("exclude"), j("exclude_soft"), j("strong")
        self.ai = j("ai_terms")
        self.ai_role, self.senior, self.other = j("ai_roles"), j("senior"), j("other_profession")
        self.ece_inc, self.ece_exc = j("ece_include"), j("ece_exclude")
        self.skip = {s.lower() for s in cfg.get("skip_companies", [])}

    def qa(self, title):
        """The main target: software testing / QA / AI evaluation titles."""
        t = title or ""
        if self.hard.search(t) or (self.other.search(t) and not _CORE_QA.search(t)):
            return False                                  # "Tax Specialist - AI Evaluator" is another profession
        if _AI_EVAL.search(t) and self.senior.search(t) and not _CORE_QA.search(t):
            return False                                  # AI evaluation roles: below senior level only
        if not self.inc.search(t):
            return self.ai_only(t)
        return not self.soft.search(t) or bool(self.strong.search(t))

    def ai_only(self, title):
        """AI roles next to testing (trainer, analyst, prompt work): wanted below senior level only."""
        t = title or ""
        return bool(self.ai_role.search(t)) and not self.inc.search(t) and not self.senior.search(t) \
            and not self.hard.search(t) and not self.other.search(t)

    def ece(self, title):
        """Neighbouring roles for the "Ece" tab (support, solutions, implementation, analyst, product owner ...)."""
        t = title or ""
        if self.other.search(t) and not _CORE_QA.search(t):
            return False                                  # another profession's expert asked to rate AI answers
        return bool(self.ece_inc.search(t)) and not self.hard.search(t) and not self.ece_exc.search(t)

    def ok(self, title):
        return self.qa(title) or self.ece(title)

    def maybe(self, title):
        """Any title that is not ruled out outright: such a posting is still read when its description is about testing."""
        t = title or ""
        return bool(t) and not self.hard.search(t) and not self.ece_exc.search(t)

    def is_strong(self, title):
        """A plain software title. One that also names a field with its own kind of QA (clinical, food, compliance ...)
        still has to look like software work in its description."""
        return bool(self.strong.search(title or "")) and not self.soft.search(title or "")

    def is_ai(self, title):
        return bool(self.ai.search(title or ""))


# ---------- degree ----------
DEG = re.compile(r"(?i)\bbachelor|\bbaccalaureate|\bgraduat(?:ion|e) (?:from|of) an? (?:accredited )?(?:four[- ]year |4[- ]year )?(?:college|university)\b|\bfour[- ]year (?:college|university) degree\b|\bundergraduate degree|\bmaster'?s?\s+degree\b|\bmaster'?s\s+(?:of|in)\b|\bmasters?\s+of\s+(?:science|arts|business|engineering|computer)|\bdoctorate\b|\bdegree\b|"
                 r"(?-i:\b(?:BS|BA|BSc|B\.S\.?|B\.A\.?|MS|M\.S\.?|MSc|PhD|Ph\.D\.?)\b(?=\s*(?:/|or\b|in\b|degree|,|\()))")
DEG_NOISE = re.compile(r"(?i)\b(high|some|certain|greater|large|significant|varying)\s+degrees?\b|\bdegrees? of\b|\d+[- ]degree|\bMS (office|sql|excel|word|teams|azure|dynamics|project|access)\b")
# A degree line passes only when the posting itself accepts experience instead, or marks the degree as a wish.
# "or a related field", "or equivalent degree", "Master's preferred" and "5 or more years" are not alternatives.
_EXP = r"(?:experience|expertise|work\b|training|military|background|combination)"
_NOT_ACROSS = r"(?:(?!\b(?:degree|field|discipline|major)\b|\d\+?\s*(?:years|yrs))[^.;])"
ALT_STRONG = re.compile(
    r"(?i)equivalent" + _NOT_ACROSS + r"{0,40}\b" + _EXP + r"|\b" + _EXP + r"[^.;]{0,25}\bequivalent|"
    r"\b(experience|years)\b[^.;]{0,60}\b(substitut\w+|in lieu|in place of|instead of|considered|accepted)|"
    r"\b(in lieu of|in place of|instead of|substitut\w+ for)\b[^.;]{0,40}\b(degree|education|bachelor)|"
    r"\b(degree|education|bachelor\S*)\b[^.;]{0,40}\b(not required|not necessary|not essential|optional|may be waived)|no degree (is )?(required|needed)|"
    r"\b(with no|without an?|no) degree\b|\bexperience over (education|degrees?)\b|\bdegree is nice\b")
ALT = re.compile(
    r"(?i)\bor\s+(?:an?\s+|the\s+|at least\s+|a minimum of\s+|minimum\s+)?(?:equivalent|relevant|(?:related|similar)(?!\s+(?:\d+\+?\s*(?:years|yrs)|(?:\w+\s+)?(?:fields?|disciplines?|areas?|degrees?|majors?|stud(?:y|ies))\b))|comparable|commensurate|practical|"
    r"professional|significant|demonstrated|proven|industry|hands[- ]on|work|additional|\d+\+?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b[^.;,]{0,40}\b(?:experience|expertise|years|yrs)\b|"
    r"\b(?:degree|bachelor\S*|fields?|science|engineering|disciplines?|BS|BA)\b(?:(?!\b(?:plus|and|with)\s+(?:a minimum of\s+|at least\s+)?(?:\d|one|two|three|four|five|six|seven|eight|nine|ten)\b)[^.;,]){0,60}\bor\s+(?:(?!with\b|and\b|plus\b|including\b)\w+\s+){0,2}experience\b|\band/or\s+(?:\w+\s+){0,3}experience\b|\bin lieu\b|"
    r"\bprefer(?:red|ence)\b|\bpreferably\b(?!,?\s+(?:in|with|from)\b)|\ba plus\b|nice[- ]to[- ]have|desir(?:ed|able)|\bbonus\b|\bnot required\b|"
    r"\boptional\b|\bideally\b|\bhelpful\b|\bbeneficial\b|\bgood to have\b|\badvantageous\b|\bnot essential\b|\bor equivalent\)?\s*[.;]?\s*$|"
    r"\bor (?:an? |any )?(?:equivalent )?combination of\b|"
    r"\b(?:degree|bachelor'?s?|diploma|BS|BA|B\.S\.?|B\.A\.?)(?:\s+in\s+[^.;,]{2,60}?)?,?\s+or\s+(?:the\s+|its\s+)?equivalent\b(?!\s+(?:in\b|(?:\w+\s+)?(?:degree|field|discipline|major|certificat|education|qualification)))")
# removed before a clause is judged: wishes about a higher degree, and other fields of study
_HIGHER = re.compile(r"(?i)\(?\b(master\S*|mba|m\.?s\.?c?|ph\.?d\.?|doctorate|advanced|graduate|post[- ]?graduate|higher)\b[^.;,()]{0,50}"
                     r"\b(prefer\w*|a plus|desir\w+|bonus|ideal\w*|helpful|beneficial|optional|nice[- ]to[- ]have)\b\)?")
_FIELD = re.compile(r"(?i),?\s*\b(and/)?or\s+(in\s+)?(an?\s+|any\s+|other\s+)?(closely[- ])?(related|similar|equivalent|relevant|comparable|other|foreign|associated)?\s*"
                    r"((technical|quantitative|engineering|scientific|science|stem|it|computing|academic)\s+)*"
                    r"(fields?|disciplines?|degrees?|majors?|areas?|subjects?|stud(y|ies)|programs?|concentrations?)\b( of study)?|\bforeign equivalent\b|"
                    r"\b\d+\s+or\s+more\b|\bor\s+(more|greater|higher|above)\b")
# dataset texts run list items together: a bullet glyph inside a line, or "(Preferred Qualifications)", starts a new item
_CLAUSE = re.compile(r"(?<=[.;!?])\s+|\s+[–—]\s+|\s*[●▪◦■□➢✓✔]\s*|(?<=\S)\s+•\s+|\s+(?=\((?:preferred|minimum|required|basic|desired)\s+(?:qualifications?|skills?|requirements?|experience|education)\b)", re.I)
# a wish word excuses the degree only when it stands beside the degree: "Bachelor's degree in CS, ISTQB certification
# preferred" and "... active clearance a plus" three items later wish for something else
_WISH = re.compile(r"(?i)\bprefer(?:red|ence)\b|\bpreferably\b|\ba plus\b|nice[- ]to[- ]have|desir(?:ed|able)|\bbonus\b|\bnot required\b|"
                   r"\boptional\b|\bideally\b|\bhelpful\b|\bbeneficial\b|\bgood to have\b|\badvantageous\b|\bnot essential\b")
_OTHER_ITEM = re.compile(r"(?i)\d\+?\s*(?:\(\d+\)\s*)?(?:years|yrs)\b|\b(?:years|yrs) of\b|\bexperience (?:with|in|of|using|testing)\b|\bmust\b|\bcertif\w*|\bclearance\b|"
                         r"\bknowledge\b|\bfamiliar\w*|\bproficien\w*|\bqualifications\b|"
                         # a new item after a comma: "..., healthcare experience a plus", "..., ISTQB a plus"
                         r",\s*[^,]*\b(?:experience|background|exposure|expertise|understanding|skills?|training|istqb|cste|ctfl|csm|pmp)\b[^,]*$")


def _alt(t):
    """ALT, with its plain wish words counted only next to the degree they speak of."""
    for m in ALT.finditer(t):
        # "degree ... plus 3 years of experience in software QA, manual testing, or related experience": the "or"
        # widens the kind of experience asked beside the degree, it does not stand in for the degree
        if re.match(r"(?i)or\s+(?:related|relevant|similar|equivalent|comparable)\s+experience\b", m.group(0)) and \
                re.search(r"(?i)\b(?:plus|and|with)\s+(?:a minimum of\s+|at least\s+)?\S+\s+years?\s+(?:of\s+)?(?:\w+\s+){0,3}experience\b[^.;]*$", t[:m.start()]):
            continue
        if not _WISH.fullmatch(m.group(0).strip()):
            return True
        degs = list(DEG.finditer(t))
        for d in degs:
            if d.end() <= m.start():
                between = t[d.end():m.start()]
                # "... and ideally 3 years", "... ideally with ISTQB": the wish opens the next item
                opens = re.match(r"(?i)\s*(?:,\s*)?(?:with\b|\d|(?:one|two|three|four|five|six|seven|eight|nine|ten)\b|at least\b|a minimum\b)", t[m.end():]) and \
                    re.fullmatch(r"(?i)ideally|preferably", m.group(0).strip())
                if len(between) <= 90 and not _OTHER_ITEM.search(between) and not opens:
                    return True
            elif d.start() >= m.end():
                between = t[m.end():d.start()]
                if len(between) <= 40 and not _OTHER_ITEM.search(between):
                    return True
            else:
                return True
    return False
PREF_HEAD = re.compile(r"(?i)prefer|nice[- ]to[- ]have|bonus|plus|desir|extra|stand ?out|good to have|ideal|great if|sets? you apart|advantageous")
# "Bachelor's or Master's degree ... preferred": the wish covers both degrees
_BOTH_PREF = re.compile(r"(?i)\bbachelor\S*(\s+degree)?\s*(or|/|and/or)\s*(a\s+)?(master\S*|higher|advanced|graduate)\b[^.;]{0,90}\b(prefer\w*|a plus|desir\w+|bonus|ideal\w*|helpful|beneficial|optional|nice[- ]to[- ]have)\b")
# a degree line counts as a demand only where the posting is listing what it asks for
_DEG_ASK = re.compile(r"(?i)requir|\bmust\b|minimum|\bneed|qualif|should have|you have|you hold|\bholds?\b|possess|\beducation\b|\bor\b|\bwith\b|experience|\bin\b\s+(computer|engineering|a\b)|^\W*(a\s+)?(bachelor|BS|BA|B\.S|degree)")
_DUTY_HEAD = re.compile(r"(?i)responsibilit|what you('ll| will) (do|be doing|work on)|your (role|day|impact|mission)|the role\b|duties|day[- ]to[- ]day|key tasks|you will\b|in this role")
_NEXT_ALT = re.compile(r"(?i)in lieu|combination of education and experience|substitut\w*|instead of|in place of|(will|may|can) be considered|equivalent (work |practical |professional )?experience")


def is_heading(ln):
    if ln.startswith("## "):
        return True
    if ln.startswith("• ") or len(ln) > 80:
        return False
    return ln.endswith(":") or (len(ln) < 60 and not re.search(r"[.!?]$", ln) and len(ln.split()) <= 8)


_DEG_BENEFIT = re.compile(r"(?i)\bdegree (planner|audit|works|progress|completion|pathways?|verification)\b|earn(ed|ing|s)? (a|an|their|your) [^.;]{0,25}degree|degree admissions?|\btuition\b|reimburs\w+|scholarship|student loan|continuing education|degree programs?|education (assistance|benefit)|"
                          r"\bno degree\b|degree[^.;]{0,25}\bno problem\b|without a (college )?degree|"
                          r"\b(do not|don't|does not|doesn't|will not|won't|never)\s+(require|need|ask for)\b[^.;]{0,25}\bdegree|\bdegree\b[^.;]{0,25}\b(is |are )?not (a requirement|required|needed|necessary|a must)\b|"
                          r"\bno (college |university |formal |four[- ]year )?degree\b|\bwhether you have\b|\bself[- ]taught\b|\bregardless of (your )?(degree|education)")


_DEG_PERK = re.compile(r"(?i)\btuition\b|reimburs\w+|scholarship|student loan|continuing education|degree programs?|education (assistance|benefit)")
_DEG_OPENS = re.compile(r"(?i)^[\s•*\-–]*(?:an?\s+|a completed\s+|completed\s+|minimum(?: of)?(?: an?)?\s+|four[- ]year\s+|4[- ]year\s+)?(?:bachelor|baccalaureate|master|BS\b|BA\b|BSc\b|MS\b|undergraduate degree|college degree|university degree|degree in\b)")
_NO_ALT = re.compile(r"(?i)[^.;]*\b(equivalent|experience|substitut\w*)\b[^.;]*\b(will|can|may|does|is|are) not (be )?(considered|accepted|substitut\w*|count\w*|allowed)\b[^.;]*|\bno substitut\w+[^.;]*")
# under a heading about the work itself, a line asks for a degree only when it names one as something to have
_DEG_DUTY_ASK = re.compile(r"(?i)\b(bachelor|baccalaureate|master'?s|BS|BA|B\.S|PhD)\b|\bdegree (in|or|from|is|required|preferred)\b|\b(must|should) (have|hold|possess)\b")
_ABBR = re.compile(r"\b(B\.S\.?|B\.A\.?|M\.S\.?|Ph\.D\.?|B\.Sc\.?|M\.Sc\.?)(?=\s|,|/|$)")
_ABBR_ONLY = re.compile(r"\b(?:BS|BA|BSc|MS|MSc)\b(?=\s*(?:/|,))")
_DEG_WORD = re.compile(r"(?i)bachelor|baccalaureate|graduat(?:ion|e) (?:from|of) an? |master'?s|doctorate|\bdegree\b|PhD")
_DEG_CTX = re.compile(r"(?i)\bdegree|field|science|engineering|equivalent|university|college|\b(BS|BA|MS|BSc|MSc)\b\s+(is\s+)?(required|preferred|or (higher|above))|\b(BS|BA|MS|BSc|MSc)\b\s+in\b|\b(BA|BS|MS|BSc|MSc)\s*/\s*(BA|BS|MS|BSc|MSc)\b")
_YRS = r"(?:\d+(?:\s*[-–]\s*\d+|\s+to\s+\d+)?\+?|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)(?:\s*\(\d+\))?)"
# an alternative that is really tied to the degree; "and 5+ years of experience" beside a degree is a second demand
_ALT_TIED = re.compile(r"(?i)\bor\s+(an?\s+|the\s+)?(equivalent|comparable|commensurate|relevant|related)\b[^.;,]{0,40}\b(experience|expertise)|\bin lieu\b|"
                       r"equivalent (work |practical |professional )?experience|\b(degree|bachelor\S*)\b[^.;,]{0,25}\b(preferred|a plus|desired|optional|not required|nice[- ]to[- ]have)|"
                       r"\b(preferred|desired|a plus|nice[- ]to[- ]have)\b[:,]?[^.;,]{0,15}\b(degree|bachelor)|\bor\s+(an?\s+)?(additional\s+)?" + _YRS + r"\s*(additional\s+)?(years|yrs)")
_AND_YEARS = re.compile(r"(?i)\b(and|with|plus)\s+(at least\s+|a minimum of\s+|minimum\s+|minimum of\s+)?" + _YRS + r"\s*(years|yrs)|\+\s*\d+\+?\s*(years|yrs)")


_REQ_TIED = re.compile(r"(?i)\b(degree|bachelor\S*)\b[^.;,]{0,45}\b(is\s+)?(required|mandatory|a must)\b|\b(must have|must hold|requires?)\s+(an?\s+)?[^.;,]{0,20}\b(bachelor\S*|degree)\b[^.;,]*")
_OR_ALT = re.compile(r"(?i)\bor\s+(an?\s+|the\s+)?(equivalent|comparable|commensurate|relevant|related)\b[^.;,]{0,40}\b(experience|expertise)|\bin lieu\b|\bsubstitut|"
                     r"equivalent (work |practical |professional |relevant )?experience|\b(degree|bachelor\S*)\b[^.;,]{0,25}\b(preferred|optional|not required)")
_EQ_TOOL = re.compile(r"(?i)\bor (an? )?(equivalent|similar|comparable) (tools?|languages?|frameworks?|technolog\w+|software|systems?|platforms?)\b")


# the path without a degree: "... OR High School Diploma and 6 years of experience"
_HS = re.compile(r"(?i)\b(high school|hs|h\.s\.)\s+(diploma|degree|graduate|education|equivalen\w+)|\bGED\b|\bhigh school\b")
# a sentence of its own that accepts experience for the degree: "Equivalent experience will be considered."
_EXP_OK = re.compile(r"(?i)^[•\s]*(or\s+)?(equivalent|relevant|related|comparable|practical|professional|work)\b[^.;]{0,40}\b(experience|expertise)\b[^.;]{0,40}"
                     r"\b(considered|accepted|acceptable|substitut\w+|replace\w*|in lieu|instead)\b")


_NUMBERED = re.compile(r"^[•\s]*\(?(?:\d|[a-d])[.)]\s")


def _hs_path(ln, nxt=""):
    if _HS.search(ln) and re.search(r"(?i)\bor\b|/", ln):
        return True
    n = nxt.lower().lstrip("• ")
    return bool(nxt) and n.startswith(("or ", "and/or ")) and bool(_HS.search(nxt))


def _strong_alt(ln):
    """An alternative to the degree itself, judged sentence by sentence: "3+ years with Selenium or equivalent tools" in the
    next sentence, or "and 5-7 years equivalent industry experience" as a second demand, excuses nothing."""
    for c in _CLAUSE.split(ln):
        c = _HIGHER.sub(" ", c)
        if _EXP_OK.search(c):
            return True
        if not ALT_STRONG.search(_EQ_TOOL.sub(" ", c)):
            continue
        if _deg_here(c):
            if _AND_YEARS.search(c) and not _ALT_TIED.search(c):
                continue
            return True
        if re.search(r"(?i)degree|education|lieu|substitut|equivalent\s+(\w+\s+)?(experience|combination)", _EQ_TOOL.sub(" ", c)) and \
                not re.search(r"(?i)\b(a plus|bonus|nice[- ]to[- ]have)\b", c):
            return True
    return False


def _deg_here(t):
    # a benefit ("tuition reimbursement") or an invitation ("no degree? no problem") is not a requirement; judged
    # sentence by sentence, so a benefit named later on the same line does not hide a requirement before it
    # (a clause that opens with the degree itself is the demand, whatever perk word follows: "Bachelor's degree in
    # Computer Engineering, or a related engineering degree program", "... (tuition reimbursement for a Master's)")
    t = " ".join(c for c in _CLAUSE.split(t) if not _DEG_BENEFIT.search(c) or (_DEG_OPENS.match(c) and not _DEG_BENEFIT.search(_DEG_PERK.sub(" ", c))))
    if not DEG.search(t):
        return False
    # "BA, Dev and Product teams", "BA/QA liaison", "MS, Azure DevOps": job abbreviations, not degrees
    if not _DEG_WORD.search(t) and not _DEG_CTX.search(t):
        return False                       # "BA or PO", "BA (business analysts)", "MS or Google office tools"
    return True and not (DEG_NOISE.search(t) and not re.search(r"(?i)bachelor|master|B\.?S\b|PhD", t))


def degree(lines):
    """'required' | 'alt' | 'none' | 'unknown' (no text)."""
    if not lines:
        return "unknown"
    pref, seen, n, duty = False, False, len(lines), False
    lines = [_ABBR.sub(lambda m: m.group(0).replace(".", ""), ln) for ln in lines]      # "B.S. in ..." reads as "BS in ..."
    # "Bachelor's degree or equivalent in Computer Science": the equivalent is a (foreign) degree, not experience
    lines = [re.sub(r"(?i)\b(degree|bachelor\S*|master\S*)\s+or\s+(?:its\s+|the\s+|an?\s+)?(?:foreign\s+)?equivalent\s+in\b", r"\1 in", ln) for ln in lines]
    # "Equivalent experience will not be considered." takes the alternative away, it does not offer one
    lines = [_NO_ALT.sub(" ", ln) if DEG.search(ln) or _NO_ALT.search(ln) else ln for ln in lines]
    for i, ln in enumerate(lines):
        if is_heading(ln) and not DEG.search(ln):
            duty = bool(_DUTY_HEAD.search(ln)) and not REQ_HEAD.search(ln)
        if re.match(r"(?i)^[#•\s]*education(al)?( requirements?| and experience)?\s*:?\s*$", ln):
            pref = False                                 # an "Education" block of its own, also after "Nice to haves"
            continue
        if is_heading(ln):
            # a real "preferred" heading only: "Required and Preferred Qualifications" and a list line like
            # "Cypress experience is a plus" do not make what follows a wish
            real = ln.startswith("## ") or ln.endswith(":") or len(ln.split()) <= 4
            marked = ln.startswith("## ") or ln.endswith(":")
            # a short plain line under "Preferred" is a list item unless it reads like a new section
            if marked or not pref or REQ_HEAD.search(ln) or STOP_HEAD.search(ln) or re.search(r"(?i)\brequired\b|\beducation\b", ln):
                if not (DEG.search(ln) and not marked and pref):
                    # "The ideal candidate will have:" opens the requirements, not a wish list
                    pref = real and bool(PREF_HEAD.search(ln)) and not re.search(r"(?i)requir|minimum|must|\bideal (candidate|applicant|person)\b", ln)
            if not DEG.search(ln):
                continue
        if not _deg_here(ln):
            continue
        # "Verify that degree requirements display correctly" under "Responsibilities" is the product she would test
        if duty and not _DEG_DUTY_ASK.search(ln):
            continue
        seen = True
        nxt = lines[i + 1] if i + 1 < n else ""
        cont = nxt.lower().lstrip("• ").startswith(("or ", "and/or "))
        # numbered ways to qualify: "(1) A baccalaureate degree and two years ...", "(2) A high school diploma and six years ..."
        if _NUMBERED.match(ln) and any(_NUMBERED.match(o) and _HS.search(o) and not _deg_here(_HS.sub(" ", o)) for o in lines):
            continue
        if pref or _strong_alt(ln) or _hs_path(ln, nxt) or (nxt and len(nxt) < 220 and _EXP_OK.search(nxt)) or (cont and (ALT_STRONG.search(nxt) or ALT.search(nxt))) or \
                (nxt and (not _deg_here(nxt) or _NEXT_ALT.search(nxt)) and len(nxt) < 220 and ALT_STRONG.search(nxt) and re.search(r"(?i)degree|education|lieu|substitut", nxt)):
            continue
        if _BOTH_PREF.search(ln):
            continue
        # prose about the company or its product ("helped learners earn a degree") asks for nothing
        if not ln.startswith("• ") and len(ln) > 60 and not _DEG_ASK.search(ln):
            continue

        for cl in _CLAUSE.split(ln):
            if not _deg_here(cl):
                continue
            if re.search(r"(?i)\bor equivalent\)?\s*[.;]?\s*$", cl):
                continue                                # "... degree and 2+ years of experience, or equivalent"
            rest = _FIELD.sub(" ", _HIGHER.sub(" ", cl))
            if _deg_here(rest) and not _alt(rest):
                return "required"
            # "Bachelor's degree required, ISTQB certification preferred": the wish belongs to the other item
            tied = _REQ_TIED.search(rest)
            if _deg_here(rest) and tied and not ALT.search(rest[:tied.end()]) and not _OR_ALT.search(rest[tied.end():]):
                return "required"
            if _deg_here(rest) and _AND_YEARS.search(cl) and not _ALT_TIED.search(cl):
                return "required"                      # "degree and 5+ years ..., healthcare experience preferred"
            if _deg_here(rest) and re.search(r"(?i)\b(currently )?(pursuing|enrolled in)\b", cl):
                return "required"                      # a student role
    return "alt" if seen else "none"


# ---------- security clearance ----------
# She holds no clearance: postings that ask for one she must already have are dropped.
# "Ability to obtain", "preferred" and Public Trust checks done after hiring are fine (she is a US citizen).
_LEVEL = r"(?:top[- ]secret|secret|ts/sci|ts\b|sci\b|confidential|interim|dod|doe|q|l|non[- ]critical sensitive|it-?ii?i?|mbi|tier [2-5]|naclc|polygraph)"
_CLR = re.compile(r"(?i)\bclearances?\b|\bTS/SCI\b|\b(?:active|current)\s+(?:dod\s+)?(?:top[- ]secret|secret\b(?!s)|(?-i:TS)\b)|\bcleared (?:at|to) the\b|\b(?:tier [2-5]|naclc|anaci|non[- ]critical sensitive)\b[^.;]{0,40}\binvestigation\b|(?-i:\bTop Secret\b|\bTOP SECRET\b)")
_CLR_HAVE = re.compile(r"(?i)\b(active|current|currently|existing|possess\w*|hold|holds|holding|held|cleared|must have|required to have|maintain an active)\b")
_CLR_LEVEL = re.compile(r"(?i)\b" + _LEVEL + r"\b[\s\w/()-]{0,30}\bclearances?\b|\bclearances?\b[^.;]{0,35}[:\-–]\s*\(?(?:active\s+|dod\s+)?(?:top[- ]secret|secret|ts/sci|confidential)\b|"
                        r"\bclearances?\b[^.;]{0,25}\b(is|are)?\s*required\b[^.;]{0,20}\b(top[- ]secret|secret|ts/sci)\b|\bTS/SCI\b|(?-i:\bTop Secret\b|\bTOP SECRET\b)")
_CLR_SOFT = re.compile(r"(?i)\bobtain\w*|\bwilling to go through\b|\bclearance process\b|\b(?:ability|able|eligible) to be cleared\b|\b(able|ability|eligible|eligibility|willing\w*) to (successfully )?(get|acquire|receive|secure|be granted|undergo|pass|attain|achieve|qualify for|complete|hold|gain|maintain)\b|\bqualify for\b|"
                       r"\bhelpful\b|\bbeneficial\b|\badvantage\w*|\ban asset\b|\bvalued\b|\bencouraged\b|\bwelcome\b|\bstrong plus\b|\bwould be great\b|\bnot mandatory\b|\beligib\w+|\bprefer\w*|"
                       r"\ba plus\b|\bdesir\w+|\bbonus\b|\bnice[- ]to[- ]have\b|\bnot (be )?required\b|\bno clearance\b|\bmay (be )?require|\bsome (roles|positions)\b|"
                       r"\bif (required|applicable|needed)\b|\bwhen required\b|\bsponsor\w*|\bwill be (subject|required) to\b|\bapplicable\b|\bmany of\b")
_CLR_PUBLIC = re.compile(r"(?i)\bpublic trust\b|\bsuitability\b")
_CLR_HARD = re.compile(r"(?i)\b(secret|ts/sci|sensitive|mbi|tier [2-5]|dod|polygraph)\b")
_CLR_TITLE = re.compile(r"(?i)\bclearance (required|needed)\b|\b(active|with|requires?)\b[^|]{0,25}\bclearance\b|\bTS/SCI\b|\btop[- ]secret\b|"
                        r"(?<!victoria's )(?<!victorias )\bsecret\b(?!s)(?!\s+(?:manager|management|store|sauce|ingredient|shopper|santa|scanning|detection|rotation|digital))|"
                        r"\bcleared\b|\bpolygraph\b|\b(?:ci|fs|full[- ]scope|w/|with)\s*poly\b")
_CLR_HEAD = re.compile(r"(?i)^[#•*\s]*(required |security |minimum )?clearances?( and screenings?)?( requirements?| required| level)?\s*:?\s*$")
_SENT = re.compile(r"(?<=[.;!?])\s+")


_CLR_OTHER = re.compile(r"(?i)clearance of (a |an |the )?(background|drug|pre-?employment|criminal)|background (check|screen\w*|investigation) clearance|"
                        r"(medical|customs|credit|financial|fingerprint) clearance|"
                        # other people's clearances: "we work with customers who hold security clearances"
                        r"\b(customers?|clients?|agencies|partners)\b[^.;]{0,25}\b(who|that|which)\s+(hold|have|possess|require)\b")
_CLR_REQ = re.compile(r"(?i)\b(security )?clearances?\b[^.;]{0,20}\b(is |are )?(required|mandatory|needed|a must)\b|\b(requires?|must (have|hold|possess))\b[^.;]{0,30}\b(security )?clearances?\b")


_CLR_NEG = re.compile(r"(?i)\bno (active |security |government )*clearances?\b|\bclearances?\b[^.;]{0,40}(\bis |\bare )?(\bnot|n't)\b[^.;]{0,15}\b(required|needed|necessary|a requirement|mandatory|a must|a prerequisite)\b|"
                      r"\b(does|do|will|would) not (require|need)\b[^.;]{0,30}\bclearance|\b(don't|doesn't|won't) (require|need)\b[^.;]{0,30}\bclearance|"
                      r"\bclearance\b[^.;:]{0,45}:\s*(none|no|n/?a|not applicable|not required)\b")
# "clearance" in its security sense; "QA clearance before each deployment" is another word
_CLR_SEC = re.compile(r"(?i)(?-i:\bTS\b)|\bsecurity\b|top secret|\bsecret\b|\bsci\b|\bdod\b|\bdoe\b|\bfederal\b|\bgovernment\b|public trust|polygraph|\bcleared\b|clearance level|"
                      r"\b(active|current|interim|existing|u\.?s\.?)\s+(?:(?-i:[QL])\s+)?clearance|\bclearances?\s*:|\binvestigation\b|\bcitizen")


def clearance(title, lines):
    """True when the posting asks for a security clearance the applicant must already hold."""
    if _CLR_TITLE.search(title or "") and not re.search(r"(?i)public trust|obtain|eligib\w*|not required|preferred|no clearance|sponsor\w*|\ba plus\b|desired|secret ?(sauce|ingredient|shopper)", title or ""):
        return True
    pref, head_before = False, False
    # one line holding several labelled parts ("... Must Currently Possess: Secret Clearance Level Must Be Able to
    # Obtain: None Public Trust/Other Required: ..."): each part is judged by itself
    lines = [part for ln in lines or [] for part in re.split(r"\s+(?=(?:Clearance Level Must|Public Trust/Other Required|Type of Requisition)\b)", ln)]
    for ln in lines or []:
        m = re.match(r"(?i)^[•\s]*Clearance Level Must Currently Possess\s*:\s*(.*)$", ln)
        if m and not pref:
            if re.search(r"(?i)\b(top[- ]secret|secret|ts/sci|sci|confidential|polygraph|dod)\b|(?-i:\b[QL]\b)", m.group(1)) and not re.match(r"(?i)\s*(none|n/?a|no\b|not )", m.group(1)):
                return True
            continue
        # "a U.S. government clearance", "obtain a U.S. Secret clearance" are one sentence
        ln = re.sub(r"\bU\.S\.(A\.)?(?=\s+(?:[a-z]|(?i:top[- ]secret|secret|security|government|federal|dod|clearance)\b))", "US", ln)
        if is_heading(ln):
            marked = ln.startswith("## ") or ln.endswith(":")
            if marked or not pref or ((REQ_HEAD.search(ln) or STOP_HEAD.search(ln)) and not _CLR.search(ln)):
                pref = bool(PREF_HEAD.search(ln)) and not re.search(r"(?i)requir", ln)
        # "Security Clearance" as a heading, then the level on a line of its own
        if head_before and not pref and re.match(r"(?i)^[•\s]*(active\s+|current\s+)?(top[- ]secret|secret|ts/sci)\b.{0,30}$", ln) and not _CLR_SOFT.search(ln):
            return True
        head_before = bool(_CLR_HEAD.match(ln))
        if not pref and head_before and (re.search(r"(?i)\brequired\b", ln) and ln.startswith("• ")):
            return True                                  # "• Security clearance required"
        if not pref and re.match(r"(?i)^[#•*\s]*(security )?clearance required\s*:\s*(yes|y|true|required|active)\b", ln):
            return True
        if pref or not _CLR.search(ln) or _CLR_HEAD.match(ln):
            continue
        sents = _SENT.split(ln)
        for si, s in enumerate(sents):
            if not _CLR.search(s) or _CLR_HEAD.match(s) or _CLR_OTHER.search(s) or _CLR_NEG.search(s):
                continue
            # "Secret clearance is required for this position; the company will sponsor your clearance"
            if si + 1 < len(sents) and re.search(r"(?i)\bsponsor\w*\b|\bwill (help|assist|support) you (to )?(obtain|get)\b", sents[si + 1]) \
                    and not re.search(r"(?i)\b(cannot|can't|can not|not|unable|no|never|won't|doesn't|don't)\b[^.;]{0,25}\bsponsor", sents[si + 1]):
                continue
            if not _CLR_SEC.search(ln) and not re.search(r"(?i)TS/SCI|top secret", s):
                continue
            # "Active TS/SCI with Polygraph Bachelor's degree ... preferred": the wish belongs to the degree
            dg = re.search(r"(?i)\bbachelor|\bdegree\b|(?-i:\b(?:BS|BA)\b)", s)
            if dg and _CLR.search(s[:dg.start()]) and not _CLR_SOFT.search(s[:dg.start()]) and not _CLR.search(s[dg.start():]):
                s = s[:dg.start()]
            soft = _CLR_SOFT.search(s)
            if soft:
                # "active Secret clearance required, TS/SCI preferred": what stands before the soft word still counts
                head = s[:soft.start()]
                # "Must be eligible for SCI and hold an active Top Secret clearance": one is held already
                after = s[soft.end():]
                held = re.search(r"(?i)\b(?:and|but)\b[^.;]{0,30}\b(?:hold|have|possess)\w*\s+(?:an?\s+)?(?:active|current)\b", after)
                if held and _CLR.search(after[held.start():]) and not _CLR_SOFT.search(after[held.start():]):
                    return True
                # "Active Secret clearance with the ability to obtain a Top Secret": one is held already, only the
                # higher one is soft. "Active clearance preferred" / "clearance or the ability to obtain one" stay soft.
                found = list(_CLR.finditer(head))
                last = found[-1] if found else None
                tail = head[last.end():] if last else ""
                # "... clearance or be able to obtain one": the soft word is the other way to qualify
                if re.search(r"(?i)\bor\b[\s\w]{0,25}$", tail):
                    continue
                # (only where a second, higher clearance follows the soft word: "Active Secret clearance (preferred)"
                # and "..., preferred" wish for the one clearance named)
                if last and _CLR_HAVE.search(head) and re.search(r"(?i)[,(]|\b(and|with|plus)\b", tail) and not re.search(r"(?i)\bor\b", tail) \
                        and re.search(r"(?i)\b(top[- ]secret|secret|ts/sci|ts|sci|poly\w*|higher|upgrad\w*|clearance)\b", tail + " " + after) \
                        and not (_CLR_PUBLIC.search(head) and not _CLR_HARD.search(head)) and (_CLR_SEC.search(ln) or re.search(r"(?i)TS/SCI|top secret", s)):
                    return True
                if not re.search(r"(?i)\bnot (be )?required\b|\bno clearance\b|\bnot necessary\b", s) and _CLR.search(head) \
                        and re.search(r"(?i)\b(must (have|hold|possess|maintain)|required|requires)\b", head) \
                        and (_CLR_HAVE.search(head) or _CLR_LEVEL.search(head)) and not (_CLR_PUBLIC.search(head) and not _CLR_HARD.search(head)):
                    return True
                continue
            if _CLR_PUBLIC.search(s) and not _CLR_HARD.search(s):
                continue
            if _CLR_HAVE.search(s) or _CLR_LEVEL.search(s) or _CLR_REQ.search(s):
                return True
    return False


# ---------- requirements ----------
REQ_HEAD = re.compile(
    r"(?i)requirement|qualification|what you('ll| will)? (need|bring|have)|what we('re| are) looking for|who you are|about you|"
    r"you (have|are|bring|might be)|must[- ]have|skills|experience|your (background|profile|expertise)|minimum|basic|"
    r"you('ll| will) need|what you offer|you should have|ideal candidate|we('d| would) love|criteria")
STOP_HEAD = re.compile(
    r"(?i)responsibilit|what you('ll| will) (do|be doing|work on)|benefit|perks|about (us|the (company|team|role))|compensation|"
    r"equal opportunity|why (join|us|work)|what we offer|the role|your (role|impact|mission)|duties|day[- ]to[- ]day|salary|pay range|location")
REQ_LINE = re.compile(r"(?i)\b(\d\+? ?(years|yrs)|experience (with|in|using|testing)|proficien|knowledge of|familiar|hands[- ]on|"
                      r"degree|bachelor|strong (understanding|background|experience)|expertise in|ability to)\b")


def requirements(lines, limit=4, width=150):
    best, cur, mode = [], None, None
    bullets = any(l.startswith("• ") for l in lines)
    for ln in lines:
        if is_heading(ln):
            h = ln.lstrip("# ").strip()
            if PREF_HEAD.search(h) and not re.search(r"(?i)requir|minimum|basic|must", h):
                mode = "pref"
            elif REQ_HEAD.search(h) and not STOP_HEAD.search(h):
                mode = "req"
            else:
                mode = "other"
            continue
        if mode == "req" and (ln.startswith("• ") or not bullets):
            best.append(ln[2:].strip() if ln.startswith("• ") else ln)
    if not best:
        best = [ln[2:].strip() for ln in lines if ln.startswith("• ") and REQ_LINE.search(ln)]
    if not best and not bullets:
        best = [ln for ln in lines if not is_heading(ln) and REQ_LINE.search(ln) and len(ln) < 400][:limit]
    out, seen = [], set()
    for b in best:
        b = re.sub(r"\s+", " ", b).strip(" ;.")
        if len(b) < 12 or b.lower() in seen:
            continue
        seen.add(b.lower())
        out.append(b if len(b) <= width else b[:width - 1].rsplit(" ", 1)[0] + "…")
        if len(out) >= limit:
            break
    return out


# ---------- salary ----------
_N = r"(\d{2,3}(?:,\d{3})(?:\.\d{2})?|\d{2,3}(?:\.\d)?\s?[kK])"
SAL_Y = re.compile(r"\$\s?" + _N + r"\s*(?:USD)?\s*(?:-|–|—|to|and)\s*\$?\s?" + _N)
SAL_H = re.compile(r"\$\s?(\d{2,3}(?:\.\d{1,2})?)\s*(?:-|–|—|to)\s*\$?\s?(\d{2,3}(?:\.\d{1,2})?)\s*(?:/|per|an|a)\s*(?:hr|hour)", re.I)


def _num(s):
    s = s.replace(",", "").strip()
    return float(s[:-1]) * 1000 if s[-1] in "kK" else float(s)


def salary_from(text):
    t = text or ""
    m = SAL_Y.search(t)
    if m:
        lo, hi = _num(m.group(1)), _num(m.group(2))
        if 20000 <= lo <= hi <= 900000:
            return f"${lo:,.0f} – ${hi:,.0f}"
    m = SAL_H.search(t)
    if m:
        return f"${m.group(1)} – ${m.group(2)} / hour"
    return ""


def tidy_salary(s):
    """'71600.00 to 116550.00' -> '$71,600 – $116,550'. Leaves already formatted text alone."""
    s = (s or "").strip()
    if not s or "$" in s or re.search(r"[€£¥]|[A-Z]{3}", s.replace("USD", "")):
        return s if "$" in s else ""
    n = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", s)]
    n = [x for x in n if x >= 1000]
    if not n:
        return ""
    return f"${n[0]:,.0f} – ${n[1]:,.0f}" if len(n) > 1 and n[1] > n[0] else f"${n[0]:,.0f}"


# ---------- "Ece" tab: do the requirements describe testing work? ----------
_QA_LINE = re.compile(
    r"(?i)\btest(s|ing|ed|er|ers|able|ability)?\b|\b(qa|sqa|sdet|qe|uat|stlc)\b|\bquality (assurance|engineering|gates?|metrics|standards)\b|"
    r"\bautomation (frameworks?|suites?|scripts?|tools?)\b|\bselenium\b|\bplaywright\b|\bcypress\b|\bappium\b|\bwebdriver\w*|\btestng\b|\bjunit\b|"
    r"\bpytest\b|\bcucumber\b|\bpostman\b|\brest[- ]?assured\b|\bjmeter\b|\btestrail\b|\bzephyr\b|\bxray\b|\bvalidation\b|\bverification\b|"
    r"\bdefects?\b|\bbugs?\b|\bregression\b|\b(llm|model|ai|prompt|rag|agent)s? (evaluat\w+|evals?)\b|\bevaluation (system|methodolog\w+|framework|pipeline|harness|tooling|dataset)s?\b|"
    r"\bevals\b|\bhallucinat\w+|\bred[- ]team\w*|\bgolden sets?\b|\brelease readiness\b")
_NOT_QA = re.compile(r"(?i)\ba/b test\w*|\btest and learn\b|\b(drug|background|skills?|aptitude|typing|covid) test\w*|\bcontest\w*|\btestimon\w+")
_TESTWORD = _QA_LINE
_OTHER_JOB = re.compile(
    r"(?i)\b\d+\s*\+?\s*(?:-\s*\d+\s*\+?\s*)?(?:years?|yrs?)[^.;:]{0,70}\b(customer (support|success|service)|technical support|support (experience|role|engineer\w*)|"
    r"account management|pre-?sales|sales (experience|engineer\w*)|(program|project|product|people) management|software (development|engineering)|"
    r"(front|back)[- ]?end|full[- ]?stack|system administration|sysadmin|devops|solutions? (engineer\w*|architect\w*)|"
    r"data (engineering|science)|business analy\w+|machine learning|ml engineering|cyber ?security|security (engineering|operations)|"
    r"help ?desk|it support|technical writing|scrum master|recruit\w+|legal|law|clinical|nursing|teaching)\b")
_DEV_LINE = re.compile(
    r"(?i)\b((front|back)[- ]?end development|full[- ]?stack (development|engineer\w*|developer)|proficien\w+ (in|with) (react|angular|vue|next\.js)|"
    r"(react|angular|vue|aem|salesforce|sharepoint|\.net|java|python) (forms )?(development|developer) experience|software architecture)\b")


_TEST_TERMS = re.compile(
    r"(?i)\b(selenium|playwright|cypress|appium|testng|junit|pytest|cucumber|postman|rest[- ]?assured|jmeter|testrail|sdet|qa|quality assurance|"
    r"test automation|automated test\w*|automation framework|test cases?|test plans?|test strateg\w+|test scripts?|regression|manual testing|"
    r"api testing|functional testing|end[- ]to[- ]end test\w*|exploratory testing|uat|defects?|llm evaluation|model evaluation|evals)\b")


def testing_text(raw):
    """Cheap first look at a raw description: does it talk about testing in at least four different ways?
    Used to notice testing jobs whose title says something else, before the careful requirements check."""
    return len({m.lower() for m in _TEST_TERMS.findall(raw[:20000])}) >= 4


def ece_fit(lines, strict=False):
    """True when the requirements of a posting describe software-testing work a QA automation engineer does:
    testing shows up in at least two requirement lines and a third of them, no line asks for years in another
    profession, and it is not a development job. Unreadable requirements are not a fit."""
    req = requirements(lines, limit=60, width=10000)
    if len(req) < 3:
        req = [ln[2:].strip() for ln in lines if ln.startswith("• ")]
    if len(req) < 3:
        return False
    qa = [l for l in req if _QA_LINE.search(_NOT_QA.sub(" ", l))]
    if len(qa) < (3 if strict else 2) or len(qa) / len(req) < (0.4 if strict else 0.25):
        return False                                   # strict: the title gave no hint, so the requirements must be clearer
    for l in req:
        if not _TESTWORD.search(l) and (_OTHER_JOB.search(l) or _DEV_LINE.search(l)):
            return False
    return True


# ---------- consulting / staffing firms ----------
# Crystal wants (almost) no postings from consulting, IT-outsourcing or staffing companies (2026-12-28).
# A company counts when its name says so, when it is on config consulting_companies, or when the posting's
# own words show a body-shop placement (C2C, H-1B transfer, "for our client"). config consulting_keep wins over all.
_CONSULT_NAME = re.compile(r"(?i)\b(consult\w*|staffing|recruit\w*|talent|manpower|placements?|hires?|it careers|infotek|infotech)\b")
_CONSULT_TEXT = re.compile(
    r"(?i)\b(c2c|corp(?:oration)?[- ]to[- ]corp(?:oration)?|h-?1b transfers?|w-?2 only|only w-?2|prime vendor|end[- ]client)\b|"
    # "for our client's team" is a placement; "join our Client QA team" (PlayStation) is not, hence lower case only
    r"(?-i:\b(?i:for|at|join|joining|on behalf of) (?:our|a) client(?:'s|\u2019s)?(?!s)\b(?! (?:qa|team|partners|success|services)\b)|\b(?i:our) client (?:is|has|seeks|is seeking|requires|needs)\b)")


def _name_re(names):
    names = [n.strip().lower() for n in names or [] if n and n.strip()]
    return re.compile(r"(?i)(?<![a-z0-9])(?:" + "|".join(re.escape(n) for n in names) + r")(?![a-z0-9])") if names else None


class Consulting:
    def __init__(self, cfg):
        self.names = _name_re(cfg.get("consulting_companies"))
        self.keep = _name_re(cfg.get("consulting_keep"))

    def why(self, company, text=""):
        """'name' / 'list' / 'text' when the posting comes from a consulting or staffing firm, else ''."""
        c = company or ""
        if self.keep and self.keep.search(c):
            return ""
        if _CONSULT_NAME.search(c):
            return "name"
        if self.names and self.names.search(c):
            return "list"
        if text and _CONSULT_TEXT.search(text[:20000]):
            return "text"
        return ""
