"""Gera replay.html (autocontido) a partir de meta.json + moves.jsonl de uma partida.

Visual no DS da Nest (o do site: design/hero/benchmarks/bench.css), com modo claro e escuro. As fontes Geist e
Geist Mono vão embutidas no HTML, então o arquivo abre sozinho, de qualquer pasta.

Uma tela só, em inglês (30/11/2026, pedidos do Gui): o tabuleiro, os dois modelos (nome, parâmetros, o LFM rodando
local), o custo e a latência de cada chamada, o play e as peças deslizando de casa em casa. Os números completos
ficam em respostas.csv.

replay.html?video abre o modo de vídeo (sem a marca e sem os controles, começando do lance 0); video.py usa esse
modo para gravar o MP4 quadro a quadro.

Lê os dois formatos de partida: o novo (lado da API = "claude") e o de 29/11 (lado da API = "sonnet").

Uso avulso: python replay.py games/<pasta>
"""

import base64
import json
import sys
from pathlib import Path

FONTS = Path(__file__).resolve().parent / "assets" / "fonts"  # Geist (SIL OFL 1.1, assets/fonts/OFL.txt)


def font_faces() -> str:
    faces = []
    for family, name in (("Geist", "geist-latin.woff2"), ("Geist Mono", "geist-mono-latin.woff2")):
        f = FONTS / name
        if not f.exists():
            continue
        b64 = base64.b64encode(f.read_bytes()).decode()
        faces.append(f"@font-face{{font-family:'{family}';src:url(data:font/woff2;base64,{b64}) format('woff2');"
                     f"font-weight:100 900;font-display:block}}")
    if len(faces) < 2:  # fora do repo: as mesmas fontes pelo Google Fonts
        return "@import url('https://fonts.googleapis.com/css2?family=Geist:wght@300..600&family=Geist+Mono:wght@400..500&display=swap');"
    return "\n".join(faces)


