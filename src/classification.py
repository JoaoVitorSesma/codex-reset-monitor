"""Deterministic classification of public usage announcements."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Iterable

from common import PACIFIC, Assessment, Signal, normalize_language, parse_dt

TRUSTED_USERNAMES = {
    "OpenAI_Support",
    "logankilpatrick",
    "sama",
}

SOURCE_TRUST = {
    "help": 100,
    "community_official": 92,
    "community": 35,
    "tracker": 85,
    "tracker_secondary": 82,
    "resetnote": 82,
    "tracker_tibo": 95,
    "claude_status": 100,
    "claude_changelog": 100,
    "claude_help": 100,
}

BANKED_PATTERNS = [
    r"\bbanked reset\b",
    r"\bsaved reset\b",
    r"\bfull banked reset\b",
    r"\breset credit\b",
    r"\bredeem(?:able)? reset\b",
]

PLAN_RESET_COMPLETION = re.compile(
    r"(plus|pro|business) reset (?:(?:got|was) (?:a bit )?stuck,? but (?:it is |it's )?|is )done now"
)

COMPLETED_PATTERNS = [
    r"\b(?:have|has|we'?ve|i'?ve) reset\b",
    r"\busage limits? (?:have|has) been reset\b",
    r"\breset (?:has been )?propagated\b",
    r"\bit is done\b",
    r"\bbrand new usage\b",
    r"\breset(?:ting)? usage (?:now|for all|for everyone)\b",
    r"\bglobal (?:codex )?(?:quota )?reset\b",
    r"\bhard reset\b",
]

FUTURE_PATTERNS = [
    r"\breset incoming\b",
    r"\bwill (?:do|land|have|receive|reset)\b",
    r"\bwill be reset\b",
    r"\breset .* within (?:the next )?(?:hour|few hours|minutes)\b",
    r"\blanding\b",
    r"\breset .* (?:today|tonight|tomorrow)\b",
    r"\blittle surprise .* tomorrow\b",
]

FUTURE_MARKER_PATTERNS = [
    r"\bwill\b",
    r"\bgoing to\b",
    r"\bincoming\b",
    r"\blater\b",
    r"\btonight\b",
    r"\btomorrow\b",
    r"\bwithin\b",
    r"\blands?\b",
    r"\blanding\b",
    r"\bsoon\b",
    r"\babout to\b",
]

AUTOMATIC_EVENT_PATTERNS = [
    r"\bwe will reset\b",
    r"\bwe are resetting\b",
    r"\bwe have reset\b",
    r"\busage limits? (?:have|has) been reset\b",
    r"\breset (?:has been )?propagated\b",
    r"\breset incoming\b",
    r"\bbrand new usage (?:for|to)\b",
    r"\breset(?:ting)? usage (?:now|for all|for everyone)\b",
    r"\ball reset for everyone\b",
    r"\breset button (?:was )?pressed\b",
    r"\bglobal (?:codex )?(?:quota )?reset\b",
    r"\bhard reset\b",
]

BANKED_EVENT_PATTERNS = [
    r"\b(?:we will|we are|we have|i will|they will)\s+(?:give|grant|load|issue|add|provide)\b.{0,100}\bbanked reset\b",
    r"\b(?:all paid|all users|everyone)\b.{0,80}\bwill (?:have|receive|get)\b.{0,80}\bbanked reset\b",
    r"\bloading (?:a |one )?banked reset\b",
    r"\b(?:banked reset|reset credit)\b.{0,40}\b(?:has been|is being|will be)\s+(?:granted|issued|loaded|added)\b",
    r"\b(?:granted|issued|loaded|added)\b.{0,80}\b(?:banked reset|reset credit)\b",
    r"\bmanual reset credit\b.{0,80}\bgranted\b",
]

NON_ANNOUNCEMENT_PATTERNS = [
    # Documentation / support guidance.
    r"\bfor example\b",
    r"\bhow banked (?:codex )?resets work\b",
    r"\bif your weekly usage\b",
    r"\byour next weekly reset\b",
    r"\btroubleshooting for missing resets\b",
    r"\bexisting guidance\b",
    r"\bhelp center article\b",
    r"\bthanks for following up\b",
    r"\bplease (?:contact|reach out to) support\b",
    r"\breach out to openai support\b",
    r"\bif (?:the )?issue still persists\b",
    r"\bcorrect account/workspace\b",
    r"\brefresh the usage page\b",
    r"\bintended to be account-level\b",
    r"\beligible users should be able to\b",

    # Bug reports / diagnostic discussions about ordinary reset windows.
    r"\bbug report\b",
    r"\bwhat issue are you seeing\b",
    r"\bincorrect .*reset time\b",
    r"\bdifferent reset times\b",
    r"\blocal os time\b",
    r"\busage graph\b",
    r"\banalytics page\b",
    r"\b5-hour (?:codex / work )?usage limit\b",

    # Complaints and post-mortems are not announcements.
    r"\bdecreased codex usage limits\b",
    r"\bfailure report\b",
    r"\btoken abuse\b",
    r"\bwasted .*tokens\b",
]

GLOBAL_SCOPE_PATTERNS = [
    r"\bglobal\b",
    r"\bshared\b",
    r"\ball paid\b",
    r"\ball accounts\b",
    r"\ball users\b",
    r"\ball .*codex.*users\b",
    r"\beveryone\b",
    r"\bacross codex(?: and chatgpt work)?\b",
    r"\bplus,?\s+pro\s+and\s+business users\b",
]

NEGATIVE_PATTERNS = [
    r"\bi think\b",
    r"\bdoes anyone\b",
    r"\banyone else\b",
    r"\bi wish\b",
    r"\bmy reset\b",
    r"\bmissing reset\b",
    r"\bdid not receive\b",
    r"\bdid anyone\b",
    r"\bno schedule\b",
]

RESET_ACTION_PATTERNS = [
    r"\breset\b",
    r"\bbrand new usage\b",
    r"\brestore(?:d|s|ing)? usage\b",
    r"\breplenish(?:ed|ing)?\b",
]


def is_non_announcement_context(signal: Signal, text: str) -> bool:
    if signal.source_kind in {"tracker", "tracker_secondary", "tracker_tibo"}:
        return False
    return contains_any(text, NON_ANNOUNCEMENT_PATTERNS)


def strong_automatic_event_assertion(text: str) -> bool:
    return contains_any(text, AUTOMATIC_EVENT_PATTERNS)


def strong_banked_event_assertion(text: str) -> bool:
    return contains_any(text, BANKED_EVENT_PATTERNS)


def contains_any(text: str, patterns: Iterable[str]) -> bool:
    return any(re.search(pattern, text, flags=re.I) for pattern in patterns)


def trusted_community_context(signal: Signal) -> bool:
    username = (signal.username or "").lower()
    trusted_usernames = {name.lower() for name in TRUSTED_USERNAMES}
    if username in trusted_usernames:
        return True

    lower = normalize_language(f"{signal.text} {signal.raw}")
    tibo_attribution = (
        "x.com/thsottiaux" in lower
        or "twitter.com/thsottiaux" in lower
        or "@thsottiaux" in lower
        or re.search(r"\btibo\s+@thsottiaux\b", lower)
    )
    if not tibo_attribution:
        return False

    # A random Community post mentioning Tibo must not inherit official trust.
    # Only a repost that actually contains reset-announcement language does.
    return (
        strong_automatic_event_assertion(lower)
        or strong_banked_event_assertion(lower)
    )


def source_trust(signal: Signal) -> int:
    if signal.source_kind == "community" and trusted_community_context(signal):
        return SOURCE_TRUST["community_official"]
    return SOURCE_TRUST.get(signal.source_kind, 20)


def extract_scope(text: str) -> str:
    lower = text.lower()
    if contains_any(lower, GLOBAL_SCOPE_PATTERNS):
        paid_scope = (
            "paid" in lower
            or ("plus" in lower and "pro" in lower and "business" in lower)
        )
        return "global_paid" if paid_scope else "global"
    return "unknown"


def extract_expected_at(text: str, created_at: str) -> str | None:
    lower = text.lower()
    dated = re.search(
        r"\b((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}(?:,? (\d{4}))? "
        r"at \d{1,2}(?::\d{2})?\s*[ap]m) (pt|utc)\b", lower,
    )
    if dated:
        if not dated.group(2):
            return None
        dt = parse_dt(dated.group(1))
        zone = PACIFIC if dated.group(3) == "pt" else timezone.utc
        return dt.replace(tzinfo=zone).astimezone(timezone.utc).isoformat() if dt else None
    base = parse_dt(created_at)
    if not base or not re.search(r"\d{1,2}:\d{2}", created_at):
        return None

    m = re.search(r"\bwithin (?:the next )?(\d+)\s*(minute|minutes|hour|hours)\b", lower)
    if m:
        amount = int(m.group(1))
        if amount > 10000:
            return None
        delta = timedelta(minutes=amount) if "minute" in m.group(2) else timedelta(hours=amount)
        return (base + delta).isoformat()

    if re.search(r"\bwithin (?:the next )?(?:hour)\b", lower):
        return (base + timedelta(hours=1)).isoformat()

    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\s*(pt|pst|pdt)\b", lower)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
        if not 1 <= hour <= 12 or minute > 59:
            return None
        ampm = m.group(3)
        if ampm == "pm" and hour != 12:
            hour += 12
        if ampm == "am" and hour == 12:
            hour = 0

        local_base = base.astimezone(PACIFIC)
        day = local_base.date()
        if "tomorrow" in lower:
            day = day + timedelta(days=1)
        candidate = datetime(day.year, day.month, day.day, hour, minute, tzinfo=PACIFIC)

        if candidate.astimezone(timezone.utc) < base - timedelta(hours=2) and "yesterday" not in lower:
            candidate += timedelta(days=1)
        return candidate.astimezone(timezone.utc).isoformat()

    return None


def next_reset_deadline(quote: str, created_at: str) -> datetime | None:
    """Lê o prazo do segundo reset no fuso da publicação, separado da conclusão."""
    parts = re.split(r"[.!] ", normalize_language(quote), maxsplit=1)
    if len(parts) != 2 or not PLAN_RESET_COMPLETION.fullmatch(parts[0]):
        return None
    if not re.fullmatch(
        r"tomorrow there is another (?:one|reset)(?: to celebrate [a-z0-9 -]{1,60})?[.!] "
        r"lands by \d{1,2}(?::\d{2})?\s*[ap]m (?:pt|pst|pdt)[.!]?(?: https://t\.co/[a-z0-9]+)?",
        parts[1],
    ):
        return None
    return parse_dt(extract_expected_at(parts[1], created_at))


LIMIT = r"(?:usage|rate|session|weekly|five-hour|5-hour|token|claude code) limits?|quotas?"
PROMOTION = [
    r"\busage goes twice as far\b",
    r"\b(?:bonus|free|promotional|complimentary) (?:usage |claude |codex )?(?:credits?|tokens?)\b",
    r"\b(?:bonus|double|unlimited|\d+x) (?:\w+ ){0,2}usage\b",
    r"\b(?:giving|granting|offering|receive|get|claim)\b.{0,80}\b(?:extra|additional) (?:\w+ ){0,2}usage\b",
    r"\b(?:usage|credits?|tokens?) (?:promotion|bonus|giveaway)\b",
    r"\b(?:giving|granting|offering|receive|get|claim)\b.{0,65}\b(?:usage credits?|extra tokens?)\b",
]


def offer_window(text: str) -> tuple[str | None, str | None]:
    """Only use a pair of full dates with explicit Pacific times."""
    instant = r"([a-z]{3,9} \d{1,2}, \d{4} at \d{1,2}(?::\d{2})?\s*[ap]m) pt"
    window = re.search(rf"\bfrom {instant} (?:to|through) {instant}\b", text)
    if not window:
        return None, None
    start, end = (parse_dt(part) for part in window.groups())
    if not start or not end or start >= end:
        return None, None
    return (
        start.replace(tzinfo=PACIFIC).astimezone(timezone.utc).isoformat(),
        end.replace(tzinfo=PACIFIC).astimezone(timezone.utc).isoformat(),
    )


CHANGE = [
    rf"\b(?:doubl(?:e|ed|ing)|increas(?:e|ed|ing)|rais(?:e|ed|ing)|reduc(?:e|ed|ing)|lower(?:ed|ing)?|remov(?:e|ed|ing)|lift(?:ed|ing)?)\b.{{0,45}}\b(?:{LIMIT})\b",
    rf"\b(?:{LIMIT})\b.{{0,40}}\b(?:doubled|increased|raised|reduced|lowered|removed|lifted|higher|lower)\b",
    r"\b\d+x (?:higher )?(?:usage |rate )?limits?\b",
]


def assess_exception(signal: Signal, text: str, trust: int, scope: str) -> Assessment | None:
    """Only explicit provider announcements can change a user's usage allowance."""
    if trust < 90 or "?" in text or contains_any(text, NEGATIVE_PATTERNS):
        return None
    if re.search(
        r"\b(?:not|never|may|might|could|would|previously|expired|ended|no longer|for example|"
        r"every (?:five|5) hours|each week|how to|best practices|bug fix|fixed a bug)\b", text
    ):
        return None

    if signal.product == "claude":
        if "affected" in text or "impacted" in text:
            scope = "affected"
        elif "eligible" in text:
            scope = "eligible"
        elif scope == "unknown":
            plans = re.findall(r"\b(?:free|pro|max|ultra|team|enterprise)\b(?=[^.]{0,70}\b(?:plans?|users?|subscribers?)\b)", text)
            if plans:
                scope = "plans:" + ",".join(dict.fromkeys(plans))

    def result(kind: str, status: str, temporal: str = "announced", summary: str = "") -> Assessment:
        expected = None
        if status == "likely" and signal.source_kind == "claude_status":
            expected = extract_expected_at(text, signal.created_at)
        return Assessment(kind, status, scope, trust, temporal, "explicit", expected, summary=summary)

    if signal.product == "claude":
        manual = re.search(
            r"\b(?:giving|granting|granted|issued|added|receive|get|claim|redeem)\b.{0,90}"
            r"\b(?:limit resets?|reset credits?|manual reset|resets? for free)\b"
            r"|\b(?:limit resets?|reset credits?)\b.{0,40}\b(?:available|issued|granted)\b", text
        )
        if manual and not contains_any(text, PROMOTION):
            return result("banked_reset", "banked")

        if re.search(rf"\b(?:{LIMIT})\b", text):
            if re.search(
                rf"\bwe (?:have |just )?reset\b.{{0,65}}\b(?:{LIMIT})\b"
                rf"|\b(?:{LIMIT})\b.{{0,60}}\b(?:have been|has been|were|was) reset\b", text
            ):
                return result("automatic_reset", "confirmed", "completed")
            if re.search(
                rf"\bwe (?:will reset|are resetting)\b.{{0,65}}\b(?:{LIMIT})\b"
                rf"|\b(?:{LIMIT})\b.{{0,60}}\bwill be reset\b", text
            ):
                return result("automatic_reset", "likely", "future")

    if signal.source_kind == "claude_status":
        # Rate-limiting errors during an incident are not a new plan or an offer.
        return None
    changed = contains_any(text, CHANGE)
    temporary = re.search(r"\b(?:limited time|temporarily|promotion|this weekend|until|off-peak|event)\b", text)
    if contains_any(text, PROMOTION) or (temporary and changed and re.search(r"doubl|increas|higher|\dx ", text)):
        benefit = "Uso extra anunciado."
        if re.search(r"\b(?:double[ds]?|doubling|2x|twice as far)\b", text):
            benefit = "Uso em dobro por tempo limitado."
        elif re.search(r"(?:free|bonus|promotional|complimentary) (?:usage )?credits?", text):
            benefit = "Oferta de créditos de uso."
        if re.search(r"\b(?:applies automatically|applied automatically|applies by itself)\b", text):
            benefit += " A aplicação é automática para contas elegíveis."
        offer = result("promotion", "promotion", summary=benefit)
        offer.expected_at, offer.expires_at = offer_window(text)
        return offer
    if changed:
        change = "Mudança nos limites de uso."
        if re.search(r"\b(?:lower|reduc)\w*\b", text):
            change = "Redução nos limites de uso."
        elif re.search(r"\b(?:doubl|increas|rais|higher)\w*\b", text):
            change = "Aumento nos limites de uso."
        return result("limit_change", "limit_change", summary=change)
    return None


