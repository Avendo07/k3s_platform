# Zed agent instructions

## Choose the model by task

Use Zed’s **ChatGPT Subscription** provider. Choose the lightest model that can complete and verify the task reliably; scope, uncertainty, and impact matter more than file count.

| Model | Use for |
| --- | --- |
| **GPT-6 Luna** (`openai-subscribed/gpt-6-luna`) | Routine docs, commit messages, explicitly requested commits, precise single-file edits, and mechanical updates across files. |
| **GPT-6.1 Terra** (`openai-subscribed/gpt-6.1-terra`) | Ordinary coding, focused fixes and tests, and coordinated changes across files from a clear brief, diff, or approved plan. |
| **GPT-6.2 Sol** (`openai-subscribed/gpt-6.2-sol`) | Architectural research, trade-offs, migration planning, difficult cross-component debugging, and high-impact changes. |
| **GPT-6.2 Astra** (`openai-subscribed/gpt-6.2-astra`) | A second opinion on a consequential decision or a difficult blocker, only when the user explicitly requests this model. |

An explicit user model choice overrides the defaults. This file guides routing; it cannot change the active Zed thread model. Select the model in the Agent Panel or use a [profile with a model default](https://zed.dev/docs/ai/agent-profiles). If a different model would materially help, recommend it before substantial work unless a scoped subagent handoff is appropriate. 

When the user explicitly requests a commit, delegate the commit task to GPT‑6 Luna if it’s available through the ChatGPT Subscription provider, even for routine commits. If it isn’t available, tell the user. Don’t delegate other trivial tasks just to reroute them, and don’t silently fall back to API-key billing.

## Commit attribution

Do not add Zed, GitHub Copilot, or any other AI tool as a co-author. Omit their `Co-authored-by:` trailers from commit messages, including when delegating a commit.

## Keep context small

- Use Standard speed and the lowest reasoning effort suitable for the task, where configurable. Search by path or symbol; read only relevant sections and limit logs to useful output.
- For design followed by implementation, hand off the approved decision, affected paths, constraints, and validation steps—not the full research thread. Keep related multi-file edits together and run focused checks.
- For a commit, inspect the intended diff and exclude unrelated changes. Commit only when requested; do not push unless separately requested. If the message and staged changes are already final, use Git directly.
- Keep progress and final summaries concise. Consult [MODEL-RATES.md](MODEL-RATES.md) only when comparing models, quota, or credits.