def build(folder: Path) -> Path:
    folder = Path(folder)
    meta = json.loads((folder / "meta.json").read_text())
    moves_file = folder / "moves.jsonl"
    plies = []
    if moves_file.exists():
        plies = [json.loads(l) for l in moves_file.read_text().splitlines() if l.strip()]
    data = json.dumps({"meta": meta, "plies": plies}, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.replace("__FONTS__", font_faces()).replace("__DATA__", data)
    out = folder / "replay.html"
    out.write_text(html)
    return out


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Chess — Nest</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='-4 -12 80 72'%3E%3Cpath fill='%23262323' d='M24,0 H72 V24 H48 V48 H0 V24 H24 Z'/%3E%3C/svg%3E">
<script>if (new URLSearchParams(location.search).has("video")) document.documentElement.classList.add("video");</script>
<style>
__FONTS__

/* ===== tokens: os do site (design/hero/benchmarks/bench.css), valor por valor ===== */
:root{
  color-scheme:light;
  --bg:#f5f5f2;--raised:#fbfbf8;--tile:#f3f3f0;--ink:#262323;
  --ink-rgb:38,35,35;
  --muted:rgba(38,35,35,.7);--dim:rgba(38,35,35,.5);--faint:rgba(38,35,35,.34);
  --line:rgba(38,35,35,.1);--line-control:rgba(32,32,32,.1);
  --card:inset 0 2px 1px #fff,0 0 0 .931px rgba(0,0,0,.08),0 4px 8px rgba(0,0,0,.03),0 9px 8px rgba(0,0,0,.02);
  --inset:inset 0 0 0 1px #fff,inset 1px 1px 4px #0000001f,inset -2px -2px 3px #ffffffb3;
  --shadow-btn:0 2px 3px rgba(0,0,0,.06),inset 0 0 .357px 1.5px rgba(255,255,255,.35),inset 0 2px 0 #fff;
  --green:#506959;--green-bg:#e5efe5;--led:#5d9f6c;
  --btn:var(--bg);
  --fill-g:linear-gradient(90deg,rgb(153,233,157),rgb(181,233,153));
  --fill-g-sh:rgba(115,163,89,.7) 0 1px 1px,rgb(170,228,139) 0 0 0 1.3px,#fff 0 1px 0 inset;
  --fill-n:#b3b0a7;--fill-n-sh:rgba(38,35,35,.16) 0 1px 1px;
  /* o tabuleiro: papel e pedra; o último lance ganha a cor de quem jogou (verde = LFM, neutro = Claude) */
  --sq-l:#efeee8;--sq-d:#c9c6bc;--co-l:#a29f95;--co-d:#f3f2ec;
  --hl-s:rgba(38,35,35,.13);--hl-m:rgba(110,170,120,.42);--check:rgba(166,58,50,.75);
  --pc-w:#fdfdfb;--pc-w-edge:#262323;--pc-b:#262323;--pc-b-edge:rgba(255,255,255,0);
  --r:8px;
}
@media (prefers-color-scheme:dark){
  :root:not([data-theme="light"]):not(.video){
    color-scheme:dark;
    --bg:#161514;--raised:#1f1e1c;--tile:#242321;--ink:#f2f0ea;
    --ink-rgb:242,240,234;
    --muted:rgba(242,240,234,.72);--dim:rgba(242,240,234,.6);--faint:rgba(242,240,234,.52);
    --line:rgba(242,240,234,.1);--line-control:rgba(255,255,255,.1);
    --card:inset 0 1px 0 rgba(255,255,255,.05),0 0 0 1px rgba(255,255,255,.07),0 4px 8px rgba(0,0,0,.28),0 9px 8px rgba(0,0,0,.22);
    --inset:inset 0 0 0 1px rgba(255,255,255,.03),inset 1px 1px 4px rgba(0,0,0,.55),inset -2px -2px 3px rgba(255,255,255,.03);
    --shadow-btn:0 2px 3px rgba(0,0,0,.3),inset 0 0 .357px 1.5px rgba(255,255,255,.04),inset 0 1px 0 rgba(255,255,255,.07);
    --green:#a6d3ad;--green-bg:#2b352c;
    --btn:#252421;
    --fill-g:linear-gradient(90deg,rgb(120,199,126),rgb(146,201,120));
    --fill-g-sh:rgba(0,0,0,.45) 0 1px 1px,rgb(136,193,109) 0 0 0 1.3px,rgba(255,255,255,.38) 0 1px 0 inset;
    --fill-n:#75726b;--fill-n-sh:rgba(0,0,0,.4) 0 1px 1px;
    --sq-l:#8d8980;--sq-d:#625f58;--co-l:#5b5851;--co-d:#a9a59b;
    --hl-s:rgba(255,255,255,.16);--hl-m:rgba(146,214,140,.38);--check:rgba(226,86,68,.8);
    --pc-w:#f4f2ec;--pc-w-edge:#1b1a18;--pc-b:#1b1a18;--pc-b-edge:rgba(255,255,255,.22);
  }
}
:root[data-theme="dark"]{
  color-scheme:dark;
  --bg:#161514;--raised:#1f1e1c;--tile:#242321;--ink:#f2f0ea;
  --ink-rgb:242,240,234;
  --muted:rgba(242,240,234,.72);--dim:rgba(242,240,234,.6);--faint:rgba(242,240,234,.52);
  --line:rgba(242,240,234,.1);--line-control:rgba(255,255,255,.1);
  --card:inset 0 1px 0 rgba(255,255,255,.05),0 0 0 1px rgba(255,255,255,.07),0 4px 8px rgba(0,0,0,.28),0 9px 8px rgba(0,0,0,.22);
  --inset:inset 0 0 0 1px rgba(255,255,255,.03),inset 1px 1px 4px rgba(0,0,0,.55),inset -2px -2px 3px rgba(255,255,255,.03);
  --shadow-btn:0 2px 3px rgba(0,0,0,.3),inset 0 0 .357px 1.5px rgba(255,255,255,.04),inset 0 1px 0 rgba(255,255,255,.07);
  --green:#a6d3ad;--green-bg:#2b352c;
  --btn:#252421;
  --fill-g:linear-gradient(90deg,rgb(120,199,126),rgb(146,201,120));
  --fill-g-sh:rgba(0,0,0,.45) 0 1px 1px,rgb(136,193,109) 0 0 0 1.3px,rgba(255,255,255,.38) 0 1px 0 inset;
  --fill-n:#75726b;--fill-n-sh:rgba(0,0,0,.4) 0 1px 1px;
  --sq-l:#8d8980;--sq-d:#625f58;--co-l:#5b5851;--co-d:#a9a59b;
  --hl-s:rgba(255,255,255,.16);--hl-m:rgba(146,214,140,.38);--check:rgba(226,86,68,.8);
  --pc-w:#f4f2ec;--pc-w-edge:#1b1a18;--pc-b:#1b1a18;--pc-b-edge:rgba(255,255,255,.22);
}

*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:400 16px/1.5 Geist,Arial,sans-serif;-webkit-font-smoothing:antialiased}
h1,p{margin:0}
button{cursor:pointer;color:inherit;font:inherit;border:0;background:none;padding:0}
:focus-visible{outline:2px solid var(--green);outline-offset:2px}
.sw{flex:none;display:inline-block;width:9px;height:9px;border-radius:3px;background:var(--fill-n);box-shadow:var(--fill-n-sh)}
.sw.m{background:var(--fill-g);box-shadow:var(--fill-g-sh)}

