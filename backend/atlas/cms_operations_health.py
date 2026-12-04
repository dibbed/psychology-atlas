"""P18 owner-only conservative health reader. No shell, secrets or backup writes."""
from collections import defaultdict
from datetime import timedelta
import re

from django.conf import settings

from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.db.models import Count, F, Max, Min, Q, Sum
from django.utils import timezone
from rest_framework.response import Response

from .cms_case_publication_models import CasePublicationPlan, CasePublicationReceipt
from .cms_job_models import AdminArtifact, AdminJob
from .cms_models import AdminAuditEvent
from .cms_public_cache import graph_generation
from .cms_publication_plan_models import PublicationApproval, PublicationReceipt
from .cms_artifacts import MAX_BYTES
from .cms_incident import IMPORT_KINDS, snapshot as incident_snapshot
from .cms_source_models import SourceHistory, SourcePlan, SourcePlanReceipt, SourceSuccessor
from .cms_policy import CMSFailure, policy_lock, require
from .cms_views import AdminAPIView
from .cms_worker_pulse import observation as worker_observation


_STATES = ("queued", "running", "succeeded", "failed", "cancelled", "reconciling")
_SOURCE_RESULT_SCAN_LIMIT = 200
_SOURCE_RESULT_ID_LIMIT = 64


def _receipt_ids(value):
    # Source Apply touches at most 51 source histories and 50 successor edges.
    # Reject malformed/oversized/duplicate IDs instead of trusting receipt JSON.
    if (type(value) is not list or len(value) > _SOURCE_RESULT_ID_LIMIT
            or any(type(item) is not int or item <= 0 for item in value)
            or len(set(value)) != len(value)):
        return None
    return set(value)


def _sample_source_result_drift():
    # One bounded snapshot of stored receipt results; no private IDs exposed.
    rows = list(SourcePlanReceipt.objects.order_by("-created_at", "-pk").values(
        "plan_id", "result")[:_SOURCE_RESULT_SCAN_LIMIT + 1])
    complete = len(rows) <= _SOURCE_RESULT_SCAN_LIMIT
    rows = rows[:_SOURCE_RESULT_SCAN_LIMIT]
    ids = [row["plan_id"] for row in rows]
    histories, successors = defaultdict(set), defaultdict(set)
    for plan_id, pk in SourceHistory.objects.filter(plan_id__in=ids).values_list("plan_id", "pk"):
        histories[plan_id].add(pk)
    for plan_id, pk in SourceSuccessor.objects.filter(plan_id__in=ids).values_list("plan_id", "pk"):
        successors[plan_id].add(pk)
    history_mismatches = successor_mismatches = 0
    for row in rows:
        result = row["result"] if type(row["result"]) is dict else {}
        history_mismatches += _receipt_ids(result.get("history_ids")) != histories[row["plan_id"]]
        successor_mismatches += _receipt_ids(result.get("successor_ids")) != successors[row["plan_id"]]
    return {
        "sampled_receipts": len(rows),
        "sample_complete": complete,
        "source_receipt_result_history_mismatches": history_mismatches,
        "source_receipt_result_successor_mismatches": successor_mismatches,
    }


