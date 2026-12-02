"""Disposable end-to-end research lineage; no real source clearance."""
import hashlib
import json
from uuid import uuid4
from unittest.mock import patch

from django.test import TestCase, override_settings

from .cms_policy import CMSFailure
from .cms_publication_plan_models import PublicationReceipt
from .models import Concept, ResearchDataset, ResearchRecord
from .tests_v100_p01 import BASE
from .tests_v100_p07_publication import PublicationFixture


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ResearchPromotionTests(PublicationFixture, TestCase):
    def staged(self):
        document = {"dataset_metadata":{"dataset_name":"Synthetic"},
                    "concepts":[{"id":"synthetic-1","synthetic":"original"},{"id":"synthetic-2","synthetic":"unselected"}]}
        raw = json.dumps(document)
        dataset = ResearchDataset.objects.create(key="isolated-research", source_filename="synthetic.json",
            source_sha256=hashlib.sha256(raw.encode()).hexdigest(), ingestion_audit={"list_record_total": 2},
            raw_document=document, raw_text=raw, is_active=False)
        row = ResearchRecord.objects.create(dataset=dataset, section="concepts", external_id="synthetic-1",
            canonical_key="concept:isolated-promotion", name_en="Synthetic promotion",
            payload=document["concepts"][0])
        other = ResearchRecord.objects.create(dataset=dataset, section="concepts", external_id="synthetic-2",
            payload=document["concepts"][1])
        path = f"research/records/{row.pk}/decisions/"
        mapping = {"canonical_key": row.canonical_key, "name_en": row.name_en, "name_fa": "",
                   "source_ids": [self.source.pk]}
        self.ok(self.post(self.editor, path, {"action":"map","mapping":mapping,"reason":"RESEARCH_MAP"}, etag='"0"'))
        self.ok(self.post(self.editor, path, {"action":"stage","mapping":{},"reason":"RESEARCH_STAGE"}, etag='"1"'))
        return row, other

    def binding(self, record, state, data=None, etag='"2"'):
        data = data or {"state_id":str(state.pk),"revision_id":state.current_revision_id,"request_key":str(uuid4())}
        return self.post(self.editor, f"research/records/{record.pk}/promotion/", data, etag=etag)

    def test_selected_promotion_uses_existing_publication_and_atomic_lineage(self):
        row, other = self.staged()
        state = self.draft("concept", {"slug":"isolated-promotion","name_en":row.name_en,"simple_definition":"Synthetic definition"})
        data = {"state_id":str(state.pk),"revision_id":state.current_revision_id,"request_key":str(uuid4())}
        self.code(self.binding(row,state,data,etag='"1"'),"STALE_REVISION",412)
        bound = self.ok(self.binding(row,state,data),201)
        self.assertEqual(self.ok(self.binding(row,state,data))["binding"]["id"],bound["binding"]["id"])
        self.assertFalse(Concept.objects.filter(slug="isolated-promotion").exists())
        self.review(state)
        self.rights(state,"core")
        self.rights(state,"core","text")
        plan = self.freeze("core",state)
        self.ok(self.act(plan,"approve",proof=True),201)
        apply = self.request_data(plan)
        self.step_up(self.editor,self.owner,"publication_apply",plan["id"],apply)
        with patch("atlas.cms_editorial_publication._audit",side_effect=CMSFailure("TEST_ROLLBACK",503)):
            self.code(self.act(plan,"apply",apply),"TEST_ROLLBACK",503)
        row.refresh_from_db()
        self.assertIsNone(row.promoted_pk)
        self.assertFalse(Concept.objects.filter(slug="isolated-promotion").exists())
        result = self.ok(self.act(plan,"apply",apply),201)
        self.assertEqual(self.ok(self.act(plan,"apply",apply))["id"],result["id"])
        row.refresh_from_db(); other.refresh_from_db()
        self.assertEqual(row.promoted_pk,Concept.objects.get(slug="isolated-promotion").pk)
        self.assertEqual(row.promoted_model,"atlas.concept")
        self.assertEqual(row.payload,{"id":"synthetic-1","synthetic":"original"})
        self.assertEqual(hashlib.sha256(row.dataset.raw_text.encode()).hexdigest(),row.dataset.source_sha256)
        self.assertIsNone(other.promoted_pk)
        self.assertEqual(result["effects"][0]["research_promotion"]["record_id"],row.pk)
        self.assertEqual(PublicationReceipt.objects.count(),1)
        self.assertEqual(self.client.get("/api/concepts/isolated-promotion/").status_code,200)

    def test_scope_archive_integrity_and_legacy_writer_denied(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from .cms_audit import attribution
        from .cms_job_models import ResearchPromotionBinding
        row,_ = self.staged()
        dataset = row.dataset
        dataset.ingestion_audit = {**dataset.ingestion_audit, "cms_owner_ref":attribution(self.owner.pk),
                                  "cms_intake_job":str(uuid4()), "cms_domain":"research"}
        dataset.save(update_fields=["ingestion_audit"])
        state = self.draft("concept",{"slug":"isolated-promotion","name_en":row.name_en,
                                      "simple_definition":"Synthetic definition"})
        scoped = self.user("different-research-owner",staff=True,caps=["cms_enter","cms_research_view",
            "cms_research_promote","cms_source_view","cms_core_edit","cms_core_view"])
        data = {"state_id":str(state.pk),"revision_id":state.current_revision_id,"request_key":str(uuid4())}
        self.code(self.post(self.sign_in(scoped),f"research/records/{row.pk}/promotion/",data,etag='"2"'),"NOT_FOUND",404)
        raw = dataset.raw_text
        ResearchDataset.objects.filter(pk=dataset.pk).update(raw_text=raw+" ")
        self.code(self.binding(row,state),"ARCHIVE_INTEGRITY",409)
        ResearchDataset.objects.filter(pk=dataset.pk).update(raw_text=raw)
        self.ok(self.binding(row,state,data),201)
        fresh_key = {**data,"request_key":str(uuid4())}
        self.assertTrue(self.ok(self.binding(row,state,fresh_key))["binding"]["recovered"])
        self.assertEqual(ResearchPromotionBinding.objects.count(),1)
        with TemporaryDirectory() as directory:
            file = Path(directory)/"same.json"
            file.write_bytes(raw.encode())
            with self.assertRaises(CommandError):
                call_command("import_research_datasets",str(file),no_promote=True)
        with self.assertRaises(CommandError):
            call_command("promote_research_staging")
        self.assertFalse(Concept.objects.filter(slug="isolated-promotion").exists())
        row.refresh_from_db(); dataset.refresh_from_db()
        self.assertIsNone(row.promoted_pk)
        self.assertEqual(dataset.raw_text,raw)

    def test_mapping_drift_requires_new_review_and_no_identity_guess(self):
        row,_ = self.staged()
        state = self.draft("concept",{"slug":"wrong-identity","name_en":row.name_en,"simple_definition":"Synthetic definition"})
        self.code(self.binding(row,state),"PROMOTION_MAPPING_MISMATCH",409)
        # Another draft without the wrong slug.
        from .cms_content_models import ContentState
        self.ok(self.post(self.editor,"content/concept/",{"payload":{"slug":"isolated-promotion",
            "name_en":row.name_en,"simple_definition":"Synthetic definition"}}),201)
        state = ContentState.objects.filter(kind="concept").exclude(pk=state.pk).get()
        self.ok(self.binding(row,state),201)
        self.review(state)
        self.rights(state,"core")
        self.rights(state,"core","text")
        plan = self.freeze("core",state)
        self.ok(self.act(plan,"approve",proof=True),201)
        self.ok(self.post(self.editor,f"research/records/{row.pk}/decisions/",
            {"action":"defer","mapping":{},"reason":"RESEARCH_DEFER"},etag='"2"'))
        response = self.act(plan,"apply")
        self.assertEqual(response.status_code,409,response.content)
        row.refresh_from_db()
        self.assertIsNone(row.promoted_pk)
        self.assertFalse(Concept.objects.filter(slug="isolated-promotion").exists())
