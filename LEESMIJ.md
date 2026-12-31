# Carry voor Linux x86-64

Carry is een draagbare lokale programmeerassistent. De originele ontwikkeling
is in december 2026 begonnen met ondersteuning van ChatGPT en Codex.

**Vanuit de broncode** volg je de [bouwinstructies](README.md#build-and-test).
Voer daarna `./Carry /doctor` of `./Carry --config` uit. Met een lokale API
kun je zonder meegeleverde engine beginnen. De broncode bevat geen AppImage,
modellen, runtimebibliotheken of persoonlijke instellingen.

**Met de AppImage** maak je het bestand eerst uitvoerbaar met
`chmod +x ./Carry.AppImage`. Start `./Carry.AppImage --config` voor automatische hardwarekeuze of
`./Carry.AppImage --cpu-only --config` voor de CPU-modus. Voor lokale inferentie kies je een
los GGUF-model. De optionele Strata-runtime wordt apart geïnstalleerd.

Kies de GGUF met P/F en de engine onafhankelijk via E. De automatische
hardwareplanning is aangepast aan de beschikbare hardware; gebruik de gemeten
benchmarkresultaten voor een daadwerkelijke vergelijking.

Open `/model` en druk op **H** voor de instellingen. Met **X Verify changes**
schakel je achteraf controleren in of uit. De standaard is uit. Druk op Enter
om dit te bewaren. Met `/verify` zie je de huidige stand.

- `/doctor` toont de lokale configuratie en de laatste toolfout van deze sessie.
- `/read which git` zoekt een programma op Parrot zonder het te starten.
- `/read --files toon regels 100 tot 130 uit src/main.cpp` leest een gedeelte
  van een tekstbestand tot 1 MiB. Je kunt ook naar een functie vragen.

Zie de [bronboom](SOURCE-MAP.md#source-tree) en de [functiecontracten](SOURCE-MAP.md#contract-quick-reference).

De actuele Engelse gebruikershandleiding staat in
[Carry-Manual.txt](Carry-Manual.txt). Technische documentatie:
[README.md](README.md), [ENGINE-ADAPTER.md](ENGINE-ADAPTER.md),
[WINDOW-TOOLS.md](WINDOW-TOOLS.md), [PACKAGING.md](PACKAGING.md) en
[AGENTS.md](AGENTS.md).

Bewaar een werkende installatie, runtime en model tot de nieuwe kandidaat
de regressietests én de praktijktest op de betreffende laptop heeft doorstaan.
