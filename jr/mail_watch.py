"""Optional: a quick look at the application inbox every few minutes, so an interview invitation reaches Slack in
minutes instead of at the next scheduled helper run.

Off unless GMAIL_USER and GMAIL_APP_PASSWORD are set. Read only (the folder is opened read-only, nothing is marked,
moved or sent). This repository is public: nothing about a mail is ever printed or saved, only that the private
helper was started. The helper reads the mail itself and decides what to post; this file only decides whether it
is worth starting it now. The rules below mirror the helper's (engine/mail/watch.ts in the private repository);
when they drift, the helper's scheduled check still catches the mail a few hours later.
"""
import email, imaplib, os, re, time
from email.header import decode_header, make_header

INVITE = re.compile(
    r"\b((would|'d|we'd|i'd) (like|love) to (schedule|set up|invite|arrange|speak|chat|talk|connect|meet|move)|invit(e|ing) you (to|for)"
    r"|are you (available|free)|(your|some|of your) availability|(what|which) (times?|days?) (work|works|are you)"
    r"|(select|choose|pick|book|find|reserve) (a|your) (time|slot)"
    r"|schedul(e|ing) (a|an|your|some|the) (time|call|interview|chat|conversation|meeting|phone|video|session|intro)"
    r"|phone (screen|interview)|screening (call|interview)|video interview|on-?site interview"
    r"|interview (invitation|request|confirmation|details|schedule)"
    r"|(technical|online|skills?|coding|written|take[- ]home) (assessment|test|challenge|exercise|assignment)|take[- ]home"
    r"|(complete|finish) (the|this|your|an?) (assessment|test|challenge|questionnaire)"
    r"|next (step|round|stage) (is|will be|would be|in (the|our) (interview|hiring))"
    r"|mov(e|ed|ing) (you )?(forward|on|ahead) (to|with your|with you|in (the|our))|proceed(ing)? to the next|advanc(e|ed|ing) (you )?to"
    r"|shortlisted|(extend|make) you an offer|offer letter"
    r"|(let (us|me) know|share|send|provide|confirm) (us |me )?(your|you're|some|a few)? ?(availability|available times|times that work)"
    r"|arrange a (suitable |convenient )?(time|call)|still interested in|haven'?t heard back|tried to (reach|get in touch|contact)"
    r"|get you on the schedule|reply to confirm|invite you to (complete|take|participate))\b"
    r"|\b(calendly\.com|goodtime\.io|cal\.com/|savvycal\.com|chilipiper\.com|youcanbook\.me|zcal\.co|calendar\.app\.google|modernloop\.io"
    r"|hackerrank\.com|codility\.com|codesignal\.com|testgorilla\.com|coderpad\.io|karat\.(com|io)|hirevue\.com)", re.I)
CALENDAR = re.compile(r"^\s*((updated )?invitation|accepted|declined|proposed new time|new event)\s*:|invitation from google calendar", re.I)
SUBJECT = re.compile(r"\b(interview|phone screen|screening call|next steps?|availability|assessment|schedule (a|some) time|still interested)\b", re.I)
REJECTION = re.compile(r"\b(not (to )?(move|moving|be moving) forward|(move|moving|moved|proceed|proceeding) forward with (other|another)|(forward with|pursue|pursuing|selected|chosen) other candidates"
                       r"|decided to pursue (other|another|different|candidates)|not been selected|position has been filled|no longer under consideration|will not be (moving|proceeding)"
                       r"|won'?t be (moving|proceeding)|regret to inform|not (a|the right) (fit|match) at this time|unable to offer you)\b", re.I)
RECEIVED = re.compile(r"\b(thank(s| you) for (applying|your application|your interest|submitting)|application\b.{0,60}\b(has been|was|is) (received|submitted)"
                      r"|application (has been )?received|we('ve| have) received your application|we received your application)\b", re.I)
BULK = re.compile(r"@([\w-]+\.)*(linkedin\.com|careerswift\.\w+|indeed\.com|glassdoor\.com|ziprecruiter\.com|medium\.com|substack\.com|dice\.com"
                  r"|monster\.com|wellfound\.com|jobright\.ai|simplify\.jobs|lensa\.com)\b|\b(newsletter|digest|job alert|careerswift|contractjobs)\b", re.I)
