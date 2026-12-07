# PDF → Spicci CSV

Utility desktop in Python + PyQt6 per convertire estratti conto PDF di **BBVA**, **Trade Republic** e **Revolut** in un file CSV unificato pronto per l'importazione in **Spicci**.

## Funzionalità principali

- **Rilevamento automatico della banca (`detect_provider`)**:
  - **BBVA**: supporta i formati degli estratti conto trimestrali 2022–2026, rimuove automaticamente intestazioni/piè di pagina (inclusi codici e numeri pagina spezzati) e verifica la quadratura matematica dei saldi (`balance_ok`).
  - **Trade Republic**: estrae saldi iniziale/finale dal riepilogo `Conto corrente`, ricompatta date italiane su più righe e descrizioni multilinea (es. piani di accumulo con ISIN e quantità), inferisce il segno (`+`/`-`) dal saldo progressivo e verifica la quadratura.
  - **Revolut**: estrae `Saldo di apertura` / `Saldo di chiusura` e i movimenti dalla sezione `Riepilogo delle transazioni` gestendo descrizioni multilinea e verificando il saldo riga per riga.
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
3. Lascia vuoto **Forza Conto** per usare automaticamente il provider rilevato (`BBVA`, `Trade Republic`, `Revolut`), oppure inserisci un nome conto personalizzato.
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
├── version.txt            # Versione corrente (0.5.0)
├── requirements.txt       # Dipendenze Python
├── tests/
│   └── test_parser.py     # Unit test e verifica cartella PDF
├── LICENSE                # Licenza MIT
└── README.md
```

## Licenza

Distribuito sotto licenza **MIT**. Vedi il file [`LICENSE`](LICENSE) per i dettagli.

Autore: **Enrico Martini**
