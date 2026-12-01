# Gamma Architecture — Phase 4: Quality Control

## Status

- Phase: 4 of 5
- Name: Quality Control
- Branch: `feature/gamma-quality-control`
- Base: `feature/gamma-visual-engine`
- Production deployment: not performed
- This phase is additive. It preserves the existing Mini App, Telegram flows, admin panel, templates, visual assets and 10–25 slide support.

## Goal

Audit the final PowerPoint after Visual Engine assets have been inserted, apply only safe text-fit corrections, and prevent structurally invalid or internally inconsistent decks from reaching the archive/delivery step.

## Phase 4 principles

1. Run the final quality pass after all generated/retrieved images have been inserted.
2. Preserve template geometry, colors, typography hierarchy, backgrounds, shapes, pictures and slide order.
3. Never move, recolor, delete or replace user-authored template objects as an automatic repair.
4. Prefer a diagnostic warning over a speculative visual mutation.
5. Keep structural failures (invalid PPTX, unresolved markers, wrong slide count, critical layout-plan mismatch) as delivery blockers.
6. Report non-critical layout, density and readability issues for observability without rejecting otherwise valid user decks.
7. Keep the runtime checks lightweight and compatible with Alwaysdata; use LibreOffice only in CI render QA.
8. Validate all supported slide counts from 10 through 25.

## Implementation milestones

### 4.1 — Final deck audit
- Reopen the completed PPTX after Visual Engine insertion.
- Record per-slide word count, text block count, images, tables, charts and font-size range.
- Detect empty slides, dense slides, undersized text, text-box collisions and objects outside slide bounds.
- Compare the final slide count and ordered slide numbers with the semantic layout plan.

### 4.2 — Safe repair pass
- Reuse the existing text-fit engine after image insertion.
- Preserve mixed font styling and only reduce explicit text sizes when required.
- Keep PowerPoint native text-to-shape fitting enabled as a final safeguard.
- Do not automatically reposition, recolor, delete or crop existing design elements.

### 4.3 — Structural delivery gate
- Revalidate ZIP/PPTX integrity, slide count and unresolved template markers after repair.
- Block delivery on critical layout-plan inconsistencies or structural validation errors.
- Keep non-critical quality findings in logs for review; do not silently discard the generated deck.

### 4.4 — Rendered visual regression
- Validate every native theme for every integer slide count from 10 to 25.
- Render representative 10-, 17- and 25-slide decks for every built-in theme using LibreOffice in CI.
- Check PDF page count, rendered page geometry and blank-page indicators.
- Keep the renderer out of the Alwaysdata production dependency path.

### 4.5 — Regression and delivery integration
- Add unit tests for finalization, density, overlap, out-of-bounds geometry and layout-plan mismatch.
- Run final QA after the Visual Engine and before Telegram archive/delivery.
- Keep image-provider failure non-fatal and preserve the existing editable vector fallback.

## Non-goals

- Browser-based slide editing (Phase 5: Online Slide Editor).
- Replacing the existing template/design catalog or changing the New dizayn assets.
- Changing prices, balance, payment, Mini App navigation, admin workflows or Telegram UX.
- Deploying to Alwaysdata or merging stacked feature branches without explicit approval.

## Operational boundary

- Work is in progress on the Phase 4 feature branch.
- Phase 3 is used as the branch base and remains a separate draft pull request.
- A passing unit-test run and rendered visual QA run are required before calling Phase 4 complete.
- Live Gemini/Telegram generation with production credentials remains a separate release smoke test.
