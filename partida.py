"""Partida de xadrez: um modelo Claude (API) × LFM2.5-230M-Chess (local).

Grava tudo em games/<data>_<hora>_<modelo>-<cor>/:
  moves.jsonl   um registro por lance (FEN, tempo, custo, comentário, avaliação)
  respostas.csv uma linha por resposta (cada chamada à API e cada lance do LFM):
                latência total, tempo até o 1º token, tokens e custo em US$
  game.pgn      a partida em PGN, com comentários
  replay.html   replay visual (atualiza a cada lance; abre no navegador)

Uso:
  python partida.py                              # Sonnet 5.5 de brancas
  python partida.py --model claude-opus-5-5      # Opus 5.5 de brancas
  python partida.py --claude-color black
  python partida.py --resume games/<pasta>    # continua uma partida interrompida

Partidas antigas (29/11/2026) gravaram o lado da API como "sonnet"; as novas gravam "claude". O replay lê os dois.
"""

import argparse
import csv
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

import anthropic
import chess
import chess.pgn

from lfm_engine import LFMEngine, pos_key
import replay

HERE = Path(__file__).resolve().parent

# modelo -> nome, US$ por milhão de tokens de entrada e de saída (o raciocínio conta como saída), slug da pasta.
# A Anthropic não divulga o número de parâmetros dos modelos Claude: "params" fica None.
MODELS = {
    "claude-sonnet-5-5": {"name": "Claude Sonnet 5.5", "in": 2.00, "out": 10.00, "slug": "sonnet"},
    "claude-opus-5-5": {"name": "Claude Opus 5.5", "in": 4.00, "out": 20.00, "slug": "opus"},
}
LFM_NAME = "LFM2.5-230M-Chess"
LFM_PARAMS = 230_688_512  # contado nos pesos (model.safetensors do mlabonne/LFM2.5-230M-Chess)

SYSTEM = """You are playing a game of chess against another chess engine.
Each turn you receive the current position: the move history, the FEN, a diagram and the full list of legal moves.
Think it through and pick the strongest move you can find.
Reply with JSON only:
- "move": one move copied exactly from the legal moves list (SAN notation)
- "comment": one short sentence in Brazilian Portuguese explaining the idea behind the move"""

SCHEMA = {
    "type": "object",
    "properties": {
        "move": {"type": "string"},
        "comment": {"type": "string"},
    },
    "required": ["move", "comment"],
    "additionalProperties": False,
}

CSV_FIELDS = ["ply", "lance", "jogador", "tentativa", "lance_proposto", "valido", "stop_reason",
              "latencia_s", "primeiro_token_s", "tokens_entrada", "tokens_saida", "custo_usd",
              "passes_modelo", "request_id", "erro"]


def load_api_key(env_file: Path):
    if os.environ.get("ANTHROPIC_API_KEY"):
        return
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:]
            if line.startswith("ANTHROPIC_API_KEY="):
                os.environ["ANTHROPIC_API_KEY"] = line.split("=", 1)[1].strip().strip('"').strip("'")
                return
    sys.exit(f"ANTHROPIC_API_KEY não encontrada (nem no ambiente nem em {env_file})")


def diagram(board: chess.Board) -> str:
    rows = ["  +-----------------+"]
    for rank in range(7, -1, -1):
        cells = []
        for file in range(8):
            p = board.piece_at(chess.square(file, rank))
            cells.append(p.symbol() if p else ".")
        rows.append(f"{rank + 1} | {' '.join(cells)} |")
    rows += ["  +-----------------+", "    a b c d e f g h"]
    return "\n".join(rows)


def movetext(board: chess.Board) -> str:
    if not board.move_stack:
        return ""
    game = chess.pgn.Game.from_board(board)
    exporter = chess.pgn.StringExporter(headers=False, variations=False, comments=False)
    return game.accept(exporter).rsplit(" ", 1)[0]  # tira o "*" do fim


