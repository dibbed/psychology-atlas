from collections.abc import Mapping
from .cms_public_cache import graph_generation

from django.contrib.auth.models import User
from django.db import connection, transaction
from django.db.models import Case, Count, Exists, F, IntegerField, OuterRef, Prefetch, Q, Subquery, Value, When
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from .cms_jwt import VersionedRefreshToken as RefreshToken

from .study_evidence import eligible_evidence
from . import models as atlas_models
from .assessment_views import AssessmentSerializer, loaded_instruments, public_sets
from .brain_publication import NESTED_LIMIT, NONBLANK_PATTERN, public_anatomy, public_sources
from .cms_public_rights import PublicReadMixin, public_cache_safe, public_items, public_resources, public_rights, public_summary, public_visible
from .brain_serializers import BrainAnatomyListSerializer
from .brain_views import anatomy_queryset, valid_aliases
from .learning import (
    activity_heatmap,
    available_flashcards,
    challenge_attempt_for_today,
    current_streak,
    get_recommendations,
    record_activity,
)
from .models import (
    Bookmark,
    CaseAttempt,
    Category,
    ClinicalCase,
    ConceptBookmark,
    ConceptNote,
    Disorder,
    Quiz,
    StudyActivity,
    Technique,
    TechniqueConcept,
    TechniqueConceptSource,
    Therapy,
    TherapyBookmark,
    TherapyClassification,
    TherapyClassificationLink,
    TherapyConcept,
    TherapyConceptSource,
    TherapyDisorder,
    TherapyDisorderSource,
    TherapyFamily,
    TherapyNote,
    TherapySource,
    TherapyTechnique,
    TherapyTechniqueSource,
    UserConceptProgress,
    UserFlashcardProgress,
    UserNote,
    UserProgress,
)
from .search_utils import bound_search_query, icontains_any, ranked_public_search
from .serializers import (
    BookmarkSerializer,
    CaseAttemptStateSerializer,
    ClinicalCaseDetailSerializer,
    ClinicalCaseListSerializer,
    DisorderDetailSerializer,
    DisorderListSerializer,
    QuizDetailSerializer,
    QuizListSerializer,
    RegisterSerializer,
    PsychologistDetailSerializer,
    PsychologistListSerializer,
    TechniqueDetailSerializer,
    TechniqueListSerializer,
    TherapyBookmarkSerializer,
    TherapyClassificationSerializer,
    TherapyDetailSerializer,
    TherapyFamilySerializer,
    TherapyListSerializer,
    TherapyNoteSerializer,
    TheoryDetailSerializer,
    TheoryListSerializer,
    TimelineEventDetailSerializer,
    TimelineEventListSerializer,
    ScientificSourceSerializer,
    UserNoteSerializer,
    UserSerializer,
)
from .services import (
    advance_case_attempt,
    build_personal_case_analytics_detail,
    build_personal_case_analytics_overview,
    start_or_resume_case_attempt,
    submit_case,
    submit_quiz,
)
from .study_planning import (
    StudyPlanningError,
    create_study_plan,
    get_user_plan,
    replace_plan_availability,
    replace_plan_scopes,
    study_plan_payload,
    study_plan_queryset,
    study_scope_catalog,
    study_settings_for_user,
    study_settings_payload,
    transition_study_plan,
    update_study_plan,
    update_study_settings,
)
from .study_scheduler import (
    complete_study_block,
    generate_study_plan,
    get_study_plan_schedule,
    reschedule_study_block,
    skip_study_block,
    study_block_payload,
    unlock_study_block,
)
from .validation import positive_int


def _object_payload(request):
    if not isinstance(request.data, Mapping):
        raise ValidationError({"detail": "بدنه درخواست باید یک شیء JSON باشد."})
    return request.data


def available_quizzes():
    return Quiz.objects.filter(is_active=True, archived_at__isnull=True).filter(
        Q(disorder__isnull=True) | Q(disorder__is_active=True)
    )


def available_clinical_cases():
    queryset = ClinicalCase.objects.filter(is_active=True)
    queryset = queryset.filter(
        current_revision__isnull=False,
        current_revision__case_id=F("id"),
        current_revision__status=atlas_models.CaseRevision.Status.PUBLISHED,
        current_revision__entry_step__isnull=False,
        current_revision__entry_step__is_active=True,
        current_revision__entry_step__revision_id=F("current_revision_id"),
        current_revision__entry_step__case_id=F("id"),
    )
    return queryset.filter(
        Q(current_revision__primary_disorder__isnull=True)
        | Q(current_revision__primary_disorder__is_active=True)
    )


def public_available_clinical_cases():
    from .cms_case_publication import blocked_current_case_ids
    return available_clinical_cases().exclude(pk__in=blocked_current_case_ids())


def current_case_revision_prefetch():
    return Prefetch(
        "clinical_case_revisions",
        queryset=(
            atlas_models.CaseRevision.objects.filter(
                status=atlas_models.CaseRevision.Status.PUBLISHED,
                case__is_active=True,
                case__current_revision_id=F("id"),
                entry_step__isnull=False,
                entry_step__is_active=True,
                entry_step__revision_id=F("id"),
                entry_step__case_id=F("case_id"),
            )
            .select_related("case")
            .order_by("title", "id")
        ),
        to_attr="current_case_revisions",
    )


def clinical_case_is_runnable(clinical_case):
    revision = clinical_case.current_revision if clinical_case.current_revision_id else None
    if revision is None:
        return False
    entry_step = revision.entry_step if revision.entry_step_id else None
    primary_disorder = revision.primary_disorder if revision.primary_disorder_id else None
    from .cms_case_publication import current_publication_allowed
    return bool(
        current_publication_allowed(clinical_case)
        and clinical_case.is_active
        and revision.case_id == clinical_case.id
        and revision.status == atlas_models.CaseRevision.Status.PUBLISHED
        and entry_step is not None
        and entry_step.is_active
        and entry_step.revision_id == revision.id
        and entry_step.case_id == clinical_case.id
        and (primary_disorder is None or primary_disorder.is_active)
    )


def case_attempt_state_queryset():
    return (
        CaseAttempt.objects.filter(case_id__in=public_items(ClinicalCase.objects.all())).select_related(
            "case",
            "revision",
            "revision__primary_disorder",
            "current_step",
        )
        .prefetch_related(
            "current_step__questions__choices",
            "events",
        )
    )