/* ===== uma tela: a marca em cima, o tabuleiro no meio, do tamanho que a altura deixar ===== */
.top{display:flex;align-items:center;justify-content:space-between;gap:16px;height:64px;padding:0 clamp(16px,4vw,40px);border-bottom:1px solid var(--line)}
.brand{display:inline-flex;align-items:center;gap:9px;font-size:22px;letter-spacing:-1px;font-weight:500;color:var(--ink)}
.brand svg{width:25px;height:17px;fill:currentColor}
.theme{display:inline-flex;align-items:center;justify-content:center;width:34px;height:34px;border-radius:var(--r);color:var(--muted)}
.theme:hover{color:var(--ink);background:rgba(var(--ink-rgb),.05)}
.theme svg{width:16px;height:16px}
.stage{--bw:min(100%,600px,max(300px,calc(100svh - 330px)));width:var(--bw);margin:0 auto;padding:18px 0 28px}
@media (max-width:640px){.stage{--bw:calc(100% - 32px)}}

/* ===== os dois modelos: uma barra do lado das peças de cada um, com o custo e a latência da chamada ===== */
.pbar{display:flex;align-items:center;gap:12px;min-height:62px;padding:9px 2px}
.pbar .side{flex:none;display:inline-flex;align-items:center;justify-content:center;width:38px;height:38px;border-radius:10px;
  background:var(--sq-l);box-shadow:inset 0 0 0 1px rgba(var(--ink-rgb),.08);font:27px/1 "Apple Symbols","Segoe UI Symbol","DejaVu Sans",serif;
  font-variant-emoji:text;transition:box-shadow .2s ease}