class ClaudePlayer:
    """Sem fallback para outro modelo (de propósito): se o modelo recusar ou errar, tenta de novo e, no limite,
    perde a partida. Um fallback misturaria quem está jogando."""

    def __init__(self, model: str, color: chess.Color, effort: str):
        self.model = model
        self.price_in, self.price_out = MODELS[model]["in"] / 1e6, MODELS[model]["out"] / 1e6
        self.color = color
        self.effort = effort
        self.client = anthropic.Anthropic(max_retries=6, timeout=900)

    def user_message(self, board: chess.Board, illegal: list[str]) -> str:
        me = "White" if self.color == chess.WHITE else "Black"
        legal = [board.san(m) for m in board.legal_moves]
        hist = movetext(board) or "(none — this is the first move of the game)"
        last = board.peek() if board.move_stack else None
        parts = [
            f"You are playing {me}. Move {board.fullmove_number}, {me} to move.",
            f"Moves so far: {hist}",
        ]
        if last is not None:
            tmp = board.copy()
            tmp.pop()
            parts.append(f"Opponent's last move: {tmp.san(last)}")
        parts += [
            f"FEN: {board.fen()}",
            "Board (uppercase = White, lowercase = Black, White at the bottom):\n" + diagram(board),
            f"Legal moves ({len(legal)}): {', '.join(legal)}",
        ]
        if illegal:
            parts.append("Note: you already proposed " + ", ".join(f'"{m}"' for m in illegal)
                         + " in this position and it is not a legal move. Pick one from the list.")
        return "\n\n".join(parts)

    def call(self, board: chess.Board, illegal: list[str]) -> dict:
        t0 = time.perf_counter()
        ttft = None
        with self.client.messages.stream(
            model=self.model,
            max_tokens=64000,
            system=SYSTEM,
            thinking={"type": "adaptive", "display": "summarized"},
            # effort sempre explícito: o padrão do Opus 5.5 é medium, o do Sonnet 5.5 é high
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": self.user_message(board, illegal)}],
        ) as stream:
            for event in stream:
                # 1º token = primeiro pedaço de conteúdo (raciocínio ou texto), não a abertura do stream
                if ttft is None and event.type in ("content_block_delta", "text", "thinking"):
                    ttft = time.perf_counter() - t0
            msg = stream.get_final_message()
            try:
                request_id = stream.response.headers.get("request-id")
            except AttributeError:
                request_id = getattr(msg, "_request_id", None)
        latency = time.perf_counter() - t0
        u = msg.usage
        tin = (u.input_tokens or 0) + (getattr(u, "cache_creation_input_tokens", 0) or 0) \
            + (getattr(u, "cache_read_input_tokens", 0) or 0)
        tout = u.output_tokens or 0
        thinking = "\n\n".join(b.thinking for b in msg.content if b.type == "thinking" and b.thinking)
        text = next((b.text for b in msg.content if b.type == "text"), "")
        return {
            "latency": latency, "ttft": ttft, "tokens_in": tin, "tokens_out": tout,
            "cost": tin * self.price_in + tout * self.price_out, "stop_reason": msg.stop_reason,
            "thinking": thinking, "text": text, "request_id": request_id,
        }

    def play(self, board: chess.Board, max_attempts=4):
        attempts, illegal = [], []
        for n in range(1, max_attempts + 1):
            try:
                r = self.call(board, illegal)
            except (anthropic.APIConnectionError, anthropic.RateLimitError, anthropic.InternalServerError) as e:
                attempts.append({"attempt": n, "error": f"{type(e).__name__}: {e}"[:300],
                                 "latency": 0, "ttft": None, "tokens_in": 0, "tokens_out": 0, "cost": 0})
                print(f"  ! erro da API ({type(e).__name__}), tentando de novo em 30 s", flush=True)
                time.sleep(30)
                continue
            move, comment, proposed = None, "", None
            if r["stop_reason"] not in ("refusal", "max_tokens"):
                try:
                    data = json.loads(r["text"])
                    proposed, comment = str(data.get("move", "")).strip(), str(data.get("comment", "")).strip()
                    try:
                        move = board.parse_san(proposed)
                    except ValueError:
                        move = chess.Move.from_uci(proposed) if len(proposed) in (4, 5) else None
                        if move not in board.legal_moves:
                            move = None
                except (json.JSONDecodeError, ValueError):
                    pass
            r.update({"attempt": n, "proposed": proposed, "valid": move is not None, "comment": comment})
            attempts.append(r)
            if move is not None:
                return move, attempts
            if proposed:
                illegal.append(proposed)
            print(f"  ! tentativa {n} inválida ({r['stop_reason']}, proposto: {proposed!r})", flush=True)
        return None, attempts


