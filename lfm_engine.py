# SPDX-License-Identifier: GPL-3.0-or-later
# Ported to Python from the JavaScript engine of the Hugging Face Space mlabonne/ChessLFM (GPL-3.0),
# https://huggingface.co/spaces/mlabonne/ChessLFM . Distributed under the same license; see LICENSE.
"""LFM2.5-230M-Chess rodando local, no mesmo modo "Search" do demo oficial.

Porte para Python/transformers do motor do Space mlabonne/ChessLFM (bundle JS):
prompt fixo de 80 tokens, 64 faixas de probabilidade de vitória, máscara de
lances legais e negamax de profundidade 3 guiado pela política (raiz top 12,
nós internos top 6). Segundo o card do modelo, esse modo joga perto de 2000 Elo.
"""

import json

import chess
import torch
from huggingface_hub import hf_hub_download
from transformers import AutoModelForCausalLM

REPO = "mlabonne/LFM2.5-230M-Chess"
# índice = bits K=8, Q=4, k=2, q=1 (mesma ordem do spec do modelo)
CASTLING = ["-", "q", "k", "kq", "Q", "Qq", "Qk", "Qkq",
            "K", "Kq", "Kk", "Kkq", "KQ", "KQq", "KQk", "KQkq"]
PIECE_VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def pos_key(board: chess.Board) -> str:
    """Posição sem relógios (4 primeiros campos do FEN), usada para repetição."""
    return " ".join(board.fen().split()[:4])