PITCH = re.compile(r"\b((excellent|great|exciting|immediate|urgent|hot) (job )?opportunity|opportunity for the position|w-?2|c2c|open role|full ?time position"
                   r"|contract position|job opportunity|new opportunity|is shared with you|job (opening|requirement)|requirement for|immediate (need|hire)"
                   r"|urgent(ly)? hiring)\b|\|\|", re.I)
PITCH_BODY = re.compile(r"\b(job title|position|role|duration|location|client|rate|visa|work authorization|experience)\s*:|\b(w-?2|c2c|corp[- ]to[- ]corp|1099)\b"
                        r"|(share|send) (me )?(your|an) updated resume|\b(direct|implementation) client\b", re.I)
CONDITIONAL = re.compile(r"\b(if your (qualifications?|background|profile|experience|skills?|application|resume)"
                         r"|if (you are|you're) (selected|chosen|shortlisted|a (good |strong |potential )?(fit|match))|if (we|there is|there's|it is|it's)\b"
                         r"|should (you|your|we) (be|meet|match|qualif)|in the event|once (we|our)|after (we|our) (review|team)"
                         r"|(qualified|selected|shortlisted|successful) (candidates|applicants)|candidates (who|whose|that)|only (those|candidates|applicants)"
                         r"|typically|usually|our (interview|hiring) process)", re.I)
DIRECT = re.compile(r"\b(are you (available|free)|(can|could) you (do|make|join|meet|hop)\b[^.?!]{0,40}\b(call|zoom|chat|meeting|interview|teams|phone|minutes|video)|would you be (available|free|open)|"
                    r"let me know (if|when|what|which)\b[^.?!]{0,60}\b(minutes|time|call|chat|talk|availability|available|works?)|when (are|would) you (be )?(available|free))\b", re.I)
# direct next steps the rules above have no words for
MORE = re.compile(r"\b((can|could|shall) we (talk|speak|chat|connect|meet)|do you have \d+ minutes|let'?s (talk|chat|meet|connect)\b|extend (you )?an offer|send (over |us |me )*your salary|invite you to\b[^.?!]{0,60}\b(interview|call|conversation|chat)|(time|available|availability) for a (quick |brief |short )?(call|chat|conversation)|"
                  r"(selected|moved?|moving|advanc\w+|proceed\w*) (you )?(for|to|on to|into) the next (round|step|stage)|(pleased|happy|delighted|excited) to offer you|"
                  r"offer you the (position|role|job)|call me back|give me a call|tried (calling|to call|to reach) you|"
                  r"(what (is|are)|share|confirm|tell us|let us know|provide) your (salary|compensation|pay) (expectations?|requirements?|range)|"
                  r"(proceed|move forward) with (a |the |your )?(background|reference) check|"
                  r"(when|what) (would|is|'s) (be )?a good time|good time (to|for a) (connect|talk|speak|chat|call|meet)|(hop|jump|get) on a (quick |brief |short )?(call|chat|zoom)|"
                  r"(discuss|talk about|go over) (the|this) (role|position|opportunity|job)\b[^.?!]{0,40}\b(with you|over the phone|on a call|by phone)|best (number|time|way) to reach you|"
                  r"(would like|want|happy|pleased) to proceed with your (application|candidacy)|earliest (possible )?start date|"
                  r"(complete|finish|fill (out|in)|return) (the|this|your|an?) (attached |enclosed |following |short |brief |online )+(assessment|test|challenge|questionnaire|form)|"
                  r"are you (open to|interested in|up for) (a|an) (quick |brief |short |initial |introductory )?(conversation|call|chat|interview)|let me know a time|"
                  r"record (a|your) (short |brief |quick )?(video|audio)|(one[- ]way|recorded|asynchronous) (video )?interview)\b", re.I)
HERS = re.compile(r"\b(your (application|candidacy)|you applied|you('ve| have) applied|your interest in)\b", re.I)


