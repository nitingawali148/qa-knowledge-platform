# QA Test Strategy - Claims Platform (Sample)

## Test levels

| Level | Owner | Tooling | Gate |
|---|---|---|---|
| Unit | Developers | pytest, Jest | 80% line coverage on changed files |
| API | SDET | pytest + requests | All P1 API tests green on every PR |
| UI end-to-end | SDET | Playwright (TypeScript) | Smoke suite green before deploy |
| LLM / RAG quality | AI Quality Analyst | DeepEval | G-Eval >= 0.7, Relevancy >= 0.8, Faithfulness >= 0.85 |

## Locator policy (UI automation)

Prefer `getByRole` and `getByTestId` locators. CSS selectors are allowed only for elements without a role or test id. XPath is not allowed in new tests. Hard waits (`waitForTimeout`, `Thread.sleep`) are forbidden; use web-first assertions and explicit waits.

## Defect severity

- **S1 Critical**: data loss, wrong money movement, security breach, or full outage. Fix before release.
- **S2 Major**: core flow blocked with no workaround.
- **S3 Minor**: core flow impaired with a workaround.
- **S4 Trivial**: cosmetic.

## Environments

- `dev`: deployed on every merge, synthetic data only.
- `staging`: nightly deploy, anonymised production snapshot refreshed weekly.
- `prod`: release train every second Tuesday; smoke suite runs post-deploy.

## Entry and exit criteria for a release

Entry: all stories code-complete, unit and API suites green, test data loaded in staging.
Exit: no open S1/S2 defects, regression pass rate >= 98%, LLM quality gate green in CI, performance P95 for claim submission under 800 ms.
