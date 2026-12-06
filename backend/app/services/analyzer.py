"""Bounded rule-based static analyzer with secret redaction (never executes imported code)."""

from dataclasses import dataclass
import re
from typing import Iterable

ANALYZER_VERSION = "static-rules-demo-1.0"

# Ordered redaction patterns for credentials, connection URLs, tokens, and private keys.
_REDACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        re.compile(r"(postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^:\s/]+:[^@\s]+@", re.IGNORECASE),
        r"\1://[REDACTED_CREDENTIALS]@",
    ),
    (
        re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
        "[REDACTED_AWS_KEY]",
    ),
    (
        re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
        "[REDACTED_GITHUB_TOKEN]",
    ),
    (
        re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
        "[REDACTED_API_KEY]",
    ),
    (
        re.compile(r"Bearer\s+[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+", re.IGNORECASE),
        "Bearer [REDACTED_JWT]",
    ),
    (
        re.compile(
            r"(?i)\b(api[_-]?key|client[_-]?secret|jwt[_-]?secret|secret[_-]?key|password|passwd|auth[_-]?token|access[_-]?key)\b(\s*[:=]\s*)([\"']?)([^\s\"'\n,;]{4,})\3"
        ),
        r"\1\2\3[REDACTED_SECRET]\3",
    ),
]


def redact_secrets(text: str) -> str:
    """Redact likely secrets, credentials, tokens, and private keys from text excerpts."""
    sanitized = text
    for pattern, replacement in _REDACTION_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


@dataclass(frozen=True)
class StaticRule:
    rule_id: str
    capability: str
    component_type: str
    component_name: str
    label: str
    confidence: float
    warning: str
    path_patterns: tuple[str, ...]
    content_patterns: tuple[str, ...]


STATIC_RULES: tuple[StaticRule, ...] = (
    StaticRule(
        rule_id="RULE_COMPUTE_NODE_API",
        capability="compute",
        component_type="api_runtime",
        component_name="REST API Service",
        label="HTTP API runtime",
        confidence=0.94,
        warning="Static evidence only; runtime behavior and concurrency were not executed.",
        path_patterns=(r"package\.json$", r"server\.(ts|js)$", r"app\.(ts|js)$", r"Dockerfile$"),
        content_patterns=(r'"express"', r'"fastify"', r'"@nestjs/core"', r"express\(", r"EXPOSE\s+\d+"),
    ),
    StaticRule(
        rule_id="RULE_COMPUTE_PYTHON_API",
        capability="compute",
        component_type="api_runtime",
        component_name="Python HTTP Service",
        label="Python ASGI/WSGI HTTP runtime",
        confidence=0.91,
        warning="Static evidence only; runtime startup and worker settings require confirmation.",
        path_patterns=(r"requirements\.txt$", r"pyproject\.toml$", r"main\.py$", r"app\.py$"),
        content_patterns=(r"\bfastapi\b", r"\bflask\b", r"\bdjango\b", r"\buvicorn\b"),
    ),
    StaticRule(
        rule_id="RULE_DB_RELATIONAL",
        capability="relational-database",
        component_type="relational_database",
        component_name="Relational Database",
        label="Relational persistence",
        confidence=0.84,
        warning="Database engine, size, and backup/HA topology require user confirmation.",
        path_patterns=(r"package\.json$", r"requirements\.txt$", r"schema\.prisma$", r"db/", r"\.sql$"),
        content_patterns=(
            r'"pg"',
            r"from\s+[\"']pg[\"']",
            r"prisma",
            r"sqlalchemy",
            r"psycopg",
            r"postgres(?:ql)?://",
            r"CREATE\s+TABLE",
        ),
    ),
    StaticRule(
        rule_id="RULE_STORAGE_OBJECT",
        capability="object-storage",
        component_type="object_storage",
        component_name="Object Storage Bucket",
        label="Object/file storage",
        confidence=0.76,
        warning="Storage volume, lifecycle, and cross-region egress are user-supplied assumptions.",
        path_patterns=(r"package\.json$", r"requirements\.txt$", r"storage/", r"upload"),
        content_patterns=(
            r"@aws-sdk/client-s3",
            r"@google-cloud/storage",
            r"@azure/storage-blob",
            r"\bboto3\b",
            r"PutObjectCommand",
            r"OBJECT_BUCKET",
        ),
    ),
    StaticRule(
        rule_id="RULE_NET_INGRESS",
        capability="networking-ingress",
        component_type="ingress_gateway",
        component_name="TLS / HTTP Ingress",
        label="HTTP ingress & security headers",
        confidence=0.79,
        warning="TLS termination, custom domains, and rate-limiting tier must be confirmed.",
        path_patterns=(r"package\.json$", r"server\.(ts|js)$", r"nginx\.conf$", r"vercel\.json$"),
        content_patterns=(r'"helmet"', r"\bhelmet\b", r"express-rate-limit", r"proxy_pass", r"app\.use\(cors"),
    ),
    StaticRule(
        rule_id="RULE_IAM_SECRETS",
        capability="identity-access",
        component_type="identity_secrets",
        component_name="Auth & Secret Management",
        label="Identity / secret configuration",
        confidence=0.80,
        warning="Secret values were redacted; confirm managed secret store and rotation policy.",
        path_patterns=(r"package\.json$", r"\.env\.example$", r"auth", r"requirements\.txt$"),
        content_patterns=(r"jsonwebtoken", r"JWT_SECRET", r"API_KEY", r"passport", r"@azure/identity"),
    ),
    StaticRule(
        rule_id="RULE_OBS_LOGGING",
        capability="observability",
        component_type="observability",
        component_name="Logging & Telemetry",
        label="Structured logging / monitoring",
        confidence=0.74,
        warning="Retention days and alerting thresholds are not inferable from imports alone.",
        path_patterns=(r"package\.json$", r"server\.(ts|js)$", r"main\.py$"),
        content_patterns=(r'"pino"', r'"winston"', r"@sentry", r"opentelemetry", r"pino\("),
    ),
)