def worth_a_look(sender, subject, text):
    """True when the helper would show this mail as an invitation or next step (same order of rules as the helper)."""
    text = (text or "")[:6000]
    t = f"{subject}\n{text}"
    if CALENDAR.search(subject or "") and not BULK.search(sender or ""):
        return True
    if BULK.search(sender or "") or REJECTION.search(t):
        return False
    if not HERS.search(t) and (PITCH.search(subject or "") or len(PITCH_BODY.findall(t)) >= 3):
        return False
    # a sentence with "if we ..." or "typically" is dropped unless it asks her something directly
    said = subject + "\n" + "\n".join(x for x in re.split(r"(?<=[.!?])\s+|\n{2,}", text) if not CONDITIONAL.search(x) or DIRECT.search(x) or MORE.search(x))
    if INVITE.search(said) or DIRECT.search(said) or MORE.search(said):
        return True
    if re.search(r"\bunfortunately\b", t, re.I):
        return False
    if RECEIVED.search(t) and not re.search(r"\binterview\b", subject or "", re.I):
        return False
    return bool(SUBJECT.search(subject or "") or re.search(r"\binterview(s|ing|ed)?\b", said, re.I))


def _text(msg):
    out = []
    for part in msg.walk():
        if part.get_content_type() not in ("text/plain", "text/html"):
            continue
        try:
            body = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", "replace")
        except Exception:
            continue
        if part.get_content_type() == "text/html":
            body = re.sub(r"(?is)<(style|script)\b.*?</\1>", " ", body)
            body = re.sub(r"(?s)<[^>]+>", " ", body)
        out.append(body)
        if part.get_content_type() == "text/plain" and body.strip():
            break
    return re.sub(r"[ \t\r]+", " ", " ".join(out))


class MailWatch:
    def __init__(self, dispatch, busy=None):
        self.user = (os.getenv("GMAIL_USER") or "").strip()
        self.pw = (os.getenv("GMAIL_APP_PASSWORD") or "").replace(" ", "").strip()
        self.dispatch = dispatch
        self.on = bool(self.user and self.pw and dispatch)
        self.last = None                  # highest mail number seen; the first look only notes where the inbox ends
        self.next = 0.0
        self.pending = False
        self.busy = busy or (lambda: False)   # a full run of the helper is going: it reads mail itself; wait
        self.last_start = 0.0
        print(f"mail watch: {'on' if self.on else 'off (GMAIL_USER / GMAIL_APP_PASSWORD not set)'}", flush=True)

    def _new(self):
        m = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=30)
        try:
            m.login(self.user, self.pw)
            m.select("INBOX", readonly=True)
            _, d = m.uid("search", None, "ALL" if self.last is None else f"UID {self.last + 1}:*")
            uids = [int(x) for x in (d[0] or b"").split()]
            if self.last is None:
                self.last = max(uids, default=0)
                # a mail that arrived while no process was looking (the hand-over): the newest few are read as new
                # when they came in the last twenty minutes
                recent = []
                for u in sorted(uids)[-10:]:
                    try:
                        _, f = m.uid("fetch", str(u), "(INTERNALDATE)")
                        when = imaplib.Internaldate2tuple(next(p for p in f if isinstance(p, bytes)))
                        if when and time.time() - time.mktime(when) < 1200:
                            recent.append(u)
                    except Exception:
                        pass
                if not recent:
                    return False
                self.last = min(recent) - 1
                uids = recent
            hot = False
            for u in sorted(x for x in uids if x > self.last)[:40]:
                _, f = m.uid("fetch", str(u), "(BODY.PEEK[]<0.40000>)")
                raw = next((p[1] for p in f if isinstance(p, tuple)), b"")
                msg = email.message_from_bytes(raw)
                head = lambda k: str(make_header(decode_header(msg.get(k) or "")))
                try:
                    hot = worth_a_look(head("From"), head("Subject"), _text(msg)) or hot
                except Exception:
                    hot = True            # a mail we cannot read is worth the helper's look
                self.pending = self.pending or hot      # kept even if a later mail's fetch fails
                self.last = max(self.last, u)
            return hot
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def tick(self, every=300):
        """Call often; looks at most every `every` seconds. Never raises, never prints anything about a mail."""
        if not self.on or time.time() < self.next:
            return
        self.next = time.time() + every
        try:
            self.pending = self._new() or self.pending
            if self.pending and time.time() - self.last_start >= 600 and not self.busy():   # one start per 10 min, none during a full run
                self.dispatch({"act": "mail"})
                self.pending, self.last_start = False, time.time()
                print("mail watch: helper started", flush=True)
        except Exception as e:
            print(f"mail watch: {type(e).__name__}", flush=True)           # the type only: messages can carry an address
            self.next = time.time() + 900
