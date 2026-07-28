"""
Module: monitors/hugging_face.py
Description: Hugging Face discussions & community posts monitor for AI chat links.
"""

import logging
from typing import List, Dict, Any
from core.base_monitor import BaseMonitor
from core.extractor import extract_links_from_text
from db.schema import SharedLink

logger = logging.getLogger(__name__)


class HuggingFaceMonitor(BaseMonitor):
    """
    Monitors recent Hugging Face discussions and model cards for shared AI chat logs.
    """

    API_BASE = "https://huggingface.co/api"
    TARGET_REPOS = [
        "models/deepseek-ai/DeepSeek-R1",
        "models/meta-llama/Llama-3.1-8B-Instruct",
        "models/meta-llama/Meta-Llama-3-8B-Instruct",
        "models/google/gemma-2-9b-it",
        "models/Qwen/Qwen2.5-72B-Instruct",
        "models/mistralai/Mistral-7B-Instruct-v0.2",
        "models/microsoft/Phi-3-mini-4k-instruct",
        "models/01-ai/Yi-34B-Chat",
        "models/Open-Orca/Mistral-7B-OpenOrca",
        "models/NousResearch/Nous-Hermes-2-Mixtral-8x7B-DPO",
    ]

    @property
    def name(self) -> str:
        return "hugging_face"

    def _fetch_repo_discussions(self, repo_path: str) -> List[Dict[str, Any]]:
        url = f"{self.API_BASE}/{repo_path}/discussions?limit=10"
        res = self.make_request(url, timeout=12)
        if res and res.status_code == 200:
            try:
                data = res.json()
                if isinstance(data, list):
                    return data
                elif isinstance(data, dict) and "discussions" in data:
                    return data["discussions"]
            except Exception as e:
                logger.debug(f"[{self.name}] Error parsing discussions for {repo_path}: {e}")
        return []

    def fetch_batch(self) -> List[SharedLink]:
        discovered: List[SharedLink] = []

        for repo in self.TARGET_REPOS:
            discussions = self._fetch_repo_discussions(repo)
            for disc in discussions:
                title = disc.get("title", "")
                description = disc.get("description", "")
                author = disc.get("author", {}).get("name", "anonymous") if isinstance(disc.get("author"), dict) else "anonymous"
                disc_num = disc.get("num")
                if not disc_num:
                    continue

                combined_text = f"{title} {description}"
                extracted = extract_links_from_text(combined_text)

                repo_clean = repo.replace("models/", "").replace("spaces/", "")
                source_url = f"https://huggingface.co/{repo_clean}/discussions/{disc_num}"

                for link in extracted:
                    discovered.append(
                        SharedLink(
                            ai_platform=link.platform,
                            chat_uuid=link.chat_uuid,
                            canonical_url=link.canonical_url,
                            source_aggregator=self.name,
                            source_url=source_url,
                            raw_url=link.raw_url,
                            author=str(author),
                        )
                    )

        return discovered