def _non_negative_state_version(value):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValidationError({"state_version": "state_version باید یک عدد صحیح نامنفی باشد."})
    if isinstance(value, str):
        value = value.strip()
        if not value or not value.isascii() or not value.isdigit() or len(value) > 12:
            raise ValidationError({"state_version": "state_version معتبر نیست."})
    parsed = int(value)
    if parsed < 0:
        raise ValidationError({"state_version": "state_version نمی‌تواند منفی باشد."})
    return parsed


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        return Response({
            "user": UserSerializer(user).data,
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        }, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def me(request):
    return Response(UserSerializer(request.user).data)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def logout(request):
    payload = _object_payload(request)
    refresh = payload.get("refresh")
    if not isinstance(refresh, str) or not refresh.strip():
        raise ValidationError({"refresh": "توکن refresh معتبر نیست."})
    try:
        token = RefreshToken(refresh.strip())
        if str(token.get("user_id") or "") != str(request.user.pk):
            raise ValidationError({"refresh": "توکن refresh متعلق به کاربر فعلی نیست."})
        token.blacklist()
    except TokenError:
        raise ValidationError({"refresh": "توکن refresh معتبر نیست یا قبلاً باطل شده است."})
    return Response(status=status.HTTP_204_NO_CONTENT)


def public_categories():
    return (
        public_resources(Category).filter(is_active=True)
        .annotate(disorder_count=Count("disorders", filter=Q(disorders__is_active=True)))
        .filter(disorder_count__gt=0)
    )


@api_view(["GET"])
def categories(request):
    data = []
    for category in public_categories():
        data.append({
            "slug": category.slug,
            "name_en": category.name_en,
            "name_fa": category.name_fa,
            "description": public_summary(category, category.description),
            "disorder_count": category.disorder_count,
        })
    return Response(data)


class DisorderListView(PublicReadMixin, generics.ListAPIView):
    serializer_class = DisorderListSerializer

    def get_queryset(self):
        qs = public_resources(Disorder).filter(is_active=True).select_related("category")
        category = self.request.query_params.get("category")
        q = bound_search_query(self.request.query_params.get("q", ""))
        if category:
            qs = qs.filter(category__slug=category)
        if q:
            qs = qs.filter(icontains_any(
                (
                    "name_en",
                    "name_fa",
                    "slug",
                    "short_description",
                    "overview",
                    "clinical_features",
                ),
                q,
            ) | _public_disorder_link_match(q, search_description=True)).annotate(
                _direct_name_match=Case(
                    When(icontains_any(("name_en", "name_fa"), q), then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                )
            ).order_by("_direct_name_match", "name_en").distinct()
        return qs


class DisorderDetailView(PublicReadMixin, generics.RetrieveAPIView):
    serializer_class = DisorderDetailSerializer
    lookup_field = "slug"
    queryset = (
        Disorder.objects.filter(is_active=True)
        .select_related("category")
        .prefetch_related(
            "symptom_links__symptom",
            "outgoing_relationships__related_disorder",
            "incoming_relationships__disorder",
            "source_links__source",
            "quizzes",
            current_case_revision_prefetch(),
            "concept_links__concept",
            "therapy_links__therapy__family",
            "therapy_links__source_links__source",
        )
    )



@api_view(["GET"])
def compare_disorders(request):
    slugs = [x.strip() for x in request.query_params.get("slugs", "").split(",") if x.strip()]
    if not 2 <= len(slugs) <= 4:
        return Response({"detail": "بین ۲ تا ۴ اختلال انتخاب کن."}, status=400)
    if len(set(slugs)) != len(slugs):
        return Response({"detail": "هر اختلال فقط یک بار می‌تواند در مقایسه باشد."}, status=400)
    qs = (
        public_resources(Disorder).filter(slug__in=slugs, is_active=True)
        .select_related("category")
        .prefetch_related(
            "symptom_links__symptom",
            "outgoing_relationships__related_disorder",
            "incoming_relationships__disorder",
            "source_links__source",
            "quizzes",
            current_case_revision_prefetch(),
            "concept_links__concept",
            "therapy_links__therapy__family",
            "therapy_links__source_links__source",
        )
    )
    by_slug = {x.slug: x for x in qs}
    missing = [slug for slug in slugs if slug not in by_slug]
    if missing:
        return Response({"detail": "یک یا چند اختلال انتخاب‌شده پیدا نشد."}, status=404)
    ordered = [by_slug[s] for s in slugs]
    return Response(DisorderDetailSerializer(ordered, many=True).data)


class QuizListView(PublicReadMixin, generics.ListAPIView):
    serializer_class = QuizListSerializer
    queryset = available_quizzes().select_related("disorder", "disorder__category").prefetch_related("questions").order_by("title", "id")


class QuizDetailView(PublicReadMixin, generics.RetrieveAPIView):
    serializer_class = QuizDetailSerializer
    lookup_field = "slug"
    queryset = available_quizzes().select_related("disorder", "disorder__category").prefetch_related("questions__choices")


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def quiz_submit(request, slug):
    quiz = get_object_or_404(public_items(available_quizzes()).prefetch_related("questions__choices"), slug=slug)
    payload = _object_payload(request)
    attempt, feedback = submit_quiz(user=request.user, quiz=quiz, answers=payload.get("answers", []))
    return Response({
        "attempt_id": attempt.id,
        "score": attempt.score,
        "correct_count": attempt.correct_count,
        "total_questions": attempt.total_questions,
        "feedback": feedback,
    })


class ClinicalCaseListView(PublicReadMixin, generics.ListAPIView):
    serializer_class = ClinicalCaseListSerializer

    def get_queryset(self):
        from .cms_case_publication import blocked_current_case_ids
        return super().get_queryset().exclude(pk__in=blocked_current_case_ids())
    queryset = (
        available_clinical_cases()
        .select_related(
            "current_revision",
            "current_revision__primary_disorder",
            "current_revision__primary_disorder__category",
        )
        .prefetch_related("current_revision__steps")
        .annotate(
            difficulty_order=Case(
                When(current_revision__difficulty=ClinicalCase.Difficulty.INTRODUCTORY, then=Value(0)),
                When(current_revision__difficulty=ClinicalCase.Difficulty.INTERMEDIATE, then=Value(1)),
                When(current_revision__difficulty=ClinicalCase.Difficulty.ADVANCED, then=Value(2)),
                default=Value(3),
                output_field=IntegerField(),
            )
        )
        .order_by("difficulty_order", "current_revision__title", "id")
    )


class ClinicalCaseDetailView(PublicReadMixin, generics.RetrieveAPIView):
    serializer_class = ClinicalCaseDetailSerializer

    def get_queryset(self):
        from .cms_case_publication import blocked_current_case_ids
        return super().get_queryset().exclude(pk__in=blocked_current_case_ids())
    lookup_field = "slug"
    queryset = (
        available_clinical_cases()
        .select_related(
            "current_revision",
            "current_revision__primary_disorder",
            "current_revision__primary_disorder__category",
        )
        .prefetch_related("current_revision__steps__questions__choices")
    )


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def case_submit(request, slug):
    case = get_object_or_404(public_items(public_available_clinical_cases()).prefetch_related("steps__questions__choices"), slug=slug)
    payload = _object_payload(request)
    attempt, feedback = submit_case(user=request.user, clinical_case=case, answers=payload.get("answers", []))
    return Response({
        "attempt_id": attempt.id,
        "score": attempt.score,
        "max_score": attempt.max_score,
        "feedback": feedback,
    })


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def case_attempt_start(request, slug):
    clinical_case = get_object_or_404(
        public_items(public_available_clinical_cases()).select_related("current_revision__entry_step"),
        slug=slug,
    )
    attempt, created = start_or_resume_case_attempt(user=request.user, clinical_case=clinical_case)
    state = get_object_or_404(case_attempt_state_queryset(), pk=attempt.pk, user=request.user)
    data = dict(CaseAttemptStateSerializer(state).data)
    data["resumed"] = not created
    return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def case_attempt_current(request, slug):
    clinical_case = get_object_or_404(ClinicalCase, slug=slug)
    states = list(
        case_attempt_state_queryset()
        .filter(user=request.user, case=clinical_case, status=CaseAttempt.Status.IN_PROGRESS)
        .order_by("-created_at", "-id")[:2]
    )
    if not states:
        return Response({"detail": "attempt در حال اجرا برای این کیس وجود ندارد."}, status=status.HTTP_404_NOT_FOUND)
    if len(states) > 1:
        raise ValidationError("برای این کاربر و کیس بیش از یک attempt در حال اجرا وجود دارد؛ audit لازم است.")
    return Response(CaseAttemptStateSerializer(states[0]).data)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def case_attempt_detail(request, attempt_id):
    state = get_object_or_404(case_attempt_state_queryset(), pk=attempt_id, user=request.user)
    return Response(CaseAttemptStateSerializer(state).data)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def case_attempt_decision(request, attempt_id):
    payload = _object_payload(request)
    step_id = positive_int(payload.get("step_id"), field="step_id")
    state_version = _non_negative_state_version(payload.get("state_version"))
    raw_choice_id = payload.get("choice_id")
    choice_id = None if raw_choice_id is None else positive_int(raw_choice_id, field="choice_id")

    owned_attempt = get_object_or_404(case_attempt_state_queryset(), pk=attempt_id, user=request.user)
    attempt, event, idempotent = advance_case_attempt(
        user=request.user,
        attempt=owned_attempt,
        step_id=step_id,
        choice_id=choice_id,
        state_version=state_version,
    )
    state = get_object_or_404(case_attempt_state_queryset(), pk=attempt.pk, user=request.user)
    data = dict(CaseAttemptStateSerializer(state).data)
    data["event_id"] = event.id
    data["idempotent"] = idempotent
    return Response(data)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def case_analytics_overview(request):
    return Response(build_personal_case_analytics_overview(user=request.user))


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def case_analytics_detail(request, slug):
    try:
        clinical_case = public_resources(ClinicalCase).select_related(
            "current_revision",
            "current_revision__entry_step",
            "current_revision__primary_disorder",
        ).get(slug=slug)
    except ClinicalCase.DoesNotExist:
        return Response(
            {"detail": "کیس موردنظر پیدا نشد.", "code": "case_not_found"},
            status=status.HTTP_404_NOT_FOUND,
        )

    is_runnable = clinical_case_is_runnable(clinical_case)
    payload = build_personal_case_analytics_detail(user=request.user, clinical_case=clinical_case)
    if payload is None:
        if not is_runnable:
            return Response(
                {"detail": "کیس موردنظر در دسترس نیست.", "code": "case_not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            {
                "detail": "برای این کاربر سابقه‌ای از این کیس وجود ندارد.",
                "code": "case_history_not_found",
            },
            status=status.HTTP_404_NOT_FOUND,
        )

    payload["case"]["is_runnable"] = is_runnable
    return Response(payload)


@api_view(["GET", "POST"])
@permission_classes([permissions.IsAuthenticated])
def bookmarks(request):
    if request.method == "GET":
        qs = Bookmark.objects.filter(user=request.user, disorder__is_active=True).select_related("disorder", "disorder__category").order_by("-created_at")
        return Response(BookmarkSerializer(qs, many=True).data)

    payload = _object_payload(request)
    slug = payload.get("slug")
    if not isinstance(slug, str) or not slug.strip():
        raise ValidationError({"slug": "شناسه اختلال باید یک slug معتبر باشد."})
    slug = slug.strip()
    disorder = get_object_or_404(public_resources(Disorder), slug=slug, is_active=True)
    bookmark, created = Bookmark.objects.get_or_create(user=request.user, disorder=disorder)
    if created:
        record_activity(request.user, StudyActivity.Kind.BOOKMARK_SAVED, disorder=disorder)
    return Response(BookmarkSerializer(bookmark).data, status=201 if created else 200)


@api_view(["DELETE"])
@permission_classes([permissions.IsAuthenticated])
def bookmark_delete(request, slug):
    Bookmark.objects.filter(user=request.user, disorder__slug=slug).delete()
    return Response(status=204)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
@transaction.atomic
def progress_view(request, slug):
    disorder = get_object_or_404(public_resources(Disorder), slug=slug, is_active=True)
    progress, _ = UserProgress.objects.select_for_update().get_or_create(user=request.user, disorder=disorder)
    progress.progress_percent = max(progress.progress_percent, 25)
    progress.last_viewed_at = timezone.now()
    progress.save(update_fields=("progress_percent", "last_viewed_at", "updated_at"))
    record_activity(request.user, StudyActivity.Kind.DISORDER_VIEW, disorder=disorder)
    return Response({
        "slug": disorder.slug,
        "progress_percent": progress.progress_percent,
        "status": progress.status,
    })


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def notes(request):
    qs = UserNote.objects.filter(user=request.user, disorder__is_active=True).select_related("disorder", "disorder__category")
    return Response(UserNoteSerializer(qs, many=True).data)


@api_view(["GET", "PUT", "DELETE"])
@permission_classes([permissions.IsAuthenticated])
def note_detail(request, slug):
    disorder = get_object_or_404(public_resources(Disorder), slug=slug, is_active=True)
    note = UserNote.objects.filter(user=request.user, disorder=disorder).first()

    if request.method == "GET":
        if not note:
            return Response({"disorder_slug": slug, "body": "", "exists": False})
        data = UserNoteSerializer(note).data
        data["exists"] = True
        return Response(data)

    if request.method == "DELETE":
        if note:
            note.delete()
        return Response(status=204)

    payload = _object_payload(request)
    if "body" not in payload or not isinstance(payload["body"], str):
        raise ValidationError({"body": "متن یادداشت باید رشته متنی باشد."})
    body = payload["body"].strip()
    if len(body) > 12000:
        return Response({"detail": "یادداشت بیش از حد طولانی است."}, status=400)
    if not body:
        if note:
            note.delete()
        return Response({"disorder_slug": slug, "body": "", "exists": False})
    note, _ = UserNote.objects.update_or_create(
        user=request.user,
        disorder=disorder,
        defaults={"body": body},
    )
    record_activity(request.user, StudyActivity.Kind.NOTE_SAVED, disorder=disorder)
    data = UserNoteSerializer(note).data
    data["exists"] = True
    return Response(data)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def dashboard(request):
    bookmarks_qs = Bookmark.objects.filter(user=request.user, disorder__is_active=True).select_related("disorder", "disorder__category").order_by("-created_at")
    progress_qs = UserProgress.objects.filter(user=request.user, disorder__is_active=True).select_related("disorder", "disorder__category").order_by("-last_viewed_at")
    quiz_attempts = eligible_evidence(request.user.quiz_attempts.all(), "quiz_attempt").filter(
        Q(quiz__disorder__isnull=True) | Q(quiz__disorder__is_active=True),
        Q(quiz__is_active=True) | Q(quiz__archived_at__isnull=False),
        status="completed",
    ).select_related("quiz", "quiz__disorder").order_by("-completed_at")
    case_attempts = eligible_evidence(request.user.case_attempts.all(), "case_attempt").filter(
        Q(revision__primary_disorder__isnull=True) | Q(revision__primary_disorder__is_active=True),
        status="completed",
        case__is_active=True,
    ).select_related("case", "revision", "revision__primary_disorder").order_by("-completed_at")
    notes_qs = UserNote.objects.filter(user=request.user, disorder__is_active=True).select_related("disorder", "disorder__category").order_by("-updated_at")
    concept_bookmarks_qs = ConceptBookmark.objects.filter(user=request.user, concept__is_active=True).select_related("concept").order_by("-created_at")
    concept_notes_qs = ConceptNote.objects.filter(user=request.user, concept__is_active=True).select_related("concept").order_by("-updated_at")
    therapy_bookmarks_qs = TherapyBookmark.objects.filter(
        user=request.user,
        therapy__in=public_resources(Therapy).filter(is_active=True),
    ).select_related("therapy", "therapy__family").order_by("-created_at")
    therapy_notes_qs = TherapyNote.objects.filter(
        user=request.user,
        therapy__in=public_resources(Therapy).filter(is_active=True),
    ).select_related("therapy", "therapy__family").order_by("-updated_at")
    concept_progress_qs = UserConceptProgress.objects.filter(user=request.user, concept__is_active=True).select_related("concept")
    visible_cards = public_items(available_flashcards())
    due_flashcards = UserFlashcardProgress.objects.filter(
        user=request.user,
        flashcard_id__in=visible_cards.values_list("id", flat=True),
        due_at__lte=timezone.now(),
    ).count()
    unseen_flashcards = visible_cards.exclude(
        id__in=UserFlashcardProgress.objects.filter(user=request.user).values_list("flashcard_id", flat=True)
    ).count()

    completed_quizzes = quiz_attempts.count()
    avg_quiz_score = 0
    if completed_quizzes:
        avg_quiz_score = round(sum(quiz_attempts.values_list("score", flat=True)) / completed_quizzes)

    completed_cases = case_attempts.count()
    case_percentages = [
        round(a.score * 100 / a.max_score) if a.max_score else 0
        for a in case_attempts
    ]
    avg_case_score = round(sum(case_percentages) / len(case_percentages)) if case_percentages else 0

    activity_dates = set()
    for value in quiz_attempts.values_list("completed_at", flat=True):
        if value:
            activity_dates.add(value.date())
    for value in case_attempts.values_list("completed_at", flat=True):
        if value:
            activity_dates.add(value.date())
    for value in progress_qs.values_list("last_viewed_at", flat=True):
        if value:
            activity_dates.add(value.date())
    for value in concept_progress_qs.values_list("last_viewed_at", flat=True):
        if value:
            activity_dates.add(value.date())
    for value in eligible_evidence(StudyActivity.objects.filter(user=request.user), "activity").values_list("occurred_at", flat=True):
        if value:
            activity_dates.add(value.date())

    weak_topics = [
        {
            "slug": p.disorder.slug,
            "name_fa": p.disorder.name_fa,
            "name_en": p.disorder.name_en,
            "progress_percent": p.progress_percent,
        }
        for p in progress_qs.filter(progress_percent__lt=80).order_by("progress_percent", "-last_viewed_at")[:4]
    ]

    return Response({
        "saved_topics": bookmarks_qs.count() + concept_bookmarks_qs.count() + therapy_bookmarks_qs.count(),
        "disorders_studied": progress_qs.count(),
        "concepts_studied": concept_progress_qs.count(),
        "concepts_mastered": concept_progress_qs.filter(status=UserConceptProgress.Status.COMPLETED).count(),
        "topics_studied": progress_qs.count() + concept_progress_qs.count(),
        "quizzes_completed": completed_quizzes,
        "quiz_accuracy": avg_quiz_score,
        "cases_completed": completed_cases,
        "case_accuracy": avg_case_score,
        "notes_count": notes_qs.count() + concept_notes_qs.count() + therapy_notes_qs.count(),
        "study_days": len(activity_dates),
        "streak": current_streak(request.user),
        "heatmap": activity_heatmap(request.user, days=42),
        "recommendations": get_recommendations(request.user),
        "review_due": due_flashcards,
        "review_new": unseen_flashcards,
        "daily_challenge_completed": bool(challenge_attempt_for_today(request.user)),
        "recent_saved": BookmarkSerializer(bookmarks_qs[:4], many=True).data,
        "recent_concept_saved": [
            {
                "id": row.id,
                "slug": row.concept.slug,
                "name_en": row.concept.name_en,
                "name_fa": row.concept.name_fa,
                "kind": row.concept.kind,
            }
            for row in concept_bookmarks_qs[:4]
        ],
        "recent_therapy_saved": [
            {
                "id": row.id,
                "slug": row.therapy.slug,
                "name_en": row.therapy.name_en,
                "name_fa": row.therapy.name_fa,
                "family": row.therapy.family.name_fa or row.therapy.family.name_en,
            }
            for row in therapy_bookmarks_qs[:4]
        ],
        "recent_notes": UserNoteSerializer(notes_qs[:4], many=True).data,
        "recent_concept_notes": [
            {
                "id": row.id,
                "slug": row.concept.slug,
                "name_en": row.concept.name_en,
                "name_fa": row.concept.name_fa,
                "body": row.body,
            }
            for row in concept_notes_qs[:4]
        ],
        "recent_therapy_notes": [
            {
                "id": row.id,
                "slug": row.therapy.slug,
                "name_en": row.therapy.name_en,
                "name_fa": row.therapy.name_fa,
                "family": row.therapy.family.name_fa or row.therapy.family.name_en,
                "body": row.body,
            }
            for row in therapy_notes_qs[:4]
        ],
        "weak_topics": weak_topics,
        "recent_quizzes": [
            {
                "id": a.id,
                "title": a.quiz.title,
                "slug": a.quiz.slug,
                "score": a.score,
                "completed_at": a.completed_at,
            }
            for a in quiz_attempts[:4]
        ],
        "recent_cases": [
            {
                "id": a.id,
                "title": a.revision.title or a.case.title,
                "slug": a.case.slug,
                "score": a.score,
                "max_score": a.max_score,
                "completed_at": a.completed_at,
            }
            for a in case_attempts[:4]
        ],
        "continue_learning": [
            {
                "slug": p.disorder.slug,
                "name_en": p.disorder.name_en,
                "name_fa": p.disorder.name_fa,
                "progress_percent": p.progress_percent,
                "status": p.status,
            }
            for p in progress_qs[:6]
        ],
        "continue_concepts": [
            {
                "slug": p.concept.slug,
                "name_en": p.concept.name_en,
                "name_fa": p.concept.name_fa,
                "progress_percent": p.progress_percent,
                "status": p.status,
            }
            for p in concept_progress_qs.order_by("-last_viewed_at", "-last_reviewed_at")[:6]
        ],
    })


# Unified concept, study, graph, and practice views
from collections.abc import Mapping

from django.db import IntegrityError, transaction
from django.db.models import Case, Count, IntegerField, Q, Value, When
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .learning import (
    activity_heatmap,
    available_flashcards,
    challenge_attempt_for_today,
    challenge_public_eligible,
    current_streak,
    get_recommendations,
    get_review_queue,
    mark_concept_viewed,
    record_activity,
    review_flashcard,
    today_challenge,
)
from .models import (
    Category,
    ClinicalCase,
    Concept,
    ConceptBookmark,
    ConceptNote,
    ConceptRelationship,
    ConceptSymptom,
    CognitiveDistortionPracticeAttempt,
    DailyChallenge,
    DailyChallengeAttempt,
    DSMRecord,
    DSMRecordRelation,
    Disorder,
    DisorderConcept,
    Quiz,
    DisorderSymptom,
    StudyActivity,
    Symptom,
    UserConceptProgress,
    UserFlashcardProgress,
)
from .search_utils import icontains_any
from .serializers import DisorderListSerializer
from .validation import positive_int
from .serializers import (
    ConceptBookmarkSerializer,
    ConceptCatalogSerializer,
    ConceptDetailSerializer,
    ConceptListSerializer,
    ConceptNoteSerializer,
    DailyChallengeSerializer,
    FlashcardProgressSerializer,
    FlashcardSerializer,
)




def _positive_int(value, *, field):
    return positive_int(value, field=field)


class ConceptListView(PublicReadMixin, generics.ListAPIView):
    serializer_class = ConceptCatalogSerializer

    def get_queryset(self):
        qs = public_resources(Concept).filter(is_active=True).prefetch_related(
            "aliases",
            "disorder_links__disorder",
            "flashcards",
            "outgoing_concept_relationships__target_concept",
            "incoming_concept_relationships__source_concept",
        )
        kind = self.request.query_params.get("kind", "").strip()
        domain = self.request.query_params.get("domain", "").strip()
        subtype = self.request.query_params.get("subtype", "").strip()
        q = bound_search_query(self.request.query_params.get("q", ""))
        if kind:
            qs = qs.filter(kind=kind)
        if domain:
            qs = qs.filter(domain=domain)
        if subtype:
            qs = qs.filter(subtype=subtype)
        if q:
            qs = qs.filter(icontains_any(
                (
                    "name_en", "name_fa", "slug", "simple_definition", "academic_definition", "example",
                    "counterexample", "recognition_cues", "common_confusions",
                ),
                q,
            ) | _public_concept_alias_match(q)).distinct()
        return qs


class ConceptDetailView(PublicReadMixin, generics.RetrieveAPIView):
    serializer_class = ConceptDetailSerializer
    lookup_field = "slug"
    queryset = (
        Concept.objects.filter(is_active=True)
        .prefetch_related(
            "aliases",
            "outgoing_concept_relationships__target_concept",
            "outgoing_concept_relationships__source_links__source",
            "incoming_concept_relationships__source_concept",
            "incoming_concept_relationships__source_links__source",
            "disorder_links__disorder__category",
            "symptom_links__symptom",
            "therapy_links__therapy__family",
            "therapy_links__source_links__source",
            "technique_links__technique",
            "technique_links__source_links__source",
            "source_links__source",
            "flashcards",
        )
    )


class FlashcardListView(PublicReadMixin, generics.ListAPIView):
    serializer_class = FlashcardSerializer

    def get_queryset(self):
        qs = available_flashcards(include_restricted_metadata=True).select_related("concept", "disorder", "disorder__category")
        concept = self.request.query_params.get("concept", "").strip()
        disorder = self.request.query_params.get("disorder", "").strip()
        difficulty = self.request.query_params.get("difficulty", "").strip()
        if concept:
            qs = qs.filter(concept__slug=concept)
        if disorder:
            qs = qs.filter(disorder__slug=disorder)
        if difficulty:
            qs = qs.filter(difficulty=difficulty)
        return qs


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def concept_view(request, slug):
    concept = get_object_or_404(public_resources(Concept), slug=slug, is_active=True)
    progress = mark_concept_viewed(request.user, concept)
    return Response({
        "slug": concept.slug,
        "progress_percent": progress.progress_percent,
        "status": progress.status,
    })


def public_search_symptoms():
    links = public_resources(DisorderSymptom).filter(disorder__in=public_resources(Disorder).filter(is_active=True))
    return public_resources(Symptom).filter(pk__in=links.values("symptom_id"))


def _public_disorder_link_match(q, *, search_description=False):
    records = public_rights(public_resources(DSMRecord), "dsm_record", "text").filter(
        is_active=True, linked_disorder_id__isnull=False,
    ).filter(icontains_any(("search_text",), q))
    fields = ("name_en", "name_fa", "description") if search_description else ("name_en", "name_fa")
    symptoms = public_resources(Symptom).filter(icontains_any(fields, q))
    links = public_resources(DisorderSymptom).filter(symptom__in=symptoms)
    return Q(pk__in=records.values("linked_disorder_id")) | Q(pk__in=links.values("disorder_id"))


def _public_concept_alias_match(q):
    aliases = public_resources(atlas_models.ConceptAlias).filter(icontains_any(("text",), q))
    return Q(pk__in=aliases.values("concept_id"))


def _therapy_alias_match(q, *, technique=False, exact=False):
    model, parent = (atlas_models.TechniqueAlias, "technique_id") if technique else (atlas_models.TherapyAlias, "therapy_id")
    name = Q(text__iexact=q) if exact else icontains_any(("text",), q)
    return Q(pk__in=public_resources(model).filter(name).values(parent))


@api_view(["GET"])
def global_search(request):
    q = request.query_params.get("q", "").strip()
    empty_payload = {
        "query": q,
        "disorders": [],
        "concepts": [],
        "symptoms": [],
        "therapies": [],
        "techniques": [],
        "psychologists": [],
        "theories": [],
        "timeline_events": [],
        "brain_entities": [],
        "assessments": [],
    }
    if len(q) < 2:
        return Response(empty_payload)

    disorders = (
        public_resources(Disorder).filter(is_active=True)
        .filter(icontains_any(
            (
                "slug",
                "name_en",
                "name_fa",
                "short_description",
            ),
            q,
        ) | _public_disorder_link_match(q))
        .annotate(
            _direct_name_match=Case(
                When(icontains_any(("name_en", "name_fa"), q), then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .select_related("category")
        .order_by("_direct_name_match", "name_en")
        .distinct()[:10]
    )
    concepts = (
        public_resources(Concept).filter(is_active=True)
        .filter(icontains_any(
            (
                "slug", "name_en", "name_fa", "simple_definition", "academic_definition", "example",
                "counterexample", "recognition_cues", "common_confusions",
            ),
            q,
        ) | _public_concept_alias_match(q))
        .prefetch_related(
            "aliases",
            "disorder_links__disorder",
            "flashcards",
            "outgoing_concept_relationships__target_concept",
            "incoming_concept_relationships__source_concept",
        ).distinct()[:10]
    )
    symptoms = list(
        public_search_symptoms()
        .filter(icontains_any(("slug", "name_en", "name_fa", "description"), q))
        .prefetch_related("disorder_links__disorder__category")
        .distinct()[:10]
    )

    def exact_first_rows(queryset):
        rows = list(queryset)
        if rows and getattr(rows[0], "_search_exact", 1) == 0:
            return [row for row in rows if row._search_exact == 0]
        return rows

    therapy_base = public_resources(Therapy).filter(is_active=True, family__is_active=True).select_related("family")
    therapy_exact = (
        Q(name_en__iexact=q)
        | Q(name_fa__iexact=q)
        | Q(slug__iexact=q)
        | _therapy_alias_match(q, exact=True)
    )
    therapy_partial = icontains_any(
        (
            "slug", "name_en", "name_fa", "summary", "academic_definition",
            "core_principles", "family__name_en", "family__name_fa",
        ),
        q,
    ) | _therapy_alias_match(q)
    therapies = exact_first_rows(
        therapy_base.filter(therapy_exact | therapy_partial)
        .annotate(
            _search_exact=Case(
                When(therapy_exact, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .prefetch_related(
            "aliases",
            "classification_links__classification",
            "technique_links__technique",
            "disorder_links__disorder",
            "concept_links__concept",
        )
        .distinct()
        .order_by("_search_exact", "name_en", "id")[:10]
    )

    technique_base = public_resources(Technique).filter(is_active=True)
    technique_exact = (
        Q(name_en__iexact=q)
        | Q(name_fa__iexact=q)
        | Q(slug__iexact=q)
        | _therapy_alias_match(q, technique=True, exact=True)
    )
    technique_partial = icontains_any(
        ("slug", "name_en", "name_fa", "summary", "academic_definition"),
        q,
    ) | _therapy_alias_match(q, technique=True)
    techniques = exact_first_rows(
        technique_base.filter(technique_exact | technique_partial)
        .annotate(
            _search_exact=Case(
                When(technique_exact, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .prefetch_related(
            "aliases",
            "therapy_links__therapy__family",
            "concept_links__concept",
        )
        .distinct()
        .order_by("_search_exact", "name_en", "id")[:10]
    )

    psychologist_base = public_resources(atlas_models.Psychologist).filter(is_active=True)
    psychologist_aliases = public_resources(atlas_models.PsychologistAlias).filter(psychologist_id=OuterRef("pk"))
    psychologist_exact = (
        Q(name_en__iexact=q)
        | Q(name_fa__iexact=q)
        | Q(slug__iexact=q)
        | Q(Exists(psychologist_aliases.filter(text__iexact=q)))
    )
    psychologist_partial = icontains_any(
        (
            "slug", "name_en", "name_fa", "summary_en", "summary_fa", "role_en", "role_fa",
            "nationality_en", "nationality_fa", "historical_context_en", "historical_context_fa",
        ),
        q,
    ) | Q(Exists(psychologist_aliases.filter(icontains_any(("text",), q))))
    psychologists = exact_first_rows(
        _v063_psychologist_counts(
            psychologist_base.filter(psychologist_exact | psychologist_partial)
            .annotate(
                _search_exact=Case(
                    When(psychologist_exact, then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                )
            )
            .prefetch_related("aliases")
            .distinct()
        ).order_by("_search_exact", "name_en", "id")[:10]
    )

    theory_base = public_resources(atlas_models.Theory).filter(is_active=True)
    theory_aliases = public_resources(atlas_models.TheoryAlias).filter(theory_id=OuterRef("pk"))
    theory_exact = (
        Q(name_en__iexact=q)
        | Q(name_fa__iexact=q)
        | Q(slug__iexact=q)
        | Q(Exists(theory_aliases.filter(text__iexact=q)))
    )
    theory_partial = icontains_any(
        (
            "slug", "name_en", "name_fa", "summary_en", "summary_fa", "core_proposition_en",
            "core_proposition_fa", "historical_context_en", "historical_context_fa", "domain",
            "period_text", "modern_status",
        ),
        q,
    ) | Q(Exists(theory_aliases.filter(icontains_any(("text",), q))))
    theories = exact_first_rows(
        _v063_theory_counts(
            theory_base.filter(theory_exact | theory_partial)
            .annotate(
                _search_exact=Case(
                    When(theory_exact, then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                )
            )
            .prefetch_related("aliases")
            .distinct()
        ).order_by("_search_exact", "name_en", "id")[:10]
    )

    timeline_base = public_resources(atlas_models.TimelineEvent).filter(is_active=True)
    timeline_exact = (
        Q(title_en__iexact=q)
        | Q(title_fa__iexact=q)
        | Q(slug__iexact=q)
        | Q(date_text__iexact=q)
    )
    timeline_partial = icontains_any(
        (
            "slug", "title_en", "title_fa", "description_en", "description_fa",
            "historical_importance_en", "historical_importance_fa", "category", "date_text",
        ),
        q,
    )
    timeline_events = exact_first_rows(
        _v063_timeline_counts(
            timeline_base.filter(timeline_exact | timeline_partial)
            .annotate(
                _search_exact=Case(
                    When(timeline_exact, then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                )
            )
            .distinct()
        ).order_by("_search_exact", "year_start", "exact_date", "title_en", "id")[:10]
    )

    brain_entities = ranked_public_search(
        anatomy_queryset(), q, valid_aliases().filter(entity_id=OuterRef("pk")),
        ("slug", "name_en", "name_fa", "description_en", "description_fa"),
    )[:10]
    assessment_sets = public_sets()
    from .cms_public_alias_disambiguation import public_exact_alias_disambiguation
    assessments = ranked_public_search(
        loaded_instruments(assessment_sets), q, assessment_sets["aliases"].filter(instrument_id=OuterRef("pk")),
        ("slug", "name_en", "name_fa", "description", "construct_overview"),
        extra_match=Exists(assessment_sets["versions"].filter(instrument_id=OuterRef("pk")).filter(
            icontains_any(("label", "key"), q))),
    )[:10]

    # Reuse the already prefetched public aliases and their serializer gates.
    # Separate exact-alias SQL queries broke the long-standing 13-query budget.
    brain_payload = BrainAnatomyListSerializer(brain_entities, many=True).data
    assessment_payload = AssessmentSerializer(assessments, many=True).data
    return Response({
        "query": q,
        "disorders": DisorderListSerializer(disorders, many=True).data,
        "concepts": ConceptCatalogSerializer(concepts, many=True).data,
        "symptoms": [
            {
                "slug": symptom.slug,
                "name_en": symptom.name_en,
                "name_fa": symptom.name_fa,
                "description": public_summary(symptom, symptom.description),
                "domain": symptom.domain,
                "disorders": DisorderListSerializer(
                    [
                        link.disorder
                        for link in symptom.disorder_links.all()
                        if link.disorder.is_active and public_visible(link.disorder)
                    ][:4],
                    many=True,
                ).data,
            }
            for symptom in symptoms
        ],
        "therapies": TherapyListSerializer(therapies, many=True).data,
        "techniques": TechniqueListSerializer(techniques, many=True).data,
        "psychologists": PsychologistListSerializer(psychologists, many=True).data,
        "theories": TheoryListSerializer(theories, many=True).data,
        "timeline_events": TimelineEventListSerializer(timeline_events, many=True).data,
        "brain_entities": brain_payload,
        "assessments": assessment_payload,
        "alias_disambiguation": public_exact_alias_disambiguation(q, brain_payload, assessment_payload),
    })


def _linked_dsm_nearby_edges():
    rows = (
        public_resources(DSMRecordRelation).filter(
            relationship_type=DSMRecordRelation.Kind.NEARBY,
            source__in=public_resources(DSMRecord), target__in=public_resources(DSMRecord),
            source__linked_disorder__in=public_resources(Disorder), target__linked_disorder__in=public_resources(Disorder),
            source__corpus__is_active=True,
            target__corpus__is_active=True,
            source__is_active=True,
            target__is_active=True,
            source__linked_disorder__is_active=True,
            target__linked_disorder__is_active=True,
        )
        .values_list(
            "source__linked_disorder_id",
            "source__linked_disorder__slug",
            "target__linked_disorder_id",
            "target__linked_disorder__slug",
        )
        .order_by("source__linked_disorder_id", "target__linked_disorder_id")
    )
    seen = set()
    edges = []
    for source_id, source_slug, target_id, target_slug in rows:
        if not source_id or not target_id or source_id == target_id:
            continue
        pair = tuple(sorted((source_id, target_id)))
        if pair in seen:
            continue
        seen.add(pair)
        edges.append((source_id, source_slug, target_id, target_slug))
    return edges


@api_view(["GET"])
def atlas_overview(request):
    valid_quizzes = public_resources(Quiz).filter(is_active=True).filter(
        Q(disorder__isnull=True) | Q(disorder__is_active=True)
    )
    valid_cases = public_rights(public_available_clinical_cases(), "clinical_case")
    valid_challenges = public_items(DailyChallenge.objects.filter(is_active=True, archived_at__isnull=True)).filter(
        Q(concept__isnull=True) | Q(concept__is_active=True),
        Q(disorder__isnull=True) | Q(disorder__is_active=True),
    )
    categories = list(
        public_resources(Category).filter(is_active=True)
        .annotate(disorder_count=Count("disorders", filter=Q(disorders__is_active=True)))
        .filter(disorder_count__gt=0)
        .order_by("sort_order", "name_en")
    )
    concept_kinds = list(
        public_resources(Concept).filter(is_active=True)
        .values("kind")
        .annotate(count=Count("id"))
        .order_by("-count", "kind")
    )
    concept_domains = list(
        public_resources(Concept).filter(is_active=True)
        .values("domain")
        .annotate(count=Count("id"))
        .order_by("-count", "domain")
    )
    concept_subtypes = list(
        public_resources(Concept).filter(is_active=True)
        .values("subtype")
        .annotate(count=Count("id"))
        .order_by("-count", "subtype")
    )
    symptom_count = (
        public_resources(Symptom).filter(
            Q(disorder_links__disorder__is_active=True) | Q(concept_links__concept__is_active=True)
        )
        .distinct()
        .count()
    )
    therapy_count = public_resources(Therapy).filter(is_active=True, family__is_active=True).count()
    technique_count = public_resources(Technique).filter(is_active=True).count()
    psychologist_count = public_resources(atlas_models.Psychologist).filter(is_active=True).count()
    theory_count = public_resources(atlas_models.Theory).filter(is_active=True).count()
    timeline_event_count = public_resources(atlas_models.TimelineEvent).filter(is_active=True).count()
    dsm_nearby_edges = _linked_dsm_nearby_edges()
    graph_edge_count = (
        public_resources(ConceptRelationship).filter(
            source_concept__is_active=True,
            target_concept__is_active=True,
        ).count()
        + public_resources(DisorderConcept).filter(
            disorder__is_active=True,
            concept__is_active=True,
        ).count()
        + public_resources(DisorderSymptom).filter(disorder__is_active=True).count()
        + ConceptSymptom.objects.filter(concept__is_active=True).count()
        + public_resources(TherapyDisorder).filter(
            is_active=True,
            therapy__is_active=True,
            therapy__family__is_active=True,
            disorder__is_active=True,
        ).count()
        + public_resources(TherapyConcept).filter(
            is_active=True,
            therapy__is_active=True,
            therapy__family__is_active=True,
            concept__is_active=True,
        ).count()
        + public_resources(TherapyTechnique).filter(
            is_active=True,
            therapy__is_active=True,
            therapy__family__is_active=True,
            technique__is_active=True,
        ).count()
        + public_resources(TechniqueConcept).filter(
            is_active=True,
            technique__is_active=True,
            concept__is_active=True,
        ).count()
        + public_resources(atlas_models.PsychologistTheory).filter(
            is_active=True, psychologist__is_active=True, theory__is_active=True,
        ).count()
        + public_resources(atlas_models.PsychologistConcept).filter(
            is_active=True, psychologist__is_active=True, concept__is_active=True,
        ).count()
        + public_resources(atlas_models.PsychologistTherapy).filter(
            is_active=True, psychologist__is_active=True, therapy__is_active=True, therapy__family__is_active=True,
        ).count()
        + public_resources(atlas_models.PsychologistPsychologist).filter(
            is_active=True, psychologist__is_active=True, related_psychologist__is_active=True,
        ).count()
        + public_resources(atlas_models.TheoryConcept).filter(
            is_active=True, theory__is_active=True, concept__is_active=True,
        ).count()
        + public_resources(atlas_models.TheoryTherapy).filter(
            is_active=True, theory__is_active=True, therapy__is_active=True, therapy__family__is_active=True,
        ).count()
        + public_resources(atlas_models.TheoryTechnique).filter(
            is_active=True, theory__is_active=True, technique__is_active=True,
        ).count()
        + public_resources(atlas_models.TheoryTheory).filter(
            is_active=True, theory__is_active=True, related_theory__is_active=True,
        ).count()
        + public_resources(atlas_models.TimelinePsychologist).filter(
            is_active=True, event__is_active=True, psychologist__is_active=True,
        ).count()
        + public_resources(atlas_models.TimelineTheory).filter(
            is_active=True, event__is_active=True, theory__is_active=True,
        ).count()
        + public_resources(atlas_models.TimelineTherapy).filter(
            is_active=True, event__is_active=True, therapy__is_active=True, therapy__family__is_active=True,
        ).count()
        + public_resources(atlas_models.TimelineTechnique).filter(
            is_active=True, event__is_active=True, technique__is_active=True,
        ).count()
        + public_resources(atlas_models.TimelineConcept).filter(
            is_active=True, event__is_active=True, concept__is_active=True,
        ).count()
        + len(dsm_nearby_edges)
    )

    return Response({
        "counts": {
            "categories": len(categories),
            "disorders": public_resources(Disorder).filter(is_active=True).count(),
            "concepts": public_resources(Concept).filter(is_active=True).count(),
            "symptoms": symptom_count,
            "therapies": therapy_count,
            "techniques": technique_count,
            "psychologists": psychologist_count,
            "theories": theory_count,
            "timeline_events": timeline_event_count,
            "flashcards": public_rights(available_flashcards(), "flashcard").count(),
            "daily_challenges": valid_challenges.count(),
            "quizzes": valid_quizzes.count(),
            "clinical_cases": valid_cases.count(),
        },
        "graph": {
            "nodes": (
                public_resources(Disorder).filter(is_active=True).count()
                + public_resources(Concept).filter(is_active=True).count()
                + symptom_count
                + therapy_count
                + technique_count
                + psychologist_count
                + theory_count
                + timeline_event_count
            ),
            "edges": graph_edge_count,
        },
        "categories": [
            {
                "slug": category.slug,
                "name_en": category.name_en,
                "name_fa": category.name_fa,
                "count": category.disorder_count,
            }
            for category in categories
        ],
        "concept_kinds": [
            {
                "kind": row["kind"],
                "label": Concept.Kind(row["kind"]).label,
                "count": row["count"],
            }
            for row in concept_kinds
        ],
        "concept_domains": [
            {
                "domain": row["domain"],
                "label": Concept.Domain(row["domain"]).label,
                "count": row["count"],
            }
            for row in concept_domains
        ],
        "concept_subtypes": [
            {
                "subtype": row["subtype"],
                "label": Concept.Subtype(row["subtype"]).label,
                "count": row["count"],
            }
            for row in concept_subtypes
        ],
    })




@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def review_queue(request):
    try:
        limit = positive_int(request.query_params.get("limit", "20"), field="limit", maximum=50)
    except ValidationError:
        return Response({"detail": "پارامتر limit باید یک عدد صحیح مثبت باشد."}, status=400)
    concept_slug = request.query_params.get("concept", "").strip() or None
    disorder_slug = request.query_params.get("disorder", "").strip() or None
    due_rows, new_cards = get_review_queue(
        request.user,
        limit=limit,
        concept_slug=concept_slug,
        disorder_slug=disorder_slug,
    )
    items = [
        {
            "is_new": False,
            "flashcard": FlashcardSerializer(row.flashcard).data,
            "progress": FlashcardProgressSerializer(row).data,
        }
        for row in due_rows
    ]
    items.extend({
        "is_new": True,
        "flashcard": FlashcardSerializer(card).data,
        "progress": None,
    } for card in new_cards)
    return Response({
        "count": len(items),
        "due_count": len(due_rows),
        "new_count": len(new_cards),
        "items": items,
    })


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def flashcard_review(request, slug):
    payload = _object_payload(request)
    rating = payload.get("rating")
    if not isinstance(rating, str):
        raise ValidationError({"rating": "ارزیابی کارت معتبر نیست."})
    flashcard = get_object_or_404(
        public_items(available_flashcards()).select_related("concept", "disorder"),
        slug=slug,
    )
    try:
        progress = review_flashcard(user=request.user, flashcard=flashcard, rating=rating)
    except ValueError as error:
        if str(error) == "invalid_rating":
            raise ValidationError({"rating": "گزینه ارزیابی باید again، hard، good یا easy باشد."})
        raise ValidationError({"detail": "این فلش‌کارت دیگر برای مرور فعال نیست."})
    return Response(FlashcardProgressSerializer(progress).data)


@api_view(["GET", "POST"])
@permission_classes([permissions.IsAuthenticated])
def concept_bookmarks(request):
    if request.method == "GET":
        rows = ConceptBookmark.objects.filter(user=request.user, concept__is_active=True).select_related("concept").order_by("-created_at")
        return Response(ConceptBookmarkSerializer(rows, many=True).data)
    payload = _object_payload(request)
    slug = payload.get("slug")
    if not isinstance(slug, str) or not slug.strip():
        raise ValidationError({"slug": "slug مفهوم معتبر نیست."})
    concept = get_object_or_404(public_resources(Concept), slug=slug.strip(), is_active=True)
    bookmark, created = ConceptBookmark.objects.get_or_create(user=request.user, concept=concept)
    if created:
        record_activity(request.user, StudyActivity.Kind.BOOKMARK_SAVED, concept=concept)
    return Response(ConceptBookmarkSerializer(bookmark).data, status=201 if created else 200)


@api_view(["DELETE"])
@permission_classes([permissions.IsAuthenticated])
def concept_bookmark_delete(request, slug):
    ConceptBookmark.objects.filter(user=request.user, concept__slug=slug).delete()
    return Response(status=204)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def concept_notes(request):
    rows = ConceptNote.objects.filter(user=request.user, concept__is_active=True).select_related("concept")
    return Response(ConceptNoteSerializer(rows, many=True).data)


@api_view(["GET", "PUT", "DELETE"])
@permission_classes([permissions.IsAuthenticated])
def concept_note_detail(request, slug):
    concept = get_object_or_404(public_resources(Concept), slug=slug, is_active=True)
    note = ConceptNote.objects.filter(user=request.user, concept=concept).first()
    if request.method == "GET":
        if not note:
            return Response({"concept_slug": slug, "body": "", "exists": False})
        data = ConceptNoteSerializer(note).data
        data["exists"] = True
        return Response(data)
    if request.method == "DELETE":
        if note:
            note.delete()
        return Response(status=204)

    payload = _object_payload(request)
    if "body" not in payload or not isinstance(payload["body"], str):
        raise ValidationError({"body": "متن یادداشت باید رشته متنی باشد."})
    body = payload["body"].strip()
    if len(body) > 12000:
        raise ValidationError({"body": "یادداشت بیش از حد طولانی است."})
    if not body:
        if note:
            note.delete()
        return Response({"concept_slug": slug, "body": "", "exists": False})
    note, _ = ConceptNote.objects.update_or_create(
        user=request.user,
        concept=concept,
        defaults={"body": body},
    )
    record_activity(request.user, StudyActivity.Kind.NOTE_SAVED, concept=concept)
    data = ConceptNoteSerializer(note).data
    data["exists"] = True
    return Response(data)


@api_view(["GET", "POST"])
@permission_classes([permissions.AllowAny])
def daily_challenge(request):
    if request.method == "GET":
        attempt = challenge_attempt_for_today(request.user) if request.user.is_authenticated else None
        challenge = attempt.challenge if attempt else today_challenge()
        if not challenge_public_eligible(challenge, allow_archived=bool(attempt)):
            return Response({"detail": "چالش روزانه هنوز آماده نشده است."}, status=404)
        data = DailyChallengeSerializer(challenge).data
        data["date"] = timezone.localdate().isoformat()
        data["attempt"] = None
        if attempt:
            data["attempt"] = {
                "selected_choice_id": attempt.selected_choice_id,
                "correct": attempt.is_correct,
                "explanation": attempt.challenge.explanation,
            }
        return Response(data)

    if not request.user.is_authenticated:
        return Response({"detail": "برای ثبت پاسخ باید وارد حساب شوی."}, status=status.HTTP_401_UNAUTHORIZED)

    existing = challenge_attempt_for_today(request.user)
    if existing:
        if not challenge_public_eligible(existing.challenge, allow_archived=True):
            return Response({"detail": "چالش روزانه در دسترس نیست."}, status=404)
        return Response({
            "detail": "چالش امروز قبلاً پاسخ داده شده است.",
            "correct": existing.is_correct,
            "explanation": existing.challenge.explanation,
        }, status=status.HTTP_409_CONFLICT)

    challenge = today_challenge()
    if not challenge:
        return Response({"detail": "چالش روزانه هنوز آماده نشده است."}, status=404)

    payload = _object_payload(request)
    choice_id = _positive_int(payload.get("choice_id"), field="choice_id")
    choice = get_object_or_404(challenge.choices.filter(is_active=True), id=choice_id)
    try:
        from .cms_policy import policy_lock
        with policy_lock():
            challenge = get_object_or_404(DailyChallenge.objects.select_for_update(), pk=challenge.pk, archived_at__isnull=True, is_active=True)
            if not challenge_public_eligible(challenge):
                return Response({"detail": "چالش روزانه در دسترس نیست."}, status=404)
            choice = get_object_or_404(challenge.choices.filter(is_active=True), pk=choice_id)
            active_choices = list(challenge.choices.filter(is_active=True))
            if sum(1 for row in active_choices if row.is_correct) != 1:
                return Response({"detail": "محتوای چالش ناسازگار است."}, status=409)
            attempt = DailyChallengeAttempt.objects.create(
                user=request.user,
                challenge=challenge,
                activity_date=timezone.localdate(),
                selected_choice=choice,
                is_correct=choice.is_correct,
            )
            record_activity(
                request.user,
                StudyActivity.Kind.DAILY_CHALLENGE,
                concept=challenge.concept,
                disorder=challenge.disorder,
                metadata={"correct": choice.is_correct},
            )
            if challenge.concept_id:
                progress, _ = UserConceptProgress.objects.select_for_update().get_or_create(user=request.user, concept=challenge.concept)
                progress.progress_percent = max(progress.progress_percent, 70 if choice.is_correct else 30)
                progress.last_reviewed_at = timezone.now()
                if progress.progress_percent >= 85:
                    progress.status = UserConceptProgress.Status.COMPLETED
                    progress.completed_at = progress.completed_at or timezone.now()
                progress.save(update_fields=("progress_percent", "last_reviewed_at", "status", "completed_at", "updated_at"))
    except IntegrityError:
        existing = challenge_attempt_for_today(request.user)
        if not existing:
            raise
        return Response({
            "detail": "چالش امروز قبلاً پاسخ داده شده است.",
            "correct": existing.is_correct,
            "explanation": existing.challenge.explanation,
        }, status=status.HTTP_409_CONFLICT)
    return Response({
        "correct": attempt.is_correct,
        "selected_choice_id": choice.id,
        "explanation": challenge.explanation,
    })


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def study_overview(request):
    visible_cards = public_items(available_flashcards())
    visible_card_ids = visible_cards.values_list("id", flat=True)
    due_count = UserFlashcardProgress.objects.filter(
        user=request.user,
        flashcard_id__in=visible_card_ids,
        due_at__lte=timezone.now(),
    ).count()
    unseen_count = visible_cards.exclude(
        id__in=UserFlashcardProgress.objects.filter(user=request.user).values_list("flashcard_id", flat=True)
    ).count()
    reviewed_cards = UserFlashcardProgress.objects.filter(
        user=request.user,
        flashcard_id__in=visible_card_ids,
        last_reviewed_at__isnull=False,
    ).count()
    concept_rows = UserConceptProgress.objects.filter(user=request.user, concept__is_active=True)
    attempt = challenge_attempt_for_today(request.user)
    distortion_attempts = CognitiveDistortionPracticeAttempt.objects.filter(user=request.user)
    distortion_total = distortion_attempts.count()
    distortion_correct = distortion_attempts.filter(is_correct=True).count()
    return Response({
        "streak": current_streak(request.user),
        "heatmap": activity_heatmap(request.user, days=42),
        "recommendations": get_recommendations(request.user),
        "review": {
            "due": due_count,
            "new": unseen_count,
            "reviewed": reviewed_cards,
        },
        "concepts": {
            "studied": concept_rows.count(),
            "mastered": concept_rows.filter(status=UserConceptProgress.Status.COMPLETED).count(),
        },
        "daily_challenge_completed": bool(attempt),
        "distortion_practice": {
            "attempts": distortion_total,
            "correct": distortion_correct,
            "accuracy": round((distortion_correct / distortion_total) * 100) if distortion_total else 0,
        },
    })


from collections import deque
from collections.abc import Mapping

from django.core.cache import cache
from django.db import transaction
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .learning import record_activity
from .models import (
    CognitiveDistortionPracticeAttempt,
    CognitiveDistortionPracticeChoice,
    CognitiveDistortionPracticeItem,
    Concept,
    ConceptRelationship,
    ConceptSymptom,
    Disorder,
    DisorderConcept,
    DisorderSymptom,
    DSMRecord,
    StudyActivity,
    UserConceptProgress,
)
from .serializers import DisorderListSerializer
from .serializers import ConceptCatalogSerializer, ConceptListSerializer
from .validation import positive_int






GRAPH_NODE_TYPES = (
    "concept", "disorder", "symptom", "therapy", "technique",
    "psychologist", "theory", "timeline", "brain_anatomy", "assessment",
)
STRUCTURAL_EDGE_KINDS = {"dsm_nearby", "brain_part_of"}


def _build_atlas_graph():
    concepts = list(public_resources(Concept).filter(is_active=True).order_by("name_en"))
    disorders = list(public_resources(Disorder).filter(is_active=True).select_related("category").order_by("name_en"))
    therapies = list(
        public_resources(Therapy).filter(is_active=True, family__is_active=True)
        .select_related("family")
        .order_by("name_en")
    )
    techniques = list(public_resources(Technique).filter(is_active=True).order_by("name_en"))
    psychologists = list(public_resources(atlas_models.Psychologist).filter(is_active=True).order_by("name_en"))
    theories = list(public_resources(atlas_models.Theory).filter(is_active=True).order_by("name_en"))
    timeline_events = list(
        public_resources(atlas_models.TimelineEvent).filter(is_active=True)
        .order_by("year_start", "exact_date", "title_en", "id")
    )
    concept_ids = {concept.id for concept in concepts}
    disorder_ids = {disorder.id for disorder in disorders}
    therapy_ids = {therapy.id for therapy in therapies}
    technique_ids = {technique.id for technique in techniques}
    psychologist_ids = {psychologist.id for psychologist in psychologists}
    theory_ids = {theory.id for theory in theories}
    timeline_event_ids = {event.id for event in timeline_events}
    disorder_id_by_slug = {disorder.slug: disorder.id for disorder in disorders}

    nodes = [
        {
            "id": f"concept:{concept.slug}",
            "type": "concept",
            "slug": concept.slug,
            "label": concept.name_fa or concept.name_en,
            "name_en": concept.name_en,
            "name_fa": concept.name_fa,
            "kind": concept.kind,
            "group": concept.get_kind_display(),
            "domain": concept.domain,
            "domain_label": concept.get_domain_display(),
            "subtype": concept.subtype,
            "summary": public_summary(concept, concept.simple_definition),
            "href": f"/concepts/{concept.slug}",
        }
        for concept in concepts
    ]
    edges = []

    def edge_sources(link):
        return [
            {
                "id": source_link.source.id,
                "title": source_link.source.title,
                "organization": source_link.source.organization,
                "citation": source_link.source.citation,
                "url": source_link.source.url,
                "publication_year": source_link.source.publication_year,
                "source_type": source_link.source.source_type,
                "verification_status": source_link.source.verification_status,
                "doi": source_link.source.doi,
                "pmid": source_link.source.pmid,
            }
            for source_link in link.source_links.all() if public_visible(source_link) and public_visible(source_link.source)
        ]

    def scientific_edge(source, target, kind, link):
        return {
            "source": source,
            "target": target,
            "kind": kind,
            "explanation": public_summary(link, link.explanation_en, link.explanation_fa),
            "review_status": link.review_status,
            "sources": edge_sources(link),
        }

    for relation in (
        public_resources(ConceptRelationship).filter(
            source_concept_id__in=concept_ids,
            target_concept_id__in=concept_ids,
        )
        .select_related("source_concept", "target_concept")
        .order_by("id")
    ):
        edges.append({
            "source": f"concept:{relation.source_concept.slug}",
            "target": f"concept:{relation.target_concept.slug}",
            "kind": relation.relationship_type,
            "explanation": public_summary(relation, relation.explanation),
        })

    for link in (
        public_resources(DisorderConcept).filter(concept_id__in=concept_ids, disorder_id__in=disorder_ids)
        .select_related("concept", "disorder")
        .order_by("disorder_id", "sort_order", "id")
    ):
        edges.append({
            "source": f"disorder:{link.disorder.slug}",
            "target": f"concept:{link.concept.slug}",
            "kind": link.role,
            "explanation": public_summary(link, link.explanation),
        })

    symptom_by_id = {}
    for link in (
        public_resources(ConceptSymptom).filter(concept_id__in=concept_ids, symptom__in=public_resources(Symptom))
        .select_related("concept", "symptom")
        .order_by("concept_id", "sort_order", "id")
    ):
        symptom_by_id[link.symptom_id] = link.symptom
        edges.append({
            "source": f"concept:{link.concept.slug}",
            "target": f"symptom:{link.symptom.slug}",
            "kind": f"concept_symptom_{link.relationship_type}",
            "explanation": public_summary(link, link.explanation),
        })

    for link in (
        public_resources(DisorderSymptom).filter(disorder_id__in=disorder_ids, symptom__in=public_resources(Symptom))
        .select_related("disorder", "symptom")
        .order_by("disorder_id", "sort_order", "id")
    ):
        symptom_by_id[link.symptom_id] = link.symptom
        edges.append({
            "source": f"disorder:{link.disorder.slug}",
            "target": f"symptom:{link.symptom.slug}",
            "kind": f"symptom_{link.prominence}",
            "explanation": public_summary(link, link.note),
        })

    for link in (
        public_resources(TherapyDisorder).filter(
            is_active=True,
            therapy_id__in=therapy_ids,
            disorder_id__in=disorder_ids,
        )
        .select_related("therapy", "disorder")
        .prefetch_related(Prefetch("source_links", queryset=TherapyDisorderSource.objects.select_related("source")))
        .order_by("therapy_id", "sort_order", "id")
    ):
        edges.append({
            "source": f"therapy:{link.therapy.slug}",
            "target": f"disorder:{link.disorder.slug}",
            "kind": f"therapy_disorder_{link.clinical_role}",
            "explanation": public_summary(link, link.explanation or link.evidence_note),
            "sources": edge_sources(link),
        })

    for link in (
        public_resources(TherapyConcept).filter(
            is_active=True,
            therapy_id__in=therapy_ids,
            concept_id__in=concept_ids,
        )
        .select_related("therapy", "concept")
        .prefetch_related(Prefetch("source_links", queryset=TherapyConceptSource.objects.select_related("source")))
        .order_by("therapy_id", "sort_order", "id")
    ):
        edges.append({
            "source": f"therapy:{link.therapy.slug}",
            "target": f"concept:{link.concept.slug}",
            "kind": f"therapy_concept_{link.relationship_type}",
            "explanation": public_summary(link, link.explanation),
            "sources": edge_sources(link),
        })

    for link in (
        public_resources(TherapyTechnique).filter(
            is_active=True,
            therapy_id__in=therapy_ids,
            technique_id__in=technique_ids,
        )
        .select_related("therapy", "technique")
        .prefetch_related(Prefetch("source_links", queryset=TherapyTechniqueSource.objects.select_related("source")))
        .order_by("therapy_id", "sort_order", "id")
    ):
        edges.append({
            "source": f"therapy:{link.therapy.slug}",
            "target": f"technique:{link.technique.slug}",
            "kind": f"therapy_technique_{link.role}",
            "explanation": public_summary(link, link.explanation),
            "sources": edge_sources(link),
        })

    for link in (
        public_resources(TechniqueConcept).filter(
            is_active=True,
            technique_id__in=technique_ids,
            concept_id__in=concept_ids,
        )
        .select_related("technique", "concept")
        .prefetch_related(Prefetch("source_links", queryset=TechniqueConceptSource.objects.select_related("source")))
        .order_by("technique_id", "sort_order", "id")
    ):
        edges.append({
            "source": f"technique:{link.technique.slug}",
            "target": f"concept:{link.concept.slug}",
            "kind": f"technique_concept_{link.relationship_type}",
            "explanation": public_summary(link, link.explanation),
            "sources": edge_sources(link),
        })

    for link in (
        public_resources(atlas_models.PsychologistTheory).filter(
            is_active=True,
            psychologist_id__in=psychologist_ids,
            theory_id__in=theory_ids,
        )
        .select_related("psychologist", "theory")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.PsychologistTheorySource.objects.select_related("source"),
        ))
        .order_by("psychologist_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"psychologist:{link.psychologist.slug}",
            f"theory:{link.theory.slug}",
            f"psychologist_theory_{link.relationship_type}",
            link,
        ))

    for link in (
        public_resources(atlas_models.PsychologistConcept).filter(
            is_active=True,
            psychologist_id__in=psychologist_ids,
            concept_id__in=concept_ids,
        )
        .select_related("psychologist", "concept")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.PsychologistConceptSource.objects.select_related("source"),
        ))
        .order_by("psychologist_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"psychologist:{link.psychologist.slug}",
            f"concept:{link.concept.slug}",
            f"psychologist_concept_{link.relationship_type}",
            link,
        ))

    for link in (
        public_resources(atlas_models.PsychologistTherapy).filter(
            is_active=True,
            psychologist_id__in=psychologist_ids,
            therapy_id__in=therapy_ids,
            therapy__family__is_active=True,
        )
        .select_related("psychologist", "therapy")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.PsychologistTherapySource.objects.select_related("source"),
        ))
        .order_by("psychologist_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"psychologist:{link.psychologist.slug}",
            f"therapy:{link.therapy.slug}",
            f"psychologist_therapy_{link.relationship_type}",
            link,
        ))

    for link in (
        public_resources(atlas_models.PsychologistPsychologist).filter(
            is_active=True,
            psychologist_id__in=psychologist_ids,
            related_psychologist_id__in=psychologist_ids,
        )
        .select_related("psychologist", "related_psychologist")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.PsychologistPsychologistSource.objects.select_related("source"),
        ))
        .order_by("psychologist_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"psychologist:{link.psychologist.slug}",
            f"psychologist:{link.related_psychologist.slug}",
            f"psychologist_psychologist_{link.relationship_type}",
            link,
        ))

    for link in (
        public_resources(atlas_models.TheoryConcept).filter(
            is_active=True,
            theory_id__in=theory_ids,
            concept_id__in=concept_ids,
        )
        .select_related("theory", "concept")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.TheoryConceptSource.objects.select_related("source"),
        ))
        .order_by("theory_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"theory:{link.theory.slug}",
            f"concept:{link.concept.slug}",
            f"theory_concept_{link.relationship_type}",
            link,
        ))

    for link in (
        public_resources(atlas_models.TheoryTherapy).filter(
            is_active=True,
            theory_id__in=theory_ids,
            therapy_id__in=therapy_ids,
            therapy__family__is_active=True,
        )
        .select_related("theory", "therapy")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.TheoryTherapySource.objects.select_related("source"),
        ))
        .order_by("theory_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"theory:{link.theory.slug}",
            f"therapy:{link.therapy.slug}",
            f"theory_therapy_{link.relationship_type}",
            link,
        ))

    for link in (
        public_resources(atlas_models.TheoryTechnique).filter(
            is_active=True,
            theory_id__in=theory_ids,
            technique_id__in=technique_ids,
        )
        .select_related("theory", "technique")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.TheoryTechniqueSource.objects.select_related("source"),
        ))
        .order_by("theory_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"theory:{link.theory.slug}",
            f"technique:{link.technique.slug}",
            f"theory_technique_{link.relationship_type}",
            link,
        ))

    for link in (
        public_resources(atlas_models.TheoryTheory).filter(
            is_active=True,
            theory_id__in=theory_ids,
            related_theory_id__in=theory_ids,
        )
        .select_related("theory", "related_theory")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.TheoryTheorySource.objects.select_related("source"),
        ))
        .order_by("theory_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"theory:{link.theory.slug}",
            f"theory:{link.related_theory.slug}",
            f"theory_theory_{link.relationship_type}",
            link,
        ))

    for link in (
        public_resources(atlas_models.TimelinePsychologist).filter(
            is_active=True,
            event_id__in=timeline_event_ids,
            psychologist_id__in=psychologist_ids,
        )
        .select_related("event", "psychologist")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.TimelinePsychologistSource.objects.select_related("source"),
        ))
        .order_by("event_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"timeline:{link.event.slug}",
            f"psychologist:{link.psychologist.slug}",
            f"timeline_psychologist_{link.role}",
            link,
        ))

    for link in (
        public_resources(atlas_models.TimelineTheory).filter(
            is_active=True,
            event_id__in=timeline_event_ids,
            theory_id__in=theory_ids,
        )
        .select_related("event", "theory")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.TimelineTheorySource.objects.select_related("source"),
        ))
        .order_by("event_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"timeline:{link.event.slug}",
            f"theory:{link.theory.slug}",
            f"timeline_theory_{link.role}",
            link,
        ))

    for link in (
        public_resources(atlas_models.TimelineTherapy).filter(
            is_active=True,
            event_id__in=timeline_event_ids,
            therapy_id__in=therapy_ids,
            therapy__family__is_active=True,
        )
        .select_related("event", "therapy")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.TimelineTherapySource.objects.select_related("source"),
        ))
        .order_by("event_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"timeline:{link.event.slug}",
            f"therapy:{link.therapy.slug}",
            f"timeline_therapy_{link.role}",
            link,
        ))

    for link in (
        public_resources(atlas_models.TimelineTechnique).filter(
            is_active=True,
            event_id__in=timeline_event_ids,
            technique_id__in=technique_ids,
        )
        .select_related("event", "technique")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.TimelineTechniqueSource.objects.select_related("source"),
        ))
        .order_by("event_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"timeline:{link.event.slug}",
            f"technique:{link.technique.slug}",
            f"timeline_technique_{link.role}",
            link,
        ))

    for link in (
        public_resources(atlas_models.TimelineConcept).filter(
            is_active=True,
            event_id__in=timeline_event_ids,
            concept_id__in=concept_ids,
        )
        .select_related("event", "concept")
        .prefetch_related(Prefetch(
            "source_links",
            queryset=atlas_models.TimelineConceptSource.objects.select_related("source"),
        ))
        .order_by("event_id", "sort_order", "id")
    ):
        edges.append(scientific_edge(
            f"timeline:{link.event.slug}",
            f"concept:{link.concept.slug}",
            f"timeline_concept_{link.role}",
            link,
        ))

    for source_id, source_slug, target_id, target_slug in _linked_dsm_nearby_edges():
        if source_id not in disorder_ids or target_id not in disorder_ids:
            continue
        edges.append({
            "source": f"disorder:{source_slug}",
            "target": f"disorder:{target_slug}",
            "kind": "dsm_nearby",
            "explanation": "در DSM MASTER به‌عنوان عنوان نزدیک یا ارجاع مرتبط ثبت شده است.",
        })

    nodes.extend({
        "id": f"disorder:{disorder.slug}",
        "type": "disorder",
        "slug": disorder.slug,
        "label": disorder.name_fa or disorder.name_en,
        "name_en": disorder.name_en,
        "name_fa": disorder.name_fa,
        "kind": disorder.category.slug if public_visible(disorder.category) else "",
        "group": (disorder.category.name_fa or disorder.category.name_en) if public_visible(disorder.category) else "",
        "category": disorder.category.slug if public_visible(disorder.category) else "",
        "summary": public_summary(disorder, disorder.short_description),
        "href": f"/disorders/{disorder.slug}",
    } for disorder in disorders)

    nodes.extend({
        "id": f"therapy:{therapy.slug}",
        "type": "therapy",
        "slug": therapy.slug,
        "label": therapy.name_fa or therapy.name_en,
        "name_en": therapy.name_en,
        "name_fa": therapy.name_fa,
        "kind": therapy.family.slug,
        "group": therapy.family.name_fa or therapy.family.name_en,
        "family": therapy.family.slug,
        "review_status": therapy.review_status,
        "summary": public_summary(therapy, therapy.summary),
        "href": f"/therapies/{therapy.slug}",
    } for therapy in therapies)

    nodes.extend({
        "id": f"technique:{technique.slug}",
        "type": "technique",
        "slug": technique.slug,
        "label": technique.name_fa or technique.name_en,
        "name_en": technique.name_en,
        "name_fa": technique.name_fa,
        "kind": "technique",
        "group": "تکنیک درمانی",
        "review_status": technique.review_status,
        "summary": public_summary(technique, technique.summary),
        "href": f"/techniques/{technique.slug}",
    } for technique in techniques)

    nodes.extend({
        "id": f"psychologist:{psychologist.slug}",
        "type": "psychologist",
        "slug": psychologist.slug,
        "label": psychologist.name_fa or psychologist.name_en,
        "name_en": psychologist.name_en,
        "name_fa": psychologist.name_fa,
        "kind": "psychologist",
        "group": psychologist.role_fa or psychologist.role_en or "روان‌شناس",
        "review_status": psychologist.review_status,
        "summary": public_summary(psychologist, psychologist.summary_en, psychologist.summary_fa),
        "role": psychologist.role_fa or psychologist.role_en,
        "nationality": psychologist.nationality_fa or psychologist.nationality_en,
        "birth_year": psychologist.birth_year,
        "death_year": psychologist.death_year,
        "href": f"/psychologists/{psychologist.slug}",
    } for psychologist in psychologists)

    nodes.extend({
        "id": f"theory:{theory.slug}",
        "type": "theory",
        "slug": theory.slug,
        "label": theory.name_fa or theory.name_en,
        "name_en": theory.name_en,
        "name_fa": theory.name_fa,
        "kind": theory.domain or "theory",
        "group": theory.domain or "نظریه",
        "domain": theory.domain,
        "review_status": theory.review_status,
        "summary": public_summary(theory, theory.summary_en or theory.core_proposition_en, theory.summary_fa or theory.core_proposition_fa),
        "period_text": theory.period_text,
        "modern_status": theory.modern_status,
        "href": f"/theories/{theory.slug}",
    } for theory in theories)

    nodes.extend({
        "id": f"timeline:{event.slug}",
        "type": "timeline",
        "slug": event.slug,
        "label": event.title_fa or event.title_en,
        "name_en": event.title_en,
        "name_fa": event.title_fa,
        "kind": event.event_type,
        "group": event.category or event.get_event_type_display(),
        "category": event.category,
        "review_status": event.review_status,
        "summary": public_summary(event, event.description_en or event.historical_importance_en, event.description_fa or event.historical_importance_fa),
        "event_type": event.event_type,
        "date_precision": event.date_precision,
        "date_text": event.date_text,
        "year_start": event.year_start,
        "year_end": event.year_end,
        "exact_date": event.exact_date.isoformat() if event.exact_date else None,
        "href": f"/timeline/{event.slug}",
    } for event in timeline_events)

    dsm_by_disorder = {
        row.linked_disorder_id: row
        for row in public_resources(DSMRecord).filter(
            corpus__is_active=True,
            is_active=True,
            linked_disorder_id__in=disorder_ids,
        ).order_by("sort_index")
    }
    for node in nodes:
        if node["type"] != "disorder":
            continue
        dsm_record = dsm_by_disorder.get(disorder_id_by_slug.get(node["slug"]))
        if dsm_record:
            node["dsm_master_id"] = dsm_record.master_id
            node["dsm_chapter_number"] = dsm_record.chapter_number
            node["dsm_chapter_name_fa"] = dsm_record.chapter_name_fa

    nodes.extend({
        "id": f"symptom:{symptom.slug}",
        "type": "symptom",
        "slug": symptom.slug,
        "label": symptom.name_fa or symptom.name_en,
        "name_en": symptom.name_en,
        "name_fa": symptom.name_fa,
        "kind": symptom.domain,
        "group": symptom.get_domain_display(),
        "summary": public_summary(symptom, symptom.description),
        "href": f"/search?q={symptom.slug}",
    } for symptom in sorted(symptom_by_id.values(), key=lambda row: row.name_en))

    anatomy = list(public_anatomy().order_by("name_en", "id").prefetch_related(Prefetch(
        "aliases", queryset=valid_aliases().order_by("language", "text", "pk")[:NESTED_LIMIT + 1],
        to_attr="public_aliases",
    )))
    for entity in anatomy:
        nodes.append({
            "id": f"brain_anatomy:{entity.slug}", "type": "brain_anatomy", "slug": entity.slug,
            "label": entity.name_fa or entity.name_en, "name_en": entity.name_en, "name_fa": entity.name_fa,
            "kind": entity.kind, "group": entity.get_kind_display(), "laterality": entity.laterality,
            "domain": "brain_anatomy", "summary": public_summary(entity, entity.description_en, entity.description_fa),
            "review_status": entity.review_status, "href": f"/brain/{entity.slug}",
            "aliases": [alias.text for alias in entity.public_aliases[:NESTED_LIMIT]],
            "aliases_truncated": len(entity.public_aliases) > NESTED_LIMIT,
        })
    anatomy_ids = {entity.pk for entity in anatomy}
    # Public source metadata/rights predicates include expensive regex and
    # lifecycle guards. Materialize only the sources relevant to displayed
    # anatomy before the per-link EXISTS query: PostgreSQL otherwise expands
    # the correlated public_sources() predicate for every hierarchy row and
    # can exceed the CI statement timeout on a freshly published corpus.
    link_source_ids = public_resources(atlas_models.BrainHierarchyLinkSource).filter(
        relationship__child_id__in=anatomy_ids,
        relationship__parent_id__in=anatomy_ids,
        relationship__is_active=True,
        relationship__review_status="reviewed",
        relationship__source_version__regex=NONBLANK_PATTERN,
        note__regex=NONBLANK_PATTERN,
    ).order_by().values("source_id")
    permitted_source_ids = list(
        public_sources().filter(pk__in=link_source_ids).values_list("pk", flat=True)
    )
    hierarchy_sources = public_resources(atlas_models.BrainHierarchyLinkSource).filter(
        source_id__in=permitted_source_ids, note__regex=NONBLANK_PATTERN,
    ).select_related("source").order_by("source_id", "pk")
    for link in public_resources(atlas_models.BrainHierarchyLink).filter(
        is_active=True, review_status="reviewed", child_id__in=anatomy_ids, parent_id__in=anatomy_ids,
        source_version__regex=NONBLANK_PATTERN,
    ).filter(Exists(hierarchy_sources.filter(relationship_id=OuterRef("pk")))).select_related(
        "child", "parent",
    ).order_by("child_id", "parent_id", "pk").prefetch_related(
        Prefetch("source_links", queryset=hierarchy_sources[:NESTED_LIMIT + 1], to_attr="public_sources"),
    ):
        edges.append({
            "source": f"brain_anatomy:{link.child.slug}", "target": f"brain_anatomy:{link.parent.slug}",
            "kind": "brain_part_of", "predicate": "part_of", "structural": True,
            "direction": "child_to_parent", "review_status": link.review_status,
            "source_version": link.source_version, "explanation": public_summary(link, link.explanation_en, link.explanation_fa),
            "sources": [{**ScientificSourceSerializer(row.source).data, "note": public_summary(row, row.note)}
                        for row in link.public_sources[:NESTED_LIMIT]],
            "sources_truncated": len(link.public_sources) > NESTED_LIMIT,
        })
    assessment_sets = public_sets()
    instruments = assessment_sets["instruments"].order_by("name_en", "id").prefetch_related(Prefetch(
        "aliases", queryset=assessment_sets["aliases"]
        .order_by("language", "text", "pk")[:NESTED_LIMIT + 1], to_attr="public_aliases",
    ))
    for instrument in instruments:
        nodes.append({
            "id": "assessment:" + instrument.slug, "type": "assessment", "slug": instrument.slug,
            "label": instrument.name_fa or instrument.name_en,
            "name_en": instrument.name_en, "name_fa": instrument.name_fa,
            "kind": "instrument", "group": "Assessment", "domain": "assessment",
            "summary": public_summary(instrument, instrument.description), "review_status": instrument.review_status,
            "href": "/assessments/" + instrument.slug,
            "aliases": [alias.text for alias in instrument.public_aliases[:NESTED_LIMIT]],
            "aliases_truncated": len(instrument.public_aliases) > NESTED_LIMIT,
        })

    node_ids = {node["id"] for node in nodes}
    edges = [edge for edge in edges if edge["source"] in node_ids and edge["target"] in node_ids]
    degree = {node["id"]: 0 for node in nodes}
    edge_kinds = {}
    for edge in edges:
        degree[edge["source"]] = degree.get(edge["source"], 0) + 1
        degree[edge["target"]] = degree.get(edge["target"], 0) + 1
        edge_kinds[edge["kind"]] = edge_kinds.get(edge["kind"], 0) + 1
    for node in nodes:
        node["degree"] = degree.get(node["id"], 0)

    return nodes, edges, edge_kinds


