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
3. Klikni na ikonu rozšíření: popup ukáže ID, barvu a LLM; *Analyzovat*
   spustí analýzu. Stejné ovládání je i v panelu vpravo dole.
4. JSON se uloží do `data/reports/` a zároveň se stáhne do `Downloads/chess/`.

Po prvním načtení rozšíření (nebo po jeho reloadu) nemá už otevřený tab
content script. Popup ho do tabu sám vstříkne, takže obnovení stránky není
nutné — pokud se panel přesto neobjeví, zmáčkni F5.

## Přijímané tvary URL

| URL | ID |
|---|---|
| `lichess.org/VS5sTzCF` | `VS5sTzCF` |
| `lichess.org/game/VS5sTzCF` | `VS5sTzCF` |
| `lichess.org/VS5sTzCF/white` | `VS5sTzCF` |
| `lichess.org/game/VS5sTzCFMUin` | `VS5sTzCF` (prvních 8) |

Lichess ID hry má přesně 8 znaků. Pokud adresa nese znaků víc, bere se
prvních osm; rezervované routy (`/training`, `/analysis`, …) se ignorují.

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
| Panel se neobjeví | klikni na ikonu rozšíření (popup vstříkne obsah), nebo F5 |
| Popup píše „tato stránka není hra" | adresa není `lichess.org/<8 znaků>` |

## Omezení

- Chrome na Androidu rozšíření nespustí.
- Safari vyžaduje konverzi přes `safari-web-extension-converter`.
- Token je v `data/bridge_token` (gitignored) a nikdy se neposílá do repa.
