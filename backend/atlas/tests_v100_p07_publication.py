"""Real P07 approval and publication journeys with disposable scientific/rights fixtures."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
from unittest.mock import patch

from django.db import close_old_connections, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from .cms_content import canonical_snapshot, dependencies, digest
from .cms_content_models import ContentRevision, ContentState
from .cms_governance import REVISION_RIGHTS_TYPES, resource_binding
from .cms_policy import CMSFailure
from .cms_publication_plan_models import PublicationApproval, PublicationReceipt
from .cms_review import latest_tasks
from .cms_review_models import ReviewPolicy
from .models import Category, Concept, ConceptRelationship, DSMCorpus, DSMRecord, Disorder, SourceReference
from .tests_v100_p01 import BASE, SecurityFixture


class PublicationFixture(SecurityFixture):
    def setUp(self):
        super().setUp()
        # TransactionTestCase flush removes migration-seeded singleton rows.
        ReviewPolicy.objects.get_or_create(pk=1)
        self.editor = self.sign_in(self.owner)
        self.source = SourceReference.objects.create(
            title="Isolated publication test document", citation="Synthetic test evidence",
            url="https://example.invalid/atlas-publication-test", verification_status="source_checked",
        )

    def ok(self, response, status=200):
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def draft(self, kind, payload, canonical=None):
        if canonical is None:
            self.ok(self.post(self.editor, f"content/{kind}/", {"payload": payload}), 201)
            return ContentState.objects.get(kind=kind)
        base = digest(canonical_snapshot(kind, canonical))
        state = ContentState.objects.create(kind=kind, canonical_pk=canonical.pk, canonical_digest=base, version=1)
        state.current_revision = ContentRevision.objects.create(
            state=state, sequence=1, base_version=0, base_digest=base, payload=payload,
            payload_digest=digest(payload), dependency_digest=dependencies(kind, canonical, payload),
            status="draft", actor=self.owner, schema_version=2,
        )
        state.save(update_fields=["current_revision"])
        return state

    def review(self, state, locator="Synthetic review location", *, reviewer=None, client=None):
        reviewer = reviewer or self.owner
        client = client or self.editor
        prefix = f"reviews/{state.kind}/{state.pk}/"
        payload = state.current_revision.payload
        self.ok(self.post(self.editor, prefix + "submit/", {"evidence": [{
            "source_id": self.source.pk, "locator": locator, "fields": list(payload),
        }]}, etag=f'"{state.version}"'))
        for review_type, reason in (("source", "SOURCE_VERIFIED"), ("scientific", "SCIENCE_VERIFIED")):
            state.refresh_from_db()
            task = next(task for task in latest_tasks(state) if task.review_type == review_type)
            self.ok(self.post(self.editor, prefix + "assign/", {"task_id": task.pk,
                "task_version": task.version, "reviewer_id": reviewer.pk}, etag=f'"{state.version}"'))
            state.refresh_from_db()
            task.refresh_from_db()
            self.ok(self.post(client, prefix + "decide/", {"task_id": task.pk,
                "task_version": task.version, "outcome": "approve", "reason": reason, "fields": [],
                "self_review_ack": True}, etag=f'"{state.version}"'))
        state.refresh_from_db()

    def rights(self, state, domain, material="metadata", public_access="public", *, reviewer=None, client=None):
        reviewer = reviewer or self.owner
        client = client or self.editor
        resource_type = REVISION_RIGHTS_TYPES[domain]
        revision_id = state.current_revision_id
        binding = resource_binding(resource_type, revision_id)
        evidence = [{"source_id": self.source.pk, "locator": "Isolated test rights checkpoint"}]
        date = timezone.localdate().isoformat()
        result = self.ok(self.post(self.editor, "governance/rights/", {
            "resource_type": resource_type, "resource_id": revision_id,
            "resource_version": binding["resource_version"], "evidence": evidence, "reason": "CORRECTION_REQUIRED",
            "material": material, "intended_use": "public_display", "status": "allowed",
            "rightsholder": "Synthetic fixture holder", "holder_identification": "Test only",
            "holder_evidence": evidence, "public_access": public_access, "reviewed_on": date,
            "effective_on": date, "limitations": "Disposable fixture only",
        }), 201)["record"]
        url = f"governance/rights/{result['id']}/"
        assigned = self.ok(self.post(client, url + "assign/", {"reviewer_id": reviewer.pk},
                                     etag=f'"{result["version"]}"'))["record"]
        return self.ok(self.post(client, url + "decide/", {
            "outcome": "approve", "reason": "RIGHTS_SCOPE_VERIFIED", "self_review_ack": True,
        }, etag=f'"{assigned["version"]}"'))["record"]

    def freeze(self, domain, *states):
        inventory = self.ok(self.editor.get(BASE + f"publication/preflight/?domain={domain}"))
        ids = {str(state.pk) for state in states}
        entries = [{"kind": row["kind"], "resource_id": row["resource_id"], "expected_digest": row["proposal_digest"]}
                   for row in inventory["results"] if row["resource_id"] in ids]
        self.assertEqual(len(entries), len(states))
        selection = self.ok(self.post(self.editor, "publication/selections/", {
            "domain": domain, "request_key": str(uuid4()), "entries": entries,
        }), 201)
        dossier = self.ok(self.post(self.editor, f"publication/selections/{selection['id']}/prepare/", {
            "request_key": str(uuid4()), "selection_digest": selection["selection_digest"],
        }), 201)
        path = f"publication/preparations/{dossier['id']}/"
        dry = self.ok(self.editor.get(BASE + path + "dry-run/"))
        return self.ok(self.post(self.editor, path + "freeze/", {
            "request_key": str(uuid4()), "dossier_digest": dossier["dossier_digest"],
            "manifest_digest": dry["manifest_digest"],
        }), 201)

    def request_data(self, plan, **changes):
        return {"manifest_digest": plan["manifest_digest"], "target": "isolated-test",
                "request_key": str(uuid4()), **changes}

    def act(self, plan, action, data=None, *, proof=False, client=None, user=None):
        client = client or self.editor
        data = data or self.request_data(plan)
        if proof:
            self.step_up(client, user or self.owner, f"publication_{action}", plan["id"], data)
        return self.post(client, f"publication/plans/{plan['id']}/release/{action}/", data)


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class EditorialPublicationTests(PublicationFixture, TestCase):
    def test_core_approval_apply_atomic_audit_recovery_and_revoke(self):
        state = self.draft("concept", {"slug": "synthetic-publication", "name_en": "Synthetic publication concept",
                                      "simple_definition": "A wholly synthetic definition"})
        self.review(state)
        plan = self.freeze("core", state)
        self.code(self.act(plan, "approve"), "PUBLICATION_RIGHTS_REQUIRED", 409)
        self.rights(state, "core")
        text_right = self.rights(state, "core", "text")
        self.code(self.act(plan, "approve", self.request_data(plan, target="different-target")),
                  "PUBLICATION_TARGET_MISMATCH", 409)
        self.code(self.act(plan, "approve"), "STEP_UP_REQUIRED")
        approve = self.request_data(plan)
        self.ok(self.act(plan, "approve", approve, proof=True), 201)
        self.assertTrue(self.ok(self.act(plan, "approve", approve))["recovered"])
        self.assertEqual(PublicationApproval.objects.count(), 1)
        self.assertFalse(Concept.objects.filter(slug="synthetic-publication").exists())

        apply = self.request_data(plan)
        self.step_up(self.editor, self.owner, "publication_apply", plan["id"], apply)
        with patch("atlas.cms_editorial_publication._audit", side_effect=CMSFailure("TEST_ATOMIC_ROLLBACK", 503)):
            self.code(self.act(plan, "apply", apply), "TEST_ATOMIC_ROLLBACK", 503)
        self.assertFalse(Concept.objects.filter(slug="synthetic-publication").exists())
        self.assertFalse(PublicationReceipt.objects.exists())
        result = self.ok(self.act(plan, "apply", apply), 201)
        self.assertEqual(self.ok(self.act(plan, "apply", apply))["id"], result["id"])
        self.assertEqual(PublicationReceipt.objects.count(), 1)
        self.assertEqual(self.client.get("/api/concepts/synthetic-publication/").status_code, 200)
        self.assertEqual([row["slug"] for row in self.ok(self.client.get("/api/search/?q=synthetic-publication"))["concepts"]],
                         ["synthetic-publication"])
        self.assertContains(self.client.get("/api/concept-map/"), "synthetic-publication")
        self.ok(self.post(self.editor, f"governance/rights/{text_right['id']}/revoke/", {
            "reason": "CORRECTION_REQUIRED",
        }, etag=f'"{text_right["version"]}"'))
        self.assertEqual(self.client.get("/api/concepts/synthetic-publication/").status_code, 404)
        self.assertFalse(self.ok(self.client.get("/api/search/?q=synthetic-publication"))["concepts"])
        self.assertNotContains(self.client.get("/api/concept-map/"), "synthetic-publication")
        self.ok(self.act(plan, "revoke", proof=True), 201)
        self.assertEqual(self.client.get("/api/concepts/synthetic-publication/").status_code, 404)
        self.assertTrue(Concept.objects.filter(slug="synthetic-publication").exists())

    def test_core_relationship_archive_and_reinstatement_keep_canonical_identity(self):
        anchor = Concept.objects.create(slug="release-relation-anchor", name_en="Release relation anchor")
        target = Concept.objects.create(slug="release-relation-target", name_en="Release relation target")
        state = self.draft("concept-relationship", {"source_concept": anchor.pk, "target_concept": target.pk,
                                                   "relationship_type": "contrasts"})

        def publish(expected_action):
            self.review(state)
            self.rights(state, "core")
            plan = self.freeze("core", state)
            self.assertEqual(plan["actions"][0]["action"], expected_action)
            self.ok(self.act(plan, "approve", proof=True), 201)
            result = self.ok(self.act(plan, "apply", proof=True), 201)
            state.refresh_from_db()
            return result["effects"][0]["canonical_id"]

        def graph_edges():
            graph = self.ok(self.client.get("/api/concept-map/"))
            nodes = {node["id"] for node in graph["nodes"] if node["slug"] in (anchor.slug, target.slug)}
            return [edge for edge in graph["edges"] if {edge["source"], edge["target"]} == nodes]

        self.assertFalse(graph_edges())
        relation_id = publish("create")
        self.assertTrue(graph_edges())
        self.ok(self.post(self.editor, f"content/{state.kind}/{state.pk}/archive/", etag=f'"{state.version}"'))
        state.refresh_from_db()
        self.assertTrue(graph_edges())
        self.assertEqual(publish("archive"), relation_id)
        self.assertFalse(graph_edges())
        self.ok(self.post(self.editor, f"reviews/{state.kind}/{state.pk}/reopen/", etag=f'"{state.version}"'))
        state.refresh_from_db()
        self.assertEqual(publish("restore"), relation_id)
        self.assertTrue(graph_edges())
        self.assertEqual(ConceptRelationship.objects.filter(pk=relation_id).count(), 1)
        self.assertEqual(PublicationReceipt.objects.count(), 3)

    def test_dsm_activation_swaps_exact_version_without_exposing_raw(self):
        old = DSMCorpus.objects.create(key="old-synthetic", title="Synthetic previous version", is_active=True)
        category = Category.objects.create(slug="synthetic-stage-category", name_en="Synthetic category")
        disorder = Disorder.objects.create(slug="synthetic-stage-disorder", name_en="Synthetic disorder", category=category)
        DSMRecord.objects.create(corpus=old, master_id="P07-OLD", name_en="Synthetic old record",
                                 linked_disorder=disorder, search_text="older-only-marker")
        new = DSMCorpus.objects.create(key="next-synthetic", title="Synthetic staged DSM", source_sha256="a" * 64,
            is_active=False, raw_document={"archive": "PRIVATE CORPUS ARCHIVE"},
            metadata={"raw_note": "PRIVATE METADATA ARCHIVE"},
            source_registry={"test": {"title": "PRIVATE REGISTRY IMPORT"}, "unused": {"title": "PRIVATE UNUSED"}})
        record = DSMRecord.objects.create(corpus=new, master_id="P07-NEXT", name_en="Synthetic DSM record",
            source_keys=["test"], source_payload={"private": "PRIVATE RECORD ARCHIVE"},
            linked_disorder=disorder, search_text="newer-only-marker")
        state = self.draft("dsm-corpus", {"title": new.title}, canonical=new)
        self.review(state, "dsm-source:test")
        for material in ("metadata", "text", "translation"):
            self.rights(state, "dsm", material)
        plan = self.freeze("dsm", state)
        self.assertEqual(plan["actions"][0]["action"], "activate")
        comparison = self.ok(self.editor.get(BASE + f"content/dsm/compare/?left={old.pk}&right={new.pk}"))
        self.assertEqual({row["master_id"]: row["status"] for row in comparison["results"]},
                         {"P07-OLD": "removed", "P07-NEXT": "added"})
        self.assertEqual(self.client.get("/api/dsm/records/P07-NEXT/").status_code, 404)
        self.assertFalse(self.client.get("/api/search/?q=newer-only-marker").json()["disorders"])
        self.ok(self.act(plan, "approve", proof=True), 201)
        receipt = self.ok(self.act(plan, "apply", proof=True), 201)
        self.assertEqual(receipt["effects"][0]["previous_corpora"][0]["canonical_id"], old.pk)
        old.refresh_from_db()
        new.refresh_from_db()
        record.refresh_from_db()
        self.assertFalse(old.is_active)
        self.assertTrue(new.is_active)
        self.assertEqual(new.raw_document, {"archive": "PRIVATE CORPUS ARCHIVE"})
        self.assertEqual(record.source_payload, {"private": "PRIVATE RECORD ARCHIVE"})
        self.assertNotContains(self.client.get("/api/dsm/records/P07-NEXT/"), "PRIVATE RECORD ARCHIVE")
        self.assertNotContains(self.client.get("/api/dsm/metadata/"), "PRIVATE METADATA ARCHIVE")
        overview = self.ok(self.client.get("/api/dsm/overview/"))
        self.assertEqual(set(overview["source_registry"]), {"test"})
        self.assertEqual(overview["source_registry"]["test"]["عنوان"], self.source.title)
        self.assertContains(self.client.get(f"/api/dsm/records/by-disorder/{disorder.slug}/"), record.master_id)
        self.assertContains(self.client.get("/api/dsm/overview/"), "Synthetic staged DSM")
        self.assertContains(self.client.get("/api/search/?q=newer-only-marker"), disorder.slug)
        self.assertFalse(self.client.get("/api/search/?q=older-only-marker").json()["disorders"])
        graph = self.client.get("/api/concept-map/").json()
        node = next(node for node in graph["nodes"] if node["slug"] == disorder.slug)
        self.assertEqual(node["dsm_master_id"], record.master_id)

        row = self.draft("dsm-record", {"summary": record.summary}, canonical=record)
        self.ok(self.post(self.editor, f"content/{row.kind}/{row.pk}/archive/", etag=f'"{row.version}"'))
        row.refresh_from_db()
        self.review(row, "dsm-source:test")
        self.rights(row, "dsm")
        self.rights(row, "dsm", "text")
        withdrawal = self.freeze("dsm", row)
        self.ok(self.act(withdrawal, "approve", proof=True), 201)
        self.ok(self.act(withdrawal, "apply", proof=True), 201)
        self.assertEqual(self.client.get("/api/dsm/records/P07-NEXT/").status_code, 404)
        self.assertContains(self.client.get("/api/dsm/overview/"), "Synthetic staged DSM")
        record.refresh_from_db()
        self.assertEqual(record.source_payload, {"private": "PRIVATE RECORD ARCHIVE"})

    def test_two_person_separates_author_approver_and_applier(self):
        ReviewPolicy.objects.filter(pk=1).update(mode="two_person")
        state = self.draft("concept", {"slug": "synthetic-two-person", "name_en": "Synthetic concept",
                                      "simple_definition": "Synthetic test definition"})
        reviewer = self.user("publication-independent-reviewer", staff=True, caps=(
            "cms_enter", "cms_core_view", "cms_core_preview", "cms_source_view",
            "cms_review_decide_core_source", "cms_review_decide_core_scientific",
            "cms_review_decide_core_rights", "cms_rights_decide", "cms_publication_approve_core",
            "cms_publication_apply_core", "cms_publication_verify_core",
        ))
        applier = self.user("publication-independent-applier", staff=True, caps=(
            "cms_enter", "cms_core_view", "cms_source_view", "cms_publication_apply_core", "cms_publication_verify_core",
        ))
        signed_reviewer = self.sign_in(reviewer)
        signed_applier = self.sign_in(applier)
        self.review(state, reviewer=reviewer, client=signed_reviewer)
        for material in ("metadata", "text"):
            self.rights(state, "core", material, reviewer=reviewer, client=signed_reviewer)
        plan = self.freeze("core", state)
        path = BASE + f"publication/plans/{plan['id']}/release/"
        self.assertEqual(self.ok(signed_reviewer.get(path))["actions"][0]["revision_id"], state.current_revision_id)
        self.assertEqual(self.ok(signed_applier.get(path))["manifest_digest"], plan["manifest_digest"])
        self.code(self.sign_in(self.scoped).get(path), "PERMISSION_DENIED")
        self.code(self.act(plan, "approve"), "TWO_PERSON_REQUIRED", 409)
        self.ok(self.act(plan, "approve", proof=True, client=signed_reviewer, user=reviewer), 201)
        self.code(self.act(plan, "apply", client=signed_reviewer), "TWO_PERSON_REQUIRED", 409)
        self.code(self.act(plan, "apply"), "TWO_PERSON_REQUIRED", 409)
        self.ok(self.act(plan, "apply", proof=True, client=signed_applier, user=applier), 201)
        self.assertEqual(PublicationReceipt.objects.get().actor_id, applier.pk)


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class EditorialPublicationConcurrencyTests(PublicationFixture, TransactionTestCase):
    def test_two_connections_recover_one_committed_effect(self):
        state = self.draft("concept", {"slug": "p07-concurrent-receipt", "name_en": "Synthetic concurrency fixture",
                                      "simple_definition": "Synthetic definition for simultaneous Apply"})
        self.review(state)
        self.rights(state, "core")
        self.rights(state, "core", "text")
        plan = self.freeze("core", state)
        self.ok(self.act(plan, "approve", proof=True), 201)
        body = self.request_data(plan)
        self.step_up(self.editor, self.owner, "publication_apply", plan["id"], body)
        barrier = Barrier(2)

        def apply():
            close_old_connections()
            client = Client(enforce_csrf_checks=True)
            client.cookies.update(self.editor.cookies)
            try:
                barrier.wait(timeout=20)
                result = self.act(plan, "apply", body, client=client)
                return result.status_code, result.json()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = [result.result(timeout=45) for result in [executor.submit(apply), executor.submit(apply)]]
        self.assertEqual(sorted(status for status, _ in results), [200, 201], results)
        receipt = PublicationReceipt.objects.get()
        self.assertEqual({data["id"] for _, data in results}, {receipt.pk})
        self.code(self.act(plan, "apply"), "PUBLICATION_ALREADY_APPLIED", 409)
        self.assertEqual(Concept.objects.filter(slug="p07-concurrent-receipt").count(), 1)