.pbar .side.w{color:var(--pc-w);-webkit-text-stroke:.055em var(--pc-w-edge);paint-order:stroke fill}
.pbar .side.b{color:var(--pc-b);-webkit-text-stroke:.04em var(--pc-b-edge);paint-order:stroke fill}
.pbar.turn .side{box-shadow:inset 0 0 0 1px rgba(var(--ink-rgb),.08),0 0 0 2px var(--bg),0 0 0 3.5px rgba(var(--ink-rgb),.55)}
.pbar .who{flex:1 1 0;min-width:0}
.pbar .nm{display:flex;align-items:center;gap:7px;font-weight:500;font-size:15.5px;letter-spacing:-.015em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pbar .sub{display:flex;flex-wrap:wrap;align-items:center;gap:5px 8px;margin-top:4px;font-size:12px;color:var(--muted)}
.pbar .prm{font-family:'Geist Mono',ui-monospace,monospace;font-weight:500;font-size:11.5px;letter-spacing:0}
.pbar .loc{color:var(--dim);white-space:nowrap}
.pbar .loc::before{content:"·";margin-right:8px;color:var(--faint)}
.nums{flex:none;display:grid;grid-template-columns:auto auto;gap:0 18px;text-align:right}
.num .k{display:block;font-family:'Geist Mono',ui-monospace,monospace;font-weight:500;font-size:9.5px;line-height:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--dim)}
.num b{display:inline-block;margin:2px -2px 0 0;padding:0 2px;border-radius:4px;font-family:'Geist Mono',ui-monospace,monospace;font-weight:500;font-size:17px;line-height:1.2;
  font-variant-numeric:tabular-nums;color:var(--muted);transition:color .2s ease}
.pbar.now .num b{color:var(--ink)}
.pbar.now .num b.flash{animation:flash .9s ease}
@keyframes flash{0%{background:rgba(var(--ink-rgb),.12)}100%{background:transparent}}

/* ===== o tabuleiro: as casas numa grade fixa de 8×8 e as peças numa camada por cima, que desliza de casa em casa ===== */
.board{container-type:inline-size;position:relative;width:100%;aspect-ratio:1;border-radius:14px;overflow:hidden;
  box-shadow:var(--card);user-select:none;-webkit-user-select:none}
.sqs{position:absolute;inset:0;display:grid;grid-template-columns:repeat(8,minmax(0,1fr));grid-template-rows:repeat(8,minmax(0,1fr))}
.sq{position:relative;min-width:0;min-height:0}
.sq.l{background:var(--sq-l)}.sq.d{background:var(--sq-d)}
.sq.hl.s::before{content:"";position:absolute;inset:0;background:var(--hl-s)}
.sq.hl.m::before{content:"";position:absolute;inset:0;background:var(--hl-m)}
.sq.ck::after{content:"";position:absolute;inset:0;background:radial-gradient(circle,var(--check) 0,transparent 70%)}
.co{position:absolute;font:500 max(9px,calc(100cqw / 8 * .15))/1 'Geist Mono',ui-monospace,monospace}
.co.f{right:4px;bottom:3px}.co.r{left:4px;top:4px}
.sq.l .co{color:var(--co-l)}.sq.d .co{color:var(--co-d)}
.pcs{position:absolute;inset:0;pointer-events:none}
.pc{position:absolute;left:0;top:0;z-index:1;display:flex;align-items:center;justify-content:center;width:12.5%;height:12.5%;
  font-family:"Apple Symbols","Segoe UI Symbol","DejaVu Sans",serif;font-variant-emoji:text;font-size:calc(100cqw / 8 * .74);line-height:1;
  transform:translate(calc(var(--x) * 100%),calc(var(--y) * 100%));
  transition:transform .36s cubic-bezier(.22,1,.36,1),opacity .22s ease}
.pc.mv{z-index:3}
.pc.out{opacity:0}
.pc .g{transform:translateY(-.03em)}
.board.still .pc{transition:none}
.pc.w{color:var(--pc-w);-webkit-text-stroke:.055em var(--pc-w-edge);paint-order:stroke fill}
.pc.b{color:var(--pc-b);-webkit-text-stroke:.04em var(--pc-b-edge);paint-order:stroke fill}

/* ===== play ===== */
.controls{display:flex;gap:6px;align-items:center;margin-top:6px}
.ctl{display:inline-flex;align-items:center;justify-content:center;flex:none;width:34px;height:34px;border-radius:var(--r);
  background:var(--btn);border:1px solid var(--line-control);box-shadow:var(--shadow-btn);color:var(--ink);transition:background-color .15s ease}
