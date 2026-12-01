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

## Remaining Phase 3 milestones

- 3.5 — Add an image cache keyed by normalized prompt/model/version to avoid duplicate generation.
- 3.6 — Add an optional licensed-image retrieval provider with source/attribution metadata and safe download validation.
- 3.7 — Extend safe visual placement to uploaded templates only where an explicit empty image placeholder is detected; do not overwrite existing pictures.
- 3.8 — Add deterministic visual fallback assets for quota/network failures and image QA checks for blank, corrupt, or near-duplicate images.
- 3.9 — Add end-to-end tests with a mocked Gemini image response and a controlled live smoke test when credentials and quota are available.

## Operational boundary

- Phase 3 is in progress on its feature branch.
- No merge or Alwaysdata deployment has been performed.
- Image generation depends on the Gemini project having access to the configured image model and sufficient quota. Provider errors are caught and the existing vector visual path is retained.
- The first milestone is intentionally limited to built-in theme panels. Uploaded PPTX templates are not modified by the image insertion path.
