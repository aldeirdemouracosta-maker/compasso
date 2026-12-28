#!/usr/bin/env python3
"""Converte um MIDI monofônico/polifônico em alphaTex (partitura + tablatura).

Uso:
    python midi2alphatex.py entrada.mid saida.alphatex [--instrument guitar|bass] [--bpm 120] [--title "Nome"]

O alphaTex é lido pelo alphaTab (web/index.html) e mostra partitura e tab juntas.
Quantiza em semicolcheias (16ths) ou colcheias (--grid 8); compasso 4/4 ou o de --ts.
Com --audio, os tempos vêm do próprio áudio (acompanha variações de andamento).
"""
import argparse
import itertools
import sys

import numpy as np
import pretty_midi

# afinação: lista de notas MIDI da corda mais aguda (1) para a mais grave
TUNINGS = {
    "guitar": {"midi": [64, 59, 55, 50, 45, 40], "tex": "E4 B3 G3 D3 A2 E2", "program": 25, "max_fret": 22},
    "bass": {"midi": [43, 38, 33, 28], "tex": "G2 D2 A1 E1", "program": 33, "max_fret": 20},
}
# nº de semicolcheias -> duração alphaTex ({d} = pontuada)
DUR_BY_SLOTS = {16: "1", 12: "2{d}", 8: "2", 6: "4{d}", 4: "4", 3: "8{d}", 2: "8", 1: "16"}


def candidates(pitch, tuning):
    """Todas as posições (corda 1-based, traste) possíveis para uma nota."""
    out = []
    for i, open_midi in enumerate(tuning["midi"]):
        fret = pitch - open_midi
        if 0 <= fret <= tuning["max_fret"]:
            out.append((i + 1, fret))
    return out


def choose_positions(pitches, tuning, prev_pos):
    """Escolhe corda/traste para um grupo de notas simultâneas, minimizando
    o espalhamento da mão e o salto em relação ao grupo anterior."""
    cands = [candidates(p, tuning) for p in pitches]
    keep = [i for i, c in enumerate(cands) if c]
    if not keep:
        return {}
    best, best_cost = None, float("inf")
    for combo in itertools.product(*[cands[i] for i in keep]):
        strings = [c[0] for c in combo]
        if len(set(strings)) != len(strings):
            continue
        fretted = [c[1] for c in combo if c[1] > 0]
        span = (max(fretted) - min(fretted)) if fretted else 0
        mean = float(np.mean(fretted)) if fretted else prev_pos
        cost = span * 1.0 + abs(mean - prev_pos) * 0.3 + mean * 0.4   # prefere as primeiras casas
        if span > 5:
            cost += 10
        if cost < best_cost:
            best, best_cost = combo, cost
    if best is None:  # sem combinação válida: descarta as notas extras
        return choose_positions(pitches[:-1], tuning, prev_pos) if len(pitches) > 1 else {}
    return {keep[i]: best[i] for i in range(len(keep))}


def fit_slots(n):
    """Maior duração escrevível que cabe em n semicolcheias."""
    return next(s for s in sorted(DUR_BY_SLOTS, reverse=True) if s <= max(n, 1))


def rests(n):
    out = []
    while n > 0:
        s = fit_slots(n)
        out.append(f"r.{DUR_BY_SLOTS[s]}")
        n -= s
    return out


def remove_ghosts(notes, min_velocity=40):
    """Tira notas muito fracas e harmônicos (8ª, 12ª ou 15ª acima de uma nota bem mais forte)."""
    out = []
    for n in notes:
        if n.velocity < min_velocity:
            continue
        ghost = any(n.pitch - m.pitch in (12, 19, 24, 28) and abs(n.start - m.start) < 0.06
                    and n.velocity < 0.7 * m.velocity for m in notes)
        if not ghost:
            out.append(n)
    return out


def one_at_a_time(notes):
    """Melodia de uma nota por vez: em cada ataque fica a nota mais forte; saem o resto da nota
    anterior lido de novo e os ecos fracos enquanto outra soa."""
    groups = []
    for n in sorted(notes, key=lambda n: n.start):
        if groups and n.start - groups[-1][0].start < 0.08:
            groups[-1].append(n)
        else:
            groups.append([n])
    out = []
    for g in groups:
        n = max(g, key=lambda x: x.velocity)
        if out and n.start < out[-1].end - 0.08 and n.velocity < 0.8 * out[-1].velocity:
            continue
        out.append(n)
    return out


