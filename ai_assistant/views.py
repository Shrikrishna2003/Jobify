import json
import logging

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .models import ChatMessage, ChatSession
from .permissions import CANDIDATE, resolve_ai_role
from .services import llm
from .services.orchestrator import run_chat

logger = logging.getLogger(__name__)

MAX_MESSAGE_CHARS = 1500
HISTORY_LIMIT = 40

SUGGESTIONS = {
    'candidate': [
        'Find remote Python internships',
        'Which of my applications are shortlisted?',
        'Recommend jobs for my profile',
        'Help me prepare for an interview',
    ],
    'recruiter': [
        'Draft a job post for a Python developer with Django and SQL',
        'Rank the applicants for my latest job',
        'How many candidates applied this week?',
    ],
}


def _json_error(message, status):
    return JsonResponse({'error': message}, status=status)


def _authorise(request):
    """Returns (role, customer, error_response)."""
    if not request.user.is_authenticated:
        return None, None, _json_error('Please sign in to use the assistant.', 401)
    role, customer = resolve_ai_role(request.user)
    if role is None:
        return None, None, _json_error('The assistant is not available for your account.', 403)
    return role, customer, None


def _current_session(user, role):
    session = ChatSession.objects.filter(user=user, role=role).order_by('-updated_at').first()
    return session or ChatSession.objects.create(user=user, role=role)


def _rate_limited(user):
    key = f'ai_assistant:rate:{user.pk}'
    cache.add(key, 0, 3600)
    try:
        return cache.incr(key) > settings.AI_MAX_REQUESTS_PER_HOUR
    except ValueError:
        cache.set(key, 1, 3600)
        return False


@require_GET
def history(request):
    role, _customer, error = _authorise(request)
    if error:
        return error
    session = _current_session(request.user, role)
    messages = list(session.messages.order_by('-id')[:HISTORY_LIMIT])[::-1]
    return JsonResponse({
        'role': role,
        'greeting': (
            'Ask me to find jobs, check your applications, or match your resume to a role.'
            if role == CANDIDATE else
            'Ask me to draft a job post, rank applicants, or summarise your hiring numbers.'
        ),
        'suggestions': SUGGESTIONS[role],
        'configured': bool(settings.GEMINI_API_KEY),
        'messages': [
            {'sender': m.sender, 'content': m.content, 'cards': m.cards} for m in messages
        ],
    })


@require_POST
def chat(request):
    role, customer, error = _authorise(request)
    if error:
        return error
    try:
        payload = json.loads(request.body or b'{}')
    except (ValueError, UnicodeDecodeError):
        return _json_error('Invalid request.', 400)
    message = payload.get('message') if isinstance(payload, dict) else None
    if not isinstance(message, str) or not message.strip():
        return _json_error('Type a message first.', 400)
    message = message.strip()
    if len(message) > MAX_MESSAGE_CHARS:
        return _json_error(f'Messages can be up to {MAX_MESSAGE_CHARS} characters.', 400)
    if _rate_limited(request.user):
        return _json_error('You have reached the hourly limit for the assistant. Try again later.', 429)

    session = _current_session(request.user, role)
    try:
        reply, cards = run_chat(
            user=request.user,
            customer=customer,
            role=role,
            session=session,
            message=message,
            request_session=request.session,
        )
    except llm.LLMNotConfigured as error:
        return _json_error(str(error), 503)
    except llm.LLMError as error:
        return _json_error(str(error), 502)
    except Exception:
        logger.exception('Unexpected AI assistant failure')
        return _json_error('Something went wrong. Please try again.', 500)

    ChatMessage.objects.create(session=session, sender=ChatMessage.USER, content=message)
    ChatMessage.objects.create(session=session, sender=ChatMessage.ASSISTANT, content=reply, cards=cards)
    session.save(update_fields=['updated_at'])
    return JsonResponse({'reply': reply, 'cards': cards})


@require_POST
def reset(request):
    role, _customer, error = _authorise(request)
    if error:
        return error
    ChatSession.objects.filter(user=request.user, role=role).delete()
    return JsonResponse({'ok': True})