def invalidate_atlas_graph_cache():
    from .signals import invalidate_graph_caches
    invalidate_graph_caches()


def _get_atlas_graph():
    # Never share uncommitted data, including rolled-back curator previews.
    today = timezone.localdate()
    payload = None
    if not connection.in_atomic_block:
        revision = graph_generation(connection.alias)
        cached = cache.get("atlas_graph")
        if revision is not None and isinstance(cached, dict) and cached.get("revision") == revision and cached.get("date") == today and public_cache_safe():
            payload = cached["payload"]
    if payload is None:
        payload = _build_atlas_graph()
        if not connection.in_atomic_block and revision is not None and graph_generation(connection.alias) == revision:
            # Tagging also covers invalidation between the revision check and set.
            cache.set("atlas_graph", {"revision": revision, "date": today, "payload": payload}, timeout=300)
    nodes, edges, edge_kinds = payload
    return [dict(node) for node in nodes], [dict(edge) for edge in edges], dict(edge_kinds)


def _filter_graph(nodes, edges, request):
    node_type = request.query_params.get("node_type", "").strip()
    domain = request.query_params.get("domain", "").strip()
    kind = request.query_params.get("kind", "").strip()
    subtype = request.query_params.get("subtype", "").strip()
    category = request.query_params.get("category", "").strip()
    family = request.query_params.get("family", "").strip()
    theory_domain = request.query_params.get("theory_domain", "").strip()
    timeline_category = request.query_params.get("timeline_category", "").strip()
    event_type = request.query_params.get("event_type", "").strip()
    review_status = request.query_params.get("review_status", "").strip()
    relation = request.query_params.get("relation", "").strip()
    raw_degree = request.query_params.get("min_degree", "").strip()

    valid_node_types = {"all", *GRAPH_NODE_TYPES}
    if node_type and node_type not in valid_node_types:
        raise ValidationError({"node_type": "نوع گره معتبر نیست."})
    if review_status and review_status not in atlas_models.ScientificReviewStatus.values:
        raise ValidationError({"review_status": "وضعیت بازبینی معتبر نیست."})
    if event_type and event_type not in atlas_models.TimelineEvent.EventType.values:
        raise ValidationError({"event_type": "نوع رویداد معتبر نیست."})

    min_degree = 0
    if raw_degree:
        if not raw_degree.isascii() or not raw_degree.isdigit() or len(raw_degree) > 4:
            raise ValidationError({"min_degree": "min_degree باید عدد صحیح نامنفی باشد."})
        min_degree = min(1000, int(raw_degree))

    filtered = []
    for node in nodes:
        if node_type and node_type != "all" and node["type"] != node_type:
            continue
        if domain and (node["type"] not in {"concept", "brain_anatomy", "assessment"} or node.get("domain") != domain):
            continue
        if kind and (node["type"] not in {"concept", "brain_anatomy", "assessment"} or node.get("kind") != kind):
            continue
        if subtype and (node["type"] != "concept" or node.get("subtype") != subtype):
            continue
        if category and (node["type"] != "disorder" or node.get("category") != category):
            continue
        if family and (node["type"] != "therapy" or node.get("family") != family):
            continue
        if theory_domain and (node["type"] != "theory" or node.get("domain") != theory_domain):
            continue
        if timeline_category and (node["type"] != "timeline" or node.get("category") != timeline_category):
            continue
        if event_type and (node["type"] != "timeline" or node.get("event_type") != event_type):
            continue
        if review_status and node.get("review_status") != review_status:
            continue
        filtered.append(node)

    ids = {node["id"] for node in filtered}
    filtered_edges = [
        edge for edge in edges
        if edge["source"] in ids and edge["target"] in ids and (not relation or edge["kind"] == relation)
    ]

    if relation:
        ids = {edge["source"] for edge in filtered_edges} | {edge["target"] for edge in filtered_edges}

    if min_degree:
        active_ids = set(ids)
        while active_ids:
            degree = {node_id: 0 for node_id in active_ids}
            for edge in filtered_edges:
                if edge["source"] in active_ids and edge["target"] in active_ids:
                    degree[edge["source"]] += 1
                    degree[edge["target"]] += 1
            remove = {node_id for node_id, value in degree.items() if value < min_degree}
            if not remove:
                break
            active_ids.difference_update(remove)
        ids = active_ids

    filtered = [node for node in filtered if node["id"] in ids]
    filtered_edges = [edge for edge in filtered_edges if edge["source"] in ids and edge["target"] in ids]
    degree = {node_id: 0 for node_id in ids}
    for edge in filtered_edges:
        degree[edge["source"]] += 1
        degree[edge["target"]] += 1
    for node in filtered:
        node["filtered_degree"] = degree.get(node["id"], 0)

    return filtered, filtered_edges


