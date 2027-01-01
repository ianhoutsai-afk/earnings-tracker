"""Only explicit issuer release dates. Calls, reporting periods and estimates are not releases."""

from datetime import date, timedelta
import re
from lxml import html
from official_sources import DATE, _date

DAY = rf"(?:{DATE}|\d{{4}}-\d{{2}}-\d{{2}})"
WEEKDAY = r"(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+)?"
RESULT = r"(?:financial(?: and operating)? results|earnings|results)"
QUARTER = r"(?:first|second|third|fourth)[- ]quarter|Q[1-4]|[1-4]Q"
UNCERTAIN = re.compile(
    r"tentativ|provisional|estimat|subject to|expect(?:ed|s)?\b|anticipat|preliminary|approximate date|pending|on or (?:about|before)|no later|\bby\b|\bmay change",
    re.I,
)
WITHDRAWN = re.compile(
    r"\b(?:postpon|reschedul|cancel|delay)(?:es|s|led|ed|ing)?\s+(?:(?:our|its|the|release of|quarterly|fourth|first|second|third|quarter|full.year|fiscal|20\d\d|Q[1-4])\s+){0,8}(?:earnings|financial results)|(?:earnings|financial results)(?: release| announcement)? (?:has been |was |is |will be )?(?:postponed|rescheduled|cancelled|delayed)\b",
    re.I,
)
OPEN = r"(?:pre-market open|prior to (?:the )?market open|before (?:the )?(?:(?:U\.S\. )?financial )?markets? opens?|before the New York Stock Exchange opens)"
CLOSE = r"after (?:the )?market clos(?:e|es)"
PREDICATE = re.compile(
    rf"\b(?:(?:will (?:now )?|(?:is|are) scheduled to )(?:post|report|release|announce|publish|issue) |to (?:report|release|announce) )"
    rf"(?P<object>[^!?;.]{{0,95}}?)\b{RESULT}\b|"
    rf"\b(?:financial(?: and operating)? results|earnings(?: release)?|quarterly results) will be (?:issued|released|announced|posted|available)\b|"
    rf"\b(?:{QUARTER}) \d{{4}} results\s*:\s*to be announced\b",
    re.I,
)
DATES = re.compile(rf"\b{DAY}\b", re.I)


def _normalise(document):
    if isinstance(document, bytes) or re.search(r"<[a-zA-Z][^>]*>", document):
        tree = html.fromstring(
            document.encode() if isinstance(document, str) else document
        )
        for node in tree.xpath("//script|//style|//noscript"):
            node.drop_tree()
        document = " ".join(tree.itertext())
    text = " ".join(document.split())
    return re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", text, flags=re.I)


def _session(before, after):
    timing = (
        before
        + " "
        + re.split(
            r"\b(?:call|conference|webcast|host|and|then)\b|[.!?]\s",
            after[:65],
            maxsplit=1,
            flags=re.I,
        )[0]
    )
    if re.search(OPEN, timing, re.I):
        return "BMO"
    if re.search(CLOSE, timing, re.I):
        return "AMC"
    return None


def _period(text):
    match = re.search(
        rf"(?i)\b({QUARTER})(?: and full[- ]year)? (?:fiscal )?(\d{{4}})\b", text
    )
    if not match:
        return None
    q = match[1].lower().split("-")[0].split(" ")[0]
    number = {"first": "1", "second": "2", "third": "3", "fourth": "4"}.get(
        q, q.strip("q")
    )
    return match[2] + "Q" + number


