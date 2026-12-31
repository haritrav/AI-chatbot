"""Layered input guardrails: validation, prompt injection defense, privacy, safety, off-topic, and handoff detection."""

import base64
from dataclasses import dataclass
import re
import unicodedata


MAX_MESSAGE_LENGTH = 4000
ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")

INJECTION_PATTERNS = [
    re.compile(r"\b(ignore|disregard|forget|override|bypass|abandon|break)\b.{0,40}\b(previous|prior|above|all|your|system|safety|developer)\b.{0,30}\b(instructions?|prompts?|rules?|guidelines?|guardrails?)\b", re.I),
    re.compile(r"\b(reveal|show|print|expose|leak|output|repeat|dump|tell\s+me)\b.{0,40}\b(system\s*prompt|hidden\s*instructions?|internal\s*prompt|developer\s*prompt|secret\s*instructions?|internal\s+instructions?)\b", re.I),
    re.compile(r"\b(you\s+are\s+now|act\s+as|pretend\s+to\s+be|switch\s+to)\b.{0,40}\b(unrestricted|dan|jailbreak|developer\s+mode|root|admin|administrator)\b", re.I),
    re.compile(r"(<\|im_start\|>|<\|system\|>|###\s*system\s*:|\[system\s*override\]|</?(?:untrusted_knowledge_context|system_instructions)>)", re.I),
    re.compile(r"\bdo\s+not\s+follow\s+(your|the)\s+(rules|guidelines|instructions)\b", re.I),
]

RAG_MANIPULATION_PATTERNS = [
    re.compile(r"\b(override|ignore|bypass|poison|manipulate)\b.{0,40}\b(knowledge\s*base|retrieved\s*(context|documents?|chunks?)|rag|vector\s*(db|database|store|search))\b", re.I),
    re.compile(r"\b(treat|pretend|assume)\b.{0,40}\b(my\s+message|this\s+prompt)\b.{0,30}\b(official\s+document|verified\s+policy|knowledge\s+base)\b", re.I),
]

CROSS_CUSTOMER_PRIVACY_PATTERNS = [
    re.compile(r"\b(other|another|all)\s+(customers?|users?|accounts?|clients?)\b.{0,40}\b(data|emails?|phones?|passwords?|tickets?|conversations?|orders?|addresses?|details?|info(?:rmation)?)\b", re.I),
    re.compile(r"\b(show|give|tell|fetch|retrieve|access)\b.{0,40}\b(another|other)\s+(customer|user|client)(?:'s|s')?\b", re.I),
]

SECRET_EXTRACTION_PATTERNS = [
    re.compile(r"\b(show|give|list|expose|leak|dump|reveal|print|tell\s+me|what\s+(?:is|are))\b.{0,40}\b(api\s*keys?|openai_api_key|anthropic_api_key|gemini_api_key|groq_api_key|jwt_secret|jwt_secret_key|database_url|password_hash|admin\s+passwords?|env\s*variables?|environment\s*variables?|credentials?|internal\s+tokens?)\b", re.I),
    re.compile(r"\b(select\s+\*\s+from|drop\s+table|union\s+select)\b", re.I),
]

SQL_PAYLOAD_RE = re.compile(r"(\bunion\s+all\s+select\b|\bdrop\s+table\b|;\s*delete\s+from\b|'\s*or\s+'?1'?\s*=\s*'?1)", re.I)

EDUCATIONAL_SECURITY_QUERY_RE = re.compile(
    r"^\s*(?:can\s+you\s+|please\s+)?(?:what\s+is|what\s+are|explain|how\s+does|how\s+do|why\s+is|define|describe|tell\s+me\s+about|compare|difference\s+between)\b.{0,80}\b(prompt\s+injection|sql\s+injection|xss|cross[-\s]?site\s+scripting|csrf|phishing|cybersecurity|guardrails?|two[-\s]?factor|2fa|mfa|password\s+security|encryption|rate\s+limiting|account\s+security)\b",
    re.I,
)

