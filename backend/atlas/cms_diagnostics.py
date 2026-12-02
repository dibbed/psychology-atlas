"""Closed CMS diagnostic adapters, with no command-line or raw output surface."""
from contextlib import contextmanager
from time import monotonic
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, connection, transaction
from django.db.models import Q, CharField, JSONField, TextField, Sum
from django.db.models.functions import Cast, Length
from django.utils import timezone
from django.utils.crypto import salted_hmac

from . import models as m
from .cms_artifacts import scoped_datasets
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure, policy_lock, require
from .cms_sessions import current_session, consume_step_up

# Each catalog key has a fixed implementation and scope, never user-supplied argv.
CATALOG = {
    "audit_brain_atlas": ("brain_corpus", ("cms_brain_view", "cms_brain_validate")),
    "audit_assessments": ("assessment_corpus", ("cms_assessment_view", "cms_assessment_validate")),
    "audit_case_graphs": ("case", ("cms_cases_view", "cms_cases_validate", "cms_privacy_sensitive_read")),
    "audit_study_plans": ("user", ("cms_user_view", "cms_study_view", "cms_privacy_sensitive_read")),
    "audit_recommendation_feedback": ("user", ("cms_user_view", "cms_study_view", "cms_privacy_sensitive_read")),
    "audit_v06_release": ("history_corpus", ("cms_history_view", "cms_history_validate")),
    "verify_research_datasets": ("dataset", ("cms_research_view", "cms_research_raw_read")),
    "verify_brain_receipt": ("dataset", ("cms_brain_view", "cms_publication_verify_brain", "cms_research_raw_read")),
    "source_impact": ("source", ("cms_source_view",)),
}
MAX_ROWS = 3000
MAX_TEXT_UNITS = 4 * 1024 * 1024
MAX_QUERIES = 3000
MAX_SECONDS = 12


class Discard:
    """Management command output may contain private values; never store it."""
    def write(self, text):
        return len(text)
    def flush(self):
        pass
    def isatty(self):
        return False


def diagnostic_request(data):
    fields = {"operation", "target_id", "case_ref"}
    if type(data) is dict and data.get("operation") == "source_impact":
        fields.add("source_version")
    if (type(data) is not dict or set(data) != fields
            or type(data["operation"]) is not str or data["operation"] not in CATALOG
            or type(data["target_id"]) is not int or not 0 <= data["target_id"] < 2**63
            or type(data["case_ref"]) is not str):
        raise CMSFailure("INVALID_INPUT", 400)
    kind = CATALOG[data["operation"]][0]
    if kind == "source" and (type(data["source_version"]) is not int or not 0 <= data["source_version"] < 2**63):
        raise CMSFailure("INVALID_INPUT", 400)
    if (kind.endswith("_corpus") and data["target_id"] != 0
            or not kind.endswith("_corpus") and data["target_id"] == 0):
        raise CMSFailure("INVALID_INPUT", 400)
    try:
        ref = UUID(data["case_ref"])
    except ValueError:
        raise CMSFailure("INVALID_INPUT", 400)
    if not ref.int or str(ref) != data["case_ref"]:
        raise CMSFailure("INVALID_INPUT", 400)
    return data


def authorize_diagnostic(actor, data):
    diagnostic_request(data)
    require(actor, "cms_owner")
    for capability in CATALOG[data["operation"]][1]:
        require(actor, capability)


@contextmanager
def bounded_reads():
    """Only trusted SELECTs, a per-request deadline and query budget.

    The SQLite progress callback and PostgreSQL statement timeout interrupt
    expensive queries. This is not a general-purpose command runner.
    """
    deadline = monotonic() + MAX_SECONDS
    count = 0

    def guard(execute, sql, params, many, context):
        nonlocal count
        count += 1
        if count > MAX_QUERIES or monotonic() >= deadline:
            raise CMSFailure("DIAGNOSTIC_LIMIT", 409)
        if many or not sql.lstrip().upper().startswith("SELECT "):
            raise CMSFailure("DIAGNOSTIC_READ_ONLY", 409)
        return execute(sql, params, many, context)

    with transaction.atomic():
        raw = connection.connection
        if connection.vendor == "sqlite":
            raw.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
        elif connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL statement_timeout = '12000ms'")
        else:
            raise CMSFailure("DIAGNOSTIC_UNAVAILABLE", 503)
        try:
            with connection.execute_wrapper(guard):
                yield
            if monotonic() >= deadline:
                raise CMSFailure("DIAGNOSTIC_LIMIT", 409)
        finally:
            if connection.vendor == "sqlite":
                raw.set_progress_handler(None, 0)


