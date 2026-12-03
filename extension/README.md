# Lichess Coach Bridge — extension

MV3 rozšíření, které zachytí ID hry na lichess.org a pošle ho lokálnímu
bridge (`scripts/bridge.py`). Funguje pro anonymní i rated hry, protože ID
čte z URL, ne ze seznamu her účtu.

## Instalace

1. Spusť bridge: `python scripts/bridge.py` (musí běžet, dokud analyzuješ).
2. Zjisti token: `python scripts/bridge.py --print-token`.
3. `chrome://extensions` → zapni *Developer mode* → *Load unpacked* → vyber
   tuto složku (`extension/`).
4. Klikni na ikonu rozšíření → vlož token → *Uložit* → *Otestovat připojení*.

## Použití

1. Hraj hru na lichess.org (anonymně i na účtu).
2. Při načtení hry se ID samo uloží — zavřením tabu už nic neztratíš.
3. Vpravo dole je panel: vyber perspektivu, případně LLM, klikni *Analyzovat*.
4. JSON se uloží do `data/reports/` a zároveň se stáhne do `Downloads/chess/`.

## Volby

| Volba | Význam |
|---|---|
| Perspektiva | `Bílý` / `Černý` / `Obě` — obě znamená dvě analýzy, tedy 2× čas |
| LLM | Zapne narativ od provider cascade; default vypnuto |
| Port | Musí sedět s `--port` bridge (default 8765) |

## Řešení problémů

| Příznak | Příčina |
|---|---|
| „Bridge neběží" | nespustil jsi `scripts/bridge.py`, nebo jiný port |
| „Chybí token" | token není uložený v nastavení rozšíření |
| „Barvu nelze přečíst" | deska nemá orientaci; vyber perspektivu ručně |
| Panel se neobjeví | otevři přímo `lichess.org/<id>`, ne jinou stránku |

## Omezení

- Chrome na Androidu rozšíření nespustí.
- Safari vyžaduje konverzi přes `safari-web-extension-converter`.
- Token je v `data/bridge_token` (gitignored) a nikdy se neposílá do repa.
