# AI Staff Rota Builder

An n8n workflow that builds the weekly staff rota for a small cafe or restaurant — and checks its own work. The manager posts the week's coverage needs plus staff availability, roles and max hours; an AI planner builds a fair rota, Code nodes verify coverage, double-booking, overtime and rest deterministically, gaps get a second AI fix pass plus a deterministic fill, and the workflow returns a rota document — CLEAN, or GAPS REMAIN with the uncovered shifts named.

## The problem

Most small cafes and restaurants still build the rota by hand — paper, a spreadsheet, memory. 59% of managers spend 3–10+ hours a week just on scheduling (Legion's 2025 State of the North American Hourly Workforce survey, 750+ managers and 1,200+ hourly workers), 39% still rely on paper or spreadsheets, and 40% still call or text around to fill a shift. Then one person calls in sick and the whole week unravels — and the gaps are discovered on Friday night, not on Monday morning.

## How it works

![Workflow](staff-rota-builder-wide-1080.jpg)

1. **Upload Rota Request** — the manager posts a rota request as JSON (webhook): staff with roles, availability and max hours; per-day coverage needs; rules (max 40h/week, min 11h rest, 6h shifts).
2. **Parse Request** — the request is normalised, with the Spice House demo week as defaults.
3. **Plan Rota** — Groq (gpt-oss-120b) plans a fair weekly rota as JSON.
4. **Parse Rota JSON** — the plan is parsed, with a salvage fallback.
5. **Check Coverage** — a Code node verifies every required role on every shift is filled.
6. **Check Conflicts/Overtime** — a Code node verifies availability, role match, double-booking, max hours and rest, deterministically.
7. **Route Gaps** — clean rotas go one way, rotas with issues the other.
8. **Fix Gaps / Clean Rota** — a second AI pass repairs what it can; a clean rota passes straight through.
9. **Greedy Fill** — a deterministic Code node fills any still-empty shift with a staff member who fits (role, availability, hours, rest) — the safety net for the AI's arithmetic slips.
10. **Build HTML Rota** — the final rota is re-verified deterministically and rendered as an HTML weekly table with hours per person.
11. **Respond — Rota Document** — the document comes back in seconds.

No email step, no spreadsheet step — the document is the output. Gaps nobody can cover are flagged, not hidden, and nobody is invented.

## Live test results

Tested on Spice House cafe, weekday rota Mon 30 Nov – Fri 4 Dec 2026, 6 staff (Ayesha barista, Bilal cook, Sara server, Omar cashier, Hina barista, Usman cook). 5 out of 5 outcomes exactly as expected.

| Test | Scenario | Result |
|------|----------|--------|
| A | Normal week, full availability | CLEAN — 25/25 shifts covered, nobody over max hours, no double-booking |
| B | Sara (only server) unavailable Friday | GAPS REMAIN — Friday morning server flagged uncovered, rest covered |
| C | Bilal already worked 36h | GAPS REMAIN — Bilal capped at 40h (0 new shifts), Usman took 5 morning cook shifts, 5 evening cook shifts flagged |
| D | Wednesday evening also needs a barista | GAPS REMAIN — Ayesha on one Wednesday shift only, evening barista flagged |
| E | Usman sick Wednesday | GAPS REMAIN — Wednesday morning cook covered by Bilal, evening cook flagged |

## Try it

1. Import `staff-rota-builder.json` into n8n.
2. Add a Groq credential and connect it to the Groq Chat Model node (model `openai/gpt-oss-120b`).
3. Activate the workflow and POST JSON to `/webhook/rota` with `staff`, `demand`, `rules` and `week`.
4. The HTML rota document comes back in the response.

Sample requests are in this repo (`tests/test-*.json`) with their responses (`tests/test-*.html`) — generate your own with `gen-rota-tests.py`.

## Limits

- The rota is only as coverable as the staff: gaps nobody can cover are flagged, not filled. It only knows the availability and hours you give it.
- Groq's free tier is 8K tokens/minute — leave a minute between runs if you test repeatedly.

## Built with

n8n · Groq (gpt-oss-120b) · JavaScript (Code nodes)

Part of a daily series building one real automation for small businesses, every day.
