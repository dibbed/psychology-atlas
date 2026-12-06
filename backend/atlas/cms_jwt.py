"""Public JWT contract preserved, with server-side generation revocation from P00."""
from rest_framework_simplejwt.authentication import JWTAuthentication
from django.utils.translation import gettext_lazy as _
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.utils import get_md5_hash_password
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from .cms_policy import policy_lock
from .cms_sessions import generation


class VersionedJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        # Preserve SimpleJWT's user/password checks, joining generation in the existing user query.
        try:
            user_id = validated_token[api_settings.USER_ID_CLAIM]
        except KeyError as exc:
            raise InvalidToken(_("Token contained no recognizable user identification")) from exc
        try:
            user = self.user_model.objects.select_related(
                "accountsecuritystate",
                "privacy_restore_suppression",
            ).get(**{api_settings.USER_ID_FIELD: user_id})
        except self.user_model.DoesNotExist as exc:
            raise AuthenticationFailed(_("User not found"), code="user_not_found") from exc
        if api_settings.CHECK_USER_IS_ACTIVE and not user.is_active:
            raise AuthenticationFailed(_("User is inactive"), code="user_inactive")
        if api_settings.CHECK_REVOKE_TOKEN and validated_token.get(api_settings.REVOKE_TOKEN_CLAIM) != get_md5_hash_password(user.password):
            raise AuthenticationFailed(_("The user's password has been changed."), code="password_changed")
        state = getattr(user, "accountsecuritystate", None)
        if validated_token.get("security_version", 0) != (state.security_version if state else 0):
            raise InvalidToken("Token has been revoked")
        suppression = getattr(user, "privacy_restore_suppression", None)
        if suppression is not None and suppression.active:
            raise InvalidToken("Account has been erased")
        return user


class VersionedRefreshToken(RefreshToken):
    @classmethod
    def for_user(cls, user):
        with policy_lock():
            from .cms_privacy_erase import is_user_suppressed
            if is_user_suppressed(user):
                raise InvalidToken("Account has been erased")
            token = super().for_user(user)
            token["security_version"] = generation(user.pk)
            return token


class VersionedTokenObtainPairSerializer(TokenObtainPairSerializer):
    token_class = VersionedRefreshToken

    def validate(self, attrs):
        data = super().validate(attrs)
        from .cms_privacy_erase import is_user_suppressed
        if is_user_suppressed(self.user):
            raise AuthenticationFailed(_("User is inactive"), code="user_inactive")
        return data


class VersionedTokenRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        from django.contrib.auth import get_user_model
        with policy_lock():
            token = self.token_class(attrs["refresh"])
            user_id = token.get("user_id")
            if not user_id or not get_user_model().objects.filter(pk=user_id, is_active=True).exists():
                raise InvalidToken("User account is missing or inactive")
            if token.get("security_version", 0) != generation(user_id):
                raise InvalidToken("Token has been revoked")
            from .cms_privacy_models import PrivacyRestoreSuppression
            if user_id and PrivacyRestoreSuppression.objects.filter(subject_id=user_id, active=True).exists():
                raise InvalidToken("Account has been erased")
            return super().validate(attrs)