def redemption_deadline(text: str, promotion: Assessment) -> str | None:
    """A redemption deadline can be much earlier than the end of a promotion."""
    match = re.search(
        r"\b(?:(?:use|redeem|claim) (?:your |the |a )?(?:banked |limit )?reset (?:by|before)"
        r"|(?:your |the )?(?:banked |limit )?reset expires(?: on)?) "
        r"([a-z]{3,9} \d{1,2})(?:,? (\d{4}))? at (\d{1,2}(?::\d{2})?\s*[ap]m) (pt|utc)\b",
        normalize_language(text),
    )
    if not match:
        return None
    day, year, clock, zone = match.groups()
    start, end = parse_dt(promotion.expected_at), parse_dt(promotion.expires_at)
    if year:
        years = [int(year)]
    elif start and end and 0 < (end - start).days <= 366:
        years = range(start.astimezone(PACIFIC).year, end.astimezone(PACIFIC).year + 1)
    else:
        return None
    candidates = []
    for candidate_year in years:
        dt = parse_dt(f"{day}, {candidate_year} {clock}")
        if dt:
            dt = dt.replace(tzinfo=PACIFIC if zone == "pt" else timezone.utc).astimezone(timezone.utc)
            if year or start <= dt <= end:
                candidates.append(dt.isoformat())
    return candidates[0] if len(candidates) == 1 else None