def result_text(outcome, forfeit_color=None, claude_name="Claude"):
    if forfeit_color is not None:
        return ("0-1" if forfeit_color == chess.WHITE else "1-0"), f"{claude_name} não conseguiu dar um lance legal"
    if outcome is None:
        return "*", "limite de lances"
    names = {
        chess.Termination.CHECKMATE: "xeque-mate", chess.Termination.STALEMATE: "afogamento",
        chess.Termination.INSUFFICIENT_MATERIAL: "material insuficiente",
        chess.Termination.SEVENTYFIVE_MOVES: "regra dos 75 lances", chess.Termination.FIVEFOLD_REPETITION: "5 repetições",
        chess.Termination.FIFTY_MOVES: "regra dos 50 lances", chess.Termination.THREEFOLD_REPETITION: "3 repetições",
    }
    return outcome.result(), names.get(outcome.termination, outcome.termination.name)


def api_side(r: dict):
    """O registro do lado da API: "claude" nas partidas novas, "sonnet" nas de 29/11."""
    return r.get("claude") or r.get("sonnet")


def write_pgn(out: Path, meta: dict, records: list[dict]):
    claude_name = meta["claude"]["name"]
    game = chess.pgn.Game()
    game.headers.update({
        "Event": f"{claude_name} x {LFM_NAME}", "Site": "local",
        "Date": meta["started_at"][:10].replace("-", "."), "Round": "1",
        "White": meta["white"], "Black": meta["black"], "Result": meta.get("result", "*"),
    })
    if meta.get("termination"):
        game.headers["Termination"] = meta["termination"]
    node = game
    for r in records:
        node = node.add_variation(chess.Move.from_uci(r["uci"]))
        if r["player"] in ("claude", "sonnet"):
            s = api_side(r)
            node.comment = f"{s['comment']} [{r['latency_s']:.1f}s, ${s['cost_usd']:.4f}]"
        else:
            l = r["lfm"]
            node.comment = f"LFM: vitória {l['winprob'] * 100:.0f}% [{r['latency_s']:.1f}s, {l['nodes']} passes]"
    (out / "game.pgn").write_text(str(game) + "\n")


def save_meta(out, meta):
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))


