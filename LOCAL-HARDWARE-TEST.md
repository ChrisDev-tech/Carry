# Physical acceptance — Carry

Behoud de originele Carry en bestaande NVIDIA 555/Strata-installatie. Gebruik een aparte werkkopie en test eerst de CPU-only AppImage of de nieuwe C++ client naast je originele runtime. Kopieer de oude engine niet over met de CPU-versie.

- ThinkPad P15 Gen1, Quadro RTX 5000 16 GB / 64 GB RAM: Qwen Q6 referentie (gemelde 50 tok/s), NemoChonk IQ3_XXS (eerder gemelde 15 tok/s, later 17,1 tok/s bij 131.072 context; exacte engine in die laatste log niet bevestigd). Vergelijk exact hetzelfde model, context, engine en settings; de opgegeven gemiddelde snelheden zijn nog niet automatisch 20k-duurbenchmarks.
- Dell Precision 7560, RTX A3000 6 GB: Q6 als het past; IQ3 als aparte referentietest.
- CPU-only HP en 16 GB machine: Qwen IQ3_XS referentie. HP 11 tok/s is gemeld, configuratie nog verifiëren.
- NPU-laptop: aparte bootable USB en fysieke tests met daadwerkelijke NPU-bezetting; de CPU-only AppImage bewijst geen NPU-ondersteuning.

Ondergrens 16.000 **werkelijk gegenereerde** tokens; 20.000 referentie, 32.000 doel (geen bovengrens); AutoFit-output wordt per request uit de beschikbare context berekend; context totaal maximaal 200.000 en modelgrens. GPU minimaal 5 tok/s, CPU minimaal 3 tok/s. Meet wall-clock-snelheid en actuele tokentelling, desgewenst 3 korte proeven en één lange proef. Registreer prompt processing, tijd tot eerste token, RAM/VRAM, engine, quant, MTP, driver, sensorwaarden, foutmeldingen en outputkwaliteit. Warm maar stabiel mag niet automatisch terugschakelen; native governor grijpt in op echte gemeten temperatuurtrend nabij limiet of een werkelijk kritische waarde. Sensorloze hardware kan niet als thermisch gevalideerd worden beschouwd. Bestaande GPU-engines houden hun eigen beschermingen; native governor is alleen CPU-getest. De 80% RAM/VRAM-doelen en bestaande gecontroleerde mmap-offload blijven van toepassing in de oude planner. De nieuwe directe CPU-kwalificatie weigert modellen die niet resident binnen het geheugenbudget passen, geen claim van versneld swappen.

De CPU-kandidaat bevat verschillende x86-64 CPU-instructiesets. Importeer via `/import-engine ID`, kwalificeer via de updater op de fysieke machine; pas dan lokaal activeren. Gebruik rollback als het resultaat niet goed is. Voor gebruik op een USB-stick: bestandssysteem met bestanden groter dan 4 GiB (geen FAT32), controleer vrije ruimte en SHA-256, test offline vanuit een andere werkmap. Gebruik een aparte bootable stick voor NPU-proeven. Sla altijd het originele model en stabiele engine op.

For a repeatable comparison across laptops, run `python3 Carry-benchmark.py` from the source directory with the reference Qwen IQ4_XS. It requests exactly 8,192 generated tokens and records actual token counts and hardware. That comparison alone does not meet the 16K long-output qualification.

Long-output harness (only with an already running authorized local model server):

```bash
python3 engines/benchmark.py --url http://127.0.0.1:1234 --model MODEL_ID \
    --mode llama --device gpu --output 20000 --force-length --receipt qwen-gpu-receipt.json
```

Gebruik voor een OpenAI-compatible lokale Strata API `--mode openai`. Indien de engine geen betrouwbare tokentelling levert of force-length niet ondersteunt, geeft het script geen ongefundeerde PASS. Gebruik `--device cpu` voor de CPU-proef. Een geforceerde lange uitvoer meet capaciteit, niet redeneerkwaliteit.