.ctl:hover{background:var(--raised)}
.ctl svg{width:15px;height:15px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.ctl.play{width:auto;gap:7px;padding:0 14px 0 11px;font-size:14px;font-weight:500;background:var(--fill-g);box-shadow:var(--fill-g-sh);border-color:transparent;color:#262323}
.ctl.play:hover{filter:brightness(1.03)}
.ctl.play svg{fill:currentColor;stroke:none}
input[type=range]{-webkit-appearance:none;appearance:none;flex:1 1 0;width:0;min-width:0;height:34px;margin:0 6px;background:none;cursor:pointer}
input[type=range]::-webkit-slider-runnable-track{height:6px;border-radius:3px;background:var(--tile);box-shadow:var(--inset)}
input[type=range]::-moz-range-track{height:6px;border-radius:3px;background:var(--tile);box-shadow:var(--inset)}
input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:16px;height:16px;margin-top:-5px;border-radius:50%;background:var(--raised);
  border:1px solid var(--line-control);box-shadow:0 1px 3px rgba(0,0,0,.18),inset 0 1px 0 #fff}
input[type=range]::-moz-range-thumb{width:16px;height:16px;border-radius:50%;background:var(--raised);border:1px solid var(--line-control);box-shadow:0 1px 3px rgba(0,0,0,.18)}
.plyno{flex:none;min-width:58px;font:500 12px/1 'Geist Mono',ui-monospace,monospace;font-variant-numeric:tabular-nums;color:var(--muted);text-align:right}

@media (max-width:520px){
  .pbar{flex-wrap:wrap;row-gap:8px}
  .nums{flex-basis:100%;justify-content:start;text-align:left;padding-left:50px}
  .controls{gap:4px}
  .ctl{width:32px;height:32px}
  .ctl.play{padding:0 10px}
  .ctl.play .lbl{display:none}
}
@media (prefers-reduced-motion:reduce){html:not(.video) *{animation:none!important;transition:none!important}}

/* ===== modo de vídeo (?video): só o tabuleiro e os dois modelos, centrados; video.py grava em 540×675 a 2× ===== */
html.video .top,html.video .controls{display:none}
html.video body{display:flex;align-items:center;justify-content:center}
html.video .stage{--bw:500px;padding:0}
html.video .pbar.now .num b.flash{animation-duration:.4s}
</style>
</head>
<body>
<header class="top">
  <span class="brand" aria-label="Nest"><svg viewBox="0 0 72 48" aria-hidden="true"><path d="M24,0 H72 V24 H48 V48 H0 V24 H24 Z"/></svg>Nest</span>
  <button class="theme" id="theme" title="Light or dark" aria-label="Switch between light and dark">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 0 0 16z" fill="currentColor"/></svg>
  </button>
</header>

<main class="stage">
  <div class="pbar" id="ptop"></div>
  <div class="board" id="board" role="img" aria-label="Board"><div class="sqs" id="sqs"></div><div class="pcs" id="pcs"></div></div>
  <div class="pbar" id="pbot"></div>
  <div class="controls">
    <button class="ctl play" id="play" title="Play (space)" aria-label="Play"></button>
    <button class="ctl" id="prev" title="Back (←)" aria-label="Back one move"><svg viewBox="0 0 24 24"><path d="M15 6l-6 6 6 6"/></svg></button>
    <button class="ctl" id="next" title="Forward (→)" aria-label="Forward one move"><svg viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg></button>
    <input type="range" id="slider" min="0" value="0" aria-label="Move">
    <span class="plyno" id="plyno"></span>
    <button class="ctl" id="flip" title="Flip the board" aria-label="Flip the board"><svg viewBox="0 0 24 24"><path d="M7 4v16M7 20l-3-3M7 20l3-3M17 20V4M17 4l-3 3M17 4l3 3"/></svg></button>
  </div>
</main>

<script>
const GAME = __DATA__;
const M = GAME.meta, P = GAME.plies;
const VIDEO = document.documentElement.classList.contains("video");
const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const GLYPH = {k:"♚",q:"♛",r:"♜",b:"♝",n:"♞",p:"♟"};
const live = M.status === "em andamento";

/* o lado da API: "claude" nas partidas novas, "sonnet" nas de 29/11 */
const CM = M.claude || M.sonnet || {};
const claudeWhite = (M.claude_color || M.sonnet_color) === "white";
const CLAUDE_NAME = CM.name || (claudeWhite ? M.white : M.black);
const isClaude = p => p.player === "claude" || p.player === "sonnet";
const api = p => p.claude || p.sonnet;
const LFM_PARAMS = (M.lfm && M.lfm.params) || 230688512;
const NAME = {claude: CLAUDE_NAME, lfm: "LFM2.5-230M"};
const LOCAL = {mps: "runs locally on a Mac", cuda: "runs locally on a GPU", cpu: "runs locally on a CPU"};
const who = p => isClaude(p) ? "claude" : "lfm";

let cur = VIDEO ? 0 : P.length, playing = null, flipped = false;
try { if (!VIDEO) flipped = sessionStorage.getItem("flip") === "1"; } catch (e) {}
const $ = id => document.getElementById(id);
const nf = (x, d = 1) => x == null ? "—" : Number(x).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d});
const usd = (x, d = 4) => "$" + nf(x || 0, d);
const params = n => n == null ? "100B+ params (est.)" : n >= 1e9 ? `${nf(n / 1e9)}B params` : `${nf(n / 1e6)}M params`;

