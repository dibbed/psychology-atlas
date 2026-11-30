"""Disposable P10 publication, evidence, and ancestry integration."""
from unittest.mock import patch

from django.test import TestCase, override_settings
from .cms_policy import CMSFailure
from .models import BrainAnatomicalEntity, BrainHierarchyLink, BrainAnatomicalEntitySource, SourceReference
from .tests_v100_p07_publication import PublicationFixture


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class BrainPublicationTests(PublicationFixture, TestCase):
    def approve(self, state):
        self.review(state)
        self.rights(state, "brain")
        plan = self.freeze("brain", state)
        self.ok(self.act(plan, "approve", proof=True), 201)
        return plan

    def publish(self, state):
        plan = self.approve(state)
        data = self.request_data(plan)
        result = self.ok(self.act(plan, "apply", data, proof=True), 201)
        self.assertEqual(self.ok(self.act(plan, "apply", data))["id"], result["id"])
        state.refresh_from_db()
        return plan, result["effects"][0]["canonical_id"]

    def anatomy(self, slug):
        return self.draft("brain-anatomical-entity", {"slug": slug, "name_en": slug,
                    "kind": "region", "laterality": "bilateral"})

    def assert_visible(self, slug, visible):
        self.assertEqual(self.client.get(f"/api/brain-anatomy/{slug}/").status_code, 200 if visible else 404)
        search = self.ok(self.client.get("/api/search/", {"q": slug}))
        self.assertEqual(slug in {row["slug"] for row in search["brain_entities"]}, visible)
        for endpoint in ("/api/concept-map/", f"/api/brain-anatomy/?q={slug}"):
            response = self.client.get(endpoint)
            if visible:
                self.assertContains(response, slug)
            else:
                self.assertNotContains(response, slug)

    def test_create_reparent_and_parent_withdrawal(self):
        parent = self.anatomy("synthetic-p10-parent")
        self.assert_visible("synthetic-p10-parent", False)
        plan = self.approve(parent)
        data = self.request_data(plan)
        self.step_up(self.editor, self.owner, "publication_apply", plan["id"], data)
        from .cms_editorial_publication import apply_publication
        from uuid import uuid4
        with patch("atlas.cms_editorial_publication._audit", side_effect=CMSFailure("TEST_ATOMIC_ROLLBACK", 503)):
            with self.assertRaises(CMSFailure) as error:
                apply_publication(self.owner.pk, self.editor.session["cms_session_id"], plan["id"], data, uuid4())
        self.assertEqual(error.exception.detail["code"], "TEST_ATOMIC_ROLLBACK")
        self.assertFalse(BrainAnatomicalEntity.objects.exists())
        self.assertFalse(BrainAnatomicalEntitySource.objects.exists())
        parent_id = self.ok(self.act(plan, "apply", data), 201)["effects"][0]["canonical_id"]
        parent.refresh_from_db()
        self.assertEqual(BrainAnatomicalEntity.objects.get(pk=parent_id).review_status, "reviewed")
        self.assertEqual(BrainAnatomicalEntitySource.objects.get(entity_id=parent_id).source_id, self.source.pk)
        self.assert_visible("synthetic-p10-parent", True)
        child = BrainAnatomicalEntity.objects.create(slug="synthetic-p10-child", name_en="Synthetic child",
            kind="region", laterality="bilateral")
        BrainAnatomicalEntitySource.objects.create(entity=child, source=self.source)
        child.review_status = "reviewed"
        child.save(update_fields=["review_status"])
        link = self.draft("brain-hierarchy-link", {"child": child.pk, "parent": parent_id, "source_version": "synthetic-v1"})
        _, link_id = self.publish(link)
        self.assertEqual(BrainHierarchyLink.objects.get(pk=link_id).review_status, "reviewed")
        self.assert_visible(child.slug, True)
        self.ok(self.act(plan, "revoke", proof=True), 201)
        self.assert_visible("synthetic-p10-parent", False)
        self.assert_visible(child.slug, False)
        self.assertTrue(BrainHierarchyLink.objects.get(pk=link_id).is_active)
        self.assertTrue(BrainAnatomicalEntity.objects.get(pk=parent_id).is_active)
        other = BrainAnatomicalEntity.objects.create(slug="synthetic-p10-other", name_en="Synthetic other",
            kind="region", laterality="bilateral")
        BrainAnatomicalEntitySource.objects.create(entity=other, source=self.source)
        other.review_status = "reviewed"
        other.save(update_fields=["review_status"])
        from .cms_content import propose
        from uuid import uuid4
        link.refresh_from_db()
        self.ok(self.post(self.editor, f"reviews/{link.kind}/{link.pk}/reopen/", etag=f'"{link.version}"'))
        link.refresh_from_db()
        link = propose(self.owner.pk, self.editor.session["cms_session_id"], link.kind, str(link.pk),
            {"parent": other.pk}, link.version, link.canonical_digest, "CONTENT_UPDATE", uuid4())
        _, moved = self.publish(link)
        self.assertEqual(moved, link_id)
        self.assertEqual(BrainHierarchyLink.objects.get(pk=moved).parent_id, other.pk)
        self.assert_visible(child.slug, True)

    def test_direct_source_must_be_in_approved_evidence(self):
        parent = BrainAnatomicalEntity.objects.create(slug="synthetic-p10-alias-owner", name_en="Synthetic owner",
            kind="region", laterality="bilateral")
        other = SourceReference.objects.create(title="Synthetic other document", citation="Fixture only",
            url="https://example.invalid/other", verification_status="source_checked")
        state = self.draft("brain-anatomical-alias", {"entity": parent.pk, "text": "Other alias", "language": "en",
            "alias_type": "alternative", "source": other.pk, "source_note": "Synthetic locator"})
        self.review(state)
        self.rights(state, "brain")
        self.rights(state, "brain", "text")
        plan = self.freeze("brain", state)
        self.code(self.act(plan, "approve"), "BRAIN_SOURCE_REVIEW_REQUIRED", 409)
