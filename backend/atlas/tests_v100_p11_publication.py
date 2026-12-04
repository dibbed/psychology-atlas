"""Synthetic assessment metadata publication; no protected test material."""
from django.test import TestCase, override_settings
from .models import (
    AssessmentInstrument, AssessmentVersion, AssessmentLanguageForm,
    AssessmentValidationStudy, AssessmentPsychometricEvidence, AssessmentAccess,
    AssessmentRelation, AssessmentSource, Concept,
)
from .tests_v100_p07_publication import PublicationFixture


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AssessmentEditorialPublicationTests(PublicationFixture, TestCase):
    def publish(self, kind, payload):
        state = self.draft(kind, payload)
        self.review(state)
        right = self.rights(state, "assessment")
        if payload.get("language") == "fa":
            self.rights(state, "assessment", "translation")
        plan = self.freeze("assessment", state)
        self.ok(self.act(plan, "approve", proof=True), 201)
        data = self.request_data(plan)
        result = self.ok(self.act(plan, "apply", data, proof=True), 201)
        self.assertEqual(self.ok(self.act(plan, "apply", data))["id"], result["id"])
        return plan, result["effects"][0]["canonical_id"], right

    def test_exact_metadata_context_and_withdrawal(self):
        slug = "p11-synthetic-instrument"
        path = f"/api/assessments/{slug}/"
        self.assertEqual(self.client.get(path).status_code, 404)
        root_plan, instrument, _ = self.publish("assessment-instrument", {
            "slug": slug, "name_en": "Synthetic instrument",
        })
        _, version, _ = self.publish("assessment-version", {
            "instrument": instrument, "key": "synthetic-edition", "label": "Synthetic edition",
            "form_kind": "original", "population": "Synthetic adult sample only",
            "limitations": "Synthetic limitation",
        })
        _, form, _ = self.publish("assessment-language-form", {
            "version": version, "key": "synthetic-fa", "language": "fa",
            "label": "Synthetic form", "form_kind": "translation",
            "authorization_status": "unknown",
        })
        _, study, _ = self.publish("assessment-validation-study", {
            "key": "synthetic-study", "version": version, "language_form": form,
            "source": self.source.pk, "source_note": "Synthetic citation",
            "design": "Synthetic cross-sectional design", "population": "Synthetic adults",
            "sample_context": "Synthetic sample", "sample_size": 24,
            "administration": "Synthetic administration", "informant": "Synthetic self report",
            "method": "Synthetic study method", "limitations": "No real interpretation",
        })
        _, finding, right = self.publish("assessment-psychometric-evidence", {
            "key": "synthetic-finding", "study": study, "measurement_property": "reliability",
            "statistic": "Synthetic coefficient", "method": "Synthetic method", "value_text": "0.70",
            "finding": "Synthetic finding only", "limitations": "Not real evidence",
            "extraction_locator": "Synthetic table",
        })
        _, access, _ = self.publish("assessment-access", {
            "key": "synthetic-access", "version": version, "language_form": form,
            "material_type": "questionnaire", "use": "redistribution",
            "availability": "unknown", "license_status": "unknown",
            "terms": "No permission established", "source": self.source.pk,
            "source_note": "Synthetic rights citation",
        })
        concept = Concept.objects.create(slug="p11-synthetic-concept", name_en="Synthetic concept")
        relation_plan, relation, _ = self.publish("assessment-relation", {
            "key": "synthetic-relation", "version": version, "language_form": form,
            "predicate": "research_measure_of", "concept": concept.pk,
            "claim": "Synthetic claim", "context": "Synthetic context", "limitations": "Synthetic limitations",
        })
        data = self.ok(self.client.get(path))
        v = data["versions"]["results"][0]
        self.assertEqual(v["population"], "Synthetic adult sample only")
        self.assertEqual(v["language_forms"]["results"][0]["authorization_status"], "unknown")
        self.assertEqual(v["access"]["results"][0]["license_status"], "unknown")
        s = v["validation_studies"]["results"][0]
        self.assertEqual(s["sample_size"], 24)
        self.assertEqual(s["findings"]["results"][0]["value_text"], "0.70")
        self.assertEqual(v["relations"]["results"][0]["context"], "Synthetic context")
        self.assertContains(self.client.get("/api/search/", {"q": slug}), slug)
        self.assertContains(self.client.get("/api/concept-map/"), slug)
        self.ok(self.act(relation_plan, "revoke", proof=True), 201)
        self.assertFalse(self.ok(self.client.get(path))["versions"]["results"][0]["relations"]["results"])
        self.assertTrue(AssessmentRelation.objects.get(pk=relation).is_active)
        self.ok(self.post(self.editor, f"governance/rights/{right['id']}/revoke/", {
            "reason": "CORRECTION_REQUIRED",
        }, etag=f'"{right["version"]}"'))
        self.assertFalse(self.ok(self.client.get(path))["versions"]["results"][0]["validation_studies"]["results"][0]["findings"]["results"])
        self.assertEqual(AssessmentPsychometricEvidence.objects.get(pk=finding).value_text, "0.70")
        self.ok(self.act(root_plan, "revoke", proof=True), 201)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertFalse(self.ok(self.client.get("/api/search/", {"q": slug}))["assessments"])
        self.assertNotContains(self.client.get("/api/concept-map/"), slug)
        self.assertTrue(AssessmentInstrument.objects.get(pk=instrument).is_active)
        self.assertTrue(AssessmentVersion.objects.filter(pk=version).exists())
        self.assertTrue(AssessmentLanguageForm.objects.filter(pk=form).exists())
        self.assertTrue(AssessmentValidationStudy.objects.filter(pk=study).exists())
        self.assertTrue(AssessmentAccess.objects.filter(pk=access).exists())
        self.assertTrue(AssessmentSource.objects.filter(instrument_id=instrument).exists())

    def test_no_publication_without_exact_metadata_rights(self):
        state = self.draft("assessment-instrument", {
            "slug": "p11-unlicensed", "name_en": "Synthetic unlicensed instrument",
        })
        self.review(state)
        plan = self.freeze("assessment", state)
        self.code(self.act(plan, "approve"), "PUBLICATION_RIGHTS_REQUIRED", 409)
        self.assertFalse(AssessmentInstrument.objects.exists())