@api_view(["GET"])
def concept_map(request):
    nodes, edges, all_edge_kinds = _get_atlas_graph()
    filtered_nodes, filtered_edges = _filter_graph(nodes, edges, request)
    node_types = {kind: sum(node["type"] == kind for node in filtered_nodes) for kind in GRAPH_NODE_TYPES}
    edge_kinds = {}
    for edge in filtered_edges:
        edge_kinds[edge["kind"]] = edge_kinds.get(edge["kind"], 0) + 1
    return Response({
        "meta": {
            "node_count": len(filtered_nodes),
            "edge_count": len(filtered_edges),
            "node_types": node_types,
            "edge_kinds": edge_kinds,
            "available_edge_kinds": all_edge_kinds,
        },
        "nodes": filtered_nodes,
        "edges": filtered_edges,
    })


@api_view(["GET"])
def concept_neighborhood(request, slug):
    concept = get_object_or_404(public_resources(Concept), slug=slug, is_active=True)
    raw_depth = request.query_params.get("depth", "1").strip()
    if raw_depth not in {"1", "2"}:
        raise ValidationError({"depth": "عمق همسایگی باید ۱ یا ۲ باشد."})
    depth = int(raw_depth)
    relation = request.query_params.get("relation", "").strip()
    node_type = request.query_params.get("node_type", "").strip()
    if node_type and node_type not in {"all", *GRAPH_NODE_TYPES}:
        raise ValidationError({"node_type": "نوع گره معتبر نیست."})

    nodes, edges, all_edge_kinds = _get_atlas_graph()
    if relation and relation not in all_edge_kinds:
        raise ValidationError({"relation": "نوع رابطه معتبر نیست."})

    start = f"concept:{concept.slug}"
    node_by_id = {node["id"]: node for node in nodes}
    allowed_ids = set(node_by_id)
    if node_type and node_type != "all":
        allowed_ids = {start} | {
            node_id for node_id, node in node_by_id.items()
            if node["type"] == node_type
        }

    eligible_edges = [
        edge for edge in edges
        if edge["source"] in allowed_ids
        and edge["target"] in allowed_ids
        and (not relation or edge["kind"] == relation)
    ]
    adjacency = {}
    for edge in eligible_edges:
        adjacency.setdefault(edge["source"], []).append(edge["target"])
        adjacency.setdefault(edge["target"], []).append(edge["source"])

    distance = {start: 0}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        if distance[current] >= depth:
            continue
        for neighbor in adjacency.get(current, []):
            if neighbor in distance:
                continue
            distance[neighbor] = distance[current] + 1
            queue.append(neighbor)

    selected_ids = set(distance)
    selected_nodes = [dict(node_by_id[node_id]) for node_id in selected_ids]
    selected_edges = [
        edge for edge in eligible_edges
        if edge["source"] in selected_ids and edge["target"] in selected_ids
    ]
    for node in selected_nodes:
        node["distance"] = distance[node["id"]]
    selected_nodes.sort(key=lambda node: (node["distance"], node["label"]))

    return Response({
        "center": start,
        "depth": depth,
        "nodes": selected_nodes,
        "edges": selected_edges,
    })