class OperationsHealthView(AdminAPIView):
    capability = "cms_owner"

    def get(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        with policy_lock():
            require(request.user, "cms_owner")
            now = timezone.now()
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                if cursor.fetchone()[0] != 1:
                    raise CMSFailure("DATABASE_HEALTH_FAILED", 503)
            migrations = MigrationRecorder.Migration.objects.filter(app="atlas")
            latest = migrations.order_by("-applied", "-pk").values("name", "applied").first()
            jobs = dict(AdminJob.objects.values_list("status").annotate(total=Count("pk")))
            heartbeat = AdminJob.objects.aggregate(latest=Max("heartbeat_at"))["latest"]
            oldest = AdminJob.objects.filter(status="queued").aggregate(oldest=Min("created_at"))["oldest"]
            control = incident_snapshot()
            queued_jobs = AdminJob.objects.filter(status="queued")
            paused_jobs = queued_jobs.filter(kind__in=IMPORT_KINDS) if control["import_paused"] else queued_jobs.none()
            eligible_jobs = queued_jobs.exclude(kind__in=IMPORT_KINDS) if control["import_paused"] else queued_jobs
            ready_jobs = eligible_jobs.filter(available_at__lte=now)
            scheduled_jobs = eligible_jobs.filter(available_at__gt=now)
            oldest_ready = ready_jobs.aggregate(oldest=Min("available_at"))["oldest"]
            next_scheduled = scheduled_jobs.aggregate(next=Min("available_at"))["next"]
            # Both parts of a valid lease are essential. A token-less
            # running job with a future expiry is not safe to resume and must
            # show up in operator triage immediately, without auto-repair.
            missing_running = AdminJob.objects.filter(status="running").filter(
                Q(lease_token__isnull=True) | Q(lease_expires_at__isnull=True)
            ).count()
            expired_running = AdminJob.objects.filter(
                status="running", lease_token__isnull=False,
                lease_expires_at__lt=now,
            ).count()
            # The 10-minute threshold is a triage cue, not an SLA claim.
            threshold = 600
            overdue_ready = ready_jobs.filter(
                available_at__lte=now - timedelta(seconds=threshold),
            ).count()
            queue_signals = []
            if overdue_ready:
                queue_signals.append("ready_queue_overdue")
            if expired_running:
                queue_signals.append("running_lease_expired")
            if missing_running:
                queue_signals.append("running_lease_missing")
            artifacts = AdminArtifact.objects.filter(purged_at__isnull=True)
            bytes_total = artifacts.aggregate(total=Sum("size"))["total"] or 0
            # Structural consistency checks only: neither source rights nor
            # canonical public selectors can be certified by receipt counts.
            applied = CasePublicationPlan.objects.filter(status="applied")
            withdrawn = CasePublicationPlan.objects.filter(status="withdrawn")
            missing_apply = applied.exclude(receipts__event_type="applied").count()
            missing_withdraw = withdrawn.exclude(receipts__event_type="withdrawn").count()
            bad_digests = CasePublicationReceipt.objects.exclude(
                manifest_digest=F("plan__manifest_digest")).count()
            receipt_status = {
                "scope": "case_revision_structural_receipts_only",
                "case_plans_total": CasePublicationPlan.objects.count(),
                "case_plans_applied": applied.count(),
                "case_plans_withdrawn": withdrawn.count(),
                "case_receipts_total": CasePublicationReceipt.objects.count(),
                "case_plans_missing_applied_receipt": missing_apply,
                "case_plans_missing_withdrawn_receipt": missing_withdraw,
                "case_receipt_digest_mismatches": bad_digests,
                "total_observed_mismatches": missing_apply + missing_withdraw + bad_digests,
                "full_publication_integrity_proven": False,
                "repair_available": False,
                "notice": "STRUCTURAL_COUNTS_ONLY_NOT_LIVE_SOURCE_RIGHTS_OR_PUBLIC_ELIGIBILITY",
            }
            # A SourcePlan without receipt is normally an unapplied preview,
            # not evidence of a failed apply. Only contradictory persisted
            # receipt/history presence is counted as structural drift.
            source_receipts = SourcePlanReceipt.objects.all()
            source_histories = SourceHistory.objects.all()
            source_receipts_missing_history = source_receipts.filter(plan__history__isnull=True).count()
            source_histories_missing_receipt = source_histories.filter(plan__receipt__isnull=True).count()
            result_sample = _sample_source_result_drift()
            source_plan_receipts = {
                "scope": "source_plan_receipt_history_and_bounded_result_sample",
                "source_plans_total": SourcePlan.objects.count(),
                "source_plans_without_receipt": SourcePlan.objects.filter(receipt__isnull=True).count(),
                "source_receipts_total": source_receipts.count(),
                "source_histories_total": source_histories.count(),
                "source_receipts_without_history": source_receipts_missing_history,
                "source_histories_without_receipt": source_histories_missing_receipt,
                **result_sample,
                "total_observed_mismatches": (source_receipts_missing_history + source_histories_missing_receipt
                    + result_sample["source_receipt_result_history_mismatches"]
                    + result_sample["source_receipt_result_successor_mismatches"]),
                "full_source_integrity_proven": False,
                "repair_available": False,
                "notice": "STRUCTURAL_AND_BOUNDED_RESULT_IDS_ONLY_NOT_FULL_OR_LIVE_SOURCE_RIGHTS_PROOF",
            }
            # Approval/receipt contradictions, without exposing manifest data or IDs.
            approvals = PublicationApproval.objects.all()
            generic_receipts = PublicationReceipt.objects.all()
            bad_receipts = generic_receipts.filter(
                ~Q(approval__plan_id=F("plan_id")) | ~Q(approval__manifest_digest=F("plan__manifest_digest"))
                | ~Q(approval__outcome="approved")
            ).count()
            bad_withdrawals = approvals.filter(supersedes_receipt__isnull=False).filter(
                ~Q(plan_id=F("supersedes_receipt__plan_id"))
                | ~Q(target=F("supersedes_receipt__approval__target"))
                | ~Q(manifest_digest=F("supersedes_receipt__plan__manifest_digest"))
            ).count()
            latest_audit = AdminAuditEvent.objects.order_by("-pk").values("outcome", "created_at").first()
            sha = getattr(settings, "ATLAS_BUILD_SHA", "")
            build_sha = sha.lower() if isinstance(sha, str) and re.fullmatch(r"[a-fA-F0-9]{40}", sha) else None
            generation = graph_generation()
            if not isinstance(generation, str) or not re.fullmatch(r"[a-f0-9]{32}", generation):
                generation = None
            return Response({
                "incident_control": control,
                "runtime": {
                    "build_sha": build_sha,
                    "build_sha_source": "configured_build_metadata" if build_sha else "unavailable",
                    "build_proven": False,
                    "graph_generation": generation,
                    "graph_generation_source": "database" if generation else "unavailable",
                    "last_audit_outcome": (latest_audit["outcome"] if latest_audit and
                        latest_audit["outcome"] in {"success", "denied", "failed"} else None),
                    "last_audit_at": latest_audit["created_at"] if latest_audit else None,
                },
                "editorial_receipts": {
                    "scope": "generic_publication_structural_counts_only",
                    "receipts": generic_receipts.count(),
                    "withdrawal_decisions": approvals.filter(supersedes_receipt__isnull=False).count(),
                    "receipt_binding_mismatches": bad_receipts,
                    "withdrawal_binding_mismatches": bad_withdrawals,
                    "total_observed_mismatches": bad_receipts + bad_withdrawals,
                    "full_publication_integrity_proven": False,
                },
                "scope": "owner_operational_metadata",
                "as_of": now.isoformat(),
                "database": {
                    "connection": "ok", "vendor": connection.vendor,
                    "atlas_applied_migrations": migrations.count(),
                    "atlas_latest_applied": latest["name"] if latest else None,
                    "migration_state": "applied_only_not_schema_diff",
                },
                "jobs": {
                    "total": sum(jobs.values()),
                    "by_status": {status: jobs.get(status, 0) for status in _STATES},
                    "oldest_queued_at": oldest.isoformat() if oldest else None,
                    # Ready backlog and future scheduled retries are distinct.
                    # Times reflect persisted job metadata, not worker liveness.
                    "queued_paused_count": paused_jobs.count(),
                    "queued_ready_count": ready_jobs.count(),
                    "queued_scheduled_count": scheduled_jobs.count(),
                    "oldest_ready_at": oldest_ready.isoformat() if oldest_ready else None,
                    "next_scheduled_at": next_scheduled.isoformat() if next_scheduled else None,
                    "ready_queue_age_seconds": max(0, int((now - oldest_ready).total_seconds())) if oldest_ready else None,
                    "running_expired_lease_count": expired_running,
                    "running_missing_lease_count": missing_running,
                    "stale_lease_count": expired_running,
                    "worker_liveness_proven": False,
                    "notice": "QUEUE_SNAPSHOT_ONLY_SCHEDULED_RETRY_IS_NOT_READY_BACKLOG",
                },
                "queue_triage": {
                    "scope": "bounded_operational_signals_not_process_liveness",
                    "threshold_seconds": threshold,
                    "ready_count": ready_jobs.count(),
                    "scheduled_future_count": scheduled_jobs.count(),
                    "overdue_ready_count": overdue_ready,
                    "running_expired_lease_count": expired_running,
                    "running_missing_lease_count": missing_running,
                    "signals": queue_signals,
                    "requires_operator_review": bool(queue_signals),
                    "worker_outage_proven": False,
                    "automatic_repair_available": False,
                    "notice": "QUEUE_ANOMALIES_OBSERVED_NO_SLA_OR_OUTAGE_PROOF",
                },
                "worker": {
                    **worker_observation(now),
                    "latest_job_heartbeat": heartbeat.isoformat() if heartbeat else None,
                },
                "artifacts": {
                    "total": AdminArtifact.objects.count(),
                    "unpurged_bytes": bytes_total,
                    "unpurged_count": artifacts.count(),
                    "maximum_single_artifact_bytes": MAX_BYTES,
                    "storage_quota_bytes": None,
                    "quota_state": "NOT_CONFIGURED",
                },
                "publication_receipts": receipt_status,
                "source_plan_receipts": source_plan_receipts,
                "privacy_retention": _privacy_retention_observation(),
                "backup": {
                    "state": "unavailable",
                    "reason": "NO_APPROVED_BACKUP_ADAPTER_CONNECTED_TO_THIS_CMS_ENDPOINT",
                },
                "notice": "READ_ONLY_HEALTH_NO_ENV_SHELL_SQL_EDITOR_OR_RESTORE",
            })


def _privacy_retention_observation():
    from django.conf import settings as django_settings
    from .cms_privacy_models import (
        PrivacyEraseReceipt,
        PrivacyLegalHold,
        PrivacyRestoreSuppression,
    )
    return {
        "scope": "owner_operational_counts_only",
        "active_legal_holds": PrivacyLegalHold.objects.filter(status="active").count(),
        "erase_receipts_total": PrivacyEraseReceipt.objects.count(),
        "active_restore_suppressions": PrivacyRestoreSuppression.objects.filter(active=True).count(),
        "erase_enabled": bool(getattr(django_settings, "CMS_PRIVACY_ERASE_ENABLED", False)),
        "retention_enforcement_enabled": bool(getattr(django_settings, "CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED", False)),
        "retention_legal_hold_approved": False,
        "notice": "OPERATIONAL_COUNTS_ONLY_NOT_LEGAL_RETENTION_APPROVAL",
    }
