"""
Module: core/extractor.py
Description: Universal regex link extractor and URL canonicalizer for AI conversation share links.
"""

import re
from dataclasses import dataclass
from typing import List, Dict


# Standard UUID v4 regex pattern (36 hex characters with hyphens)
UUID_PATTERN = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"

# Extensible registry of AI platforms and their domains
AI_PLATFORM_DOMAINS: Dict[str, str] = {
    "claude.ai": "Claude",
    "chatgpt.com": "ChatGPT",
    "chat.openai.com": "ChatGPT",
}

# Universal regex matching AI share links for all registered domains
_DOMAINS_REGEX_PART = "|".join(re.escape(domain) for domain in AI_PLATFORM_DOMAINS.keys())
AI_SHARE_REGEX = re.compile(
    r"(?:https?://)?(?:www\.)?(" + _DOMAINS_REGEX_PART + r")/share/(" + UUID_PATTERN + r")",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ExtractedLink:
    """Represents an extracted AI chat share link."""

    platform: str
    chat_uuid: str
    canonical_url: str
    raw_url: str


def resolve_platform(domain: str) -> str:
    """Map a domain string to the canonical AI platform name."""
    domain_lower = domain.lower().strip()
    return AI_PLATFORM_DOMAINS.get(domain_lower, "Unknown")


def canonicalize_url(domain: str, chat_uuid: str) -> str:
    """Construct a clean, canonical HTTPS URL for the shared conversation."""
    domain_lower = domain.lower().strip()
    # Normalize legacy chat.openai.com to chatgpt.com
    if domain_lower == "chat.openai.com":
        canonical_domain = "chatgpt.com"
    else:
        canonical_domain = domain_lower
    return f"https://{canonical_domain}/share/{chat_uuid.lower()}"


def extract_links_from_text(text: str) -> List[ExtractedLink]:
    """
    Extract all unique AI chat share links from an arbitrary block of text.
    
    Args:
        text: Input text (markdown, HTML, comment body, issue description, etc.)
        
    Returns:
        List of unique ExtractedLink objects found in the text.
    """
    if not text:
        return []

    seen_uuids = set()
    results: List[ExtractedLink] = []

    for match in AI_SHARE_REGEX.finditer(text):
        domain = match.group(1).lower()
        uuid_str = match.group(2).lower()

        if uuid_str in seen_uuids:
            continue
        seen_uuids.add(uuid_str)

        platform = resolve_platform(domain)
        canonical = canonicalize_url(domain, uuid_str)
        raw = match.group(0)

        results.append(
            ExtractedLink(
                platform=platform,
                chat_uuid=uuid_str,
                canonical_url=canonical,
                raw_url=raw,
            )
        )

    return results
