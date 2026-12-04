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

    def test_all_nine_explicit_research_kinds_and_unsupported_section_and_domain_scope(self):
        from .cms_domains import DOMAIN_SPECS
        from .models import Category, TherapyFamily

        category = Category.objects.create(slug="promo-base-cat", name_en="Base Category")
        family = TherapyFamily.objects.create(slug="promo-base-family", name_en="Base Family")
        cases = (
            ("categories", "category", "core", "promo-category", {"slug": "promo-category", "name_en": "Promo Category", "name_fa": "دسته پژوهش"}, ("translation",)),
            ("disorders", "disorder", "core", "promo-disorder", {"slug": "promo-disorder", "category": category.pk, "name_en": "Promo Disorder"}, ()),
            ("symptoms", "symptom", "core", "promo-symptom", {"slug": "promo-symptom", "name_en": "Promo Symptom"}, ()),
            ("therapies", "therapy", "therapy", "promo-therapy", {"slug": "promo-therapy", "family": family.pk, "name_en": "Promo Therapy", "summary": "Synthetic summary"}, ("text",)),
            ("techniques", "technique", "therapy", "promo-technique", {"slug": "promo-technique", "name_en": "Promo Technique", "limitations": "Synthetic limitations"}, ("text",)),
            ("psychologists", "psychologist", "history", "promo-psychologist", {"slug": "promo-psychologist", "name_en": "Promo Psychologist"}, ()),
            ("theories", "theory", "history", "promo-theory", {"slug": "promo-theory", "name_en": "Promo Theory", "summary_en": "Synthetic summary"}, ("text",)),
            ("timeline_events", "timeline-event", "history", "promo-timeline", {"slug": "promo-timeline", "title_en": "Promo Timeline", "title_fa": "رویداد پژوهش", "event_type": "publication", "date_precision": "year", "year_start": 1975}, ("translation",)),
        )
        document = {"dataset_metadata": {"dataset_name": "Synthetic 9-kind"}, "cognitive_distortions": [{"id": "unsupported-1", "name": "Ignored"}]}
        for section, _, _, slug, payload, _ in cases:
            document[section] = [{"id": f"ext-{slug}", "synthetic": payload}]
        raw = json.dumps(document)
        dataset = ResearchDataset.objects.create(
            key="isolated-research-nine-kinds", source_filename="synthetic-9.json",
            source_sha256=hashlib.sha256(raw.encode()).hexdigest(),
            ingestion_audit={"list_record_total": len(cases) + 1},
            raw_document=document, raw_text=raw, is_active=False,
        )
        unmapped = ResearchRecord.objects.create(
            dataset=dataset, section="cognitive_distortions", external_id="unsupported-1",
            canonical_key="cognitive-distortion:unsupported-1", name_en="Unsupported kind",
            payload=document["cognitive_distortions"][0],
        )
        unsupported_draft = self.draft("concept", {"slug": "promo-unused-concept", "name_en": "Unused Concept", "simple_definition": "Def"})
        self.code(self.binding(unmapped, unsupported_draft, {"state_id": str(unsupported_draft.pk), "revision_id": unsupported_draft.current_revision_id, "request_key": str(uuid4())}, etag='"0"'), "PROMOTION_KIND_UNSUPPORTED", 409)

        therapy_only = self.user("therapy-promo-editor", staff=True, caps=[
            "cms_enter", "cms_research_view", "cms_research_promote", "cms_source_view", "cms_therapy_view", "cms_therapy_edit",
        ])
        therapy_client = self.sign_in(therapy_only)
        no_promote = self.user("core-no-promote", staff=True, caps=[
            "cms_enter", "cms_research_view", "cms_source_view", "cms_core_view", "cms_core_edit",
            "cms_publication_approve_core", "cms_publication_apply_core", "cms_publication_verify_core", "cms_publication_freeze_core",
        ])
        no_promote_client = self.sign_in(no_promote)

        records = {}
        for section, kind, domain, slug, payload, extra_materials in cases:
            title = payload["title_en"] if kind == "timeline-event" else payload["name_en"]
            title_fa = payload.get("title_fa", "") if kind == "timeline-event" else payload.get("name_fa", "")
            records[section] = ResearchRecord.objects.create(
                dataset=dataset, section=section, external_id=f"ext-{slug}",
                canonical_key=f"{kind}:{slug}", name_en=title, name_fa=title_fa,
                payload=document[section][0],
            )

        for section, kind, domain, slug, payload, extra_materials in cases:
            with self.subTest(section=section, kind=kind):
                title = payload["title_en"] if kind == "timeline-event" else payload["name_en"]
                title_fa = payload.get("title_fa", "") if kind == "timeline-event" else payload.get("name_fa", "")
                row = records[section]
                mapping = {"canonical_key": f"{kind}:{slug}", "name_en": title, "name_fa": title_fa, "source_ids": [self.source.pk]}
                decision_path = f"research/records/{row.pk}/decisions/"
                self.ok(self.post(self.editor, decision_path, {"action": "map", "mapping": mapping, "reason": "RESEARCH_MAP"}, etag='"0"'))
                self.ok(self.post(self.editor, decision_path, {"action": "stage", "mapping": {}, "reason": "RESEARCH_STAGE"}, etag='"1"'))
                state = self.draft(kind, payload)
                bind_body = {"state_id": str(state.pk), "revision_id": state.current_revision_id, "request_key": str(uuid4())}
                if domain == "core":
                    self.code(self.post(therapy_client, f"research/records/{row.pk}/promotion/", bind_body, etag='"2"'), "PERMISSION_DENIED", 403)
                self.code(self.post(no_promote_client, f"research/records/{row.pk}/promotion/", bind_body, etag='"2"'), "PERMISSION_DENIED", 403)
                if kind == "timeline-event":
                    from .cms_content_models import ContentState
                    bad_resp = self.ok(self.post(self.editor, "content/timeline-event/", {"payload": {**payload, "slug": "bad-timeline", "title_en": "Different Timeline Title"}}), 201)
                    bad = ContentState.objects.get(pk=bad_resp["id"])
                    self.code(self.binding(row, bad, {"state_id": str(bad.pk), "revision_id": bad.current_revision_id, "request_key": str(uuid4())}, etag='"2"'), "PROMOTION_MAPPING_MISMATCH", 409)
                bound = self.ok(self.binding(row, state, bind_body, etag='"2"'), 201)["binding"]
                self.assertEqual(bound["kind"], kind)
                self.review(state)
                for material in ("metadata", *extra_materials):
                    self.rights(state, domain, material)
                plan = self.freeze(domain, state)
                self.ok(self.act(plan, "approve", proof=True), 201)
                result = self.ok(self.act(plan, "apply", proof=True), 201)
                model = DOMAIN_SPECS[kind]["model"]
                row.refresh_from_db()
                self.assertEqual(row.promoted_model, model._meta.label_lower)
                self.assertEqual(row.promoted_pk, result["effects"][0]["canonical_id"])
                self.assertTrue(model.objects.filter(pk=row.promoted_pk, slug=slug).exists())
        self.assertIsNone(unmapped.promoted_pk)
        dataset.refresh_from_db()
        self.assertEqual(hashlib.sha256(dataset.raw_text.encode()).hexdigest(), dataset.source_sha256)
