# FSSAI licence review · 26 Dec 2026

The [FoSCoS portal](https://foscos.fssai.gov.in/) lists FBO Search. This review found no confirmed public developer contract for automated licence lookups. No registry request is made by LabelSure.

1. Inspect the full panel and confirm the printed digits and responsible business role. Keep both source regions for adjacent lines. Never infer a missing digit or replace a letter with a digit.
2. Use the official search manually. Compare the number, business identity, premises, status and relevant dates. Keep the check time and source with the review. Escalate discrepancies or multiple business roles for human review.
3. If results are unavailable or ambiguous, leave registry status unverified. A matching number alone cannot establish product authenticity. Keep regulatory approval separate.

R-12 reports format evidence and registry status separately. Its sandbox Pass concerns the synthetic format and ingredient-presence checks only. Any future live integration needs documented access terms, credentials where applicable, response interpretation and freshness handling. No CAPTCHA automation.

For offline development only, call backend.vision_fields.extract(results, review_licences=True). Each result must represent one panel. The parser requires an explicit licence label before pairing adjacent lines. Ambiguous FSSAT and split readings require manual confirmation. Compare against the default on verified development panels before considering a rollout.
