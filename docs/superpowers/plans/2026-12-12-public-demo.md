# Independent Public Demo Deployment

User approved an independent public demo URL before 20:00 Asia/Shanghai on 2026-12-12. Preserve the original repository's main branch, Pages source and production service.

- [x] Build a static demo from the three product views in dev/local-development, reusing product.js and all local visual assets.
- [x] Add standalone navigation; do not call account, chat or matching APIs. Real-service entry opens the existing production site.
- [x] Verify the generated site under a project path at desktop and mobile sizes, including form validation, matching, profile, invitation, history and refresh.
- [x] Commit and push build tooling to dev/local-development only.
- [x] Create yutian11-code/pinge-shixi-demo as an independent deployment repository, publish generated files on gh-pages and enable its GitHub Pages.
- [x] Verify the published source release, resources and browser workflow. Deliver the public URL and record deployment metadata.

Original Pages source is main at / and current account lacks admin rights. The independent repository stores generated public assets only; the original source repository remains the collaboration home. No server credentials or local database are included.

Local verification: tests/test_demo_site.py passed all 5 checks, including 320/390/1440 browser workflows. JavaScript syntax and git diff --check passed. The initial script-before-dialog startup error was corrected and browser reload/history checks passed afterward.

## Published Result

- URL: https://yutian11-code.github.io/pinge-shixi-demo/
- Quick start: https://yutian11-code.github.io/pinge-shixi-demo/?demo=1
- Source development commit: b5c00061a9cd4b72d589d75a28512b84b175aef1.
- Deployment repository: https://github.com/yutian11-code/pinge-shixi-demo.
- Deployment branch: gh-pages; deployment commit: 15622417327d6e821f0624394742c926497fe194.
- GitHub Pages build completed at 2026-12-12 12:48:28 Asia/Shanghai, before the 20:00 deadline.
- Checked 14 public resource hashes against release.json and verified homepage HTTP 200 without authentication.
- Verified the published browser flow through matching and invitation simulation, including refresh recovery and mobile framing.
- Original main branch and production health release both remain 10fdc93da3fab7747275d314d983e19af58a715b. Original Pages remains sourced from main; no production deployment was performed.