@dataclass
class DetectedFinding:
    rule_id: str
    capability: str
    component_type: str
    component_name: str
    label: str
    evidence_path: str
    evidence_excerpt_sanitized: str
    confidence: float
    warning: str


def _extract_sanitized_excerpt(content: str, pattern: re.Pattern[str]) -> str:
    lines = content.splitlines()
    for idx, line in enumerate(lines):
        if pattern.search(line):
            start = max(0, idx - 1)
            end = min(len(lines), idx + 2)
            snippet = "\n".join(lines[start:end]).strip()
            sanitized = redact_secrets(snippet)
            return sanitized[:280]
    return redact_secrets(content[:240]).strip()


def analyze_files(files: dict[str, str], preferred_order: Iterable[str] | None = None) -> dict[str, object]:
    """Run bounded static analysis on sanitized manifest/source text without execution."""
    ordered_paths = list(preferred_order) if preferred_order else sorted(files.keys())
    findings: list[DetectedFinding] = []
    seen_rules: set[str] = set()

    for rule in STATIC_RULES:
        if rule.rule_id in seen_rules:
            continue
        matched = False
        for path in ordered_paths:
            if path not in files:
                continue
            content = files[path]
            path_hit = any(re.search(pat, path, re.IGNORECASE) for pat in rule.path_patterns)
            if not path_hit:
                continue
            for content_pat in rule.content_patterns:
                compiled = re.compile(content_pat, re.IGNORECASE)
                if compiled.search(content):
                    excerpt = _extract_sanitized_excerpt(content, compiled)
                    findings.append(
                        DetectedFinding(
                            rule_id=rule.rule_id,
                            capability=rule.capability,
                            component_type=rule.component_type,
                            component_name=rule.component_name,
                            label=rule.label,
                            evidence_path=path,
                            evidence_excerpt_sanitized=excerpt,
                            confidence=rule.confidence,
                            warning=rule.warning,
                        )
                    )
                    seen_rules.add(rule.rule_id)
                    matched = True
                    break
            if matched:
                break

    inferred_capabilities = sorted({f.capability for f in findings})
    return {
        "analyzerVersion": ANALYZER_VERSION,
        "filesInspected": len(files),
        "inferredCapabilities": inferred_capabilities,
        "redactionApplied": True,
        "codeExecuted": False,
        "findings": findings,
    }
