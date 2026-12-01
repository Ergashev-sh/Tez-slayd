# Gamma Architecture — Phase 3: Visual Engine

## Status

- Phase: 3 of 5
- Name: Visual Engine
- Branch: `feature/gamma-visual-engine`
- Base: `feature/gamma-universal-layout-engine`
- Phase 2 remains unchanged on its own feature branch.
- Production deployment: not performed.

## Goal

Turn Phase 2's semantic layout plan into grounded visual assets while preserving the selected presentation design. Visuals must explain the slide's subject, not act as generic decoration.

## Phase 3 principles

1. Use the semantic slide content and Phase 2 target regions as the only source of visual placement.
2. Generate images only for explicit reserved visual panels; never cover or replace uploaded-template artwork.
3. Keep slide text editable in PowerPoint. Image generation must not render slide headings, labels, numbers or citations into the image.
4. Validate every returned image, enforce byte/dimension limits and crop to the target panel's aspect ratio.
5. Keep a strict per-deck image budget; default maximum is two images and configurable through `VISUAL_ENGINE_MAX_IMAGES` (0–4).
6. Image generation failure, quota exhaustion or provider unavailability must not fail the presentation. Existing vector visuals remain the fallback.
7. Preserve the original theme, colors, fonts, slide order, dimensions, and user-uploaded assets.
8. Do not fabricate statistics, diagrams, data, dates or citations in generated imagery.

## Implemented first milestone

### 3.1 — Bounded image provider

- Add a provider adapter using the existing Gemini API key and Google Gen AI SDK.
- Default image model: `gemini-3.1-flash-image`; override with `GEMINI_IMAGE_MODEL`.
- Request image-only output and extract image bytes without accepting generated text as slide content.
- Limit each request timeout through `GEMINI_IMAGE_TIMEOUT_MS`.

### 3.2 — Semantic target selection

- Select content slides only.
- Require an explicit `reserved_visual_panel` from the Phase 2 plan.
- Prioritize visual-story and structured visual archetypes.
- Never target title, agenda, introduction, conclusion, references, or thanks slides.

### 3.3 — Safe image normalization and insertion

- Verify image decoding, reject empty or oversized payloads, normalize EXIF orientation, crop to panel ratio and re-encode JPEG.
- Insert only into the built-in theme's reserved right-hand visual panel.
- Keep the panel heading visible and leave the existing template artwork untouched.
- Revalidate the final PPTX through the existing PPTX validator.

### 3.4 — Regression tests

- Test target selection, per-deck budget, reserved-region allow-list, prompt grounding, image decoding/cropping, size limits, and PPTX insertion.
- Add the Phase 3 branch to the existing GitHub Actions test workflow.

### 3.5 — Persistent visual cache

- Cache normalized images by prompt, model, cache-version and panel aspect ratio.
- Default cache directory: `data/visual_cache`; override with `VISUAL_ENGINE_CACHE_DIR`.
- Default expiry: 30 days; corrupt, oversized and expired entries are discarded.
- Atomic writes prevent partially-written cache files.
- Cache size is capped at 100 MB; oldest entries are evicted when needed.
- Cache read failures never fail slide generation.

### 3.6 — Visual quality checks and offline provider seam

- Reject near-uniform blank images.
- Use a compact difference hash to avoid inserting identical/near-identical images into the same deck.
- Apply quality checks to cache hits as well as fresh provider results.
- Allow a mocked image provider to exercise the generation and cache pipeline without live Gemini credentials.
- Cover the mocked provider → cache → PPTX insertion path and provider-failure vector fallback in integration tests.

### 3.7 — Uploaded-template picture placeholders

- Inspect original PPTX slides using the selected source-slide order.
- Select only explicit, still-empty PowerPoint picture placeholders.
- Restrict targets to semantic content slides from the Universal Layout Engine.
- Fill the placeholder itself with `insert_picture`; do not overlay an image or alter its geometry.
- Preserve existing picture shapes and skip title, agenda, conclusion and reference slides.
- If no eligible placeholder exists, the uploaded template remains unchanged.
- Share the same per-deck image budget with built-in visual panels.

## Finalized implementation scope

### 3.8 — Deterministic fallback and failure behavior

- If Gemini is unavailable, times out, or returns no image, the optional Pexels provider may be used when configured. Malformed, oversized, blank or duplicate results are rejected without breaking PPTX generation.
- Built-in themes retain their editable vector visual composition.
- Uploaded templates retain their original empty picture placeholder; no shape or artwork is overwritten.
- Image generation is optional and never blocks the presentation's normal PPTX build path.

### 3.9 — Mocked end-to-end validation

- Mock-provider tests cover built-in theme generation, cache reuse, uploaded picture-placeholder selection/insertion, and provider failure.
- Resulting PPTX files are reopened and passed through the PPTX validator.
- Built-in panels require renderer=builtin_pptx; uploaded images require renderer=uploaded_pptx and a real empty picture placeholder.

### 3.10 — Live provider smoke test

- A live Gemini image-generation smoke test is an environment-dependent release check, not a unit-test prerequisite. It requires a valid Gemini key, image-model access and available quota. No credentials are stored in the repository or test fixtures.

## Operational boundary

- Phase 3 implementation and automated CI verification are complete on its feature branch. Latest verified run: #741 — 298 tests passed in 22.485 seconds; Python compilation and Mini App JavaScript checks passed.
- No merge or Alwaysdata deployment has been performed.
- Gemini image generation remains optional; provider failures preserve the original PPTX and the existing editable visual fallback. A live Gemini smoke test remains a release-environment check because it requires a configured API key, model access and quota.
- Optional Pexels fallback is disabled unless PEXELS_API_KEY is configured. Only HTTPS images from images.pexels.com are accepted; downloads are size- and content-type-limited, normalized, cached with attribution, and credited in slide speaker notes.
- Built-in themes use explicitly reserved visual panels. Uploaded PPTX templates are modified only when an empty picture placeholder is explicitly present on a semantic content slide.
