# Gamma Architecture — Phase 2: Universal Layout Engine

## Status

- Phase: 2 of 5
- Name: Universal Layout Engine
- Branch: `feature/gamma-universal-layout-engine`
- Base: `feature/ai-content-engine-10-25`
- Production deployment: not performed
- Phase 1 source is preserved; this phase is additive.

## Goal

Convert the semantic content produced by Phase 1 into a slide-by-slide layout plan. The engine must choose a suitable composition for each slide from its content meaning and the actual available template geometry, rather than applying one fixed layout to every content slide.

## Required inputs

1. Phase 1 content fields and canonical slide sequence.
2. Slide role and content intent (explanation, comparison, process, timeline, data, quote, image-led, summary).
3. Template inspection output: slide dimensions, text regions, image regions, tables, placeholders, object bounds, visual density and overlaps.
4. Design profile and preservation constraints.

## Required output

A deterministic, serializable layout plan for every output slide. Each plan must include:

- output slide number and semantic role;
- selected layout archetype and a reason;
- source template slide/layout reference when available;
- target text, image, table and chart regions;
- estimated text capacity and density budget;
- safe fallback when a preferred region or asset is unavailable;
- preservation notes for existing design elements.

## Layout archetypes

- `title`: title and author hierarchy;
- `agenda`: structured list of sections;
- `introduction`: concise context and objective;
- `single_focus`: one key idea with supporting explanation;
- `two_column`: two related content groups;
- `comparison`: balanced comparison, only when two comparable sides exist;
- `process`: ordered steps with explicit sequence;
- `timeline`: chronological content only when dates/order are grounded;
- `data_table`: actual structured rows and columns, not prose disguised as data;
- `chart`: only when numeric values and comparable units are explicitly present;
- `visual_story`: image-led composition with short supporting text;
- `quote`: a clearly attributable quotation only when a real source is supplied;
- `conclusion`, `references`, `thanks`.

## Selection rules

1. Preserve the existing fixed slide order and support every slide count from 10 through 25.
2. Prefer semantic intent first, then fit the selected composition to the actual available geometry.
3. Never fabricate statistics, dates, citations, quotations, image sources or table values.
4. Never create a chart from unrelated numbers or mixed measurement units.
5. Never place text over an image or decorative object unless the template explicitly defines an overlay region.
6. Do not add elements to user-uploaded templates in Phase 2 unless a region is explicitly available or the engine has a safe, non-overlapping free-space calculation.
7. Preserve source template colors, typography, backgrounds, illustrations, shapes and overall visual identity.
8. If a layout cannot be safely supported, use the best available text-region fallback and record the reason.
9. Keep layout planning independent from rendering so PPTX and HTML renderers can consume the same plan.
10. Make selection deterministic for the same content, template analysis and configuration.

## Implementation milestones

### 2.1 — Layout contract
Define validated input/output structures, stable archetype identifiers, region references and fallback metadata.

### 2.2 — Semantic intent classifier
Classify content using explicit structured signals first; use conservative text heuristics only as a fallback. Return confidence and evidence, not just a guessed layout.

### 2.3 — Geometry-aware planner
Rank available source layouts and regions by semantic fit, capacity, density, overlap risk and asset availability. Produce one complete plan per output slide.

### 2.4 — Renderer adapters
Connect the same plan to built-in PPTX themes, uploaded PPTX templates and HTML slide rendering without duplicating layout-selection logic.

### 2.5 — Validation and regression tests
Test malformed input, missing regions, dense/sparse layouts, image/table availability, all slide counts 10–25, deterministic output, no out-of-bounds placement and preservation of template design.

## Non-goals for Phase 2

- Generating or downloading images (Phase 3: Visual Engine).
- Full visual QA or automatic redesign (Phase 4: Quality Control).
- Browser-based editing UI (Phase 5: Online Slide Editor).
- Changing Mini App, payment, balance, admin panel or production deployment.
- Replacing the user's existing design assets or changing the established brand style.

## Acceptance criteria

- Every supported deck has exactly the requested number of slides.
- Every slide receives exactly one valid semantic layout plan.
- Layout choices are explainable and reproducible.
- Existing template geometry and styling are preserved unless a specific target region is selected for content.
- Missing or unsafe regions trigger explicit fallbacks rather than overlapping objects.
- PPTX and HTML output can consume the same semantic layout contract.
- Automated tests cover the complete 10–25 slide range and all fallback cases.


## Implementation completion notes

The phase implementation now includes:

- A renderer-neutral semantic contract with confidence, evidence, archetype, source slide, target text/image/table/chart/virtual-visual regions, capacity ratio, overlap diagnostics and fallback reason.
- Deterministic semantic classification for structured tables, numeric chart series with consistent units, ordered steps, timeline events, attributed quotations and comparison sides.
- A rectangular Hungarian assignment that maximizes total deck fit and leaves weak or unsafe candidates unassigned instead of forcing a bad match.
- Geometry validation that rejects out-of-bounds and overlapping content regions, excludes footer regions, and reports capacity pressure.
- An authoritative placement allow-list: uploaded-template AI placements can only target the text/table regions selected by the layout plan; text and table-cell word capacities are enforced.
- A built-in PPTX adapter that inspects the generated theme template and uses a fixed-order layout plan, preserving the designed title/agenda/content/conclusion/reference/thanks sequence. The reserved right-side topic-visual panel is declared as a virtual target region and the visual renderer is gated by that region.
- An HTML adapter that generates the same semantic plan and renders supported comparison, process/timeline, table, quote, image and numeric-chart archetypes without inventing chart bars.
- Regression coverage for all requested slide counts 10–25, deterministic planning, global assignment, safe fallbacks, native chart inspection, geometry, capacity, HTML rendering and PPTX placement restrictions.

## Operational boundary

- This phase is implemented on the feature branch only.
- It has not been merged into the base branch or deployed to Alwaysdata.
- Live Gemini/Telegram generation with real uploaded customer templates still requires a controlled end-to-end smoke test after review.
- Uploaded PPTX templates must contain at least as many source slides as the requested output count. The engine deliberately refuses to duplicate a source slide silently because duplicate source slides can repeat marker text and content. Template-slide cloning is not part of this phase.
- Phase 3 remains responsible for generating/retrieving new images and richer visual assets; Phase 2 only plans and safely routes existing regions.

