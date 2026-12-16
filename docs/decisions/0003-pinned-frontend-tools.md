# 0003. Frontend tools held at an older version

Date: 2026-12-16. Status: accepted, review when a blocker is gone.

## Decision

| Tool | Used | Newest | What blocks the newest |
|---|---|---|---|
| TypeScript | 6.0.3 | 7.0.2 | `typescript-eslint` 8.76.0 accepts TypeScript below 6.1 |
| ESLint | 9.39.5 | 10.17.0 | `eslint-plugin-jsx-a11y` 6.10.2 declares support up to ESLint 9 |
| jsdom | 29.1.1 | 31.3.0 | jsdom 30 and 31 need Node 24.15 or later on the Node 24 line, the laptop has 24.12 |

Dependabot ignores major updates of these tools.

## Consequence

npm reports that ESLint 9 is no longer supported. It is a development tool and is not shipped to the phone, but it gets no more fixes.

We tried ESLint 10 in a separate copy with the compatibility check switched off. It ran, and the accessibility rules still caught an image without a text alternative. Moving to ESLint 10 is therefore possible with an npm `overrides` entry.
