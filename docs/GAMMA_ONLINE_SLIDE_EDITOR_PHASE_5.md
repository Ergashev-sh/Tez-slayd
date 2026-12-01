# Gamma Architecture — Phase 5: Online Slide Editor

## Goal
Provide a Telegram Mini App editing experience for a generated PPTX while keeping the
existing presentation design, theme masters, object geometry, pictures, charts and tables
intact wherever the user has not explicitly changed them.

## Phase 5 delivery plan

1. **Editing core** — inspect PPTX slide contents and expose editable text fields; safely
   replace text while retaining shape geometry and first-run typography.
2. **Structure controls** — reorder and delete slides, add new slides using a native
   title/content layout, and validate the final deck before export.
3. **Secure Mini App integration** — authenticate with existing Telegram initData / signed
   launch-token flow; only allow access to an archived presentation owned by that Telegram
   account; never trust a client-supplied Telegram user ID.
4. **Editor interface** — slide strip, 16:9 canvas, text controls, add/delete/reorder, undo
   and dirty-state warnings, save/export.
5. **Persistence and delivery** — preserve original archive version, store edited versions
   as new archive entries, provide an export/download path and return the edited file to the
   user's Telegram chat.
6. **Quality and security** — file-size and slide-count limits, malformed-file rejection,
   owner checks, CSRF/auth checks, no arbitrary filesystem paths, tests for preservation,
   plus render smoke tests for exported PPTX files.

## Implemented in the initial Phase 5 increment

- Added `slide_editor.py` with bounded PPTX inspection.
- Text edits are restricted to actual text-frame shapes and preserve their geometry and
  first-run formatting anchor.
- Slide order can be changed without rebuilding the slide objects.
- Slides can be deleted and new slides can be added using an existing title/content layout
  where available.
- Existing media, charts, tables, master layouts and untouched shape relationships are
  left unchanged by the editing core.
- Validates PPTX input, 25 MB editor-core cap and 20 MB Telegram download cap, 25-slide cap, 5 new slides per save, text length,
  shape IDs and slide indexes; reopens the exported package before returning it.

## Not yet implemented

- Rendered thumbnail previews of the exact PPTX appearance (the current canvas is a geometry-aware editing preview; original design is preserved in exported PPTX).
- Undo/redo history within an editing session.
- Cross-device edit conflict handling and formal version restore UI.
- Full browser/Telegram end-to-end test with a real bot account and generated presentation.

## Compatibility and safety

- Uses the existing `python-pptx` dependency; no new external service or API key.
- The editor must not alter the existing Tez Slayd theme assets or replace the current
  Mini App design.
- User editing is limited to their own archived presentation.
- Original PPTX files remain immutable; every save creates a new version.
- No merge or Alwaysdata deployment is performed as part of this phase branch.
