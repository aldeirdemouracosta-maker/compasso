# music-tab — YouTube/áudio → partitura + tablatura

Fluxo: `yt-dlp` → `Demucs` (separa guitarra/baixo/piano) → `Basic Pitch` (áudio→MIDI)
→ `midi2alphatex.py` (MIDI→partitura+tab) → `web/index.html` (alphaTab, duas abas).

## Instalação (use Python 3.11 ou 3.12; basic-pitch não instala no 3.13)
    python3.11 -m venv .venv && source .venv/bin/activate
    pip install "setuptools<81" -r requirements.txt     # demucs baixa o PyTorch (grande)
    # ffmpeg precisa estar instalado no sistema

## Uso
    python pipeline.py "https://www.youtube.com/watch?v=XXXXXXXXXXX" --stem guitar --bpm 100
    python pipeline.py musica.mp3 --stem bass --instrument bass
    python pipeline.py musica.wav --no-separation        # pula o Demucs (mais rápido, menos preciso)
    python pipeline.py valsa.m4a --no-separation --ts 3/4 --grid 8 --bpm 186 --follow-beat --clean --voices   # violão solo (--bass-clef: baixo em clave de fá)
    # melodia de uma nota por vez: acrescente --melody (tira notas a mais)
    python serve.py                                      # depois abra http://localhost:8000/web/?song=<nome>

Na página: aba **Vídeo/Áudio** (cole um link do YouTube ou use o áudio local) e aba
**Partitura & Tab**. Marque "Seguir o vídeo/áudio" para o cursor acompanhar o que está tocando;
use "Ajuste" (segundos) para alinhar. Informar `--bpm` correto melhora muito o alinhamento.

## Recursos de estudo (na página)
- **Trechos:** arraste sobre a partitura ou digite compassos; loop, velocidade 50–125%, metrônomo, "subir velocidade a cada volta".
- **Sequência de loops:** `50% x2, 75% x2, 100% x4` repete o trecho em velocidades crescentes.
- **Rótulos rítmicos:** sílabas Kodály (ta, ti-ti, ti-ka), Takadimi (ta ka di mi) e mnemônicas editáveis (JSON salvo no navegador).
- **Avaliar ritmo:** bata (espaço), use microfone ou MIDI; cada batida é marcada no tempo/adiantada/atrasada, com resumo por volta e calibração de latência.

## Interface
`web/index.html` (marca **Compasso**): painel de controles à esquerda, partitura como folha de papel e régua de pulso embaixo; no celular a ordem é transporte, partitura e blocos.
Ícones em SVG embutido, fontes Bricolage Grotesque e Instrument Sans em `web/fonts/`. Mockups em `out/mockup/` (`prancha_mockup.png` e telas separadas).

## Limitações
- Transcrição automática erra notas; revise a tab. Quantização fixa em 4/4 e semicolcheias.
- Use apenas para estudo pessoal; respeite os termos do YouTube e os direitos autorais.
