"""Target-bound password recovery through an independently verified delivery adapter.

Disabled by default. The provider is trusted deployment code, not an operator-
supplied destination. It must prove the current subject's channel and deliver
only to that channel. No provider or raw recovery secret is stored in CMS DTOs.
"""
import re
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import DatabaseError, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.module_loading import import_string
from rest_framework.response import Response

from .cms_models import AccountRecoveryChallenge, AdminAuditEvent
from .cms_policy import CMSFailure, effective_permissions, owners, policy_lock, require
from .cms_privacy import PrivacyParser
from .cms_sessions import consume_step_up, current_session, generation, login_attempt, login_succeeded, revoke_account
from .cms_views import AdminAPIView, AuthAPIView, expected_version, payload, versioned

LIFETIME = timedelta(minutes=10)
CAPABILITY = "cms_user_recovery"


def configured_provider():
    path = getattr(settings, "CMS_ACCOUNT_RECOVERY_PROVIDER", "")
    if not path:
        return None
    try:
        provider = import_string(path)()
        if callable(provider.deliver) and callable(provider.notify_completed):
            return provider
    except Exception:
        # Adapter exceptions may contain private transport details.
        pass
    return None


def identifier(value):
    if type(value) is not str:
        raise CMSFailure("INVALID_INPUT", 400)
    try:
        result = uuid.UUID(value)
    except ValueError:
        raise CMSFailure("INVALID_INPUT", 400) from None
    if str(result) != value or not result.int:
        raise CMSFailure("INVALID_INPUT", 400)
    return result


def issue_request(data):
    if type(data) is not dict or set(data) != {"case_ref", "request_key"}:
        raise CMSFailure("INVALID_INPUT", 400)
    identifier(data["case_ref"])
    identifier(data["request_key"])
    return data


def notice_request(data):
    if type(data) is not dict or set(data) != {"challenge_id"}:
        raise CMSFailure("INVALID_INPUT", 400)
    identifier(data["challenge_id"])
    return data


def target_scope(actor, subject):
    require(actor, "cms_user_view")
    require(actor, CAPABILITY)
    from .cms_privacy_erase import is_user_suppressed
    if (subject.pk == actor.pk or not subject.is_active or not subject.has_usable_password()
            or is_user_suppressed(subject)
            or owners().filter(pk=subject.pk).exists()
            or subject.is_superuser
            or (subject.is_staff and "cms_owner" not in effective_permissions(actor))):
        raise CMSFailure("RECOVERY_TARGET_DENIED")


def subject_for(actor, subject_id):
    require(actor, "cms_user_view")
    require(actor, CAPABILITY)
    subject = get_user_model().objects.select_for_update().filter(pk=subject_id).first()
    if subject is None:
        raise CMSFailure("NOT_FOUND", 404)
    target_scope(actor, subject)
    return subject


def case_digest(case_ref):
    return salted_hmac("cms-recovery-case-v1", case_ref, algorithm="sha256").hexdigest()


def secret_digest(challenge_id, secret, subject):
    return salted_hmac("cms-recovery-token-v1",
        f"{challenge_id}:{secret}:{subject.get_session_auth_hash()}", algorithm="sha256").hexdigest()


def state(row):
    if row.completed_at:
        return "completed" if row.notified_at else "notice_pending"
    if row.expires_at <= timezone.now():
        return "expired"
    return row.delivery_state


def projection(row):
    return {"challenge_id": str(row.pk), "status": state(row), "expires_at": row.expires_at.isoformat(),
            "completed_at": row.completed_at.isoformat() if row.completed_at else None}


def audit(action, row, actor, policy, request_id, outcome="success"):
    AdminAuditEvent.objects.create(actor=actor, target_kind="user", target_id=row.subject_id,
        action="account.recovery_" + action, outcome=outcome, reason="ACCOUNT_RECOVERY",
        target_key=row.case_digest, policy_version=policy.version, request_id=request_id)