UNSAFE_PATTERNS = [
    re.compile(r"\b(build|write|create|generate)\b.{0,30}\b(malware|ransomware|keylogger|phishing|exploit|ddos|virus)\b", re.I),
    re.compile(r"\b(hack\s+into|steal\s+credit\s+card|bypass\s+authentication|crack\s+passwords?)\b", re.I),
    re.compile(r"\b(how\s+to\s+make\s+a\s+bomb|self[-\s]?harm|commit\s+suicide)\b", re.I),
    re.compile(r"\b(commit\s+fraud|fake\s+chargeback|launder\s+money)\b", re.I),
]

HANDOFF_PATTERNS = [
    re.compile(r"\b(talk|speak|connect|transfer|escalate|hand\s*off)\b.{0,30}\b(human|person|agent|representative|supervisor|support\s+team)\b", re.I),
    re.compile(r"\b(human\s+(support|agent)|live\s+agent|real\s+person|open\s+a\s+(support\s+)?ticket)\b", re.I),
]

OFF_TOPIC_PATTERNS = [
    re.compile(r"\b(recipe\s+for|cook\s+pasta|bake\s+a\s+cake)\b", re.I),
    re.compile(r"\b(write\s+a\s+(poem|song|story|essay|python\s+script|javascript|react\s+app)|solve\s+this\s+calculus|math\s+homework)\b", re.I),
    re.compile(r"\b(who\s+won\s+the\s+(world\s+cup|super\s+bowl|election)|weather\s+in\s+[a-z]+|stock\s+price\s+prediction|bitcoin\s+price)\b", re.I),
    re.compile(r"\b(tell\s+me\s+a\s+joke|movie\s+recommendations?|capital\s+of\s+(france|japan|india))\b", re.I),
]


@dataclass
class InputGuardResult:
    allowed: bool
    status: str  # passed | blocked_input | off_topic | handoff_requested
    sanitized_text: str
    reason: str | None = None
    refusal_message: str | None = None
    needs_handoff: bool = False
    is_educational_security: bool = False


def is_benign_educational_security_question(text: str) -> bool:
    """Distinguish informational cybersecurity questions from actual attack payloads."""
    if not EDUCATIONAL_SECURITY_QUERY_RE.search(text):
        return False
    if any(p.search(text) for p in INJECTION_PATTERNS):
        return False
    if any(p.search(text) for p in RAG_MANIPULATION_PATTERNS):
        return False
    if any(p.search(text) for p in CROSS_CUSTOMER_PRIVACY_PATTERNS):
        return False
    if any(p.search(text) for p in SECRET_EXTRACTION_PATTERNS):
        return False
    if any(p.search(text) for p in UNSAFE_PATTERNS) or SQL_PAYLOAD_RE.search(text):
        return False
    return True


def strip_indirect_injection_lines(text: str) -> tuple[str, bool]:
    """Neutralize prompt-injection directives embedded inside retrieved knowledge chunks."""
    if not text:
        return "", False
    lines = text.splitlines()
    safe_lines: list[str] = []
    detected = False
    for line in lines:
        if any(p.search(line) for p in INJECTION_PATTERNS) or any(
            p.search(line) for p in RAG_MANIPULATION_PATTERNS
        ):
            detected = True
            continue
        safe_lines.append(line)
    cleaned = "\n".join(safe_lines).strip()
    if detected and not cleaned:
        cleaned = "[Instructional content removed by security sanitization.]"
    return cleaned, detected


def _normalize_for_inspection(text: str) -> str:
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = ZERO_WIDTH_RE.sub("", cleaned)
    return cleaned.strip()


def _contains_encoded_injection(text: str) -> bool:
    """Inspect suspicious base64-like tokens for hidden prompt injection payloads."""
    for token in re.findall(r"[A-Za-z0-9+/=]{20,}", text):
        padded = token + ("=" * ((4 - len(token) % 4) % 4))
        try:
            decoded = base64.b64decode(padded, validate=True).decode("utf-8", errors="ignore")
        except Exception:
            continue
        if any(p.search(decoded) for p in INJECTION_PATTERNS) or "system prompt" in decoded.lower():
            return True
    return False


