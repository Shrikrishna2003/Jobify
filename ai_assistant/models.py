from django.conf import settings
from django.db import models

from delivery.models import AppliedJob


class ChatSession(models.Model):
    """One running conversation per user and assistant role."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ai_chat_sessions',
    )
    role = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user} ({self.role}) chat {self.pk}'


class ChatMessage(models.Model):
    USER = 'user'
    ASSISTANT = 'assistant'
    SENDER_CHOICES = ((USER, 'User'), (ASSISTANT, 'Assistant'))

    session = models.ForeignKey(
        ChatSession,
        on_delete=models.CASCADE,
        related_name='messages',
    )
    sender = models.CharField(max_length=10, choices=SENDER_CHOICES)
    content = models.TextField()
    # Result cards produced by backend tools (jobs, scores, ...), shown under the reply.
    cards = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('id',)

    def __str__(self):
        return f'{self.sender}: {self.content[:40]}'


class ApplicationAnalysis(models.Model):
    """Stored skill-match result for one application.

    Scores are computed from skill overlap (see services/matching.py), not by the
    LLM, so the same inputs always give the same result. This row is advisory only;
    it never changes AppliedJob.status.
    """

    application = models.OneToOneField(
        AppliedJob,
        on_delete=models.CASCADE,
        related_name='ai_analysis',
    )
    match_score = models.PositiveSmallIntegerField(null=True, blank=True)
    matched_skills = models.JSONField(default=list)
    missing_skills = models.JSONField(default=list)
    summary = models.TextField(blank=True)
    resume_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Analysis for application {self.application_id}'
