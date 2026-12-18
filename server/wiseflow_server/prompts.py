"""Server prompt defaults and explicit configuration validation."""

SERVER_PROMPT_KEYS = frozenset({
    'relevance', 'catalog', 'catalog_window', 'date_window', 'selection_retry',
    'entities', 'relations',
})


def validate_prompts(values):
    if not isinstance(values, dict) or set(values) - SERVER_PROMPT_KEYS:
        raise ValueError('Prompt configuration must use supported server stage keys')
    if any(not isinstance(value, str) or not value.strip() for value in values.values()):
        raise ValueError('Prompt instructions must be nonempty strings')
    return dict(values)


def defaults():
    from .llmuse import (RELEVANCE_PROMPT, CATALOG_PROMPT, CATALOG_WINDOW_PROMPT,
                         DATE_WINDOW_PROMPT, SELECTION_RETRY_PROMPT)
    from .ontology import ENTITY_PROMPT, RELATION_PROMPT
    return dict(relevance=RELEVANCE_PROMPT, catalog=CATALOG_PROMPT,
                catalog_window=CATALOG_WINDOW_PROMPT, date_window=DATE_WINDOW_PROMPT,
                selection_retry=SELECTION_RETRY_PROMPT, entities=ENTITY_PROMPT,
                relations=RELATION_PROMPT)