def assess_benefits(signal: Signal) -> list[Assessment]:
    """Some offers grant both automatic extra usage and separate manual resets."""
    primary = assess_signal(signal)
    benefits = [primary]
    if signal.source_kind == "claude_help" and primary.status == "promotion":
        text = normalize_language(signal.text)
        if re.search(
            r"\b(?:get|receive|granted|plus) (?:one|a|\d+)(?: to (?:three|\d+))? "
            r"(?:(?:fable|weekly|five-hour) )?(?:limit )?resets?\b", text
        ):
            benefits.append(Assessment(
                "banked_reset", "banked", "eligible", primary.confidence, "announced", "explicit",
                summary="O resgate é opcional. Confira a validade em Configurações → Uso antes de usar “Reset for free”.",
            ))
    for benefit in benefits:
        if benefit.status == "banked":
            benefit.expires_at = redemption_deadline(signal.text, primary)
            if benefit.expires_at:
                # The PT clock in the expiry sentence is not a release time.
                benefit.expected_at = None
    return benefits


def assess_resetnote(signal: Signal) -> Assessment:
    """Exige evidência na descrição. Há títulos de conclusão baseados só em relatos."""
    title = re.sub(r"^day [0-9]+ · ", "", normalize_language(signal.title))
    description = normalize_language(signal.text)
    trust = source_trust(signal)
    scope = extract_scope(description)
    if title in {"reset complete", "reset applied", "reset completion confirmed"} and re.fullmatch(
        r"confirmed by (?:the |an )?official (?:reset )?completion (?:post|announcement)"
        r"|tibo confirmed the (?:previous )?(?:global )?reset (?:was|is) complete"
        r"|confirmed by tibo's completion post(?: and user reports[^?]*)?"
        r"|confirmed by a follow-up post saying it had fully rolled out",
        description.split(".", 1)[0],
    ):
        return Assessment("automatic_reset", "confirmed", scope, trust, "completed", "explicit")
    if title == "reset mostly rolled out" and description.startswith(
        "tibo reported that the reset had mostly propagated."
    ):
        # "No global completion time" não identifica o público atendido.
        return Assessment("automatic_reset", "likely", "unknown", trust, "ongoing", "explicit")
    if title == "reset announced" and description.startswith((
        "a follow-up reply says it applies the next day.",
        "checking application reports after the announcement.",
    )):
        return Assessment("automatic_reset", "likely", scope, trust, "future", "explicit")
    if title in {"banked reset", "banked reset granted"} and description.startswith((
        "official confirmation that the banked reset has been granted.",
        "an announcement about a banked reset for later use.",
    )):
        return Assessment("banked_reset", "banked", scope, trust, "announced", "explicit")
    return Assessment(None, None, scope, trust, "ambiguous", "non-announcement")


