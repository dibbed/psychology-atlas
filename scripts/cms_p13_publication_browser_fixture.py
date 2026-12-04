"""Only a new, isolated Learning QA database may be populated."""
import json
import os
from pathlib import Path
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
db = Path(os.environ["SQLITE_PATH"]).resolve()
if (os.environ.get("CMS_QA_PHASE") != "p13-publication"
        or db.name != "cms-journey.sqlite3"
        or db.parent.parent != Path(tempfile.gettempdir()).resolve()
        or not db.parent.name.startswith("atlas-p13-publication-browser-")
        or db.exists()
        or Path(os.environ["CMS_ARTIFACT_ROOT"]).resolve() != db.parent / "private"):
    raise RuntimeError("Only a new, directly owned P13 disposable fixture is allowed")
sys.path.insert(0, str(root / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings
from rest_framework_simplejwt.tokens import RefreshToken
from atlas.tests_v100_p01 import PASSWORD
from atlas.tests_v100_p13_publication import LearningPublicationTests

configured = settings.DATABASES["default"]
if (configured["ENGINE"] != "django.db.backends.sqlite3"
        or Path(configured["NAME"]).resolve() != db
        or settings.CMS_ARTIFACT_ROOT.resolve() != db.parent / "private"
        or settings.CMS_PUBLICATION_TARGET != "isolated-test"):
    raise RuntimeError("Refusing non-disposable configuration")
with override_settings(ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1"]):
    call_command("migrate", interactive=False, verbosity=0)
    if get_user_model().objects.exists():
        raise RuntimeError("Fixture must start empty")
    f = LearningPublicationTests(methodName="test_four_kind_atomic_apply_retry_withdraw_preserves_history_and_no_answer_key")
    f.setUp()
    f.prepare_items()
    users = {}
    for key, user, count in (("owner", f.owner, 1), ("reviewer", f.reviewer, 6), ("applier", f.applier, 2)):
        users[key] = {"username": user.username, "password": PASSWORD,
                      "tokens": [f.backup(user) for _ in range(count)]}
    print(json.dumps({"users": users, "items": {kind: item.pk for kind, item in f.items},
                      "source": f.source.pk, "question": f.question.pk, "answer": f.answer.pk,
                      "daily_answer": f.daily_answer.pk, "practice_answer": f.practice_answer.pk,
                      "learner": str(RefreshToken.for_user(f.normal).access_token)}))
