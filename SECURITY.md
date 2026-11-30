# Security

Please report vulnerabilities privately through GitHub's **Report a vulnerability** button (Security tab of this
repository), not in a public issue.

- **No secrets in the repo.** The API key is read only from the `ANTHROPIC_API_KEY` environment variable or a local
  `.env` file, which is git-ignored. The key is never written to any output file.
- **What the game files contain**: moves, positions, timings, token counts, costs, Anthropic `request_id`s, Claude's
  comment on each move and the summary of its reasoning that the API returns. No keys, no account details.
- **No telemetry.** The code calls only the Anthropic API and Hugging Face (to download the open model).
- The replay HTML runs no external scripts; fonts are embedded.