document.title = `${NAME.lfm} vs ${NAME.claude} — Nest`;

/* tema: segue o sistema; o botão fixa claro ou escuro nesta aba. O vídeo é sempre claro */
(function(){
  if (VIDEO) return;
  let t = null; try { t = sessionStorage.getItem("theme"); } catch (e) {}
  if (t) document.documentElement.dataset.theme = t;
  $("theme").onclick = () => {
    const d = document.documentElement.dataset.theme;
    const dark = d ? d === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "light" : "dark";
    try { sessionStorage.setItem("theme", document.documentElement.dataset.theme); } catch (e) {}
  };
})();

function finished(){ return !live && M.result && M.result !== "*"; }

/* a última chamada de cada lado até o lance mostrado */
function lastCall(side){
  for (let i = cur - 1; i >= 0; i--) if (who(P[i]) === side) return P[i];
  return null;
}

function pbar(el, isWhite){
  const side = (isWhite === claudeWhite) ? "claude" : "lfm";
  const c = lastCall(side);
  const turn = (cur % 2 === 0) === isWhite && !(finished() && cur === P.length);
  const now = cur > 0 && who(P[cur - 1]) === side;
  const sub = side === "lfm"
    ? `<span class="prm">${params(LFM_PARAMS)}</span><span class="loc">${LOCAL[M.lfm && M.lfm.device] || "runs locally"}</span>`
    : `<span class="prm">${params(CM.params ?? null)}</span>`;
  const cost = side === "lfm" ? "$0" : c ? usd(api(c).cost_usd) : "—";
  const lat = c ? `${nf(c.latency_s, side === "lfm" ? 2 : 1)} s` : "—";
  el.className = "pbar" + (turn ? " turn" : "") + (now ? " now" : "");
  el.innerHTML = `<span class="side ${isWhite ? "w" : "b"}" title="${isWhite ? "white" : "black"}">${GLYPH.k}︎</span>
    <div class="who"><div class="nm"><i class="sw ${side === "lfm" ? "m" : ""}"></i>${NAME[side]}</div><div class="sub">${sub}</div></div>
    <div class="nums">
      <div class="num"><span class="k">cost / call</span><b class="${now ? "flash" : ""}">${cost}</b></div>
      <div class="num"><span class="k">latency / call</span><b class="${now ? "flash" : ""}">${lat}</b></div>
    </div>`;
}