@api_view(["GET"])
def graph_path(request):
    source_id = request.query_params.get("from", "").strip()
    target_id = request.query_params.get("to", "").strip()
    if not source_id or not target_id:
        raise ValidationError({"detail": "پارامترهای from و to الزامی هستند."})
    if source_id == target_id:
        raise ValidationError({"detail": "گره شروع و پایان باید متفاوت باشند."})

    nodes, edges, all_edge_kinds = _get_atlas_graph()
    node_by_id = {node["id"]: node for node in nodes}
    if source_id not in node_by_id or target_id not in node_by_id:
        return Response({"detail": "یکی از گره‌های مسیر وجود ندارد."}, status=404)

    relation = request.query_params.get("relation", "").strip()
    if relation and relation not in all_edge_kinds:
        raise ValidationError({"relation": "نوع رابطه معتبر نیست."})
    include_structural = request.query_params.get("include_structural", "0").strip() in {"1", "true", "yes"}

    adjacency = {}
    for index, edge in enumerate(edges):
        if relation and edge["kind"] != relation:
            continue
        if not relation and not include_structural and edge["kind"] in STRUCTURAL_EDGE_KINDS:
            continue
        adjacency.setdefault(edge["source"], []).append((edge["target"], index, "forward"))
        adjacency.setdefault(edge["target"], []).append((edge["source"], index, "reverse"))

    parent = {source_id: None}
    parent_edge = {}
    queue = deque([source_id])
    while queue and target_id not in parent:
        current = queue.popleft()
        for neighbor, edge_index, traversal_direction in adjacency.get(current, []):
            if neighbor in parent:
                continue
            parent[neighbor] = current
            parent_edge[neighbor] = (edge_index, traversal_direction)
            queue.append(neighbor)

    if target_id not in parent:
        return Response({
            "from": source_id,
            "to": target_id,
            "found": False,
            "hops": None,
            "nodes": [],
            "edges": [],
        })

    path_ids = []
    cursor = target_id
    while cursor is not None:
        path_ids.append(cursor)
        cursor = parent[cursor]
    path_ids.reverse()

    path_edges = []
    for index, node_id in enumerate(path_ids[1:], start=1):
        edge_index, traversal_direction = parent_edge[node_id]
        edge = dict(edges[edge_index])
        edge["traversal_direction"] = traversal_direction
        edge["traversed_from"] = path_ids[index - 1]
        edge["traversed_to"] = node_id
        path_edges.append(edge)

    return Response({
        "from": source_id,
        "to": target_id,
        "found": True,
        "hops": len(path_edges),
        "structural_edges_included": include_structural or relation in STRUCTURAL_EDGE_KINDS,
        "nodes": [node_by_id[node_id] for node_id in path_ids],
        "edges": path_edges,
    })