def upgrade_meta(meta: dict) -> dict:
    """Partidas de 29/11: o lado da API era "sonnet"; passa a "claude" sem perder nada."""
    if "claude" not in meta and "sonnet" in meta:
        s = meta["sonnet"]
        m = MODELS.get(s["model"], {"name": s["model"]})
        meta["claude"] = {**s, "name": m["name"], "params": None}
        meta["claude_color"] = meta.get("sonnet_color", "white")
    meta.setdefault("lfm", {}).setdefault("name", LFM_NAME)
    meta["lfm"].setdefault("params", LFM_PARAMS)
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="claude-sonnet-5-5", choices=sorted(MODELS))
    ap.add_argument("--claude-color", "--sonnet-color", dest="claude_color", choices=["white", "black"], default="white")
    ap.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--lfm-depth", type=int, default=3)
    ap.add_argument("--max-plies", type=int, default=400)
    ap.add_argument("--resume", type=Path)
    ap.add_argument("--env-file", type=Path, default=Path(".env"))  # o .env da pasta (nunca vai para o git)
    args = ap.parse_args()

    load_api_key(args.env_file)

    if args.resume:
        out = args.resume.resolve()
        meta = upgrade_meta(json.loads((out / "meta.json").read_text()))
        records = [json.loads(l) for l in (out / "moves.jsonl").read_text().splitlines() if l.strip()]
        claude_color = chess.WHITE if meta["claude_color"] == "white" else chess.BLACK
    else:
        m = MODELS[args.model]
        claude_color = chess.WHITE if args.claude_color == "white" else chess.BLACK
        stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
        out = HERE / "games" / f"{stamp}_{m['slug']}-{'brancas' if claude_color else 'pretas'}"
        out.mkdir(parents=True, exist_ok=True)
        meta = {
            "started_at": dt.datetime.now().isoformat(timespec="seconds"),
            "claude_color": "white" if claude_color else "black",
            "white": m["name"] if claude_color else LFM_NAME,
            "black": LFM_NAME if claude_color else m["name"],
            "claude": {"model": args.model, "name": m["name"], "params": None, "effort": args.effort,
                       "thinking": "adaptive", "price_in_per_mtok": m["in"], "price_out_per_mtok": m["out"]},
            "lfm": {"repo": "mlabonne/LFM2.5-230M-Chess", "name": LFM_NAME, "params": LFM_PARAMS,
                    "mode": f"search depth {args.lfm_depth}, top 6 / root 12"},
            "status": "em andamento",
        }
        records = []
        with open(out / "respostas.csv", "w", newline="") as f:
            csv.writer(f).writerow(CSV_FIELDS)

    claude_name = meta["claude"]["name"]
    short = claude_name.replace("Claude ", "")
    print(f"Pasta: {out}", flush=True)
    print(f"{claude_name} ({meta['claude_color']}, effort {meta['claude']['effort']}) × {LFM_NAME}", flush=True)
    print("Carregando o LFM...", flush=True)
    lfm = LFMEngine(depth=args.lfm_depth)
    meta["lfm"]["device"] = lfm.device
    claude = ClaudePlayer(meta["claude"]["model"], claude_color, meta["claude"]["effort"])

    board, seen, hist = chess.Board(), {}, []
    for r in records:  # retomada
        seen[pos_key(board)] = seen.get(pos_key(board), 0) + 1
        board.push_uci(r["uci"])
        hist.append(r["uci"])

    save_meta(out, meta)
    replay.build(out)
    forfeit = None

    while board.outcome(claim_draw=True) is None and len(board.move_stack) < args.max_plies:
        ply = len(board.move_stack) + 1
        label = f"{board.fullmove_number}{'.' if board.turn == chess.WHITE else '...'}"
        reps = seen.get(pos_key(board), 0)
        csv_rows = []
        if board.turn == claude_color:
            move, attempts = claude.play(board)
            for a in attempts:
                csv_rows.append({
                    "ply": ply, "lance": label, "jogador": "claude", "tentativa": a["attempt"],
                    "lance_proposto": a.get("proposed") or "", "valido": a.get("valid", False),
                    "stop_reason": a.get("stop_reason", ""), "latencia_s": round(a["latency"], 3),
                    "primeiro_token_s": round(a["ttft"], 3) if a.get("ttft") is not None else "",
                    "tokens_entrada": a["tokens_in"], "tokens_saida": a["tokens_out"],
                    "custo_usd": round(a["cost"], 6), "passes_modelo": "",
                    "request_id": a.get("request_id") or "", "erro": a.get("error", ""),
                })
            with open(out / "respostas.csv", "a", newline="") as f:
                csv.DictWriter(f, CSV_FIELDS).writerows(csv_rows)
            if move is None:
                forfeit = claude_color
                break
            last = attempts[-1]
            rec_extra = {
                "player": "claude",
                "latency_s": round(sum(a["latency"] for a in attempts), 3),
                "claude": {
                    "comment": last["comment"], "thinking": last["thinking"],
                    "ttft_s": round(last["ttft"], 3) if last["ttft"] is not None else None,
                    "tokens_in": sum(a["tokens_in"] for a in attempts),
                    "tokens_out": sum(a["tokens_out"] for a in attempts),
                    "cost_usd": round(sum(a["cost"] for a in attempts), 6),
                    "attempts": len(attempts),
                    "illegal": [a["proposed"] for a in attempts if a.get("proposed") and not a.get("valid")],
                },
            }
        else:
            t0 = time.perf_counter()
            uci, info = lfm.choose(board, reps, hist, seen)
            latency = time.perf_counter() - t0
            move = chess.Move.from_uci(uci)
            csv_rows.append({
                "ply": ply, "lance": label, "jogador": "lfm", "tentativa": 1, "lance_proposto": uci,
                "valido": True, "stop_reason": "", "latencia_s": round(latency, 3), "primeiro_token_s": "",
                "tokens_entrada": "", "tokens_saida": "", "custo_usd": 0, "passes_modelo": info["nodes"],
                "request_id": "", "erro": "",
            })
            with open(out / "respostas.csv", "a", newline="") as f:
                csv.DictWriter(f, CSV_FIELDS).writerows(csv_rows)
            info["candidates"] = info["candidates"][:6]
            rec_extra = {"player": "lfm", "latency_s": round(latency, 3), "lfm": info}

        san = board.san(move)
        mover = board.turn
        seen[pos_key(board)] = seen.get(pos_key(board), 0) + 1
        board.push(move)
        hist.append(move.uci())
        # avaliação neutra-ish da posição resultante, pela rede de valor do LFM (perspectiva das brancas)
        wp = lfm.static_winprob(board, seen.get(pos_key(board), 0), hist)
        eval_white = wp if board.turn == chess.WHITE else 1 - wp

        rec = {"ply": ply, "label": label, "side": "white" if mover == chess.WHITE else "black",
               "san": san, "uci": move.uci(), "fen": board.fen(), "eval_white": round(eval_white, 4),
               "time": dt.datetime.now().isoformat(timespec="seconds"), **rec_extra}
        records.append(rec)
        with open(out / "moves.jsonl", "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        write_pgn(out, meta, records)
        replay.build(out)

        if rec["player"] == "claude":
            s = rec["claude"]
            print(f"{label} {san:<7} {short:<11} {rec['latency_s']:6.1f}s  1º token {s['ttft_s'] or 0:4.1f}s  "
                  f"{s['tokens_in']:>5} in / {s['tokens_out']:>6} out  ${s['cost_usd']:.4f}  | {s['comment']}", flush=True)
        else:
            l = rec["lfm"]
            print(f"{label} {san:<7} {'LFM':<11} {rec['latency_s']:6.1f}s  {l['nodes']:>4} passes  "
                  f"vitória {l['winprob'] * 100:3.0f}%", flush=True)

    result, termination = result_text(board.outcome(claim_draw=True), forfeit, claude_name)
    meta.update({"result": result, "termination": termination, "status": "encerrada",
                 "finished_at": dt.datetime.now().isoformat(timespec="seconds")})
    save_meta(out, meta)
    write_pgn(out, meta, records)
    replay.build(out)
    c_recs = [r for r in records if r["player"] in ("claude", "sonnet")]
    l_recs = [r for r in records if r["player"] == "lfm"]
    total_cost = sum(api_side(r)["cost_usd"] for r in c_recs)
    print(f"\nResultado: {result} ({termination})")
    if c_recs:
        print(f"{short}: {len(c_recs)} lances, US$ {total_cost:.4f}, "
              f"média {sum(r['latency_s'] for r in c_recs) / len(c_recs):.1f}s/lance")
    if l_recs:
        print(f"LFM:    {len(l_recs)} lances, US$ 0 (local, {lfm.device}), "
              f"média {sum(r['latency_s'] for r in l_recs) / len(l_recs):.1f}s/lance")
    print(f"Arquivos em {out}")


if __name__ == "__main__":
    main()
