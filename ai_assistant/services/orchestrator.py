"""Runs one chat turn: LLM <-> tools loop, with everything scoped to the caller."""
import logging

from django.conf import settings

from . import llm
from .prompts import system_prompt
from .tools import declarations_for, execute
from .tools.base import ToolContext

logger = logging.getLogger(__name__)

HISTORY_MESSAGES = 10
MAX_CALLS_PER_ROUND = 4
MAX_CARDS = 10
FALLBACK_REPLY = "I couldn't put together an answer. Could you rephrase that?"


def _history_contents(session):
    recent = list(session.messages.order_by('-id')[:HISTORY_MESSAGES])[::-1]
    contents = []
    for message in recent:
        role = 'user' if message.sender == 'user' else 'model'
        contents.append({'role': role, 'parts': [{'text': message.content}]})
    return contents


def _dedupe_cards(cards):
    seen, unique = set(), []
    for card in cards:
        key = (card.get('title'), card.get('subtitle'), tuple(l['url'] for l in card.get('links', [])))
        if key not in seen:
            seen.add(key)
            unique.append(card)
    return unique[:MAX_CARDS]


def run_chat(*, user, customer, role, session, message, request_session=None):
    """Returns (reply_text, cards). Raises llm.LLMError on provider problems."""
    client = llm.get_client()
    system = system_prompt(role)
    tools = declarations_for(role)
    ctx = ToolContext(user=user, customer=customer, role=role, session=request_session)

    contents = _history_contents(session)
    contents.append({'role': 'user', 'parts': [{'text': message}]})

    cards, reply = [], ''
    for _ in range(settings.AI_MAX_TOOL_ROUNDS):
        response = client.generate(system, contents, tools)
        if not response.function_calls:
            reply = response.text
            break
        contents.append(response.content or {
            'role': 'model',
            'parts': [{'functionCall': {'name': c.name, 'args': c.args}} for c in response.function_calls],
        })
        result_parts = []
        for call in response.function_calls[:MAX_CALLS_PER_ROUND]:
            result = execute(call.name, call.args, ctx)
            cards.extend(result.cards)
            function_response = {'name': call.name, 'response': {'result': result.data}}
            if call.id:
                function_response['id'] = call.id
            result_parts.append({'functionResponse': function_response})
        contents.append({'role': 'user', 'parts': result_parts})
    else:
        # Tool budget used up: ask for a final answer from what was gathered.
        reply = client.generate(system, contents, None).text

    return (reply or FALLBACK_REPLY), _dedupe_cards(cards)
