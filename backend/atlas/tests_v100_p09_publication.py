"""Synthetic P09 versioned publication and public reader acceptance."""
from django.test import TestCase, override_settings

from .models import (Psychologist, PsychologistTheory, ResearchDataset, ResearchRecord, Theory,
                     TimelineEvent, TimelinePsychologist)
from .tests_v100_p01 import BASE
from .tests_v100_p07_publication import PublicationFixture


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class HistoryPublicationTests(PublicationFixture, TestCase):
    def publish(self, state, expected_action="create"):
        self.review(state)
        self.rights(state, "history")
        plan = self.freeze("history", state)
        self.assertEqual(plan["actions"][0]["action"], expected_action)
        self.ok(self.act(plan, "approve", proof=True), 201)
        request = self.request_data(plan)
        receipt = self.ok(self.act(plan, "apply", request, proof=True), 201)
        self.assertEqual(self.ok(self.act(plan, "apply", request))["id"], receipt["id"])
        state.refresh_from_db()
        return receipt["effects"][0]["canonical_id"]

    def test_timeline_precision_direction_archive_and_restore(self):
        person = Psychologist.objects.create(slug="p09-release-person", name_en="Synthetic person")
        theory = Theory.objects.create(slug="p09-release-theory", name_en="Synthetic theory")
        relation = self.draft("psychologist-theory", {
            "psychologist": person.pk, "theory": theory.pk, "relationship_type": "proposed",
        })
        relation_id = self.publish(relation)
        self.assertEqual(PsychologistTheory.objects.get(pk=relation_id).review_status, "reviewed")
        self.assertContains(self.client.get("/api/psychologists/p09-release-person/"), "proposed")
        self.assertContains(self.client.get("/api/concept-map/"), "psychologist_theory_proposed")
        event = self.draft("timeline-event", {
            "slug": "p09-release-year", "title_en": "Synthetic timeline year",
            "date_precision": "year", "year_start": 1950, "event_type": "publication",
        })
        self.assertEqual(self.client.get("/api/timeline/p09-release-year/").status_code, 404)
        event_id = self.publish(event)
        obj = TimelineEvent.objects.get(pk=event_id)
        self.assertEqual(obj.date_precision, "year")
        self.assertIsNone(obj.exact_date)
        self.assertEqual(obj.review_status, "reviewed")
        self.assertContains(self.client.get("/api/search/?q=p09-release-year"), obj.slug)
        self.assertContains(self.client.get("/api/concept-map/"), obj.slug)
        link = self.draft("timeline-psychologist", {
            "event": event_id, "psychologist": person.pk, "role": "related",
        })
        link_id = self.publish(link)
        self.assertContains(self.client.get("/api/timeline/?psychologist=p09-release-person"), obj.slug)
        self.assertContains(self.client.get("/api/psychologists/p09-release-person/"), obj.slug)
        self.ok(self.post(self.editor, f"content/{link.kind}/{link.pk}/archive/", etag=f'"{link.version}"'))
        link.refresh_from_db()
        self.assertContains(self.client.get("/api/timeline/?psychologist=p09-release-person"), obj.slug)
        self.assertEqual(self.publish(link, "archive"), link_id)
        self.assertNotContains(self.client.get("/api/timeline/?psychologist=p09-release-person"), obj.slug)
        self.assertNotContains(self.client.get("/api/psychologists/p09-release-person/"), obj.slug)
        self.assertEqual(self.ok(self.client.get("/api/timeline/p09-release-year/"))["psychologist_count"], 0)
        self.assertTrue(TimelinePsychologist.objects.filter(pk=link_id).exists())
        self.ok(self.post(self.editor, f"reviews/{link.kind}/{link.pk}/reopen/", etag=f'"{link.version}"'))
        link.refresh_from_db()
        self.assertEqual(self.publish(link, "restore"), link_id)
        self.assertContains(self.client.get("/api/timeline/?psychologist=p09-release-person"), obj.slug)
        self.assertEqual(TimelineEvent.objects.get(pk=event_id).year_start, 1950)
        dataset = ResearchDataset.objects.create(
            key="p09-disposable-lineage", source_sha256="b" * 64,
            source_filename="synthetic.invalid.json", raw_document={"raw": "private source"},
        )
        record = ResearchRecord.objects.create(dataset=dataset, section="timeline_events", external_id="synthetic",
            promoted_model="atlas.timelineevent", promoted_pk=event_id, payload={"private": "unchanged"})
        before = ResearchRecord.objects.filter(pk=record.pk).values().get()
        provenance = BASE + f"content/{event.kind}/{event.pk}/provenance/"
        self.assertEqual(self.ok(self.editor.get(provenance))["origin"]["status"], "linked")
        self.ok(self.post(self.editor, f"content/{event.kind}/{event.pk}/archive/", etag=f'"{event.version}"'))
        event.refresh_from_db()
        self.assertEqual(self.publish(event, "archive"), event_id)
        self.assertEqual(self.client.get("/api/timeline/p09-release-year/").status_code, 404)
        self.assertNotContains(self.client.get("/api/concept-map/"), obj.slug)
        self.assertEqual(ResearchRecord.objects.filter(pk=record.pk).values().get(), before)
        self.assertEqual(self.ok(self.editor.get(provenance))["origin"]["records"][0]["record_id"], record.pk)
        self.assertEqual(ResearchDataset.objects.get(pk=dataset.pk).raw_document, {"raw": "private source"})

    def test_revoked_active_attribution_is_hidden_in_both_directions_and_counts(self):
        person = Psychologist.objects.create(slug="p09-revoked-person", name_en="Synthetic person")
        theory = Theory.objects.create(slug="p09-revoked-theory", name_en="Synthetic theory")
        relation = self.draft("psychologist-theory", {
            "psychologist": person.pk, "theory": theory.pk, "relationship_type": "proposed",
        })
        self.review(relation)
        right = self.rights(relation, "history")
        plan = self.freeze("history", relation)
        self.ok(self.act(plan, "approve", proof=True), 201)
        receipt = self.ok(self.act(plan, "apply", proof=True), 201)
        self.assertEqual(self.ok(self.client.get("/api/psychologists/p09-revoked-person/"))["theory_count"], 1)
        self.assertContains(self.client.get("/api/theories/?psychologist=p09-revoked-person"), theory.slug)
        self.ok(self.post(self.editor, f"governance/rights/{right['id']}/revoke/", {
            "reason": "CORRECTION_REQUIRED",
        }, etag=f'"{right["version"]}"'))
        self.assertTrue(PsychologistTheory.objects.get(pk=receipt["effects"][0]["canonical_id"]).is_active)
        detail = self.ok(self.client.get("/api/psychologists/p09-revoked-person/"))
        self.assertEqual(detail["theory_count"], 0)
        self.assertFalse(detail["theories"])
        reverse = self.ok(self.client.get("/api/theories/p09-revoked-theory/"))
        self.assertEqual(reverse["psychologist_count"], 0)
        self.assertFalse(reverse["psychologists"])
        self.assertNotContains(self.client.get("/api/theories/?psychologist=p09-revoked-person"), theory.slug)
        self.assertNotContains(self.client.get("/api/concept-map/"), "psychologist_theory_proposed")

    def test_revoke_alias_never_matches_public_search_or_catalog(self):
        person = Psychologist.objects.create(slug="p09-alias-person", name_en="Synthetic person")
        alias = self.draft("psychologist-alias", {
            "psychologist": person.pk, "text": "p09-private-alias-marker", "language": "en",
        })
        self.review(alias)
        right = self.rights(alias, "history")
        plan = self.freeze("history", alias)
        self.ok(self.act(plan, "approve", proof=True), 201)
        self.ok(self.act(plan, "apply", proof=True), 201)
        self.assertContains(self.client.get("/api/search/?q=p09-private-alias-marker"), person.slug)
        self.assertContains(self.client.get("/api/psychologists/?q=p09-private-alias-marker"), person.slug)
        self.ok(self.post(self.editor, f"governance/rights/{right['id']}/revoke/", {
            "reason": "CORRECTION_REQUIRED",
        }, etag=f'"{right["version"]}"'))
        self.assertNotContains(self.client.get("/api/psychologists/p09-alias-person/"), "p09-private-alias-marker")
        self.assertNotContains(self.client.get("/api/search/?q=p09-private-alias-marker"), person.slug)
        self.assertNotContains(self.client.get("/api/psychologists/?q=p09-private-alias-marker"), person.slug)
