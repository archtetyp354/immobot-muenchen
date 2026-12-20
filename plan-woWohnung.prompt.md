## Plan: Wo Wohnung? Audit Findings and Approval Packages

Read-only audit completed for `/Users/lukasschweins/Library/Mobile Documents/com~apple~CloudDocs/Immo-bot-wohnung`. No project files changed. Findings below are verified from source unless marked conditional.

**Recommended order after explicit approval**
1. Package A: correct misleading privacy/copy claims first (Zero-Leakage, local-only, error telemetry; application status/copy), then fix small UI behavior including radius/map feedback and ensure any third-party resources are clearly consent-gated. Preserve existing `mailto.ts`, `hvEmailFinder.ts`, Gemini model IDs, `DEFAULT_USER_ID` records, and package manifests.
2. Package B: choose Option C as default listing preview: explicit user-provided local image, stored as a bounded Blob in IndexedDB (not base64 in localStorage or server store), with fixed-ratio lazy-loaded card/detail rendering and robust fallback. Add factual privacy disclosure. Do not fetch/copy portal images by default; only consider a later, separately approved opt-in proxy after rights and portal terms are reviewed.
3. Package C: harden Connect SSRF (redirect and DNS-rebinding protection, strict private/LAN/Tailscale blocking for this route, auth/allow-list), add rate/payload controls, decide intended per-user data isolation, protect webhook/push registration, repair Telegram poll coordination/chat overwrite, cap scraper response bytes, honor source schedules, tighten diagnostics, secure data files outside synced folders, and add `/api/legal` as server-only env whitelist + no-store + JSON 404 before SPA catch-all. Select new feature work only after security/privacy changes.

**Relevant files/patterns**
- `server.ts`: Connect sync at `/api/immobot-connect/sync`, public feed/criteria reads, protected criteria writes/admin routes, analysis/webhooks/push routes, final SPA catch-all.
- `server/security.ts`: shared URL/DNS/IP validation. Do not change global LAN allowances in a way that breaks intentional LAN feed/scraping operation; create strict per-route policy where required.
- `server/store.ts`, `server/diagnostics.ts`, `server/scraperScheduler.ts`, `server/pushService.ts`: persistent secrets, body/diagnostic data, scanner cadence and Telegram/web-push.
- `index.html`, `vite.config.ts`, `dev-dist/sw.js`, `src/components/MapTab.tsx`: Google Fonts, OSM consent/attribution, Workbox runtime caches, map lifecycle/radius.
- `src/App.tsx`, `src/components/OffersTab.tsx`, `src/components/ProfileTab.tsx`, `src/components/OnboardingModal.tsx`, `src/components/ErrorReportModal.tsx`, `src/utils/clientTelemetry.ts`, `src/utils/webPush.ts`, `src/types/app.ts`, `src/utils/feedSync.ts`: copy, image/UI flow, privacy messages, error reporting, LAN/PWA state, types.

**Verification after implementation**
- Required user gates: `npx tsc --noEmit` and `npm run build` both succeed; do not edit `package.json` or `package-lock.json`.
- Targeted behavior tests: SSRF redirect/private IP/DNS tests; API auth and `/api/legal` JSON/no-store behavior; Telegram conflict and configured-chat preservation; scraper byte/cadence limits; map radius/polygon behavior; image fallback/error/lazy layout and IndexedDB deletion.
- Manual iPhone/iPad Safari and LAN `http://192.168.0.88:3000` checks for 44px targets, scroll/safe-area, notification capability messaging, map consent/attribution and offline behavior.
- Before Fujitsu deployment: confirm actual data directory is outside synced folders and Windows ACLs are restrictive; then `git pull`, `npm run build`, `pm2.cmd restart wowohnung --update-env`.

**Decisions / boundaries**
- Current audit makes no legal-status guarantees and does not invent controller addresses, AVVs, legal bases, or operator data. Any legal text must be populated from verified controller/vendor/retention facts.
- No edits begin until user approves one or more packages. Existing admin data, `DEFAULT_USER_ID`, Gemini model names, `src/utils/mailto.ts`, `server/hvEmailFinder.ts`, and package manifests remain protected.
