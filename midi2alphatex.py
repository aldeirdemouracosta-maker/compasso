#!/usr/bin/env python3
"""Converte um MIDI monofônico/polifônico em alphaTex (partitura + tablatura).

Uso:
    python midi2alphatex.py entrada.mid saida.alphatex [--instrument guitar|bass] [--bpm 120] [--title "Nome"]

O alphaTex é lido pelo alphaTab (web/index.html) e mostra partitura e tab juntas.
Quantiza em semicolcheias (16ths), compasso 4/4.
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
SLOTS_PER_BAR = 16
DUR_BY_SLOTS = {16: 1, 8: 2, 4: 4, 2: 8, 1: 16}  # nº de slots -> valor alphaTex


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
        cost = span * 1.0 + abs(mean - prev_pos) * 0.5 + mean * 0.05
        if span > 5:
            cost += 10
        if cost < best_cost:
            best, best_cost = combo, cost
    if best is None:  # sem combinação válida: descarta as notas extras
        return choose_positions(pitches[:-1], tuning, prev_pos) if len(pitches) > 1 else {}
    return {keep[i]: best[i] for i in range(len(keep))}


def floor_pow2_slots(n):
    for s in (16, 8, 4, 2, 1):
        if n >= s:
            return s
    return 1


def rests(n):
    out = []
    while n > 0:
        s = floor_pow2_slots(n)
        out.append(f"r.{DUR_BY_SLOTS[s]}")
        n -= s
    return out


def convert(midi_path, instrument="guitar", bpm=None, title="Transcrição"):
    tuning = TUNINGS[instrument]
    pm = pretty_midi.PrettyMIDI(midi_path)
    notes = [n for inst in pm.instruments if not inst.is_drum for n in inst.notes]
    lo = min(tuning["midi"])
    hi = max(tuning["midi"]) + tuning["max_fret"]
    notes = [n for n in notes if lo <= n.pitch <= hi]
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
    step = 60.0 / bpm / 4.0

    # onset -> {pitch: (duração em slots, velocidade)}
    groups = {}
    for n in notes:
        s = int(round(n.start / step))
        e = max(s + 1, int(round(n.end / step)))
        g = groups.setdefault(s, {})
        if n.pitch not in g or g[n.pitch][1] < n.velocity:
            g[n.pitch] = (e - s, n.velocity)

    onsets = sorted(groups)
    last_slot = max(s + max(d for d, _ in groups[s].values()) for s in onsets)
    n_bars = (last_slot + SLOTS_PER_BAR - 1) // SLOTS_PER_BAR
    bars = [[] for _ in range(n_bars)]
    prev_pos = 3.0
    max_notes = len(tuning["midi"])

    cursor = 0  # slot atual (global)
    for idx, s in enumerate(onsets):
        # rests até o início deste grupo
        while cursor < s:
            bar_end = (cursor // SLOTS_PER_BAR + 1) * SLOTS_PER_BAR
            n = min(s, bar_end) - cursor
            bars[cursor // SLOTS_PER_BAR].extend(rests(n))
            cursor += n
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
        nxt = onsets[idx + 1] if idx + 1 < len(onsets) else s + 16
        bar = s // SLOTS_PER_BAR
        bar_end = (bar + 1) * SLOTS_PER_BAR
        room = min(nxt, bar_end) - s
        sustain = max(g[p][0] for p, _ in placed)
        if sustain * 2 >= room:  # nota quase preenche o espaço: não cria pausa residual
            sustain = room
        sound = floor_pow2_slots(min(room, sustain))
        dur = DUR_BY_SLOTS[sound]
        if len(placed) == 1:
            _, (string, fret) = placed[0]
            token = f"{fret}.{string}.{dur}"
        else:
            inner = " ".join(f"{fret}.{string}" for _, (string, fret) in placed)
            token = f"({inner}).{dur}"
        bars[bar].append(token)
        cursor = s + sound
        # preenche o restante até o próximo ataque com pausas
        gap_end = min(nxt, bar_end)
        if cursor < gap_end:
            bars[bar].extend(rests(gap_end - cursor))
            cursor = gap_end

    # completa o último compasso
    end = n_bars * SLOTS_PER_BAR
    while cursor < end:
        bar_end = (cursor // SLOTS_PER_BAR + 1) * SLOTS_PER_BAR
        n = bar_end - cursor
        bars[cursor // SLOTS_PER_BAR].extend(rests(n))
        cursor += n

    header = [
        f'\\title "{title}"',
        '\\subtitle "Transcrição automática"',
        f"\\tempo {bpm}",
        f"\\tuning {tuning['tex']}",
        "\\ts 4 4",
        "\\staff{score tabs}",
        f"\\instrument {tuning['program']}",
        ".",
    ]
    body = []
    for b in bars:
        if not b:
            b = ["r.1"]
        elif all(t.startswith("r.") for t in b) and len(b) > 1:
            b = ["r.1"]
        body.append(" ".join(b))
    # 4 compassos por linha para ficar legível
    lines = [" | ".join(body[i:i + 4]) for i in range(0, len(body), 4)]
    return "\n".join(header) + "\n" + " |\n".join(lines) + "\n", bpm, n_bars


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("midi")
    ap.add_argument("out")
    ap.add_argument("--instrument", choices=TUNINGS, default="guitar")
    ap.add_argument("--bpm", type=float)
    ap.add_argument("--title", default="Transcrição")
    a = ap.parse_args()
    text, bpm, n = convert(a.midi, a.instrument, a.bpm, a.title)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"alphaTex salvo em {a.out} ({n} compassos, {bpm} bpm)", file=sys.stderr)


if __name__ == "__main__":
    main()