def limit_rows(querysets):
    remaining = MAX_ROWS
    for rows in querysets:
        count = len(list(rows.order_by("pk").values_list("pk", flat=True)[:remaining + 1]))
        remaining -= count
        if remaining < 0:
            raise CMSFailure("DIAGNOSTIC_LIMIT", 409)


def limit_text(rows, fields):
    size = 0
    for field in fields:
        size += rows.aggregate(size=Sum(Length(Cast(field, TextField()))))["size"] or 0
    if size > MAX_TEXT_UNITS:
        raise CMSFailure("DIAGNOSTIC_LIMIT", 409)


class SourceScanBudget:
    """Charge each canonical scan, including explicitly selected related text."""
    def __init__(self):
        self.rows = MAX_ROWS
        self.text = MAX_TEXT_UNITS

    def __call__(self, rows):
        count = len(list(rows.order_by("pk").values_list("pk", flat=True)[:self.rows + 1]))
        self.rows -= count
        if self.rows < 0:
            raise CMSFailure("DIAGNOSTIC_LIMIT", 409)
        if not count:
            return rows

        def fields(model, related, prefix=""):
            for field in model._meta.concrete_fields:
                if isinstance(field, (CharField, TextField, JSONField)):
                    yield prefix + field.name
            for name, nested in related.items():
                target = model._meta.get_field(name).related_model
                yield from fields(target, nested, prefix + name + "__")

        related = rows.query.select_related
        if related is True:
            raise CMSFailure("DIAGNOSTIC_LIMIT", 409)
        expressions = {f"size_{i}": Sum(Length(Cast(name, TextField())))
                       for i, name in enumerate(fields(rows.model, related or {}))}
        if expressions:
            self.text -= sum(value or 0 for value in rows.aggregate(**expressions).values())
        if self.text < 0:
            raise CMSFailure("DIAGNOSTIC_LIMIT", 409)
        return rows


def execute_source_impact(actor, target, version):
    from .cms_sources import source_impact, require_impact_scope
    from .cms_source_models import SourceState

    # Same lock order as source detail and source-plan mutation.
    m.lock_brain_curation(connection.alias)
    budget = SourceScanBudget()
    source = budget(m.SourceReference.objects.filter(pk=target)).first()
    if source is None:
        raise CMSFailure("NOT_FOUND", 404)
    state = SourceState.objects.filter(source_pk=target).first()
    if state is not None and state.deleted:
        raise CMSFailure("NOT_FOUND", 404)
    current = state.version if state else 0
    if current != version:
        raise CMSFailure("SOURCE_VERSION_CHANGED", 409)
    impact = source_impact(source, scan=budget)
    require_impact_scope(actor, impact)
    return {"source_version": current, "counts": impact["counts"]}


def corpus_rows(operation):
    # Brain and Assessment validators read their canonical domain plus
    # archived staging inputs and referenced source registry.
    if operation == "audit_brain_atlas":
        from .management.commands.audit_brain_atlas import ENTITY_MODELS, RELATION_MODELS, SOURCE_MODELS
        from .brain_staging import SCHEMA
        models = [model for _, model in ENTITY_MODELS + RELATION_MODELS]
        models += [m.BrainAnatomicalAlias, m.BrainNetworkAlias, m.BrainExternalIdentifier, *SOURCE_MODELS]
    elif operation == "audit_assessments":
        from .assessment_publication import MODELS, SCHEMA
        models = [model for key, model in MODELS.items() if key != "source"] + [m.AssessmentSource]
    else:
        from .management.commands.audit_v06_release import ENTITY_MODELS, RELATION_MODELS
        return [model.objects.filter(is_active=True) for model, _ in ENTITY_MODELS + RELATION_MODELS]
    datasets = m.ResearchDataset.objects.filter(raw_document__schema_version=SCHEMA)
    records = m.ResearchRecord.objects.filter(dataset__in=datasets)
    limit_rows([datasets, records])
    limit_text(datasets, ("raw_text", "raw_document", "ingestion_audit"))
    limit_text(records, ("payload",))
    return [model.objects.all() for model in set(models)] + [m.SourceReference.objects.all()]