def beat_grid(audio_path, bpm):
    """Instantes (s) de cada tempo, medidos no áudio, perto do andamento dado."""
    import librosa

    y, sr = librosa.load(audio_path, sr=22050)
    _, beats = librosa.beat.beat_track(y=y, sr=sr, bpm=bpm, units="time", tightness=200, trim=False)
    return np.asarray(beats, dtype=float)


def split_voices(events, per_bar):
    """Separa o baixo (1ª voz grave) do resto. É baixo a nota mais grave de um ataque quando é grave
    (até Mi3), ou abre o compasso (até Sol3), e não é só a repetição do baixo que já soa no compasso."""
    melody, bass, last = [], [], {}
    for s, placed, sustain in events:
        low = min(placed, key=lambda n: n[0])
        bar, start = s // per_bar, s % per_bar == 0
        if (low[0] <= 52 or (start and low[0] <= 55)) and (start or last.get(bar) != low[0]):
            last[bar] = low[0]
            bass.append((s, [low], sustain))
            placed = [n for n in placed if n is not low]
        if placed:
            melody.append((s, placed, sustain))
    return melody, bass


def render(events, n_bars, per_bar, hold=False):
    """Uma voz em alphaTex, um texto por compasso. Com hold, cada nota dura até a próxima (baixo)."""
    bars = [[] for _ in range(n_bars)]
    cursor = 0  # slot atual (global)

    def fill(until):
        nonlocal cursor
        while cursor < until:
            bar_end = (cursor // per_bar + 1) * per_bar
            n = min(until, bar_end) - cursor
            bars[cursor // per_bar].extend(rests(n))
            cursor += n

    for idx, (s, placed, sustain) in enumerate(events):
        fill(s)
        nxt = events[idx + 1][0] if idx + 1 < len(events) else s + per_bar
        bar = s // per_bar
        room = min(nxt, (bar + 1) * per_bar) - s
        if hold or sustain * 2 >= room:  # nota quase preenche o espaço: não cria pausa residual
            sustain = room
        sound = fit_slots(min(room, sustain))
        dur = DUR_BY_SLOTS[sound]
        if len(placed) == 1:
            _, (string, fret) = placed[0]
            bars[bar].append(f"{fret}.{string}.{dur}")
        else:
            inner = " ".join(f"{fret}.{string}" for _, (string, fret) in placed)
            bars[bar].append(f"({inner}).{dur}")
        cursor = s + sound
        fill(min(nxt, (bar + 1) * per_bar))  # pausas até o próximo ataque

    fill(n_bars * per_bar)
    out = []
    for b in bars:
        if not b or (all(t.startswith("r.") for t in b) and len(b) > 1):
            b = rests(per_bar)
        out.append(" ".join(b))
    return out


def convert(midi_path, instrument="guitar", bpm=None, title="Transcrição", ts="4/4", grid=16,
            audio=None, clean=False, voices=False, bass_clef=False, single=False):
    tuning = TUNINGS[instrument]
    num, den = (int(x) for x in ts.split("/"))
    per_bar = num * 16 // den  # semicolcheias por compasso
    unit = 16 // grid          # menor figura usada, em semicolcheias
    pm = pretty_midi.PrettyMIDI(midi_path)
    notes = [n for inst in pm.instruments if not inst.is_drum for n in inst.notes]
    lo = min(tuning["midi"])
    hi = max(tuning["midi"]) + tuning["max_fret"]
    notes = [n for n in notes if lo <= n.pitch <= hi]
    if clean or single:
        notes = remove_ghosts(notes)
    if single:
        notes = one_at_a_time(notes)
    if not notes:
        raise SystemExit("Nenhuma nota na faixa do instrumento.")

    if bpm is None:
        try:
            bpm = float(pm.estimate_tempo())
        except Exception:
            bpm = 120.0
        while bpm < 70:
            bpm *= 2
        while bpm > 180:
            bpm /= 2
    bpm = round(bpm)
    per_beat = 16 // den  # semicolcheias por tempo
    step = 60.0 / bpm / per_beat
    if audio:
        beats = beat_grid(audio, bpm)
        if len(beats) < 2:
            raise SystemExit("Não achei os tempos no áudio.")
        first = min(n.start for n in notes)
        k0 = int(np.argmin(np.abs(beats - first)))  # a primeira nota abre o 1º compasso
        gap = float(np.median(np.diff(beats)))
        xs = np.concatenate(([beats[0] - 100 * gap], beats, [beats[-1] + 100 * gap]))
        ys = np.concatenate(([-100], np.arange(len(beats)), [len(beats) + 99])) - k0

        def slot(t):
            return max(0, int(round(float(np.interp(t, xs, ys)) * per_beat / unit)) * unit)
        bpm = round(60.0 / gap)
    else:
        def slot(t):
            return int(round(t / step / unit)) * unit

    # onset -> {pitch: (duração em slots, velocidade)}
    groups = {}
    for n in notes:
        s = slot(n.start)
        e = max(s + unit, slot(n.end))
        g = groups.setdefault(s, {})
        if n.pitch not in g or g[n.pitch][1] < n.velocity:
            g[n.pitch] = (e - s, n.velocity)

    onsets = sorted(groups)
    last_slot = max(s + max(d for d, _ in groups[s].values()) for s in onsets)
    n_bars = (last_slot + per_bar - 1) // per_bar
    bars = [[] for _ in range(n_bars)]
    prev_pos = 3.0
    max_notes = len(tuning["midi"])

    # posição (corda, casa) de cada grupo de notas simultâneas
    events = []  # (slot, [(altura, (corda, casa))], sustentação)
    for s in onsets:
        g = groups[s]
        pitches = sorted(g, key=lambda p: -g[p][1])[:max_notes]  # as mais fortes
        pitches = sorted(pitches)
        pos = choose_positions(pitches, tuning, prev_pos)
        placed = [(pitches[i], pos[i]) for i in sorted(pos)]
        if not placed:
            continue
        fretted = [f for _, (_, f) in placed if f > 0]
        if fretted:
            prev_pos = float(np.mean(fretted))
        events.append((s, placed, max(g[p][0] for p, _ in placed)))

    if voices or bass_clef:
        melody, bass = split_voices(events, per_bar)
        parts = [render(melody, n_bars, per_bar), render(bass, n_bars, per_bar, hold=True)]
        if not bass:
            parts = parts[:1]
    else:
        parts = [render(events, n_bars, per_bar)]

    header = [
        f'\\title "{title}"',
        '\\subtitle "Transcrição automática"',
        f"\\tempo {bpm}",
        f"\\tuning {tuning['tex']}",
        f"\\ts {num} {den}",
        "\\staff{score tabs}",
        f"\\instrument {tuning['program']}",
        ".",
    ]
    def lines(body):  # 4 compassos por linha para ficar legível
        return " |\n".join(" | ".join(body[i:i + 4]) for i in range(0, len(body), 4))

    if bass_clef and len(parts) > 1:
        # três pautas: violão completo (sol, baixo incluído), só o baixo (fá, na altura em que soa) e tablatura
        tun = f"\\tuning {tuning['tex']}\\instrument {tuning['program']}"
        head = header[:3] + [header[4], '\\track "Violão"']
        body = ["\\staff{score}" + tun, "\\voice", lines(parts[0]), "\\voice", lines(parts[1]),
                "\\staff{score}\\clef f4\\displaytranspose 0" + tun, lines(parts[1]),
                "\\staff{tabs}" + tun, lines(render(events, n_bars, per_bar))]
        return "\n".join(head + body) + "\n", bpm, n_bars

    texts = [lines(body) for body in parts]
    if len(texts) > 1:
        texts = ["\\voice\n" + t for t in texts]
    return "\n".join(header) + "\n" + "\n".join(texts) + "\n", bpm, n_bars


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("midi")
    ap.add_argument("out")
    ap.add_argument("--instrument", choices=TUNINGS, default="guitar")
    ap.add_argument("--bpm", type=float)
    ap.add_argument("--title", default="Transcrição")
    ap.add_argument("--ts", default="4/4", help="compasso, ex.: 3/4")
    ap.add_argument("--grid", type=int, choices=[8, 16], default=16, help="menor figura")
    ap.add_argument("--audio", help="áudio original, para alinhar pelos tempos reais")
    ap.add_argument("--clean", action="store_true", help="remover harmônicos e notas muito fracas")
    ap.add_argument("--voices", action="store_true", help="baixo e melodia em duas vozes")
    ap.add_argument("--bass-clef", action="store_true", help="além da partitura do violão, o baixo numa pauta em clave de fá")
    ap.add_argument("--melody", action="store_true", help="a música é uma melodia de uma nota por vez (tira notas a mais)")
    a = ap.parse_args()
    text, bpm, n = convert(a.midi, a.instrument, a.bpm, a.title, a.ts, a.grid, a.audio, a.clean, a.voices, a.bass_clef, a.melody)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"alphaTex salvo em {a.out} ({n} compassos, {bpm} bpm)", file=sys.stderr)


if __name__ == "__main__":
    main()
