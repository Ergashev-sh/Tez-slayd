# Production release checklist — Stage 5

This checklist is for an authorized operator. The implementation agent does not open an Alwaysdata SSH session, inspect the live host, or deploy. A successful CI run is not production approval.

## Before release

- [ ] Confirm the intended release commit is the exact current `origin/main` SHA and its GitHub Actions **Tests** workflow is green (`node --check`, `python -m compileall -q .`, `pytest -q tests/`).
- [ ] Confirm the PR stack (#85–#88 and this PR) has been reviewed and intentionally merged in dependency order. Do not release an unmerged feature branch.
- [ ] From an authorized SSH session, verify the Alwaysdata account and application path, disk/inode quota, Python virtualenv, and that the configured WSGI site points to `/home/tezkorslayd/Tezkor-Slayd/wsgi.py` with callable `application`. Never paste or print `.env` contents.
- [ ] Run the repository backup script before activation:
  `python3 scripts/backup_production.py --app /home/tezkorslayd/Tezkor-Slayd --backup-root /home/tezkorslayd/backups/tez-slayd`.
- [ ] Inspect only the non-secret `manifest.json` fields. Require `database.integrity_check == "ok"`, `restore_test.sqlite_integrity_check == "ok"`, `restore_test.sqlite_tables_match == true`, `restore_test.application_archive_readable == true`, and `restore_test.temporary_restore == true`. Keep backup directory permissions private; never print/extract `.env` into a public location.
- [ ] Verify the deploy job's tested `TARGET_SHA` still equals `origin/main`. If it differs, skip activation. Preserve the existing `OLD_SHA` rollback trap; after any post-switch failure, verify the previous source was restored and WSGI reloaded.

## Live smoke and operator acceptance

- [ ] After an authorized deployment, verify `/health` reports ready and HTTP 200; verify `/miniapp`, design catalog, Mini App config, JavaScript assets, `slide-renderer.css`, and `slide-themes.css` return HTTP 200 with non-empty asset bodies.
- [ ] In Telegram, submit a real Mini App test order at the minimum supported 10 slides and another at the maximum 25 slides. Verify queue completion, wallet charge/refund behavior for the test account, Telegram delivery, and that the resulting 16:9 PPTX opens and its text/cards/tables/charts remain editable.
- [ ] Inspect worker memory with `ps -o pid,rss,comm -C uwsgi`. RSS is reported in KiB; require each relevant WSGI worker to remain below **61,440 KiB (60 MiB)** during/after the test. Record the observation and time, without including environment variables or process command lines that might contain secrets.
- [ ] Record release SHA, CI run URL, backup manifest path, restore-verify result, smoke results, live test order outcomes (redact Telegram/user identifiers), and RAM observation in the release record.

## Stop / rollback conditions

Stop release if backup restore verification fails, the SHA is stale, WSGI import/health/assets fail, the Mini App order or PPTX integrity/editability test fails, or a worker exceeds the RAM budget. Use the deploy workflow's `rollback_if_needed` behavior for post-switch failures and verify the previous SHA before retrying. Never manually edit the live database or expose tokens in logs.

## Scope guard

This release remains SQLite, Telegram Mini App-only, 10–25 slides, in-memory `BytesIO`, 16:9 native editable PPTX-only. No PostgreSQL, PDF, Chromium/Playwright, external image API, or synthetic cron cleanup is part of this gate.
