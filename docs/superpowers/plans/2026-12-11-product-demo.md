# Product Demo Implementation Plan

> **For agentic workers:** Execute in this chat with the executing-plans workflow. The user explicitly requested planning followed by implementation.

**Goal:** Replace the default entry with a polished product landing page and a clickable home -> request -> results Demo.

**Architecture:** Add three product views to the existing HTML shell, assets/product.css, assets/product.js and assets/demo-data.js. Extend the existing navigation controller; reuse FastAPI static assets and the existing guest matching flow.

**Tech Stack:** HTML, CSS, vanilla JavaScript, Lucide, FastAPI, Playwright.

**Spec:** docs/superpowers/specs/2026-12-11-product-demo-design.md

## Global Constraints

- Work on dev/local-development.
- Label all example people and simulated invitations; no example writes to production APIs.
- Preserve authentication, old deep links and real matching privacy.
- Responsive widths: 320, 390, 768, 1440. Respect reduced motion.
- Keep new assets local and list them in deploy/update.py.

## Review Focus

- Browser history and refresh restore the visible step and editable draft.
- Unknown or expired storage values fall back to a usable page.
- Switching directions changes the candidate set; tags influence ordering.
- Leaving the loading step cannot produce a late navigation.
- Existing discovery, authentication and real matching remain reachable.

## Task 1: Landing Page and Navigation

- [x] Add product markup, scoped visual tokens, hero asset and working CTA/navigation.
- [x] Make root default to home, preserve old deep links and integrate hideAllViews.
- [x] Verify desktop/mobile initial content and legacy navigation.

## Task 2: Request and Matching Demo

- [x] Add three example scenarios and deterministic direction/topic matching.
- [x] Implement short request form, validation, draft restore and selected-topic controls.
- [x] Implement results, edit/retry, person dialog and simulated invitation.
- [x] Bridge explicit real matching to PingoMatchPreview.start().
- [x] Verify no example writes, history, reload, validation and cancelled loading.

## Task 3: Verification and Delivery

- [x] Update upload manifest and README with local/Demo links.
- [x] Run syntax checks, matching/SEO regressions and focused browser tests.
- [x] Review screenshots and fix overflow or broken interactions.
- [x] Start the local service, open the preview and report production publishing status accurately.

## Verification Record

- 89 backend checks passed.
- 30 legacy browser scenarios passed after preserving the explicit community entry.
- 8 product browser scenarios passed on the final product implementation, including 320/390/768/1440 layouts, invitation simulation, history deep links and mandatory direction handoff.
- Initial failures: free-access copy check, shrinking 320px header, invalid-draft URL fallback. All corrected and verified. Review findings for history links and missing real-match direction were fixed with regression coverage.
- JavaScript syntax checks and git diff --check passed.
- Final direct-search clear normalization verified with 14 related browser checks (24 deselected); final independent review reported no remaining findings.
- Local server: http://127.0.0.1:8000/; demo: http://127.0.0.1:8000/?demo=1.
- Generated a verified 53-file deployment archive plus SHA256 manifest at outputs/pinge-shixi-product-demo.tar.gz.
- User selected local acceptance first; production deployment is deferred until they supply access information.
