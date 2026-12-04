"""Isolated P08 publication acceptance; synthetic evidence is never production data."""
from django.test import TestCase, override_settings

from .cms_source_models import SourceState
from .models import (
    Category, Concept, Disorder, Technique, TechniqueConcept, TechniqueConceptSource,
    Therapy, TherapyBookmark, TherapyDisorder,
    TherapyDisorderSource, TherapyFamily, TherapyNote,
)
from .tests_v100_p07_publication import PublicationFixture


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TherapyPublicationTests(PublicationFixture, TestCase):
    def test_p08_exact_release_and_source_withdrawal(self):
        family = TherapyFamily.objects.create(slug="synthetic-family", name_en="Synthetic family")
        therapy = Therapy.objects.create(family=family, slug="synthetic-therapy", name_en="Synthetic therapy")
        other = Therapy.objects.create(family=family, slug="synthetic-other", name_en="Synthetic other")
        category = Category.objects.create(slug="synthetic-category", name_en="Synthetic category")
        disorder = Disorder.objects.create(category=category, slug="synthetic-disorder", name_en="Synthetic disorder")
        link = TherapyDisorder.objects.create(therapy=therapy, disorder=disorder)
        TherapyDisorderSource.objects.create(relationship=link, source=self.source)
        bookmark = TherapyBookmark.objects.create(user=self.owner, therapy=therapy)
        note = TherapyNote.objects.create(user=self.owner, therapy=therapy, body="Private synthetic note")
        technique = self.draft("technique", {"slug": "synthetic-p08-technique", "name_en": "Synthetic P08 technique",
                                            "limitations": "Synthetic limitation only"})
        relation = self.draft("therapy-disorder", {
            "therapy": therapy.pk, "disorder": disorder.pk, "clinical_role": "research_context",
            "evidence_basis": "insufficient", "evidence_note": "Synthetic limitation only",
        }, canonical=link)
        for state in (technique, relation):
            self.review(state)
            self.rights(state, "therapy")
            self.rights(state, "therapy", "text")
        plan = self.freeze("therapy", technique, relation)
        self.assertEqual(self.client.get("/api/techniques/synthetic-p08-technique/").status_code, 404)
        self.assertNotContains(self.client.get("/api/therapies/synthetic-therapy/"), "Synthetic limitation only")
        self.ok(self.act(plan, "approve", proof=True), 201)
        apply = self.request_data(plan)
        receipt = self.ok(self.act(plan, "apply", apply, proof=True), 201)
        self.assertEqual(self.ok(self.act(plan, "apply", apply))["id"], receipt["id"])
        self.assertEqual(len(receipt["effects"]), 2)
        link.refresh_from_db()
        self.assertEqual(link.review_status, "reviewed")
        self.assertEqual(Technique.objects.get(slug="synthetic-p08-technique").review_status, "reviewed")
        detail = self.ok(self.client.get("/api/therapies/synthetic-therapy/"))
        row = detail["disorders"][0]
        self.assertEqual(row["clinical_role"], "research_context")
        self.assertEqual(row["evidence_basis"], "insufficient")
        self.assertEqual(row["evidence_note"], "Synthetic limitation only")
        self.assertEqual(row["sources"][0]["id"], self.source.pk)
        compare = self.ok(self.client.get("/api/therapies/compare/?slugs=synthetic-therapy,synthetic-other"))
        self.assertEqual(compare["items"][0]["disorders"][0], row)
        self.assertContains(self.client.get("/api/techniques/synthetic-p08-technique/"), "Synthetic limitation only")
        self.assertContains(self.client.get("/api/search/?q=synthetic-p08-technique"), "synthetic-p08-technique")
        self.assertContains(self.client.get("/api/concept-map/"), "therapy_disorder_research_context")
        self.assertContains(self.client.get("/api/disorders/synthetic-disorder/"), "synthetic-therapy")

        # Change only the disposable source lifecycle, not its raw bibliography.
        SourceState.objects.create(source_pk=self.source.pk, archived=True, version=1)
        self.assertEqual(self.client.get("/api/techniques/synthetic-p08-technique/").status_code, 404)
        self.assertFalse(self.ok(self.client.get("/api/search/?q=synthetic-p08-technique"))["techniques"])
        self.assertFalse(self.ok(self.client.get("/api/therapies/synthetic-therapy/"))["disorders"])
        self.assertFalse(self.ok(self.client.get("/api/therapies/compare/?slugs=synthetic-therapy,synthetic-other"))["items"][0]["disorders"])
        self.assertNotContains(self.client.get("/api/concept-map/"), "therapy_disorder_research_context")
        self.assertNotContains(self.client.get("/api/disorders/synthetic-disorder/"), "synthetic-therapy")
        self.assertTrue(TherapyBookmark.objects.filter(pk=bookmark.pk).exists())
        self.assertEqual(TherapyNote.objects.get(pk=note.pk).body, "Private synthetic note")
        self.assertTrue(TherapyDisorder.objects.filter(pk=link.pk).exists())

    def test_reverse_concept_reader_and_source_link_rights(self):
        concept = Concept.objects.create(slug="synthetic-p08-concept", name_en="Synthetic concept")
        technique = Technique.objects.create(slug="synthetic-p08-reverse", name_en="Synthetic technique")
        link = TechniqueConcept.objects.create(technique=technique, concept=concept, relationship_type="targets")
        source_link = TechniqueConceptSource.objects.create(relationship=link, source=self.source)
        state = self.draft("technique-concept-source", {"relationship": link.pk, "source": self.source.pk},
                           canonical=source_link)
        self.review(state)
        right = self.rights(state, "therapy")
        plan = self.freeze("therapy", state)
        self.ok(self.act(plan, "approve", proof=True), 201)
        self.ok(self.act(plan, "apply", proof=True), 201)
        detail = self.ok(self.client.get("/api/concepts/synthetic-p08-concept/"))
        self.assertEqual(detail["techniques"][0]["sources"][0]["id"], self.source.pk)
        self.ok(self.post(self.editor, f"governance/rights/{right['id']}/revoke/", {
            "reason": "CORRECTION_REQUIRED",
        }, etag=f'"{right["version"]}"'))
        self.assertFalse(self.ok(self.client.get("/api/concepts/synthetic-p08-concept/"))["techniques"][0]["sources"])
        self.assertFalse(self.ok(self.client.get("/api/techniques/synthetic-p08-reverse/"))["concepts"][0]["sources"])
        state = self.draft("technique-concept", {"technique": technique.pk, "concept": concept.pk,
                                               "relationship_type": "targets"}, canonical=link)
        self.review(state)
        right = self.rights(state, "therapy")
        plan = self.freeze("therapy", state)
        self.ok(self.act(plan, "approve", proof=True), 201)
        self.ok(self.act(plan, "apply", proof=True), 201)
        self.assertContains(self.client.get("/api/concepts/synthetic-p08-concept/"), "synthetic-p08-reverse")
        self.ok(self.post(self.editor, f"governance/rights/{right['id']}/revoke/", {
            "reason": "CORRECTION_REQUIRED",
        }, etag=f'"{right["version"]}"'))
        self.assertFalse(self.ok(self.client.get("/api/concepts/synthetic-p08-concept/"))["techniques"])
        self.assertFalse(self.ok(self.client.get("/api/techniques/synthetic-p08-reverse/"))["concepts"])
        self.assertNotContains(self.client.get("/api/concept-map/"), "technique_concept_targets")
