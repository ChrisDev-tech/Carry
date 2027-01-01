# Carry — Draagbare lokale AI met AutoFit

**Neem je AI op een USB-stick mee van de ene Linux-pc naar de andere.**
Carry helpt je in de terminal bij het programmeren, testen en leren.
Je eigen GGUF-model draait lokaal, ook in een afgesloten lab.

**[Download Carry voor Linux x86-64](https://github.com/ChrisDev-tech/Carry/releases/latest/download/Carry.AppImage)** · [SHA-256-controlesom](https://github.com/ChrisDev-tech/Carry/releases/latest/download/Carry.AppImage.sha256) · [Versie-informatie](https://github.com/ChrisDev-tech/Carry/releases/latest) · [English](README.md)

## AutoFit past zich aan de hardware aan

Wissel je van een werkstation met GPU naar een laptop met alleen een CPU?
Bij het starten controleert **AutoFit** de beschikbare CPU-capaciteit,
het werkgeheugen en het videogeheugen. Op basis daarvan kiest Carry welk deel
van het model op de GPU draait en stelt het de contextlengte en antwoordlimiet in.
Zonder geschikte GPU schakelt de automatische modus over op de CPU.
Je kunt hetzelfde model meenemen zolang het in het geheugen van de nieuwe pc past.

## Begin een taak met het ene model en maak die af met het andere

1. Zet in je projectmap het projectgeheugen aan met `/project on` voordat
   je aan de taak begint. Het staat standaard uit.
2. Leg vóór de wissel met `/project note TEKST` vast wat al klaar is en
   wat het volgende model nog moet doen.
3. Open `/model`, kies een ander GGUF-model en druk op **Enter**. Voer in
   dezelfde projectmap `/resume` uit. Bekijk de samenvatting en bevestig
   dat je die met je volgende opdracht wilt meesturen.

Bij de wissel wist Carry de chatgeschiedenis. Je notitie en de laatste
status van de taak en eventuele achtergrondopdracht gaan alleen met die
eerstvolgende opdracht mee.

## Wissel van engine in hetzelfde menu

Open `/model` en druk op **E**. Kies een andere engine zonder van model te
wisselen en druk op **Enter** om op te slaan. Met **A** in het enginemenu
laat je Carry automatisch kiezen.

| Toets in het enginemenu | Engine | Getest model |
| --- | --- | --- |
| **L** | **llama.cpp** (in de AppImage) | **Nemotron** |
| **S** | [**Strata**](PACKAGING.md#optional-strata-package-separate-from-carry) (apart te installeren) | **Qwen** |

Welke modellen werken, hangt af van het GGUF-bestand, de versie van de engine
en de beschikbare hardware.

## Lokale AI voor offline gebruik en air-gapped labs

Zet `Carry.AppImage` op een USB-stick en maak ernaast een map `models` aan.
Zet een geschikt `.gguf`-bestand in die map. De AppImage ondersteunt
de CPU en geschikte GPU's via Vulkan. Het model draait lokaal zonder internet,
cloudaccount of API-sleutel.

Zet voor onderwijs, softwaretests of een geautoriseerde red-teamtraining
het model en de benodigde hulpmiddelen vooraf klaar. Gebruik een goedgekeurde, beschrijfbare
USB-stick. De Linux-pc (x86-64) moet programma's vanaf die stick kunnen starten.
Carry kan op verzoek websites ophalen. Het lab zorgt voor de netwerkisolatie.

## Aan de slag

**Vanuit de broncode** volg je de [bouwinstructies](README.md#build-and-test).
Voer daarna `./Carry /doctor` of `./Carry --config` uit. Met een lokale API
kun je zonder meegeleverde engine beginnen. De broncode bevat geen AppImage,
modellen, runtimebibliotheken of persoonlijke instellingen.

**Met de AppImage** maak je het bestand eerst uitvoerbaar met
`chmod +x ./Carry.AppImage`. Start `./Carry.AppImage --config` voor automatische hardwarekeuze of
`./Carry.AppImage --cpu-only --config` voor de CPU-modus. Kies met **P** of **F**
je eigen GGUF-bestand. De optionele Strata-runtime wordt apart geïnstalleerd.

Open `/model` en druk op **H** voor de instellingen. Met **X Verify changes**
schakel je achteraf controleren in of uit. De standaard is uit. Druk op Enter
om dit te bewaren. Met `/verify` zie je de huidige stand.

## Beslissingen en toestemming voor Bash

**Controleer na een update je instellingen met `/status`.** Carry behoudt
je eerdere keuze. Je kunt die wijzigen met **Y** in de instellingen.

- **`/decision on`** staat standaard aan bij een nieuwe installatie. Carry
  vraagt om een keuze bij verschillende uitkomsten en om toestemming voor
  de meeste Bash-opdrachten en achtergrondtaken. Herkende inspectieopdrachten
  en bepaalde bouw- en testopdrachten binnen `/build` kunnen direct starten.
- **`/decision off`** laat het model zelf kiezen. Waar de taak Bash toestaat,
  starten gewone opdrachten en achtergrondtaken zonder bevestiging.
  Ze kunnen met jouw gebruikersrechten bestanden wijzigen of verwijderen,
  ook buiten de projectmap.

Voor interactieve terminalacties en directe `sudo`-opdrachten van het model
blijft toestemming nodig. Gebruik `/read` voor inspectie zonder Bash of
achtergrondtaken. De lijst met inspectieopdrachten biedt geen garantie
dat een programma alleen leest.

## Hulpmiddelen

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

De ontwikkeling van Carry begon in december 2026 met ondersteuning van ChatGPT en Codex.