def _practice_choice_queryset():
    return (CognitiveDistortionPracticeChoice.objects.filter(
        is_active=True, concept__is_active=True,
        concept__subtype=Concept.Subtype.COGNITIVE_DISTORTION,
        concept__in=public_resources(Concept),
    ).select_related("concept").order_by("sort_order", "id"))


def _practice_item_queryset(*, difficulty=""):
    qs = (
        CognitiveDistortionPracticeItem.objects.filter(
            archived_at__isnull=True, is_active=True,
            target_concept__is_active=True,
            target_concept__subtype=Concept.Subtype.COGNITIVE_DISTORTION,
            target_concept__in=public_resources(Concept),
        )
        .select_related("target_concept")
        .prefetch_related(Prefetch(
            "choices",
            queryset=_practice_choice_queryset(),
            to_attr="active_choices",
        ))
        .order_by("sort_order", "id")
    )
    if difficulty:
        qs = qs.filter(difficulty=difficulty)
    return public_items(qs)


def _practice_item_is_valid(item):
    choices = list(item.active_choices)
    correct = [choice for choice in choices if choice.is_correct]
    return len(choices) >= 2 and len(correct) == 1 and correct[0].concept_id == item.target_concept_id


@api_view(["GET"])
def cognitive_distortions_overview(request):
    distortions = (
        public_resources(Concept).filter(is_active=True, subtype=Concept.Subtype.COGNITIVE_DISTORTION)
        .prefetch_related(
            "aliases",
            "disorder_links__disorder",
            "flashcards",
            "outgoing_concept_relationships__target_concept",
            "incoming_concept_relationships__source_concept",
        )
        .order_by("name_en")
    )
    practice_count = sum(1 for item in _practice_item_queryset() if _practice_item_is_valid(item))
    return Response({
        "count": distortions.count(),
        "practice_count": practice_count,
        "items": ConceptCatalogSerializer(distortions, many=True).data,
    })


@api_view(["GET"])
def distortion_practice_queue(request):
    limit = positive_int(request.query_params.get("limit", "12"), field="limit", maximum=20)
    difficulty = request.query_params.get("difficulty", "").strip()
    valid_difficulties = {choice for choice, _label in CognitiveDistortionPracticeItem.Difficulty.choices}
    if difficulty and difficulty not in valid_difficulties:
        raise ValidationError({"difficulty": "سطح دشواری معتبر نیست."})

    items = []
    for item in _practice_item_queryset(difficulty=difficulty):
        if not _practice_item_is_valid(item):
            continue
        choices = list(item.active_choices)
        items.append({
            "slug": item.slug,
            "prompt": item.prompt,
            "difficulty": item.difficulty,
            "choices": [
                {
                    "id": choice.id,
                    "text": choice.text,
                    "concept": {
                        "slug": choice.concept.slug,
                        "name_en": choice.concept.name_en,
                        "name_fa": choice.concept.name_fa,
                    },
                }
                for choice in choices
            ],
        })
        if len(items) >= limit:
            break
    return Response({"count": len(items), "items": items})


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def distortion_practice_submit(request, slug):
    payload = _object_payload(request)
    choice_id = _positive_int(payload.get("choice_id"), field="choice_id")
    try:
        item = next(item for item in _practice_item_queryset() if item.slug == slug)
    except StopIteration:
        return Response({"detail": "تمرین پیدا نشد."}, status=status.HTTP_404_NOT_FOUND)

    choices_by_id = {choice.id: choice for choice in item.active_choices}
    choice = choices_by_id.get(choice_id)
    if choice is None:
        return Response({"detail": "گزینه انتخاب‌شده معتبر نیست."}, status=status.HTTP_404_NOT_FOUND)
    if not _practice_item_is_valid(item):
        return Response(
            {"detail": "محتوای این تمرین از نظر پاسخ صحیح ناسازگار است."},
            status=status.HTTP_409_CONFLICT,
        )
    from .cms_policy import policy_lock
    with policy_lock():
        item = get_object_or_404(CognitiveDistortionPracticeItem.objects.select_for_update(),
            pk=item.pk, archived_at__isnull=True, is_active=True, target_concept__is_active=True,
            target_concept__subtype=Concept.Subtype.COGNITIVE_DISTORTION,
            target_concept__in=public_resources(Concept))
        if not public_visible(item) or not public_visible(item, "item"):
            return Response({"detail": "Practice unavailable."}, status=404)
        item.active_choices = list(_practice_choice_queryset().filter(item=item))
        choice = next((row for row in item.active_choices if row.pk == choice_id), None)
        if choice is None:
            return Response({"detail": "گزینه انتخاب‌شده معتبر نیست."}, status=status.HTTP_404_NOT_FOUND)
        if not _practice_item_is_valid(item):
            return Response({"detail": "محتوای این تمرین از نظر پاسخ صحیح ناسازگار است."},
                            status=status.HTTP_409_CONFLICT)
        correct_choice = next(row for row in item.active_choices if row.is_correct)
        attempt = CognitiveDistortionPracticeAttempt.objects.create(
            user=request.user,
            item=item,
            selected_choice=choice,
            is_correct=choice.id == correct_choice.id,
        )
        now = timezone.now()
        progress, _ = UserConceptProgress.objects.select_for_update().get_or_create(
            user=request.user,
            concept=item.target_concept,
        )
        progress.progress_percent = max(progress.progress_percent, 75 if attempt.is_correct else 35)
        progress.last_reviewed_at = now
        progress.last_viewed_at = progress.last_viewed_at or now
        if progress.progress_percent >= 85:
            progress.status = UserConceptProgress.Status.COMPLETED
            progress.completed_at = progress.completed_at or now
        progress.save(update_fields=(
            "progress_percent", "last_reviewed_at", "last_viewed_at", "status", "completed_at", "updated_at"
        ))
        record_activity(
            request.user,
            StudyActivity.Kind.DISTORTION_PRACTICE,
            concept=item.target_concept,
            metadata={
                "item": item.slug,
                "correct": attempt.is_correct,
                "selected_concept": choice.concept.slug,
            },
        )

    return Response({
        "attempt_id": attempt.id,
        "correct": attempt.is_correct,
        "selected_choice_id": choice.id,
        "correct_choice_id": correct_choice.id,
        "correct_concept": ConceptListSerializer(correct_choice.concept).data,
        "explanation": item.explanation,
        "progress_percent": progress.progress_percent,
    }, status=status.HTTP_201_CREATED)

def _therapy_detail_queryset():
    active_classifications = TherapyClassificationLink.objects.filter(
        is_active=True,
        classification__is_active=True,
    ).select_related("classification")
    active_technique_links = TherapyTechnique.objects.filter(
        is_active=True,
        technique__is_active=True,
    ).select_related("technique").prefetch_related(
        "technique__aliases",
        Prefetch(
            "technique__therapy_links",
            queryset=TherapyTechnique.objects.filter(
                is_active=True,
                therapy__is_active=True,
                therapy__family__is_active=True,
            ).select_related("therapy", "therapy__family"),
        ),
        Prefetch(
            "technique__concept_links",
            queryset=TechniqueConcept.objects.filter(
                is_active=True,
                concept__is_active=True,
            ).select_related("concept"),
        ),
        Prefetch(
            "source_links",
            queryset=TherapyTechniqueSource.objects.select_related("source"),
        ),
    )
    active_disorder_links = TherapyDisorder.objects.filter(
        is_active=True,
        disorder__is_active=True,
    ).select_related("disorder", "disorder__category").prefetch_related(
        Prefetch(
            "source_links",
            queryset=TherapyDisorderSource.objects.select_related("source"),
        )
    )
    active_concept_links = TherapyConcept.objects.filter(
        is_active=True,
        concept__is_active=True,
    ).select_related("concept").prefetch_related(
        "concept__aliases",
        Prefetch(
            "source_links",
            queryset=TherapyConceptSource.objects.select_related("source"),
        ),
    )
    return (
        public_resources(Therapy).filter(is_active=True, family__is_active=True)
        .select_related("family")
        .prefetch_related(
            "aliases",
            Prefetch("classification_links", queryset=active_classifications),
            Prefetch("source_links", queryset=TherapySource.objects.select_related("source")),
            Prefetch("technique_links", queryset=active_technique_links),
            Prefetch("disorder_links", queryset=active_disorder_links),
            Prefetch("concept_links", queryset=active_concept_links),
        )
    )


class TherapyListView(PublicReadMixin, generics.ListAPIView):
    serializer_class = TherapyListSerializer

    def get_queryset(self):
        qs = (
            public_resources(Therapy).filter(is_active=True, family__is_active=True)
            .select_related("family")
            .prefetch_related(
                "aliases",
                "classification_links__classification",
                "technique_links__technique",
                "disorder_links__disorder",
                "concept_links__concept",
            )
        )
        q = bound_search_query(self.request.query_params.get("q", ""))
        family = self.request.query_params.get("family", "").strip()
        classification = self.request.query_params.get("classification", "").strip()
        disorder = self.request.query_params.get("disorder", "").strip()
        concept = self.request.query_params.get("concept", "").strip()
        evidence_basis = self.request.query_params.get("evidence_basis", "").strip()
        clinical_role = self.request.query_params.get("clinical_role", "").strip()

        if q:
            exact_match = (
                Q(name_en__iexact=q)
                | Q(name_fa__iexact=q)
                | Q(slug__iexact=q)
                | _therapy_alias_match(q, exact=True)
            )
            if qs.filter(exact_match).exists():
                qs = qs.filter(exact_match)
            else:
                qs = qs.filter(icontains_any(
                    (
                        "name_en", "name_fa", "slug", "summary", "academic_definition",
                        "core_principles", "family__name_en", "family__name_fa",
                    ),
                    q,
                ) | _therapy_alias_match(q))
        if family:
            qs = qs.filter(family__slug=family)
        if classification:
            links = public_resources(TherapyClassificationLink).filter(
                is_active=True, classification__in=public_resources(TherapyClassification).filter(
                    is_active=True, slug=classification),
            )
            qs = qs.filter(pk__in=links.values("therapy_id"))
        disorder_links = public_resources(TherapyDisorder).filter(
            is_active=True, disorder__in=public_resources(Disorder).filter(is_active=True),
        ) if disorder or evidence_basis or clinical_role else None
        if disorder:
            qs = qs.filter(pk__in=disorder_links.filter(disorder__slug=disorder).values("therapy_id"))
        if concept:
            links = public_resources(TherapyConcept).filter(
                is_active=True, concept__in=public_resources(Concept).filter(is_active=True, slug=concept),
            )
            qs = qs.filter(pk__in=links.values("therapy_id"))
        if evidence_basis:
            if evidence_basis not in TherapyDisorder.EvidenceBasis.values:
                raise ValidationError({"evidence_basis": "مبنای شواهد معتبر نیست."})
            qs = qs.filter(pk__in=disorder_links.filter(evidence_basis=evidence_basis).values("therapy_id"))
        if clinical_role:
            if clinical_role not in TherapyDisorder.ClinicalRole.values:
                raise ValidationError({"clinical_role": "نقش بالینی معتبر نیست."})
            qs = qs.filter(pk__in=disorder_links.filter(clinical_role=clinical_role).values("therapy_id"))
        return qs.distinct().order_by("name_en")


