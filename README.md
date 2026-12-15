# PDF → Spicci CSV

Utility desktop in Python + PyQt6 per convertire estratti conto PDF di **BBVA**, **Trade Republic**, **Revolut** e **CartaBCC** in un file CSV unificato pronto per l'importazione in **Spicci**.

## Funzionalità principali

- **Rilevamento automatico della banca (`detect_provider`)**:
  - **BBVA**: supporta i formati degli estratti conto trimestrali 2022–2026, rimuove automaticamente intestazioni/piè di pagina (inclusi codici e numeri pagina spezzati) e verifica la quadratura matematica dei saldi (`balance_ok`).
  - **Trade Republic**: estrae saldi iniziale/finale dal riepilogo `Conto corrente`, ricompatta date italiane su più righe e descrizioni multilinea (es. piani di accumulo con ISIN e quantità), inferisce il segno (`+`/`-`) dal saldo progressivo e verifica la quadratura.
  - **Revolut**: estrae `Saldo di apertura` / `Saldo di chiusura` e i movimenti dalla sezione `Riepilogo delle transazioni` gestendo descrizioni multilinea e verificando il saldo riga per riga.
  - **CartaBCC (Numia S.p.A. / BCC)**: supporta sia il formato **Estratto Conto** (`Situazione contabile in euro` / `Estratto conto mensile in euro`, escludendo `SALDO PRECEDENTE`/`SALDO ATTUALE` dalle transazioni e convertendo i segni in convenzione Spicci con verifica di saldo e riepiloghi) sia il formato **Lista Movimenti** (ignorando `Lista Autorizzazioni`, gestendo testo multilinea/colonne disallineate, importi in formato italiano o anglosassone, valuta estera es. `USD` in descrizione e verifica rispetto a `Totale Movimenti`):
    - **Imposta di bollo / voci di sola commissione** (`Importo EURO = 0.00`, `Commissioni != 0.00`, es. `IMPOSTA DI BOLLO` `-2.00`): importata come singola transazione con importo pari a `Commissioni`.
    - **Movimenti con commissioni separate** (`Importo EURO != 0.00` e `Commissioni != 0.00`, es. distributori carburante `-0.62` o conversione valuta `-0.16`): importati come due voci distinte nella stessa data (`Importo EURO` per l'acquisto e `Commissioni <descrizione>` per la commissione), mantenendo la piena tracciabilità, la categorizzazione separata su Spicci e la quadratura esatta con `Totale Movimenti`.
- **Unione CSV e deduplicazione (`write_spicci_csv`)**:
  - Permette di partire da un **CSV Base** esistente e accodare i nuovi movimenti senza duplicati (chiave `(Data, Importo_normalizzato, Descrizione)`), preservando categorie e tag già assegnati.
  - Assegna automaticamente il nome del conto dal provider rilevato oppure permette di impostare manualmente `Forza Conto`.
  - **Saldo iniziale escluso dal CSV per default**: l'opzione `Includi riga Saldo Iniziale` è disattivata di default, perché l'importazione di righe di saldo iniziale per più estratti conto farebbe sì che Spicci le interpreti come entrate, falsando i totali mensili (il saldo iniziale del conto va impostato direttamente nelle impostazioni del conto su Spicci). La verifica matematica interna della quadratura (`balance_ok`) continua comunque a essere eseguita per ogni PDF e mostrata nel log.
  - Esporta in formato `utf-8-sig` con `csv.QUOTE_ALL`, ordinato per data decrescente.
- **Architettura modulare**:
  - `statement_parser.py`: logica di parsing, validazione saldi ed esportazione CSV.
  - `main.py`: interfaccia grafica PyQt6 con menu `Aiuto` (`Guida`, `Info / About`), log di verifica saldi e pulsante `Esci`.

## Requisiti

- Python `>= 3.10`
- `PyQt6 >= 6.6.0`
- `pypdf >= 4.0.0`

## Installazione

```bash
git clone https://github.com/enkas79/PDF_to_Spicci.git
cd PDF_to_Spicci
python -m venv .venv
```

Attiva l'ambiente virtuale e installa le dipendenze:

- **Windows (PowerShell)**:
  ```powershell
  .\.venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  ```
- **Linux / macOS**:
  ```bash
  source .venv/bin/activate
  pip install -r requirements.txt
  ```

## Utilizzo

### Interfaccia grafica (GUI)

```bash
python main.py
```

1. Clicca **Aggiungi PDF...** o **Aggiungi Cartella...** per caricare gli estratti conto PDF.
2. *(Opzionale)* Seleziona un **CSV Base** esistente da unire e mantieni attivo **Salta duplicati**.
3. Lascia vuoto **Forza Conto** per usare automaticamente il provider rilevato (`BBVA`, `Trade Republic`, `Revolut`, `CartaBCC`), oppure inserisci un nome conto personalizzato.
4. Mantieni disattivata **Includi riga Saldo Iniziale** per l'importazione in Spicci (imposta il saldo iniziale direttamente su Spicci; il parser continua comunque a verificare la quadratura matematica dei saldi nel log).
5. Clicca **Genera CSV Unico...** per esportare il CSV pronto per Spicci.

### Test e verifica rapida da terminale

Eseguire la suite di unit test:

```bash
python -m unittest discover -s tests -v
```

Verificare tutti i PDF presenti in una cartella specifica:

```bash
python tests/test_parser.py percorso/cartella_pdf
```

## Struttura del progetto

```text
PDF_to_Spicci/
├── main.py                # GUI PyQt6
├── statement_parser.py    # Logica di parsing multi-banca ed export CSV
├── version.txt            # Versione corrente (0.6.0)
├── requirements.txt       # Dipendenze Python
├── tests/
│   └── test_parser.py     # Unit test e verifica cartella PDF
├── LICENSE                # Licenza MIT
└── README.md
```

## Licenza

Distribuito sotto licenza **MIT**. Vedi il file [`LICENSE`](LICENSE) per i dettagli.

Autore: **Enrico Martini**
