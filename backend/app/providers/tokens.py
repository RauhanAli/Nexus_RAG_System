from functools import lru_cache

import tiktoken


@lru_cache
def _enc():
    return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    """Approximate token count (cl100k). Used for chunk sizing and context budgets."""
    return len(_enc().encode(text, disallowed_special=()))


def truncate_tokens(text: str, max_tokens: int) -> str:
    ids = _enc().encode(text, disallowed_special=())
    return text if len(ids) <= max_tokens else _enc().decode(ids[:max_tokens])