class TherapyDetailView(PublicReadMixin, generics.RetrieveAPIView):
    serializer_class = TherapyDetailSerializer
    lookup_field = "slug"

    def get_queryset(self):
        # Rights scope depends on the current request and DB state. Never query
        # SourceState/GovernanceRecord while Django imports URL configuration.
        return _therapy_detail_queryset()


@api_view(["GET"])
def compare_therapies(request):
    slugs = [value.strip() for value in request.query_params.get("slugs", "").split(",") if value.strip()]
    if not 2 <= len(slugs) <= 4:
        return Response({"detail": "بین ۲ تا ۴ درمان انتخاب کن."}, status=400)
    if len(set(slugs)) != len(slugs):
        return Response({"detail": "هر درمان فقط یک بار می‌تواند در مقایسه باشد."}, status=400)

    rows = list(_therapy_detail_queryset().filter(slug__in=slugs))
    by_slug = {row.slug: row for row in rows}
    missing = [slug for slug in slugs if slug not in by_slug]
    if missing:
        return Response({"detail": "یک یا چند درمان انتخاب‌شده پیدا نشد یا غیرفعال است."}, status=404)
    ordered = [by_slug[slug] for slug in slugs]
    return Response({
        "items": TherapyDetailSerializer(ordered, many=True).data,
        "note": "این جدول برای مقایسه ساختاریافته آموزشی است و رتبه‌بندی اثربخشی یا توصیه درمانی شخصی نیست.",
    })


@api_view(["GET"])
def therapy_taxonomy(request):
    families = public_resources(TherapyFamily).filter(is_active=True).order_by("sort_order", "name_en")
    classifications = public_resources(TherapyClassification).filter(is_active=True).order_by("kind", "sort_order", "name_en")
    return Response({
        "families": TherapyFamilySerializer(families, many=True).data,
        "classifications": TherapyClassificationSerializer(classifications, many=True).data,
        "clinical_roles": [
            {"value": value, "label": label}
            for value, label in TherapyDisorder.ClinicalRole.choices
        ],
        "evidence_bases": [
            {"value": value, "label": label}
            for value, label in TherapyDisorder.EvidenceBasis.choices
        ],
        "note": "این taxonomy آموزشی است؛ evidence_basis نوع منبع شواهد را نشان می‌دهد و رتبه‌بندی شخصی درمان نیست.",
    })


@api_view(["GET", "POST"])
@permission_classes([permissions.IsAuthenticated])
def therapy_bookmarks(request):
    qs = TherapyBookmark.objects.filter(
        user=request.user,
        therapy__in=public_resources(Therapy).filter(is_active=True),
    ).select_related("therapy", "therapy__family").prefetch_related(
        "therapy__aliases",
        "therapy__classification_links__classification",
        "therapy__technique_links__technique",
        "therapy__disorder_links__disorder",
        "therapy__concept_links__concept",
    ).order_by("-created_at", "-id")
    if request.method == "GET":
        return Response(TherapyBookmarkSerializer(qs, many=True).data)

    payload = _object_payload(request)
    slug = payload.get("slug")
    if not isinstance(slug, str) or not slug.strip():
        raise ValidationError({"slug": "شناسه درمان باید یک slug معتبر باشد."})
    therapy = get_object_or_404(public_resources(Therapy).filter(is_active=True, family__is_active=True), slug=slug.strip())
    bookmark, created = TherapyBookmark.objects.get_or_create(user=request.user, therapy=therapy)
    if created:
        record_activity(request.user, StudyActivity.Kind.BOOKMARK_SAVED, therapy=therapy)
    bookmark = qs.filter(pk=bookmark.pk).first() or bookmark
    return Response(TherapyBookmarkSerializer(bookmark).data, status=201 if created else 200)


@api_view(["DELETE"])
@permission_classes([permissions.IsAuthenticated])
def therapy_bookmark_delete(request, slug):
    TherapyBookmark.objects.filter(user=request.user, therapy__slug=slug).delete()
    return Response(status=204)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def therapy_notes(request):
    qs = TherapyNote.objects.filter(
        user=request.user,
        therapy__in=public_resources(Therapy).filter(is_active=True),
    ).select_related("therapy", "therapy__family").prefetch_related(
        "therapy__aliases",
        "therapy__classification_links__classification",
        "therapy__technique_links__technique",
        "therapy__disorder_links__disorder",
        "therapy__concept_links__concept",
    ).order_by("-updated_at", "-id")
    return Response(TherapyNoteSerializer(qs, many=True).data)


@api_view(["GET", "PUT", "DELETE"])
@permission_classes([permissions.IsAuthenticated])
def therapy_note_detail(request, slug):
    therapy = get_object_or_404(public_resources(Therapy).filter(is_active=True, family__is_active=True), slug=slug)
    note = TherapyNote.objects.filter(user=request.user, therapy=therapy).first()

    if request.method == "GET":
        if not note:
            return Response({"therapy_slug": slug, "body": "", "exists": False})
        data = TherapyNoteSerializer(note).data
        data["exists"] = True
        return Response(data)

    if request.method == "DELETE":
        if note:
            note.delete()
        return Response(status=204)

    payload = _object_payload(request)
    if "body" not in payload or not isinstance(payload["body"], str):
        raise ValidationError({"body": "متن یادداشت باید رشته متنی باشد."})
    body = payload["body"].strip()
    if len(body) > 12000:
        raise ValidationError({"body": "یادداشت بیش از حد طولانی است."})
    if not body:
        if note:
            note.delete()
        return Response({"therapy_slug": slug, "body": "", "exists": False})

    note, _ = TherapyNote.objects.update_or_create(
        user=request.user,
        therapy=therapy,
        defaults={"body": body},
    )
    record_activity(request.user, StudyActivity.Kind.NOTE_SAVED, therapy=therapy)
    data = TherapyNoteSerializer(note).data
    data["exists"] = True
    return Response(data)


class TechniqueListView(PublicReadMixin, generics.ListAPIView):
    serializer_class = TechniqueListSerializer

    def get_queryset(self):
        qs = public_resources(Technique).filter(is_active=True).prefetch_related(
            "aliases",
            "therapy_links__therapy__family",
            "concept_links__concept",
        )
        q = bound_search_query(self.request.query_params.get("q", ""))
        therapy = self.request.query_params.get("therapy", "").strip()
        concept = self.request.query_params.get("concept", "").strip()
        if q:
            exact_match = (
                Q(name_en__iexact=q)
                | Q(name_fa__iexact=q)
                | Q(slug__iexact=q)
                | _therapy_alias_match(q, technique=True, exact=True)
            )
            if qs.filter(exact_match).exists():
                qs = qs.filter(exact_match)
            else:
                qs = qs.filter(icontains_any(
                    ("name_en", "name_fa", "slug", "summary", "academic_definition"),
                    q,
                ) | _therapy_alias_match(q, technique=True))
        if therapy:
            links = public_resources(TherapyTechnique).filter(
                is_active=True, therapy__in=public_resources(Therapy).filter(is_active=True, slug=therapy),
            )
            qs = qs.filter(pk__in=links.values("technique_id"))
        if concept:
            links = public_resources(TechniqueConcept).filter(
                is_active=True, concept__in=public_resources(Concept).filter(is_active=True, slug=concept),
            )
            qs = qs.filter(pk__in=links.values("technique_id"))
        return qs.distinct().order_by("name_en")


class TechniqueDetailView(PublicReadMixin, generics.RetrieveAPIView):
    serializer_class = TechniqueDetailSerializer
    lookup_field = "slug"
    queryset = Technique.objects.filter(is_active=True).prefetch_related(
        "aliases",
        "source_links__source",
        "therapy_links__therapy__family",
        "therapy_links__source_links__source",
        "concept_links__concept__aliases",
        "concept_links__source_links__source",
    )


# v0.6.3 Psychologist / Theory / Timeline read APIs

def _v063_choice_param(request, key, allowed, message):
    value = request.query_params.get(key, "").strip()
    if value and value not in allowed:
        raise ValidationError({key: message})
    return value


def _v063_year_param(request, key):
    raw = request.query_params.get(key, "").strip()
    if not raw:
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValidationError({key: "سال باید یک عدد صحیح معتبر باشد."})
    if not 1 <= value <= 9999:
        raise ValidationError({key: "سال باید بین ۱ و ۹۹۹۹ باشد."})
    return value


def _v063_relation_counts(qs, **counts):
    # Isolate independent relation branches to avoid join products and costly PG JIT.
    # Reuse the filtered queryset: catalog relation filters also scope these counts.
    return qs.annotate(**{
        name: Coalesce(Subquery(
            qs.filter(pk=OuterRef("pk")).order_by().values("pk")
            .annotate(_total=expression).values("_total")[:1],
            output_field=IntegerField(),
        ), Value(0))
        for name, expression in counts.items()
    })


def _history_relation_visibility(qs, relation, endpoint):
    # The ungoverned legacy path keeps its original query plan.
    if public_cache_safe():
        return Q()
    link_model = qs.model._meta.get_field(relation).related_model
    target_model = link_model._meta.get_field(endpoint).related_model
    return (Q(**{relation + "__in": public_resources(link_model).values("pk")})
            & Q(**{relation + "__" + endpoint + "__in": public_resources(target_model).values("pk")}))


def _v063_psychologist_counts(qs):
    return _v063_relation_counts(qs,
        theory_count=Count(
            "theory_links",
            filter=Q(theory_links__is_active=True, theory_links__theory__is_active=True) & _history_relation_visibility(qs, "theory_links", "theory"),
            distinct=True,
        ),
        concept_count=Count(
            "concept_links",
            filter=Q(concept_links__is_active=True, concept_links__concept__is_active=True) & _history_relation_visibility(qs, "concept_links", "concept"),
            distinct=True,
        ),
        therapy_count=Count(
            "therapy_links",
            filter=Q(
                therapy_links__is_active=True,
                therapy_links__therapy__is_active=True,
                therapy_links__therapy__family__is_active=True,
            ) & _history_relation_visibility(qs, "therapy_links", "therapy"),
            distinct=True,
        ),
        timeline_event_count=Count(
            "timeline_links",
            filter=Q(timeline_links__is_active=True, timeline_links__event__is_active=True) & _history_relation_visibility(qs, "timeline_links", "event"),
            distinct=True,
        ),
    )


def _v063_theory_counts(qs):
    return _v063_relation_counts(qs,
        psychologist_count=Count(
            "psychologist_links",
            filter=Q(psychologist_links__is_active=True, psychologist_links__psychologist__is_active=True) & _history_relation_visibility(qs, "psychologist_links", "psychologist"),
            distinct=True,
        ),
        concept_count=Count(
            "concept_links",
            filter=Q(concept_links__is_active=True, concept_links__concept__is_active=True) & _history_relation_visibility(qs, "concept_links", "concept"),
            distinct=True,
        ),
        therapy_count=Count(
            "therapy_links",
            filter=Q(
                therapy_links__is_active=True,
                therapy_links__therapy__is_active=True,
                therapy_links__therapy__family__is_active=True,
            ) & _history_relation_visibility(qs, "therapy_links", "therapy"),
            distinct=True,
        ),
        technique_count=Count(
            "technique_links",
            filter=Q(technique_links__is_active=True, technique_links__technique__is_active=True) & _history_relation_visibility(qs, "technique_links", "technique"),
            distinct=True,
        ),
        timeline_event_count=Count(
            "timeline_links",
            filter=Q(timeline_links__is_active=True, timeline_links__event__is_active=True) & _history_relation_visibility(qs, "timeline_links", "event"),
            distinct=True,
        ),
    )


def _v063_timeline_counts(qs):
    return _v063_relation_counts(qs,
        psychologist_count=Count(
            "psychologist_links",
            filter=Q(psychologist_links__is_active=True, psychologist_links__psychologist__is_active=True) & _history_relation_visibility(qs, "psychologist_links", "psychologist"),
            distinct=True,
        ),
        theory_count=Count(
            "theory_links",
            filter=Q(theory_links__is_active=True, theory_links__theory__is_active=True) & _history_relation_visibility(qs, "theory_links", "theory"),
            distinct=True,
        ),
        therapy_count=Count(
            "therapy_links",
            filter=Q(
                therapy_links__is_active=True,
                therapy_links__therapy__is_active=True,
                therapy_links__therapy__family__is_active=True,
            ) & _history_relation_visibility(qs, "therapy_links", "therapy"),
            distinct=True,
        ),
        technique_count=Count(
            "technique_links",
            filter=Q(technique_links__is_active=True, technique_links__technique__is_active=True) & _history_relation_visibility(qs, "technique_links", "technique"),
            distinct=True,
        ),
        concept_count=Count(
            "concept_links",
            filter=Q(concept_links__is_active=True, concept_links__concept__is_active=True) & _history_relation_visibility(qs, "concept_links", "concept"),
            distinct=True,
        ),
    )


def _v063_psychologist_detail_queryset():
    theory_links = public_resources(atlas_models.PsychologistTheory).filter(
        is_active=True,
        theory__is_active=True,
    ).select_related("theory").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.PsychologistTheorySource.objects.select_related("source"),
        )
    )
    concept_links = public_resources(atlas_models.PsychologistConcept).filter(
        is_active=True,
        concept__is_active=True,
    ).select_related("concept").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.PsychologistConceptSource.objects.select_related("source"),
        )
    )
    therapy_links = public_resources(atlas_models.PsychologistTherapy).filter(
        is_active=True,
        therapy__is_active=True,
        therapy__family__is_active=True,
    ).select_related("therapy", "therapy__family").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.PsychologistTherapySource.objects.select_related("source"),
        )
    )
    outgoing_person_links = public_resources(atlas_models.PsychologistPsychologist).filter(
        is_active=True,
        related_psychologist__is_active=True,
    ).select_related("related_psychologist").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.PsychologistPsychologistSource.objects.select_related("source"),
        )
    )
    incoming_person_links = public_resources(atlas_models.PsychologistPsychologist).filter(
        is_active=True,
        psychologist__is_active=True,
    ).select_related("psychologist").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.PsychologistPsychologistSource.objects.select_related("source"),
        )
    )
    timeline_links = public_resources(atlas_models.TimelinePsychologist).filter(
        is_active=True,
        event__is_active=True,
    ).select_related("event").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TimelinePsychologistSource.objects.select_related("source"),
        )
    )
    qs = public_resources(atlas_models.Psychologist).filter(is_active=True).prefetch_related(
        "aliases",
        Prefetch(
            "source_links",
            queryset=atlas_models.PsychologistSource.objects.select_related("source").order_by("role", "id"),
        ),
        Prefetch("theory_links", queryset=theory_links),
        Prefetch("concept_links", queryset=concept_links),
        Prefetch("therapy_links", queryset=therapy_links),
        Prefetch("outgoing_psychologist_links", queryset=outgoing_person_links),
        Prefetch("incoming_psychologist_links", queryset=incoming_person_links),
        Prefetch("timeline_links", queryset=timeline_links),
    )
    return _v063_psychologist_counts(qs)


def _v063_theory_detail_queryset():
    psychologist_links = public_resources(atlas_models.PsychologistTheory).filter(
        is_active=True,
        psychologist__is_active=True,
    ).select_related("psychologist").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.PsychologistTheorySource.objects.select_related("source"),
        )
    )
    concept_links = public_resources(atlas_models.TheoryConcept).filter(
        is_active=True,
        concept__is_active=True,
    ).select_related("concept").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TheoryConceptSource.objects.select_related("source"),
        )
    )
    therapy_links = public_resources(atlas_models.TheoryTherapy).filter(
        is_active=True,
        therapy__is_active=True,
        therapy__family__is_active=True,
    ).select_related("therapy", "therapy__family").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TheoryTherapySource.objects.select_related("source"),
        )
    )
    technique_links = public_resources(atlas_models.TheoryTechnique).filter(
        is_active=True,
        technique__is_active=True,
    ).select_related("technique").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TheoryTechniqueSource.objects.select_related("source"),
        )
    )
    outgoing_theory_links = public_resources(atlas_models.TheoryTheory).filter(
        is_active=True,
        related_theory__is_active=True,
    ).select_related("related_theory").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TheoryTheorySource.objects.select_related("source"),
        )
    )
    incoming_theory_links = public_resources(atlas_models.TheoryTheory).filter(
        is_active=True,
        theory__is_active=True,
    ).select_related("theory").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TheoryTheorySource.objects.select_related("source"),
        )
    )
    timeline_links = public_resources(atlas_models.TimelineTheory).filter(
        is_active=True,
        event__is_active=True,
    ).select_related("event").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TimelineTheorySource.objects.select_related("source"),
        )
    )
    qs = public_resources(atlas_models.Theory).filter(is_active=True).prefetch_related(
        "aliases",
        Prefetch(
            "source_links",
            queryset=atlas_models.TheorySource.objects.select_related("source").order_by("role", "id"),
        ),
        Prefetch("psychologist_links", queryset=psychologist_links),
        Prefetch("concept_links", queryset=concept_links),
        Prefetch("therapy_links", queryset=therapy_links),
        Prefetch("technique_links", queryset=technique_links),
        Prefetch("outgoing_theory_links", queryset=outgoing_theory_links),
        Prefetch("incoming_theory_links", queryset=incoming_theory_links),
        Prefetch("timeline_links", queryset=timeline_links),
    )
    return _v063_theory_counts(qs)