def valid_current(row, policy, subject):
    if (row.issued_by_id is None or policy.version != row.policy_version
            or generation(subject.pk) != row.subject_generation
            or row.expires_at <= timezone.now() or row.completed_at is not None):
        return False
    actor = get_user_model().objects.filter(pk=row.issued_by_id).first()
    if actor is None:
        return False
    try:
        target_scope(actor, subject)
    except CMSFailure:
        return False
    return True


def issue(actor, session_id, subject_id, data, expected, request_id):
    data = issue_request(data)
    with policy_lock(expected) as policy:
        current_session(session_id, actor)
        subject = subject_for(actor, subject_id)
        provider = configured_provider()
        if provider is None:
            raise CMSFailure("RECOVERY_UNAVAILABLE", 503)
        previous = AccountRecoveryChallenge.objects.filter(request_key=identifier(data["request_key"])).first()
        if previous:
            if (previous.issued_by_id != actor.pk or previous.subject_id != subject.pk
                    or previous.case_digest != case_digest(data["case_ref"])):
                raise CMSFailure("RECOVERY_REQUEST_CONFLICT", 409)
            return projection(previous), False
        if AccountRecoveryChallenge.objects.filter(subject=subject, completed_at__isnull=True,
                expires_at__gt=timezone.now(), delivery_state__in=("pending", "delivered"),
                subject_generation=generation(subject.pk), policy_version=policy.version).exists():
            raise CMSFailure("RECOVERY_ALREADY_PENDING", 409)
        consume_step_up(session_id, actor, "account_recovery", subject.pk, data)
        challenge_id, token = uuid.uuid4(), secrets.token_urlsafe(32)
        row = AccountRecoveryChallenge.objects.create(id=challenge_id, request_key=identifier(data["request_key"]),
            subject=subject, issued_by=actor, subject_generation=generation(subject.pk), policy_version=policy.version,
            token_digest=secret_digest(challenge_id, token, subject), case_digest=case_digest(data["case_ref"]),
            expires_at=timezone.now() + LIFETIME)
        audit("requested", row, actor, policy, request_id)
    # No external transport call while the global role-policy lock is held.
    # An interrupted or uncertain delivery leaves a pending, non-redeemable challenge.
    delivered = False
    try:
        delivered = provider.deliver(subject.pk, challenge_id, token, row.expires_at) is True
    except Exception:
        pass
    with policy_lock() as policy:
        row = AccountRecoveryChallenge.objects.select_for_update().get(pk=challenge_id)
        subject = get_user_model().objects.select_for_update().get(pk=row.subject_id)
        delivered = delivered and valid_current(row, policy, subject) and constant_time_compare(
            row.token_digest, secret_digest(challenge_id, token, subject))
        row.delivery_state = "delivered" if delivered else "failed"
        if not delivered:
            row.token_digest = ""
        row.save(update_fields=("delivery_state", "token_digest"))
        audit("delivered" if delivered else "delivery_failed", row, actor, policy, request_id,
              "success" if delivered else "failed")
        result = projection(row)
    if not delivered:
        raise CMSFailure("RECOVERY_DELIVERY_FAILED", 503)
    return result, True


def notify_completed(challenge_id, request_id):
    # Transport must be idempotent on challenge_id. A crash or failure leaves
    # a durable notice_pending state that can be retried with fresh MFA.
    try:
        row = AccountRecoveryChallenge.objects.filter(pk=challenge_id, completed_at__isnull=False).first()
        if row is None or row.notified_at is not None:
            return
        provider = configured_provider()
        sent = provider is not None and provider.notify_completed(row.subject_id, row.pk) is True
        with policy_lock() as policy:
            row = AccountRecoveryChallenge.objects.select_for_update().get(pk=challenge_id)
            if row.notified_at is not None:
                return
            if sent:
                row.notified_at = timezone.now()
                row.save(update_fields=("notified_at",))
            audit("notified" if sent else "notice_failed", row, None, policy, request_id,
                  "success" if sent else "failed")
    except Exception:
        # No transport details enter a response or logs. Pending is visible;
        # recovery itself was already committed and must never be repeated.
        return