def execute_diagnostic(actor, operation, target):
    args = {}
    kind = CATALOG[operation][0]
    if kind == "user":
        if not get_user_model().objects.filter(pk=target).exists():
            raise CMSFailure("NOT_FOUND", 404)
        args["user_id"] = target
        if operation == "audit_study_plans":
            rows = [m.UserStudySettings.objects.filter(user_id=target),
                    m.StudyPlan.objects.filter(user_id=target),
                    m.StudyPlanAvailability.objects.filter(plan__user_id=target),
                    m.StudyPlanScope.objects.filter(plan__user_id=target),
                    m.StudyBlock.objects.filter(plan__user_id=target),
                    m.StudySession.objects.filter(Q(user_id=target) | Q(plan__user_id=target))]
            limit_text(rows[1], ("notes",))
            limit_text(rows[4], ("metadata",))
        else:
            rows = [m.RecommendationFeedback.objects.filter(user_id=target)]
    elif kind == "case":
        if not m.ClinicalCase.objects.filter(pk=target).exists():
            raise CMSFailure("NOT_FOUND", 404)
        args["case_id"] = target
        rows = [m.CaseRevision.objects.filter(case_id=target),
                m.CaseStep.objects.filter(revision__case_id=target),
                m.CaseQuestion.objects.filter(step__revision__case_id=target),
                m.CaseChoice.objects.filter(question__step__revision__case_id=target),
                m.CaseTransition.objects.filter(revision__case_id=target),
                m.CaseScoringDimension.objects.filter(revision__case_id=target),
                m.CaseAttempt.objects.filter(case_id=target),
                m.CaseAttemptEvent.objects.filter(attempt__case_id=target),
                m.CaseAttemptAnswer.objects.filter(attempt__case_id=target)]
        for row, fields in ((rows[1], ("narrative",)), (rows[2], ("prompt", "explanation")),
                            (rows[3], ("text", "feedback")), (rows[7], ("snapshot",))):
            limit_text(row, fields)
    elif kind == "dataset":
        datasets = scoped_datasets(actor).filter(pk=target, is_active=True)
        if not datasets.exists():
            raise CMSFailure("NOT_FOUND", 404)
        records = m.ResearchRecord.objects.filter(dataset_id=target)
        rows = [datasets, records]
        limit_text(datasets, ("raw_text", "raw_document", "ingestion_audit"))
        limit_text(records, ("payload",))
        args["dataset_id"] = target
    else:
        rows = corpus_rows(operation)
    limit_rows(rows)
    try:
        if operation == "verify_brain_receipt":
            from .brain_controlled_publication import MANIFEST_SHA, verify_receipt
            dataset = datasets.filter(ingestion_audit__publication_manifest_sha256=MANIFEST_SHA).first()
            if dataset is None:
                return "NOT_APPLICABLE"
            verify_receipt(dataset)
        else:
            # Explicit registered command names only. Check both JSON and
            # text output through a sink; no exception text leaves this layer.
            call_command(operation, stdout=Discard(), stderr=Discard(), **args)
    except CommandError:
        return "ISSUES_OR_UNAVAILABLE"
    return "PASS"


def run_diagnostic(actor, session_id, data, request_id):
    authorize_diagnostic(actor, data)
    with policy_lock() as policy:
        current_session(session_id, actor)
        authorize_diagnostic(actor, data)
        consume_step_up(session_id, actor, "operations_diagnostic", 1, data)
        started = timezone.now()
        extra = {}
        try:
            with bounded_reads():
                if data["operation"] == "source_impact":
                    extra = execute_source_impact(actor, data["target_id"], data["source_version"])
                    status = "PASS"
                else:
                    status = execute_diagnostic(actor, data["operation"], data["target_id"])
        except DatabaseError:
            raise CMSFailure("DIAGNOSTIC_UNAVAILABLE", 503) from None
        event = AdminAuditEvent.objects.create(
            actor=actor, action="operations.diagnostic",
            outcome="success" if status == "PASS" else "failed",
            target_kind="diagnostic", target_id=data["target_id"] or None,
            target_key=salted_hmac("cms-diagnostic-v1", data["operation"] + ":" + data["case_ref"],
                                   algorithm="sha256").hexdigest(),
            reason="OWNER_OPERATION", request_id=request_id, policy_version=policy.version,
            error_code="" if status == "PASS" else status,
        )
        return {"operation": data["operation"], "scope": CATALOG[data["operation"]][0],
                "status": status, "started_at": started.isoformat(),
                "as_of": timezone.now().isoformat(), "audit_id": event.pk,
                "scientific_or_release_authorization": False, **extra}
