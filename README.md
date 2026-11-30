# LFM2.5-230M vs Claude — chess

A 230M-parameter chess model running locally on a Mac played one full game against Claude Sonnet 5.5 and one
against Claude Opus 5.5, with the cost and latency of every response recorded. It won both by checkmate.

| Game | Claude (White) | Result | Claude cost | Claude time per move | LFM time per move |
|---|---|---|---|---|---|
| 29 Nov 2026 | Claude Sonnet 5.5 | 0-1, checkmate on move 26 | $0.32 | 10.4 s | 2.6 s |
| 30 Nov 2026 | Claude Opus 5.5 | 0-1, checkmate on move 56 | $0.98 | 8.8 s | 2.2 s |

The LFM ran on the Mac's GPU (Apple MPS) at no API cost. One game per model: a demonstration, not a rating.

Videos: [`games/2026-11-29_2345_sonnet-brancas/video.mp4`](games/2026-11-29_2345_sonnet-brancas/video.mp4) and
[`games/2026-11-30_0013_opus-brancas/video.mp4`](games/2026-11-30_0013_opus-brancas/video.mp4). Each folder also has
an offline `replay.html` you can open and step through.

## How each side plays

- **Claude** (Anthropic Messages API): every move is a fresh call with the move history, the FEN, a text diagram and
  the full list of legal moves. It answers in structured JSON (`move` in SAN plus a one-line comment), with adaptive
  thinking at effort `high`. No memory between moves. An illegal move gets up to 4 retries, then the game is lost;
  there is no fallback to another model. Prices: Sonnet 5.5 $2 / $10 and Opus 5.5 $4 / $20 per million input /
  output tokens (thinking counts as output).
- **LFM2.5-230M-Chess** ([model](https://huggingface.co/mlabonne/LFM2.5-230M-Chess)): `lfm_engine.py`, a Python
  port of the official demo's engine ([Space](https://huggingface.co/spaces/mlabonne/ChessLFM)): a fixed 80-token
  prompt, a legal-move mask and a policy-guided negamax search of depth 3 (the demo's "Search" mode).

## Files per game (`games/<date>_<time>_<model>-<colour>/`)

| File | What |
|---|---|
| `meta.json` | models, settings, result |
| `moves.jsonl` | every move: FEN, latency, tokens, cost, Claude's comment and reasoning summary, the LFM's candidates and win probabilities |
| `respostas.csv` | one row per response, including retries: latency, time to first token, tokens, cost, `request_id` |
| `game.pgn` | the game in PGN with comments |
| `replay.html`, `video.mp4` | the replay page and the video |

"White wins" in the replay is the LFM's own value network applied to each position: one player's opinion, not a
neutral engine. In the 29 Nov game, "time to first token" measured the opening of the stream, not the first content
token; later games measure the first content token.

## Reproduce

Python 3.11+:

```bash
pip install -r requirements.txt
```

```bash
cp .env.example .env
```

```bash
python partida.py --model claude-opus-5-5
```

`requirements.txt` pins torch 2.15.0 and transformers 5.24.1, which fix known security issues. The recorded games
used torch 2.11.0 and transformers 5.4.0; with the newer transformers the LFM runs about 2x slower on a Mac
(about 6 s per move) because its fast convolution kernel needs the optional `causal_conv1d` package.

Options: `--model claude-sonnet-5-5|claude-opus-5-5`, `--claude-color white|black`, `--effort`, `--lfm-depth`,
`--resume games/<folder>`. Claude's replies vary between runs, so a new game will not repeat these moves.

Video (needs Playwright with Chromium or Google Chrome, and ffmpeg):

```bash
python video.py games/2026-11-30_0013_opus-brancas
```

## License

GPL-3.0 (see [`LICENSE`](LICENSE)), because `lfm_engine.py` is ported from the GPL-3.0 demo. Third-party notices:
[`NOTICE.md`](NOTICE.md). Security: [`SECURITY.md`](SECURITY.md).

Code comments are in Portuguese. By [Nest](https://nest.technology).