class LFMEngine:
    def __init__(self, device=None, depth=3, top_k=6, root_top_k=12):
        if device is None:
            device = "mps" if torch.backends.mps.is_available() else (
                "cuda" if torch.cuda.is_available() else "cpu")
        self.device = device
        self.depth, self.top_k, self.root_top_k = depth, top_k, root_top_k
        self.model = AutoModelForCausalLM.from_pretrained(REPO, dtype=torch.float32).to(device).eval()
        with open(hf_hub_download(REPO, "token_ids.json")) as f:
            self.tok = json.load(f)
        self.value_ids = torch.tensor([self.tok[f"<v:{i}>"] for i in range(64)], device=device)
        self.bestmove_id = self.tok["<|bestmove|>"]
        self.value_cache: dict[str, float] = {}
        self.board_cache: dict[str, tuple[float, list[tuple[str, float]]]] = {}
        self.nodes = 0

    # ---------- prompt e passes ----------

    def prompt(self, board: chess.Board, reps: int, hist: list[str]) -> list[int]:
        f = board.fen().split()
        cells = "".join("." * int(c) if c.isdigit() else c for c in f[0].replace("/", ""))
        bits = 0
        if f[2] != "-":
            for c in f[2]:
                bits |= {"K": 8, "Q": 4, "k": 2, "q": 1}[c]
        ep = "-" if f[3] == "-" else f[3][0]
        toks = ["<|pos|>"] + [f"<c:{c}>" for c in cells]
        toks += [f"<stm:{f[1]}>", f"<cast:{CASTLING[bits]}>", f"<ep:{ep}>",
                 f"<hm:{min(int(f[4]), 100) // 4}>", f"<rep:{min(max(reps, 0), 2)}>", "<|hist|>"]
        h = hist[-8:]
        toks += ["<m:0000>"] * (8 - len(h)) + [f"<m:{m}>" for m in h] + ["<|eval|>"]
        assert len(toks) == 80, len(toks)
        return [self.tok[t] for t in toks]

    @torch.no_grad()
    def _last_logits(self, batch: list[list[int]]) -> torch.Tensor:
        x = torch.tensor(batch, device=self.device)
        return self.model(input_ids=x).logits[:, -1, :].float()

    def _eval_batch(self, items, with_moves: bool):
        """items = [(cache_key, prompt_ids, legal_ucis)]; preenche os caches."""
        logits = self._last_logits([p for _, p, _ in items])
        bins = torch.argmax(logits[:, self.value_ids], dim=-1).tolist()
        self.nodes += len(items)
        for (k, _, _), b in zip(items, bins):
            self.value_cache[k] = (b + 0.5) / 64
        if not with_moves:
            return
        lg = self._last_logits([p + [int(self.value_ids[b]), self.bestmove_id]
                                for (_, p, _), b in zip(items, bins)])
        for i, (k, _, legal) in enumerate(items):
            ids = torch.tensor([self.tok[f"<m:{u}>"] for u in legal], device=self.device)
            probs = torch.softmax(lg[i, ids], dim=-1).tolist()
            priors = sorted(zip(legal, probs), key=lambda t: -t[1])
            self.board_cache[k] = (self.value_cache[k], priors)

    @staticmethod
    def _key(board, hist):
        return pos_key(board) + "|" + ",".join(hist[-8:])

    @staticmethod
    def terminal(board: chess.Board):
        if board.is_checkmate():
            return 0.0
        if board.is_game_over(claim_draw=True):
            return 0.5
        return None

    def evaluate_value(self, board, hist, reps=0) -> float:
        k = self._key(board, hist)
        if k not in self.value_cache:
            self._eval_batch([(k, self.prompt(board, reps, hist), None)], with_moves=False)
        return self.value_cache[k]

    def evaluate_board(self, board, hist, reps=0):
        k = self._key(board, hist)
        if k not in self.board_cache:
            legal = [m.uci() for m in board.legal_moves]
            self._eval_batch([(k, self.prompt(board, reps, hist), legal)], with_moves=True)
        return self.board_cache[k]

    def _prefetch(self, board, hist, moves, with_moves):
        """Avalia em lote os filhos de `board` (mesmo resultado, menos chamadas ao GPU)."""
        cache = self.board_cache if with_moves else self.value_cache
        pending, seen_keys = [], set()
        for u in moves:
            board.push_uci(u)
            hist.append(u)
            k = self._key(board, hist)
            if k not in cache and k not in seen_keys and self.terminal(board) is None:
                legal = [m.uci() for m in board.legal_moves] if with_moves else None
                pending.append((k, self.prompt(board, 0, hist), legal))
                seen_keys.add(k)
            hist.pop()
            board.pop()
        if pending:
            self._eval_batch(pending, with_moves)

    # ---------- busca (igual ao demo) ----------

    def negamax(self, board, hist, depth, alpha, beta) -> float:
        t = self.terminal(board)
        if t is not None:
            return t
        if depth <= 0:
            return self.evaluate_value(board, hist)
        _, priors = self.evaluate_board(board, hist)
        children = [u for u, _ in priors[: self.top_k]]
        self._prefetch(board, hist, children, with_moves=depth - 1 > 0)
        best = 0.0
        for u in children:
            board.push_uci(u)
            hist.append(u)
            score = 1 - self.negamax(board, hist, depth - 1, 1 - beta, 1 - alpha)
            hist.pop()
            board.pop()
            best = max(best, score)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best

    @staticmethod
    def material_balance(board: chess.Board) -> int:
        total = 0
        for piece in board.piece_map().values():
            if piece.piece_type == chess.KING:
                continue
            v = PIECE_VALUE[piece.piece_type]
            total += v if piece.color == board.turn else -v
        return total

    def choose(self, board: chess.Board, reps: int, hist: list[str], seen: dict[str, int]):
        """Escolhe o lance. Retorna (uci, info) com avaliação e candidatos."""
        self.value_cache.clear()
        self.board_cache.clear()
        self.nodes = 0
        b = chess.Board(board.fen())  # como no demo: a busca só enxerga repetição dentro dela
        h = list(hist)
        root_wp, priors = self.evaluate_board(b, h, reps)
        root = priors[: self.root_top_k]
        self._prefetch(b, h, [u for u, _ in root], with_moves=self.depth - 1 > 0)
        g, cands = 0.0, []
        for u, p in root:
            san = b.san(chess.Move.from_uci(u))
            b.push_uci(u)
            h.append(u)
            v = 1 - self.negamax(b, h, self.depth - 1, 0.0, 1 - g)
            h.pop()
            b.pop()
            cands.append({"uci": u, "san": san, "policy": round(p, 4), "value": round(v, 4)})
            g = max(g, v)
        cands.sort(key=lambda c: -c["value"])
        # como no demo: com 3+ pontos de vantagem, evita lances que repetem posição
        pool = cands
        if self.material_balance(board) >= 3:
            fresh = []
            for c in cands:
                board.push_uci(c["uci"])
                if seen.get(pos_key(board), 0) < 1:
                    fresh.append(c)
                board.pop()
            pool = fresh or cands
        pick = pool[0]
        return pick["uci"], {
            "winprob_before_search": round(root_wp, 4),
            "winprob": pick["value"],
            "candidates": cands,
            "nodes": self.nodes,
        }

    def static_winprob(self, board: chess.Board, reps: int, hist: list[str]) -> float:
        """Probabilidade de vitória do lado a jogar, só pela rede de valor (1 passe)."""
        k = "static|" + self._key(board, hist)
        self._eval_batch([(k, self.prompt(board, reps, hist), None)], with_moves=False)
        return self.value_cache.pop(k)
