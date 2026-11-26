# AI Staff Rota Builder — tests (run after import + activation)

Workflow: AI Staff Rota Builder
- Workflow ID: eBjpx8cO06GcqdlT (n8n 2.47.7, activeVersionId 1183a184-050c-4e33-894b-4ccd30655214)
- Editor: https://chuck-jumbo-compress.ngrok-free.dev/workflow/eBjpx8cO06GcqdlT
- Webhook: POST https://chuck-jumbo-compress.ngrok-free.dev/webhook/rota
  (JSON: staff + demand + rules + week; returns an HTML rota document)
- 14 nodes: README Note → Webhook (Upload Rota Request) → Parse Request →
  Plan Rota (AI Agent + Groq) → Parse Rota JSON → Check Coverage →
  Check Conflicts/Overtime → Route Gaps (IF) → Fix Gaps (AI Agent) /
  Clean Summary (Set) → Greedy Fill → Build HTML Rota →
  Respond — Rota Document. Groq Chat Model (openai/gpt-oss-120b, maxTokens 8000).
- Demo: Spice House cafe, weekday rota Mon 30 Nov - Fri 4 Dec 2026.
  6 staff, max 40h/week, min 11h rest, morning 08:00-14:00 (6h),
  evening 14:00-20:00 (6h). Per-day coverage (server/cashier only on
  the days they work — see rota-tests.json).
- Limit: the rota is only as coverable as the staff; gaps that no one
  can cover are flagged in the document, not hidden.

## Live tests (5, run 2026-11-26 ~10:36-10:42 PST, all HTTP 200, all success)

- A normal week → CLEAN, 0 uncovered shifts. 25/25 shifts covered.
  Ayesha 30h/40, Bilal 30h/40, Sara 24h/30, Omar 18h/25, Hina 24h/35,
  Usman 30h/40. No double-booking, no overtime. Execution 153.
- B Sara unavailable Friday → GAPS REMAIN, 1 gap: Friday morning
  server UNCOVERED (Sara is the only server, no backup). Everything
  else covered. Execution 154.
- C Bilal already worked 36h → GAPS REMAIN, 5 gaps: Bilal capped at
  40h (0 new shifts), Usman took all 5 morning cook shifts (30h),
  all 5 evening cook shifts UNCOVERED — genuinely uncoverable
  (Bilal cannot work, Usman cannot do morning + evening same day).
  Execution 155.
- D Wednesday evening also needs a barista → GAPS REMAIN, 1 gap:
  Ayesha on Wednesday morning only, Wednesday evening barista
  UNCOVERED (Hina unavailable Wed, Ayesha cannot do both shifts).
  Double-booking resolved, not hidden. Execution 156.
- E Usman sick Wednesday → GAPS REMAIN, 1 gap: Wednesday morning
  cook covered by Bilal, Wednesday evening cook UNCOVERED (Usman
  sick, Bilal cannot do both shifts same day). Execution 157.

Verdict rule: any coverage gap, availability violation, double-booking,
overtime or rest violation → GAPS REMAIN; otherwise CLEAN. 5/5 outcomes
match their expected behaviour.

## Build problems found and fixed (do not repeat)

1. Respond to Webhook is NOT supported in form-trigger workflows (n8n 2.47.7)
   — same as the Auditor. Plain Webhook node (path "rota", responseMode
   "responseNode") + Respond to Webhook (text/html).
2. Build HTML Rota expected the rota as an object with a `rota` field, but
   Clean Rota passes a bare JSON array string — the first test returned an
   EMPTY rota (all UNCOVERED) while the planner had built a full one.
   Fixed: parse both shapes (array directly, or object.rota).
3. Groq maxTokens 2000 breaks the LangChain agent node: Plan Rota returned
   an EMPTY output twice (the agent needs room for its reasoning before
   the answer). Reverted to 8000 — the proven Auditor value. Do NOT lower
   maxTokens for agent nodes to save tokens.
4. Availability was NOT deterministically checked: the planner assigned Sara
   to a Friday shift she was unavailable for, and the checks passed it as
   CLEAN. Added availability + role checks to Check Conflicts/Overtime AND
   to Build HTML Rota's final checks (a person assigned on a day they are
   not available, or in a role that is not theirs, is now an issue).
5. Test data was uncoverable twice: (a) the original 7-day demand needed
   49 role-shifts vs 32 shifts of staff capacity — corrected to a Mon-Fri
   week with per-day coverage (25 shifts); (b) Usman was listed off
   Fridays, which made Friday evening cook structurally uncoverable
   (Bilal is the only other cook and works Friday morning) — Usman is now
   available Fridays. The workflow was right both times; the data was wrong.
6. Groq free tier is 8K TPM: running the 5 tests back-to-back 429'd
   (limit 8000, used 7651, requested 6500). Space test runs 70s+ apart.
7. Greedy Fill node added after the AI fix pass: a deterministic Code node
   that fills any still-empty shift with a staff member who fits (role,
   availability, hours, rest) — the safety net for the AI's arithmetic
   slips. It correctly found "no fillable gaps" in tests B-E (the gaps
   there are genuinely uncoverable).
8. Startup activation does NOT recreate `webhook_entity` rows. Manually
   inserted: (workflowId, 'rota', 'POST', 'Upload Rota Request').
   Re-check the row before the 21:00 run; re-insert if missing.
9. The n8n process died mid-build (VM restart) — repair.sh recovered it
   (STACK OK). Always re-check the tunnel before the 21:00 run.

DB backup: ~/workspace/n8n-stack/database.sqlite.bak-2026-11-26-staff-rota
