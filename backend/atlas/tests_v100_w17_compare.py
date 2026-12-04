"""W17 public Compare parity for synthetic, receipt-bound editorial roots."""
from django.test import Client, TestCase, override_settings

from .cms_domains import DOMAIN_SPECS
from .cms_publication_plan_models import PublicationReceipt
from .models import Category, Disorder, Therapy, TherapyFamily
from .tests_v100_p07_publication import PublicationFixture


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PublicComparePublicationTests(PublicationFixture, TestCase):
    def assert_compare_visibility(self, public, route, candidate, anchor, visible):
        detail = public.get(f"/api/{route}/{candidate}/")
        self.assertEqual(detail.status_code, 200 if visible else 404)
        anchor_detail = self.ok(public.get(f"/api/{route}/{anchor}/"))
        for order in ((candidate, anchor), (anchor, candidate)):
            response = public.get(f"/api/{route}/compare/", {"slugs": ",".join(order)})
            self.assertEqual(response.status_code, 200 if visible else 404, response.content)
            if visible:
                body = response.json()
                items = body["items"] if route == "therapies" else body
                expected = {candidate: detail.json(), anchor: anchor_detail}
                self.assertEqual(items, [expected[slug] for slug in order])
            else:
                self.assertNotContains(response, candidate, status_code=404)
                self.assertNotIn("items", response.json())
        self.assertEqual(public.get(f"/api/{route}/{anchor}/").status_code, 200)

    def verify_root(self, domain, kind, route, payload, anchor):
        public = Client()
        slug = payload["slug"]
        state = self.draft(kind, payload)
        self.review(state)
        right = self.rights(state, domain, "metadata")
        self.rights(state, domain, "text")
        plan = self.freeze(domain, state)
        self.assert_compare_visibility(public, route, slug, anchor.slug, False)
        self.ok(self.act(plan, "approve", proof=True), 201)
        self.assert_compare_visibility(public, route, slug, anchor.slug, False)
        receipt = self.ok(self.act(plan, "apply", proof=True), 201)
        self.assert_compare_visibility(public, route, slug, anchor.slug, True)
        state.refresh_from_db()
        model = DOMAIN_SPECS[kind]["model"]
        canonical = model.objects.filter(pk=state.canonical_pk).values().get()
        history = list(state.revisions.order_by("pk").values())
        original_receipt = PublicationReceipt.objects.filter(pk=receipt["id"]).values().get()
        self.ok(self.post(self.editor, f"governance/rights/{right['id']}/revoke/", {
            "reason": "CORRECTION_REQUIRED",
        }, etag=f'"{right["version"]}"'))
        self.assert_compare_visibility(public, route, slug, anchor.slug, False)
        state.refresh_from_db()
        self.assertEqual(state.publication_receipt_id, receipt["id"])
        self.assertEqual(model.objects.filter(pk=state.canonical_pk).values().get(), canonical)
        self.assertEqual(list(state.revisions.order_by("pk").values()), history)
        self.assertEqual(PublicationReceipt.objects.filter(pk=receipt["id"]).values().get(),
                         original_receipt)

    def test_disorder_compare_never_returns_unpublished_or_revoked_root(self):
        category = Category.objects.create(slug="w17-compare-category", name_en="Synthetic category")
        anchor = Disorder.objects.create(category=category, slug="w17-disorder-anchor",
                                         name_en="Synthetic anchor")
        self.verify_root("core", "disorder", "disorders", {
            "category": category.pk, "slug": "w17-disorder-candidate",
            "name_en": "Synthetic disorder candidate", "short_description": "Synthetic only",
        }, anchor)

    def test_therapy_compare_never_returns_unpublished_or_revoked_root(self):
        family = TherapyFamily.objects.create(slug="w17-compare-family", name_en="Synthetic family")
        anchor = Therapy.objects.create(family=family, slug="w17-therapy-anchor",
                                        name_en="Synthetic anchor")
        self.verify_root("therapy", "therapy", "therapies", {
            "family": family.pk, "slug": "w17-therapy-candidate",
            "name_en": "Synthetic therapy candidate", "summary": "Synthetic only",
        }, anchor)
