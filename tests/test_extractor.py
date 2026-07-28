"""
Module: tests/test_extractor.py
Description: Unit tests for AI share link regex extraction and URL canonicalization.
"""

from core.extractor import extract_links_from_text, resolve_platform, canonicalize_url


def test_extract_claude_link():
    text = "Check out my prompt here: https://claude.ai/share/71a81505-a49f-4fee-b2cd-d3ff09009af9!"
    links = extract_links_from_text(text)
    assert len(links) == 1
    assert links[0].platform == "Claude"
    assert links[0].chat_uuid == "71a81505-a49f-4fee-b2cd-d3ff09009af9"
    assert links[0].canonical_url == "https://claude.ai/share/71a81505-a49f-4fee-b2cd-d3ff09009af9"


def test_extract_chatgpt_link():
    text = "Here is the OpenAI chat: https://chatgpt.com/share/6728a100-b570-800a-bc95-812e1329bc01."
    links = extract_links_from_text(text)
    assert len(links) == 1
    assert links[0].platform == "ChatGPT"
    assert links[0].chat_uuid == "6728a100-b570-800a-bc95-812e1329bc01"
    assert links[0].canonical_url == "https://chatgpt.com/share/6728a100-b570-800a-bc95-812e1329bc01"


def test_canonicalize_legacy_openai_url():
    text = "Legacy link: https://chat.openai.com/share/6728a100-b570-800a-bc95-812e1329bc01)"
    links = extract_links_from_text(text)
    assert len(links) == 1
    assert links[0].platform == "ChatGPT"
    assert links[0].canonical_url == "https://chatgpt.com/share/6728a100-b570-800a-bc95-812e1329bc01"


def test_deduplication_in_same_text():
    text = (
        "Duplicate test: https://claude.ai/share/11111111-2222-3333-4444-555555555555 "
        "and again https://claude.ai/share/11111111-2222-3333-4444-555555555555"
    )
    links = extract_links_from_text(text)
    assert len(links) == 1


def test_empty_text():
    assert extract_links_from_text("") == []
    assert extract_links_from_text(None) == []
