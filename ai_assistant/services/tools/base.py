import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


class ToolError(Exception):
    """A problem the model can explain to the user (job not found, no access, ...)."""


@dataclass
class ToolContext:
    """Who is asking. Built by the backend from request.user, never from model output."""

    user: object
    customer: object
    role: str
    session: object = None  # Django session, used to hand drafts to existing pages


@dataclass
class ToolResult:
    data: dict
    cards: list = field(default_factory=list)


@dataclass
class Tool:
    name: str
    description: str
    properties: dict
    roles: tuple
    func: object
    required: tuple = ()

    def declaration(self):
        declaration = {'name': self.name, 'description': self.description}
        if self.properties:
            declaration['parameters'] = {
                'type': 'OBJECT',
                'properties': self.properties,
                'required': list(self.required),
            }
        return declaration


def str_arg(args, key, max_len=200):
    value = args.get(key)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        return ''
    return ' '.join(value.split())[:max_len]


def text_arg(args, key, max_len=4000):
    """Like str_arg but keeps line breaks (for descriptions)."""
    value = args.get(key)
    return value.strip()[:max_len] if isinstance(value, str) else ''


def int_arg(args, key, default, low, high):
    try:
        value = int(args.get(key, default))
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


def bool_arg(args, key, default=False):
    value = args.get(key, default)
    if isinstance(value, str):
        return value.strip().lower() in {'true', 'yes', '1'}
    return bool(value)


def list_arg(args, key, max_items=10):
    value = args.get(key)
    if isinstance(value, str):
        value = value.split(',')
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()][:max_items]


def clip(text, limit):
    text = text or ''
    return text if len(text) <= limit else text[:limit].rstrip() + '...'