def _v063_timeline_detail_queryset():
    psychologist_links = public_resources(atlas_models.TimelinePsychologist).filter(
        is_active=True,
        psychologist__is_active=True,
    ).select_related("psychologist").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TimelinePsychologistSource.objects.select_related("source"),
        )
    )
    theory_links = public_resources(atlas_models.TimelineTheory).filter(
        is_active=True,
        theory__is_active=True,
    ).select_related("theory").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TimelineTheorySource.objects.select_related("source"),
        )
    )
    therapy_links = public_resources(atlas_models.TimelineTherapy).filter(
        is_active=True,
        therapy__is_active=True,
        therapy__family__is_active=True,
    ).select_related("therapy", "therapy__family").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TimelineTherapySource.objects.select_related("source"),
        )
    )
    technique_links = public_resources(atlas_models.TimelineTechnique).filter(
        is_active=True,
        technique__is_active=True,
    ).select_related("technique").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TimelineTechniqueSource.objects.select_related("source"),
        )
    )
    concept_links = public_resources(atlas_models.TimelineConcept).filter(
        is_active=True,
        concept__is_active=True,
    ).select_related("concept").prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TimelineConceptSource.objects.select_related("source"),
        )
    )
    qs = public_resources(atlas_models.TimelineEvent).filter(is_active=True).prefetch_related(
        Prefetch(
            "source_links",
            queryset=atlas_models.TimelineEventSource.objects.select_related("source").order_by("role", "id"),
        ),
        Prefetch("psychologist_links", queryset=psychologist_links),
        Prefetch("theory_links", queryset=theory_links),
        Prefetch("therapy_links", queryset=therapy_links),
        Prefetch("technique_links", queryset=technique_links),
        Prefetch("concept_links", queryset=concept_links),
    )
    return _v063_timeline_counts(qs)


class PsychologistListView(PublicReadMixin, generics.ListAPIView):
    serializer_class = PsychologistListSerializer

    def get_queryset(self):
        qs = public_resources(atlas_models.Psychologist).filter(is_active=True).prefetch_related("aliases")
        q = bound_search_query(self.request.query_params.get("q", ""))
        review_status = _v063_choice_param(
            self.request,
            "review_status",
            atlas_models.ScientificReviewStatus.values,
            "وضعیت بازبینی معتبر نیست.",
        )
        nationality = self.request.query_params.get("nationality", "").strip()
        theory = self.request.query_params.get("theory", "").strip()
        concept = self.request.query_params.get("concept", "").strip()
        therapy = self.request.query_params.get("therapy", "").strip()
        birth_from = _v063_year_param(self.request, "birth_from")
        birth_to = _v063_year_param(self.request, "birth_to")
        if birth_from is not None and birth_to is not None and birth_from > birth_to:
            raise ValidationError({"birth_to": "birth_to نمی‌تواند قبل از birth_from باشد."})

        if q:
            aliases = public_resources(atlas_models.PsychologistAlias).filter(psychologist_id=OuterRef("pk"))
            qs = qs.filter(icontains_any(
                (
                    "name_en", "name_fa", "slug", "summary_en", "summary_fa",
                    "role_en", "role_fa", "nationality_en", "nationality_fa",
                ),
                q,
            ) | Q(Exists(aliases.filter(icontains_any(("text",), q)))))
        if review_status:
            qs = qs.filter(review_status=review_status)
        if nationality:
            qs = qs.filter(Q(nationality_en__icontains=nationality) | Q(nationality_fa__icontains=nationality))
        if theory:
            qs = qs.filter(
                _history_relation_visibility(qs, "theory_links", "theory"),
                theory_links__theory__slug=theory,
                theory_links__is_active=True,
                theory_links__theory__is_active=True,
            )
        if concept:
            qs = qs.filter(
                _history_relation_visibility(qs, "concept_links", "concept"),
                concept_links__concept__slug=concept,
                concept_links__is_active=True,
                concept_links__concept__is_active=True,
            )
        if therapy:
            qs = qs.filter(
                _history_relation_visibility(qs, "therapy_links", "therapy"),
                therapy_links__therapy__slug=therapy,
                therapy_links__is_active=True,
                therapy_links__therapy__is_active=True,
                therapy_links__therapy__family__is_active=True,
            )
        if birth_from is not None:
            qs = qs.filter(birth_year__gte=birth_from)
        if birth_to is not None:
            qs = qs.filter(birth_year__lte=birth_to)
        return _v063_psychologist_counts(qs.distinct()).order_by("name_en", "id")


class PsychologistDetailView(PublicReadMixin, generics.RetrieveAPIView):
    serializer_class = PsychologistDetailSerializer
    lookup_field = "slug"
    def get_queryset(self):
        return _v063_psychologist_detail_queryset()


class TheoryListView(PublicReadMixin, generics.ListAPIView):
    serializer_class = TheoryListSerializer

    def get_queryset(self):
        qs = public_resources(atlas_models.Theory).filter(is_active=True).prefetch_related("aliases")
        q = bound_search_query(self.request.query_params.get("q", ""))
        review_status = _v063_choice_param(
            self.request,
            "review_status",
            atlas_models.ScientificReviewStatus.values,
            "وضعیت بازبینی معتبر نیست.",
        )
        domain = self.request.query_params.get("domain", "").strip()
        modern_status = self.request.query_params.get("modern_status", "").strip()
        psychologist = self.request.query_params.get("psychologist", "").strip()
        concept = self.request.query_params.get("concept", "").strip()
        therapy = self.request.query_params.get("therapy", "").strip()
        technique = self.request.query_params.get("technique", "").strip()

        if q:
            aliases = public_resources(atlas_models.TheoryAlias).filter(theory_id=OuterRef("pk"))
            qs = qs.filter(icontains_any(
                (
                    "name_en", "name_fa", "slug", "summary_en", "summary_fa",
                    "core_proposition_en", "core_proposition_fa", "historical_context_en",
                    "historical_context_fa", "domain", "modern_status",
                ),
                q,
            ) | Q(Exists(aliases.filter(icontains_any(("text",), q)))))
        if review_status:
            qs = qs.filter(review_status=review_status)
        if domain:
            qs = qs.filter(domain__iexact=domain)
        if modern_status:
            qs = qs.filter(modern_status__iexact=modern_status)
        if psychologist:
            qs = qs.filter(
                _history_relation_visibility(qs, "psychologist_links", "psychologist"),
                psychologist_links__psychologist__slug=psychologist,
                psychologist_links__is_active=True,
                psychologist_links__psychologist__is_active=True,
            )
        if concept:
            qs = qs.filter(
                _history_relation_visibility(qs, "concept_links", "concept"),
                concept_links__concept__slug=concept,
                concept_links__is_active=True,
                concept_links__concept__is_active=True,
            )
        if therapy:
            qs = qs.filter(
                _history_relation_visibility(qs, "therapy_links", "therapy"),
                therapy_links__therapy__slug=therapy,
                therapy_links__is_active=True,
                therapy_links__therapy__is_active=True,
                therapy_links__therapy__family__is_active=True,
            )
        if technique:
            qs = qs.filter(
                _history_relation_visibility(qs, "technique_links", "technique"),
                technique_links__technique__slug=technique,
                technique_links__is_active=True,
                technique_links__technique__is_active=True,
            )
        return _v063_theory_counts(qs.distinct()).order_by("name_en", "id")


class TheoryDetailView(PublicReadMixin, generics.RetrieveAPIView):
    serializer_class = TheoryDetailSerializer
    lookup_field = "slug"
    def get_queryset(self):
        return _v063_theory_detail_queryset()


class TimelineEventListView(PublicReadMixin, generics.ListAPIView):
    serializer_class = TimelineEventListSerializer

    def get_queryset(self):
        qs = public_resources(atlas_models.TimelineEvent).filter(is_active=True)
        q = bound_search_query(self.request.query_params.get("q", ""))
        event_type = _v063_choice_param(
            self.request,
            "event_type",
            atlas_models.TimelineEvent.EventType.values,
            "نوع رویداد معتبر نیست.",
        )
        date_precision = _v063_choice_param(
            self.request,
            "date_precision",
            atlas_models.TimelineEvent.DatePrecision.values,
            "دقت تاریخ معتبر نیست.",
        )
        review_status = _v063_choice_param(
            self.request,
            "review_status",
            atlas_models.ScientificReviewStatus.values,
            "وضعیت بازبینی معتبر نیست.",
        )
        category = self.request.query_params.get("category", "").strip()
        psychologist = self.request.query_params.get("psychologist", "").strip()
        theory = self.request.query_params.get("theory", "").strip()
        therapy = self.request.query_params.get("therapy", "").strip()
        technique = self.request.query_params.get("technique", "").strip()
        concept = self.request.query_params.get("concept", "").strip()
        year_from = _v063_year_param(self.request, "year_from")
        year_to = _v063_year_param(self.request, "year_to")
        if year_from is not None and year_to is not None and year_from > year_to:
            raise ValidationError({"year_to": "year_to نمی‌تواند قبل از year_from باشد."})

        if q:
            qs = qs.filter(icontains_any(
                (
                    "title_en", "title_fa", "description_en", "description_fa",
                    "historical_importance_en", "historical_importance_fa", "category", "date_text",
                ),
                q,
            ))
        if event_type:
            qs = qs.filter(event_type=event_type)
        if date_precision:
            qs = qs.filter(date_precision=date_precision)
        if review_status:
            qs = qs.filter(review_status=review_status)
        if category:
            qs = qs.filter(category__iexact=category)
        if psychologist:
            qs = qs.filter(
                _history_relation_visibility(qs, "psychologist_links", "psychologist"),
                psychologist_links__psychologist__slug=psychologist,
                psychologist_links__is_active=True,
                psychologist_links__psychologist__is_active=True,
            )
        if theory:
            qs = qs.filter(
                _history_relation_visibility(qs, "theory_links", "theory"),
                theory_links__theory__slug=theory,
                theory_links__is_active=True,
                theory_links__theory__is_active=True,
            )
        if therapy:
            qs = qs.filter(
                _history_relation_visibility(qs, "therapy_links", "therapy"),
                therapy_links__therapy__slug=therapy,
                therapy_links__is_active=True,
                therapy_links__therapy__is_active=True,
                therapy_links__therapy__family__is_active=True,
            )
        if technique:
            qs = qs.filter(
                _history_relation_visibility(qs, "technique_links", "technique"),
                technique_links__technique__slug=technique,
                technique_links__is_active=True,
                technique_links__technique__is_active=True,
            )
        if concept:
            qs = qs.filter(
                _history_relation_visibility(qs, "concept_links", "concept"),
                concept_links__concept__slug=concept,
                concept_links__is_active=True,
                concept_links__concept__is_active=True,
            )
        if year_from is not None:
            qs = qs.filter(
                Q(year_end__gte=year_from)
                | Q(year_end__isnull=True, year_start__gte=year_from)
                | Q(year_start__isnull=True, exact_date__year__gte=year_from)
            )
        if year_to is not None:
            qs = qs.filter(Q(year_start__lte=year_to) | Q(year_start__isnull=True, exact_date__year__lte=year_to))
        return _v063_timeline_counts(qs.distinct()).order_by("year_start", "exact_date", "title_en", "id")


class TimelineEventDetailView(PublicReadMixin, generics.RetrieveAPIView):
    serializer_class = TimelineEventDetailSerializer
    lookup_field = "slug"
    def get_queryset(self):
        return _v063_timeline_detail_queryset()

def _study_object_payload(request):
    if not isinstance(request.data, Mapping):
        raise StudyPlanningError(
            "study_plan_invalid",
            "بدنه درخواست باید یک شیء JSON باشد.",
            errors={"payload": "must_be_object"},
        )
    return request.data


def _study_planning_error_response(exc):
    payload = {"code": exc.code, "detail": exc.detail}
    if exc.errors is not None:
        payload["errors"] = exc.errors
    return Response(payload, status=exc.status_code)


@api_view(["GET", "PUT"])
@permission_classes([permissions.IsAuthenticated])
def study_settings(request):
    try:
        if request.method == "PUT":
            settings_obj = update_study_settings(request.user, _study_object_payload(request))
        else:
            settings_obj = study_settings_for_user(request.user)
        return Response(study_settings_payload(settings_obj))
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def study_scope_catalog_view(request):
    try:
        raw_limit = request.query_params.get("limit", "20")
        if not isinstance(raw_limit, str) or not raw_limit.isascii() or not raw_limit.isdigit():
            raise StudyPlanningError(
                "study_plan_scope_invalid",
                "محدودیت نتایج نامعتبر است.",
                errors={"limit": "must_be_integer"},
            )
        query = bound_search_query(request.query_params.get("q", ""))
        items = study_scope_catalog(
            target_type=request.query_params.get("target_type", "").strip(),
            query=query,
            limit=int(raw_limit),
        )
        return Response({"items": items})
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["GET", "POST"])
@permission_classes([permissions.IsAuthenticated])
def study_plans(request):
    try:
        if request.method == "POST":
            plan = create_study_plan(request.user, _study_object_payload(request))
            return Response(study_plan_payload(plan), status=status.HTTP_201_CREATED)
        plans = study_plan_queryset(request.user)
        return Response({"plans": [study_plan_payload(plan) for plan in plans]})
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["GET", "PATCH"])
@permission_classes([permissions.IsAuthenticated])
def study_plan_detail(request, plan_id):
    try:
        if request.method == "PATCH":
            plan = update_study_plan(request.user, plan_id, _study_object_payload(request))
        else:
            plan = get_user_plan(request.user, plan_id)
        return Response(study_plan_payload(plan))
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["PUT"])
@permission_classes([permissions.IsAuthenticated])
def study_plan_availability(request, plan_id):
    try:
        plan = replace_plan_availability(request.user, plan_id, _study_object_payload(request))
        return Response(study_plan_payload(plan))
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["PUT"])
@permission_classes([permissions.IsAuthenticated])
def study_plan_scopes(request, plan_id):
    try:
        plan = replace_plan_scopes(request.user, plan_id, _study_object_payload(request))
        return Response(study_plan_payload(plan))
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def study_plan_archive(request, plan_id):
    try:
        plan = transition_study_plan(request.user, plan_id, "archive")
        return Response(study_plan_payload(plan))
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def study_plan_pause(request, plan_id):
    try:
        plan = transition_study_plan(request.user, plan_id, "pause")
        return Response(study_plan_payload(plan))
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def study_plan_activate(request, plan_id):
    try:
        plan = transition_study_plan(request.user, plan_id, "activate")
        return Response(study_plan_payload(plan))
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def study_plan_generate(request, plan_id):
    try:
        payload = _study_object_payload(request)
        if payload:
            raise StudyPlanningError(
                "study_plan_generation_conflict",
                "تولید برنامه در این نسخه پارامتر اختیاری نمی‌پذیرد.",
                errors={"unknown_fields": sorted(payload)},
            )
        plan, summary = generate_study_plan(request.user, plan_id)
        return Response({
            "plan": study_plan_payload(plan),
            "generation": summary,
        })
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def study_plan_schedule(request, plan_id):
    try:
        payload = get_study_plan_schedule(
            request.user,
            plan_id,
            start=request.query_params.get("start"),
            end=request.query_params.get("end"),
        )
        return Response(payload)
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def study_block_reschedule(request, block_id):
    try:
        block = reschedule_study_block(
            request.user,
            block_id,
            _study_object_payload(request),
        )
        return Response(study_block_payload(block))
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def study_block_skip(request, block_id):
    try:
        payload = _study_object_payload(request)
        if payload:
            raise StudyPlanningError(
                "study_block_not_actionable",
                "رد کردن بلوک پارامتر اضافی نمی‌پذیرد.",
                errors={"unknown_fields": sorted(payload)},
            )
        block = skip_study_block(request.user, block_id)
        return Response(study_block_payload(block))
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def study_block_complete(request, block_id):
    try:
        payload = _study_object_payload(request)
        if payload:
            raise StudyPlanningError(
                "study_block_not_actionable",
                "تکمیل بلوک پارامتر اضافی نمی‌پذیرد.",
                errors={"unknown_fields": sorted(payload)},
            )
        block = complete_study_block(request.user, block_id)
        return Response(study_block_payload(block))
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def study_block_unlock(request, block_id):
    try:
        payload = _study_object_payload(request)
        if payload:
            raise StudyPlanningError(
                "study_block_not_actionable",
                "آزاد کردن بلوک پارامتر اضافی نمی‌پذیرد.",
                errors={"unknown_fields": sorted(payload)},
            )
        block = unlock_study_block(request.user, block_id)
        return Response(study_block_payload(block))
    except StudyPlanningError as exc:
        return _study_planning_error_response(exc)