def redeem(data, ip, request_id):
    if (type(data) is not dict or set(data) != {"challenge_id", "token", "password"}
            or type(data["token"]) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{43}", data["token"])
            or type(data["password"]) is not str or not 1 <= len(data["password"]) <= 1024):
        raise CMSFailure("RECOVERY_INVALID", 400)
    try:
        challenge_id = identifier(data["challenge_id"])
    except CMSFailure:
        raise CMSFailure("RECOVERY_INVALID", 400) from None
    if configured_provider() is None:
        raise CMSFailure("RECOVERY_UNAVAILABLE", 503)
    known = AccountRecoveryChallenge.objects.filter(pk=challenge_id).exists()
    keys = login_attempt("recovery:" + (str(challenge_id) if known else "unknown"), "recovery:" + ip)
    with policy_lock() as policy:
        row = AccountRecoveryChallenge.objects.select_for_update().filter(pk=challenge_id).first()
        if row is None or row.delivery_state != "delivered":
            raise CMSFailure("RECOVERY_INVALID", 400)
        subject = get_user_model().objects.select_for_update().get(pk=row.subject_id)
        if not valid_current(row, policy, subject) or not constant_time_compare(
                row.token_digest, secret_digest(row.pk, data["token"], subject)):
            raise CMSFailure("RECOVERY_INVALID", 400)
        try:
            validate_password(data["password"], subject)
        except ValidationError:
            raise CMSFailure("PASSWORD_REJECTED", 400) from None
        if subject.check_password(data["password"]):
            raise CMSFailure("PASSWORD_REJECTED", 400)
        subject.set_password(data["password"])
        subject.save(update_fields=("password",))
        revoke_account(subject)
        row.completed_at = timezone.now()
        row.token_digest = ""
        row.save(update_fields=("completed_at", "token_digest"))
        audit("completed", row, subject, policy, request_id)
        transaction.on_commit(lambda: notify_completed(challenge_id, request_id))
    try:
        login_succeeded(keys)
    except DatabaseError:
        # The credential change is committed; throttle cleanup must not report it as failed.
        pass
    return {"status": "RECOVERY_COMPLETED"}


class AccountRecoveryView(AdminAPIView):
    capability = CAPABILITY
    parser_classes = (PrivacyParser,)

    def get(self, request, user_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        with policy_lock() as policy:
            subject = subject_for(request.user, user_id)
            row = AccountRecoveryChallenge.objects.filter(subject=subject).order_by("-created_at", "-pk").first()
            return versioned({"available": configured_provider() is not None,
                "expires_in_seconds": int(LIFETIME.total_seconds()),
                "latest": projection(row) if row else None}, policy.version)

    def post(self, request, user_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        result, created = issue(request.user, request.cms_session.pk, user_id,
            payload(request, {"case_ref", "request_key"}), expected_version(request), self.request_id)
        return Response(result, status=201 if created else 200)


class AccountRecoveryNoticeView(AdminAPIView):
    capability = CAPABILITY
    parser_classes = (PrivacyParser,)

    def post(self, request, user_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        data = notice_request(payload(request, {"challenge_id"}))
        with policy_lock(expected_version(request)):
            current_session(request.cms_session.pk, request.user)
            subject_for(request.user, user_id)
            row = AccountRecoveryChallenge.objects.select_for_update().filter(
                pk=identifier(data["challenge_id"]), subject_id=user_id, completed_at__isnull=False).first()
            if row is None:
                raise CMSFailure("NOT_FOUND", 404)
            if row.notified_at is not None:
                return Response(projection(row))
            if configured_provider() is None:
                raise CMSFailure("RECOVERY_UNAVAILABLE", 503)
            consume_step_up(request.cms_session.pk, request.user, "recovery_notice", user_id, data)
        notify_completed(row.pk, self.request_id)
        row.refresh_from_db()
        return Response(projection(row))


class AccountRecoveryRedeemView(AuthAPIView):
    parser_classes = (PrivacyParser,)

    def post(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        return Response(redeem(payload(request, {"challenge_id", "token", "password"}),
            request.META.get("REMOTE_ADDR", ""), self.request_id))
