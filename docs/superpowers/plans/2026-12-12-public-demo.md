# Independent Public Demo Deployment

User approved an independent public demo URL before 20:00 Asia/Shanghai on 2026-12-12. Preserve the original repository's main branch, Pages source and production service.

- [x] Build a static demo from the three product views in dev/local-development, reusing product.js and all local visual assets.
- [x] Add standalone navigation; do not call account, chat or matching APIs. Real-service entry opens the existing production site.
- [x] Verify the generated site under a project path at desktop and mobile sizes, including form validation, matching, profile, invitation, history and refresh.
- [ ] Commit and push build tooling to dev/local-development only.
- [ ] Create yutian11-code/pinge-shixi-demo as an independent deployment repository, publish generated files on gh-pages and enable its GitHub Pages.
- [ ] Verify the published source release, resources and browser workflow. Deliver the public URL and record deployment metadata.

Original Pages source is main at / and current account lacks admin rights. The independent repository stores generated public assets only; the original source repository remains the collaboration home. No server credentials or local database are included.

Local verification: tests/test_demo_site.py passed all 5 checks, including 320/390/1440 browser workflows. JavaScript syntax and git diff --check passed. The initial script-before-dialog startup error was corrected and browser reload/history checks passed afterward.