def parse_expected_release(
    document, today, *, reject_conflicts=False, include_period=False
):
    text = _normalise(document)
    if WITHDRAWN.search(text):
        if reject_conflicts:
            raise ValueError("Release may have been withdrawn")
        return None
    candidates = {}
    periods = {}

    def add(raw, session=None, period=None):
        try:
            day = (
                date.fromisoformat(raw)
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw)
                else _date(raw)
            )
        except ValueError:
            return
        if today <= day <= today + timedelta(days=180):
            if period:
                periods.setdefault(day.isoformat(), set()).add(period)
            times = candidates.setdefault(day.isoformat(), set())
            if session:
                times.add(session)

    for m in PREDICATE.finditer(text):
        prefix = re.split(r"[.!?]\s+", text[max(0, m.start() - 95) : m.start()])[-1]
        obj = m["object"] or ""
        if (
            UNCERTAIN.search(m[0])
            or UNCERTAIN.search(prefix)
            or re.search(
                r"\b(?:plans?|intend[s]?|hopes?|aims?|may|could|likely|scheduled|unlikely|not|proposes?|anticipated|forecast|targeting)\s*$",
                prefix,
                re.I,
            )
        ):
            continue
        if re.search(
            r"clinical|trial|product|conference|\bcall\b|webcast|guidance|dividend|operating statistics|discuss|date of",
            obj,
            re.I,
        ):
            continue
        if not re.search(
            r"financial|earnings|quarter|fiscal|full.year|Q[1-4]", m[0], re.I
        ) and not re.search(
            "earnings|financial results",
            text[max(0, m.start() - 115) : m.start()],
            re.I,
        ):
            continue
        tail = text[m.end() : m.end() + 290]
        # Skip a fiscal period only when explicitly introduced as such.
        tail = re.sub(
            rf"^\s*for (?:the |its )?[^.;]{{0,55}}?(?:ended|ending) {DAY}\s*,?",
            " ",
            tail,
            flags=re.I,
        )
        when = DATES.search(tail)
        if not when:
            continue
        before, after = tail[: when.start()], tail[when.end() :]
        if re.search(
            r"(?i)(?:cancelled|postponed|rescheduled|previously planned|delayed|withdrew)",
            prefix,
        ):
            continue
        # A clock abbreviation followed by a US time zone is not a sentence end.
        boundary_text = re.sub(
            r"(?i)\b(\d{1,2}:\d{2}) ([ap])\.m\.(?= (?:Eastern|Central|Mountain|Pacific) time\b)",
            r"\1 \2m",
            before.replace("U.S.", "US"),
        )
        if UNCERTAIN.search(before) or re.search(
            r"conference|call\b|webcast|meeting|clinical|dividend|trial|preliminary|discuss|\b(?:period|year|quarter) end|[!?]|\.\s+(?-i:[A-Z])",
            boundary_text,
            re.I,
        ):
            continue
        if re.search(
            r"(?i)^\s*[,(-]?\s*(?:tentativ|provisional|subject to|or\b|through\b|estimated|to \w+ \d)",
            after,
        ):
            continue
        if not re.search(rf"\b(?:on|{OPEN}|{CLOSE})\s+{WEEKDAY}$", before, re.I):
            continue
        add(when[0], _session(before, after), _period(m[0]))

    # A dated list of calls is insufficient. Bind compact quarter rows only
    # to an explicit results-release statement immediately before the list.
    for anchor in re.finditer(
        r"\bwill (?:issue|release|announce) (?:its |our )?(?:20\d\d(?: and 20\d\d)? )?"
        r"quarterly financial results(?: via press release)?"
        r"(?: at (?:approximately )?\d{1,2}(?::\d{2})? [ap]\.m\. (?:\(ET\)|ET))?"
        r" on the following dates:",
        text,
        re.I,
    ):
        if UNCERTAIN.search(text[max(0, anchor.start() - 65) : anchor.start()]):
            continue
        block = text[anchor.end() : anchor.end() + 700]
        position = 0
        rows = []
        while row := re.compile(
            rf"\s+([1-4])Q(\d{{2}})\s*[-–—:]\s*{WEEKDAY}({DAY})"
            r"(?: \((?:previously announced|updated)\))?",
            re.I,
        ).match(block, position):
            rows.append((row[3], "20" + row[2] + "Q" + row[1]))
            position = row.end()
        if not rows or re.match(
            r"\s*(?:or\b|to\b|[-–—/]|\(|\dQ)", block[position:], re.I
        ):
            continue
        if UNCERTAIN.search(block[: position + 60]) or re.search(
            r"cancel|postpon|reschedul|proposed", block[: position + 60], re.I
        ):
            continue
        for raw, period in rows:
            add(raw, period=period)

    # Only the explicit statement linking results to an entire dated list
    # permits using the corresponding quarter rows, never a call list alone.
    for anchor in re.finditer(
        r"(?i)(?:quarterly )?financial results will be (?:released|announced) [^.]{0,36}(?:a\.m\.|am|p\.m\.|pm).{0,18}on (?:the dates noted above|the day of the associated conference call)",
        text,
    ):
        block = text[max(0, anchor.start() - 700) : anchor.start()]
        if UNCERTAIN.search(block):
            continue
        for row in re.finditer(
            rf"(?i)\b({QUARTER})(?: and full[- ]year)? (\d{{4}})\s*[-–—:]\s*{WEEKDAY}({DAY})",
            block,
        ):
            add(row[3], period=_period(row[0]))
    # A short date may only reuse a fully written date in the same passage
    # if the release itself specifies the identical month and day.
    for m in re.finditer(
        rf"(?i)financial(?: and operating)? results will be released ({OPEN}|{CLOSE}) on ([A-Za-z]+\.?) (\d{{1,2}})\b(?!,? \d{{4}})",
        text,
    ):
        context = text[max(0, m.start() - 300) : m.start()]
        full = re.findall(rf"(?i)\b{re.escape(m[2])} {m[3]},? \d{{4}}\b", context)
        if (
            len(set(full)) == 1
            and not UNCERTAIN.search(context[-55:])
            and not UNCERTAIN.search(text[m.end() : m.end() + 24])
        ):
            add(full[0], _session(m[1], ""))

    # Only bind a call date when the very next sentence explicitly ties the
    # quarterly performance report to that morning. No market session implied.
    for m in re.finditer(
        rf"\bconference call with (?:investment )?analysts at \d{{1,2}}:\d{{2}} a\.m\. E[DS]?T on {WEEKDAY}({DAY})\. "
        rf"The purpose of the call is to provide an update on [^.?!]{{1,60}} results, as reflected in "
        rf"the company[’']s (?:{QUARTER})(?: and full year)? 20\d\d performance report, to be issued that morning\.",
        text,
        re.I,
    ):
        if not UNCERTAIN.search(text[max(0, m.start() - 90) : m.end()]):
            add(m[1])

    # Calendar labels must bind directly to the date, not merely share a page.
    for pattern in [
        rf"\b(?:next (?:quarterly )?)?earnings release(?: date)?(?: (?:&|and) conference call)?\s*[:–-]?\s*{WEEKDAY}(?P<day>{DAY})",
        rf"\bupcoming events?\s+(?P<day>{DAY})\s+(?:{QUARTER}) (?:[\w,&-]+ |inc\. |corp\. ){{0,9}}earnings release\b(?! (?:conference|call|webcast|date|estimate))",
    ]:
        for m in re.finditer(pattern, text, re.I):
            # Page furniture on an already-issued report is not a release notice.
            if re.search(
                r"(?i)\bpage \d+ (?:of|/) \d+ (?:[1-4]Q\d{2,4} |Q[1-4] \d{4} )?$",
                text[max(0, m.start() - 50) : m.start()],
            ):
                continue
            if UNCERTAIN.search(text[max(0, m.start() - 65) : m.end() + 25]):
                continue
            if re.match(
                r"\s*(?:or |conference|call|webcast|to be confirmed)",
                text[m.end() :],
                re.I,
            ):
                continue
            add(m["day"], period=_period(text[max(0, m.start() - 25) : m.end()]))
    if len(candidates) > 1 and all(len(periods.get(d, ())) == 1 for d in candidates):
        ordered = [next(iter(periods[d])) for d in sorted(candidates)]
        if ordered == sorted(set(ordered)):
            first = min(candidates)
            candidates = {first: candidates[first]}
    if len(candidates) > 1 and reject_conflicts:
        raise ValueError("Conflicting dates")
    if len(candidates) != 1:
        return None
    key, times = next(iter(candidates.items()))
    event = dict(
        date=key,
        bmo_amc=next(iter(times)) if len(times) == 1 else None,
        eventType="earnings_release",
    )
    if include_period and len(periods.get(key, ())) == 1:
        event["period"] = next(iter(periods[key]))
    return event
