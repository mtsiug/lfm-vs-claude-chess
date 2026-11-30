"""Grava o replay de uma partida como MP4 para postar no X (1080×1350, 4:5, 30 fps, H.264, sem áudio).

Usa o modo de vídeo do replay (replay.html?video: sem a marca e sem os controles) e grava quadro a quadro com o
Chromium do Playwright: as animações ficam paradas e são posicionadas no tempo exato de cada quadro, então o vídeo
sai liso mesmo se a máquina estiver ocupada.

Uso:
  python video.py games/<pasta>                     # grava games/<pasta>/video.mp4
  python video.py games/<pasta> --per 0.8           # segundos por lance (padrão: cabe em ~2 min no máximo)
"""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

import replay

FPS = 30
ANIM = 0.4          # o deslize da peça (.36 s) e o realce dos números (.4 s no vídeo)
INTRO, OUTRO = 1.0, 3.0
MAX_TOTAL = 130.0   # o X aceita até 140 s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--per", type=float, help="segundos por lance")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    folder = args.folder.resolve()
    html = replay.build(folder)
    out = (args.out or folder / "video.mp4").resolve()
    frames = Path(tempfile.mkdtemp(prefix="xadrez-video-"))
    n = 0

    def save(page):
        nonlocal n
        page.screenshot(path=str(frames / f"{n:06d}.png"))
        n += 1

    def hold(seconds):
        nonlocal n
        last = frames / f"{n - 1:06d}.png"
        for _ in range(round(seconds * FPS)):
            os.link(last, frames / f"{n:06d}.png")
            n += 1

    try:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception:  # o Chromium do Playwright não está baixado: usa o Google Chrome da máquina
                browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 540, "height": 675}, device_scale_factor=2,
                                    color_scheme="light", reduced_motion="no-preference")
            page.goto(html.as_uri() + "?video")
            page.evaluate("document.fonts.ready")
            plies = page.evaluate("window.__plies")
            per = args.per or min(0.62, max(0.4, (MAX_TOTAL - INTRO - OUTRO) / max(plies, 1)))
            anim = min(ANIM, per)
            print(f"{plies} lances, {per:.2f} s por lance, ~{INTRO + plies * per + OUTRO:.0f} s de vídeo", flush=True)

            page.evaluate("window.__step(0)")
            save(page)
            hold(INTRO - 1 / FPS)
            for i in range(1, plies + 1):
                page.evaluate(f"window.__step({i})")
                k = max(1, round(anim * FPS))
                for f in range(k):
                    page.evaluate(f"window.__seek({f * 1000 / FPS})")
                    save(page)
                page.evaluate("window.__seek(5000)")  # fim de tudo: peça na casa, realce apagado
                save(page)
                hold(per - (k + 1) / FPS)
                if i % 10 == 0:
                    print(f"  lance {i}/{plies}", flush=True)
            hold(OUTRO)
            browser.close()

        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(frames / "%06d.png"),
            "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-crf", "16", "-preset", "slow",
            "-r", str(FPS), "-movflags", "+faststart", str(out),
        ], check=True)
    finally:
        shutil.rmtree(frames, ignore_errors=True)
    print(f"{out} ({n} quadros, {n / FPS:.1f} s)")


if __name__ == "__main__":
    main()
