"""Optional client-wide defaults; task and board prompts take precedence."""
import os

from osbi_contracts.prompts import load_prompt_overrides

CLIENT_PROMPT_KEYS = frozenset({
    "topnews", "topnews_fact", "weekly", "weekly_action", "weekly_policy",
    "weekly_economy", "weekly_four_part", "weekly_analysis", "weekly_brief",
    "vision", "decision",
})


def client_prompts():
    return load_prompt_overrides(os.environ.get("OSBI_CLIENT_PROMPTS_FILE"), CLIENT_PROMPT_KEYS)


def default_prompt(key, fallback):
    return client_prompts().get(key, fallback)