def assess_signal(signal: Signal) -> Assessment:
    if signal.source_kind == "resetnote":
        return assess_resetnote(signal)
    if signal.source_kind == "tracker_secondary" and signal.expected_by:
        return Assessment("automatic_reset", "likely", "unknown", source_trust(signal),
                          "future", "explicit", expected_at=signal.expected_by)
    text = normalize_language(f"{signal.title} {signal.text}".strip())
    if signal.source_kind in {"claude_status", "help", "tracker_tibo"}:
        text = normalize_language(signal.text)
    elif signal.source_kind == "claude_help":
        intro = re.split(r"(?<=[.!?])\s+", signal.text, maxsplit=4)[:4]
        intro = [sentence for sentence in intro if not sentence.startswith("This article explains")]
        text = normalize_language(" ".join([signal.title, *intro]))
    lower = text
    trust = source_trust(signal)
    scope = extract_scope(lower)
    if re.search(r"\b(?:no|not a|cancelled|canceled) (?:global |automatic |banked )?reset\b"
                 r"|\b(?:will not|did not|have not|has not) (?:be |been )?reset\b", text):
        return Assessment(None, None, scope, trust, "ambiguous", "non-announcement")
    if signal.source_kind == "help" and not re.search(
        r"\bwe (?:will|have|are|just)\b|\b(?:limits?|reset credit) (?:have been|has been|will be)\b", text
    ):
        return Assessment(None, None, scope, trust, "ambiguous", "non-announcement")
    if signal.source_kind == "tracker_secondary" and "pending confirmation" not in text and "banked" not in text:
        # O mesmo post pode confirmar um plano e anunciar outro reset para amanhã.
        # O ID do arquivo identifica a conclusão. O prazo seguinte não pertence a ela.
        announcement = normalize_language(signal.text).removeprefix("reset announcement. ")
        first = re.split(r"[.!]", announcement, maxsplit=1)[0]
        if "?" in first or re.search(r"\bmy (?:plus |pro |business )?reset\b", first):
            return Assessment(None, None, scope, trust, "ambiguous", "non-announcement")
        completion = PLAN_RESET_COMPLETION.fullmatch(first)
        if completion:
            return Assessment("automatic_reset", "confirmed", f"plans:{completion[1]}", trust, "completed", "explicit")
        # In the dated announcements archive the original can be very short.
        if re.search(r"\bback to 100%|\breset (?:landed|is done)\b", text):
            return Assessment("automatic_reset", "confirmed", scope, trust, "completed", "explicit")
    if signal.product == "claude" or not contains_any(lower, RESET_ACTION_PATTERNS):
        exception = assess_exception(signal, text, trust, scope)
        if exception:
            return exception
        if signal.product == "claude":
            return Assessment(None, None, scope, trust, "ambiguous", "non-announcement")

    banked = contains_any(lower, BANKED_PATTERNS)
    completed = contains_any(lower, COMPLETED_PATTERNS)
    reset_action = contains_any(lower, RESET_ACTION_PATTERNS)
    future = contains_any(lower, FUTURE_PATTERNS) or (
        reset_action and contains_any(lower, FUTURE_MARKER_PATTERNS)
    )

    automatic_assertion = strong_automatic_event_assertion(lower)
    banked_assertion = strong_banked_event_assertion(lower)
    tracker_event = signal.source_kind in {"tracker", "tracker_secondary"}
    non_announcement = is_non_announcement_context(signal, lower)
    global_scope = scope != "unknown"
    negative = contains_any(lower, NEGATIVE_PATTERNS)

    explicit_banked_event = banked and (banked_assertion or tracker_event)
    explicit_automatic_event = automatic_assertion or tracker_event

    temporal = "completed" if completed else "future" if future else "ambiguous"
    certainty = "explicit" if (
        explicit_automatic_event or explicit_banked_event
    ) else "weak"
    expected_at = extract_expected_at(text, signal.created_at)

    reasons = [f"source_trust={trust}"]
    confidence = trust

    # Guidance, bug reports and complaints can contain words such as reset,
    # available, will, all, or Work. They are not announcements unless the same
    # signal also contains a strong, direct reset assertion.
    if non_announcement and not (automatic_assertion or banked_assertion):
        return Assessment(
            type=None,
            status=None,
            scope=scope,
            confidence=max(0, trust - 55),
            temporal=temporal,
            certainty="non-announcement",
            expected_at=None,
            reasons=reasons + ["non-announcement-context"],
        )

    if banked:
        reasons.append("banked-language")
        if not explicit_banked_event:
            return Assessment(
                type=None,
                status=None,
                scope=scope,
                confidence=max(0, trust - 35),
                temporal=temporal,
                certainty="weak",
                expected_at=expected_at,
                reasons=reasons + ["banked-mention-without-event"],
            )

        confidence += 5
        if trust >= 70:
            return Assessment(
                type="banked_reset",
                status="banked",
                scope=scope,
                confidence=min(confidence, 100),
                temporal=temporal,
                certainty="explicit",
                expected_at=expected_at,
                reasons=reasons + ["explicit-banked-event"],
            )

    # For Help/Community text, merely mentioning "reset" plus a future word is
    # insufficient. The source must make a direct reset assertion. Tracker
    # adapters already emit event-shaped signals and are allowed through.
    if not explicit_automatic_event:
        return Assessment(
            type=None,
            status=None,
            scope=scope,
            confidence=max(0, trust - 30),
            temporal=temporal,
            certainty="weak",
            expected_at=expected_at,
            reasons=reasons + ["no-direct-reset-assertion"],
        )

    if global_scope:
        confidence += 8
        reasons.append(f"scope={scope}")

    if completed:
        confidence += 8
        reasons.append("completed-language")

    if future:
        confidence += 5
        reasons.append("future-intent")

    if expected_at:
        confidence += 4
        reasons.append("concrete-time")

    if negative:
        confidence -= 25
        reasons.append("negative/speculative-language")

    if not reset_action:
        confidence -= 30
        reasons.append("no-reset-action")

    confidence = max(0, min(confidence, 100))
    tracker_confirmed = signal.source_kind == "tracker" and "confirmed" in lower

    explicit_completion = re.search(r"\b(?:we have reset|have been reset|has been reset)\b", text)
    if completed and (not future or explicit_completion) and global_scope and trust >= 80 and confidence >= 90:
        return Assessment(
            type="automatic_reset",
            status="confirmed",
            scope=scope,
            confidence=confidence,
            temporal="completed",
            certainty="explicit",
            expected_at=expected_at,
            reasons=reasons + ["direct-reset-assertion"],
        )

    if tracker_confirmed and global_scope and confidence >= 85:
        return Assessment(
            type="automatic_reset",
            status="confirmed",
            scope=scope,
            confidence=max(confidence, 92),
            temporal="completed",
            certainty="explicit",
            expected_at=expected_at,
            reasons=reasons + ["tracker-ledger-confirmed"],
        )

    if future and global_scope and trust >= 75 and confidence >= 70:
        return Assessment(
            type="automatic_reset",
            status="likely",
            scope=scope,
            confidence=confidence,
            temporal="future",
            certainty="explicit",
            expected_at=expected_at,
            reasons=reasons + ["direct-reset-assertion"],
        )

    return Assessment(
        type=None,
        status=None,
        scope=scope,
        confidence=confidence,
        temporal=temporal,
        certainty=certainty,
        expected_at=expected_at,
        reasons=reasons,
    )
