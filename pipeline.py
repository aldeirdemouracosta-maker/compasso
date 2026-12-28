#!/usr/bin/env python3
"""YouTube (ou arquivo de áudio) -> separação de stems -> MIDI -> alphaTex.

Exemplos:
    python pipeline.py "https://www.youtube.com/watch?v=XXXX" --stem guitar
    python pipeline.py minha_musica.mp3 --stem bass --instrument bass --bpm 96
    python pipeline.py minha_musica.wav --no-separation      # pula o Demucs

Resultado: out/<nome>/tab.alphatex (+ audio.wav, stem.wav, stem.mid).
Depois rode:  python serve.py   e abra http://localhost:8000
"""
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent


def run(cmd):
    print("$", " ".join(map(str, cmd)), file=sys.stderr)
    subprocess.run(list(map(str, cmd)), check=True)


def slug(text):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")[:60] or "musica"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", help="URL do YouTube ou caminho de um arquivo de áudio")
    ap.add_argument("--stem", default="guitar",
                    choices=["guitar", "bass", "piano", "vocals", "other"],
                    help="qual instrumento extrair (htdemucs_6s)")
    ap.add_argument("--instrument", default=None, choices=["guitar", "bass"],
                    help="afinação da tab (padrão: bass se --stem bass, senão guitar)")
    ap.add_argument("--bpm", type=float, help="força o andamento (recomendado)")
    ap.add_argument("--ts", default="4/4", help="compasso (valsa: 3/4)")
    ap.add_argument("--grid", type=int, choices=[8, 16], default=16, help="menor figura")
    ap.add_argument("--clean", action="store_true", help="remover harmônicos e notas fracas")
    ap.add_argument("--follow-beat", action="store_true", help="alinhar pelos tempos do áudio (precisa de --bpm)")
    ap.add_argument("--voices", action="store_true", help="baixo e melodia em duas vozes (violão solo)")
    ap.add_argument("--bass-clef", action="store_true", help="além da partitura do violão, o baixo numa pauta em clave de fá")
    ap.add_argument("--melody", action="store_true", help="a música é uma melodia de uma nota por vez (tira notas a mais)")
    ap.add_argument("--no-separation", action="store_true", help="não separar stems")
    ap.add_argument("--name", help="nome da pasta de saída")
    a = ap.parse_args()

    instrument = a.instrument or ("bass" if a.stem == "bass" else "guitar")
    is_url = a.source.startswith(("http://", "https://"))
    name = a.name or (slug(a.source.split("v=")[-1]) if is_url else slug(Path(a.source).stem))
    out = ROOT / "out" / name
    out.mkdir(parents=True, exist_ok=True)
    audio = out / "audio.wav"

    # 1) áudio
    if is_url:
        run(["yt-dlp", "-x", "--audio-format", "wav", "--no-playlist",
             "-o", out / "audio.%(ext)s", a.source])
    else:
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", a.source, "-ac", "2", audio])

    # 2) separação de instrumentos
    stem = audio
    if not a.no_separation:
        run([sys.executable, "-m", "demucs", "-n", "htdemucs_6s", "-o", out / "stems", audio])
        found = next((out / "stems").glob(f"htdemucs_6s/*/{a.stem}.wav"))
        stem = out / "stem.wav"
        shutil.copy(found, stem)

    # 3) áudio -> MIDI (Spotify Basic Pitch)
    midi_dir = out / "midi"
    midi_dir.mkdir(exist_ok=True)
    run(["basic-pitch", midi_dir, stem])
    midi = next(midi_dir.glob("*.mid"))
    shutil.copy(midi, out / "stem.mid")

    # 4) MIDI -> alphaTex
    cmd = [sys.executable, ROOT / "midi2alphatex.py", out / "stem.mid", out / "tab.alphatex",
           "--instrument", instrument, "--title", name]
    if a.bpm:
        cmd += ["--bpm", a.bpm]
    cmd += ["--ts", a.ts, "--grid", a.grid]
    if a.clean:
        cmd.append("--clean")
    if a.voices:
        cmd.append("--voices")
    if a.bass_clef:
        cmd.append("--bass-clef")
    if a.melody:
        cmd.append("--melody")
    if a.follow_beat:
        cmd += ["--audio", audio]
    run(cmd)
    print(f"\nPronto: {out}/tab.alphatex\nAbra: python serve.py  ->  http://localhost:8000/?song={name}")


if __name__ == "__main__":
    main()