function parseFen(fen){
  const rows = fen.split(" ")[0].split("/"), grid = [];
  for (const r of rows){ const row = []; for (const ch of r){ if (/\d/.test(ch)) for (let i = 0; i < +ch; i++) row.push(null); else row.push(ch); } grid.push(row); }
  return grid; // grid[0] = 8ª fileira
}

/* as casas: grade fixa, com o último lance e o xeque */
function squares(g, stm){
  const p = cur ? P[cur - 1] : null;
  const hl = p ? [p.uci.slice(0, 2), p.uci.slice(2, 4)] : [];
  const by = p ? (who(p) === "lfm" ? "m" : "s") : "";
  const inCheck = p && /[+#]$/.test(p.san);
  let html = "";
  for (let vr = 0; vr < 8; vr++) for (let vf = 0; vf < 8; vf++){
    const r = flipped ? 7 - vr : vr, f = flipped ? 7 - vf : vf;
    const sq = "abcdefgh"[f] + (8 - r), pc = g[r][f];
    const kingInCheck = inCheck && pc && pc.toLowerCase() === "k" && ((pc === "K") === (stm === "w"));
    let inner = "";
    if (vr === 7) inner += `<span class="co f">${"abcdefgh"[f]}</span>`;
    if (vf === 0) inner += `<span class="co r">${8 - r}</span>`;
    html += `<div class="sq ${(r + f) % 2 === 0 ? "l" : "d"}${hl.includes(sq) ? " hl " + by : ""}${kingInCheck ? " ck" : ""}">${inner}</div>`;
  }
  $("sqs").innerHTML = html;
  $("board").setAttribute("aria-label", p ? `Board after ${p.label} ${p.san}` : "Board at the starting position");
}

/* as peças: cada uma é um elemento que fica; entre duas posições, a mesma peça desliza até a casa nova
   (pareadas pela menor distância), a capturada some e a que volta (lance desfeito) aparece */
let PCS = [];
function place(o){ o.el.style.setProperty("--x", flipped ? 7 - o.f : o.f); o.el.style.setProperty("--y", flipped ? 7 - o.r : o.r); }
function setGlyph(el, code){ el.className = "pc " + (code === code.toUpperCase() ? "w" : "b"); el.innerHTML = `<span class="g">${GLYPH[code.toLowerCase()]}︎</span>`; }
function pieces(g, animate){
  const layer = $("pcs");
  PCS.forEach(o => o.el.classList.remove("mv"));
  // no vídeo, o que sumiu no lance anterior sai de vez antes do próximo (os quadros não esperam o relógio)
  if (VIDEO) layer.querySelectorAll(".pc.out").forEach(el => el.remove());
  const want = [];
  for (let r = 0; r < 8; r++) for (let f = 0; f < 8; f++) if (g[r][f]) want.push({code: g[r][f], r, f});
  const old = PCS.slice(), next = [], left = [];
  for (const w of want){
    const i = old.findIndex(o => o.code === w.code && o.r === w.r && o.f === w.f);
    if (i >= 0) next.push(old.splice(i, 1)[0]); else left.push(w);
  }
  const usedW = new Set(), usedO = new Set();
  const pair = (same) => {
    const pairs = [];
    left.forEach((w, wi) => old.forEach((o, oi) => { if (!usedW.has(wi) && !usedO.has(oi) && same(o.code, w.code)) pairs.push({wi, oi, d: Math.hypot(o.r - w.r, o.f - w.f)}); }));
    pairs.sort((a, b) => a.d - b.d);
    for (const q of pairs){
      if (usedW.has(q.wi) || usedO.has(q.oi)) continue;
      usedW.add(q.wi); usedO.add(q.oi);
      const o = old[q.oi], w = left[q.wi];
      if (o.code !== w.code){ setGlyph(o.el, w.code); o.code = w.code; }
      o.r = w.r; o.f = w.f; o.el.classList.add("mv"); place(o); next.push(o);
    }
  };
  pair((a, b) => a === b);
  // promoção (e a volta dela): o peão desliza e vira a peça nova
  pair((a, b) => (a === a.toUpperCase()) === (b === b.toUpperCase()) && (a.toLowerCase() === "p") !== (b.toLowerCase() === "p"));
  old.forEach((o, oi) => {
    if (usedO.has(oi)) return;
    if (animate){ o.el.classList.add("out"); if (!VIDEO) setTimeout(() => o.el.remove(), 400); }
    else o.el.remove();
  });
  left.forEach((w, wi) => {
    if (usedW.has(wi)) return;
    const el = document.createElement("span"); setGlyph(el, w.code);
    const o = {el, code: w.code, r: w.r, f: w.f}; place(o);
    if (animate){ el.classList.add("out"); layer.appendChild(el); void el.offsetWidth; el.classList.remove("out"); }
    else layer.appendChild(el);
    next.push(o);
  });
  PCS = next;
}

function render(animate = true){
  const fen = cur === 0 ? START : P[cur - 1].fen;
  const g = parseFen(fen);
  squares(g, fen.split(" ")[1]);
  pieces(g, animate);
  // em cima fica quem tem as peças de cima
  pbar($("ptop"), flipped); pbar($("pbot"), !flipped);
  $("slider").max = P.length; $("slider").value = cur;
  $("plyno").textContent = `${cur} / ${P.length}`;
}

const PLAY = `<svg viewBox="0 0 24 24"><path d="M7 5v14l12-7z"/></svg><span class="lbl">Play</span>`;
const PAUSE = `<svg viewBox="0 0 24 24"><path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/></svg><span class="lbl">Pause</span>`;
function go(i){ cur = Math.max(0, Math.min(P.length, i)); render(); }
function stop(){ if (playing){ clearInterval(playing); playing = null; } $("play").innerHTML = PLAY; $("play").setAttribute("aria-label", "Play"); }

$("prev").onclick = () => { stop(); go(cur - 1); };
$("next").onclick = () => { stop(); go(cur + 1); };
$("slider").oninput = e => { stop(); go(+e.target.value); };
$("flip").onclick = () => {
  flipped = !flipped; try { sessionStorage.setItem("flip", flipped ? "1" : "0"); } catch (e) {}
  $("board").classList.add("still"); PCS.forEach(place); render(false); void $("board").offsetWidth; $("board").classList.remove("still");
};
$("play").onclick = () => {
  if (playing) return stop();
  if (cur >= P.length) go(0);
  $("play").innerHTML = PAUSE; $("play").setAttribute("aria-label", "Pause");
  playing = setInterval(() => { if (cur >= P.length) stop(); else go(cur + 1); }, 1100);
};
document.addEventListener("keydown", e => {
  if (VIDEO || e.target.closest("input,textarea")) return;
  if (e.key === "ArrowLeft"){ stop(); go(cur - 1); }
  else if (e.key === "ArrowRight"){ stop(); go(cur + 1); }
  else if (e.key === "Home"){ e.preventDefault(); stop(); go(0); }
  else if (e.key === "End"){ e.preventDefault(); stop(); go(P.length); }
  else if (e.key === " " && !e.target.closest("button")){ e.preventDefault(); $("play").click(); }
});

/* vídeo: video.py chama __step(i) e depois __seek(ms) para cada quadro; as transições ficam paradas e
   são posicionadas no tempo exato, então o MP4 sai igual em qualquer máquina */
window.__plies = P.length;
window.__step = i => { for (const a of document.getAnimations()) a.finish(); go(i); window.__seek(0); };
window.__seek = ms => { for (const a of document.getAnimations()){ a.pause(); a.currentTime = ms; } };

stop(); render(false);
// ao vivo: recarrega a cada 8 s enquanto você estiver acompanhando o último lance
if (live && !VIDEO) setInterval(() => { if (cur === P.length && !playing) location.reload(); }, 8000);
</script>
</body>
</html>
"""


if __name__ == "__main__":
    print(build(Path(sys.argv[1])))
