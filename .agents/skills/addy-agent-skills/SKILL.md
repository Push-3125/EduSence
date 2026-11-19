---
name: addy-agent-skills
description: Production-grade engineering practices by Addy Osmani (Google Chrome). Enforces spec-driven development, verification-first (TDD), anti-rationalization tables (preventing AI excuses), and frontend UI excellence.
---

# Addy Osmani Engineering Standards & Agent Skills

Use this skill across all phases of the software development lifecycle (SDLC) to enforce rigorous engineering discipline, verification-first testing, and anti-rationalization guardrails.

## 1. The SDLC Flow
- **Define & Spec**: Write explicit, measurable specifications with acceptance criteria before touching code.
- **Plan**: Break tasks down into verifiable, atomic increments.
- **Build**: Implement incrementally with immediate feedback loops.
- **Verify**: Verification is non-negotiable. Never assume code works because "it looks correct."
- **Review & Harden**: Audit for performance, security, and edge-case resilience.

## 2. Anti-Rationalization Guardrails
AI agents often rationalize skipping verification. The following rationalizations are strictly forbidden:

| Forbidden AI Rationalization | Required Senior Engineer Action |
| :--- | :--- |
| *"The syntax looks correct, so tests will pass."* | Run the test runner directly and inspect the terminal output. |
| *"This is just a minor change, no test needed."* | Add or run a unit test asserting the changed behavior. |
| *"The existing tests pass, so my change didn't break anything."* | Add a test specifically targeting the new code path. |
| *"I'll leave error handling for later."* | Handle error and edge-case branches immediately. |

## 3. Doubt-Driven Development
- Approach your own changes with constructive skepticism.
- Ask: *"Under what conditions will this code fail?"* (e.g., null values, network timeouts, race conditions, large payloads).
- Write automated assertions that specifically attempt to break the newly introduced logic.

## 4. Frontend UI Engineering Excellence
- Optimize for Core Web Vitals (LCP, INP, CLS) from day one.
- Prevent layout shifts by giving all media and dynamic containers explicit aspect ratios.
- Enforce semantic HTML5 elements before resorting to `<div>` soup.
- Ensure all interactive elements meet WCAG accessibility standards (accessible names, visible focus states, minimum 44x44px touch targets).
