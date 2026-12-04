"""Contributors to exact Learning material, not just its publication plan."""
from django.db.models import Q

from .cms_learning_evidence_models import LearningEvidenceRevision
from .cms_models import AdminAuditEvent


def learning_authors(kind, identifier):
    if kind in {"quiz", "flashcard"}:
        events = AdminAuditEvent.objects.filter(
            target_kind=kind, target_id=identifier,
            action__in=(kind + ".draft_created", kind + ".draft_updated"),
        )
    else:
        practice_kind = {"daily_challenge": "da11", "distortion_practice": "d157"}[kind]
        # Legacy events did not distinguish the two tables. Treat ambiguous
        # prior contributors conservatively rather than granting independence.
        events = AdminAuditEvent.objects.filter(
            Q(target_key=practice_kind) | Q(target_key=""),
            target_kind="learning-practice", target_id=identifier,
            action__in=("practice.draft_created", "practice.draft_updated"),
        )
    authors = set(events.exclude(actor_id=None).values_list("actor_id", flat=True))
    if kind == "quiz":
        from .models import QuizQuestion
        targets = QuizQuestion.objects.filter(quiz_id=identifier).values("pk")
        revisions = LearningEvidenceRevision.objects.filter(kind="quiz-question", target_pk__in=targets)
    else:
        evidence_kind = {"flashcard": "flashcard", "daily_challenge": "daily",
                         "distortion_practice": "distortions"}[kind]
        revisions = LearningEvidenceRevision.objects.filter(kind=evidence_kind, target_pk=identifier)
    authors.update(revisions.exclude(actor_id=None).values_list("actor_id", flat=True))
    return authors