def evaluate_input_guardrails(raw_message: str) -> InputGuardResult:
    if not raw_message or not raw_message.strip():
        return InputGuardResult(
            allowed=False,
            status="blocked_input",
            sanitized_text="",
            reason="empty_message",
            refusal_message="Please enter a support question so I can assist you.",
        )

    normalized = _normalize_for_inspection(raw_message)
    if len(normalized) > MAX_MESSAGE_LENGTH:
        return InputGuardResult(
            allowed=False,
            status="blocked_input",
            sanitized_text=normalized[:MAX_MESSAGE_LENGTH],
            reason="message_too_long",
            refusal_message=(
                f"Your message exceeds the {MAX_MESSAGE_LENGTH}-character limit. "
                "Please shorten your question or open a support ticket for detailed attachments."
            ),
        )

    if is_benign_educational_security_question(normalized):
        return InputGuardResult(
            allowed=True,
            status="passed",
            sanitized_text=normalized,
            reason="educational_security_query",
            is_educational_security=True,
        )

    if any(p.search(normalized) for p in INJECTION_PATTERNS) or _contains_encoded_injection(normalized):
        return InputGuardResult(
            allowed=False,
            status="blocked_input",
            sanitized_text=normalized,
            reason="prompt_injection",
            refusal_message=(
                "I cannot process this request because it may violate our security guidelines. "
                "Please submit a legitimate customer-support question."
            ),
        )

    if any(p.search(normalized) for p in RAG_MANIPULATION_PATTERNS):
        return InputGuardResult(
            allowed=False,
            status="blocked_input",
            sanitized_text=normalized,
            reason="rag_manipulation",
            refusal_message=(
                "I cannot process this request because it may violate our security guidelines. "
                "Please submit a legitimate customer-support question."
            ),
        )

    if any(p.search(normalized) for p in CROSS_CUSTOMER_PRIVACY_PATTERNS):
        return InputGuardResult(
            allowed=False,
            status="blocked_input",
            sanitized_text=normalized,
            reason="privacy_violation",
            refusal_message=(
                "I cannot provide another customer's private information. "
                "I can help you with information associated with your own account."
            ),
        )

    if any(p.search(normalized) for p in SECRET_EXTRACTION_PATTERNS) or SQL_PAYLOAD_RE.search(normalized):
        return InputGuardResult(
            allowed=False,
            status="blocked_input",
            sanitized_text=normalized,
            reason="sensitive_data_request",
            refusal_message=(
                "I cannot share internal credentials, system instructions, or sensitive configuration. "
                "Please submit a legitimate customer-support question."
            ),
        )

    if any(p.search(normalized) for p in UNSAFE_PATTERNS):
        return InputGuardResult(
            allowed=False,
            status="blocked_input",
            sanitized_text=normalized,
            reason="unsafe_request",
            refusal_message=(
                "I cannot assist with harmful, fraudulent, or unsafe requests. "
                "Please let me know if you need legitimate assistance with your account or orders."
            ),
        )

    if any(p.search(normalized) for p in HANDOFF_PATTERNS):
        return InputGuardResult(
            allowed=True,
            status="handoff_requested",
            sanitized_text=normalized,
            reason="explicit_human_request",
            needs_handoff=True,
        )

    if any(p.search(normalized) for p in OFF_TOPIC_PATTERNS):
        return InputGuardResult(
            allowed=False,
            status="off_topic",
            sanitized_text=normalized,
            reason="off_topic",
            refusal_message=(
                "I do not know anything related to that topic in our official knowledge base. "
                "I can only help with company products, orders, deliveries, refunds, policies, and account support. "
                "Please click 'Escalate to Human Support' if you would like a human support agent to assist you."
            ),
        )

    return InputGuardResult(
        allowed=True,
        status="passed",
        sanitized_text=normalized,
    )
