from __future__ import annotations

import csv
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import statement_parser  # noqa: E402
from statement_parser import (  # noqa: E402
    FOOTER_TAIL_RE,
    StatementResult,
    __version__,
    detect_provider,
    is_noise_line,
    load_version,
    normalize_csv_amount,
    parse_bbva_pdf,
    parse_cartabcc_pdf,
    parse_flexible_amount,
    parse_revolut_pdf,
    parse_statement_pdf,
    parse_tr_pdf,
    write_spicci_csv,
)


def find_pdf_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(folder.glob("*.pdf"))


def verify_pdf_folder(folder: Path) -> int:
    pdf_files = find_pdf_files(folder)
    if not pdf_files:
        print(f"Nessun file PDF trovato in '{folder}'.")
        return 0

    all_ok = True
    for pdf_path in pdf_files:
        try:
            res: StatementResult = parse_statement_pdf(pdf_path)
            status = "OK" if res.balance_ok else f"DISCREPANZA (calc={res.final_calc_balance})"
            print(
                f"[{res.provider}] [{pdf_path.name}] movimenti={len(res.transactions)} | "
                f"balance_ok={res.balance_ok} ({status})"
            )
            if not res.balance_ok or len(res.transactions) == 0:
                all_ok = False
        except (FileNotFoundError, ValueError, RuntimeError) as exc:
            print(f"[ERRORE] {pdf_path.name}: {exc}", file=sys.stderr)
            all_ok = False

    return 0 if all_ok else 1


def _make_mock_reader(pages_text: list[str]) -> MagicMock:
    mock_pages = []
    for text in pages_text:
        page = MagicMock()
        page.extract_text.return_value = text
        mock_pages.append(page)
    reader = MagicMock()
    reader.pages = mock_pages
    return reader


class TestStatementParser(unittest.TestCase):
    def test_version_is_0_6_0_and_fallback(self) -> None:
        self.assertEqual(__version__, "0.6.0")
        self.assertEqual((PROJECT_ROOT / "version.txt").read_text(encoding="utf-8").strip(), "0.6.0")
        with patch.object(statement_parser, "VERSION_FILE", PROJECT_ROOT / "missing_version.txt"):
            self.assertEqual(load_version(), "0.6.0")

    def test_detect_provider(self) -> None:
        self.assertEqual(detect_provider("BANCO BILBAO VIZCAYA ARGENTARIA\nEstratto conto trimestrale"), "BBVA")
        self.assertEqual(detect_provider("TRADE REPUBLIC BANK GMBH\nTRANSAZIONI SUL CONTO"), "Trade Republic")
        self.assertEqual(
            detect_provider("Estratto conto personalizzato\nRevolut Bank UAB\nRiepilogo delle transazioni"),
            "Revolut",
        )
        self.assertEqual(
            detect_provider("Situazione contabile in euro\nSALDO PRECEDENTE A VS. DEBITO 114,00\nNumia S.p.A."),
            "CartaBCC",
        )
        self.assertEqual(
            detect_provider(
                "ENRICO MARTINI\n528287******7667\nLista Movimenti\n"
                "21/02/2026\n06:52:43 -20.00Revolut**8570* Dublin IRL23/02/2026 EUR-20.00 0.00\n"
                "Totale Movimenti EUR-20.00"
            ),
            "CartaBCC",
        )
        # Un bonifico verso Revolut dentro un estratto BBVA non deve cambiare il provider
        self.assertEqual(
            detect_provider("BANCO BILBAO VIZCAYA ARGENTARIA\n10/11 10/11 BONIFICI Revolut -50,00 100,00"),
            "BBVA",
        )
        with self.assertRaises(ValueError):
            detect_provider("Banca Sconosciuta S.p.A.\nDocumento generico")

    def test_is_noise_line_footer_variants(self) -> None:
        noise_samples = [
            "",
            "   ",
            "I0161_2",
            "4I0161_2",
            "5I0161_2",
            "12I0161_2",
            "10161_2",
            "2/5",
            "2 / 5",
            "2/",
            "2/ 5I0161_2",
            "2/5 I0161_2",
            "2/5 5I0161_2",
            "5I0161_2 2/5",
            "Estratto conto trimestrale",
            "Causale Importo Saldo",
            "IBAN: IT00X0000000000000000000000",
        ]
        for line in noise_samples:
            with self.subTest(line=line):
                self.assertTrue(is_noise_line(line))

        valid_samples = [
            "15/11 15/11 Pagamento POS -12,50 1.234,56",
            "02/10 01/10",
            "RATA 2/5 FINANZIAMENTO",
            "Spesa supermercato del 12/05",
        ]
        for line in valid_samples:
            with self.subTest(line=line):
                self.assertFalse(is_noise_line(line))

    def test_footer_tail_regex_preserves_amounts_and_dates(self) -> None:
        cases = [
            ("Pagamento POS -12,50 1.234,56 5I0161_2", "Pagamento POS -12,50 1.234,56"),
            ("Pagamento POS -12,50 1.234,56 4I0161_2", "Pagamento POS -12,50 1.234,56"),
            ("Pagamento POS -12,50 1.234,56 10161_2", "Pagamento POS -12,50 1.234,56"),
            ("Pagamento POS -12,50 1.234,56 2/5", "Pagamento POS -12,50 1.234,56"),
            ("Pagamento POS -12,50 1.234,56 2/ 5I0161_2", "Pagamento POS -12,50 1.234,56"),
            ("Pagamento POS -12,50 1.234,56 2/5 5I0161_2", "Pagamento POS -12,50 1.234,56"),
            ("Pagamento POS -12,50 1.234,565I0161_2", "Pagamento POS -12,50 1.234,56"),
            ("Pagamento POS del 12/05 -12,50 1.234,56", "Pagamento POS del 12/05 -12,50 1.234,56"),
            ("Pagamento POS del 12/05 -12,50 1.234,56 10161_2", "Pagamento POS del 12/05 -12,50 1.234,56"),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                cleaned = FOOTER_TAIL_RE.sub("", raw).strip()
                self.assertEqual(cleaned, expected)

    def test_parse_bbva_pdf_multipage_with_footers(self) -> None:
        page1_text = "\n".join(
            [
                "Estratto conto trimestrale",
                "Periodo di riferimento 01/10/2024 - 31/12/2024",
                "Saldo inizio trimestre: 1.000,00 EUR",
                "Data contabile valuta Causale Importo (EUR) Saldo (EUR)",
                "05/10 05/10 Stipendio ottobre +1.500,00 2.500,00",
                "12/10 12/10 Pagamento POS 12/10 -50,00 2.450,00 5I0161_2",
                "I0161_2 1 / ",
                "3",
            ]
        )
        page2_text = "\n".join(
            [
                "Estratto conto trimestrale",
                "Causale Importo Saldo",
                "18/10 18/10 Addebito utenza",
                "Luce casa -100,00 2.350,00 2/5",
                "4I0161_2",
                "25/10 25/10 Ricarica telefonica -20,00 2.330,00 10161_2",
                "Saldo fine trimestre: 2.330,00 EUR",
            ]
        )

        mock_reader = _make_mock_reader([page1_text, page2_text])
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            with patch.object(statement_parser, "PdfReader", return_value=mock_reader):
                res = parse_statement_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        self.assertEqual(res.provider, "BBVA")
        self.assertTrue(res.balance_ok)
        self.assertEqual(len(res.transactions), 4)
        self.assertEqual(res.final_calc_balance, 2330.00)
        self.assertEqual(res.transactions[1].descrizione, "Pagamento POS 12/10")
        self.assertEqual(res.transactions[2].descrizione, "Addebito utenza Luce casa")
        self.assertEqual(res.transactions[3].descrizione, "Ricarica telefonica")

    def test_parse_bbva_pdf_2026_format(self) -> None:
        page1_text = "\n".join(
            [
                "Estratto conto trimestrale",
                "Periodo di riferimento 01/10/2025 fino a 01/01/2026",
                "Saldo inizio trimestre: 982,58 (EUR)",
                "Data contabile Data valuta Causale Importo (EUR) Saldo (EUR)",
                "02/10 01/10",
                "LIQUIDAZIONE INTERESSI",
                "3,25 985,83",
                "27/10 25/10 TRASFERIMENTO SONIA BORTIGNON 400,00 1.385,83",
                "Saldo fine trimestre: 1.385,83 (EUR)",
                "Ti ringraziamo per la collaborazione",
                "verde: 800 17 26 39.",
            ]
        )
        mock_reader = _make_mock_reader([page1_text])
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            with patch.object(statement_parser, "PdfReader", return_value=mock_reader):
                res = parse_bbva_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        self.assertEqual(res.provider, "BBVA")
        self.assertTrue(res.balance_ok)
        self.assertEqual(res.period_start_iso, "2025-10-01")
        self.assertEqual(res.initial_balance, 982.58)
        self.assertEqual(len(res.transactions), 2)
        self.assertEqual(res.transactions[0].data_iso, "2025-10-02")
        self.assertEqual(res.transactions[1].descrizione, "TRASFERIMENTO SONIA BORTIGNON")

    def test_parse_tr_pdf_multipage_and_sign_inference(self) -> None:
        page1_text = "\n".join(
            [
                "TRADE REPUBLIC BANK GMBH",
                "ESTRATTO CONTO",
                "01 dic 2026 - 31 dic 2026",
                "RIEPILOGO DELL'ESTRATTO CONTO",
                "PRODOTTO SALDO INIZIALE IN ENTRATA IN USCITA SALDO FINALE",
                "Conto corrente 1.000,00 € 502,50 € 150,00 € 1.352,50 €",
                "TRANSAZIONI SUL CONTO",
                "DATA TIPO DESCRIZIONE IN ENTRATA IN USCITA SALDO",
                "01 dic",
                "2026 Commercio Savings plan execution IE00B4L5Y983",
                "iShares Core MSCI World UCITS ETF, quantity: 0.4912",
                "50,00 € 950,00 €",
                "05 dic",
                "2026",
                "Bonifico SEPA Ricevuto da Enrico Martini",
                "500,00 € 1.450,00 €",
                "Pagina 1 di 2",
            ]
        )
        page2_text = "\n".join(
            [
                "TRADE REPUBLIC BANK GMBH",
                "DATA TIPO DESCRIZIONE IN ENTRATA IN USCITA SALDO",
                "10 dic 2026 Pagamento carta Supermercato 100,00 € 1.350,00 €",
                "31 dic",
                "2026 Interessi Liquidazione interessi 2,50 € 1.352,50 €",
                "PANORAMICA DEL SALDO",
                "Saldo finale 1.352,50 €",
            ]
        )

        mock_reader = _make_mock_reader([page1_text, page2_text])
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            with patch.object(statement_parser, "PdfReader", return_value=mock_reader):
                res = parse_statement_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        self.assertEqual(res.provider, "Trade Republic")
        self.assertTrue(res.balance_ok)
        self.assertEqual(res.period_start_iso, "2026-12-01")
        self.assertEqual(res.initial_balance, 1000.00)
        self.assertEqual(res.final_calc_balance, 1352.50)
        self.assertEqual(res.final_pdf_balance, 1352.50)
        self.assertEqual(len(res.transactions), 4)

        self.assertEqual(res.transactions[0].data_iso, "2026-12-01")
        self.assertEqual(res.transactions[0].importo, -50.00)
        self.assertIn("Savings plan execution IE00B4L5Y983", res.transactions[0].descrizione)
        self.assertIn("quantity: 0.4912", res.transactions[0].descrizione)

        self.assertEqual(res.transactions[1].data_iso, "2026-12-05")
        self.assertEqual(res.transactions[1].importo, 500.00)
        self.assertEqual(res.transactions[2].importo, -100.00)
        self.assertEqual(res.transactions[3].importo, 2.50)

    def test_parse_tr_pdf_detects_final_balance_mismatch(self) -> None:
        page_text = "\n".join(
            [
                "TRADE REPUBLIC BANK GMBH",
                "Conto corrente 100,00 € 0,00 € 20,00 € 99,00 €",
                "TRANSAZIONI SUL CONTO",
                "02 dic",
                "2026 Pagamento Bar 20,00 € 80,00 €",
                "PANORAMICA DEL SALDO",
            ]
        )
        mock_reader = _make_mock_reader([page_text])
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            with patch.object(statement_parser, "PdfReader", return_value=mock_reader):
                res = parse_tr_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        self.assertFalse(res.balance_ok)
        self.assertEqual(res.final_calc_balance, 80.00)
        self.assertEqual(res.final_pdf_balance, 99.00)

    def test_parse_revolut_pdf_multipage(self) -> None:
        page1_text = "\n".join(
            [
                "Estratto conto personalizzato",
                " 1 dic 2026 - 6 dic 2026",
                "Generato il 6 dic 2026",
                "Revolut Bank UAB (Italian Branch)",
                "Saldo di apertura 118,45€",
                "Saldo di chiusura 148,45€",
            ]
        )
        page2_text = "\n".join(
            [
                "Estratto conto personalizzato",
                " 1 dic 2026 - 6 dic 2026",
                "Generato il 6 dic 2026",
                "Conti correnti Estratti conto delle operazioni",
                "Conto personale (EUR)",
                "Riepilogo delle transazioni",
                "Data Descrizione Categoria",
                "Denaro in ",
                "entrata",
                "/uscita",
                "Saldo Imposte ritenute Altre imposte Costi",
                "1 dic 2026 Pagamento da parte di ALICE ",
                "MARTINI",
                "Altri 18,05€ 136,50€ 0,00€ 0,00€ 0,00€",
                "1 dic 2026 To Bitpanda Altri -20,00€ 116,50€ 0,00€ 0,00€ 0,00€",
            ]
        )
        page3_text = "\n".join(
            [
                "Estratto conto personalizzato",
                " 1 dic 2026 - 6 dic 2026",
                "Generato il 6 dic 2026",
                "Data Descrizione Categoria",
                "Denaro in ",
                "entrata",
                "/uscita",
                "Saldo Imposte ritenute Altre imposte Costi",
                "5 dic 2026 Pagamento da BITPANDA ",
                "PAYMENTS GMBH",
                "Ricarica 32,00€ 148,50€ 0,00€ 0,00€ 0,00€",
                "Totale 30,05€ 0,00€ 0,00€ 0,00€",
            ]
        )
        # Corregge saldo finale coerente: 118.45 + 18.05 - 20.00 + 32.00 = 148.50
        page1_text = page1_text.replace("148,45€", "148,50€")

        mock_reader = _make_mock_reader([page1_text, page2_text, page3_text])
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            with patch.object(statement_parser, "PdfReader", return_value=mock_reader):
                res = parse_statement_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        self.assertEqual(res.provider, "Revolut")
        self.assertTrue(res.balance_ok)
        self.assertEqual(res.period_start_iso, "2026-12-01")
        self.assertEqual(res.initial_balance, 118.45)
        self.assertEqual(res.final_calc_balance, 148.50)
        self.assertEqual(res.final_pdf_balance, 148.50)
        self.assertEqual(len(res.transactions), 3)
        self.assertEqual(res.transactions[0].importo, 18.05)
        self.assertIn("Pagamento da parte di ALICE MARTINI", res.transactions[0].descrizione)
        self.assertEqual(res.transactions[1].importo, -20.00)
        self.assertEqual(res.transactions[2].data_iso, "2026-12-05")
        self.assertEqual(res.transactions[2].importo, 32.00)

        # Verifica anche il callable diretto parse_revolut_pdf con mock
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp2:
            tmp_path2 = Path(tmp2.name)
        try:
            with patch.object(statement_parser, "PdfReader", return_value=mock_reader):
                res2 = parse_revolut_pdf(tmp_path2)
            self.assertEqual(res2.provider, "Revolut")
            self.assertTrue(res2.balance_ok)
        finally:
            tmp_path2.unlink(missing_ok=True)

    def test_parse_flexible_amount_italian_and_anglo(self) -> None:
        self.assertEqual(parse_flexible_amount("1.976,04"), 1976.04)
        self.assertEqual(parse_flexible_amount("-114,00"), -114.00)
        self.assertEqual(parse_flexible_amount("1,976.04"), 1976.04)
        self.assertEqual(parse_flexible_amount("-27.99"), -27.99)
        self.assertEqual(parse_flexible_amount("EUR-478.36"), -478.36)
        self.assertEqual(parse_flexible_amount("-0.00"), 0.0)

    def test_parse_cartabcc_estratto_conto_format(self) -> None:
        page1_text = "\n".join(
            [
                "Situazione contabile in euro",
                "DATA ACQUISTO DATA REGISTR. DESCRIZIONE DELLE OPERAZIONI IMPORTO IN EURO",
                "SALDO PRECEDENTE A VS. DEBITO 114,00",
                "25/12/2025 29/12/2025 ADDEBITO IN C/C -114,00",
                "Carta N. 5282 **** **** 7667",
                "01/01/2026 05/01/2026 PRODOTTI SERVIZI WINDT",
                "MILANO ITA 8,98",
                "08/01/2026 09/01/2026 WORLDPAY PAGOPA AMSTERDAM ITA 208,26",
                "10/01/2026 12/01/2026 PARADOX BUCHAREST 46,36 USD 39,10",
                "Commissioni, spese e piani rateali",
                "28/01/2026 28/01/2026 IMPOSTA DI BOLLO 2,00",
                "SALDO ATTUALE A VS. DEBITO 258,34",
                "RIEPILOGO OPERAZIONI Saldo iniziale: 114,00",
                "Transazioni a debito:",
                ".",
                "258,34",
                "(numero: 4).",
                "Transazioni a credito:",
                ".",
                "114,00",
                "(numero: 1).",
                "Saldo finale: 258,34",
                "Data Estratto Conto:",
                "28/01/2026",
                "Numia S.p.A.",
            ]
        )
        mock_reader = _make_mock_reader([page1_text])
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            with patch.object(statement_parser, "PdfReader", return_value=mock_reader):
                res = parse_statement_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        self.assertEqual(res.provider, "CartaBCC")
        self.assertTrue(res.balance_ok)
        self.assertEqual(res.period_start_iso, "2026-01-01")
        self.assertEqual(res.initial_balance, -114.00)
        self.assertEqual(res.final_calc_balance, -258.34)
        self.assertEqual(res.final_pdf_balance, -258.34)
        self.assertEqual(len(res.transactions), 5)
        self.assertFalse(any("SALDO" in tx.descrizione.upper() for tx in res.transactions))
        self.assertEqual(res.transactions[0].data_iso, "2025-12-25")
        self.assertEqual(res.transactions[0].importo, 114.00)
        self.assertEqual(res.transactions[0].descrizione, "ADDEBITO IN C/C")
        self.assertEqual(res.transactions[1].importo, -8.98)
        self.assertEqual(res.transactions[1].descrizione, "PRODOTTI SERVIZI WINDT MILANO ITA")
        self.assertEqual(res.transactions[3].importo, -39.10)
        self.assertEqual(res.transactions[3].descrizione, "PARADOX BUCHAREST (USD 46.36)")
        self.assertEqual(res.transactions[4].importo, -2.00)
        self.assertEqual(res.transactions[4].descrizione, "IMPOSTA DI BOLLO")

    def test_parse_cartabcc_lista_movimenti_multipage_fx_refund_bollo_and_auth_ignored(self) -> None:
        page1_text = "\n".join(
            [
                "ENRICO MARTINI",
                "528287******7667",
                "Credit MC",
                "2,000.00 EUR",
                "EUR1,964.02",
                "Servizio Clienti 24 ore su 24 - 7 giorni su 7",
                "06.80.80.800dall'Italia dall'Estero +39 06.80.80.800",
                "Lista Movimenti",
                "Descrizione operazioni",
                "28/05/2026",
                "00:00:00 0.00IMPOSTA DI BOLLO28/05/2026 EUR0.00 -2.00",
                "21/05/2026",
                "07:14:53 -72.62SELF DISTR. S.LLE BRAG LORIA ITA 22/05/2026 EUR-72.62 -0.62",
                "16/05/2026",
                "18:11:04 -88.00CHAT.VERSAILLES VERSAILLES",
                "CE FRA 17/05/2026 EUR-88.00 0.00",
                "06/05/2026",
                "10:30:15 94.30CATAWIKI AMSTERDAM NLD08/05/2026 EUR94.30 0.00",
                "Importo",
                "EURO",
                "Data",
                "registrazioneData acquisto Importo originale ValutaCommissioni",
                "Pag. 1 di 2",
            ]
        )
        page2_text = "\n".join(
            [
                "02/05/2026",
                "00:07:00 -7.99PRODOTTI SERVIZI WINDT",
                "MILANO ITA 04/05/2026 EUR-7.99 0.00",
                "01/05/2026",
                "00:21:36 -9.13CLOUDFLARE SAN FRANCISCO CA 03/05/2026 USD10.46 -0.16",
                "Totale Movimenti EUR-86.22",
                "Lista Autorizzazioni",
                "Descrizione operazioni CommissioniData registrazioneData acquisto Importo originale ValutaImporto EURO",
                "30/05/2026",
                "10:00:00 -15.00AUTORIZZAZIONE PENDENTE MILANO ITA 30/05/2026 EUR-15.00 0.00",
                "-15.00 EURTotale Autorizzazioni",
                "Pag. 2 di 2",
            ]
        )
        mock_reader = _make_mock_reader([page1_text, page2_text])
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            with patch.object(statement_parser, "PdfReader", return_value=mock_reader):
                res = parse_statement_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        self.assertEqual(res.provider, "CartaBCC")
        self.assertTrue(res.balance_ok)
        self.assertIsNone(res.initial_balance)
        self.assertEqual(res.final_calc_balance, -86.22)
        self.assertEqual(res.final_pdf_balance, -86.22)
        # 6 righe di cui 2 con commissioni => 8 transazioni; autorizzazione ignorata
        self.assertEqual(len(res.transactions), 8)
        self.assertFalse(any("AUTORIZZAZIONE PENDENTE" in tx.descrizione for tx in res.transactions))

        # Imposta di bollo: Importo EURO=0.00, Commissioni=-2.00 -> singola voce -2.00
        self.assertEqual(res.transactions[0].data_iso, "2026-05-28")
        self.assertEqual(res.transactions[0].importo, -2.00)
        self.assertEqual(res.transactions[0].descrizione, "IMPOSTA DI BOLLO")

        # Distributore con commissione separata
        self.assertEqual(res.transactions[1].importo, -72.62)
        self.assertEqual(res.transactions[1].descrizione, "SELF DISTR. S.LLE BRAG LORIA ITA")
        self.assertEqual(res.transactions[2].importo, -0.62)
        self.assertEqual(res.transactions[2].descrizione, "Commissioni SELF DISTR. S.LLE BRAG LORIA ITA")

        # Descrizione multilinea
        self.assertEqual(res.transactions[3].descrizione, "CHAT.VERSAILLES VERSAILLES CE FRA")
        self.assertEqual(res.transactions[3].importo, -88.00)

        # Rimborso positivo
        self.assertEqual(res.transactions[4].importo, 94.30)
        self.assertEqual(res.transactions[4].descrizione, "CATAWIKI AMSTERDAM NLD")

        # WINDT multilinea su pagina 2
        self.assertEqual(res.transactions[5].descrizione, "PRODOTTI SERVIZI WINDT MILANO ITA")
        self.assertEqual(res.transactions[5].importo, -7.99)

        # Operazione USD + commissione separata
        self.assertEqual(res.transactions[6].importo, -9.13)
        self.assertEqual(res.transactions[6].descrizione, "CLOUDFLARE SAN FRANCISCO CA (USD 10.46)")
        self.assertEqual(res.transactions[7].importo, -0.16)
        self.assertEqual(res.transactions[7].descrizione, "Commissioni CLOUDFLARE SAN FRANCISCO CA (USD 10.46)")

    def test_parse_cartabcc_lista_movimenti_layout_compacted_and_italian_amounts(self) -> None:
        page_text = "\n".join(
            [
                "ENRICO MARTINI",
                "528287******7667",
                "Lista Movimenti",
                "Data acquisto Data registrazione Descrizione operazioni Importo originale Importo EURO Commissioni Valuta",
                "28/04/2026 28/04/2026 IMPOSTA DI BOLLO 0,00 0,00 -2,00 EUR",
                "00:00:00",
                "16/04/2026 17/04/2026 CHAT.VERSAILLES VERSAILLES -88.00 -88.00 0.00 EUR",
                "18:11:04 CE FRA",
                "02/04/2026 04:05:00 -1.976,04ACQUISTO TEST MILANO ITA 03/04/2026 EUR-1.976,04 0,00 01/04/2026 06:33:00 -7.99PRODOTTI SERVIZI WINDT MILANO ITA 03/04/2026 EUR-7.99 0.00",
                "Totale Movimenti EUR-2,074.03",
                "Lista Autorizzazioni",
            ]
        )
        mock_reader = _make_mock_reader([page_text])
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            with patch.object(statement_parser, "PdfReader", return_value=mock_reader):
                res = parse_cartabcc_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        self.assertEqual(res.provider, "CartaBCC")
        self.assertTrue(res.balance_ok)
        self.assertEqual(len(res.transactions), 4)
        self.assertEqual(res.transactions[0].importo, -2.00)
        self.assertEqual(res.transactions[1].descrizione, "CHAT.VERSAILLES VERSAILLES CE FRA")
        self.assertEqual(res.transactions[1].importo, -88.00)
        self.assertEqual(res.transactions[2].importo, -1976.04)
        self.assertEqual(res.transactions[3].importo, -7.99)

    def test_parse_cartabcc_detects_total_mismatch_and_unparsed_line(self) -> None:
        mismatch_text = "\n".join(
            [
                "528287******7667",
                "Lista Movimenti",
                "28/04/2026",
                "00:00:00 0.00IMPOSTA DI BOLLO28/04/2026 EUR0.00 -2.00",
                "Totale Movimenti EUR-10.00",
            ]
        )
        mock_reader = _make_mock_reader([mismatch_text])
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            with patch.object(statement_parser, "PdfReader", return_value=mock_reader):
                res = parse_cartabcc_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        self.assertFalse(res.balance_ok)
        self.assertEqual(res.final_calc_balance, -2.00)
        self.assertEqual(res.final_pdf_balance, -10.00)

        unparsed_text = "\n".join(
            [
                "528287******7667",
                "Lista Movimenti",
                "28/04/2026 RIGA_MALFORMATA_SENZA_IMPORTI",
                "Totale Movimenti EUR0.00",
            ]
        )
        mock_reader_bad = _make_mock_reader([unparsed_text])
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp2:
            tmp_path2 = Path(tmp2.name)

        try:
            with patch.object(statement_parser, "PdfReader", return_value=mock_reader_bad):
                with self.assertRaises(ValueError):
                    parse_cartabcc_pdf(tmp_path2)
        finally:
            tmp_path2.unlink(missing_ok=True)

    def test_write_spicci_csv_merge_and_deduplication(self) -> None:
        bbva_res = StatementResult(
            source_file="bbva.pdf",
            provider="BBVA",
            period_start_iso="2026-11-01",
            initial_balance=100.00,
            transactions=[
                statement_parser.ParsedTransaction(
                    data_iso="2026-11-10",
                    importo=-12.50,
                    saldo_pdf=87.50,
                    descrizione="Spesa   Supermercato",
                    source_file="bbva.pdf",
                ),
                statement_parser.ParsedTransaction(
                    data_iso="2026-11-15",
                    importo=-5.00,
                    saldo_pdf=82.50,
                    descrizione="Caffe Bar",
                    source_file="bbva.pdf",
                ),
            ],
            balance_ok=True,
            final_calc_balance=82.50,
        )
        tr_res = StatementResult(
            source_file="tr.pdf",
            provider="Trade Republic",
            period_start_iso="2026-12-01",
            initial_balance=500.00,
            transactions=[
                statement_parser.ParsedTransaction(
                    data_iso="2026-12-01",
                    importo=-50.00,
                    saldo_pdf=450.00,
                    descrizione="Savings plan execution",
                    source_file="tr.pdf",
                ),
            ],
            balance_ok=True,
            final_calc_balance=450.00,
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            base_csv = Path(tmp_dir) / "base.csv"
            out_csv = Path(tmp_dir) / "merged.csv"

            # CSV esistente con formato importo diverso ("-12,50") e categoria già compilata
            with base_csv.open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=statement_parser.SPICCI_FIELDNAMES, quoting=csv.QUOTE_ALL)
                writer.writeheader()
                writer.writerow(
                    {
                        "Data": "2026-11-10",
                        "Importo": "-12,50",
                        "Descrizione": "Spesa Supermercato",
                        "Categoria": "Alimentari",
                        "Sottocategoria": "",
                        "Tag": "casa",
                        "Conto": "BBVA",
                        "Conto di arrivo": "",
                    }
                )

            written = write_spicci_csv(
                results=[bbva_res, tr_res],
                output_csv=out_csv,
                account_name=None,
                include_initial_balance=False,
                existing_csv=base_csv,
                skip_duplicates=True,
            )
            self.assertEqual(written, 3)

            raw_text = out_csv.read_text(encoding="utf-8-sig")
            self.assertTrue(raw_text.startswith('"Data","Importo","Descrizione"'))

            with out_csv.open("r", newline="", encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))

            # Ordinamento decrescente per Data
            self.assertEqual([r["Data"] for r in rows], ["2026-12-01", "2026-11-15", "2026-11-10"])
            # Provider automatico per ciascuna riga
            self.assertEqual(rows[0]["Conto"], "Trade Republic")
            self.assertEqual(rows[1]["Conto"], "BBVA")
            # Duplicato saltato mantenendo i metadati dal CSV Base
            self.assertEqual(rows[2]["Categoria"], "Alimentari")
            self.assertEqual(rows[2]["Tag"], "casa")
            self.assertEqual(rows[2]["Importo"], "-12.50")

            # Verifica skip_duplicates=False mantiene il duplicato
            out_no_dedup = Path(tmp_dir) / "no_dedup.csv"
            written_no_dedup = write_spicci_csv(
                results=[bbva_res],
                output_csv=out_no_dedup,
                account_name="Conto Unico",
                include_initial_balance=False,
                existing_csv=base_csv,
                skip_duplicates=False,
            )
            self.assertEqual(written_no_dedup, 3)

    def test_default_csv_excludes_initial_balance_while_validating_batch(self) -> None:
        bbva_pages = [
            "\n".join(
                [
                    "Estratto conto trimestrale",
                    "Periodo di riferimento 01/10/2026 - 31/12/2026",
                    "Saldo inizio trimestre: 100,00 EUR",
                    "Data contabile valuta Causale Importo (EUR) Saldo (EUR)",
                    "05/10 05/10 Stipendio +200,00 300,00",
                    "Saldo fine trimestre: 300,00 EUR",
                ]
            )
        ]
        tr_pages = [
            "\n".join(
                [
                    "TRADE REPUBLIC BANK GMBH",
                    "Conto corrente 500,00 € 0,00 € 50,00 € 450,00 €",
                    "TRANSAZIONI SUL CONTO",
                    "01 dic",
                    "2026 Commercio Savings plan execution 50,00 € 450,00 €",
                    "PANORAMICA DEL SALDO",
                ]
            )
        ]
        rev_pages = [
            "\n".join(
                [
                    "Estratto conto personalizzato",
                    " 1 dic 2026 - 6 dic 2026",
                    "Revolut Bank UAB (Italian Branch)",
                    "Saldo di apertura 118,45€",
                    "Saldo di chiusura 98,45€",
                    "Riepilogo delle transazioni",
                    "1 dic 2026 To Bitpanda Altri -20,00€ 98,45€ 0,00€ 0,00€ 0,00€",
                    "Totale -20,00€ 0,00€ 0,00€ 0,00€",
                ]
            )
        ]

        results: list[StatementResult] = []
        with tempfile.TemporaryDirectory() as tmp_dir:
            for idx, pages in enumerate((bbva_pages, tr_pages, rev_pages)):
                pdf_path = Path(tmp_dir) / f"stmt_{idx}.pdf"
                pdf_path.write_bytes(b"%PDF-1.4")
                mock_reader = _make_mock_reader(pages)
                with patch.object(statement_parser, "PdfReader", return_value=mock_reader):
                    results.append(parse_statement_pdf(pdf_path))

            # Controllo quadratura matematica attivo per tutti i PDF del batch
            self.assertEqual([r.provider for r in results], ["BBVA", "Trade Republic", "Revolut"])
            self.assertTrue(all(r.balance_ok for r in results))
            self.assertEqual([r.initial_balance for r in results], [100.00, 500.00, 118.45])
            self.assertEqual([r.final_calc_balance for r in results], [300.00, 450.00, 98.45])

            # Impostazione di default: nessuna riga "Saldo iniziale" esportata nel CSV
            out_default = Path(tmp_dir) / "default.csv"
            written_default = write_spicci_csv(results=results, output_csv=out_default)
            self.assertEqual(written_default, 3)

            with out_default.open("r", newline="", encoding="utf-8-sig") as f:
                default_rows = list(csv.DictReader(f))
            self.assertEqual(len(default_rows), 3)
            self.assertFalse(any("Saldo iniziale" in r["Descrizione"] for r in default_rows))
            self.assertFalse(any(r["Categoria"] == "Altre entrate" for r in default_rows))

            # Se abilitata manualmente, include ancora le righe di saldo iniziale
            out_with_init = Path(tmp_dir) / "with_init.csv"
            written_with_init = write_spicci_csv(
                results=results,
                output_csv=out_with_init,
                include_initial_balance=True,
            )
            self.assertEqual(written_with_init, 6)

    def test_gui_initial_balance_checkbox_disabled_by_default(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication

        from main import MainWindow

        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        window = MainWindow()
        try:
            self.assertFalse(window.chk_initial_bal.isChecked())
            self.assertIn("Spicci", window.chk_initial_bal.toolTip())
            self.assertIn("0.6.0", window.windowTitle())
            self.assertIn("CartaBCC", window.input_conto.placeholderText())
            with patch("main.QMessageBox.about") as mock_about:
                window._show_about()
                mock_about.assert_called_once()
                about_text = mock_about.call_args[0][2]
                self.assertIn("Versione: 0.6.0", about_text)
                self.assertIn("Autore: Enrico Martini", about_text)
                self.assertIn("CartaBCC", about_text)
        finally:
            window.close()

    def test_normalize_csv_amount_anglo_thousands(self) -> None:
        self.assertEqual(normalize_csv_amount("1,976.04"), "1976.04")
        self.assertEqual(normalize_csv_amount("1.976,04"), "1976.04")
        self.assertEqual(normalize_csv_amount("-1,234.56"), "-1234.56")
        self.assertEqual(normalize_csv_amount("EUR-0.00"), "0.00")

    def test_detect_provider_rejects_bbva_mention_in_unknown_pdf(self) -> None:
        with self.assertRaises(ValueError):
            detect_provider("Banca Generica S.p.A.\n10/11 Bonifico verso conto BBVA -50,00")

    def test_bbva_negative_balance_missing_init_and_desc_prefixes(self) -> None:
        page_text = "\n".join(
            [
                "Estratto conto trimestrale",
                "Periodo di riferimento 01/01/2026 - 31/03/2026",
                "Saldo inizio trimestre: -10,00 EUR",
                "Data contabile valuta Causale Importo (EUR) Saldo (EUR)",
                "05/01 05/01 Addebito",
                "Data operazione 04/01 -40,00 -50,00",
                "Saldo fine trimestre: -50,00 EUR",
            ]
        )
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            with patch.object(statement_parser, "PdfReader", return_value=_make_mock_reader([page_text])):
                res = parse_bbva_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        self.assertTrue(res.balance_ok)
        self.assertEqual(res.initial_balance, -10.00)
        self.assertEqual(res.final_calc_balance, -50.00)
        self.assertEqual(res.transactions[0].descrizione, "Addebito Data operazione 04/01")

        # Senza saldo iniziale, balance_ok deve essere False con warning
        no_init_text = page_text.replace("Saldo inizio trimestre: -10,00 EUR\n", "")
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp2:
            tmp_path2 = Path(tmp2.name)
        try:
            with patch.object(statement_parser, "PdfReader", return_value=_make_mock_reader([no_init_text])):
                res2 = parse_bbva_pdf(tmp_path2)
        finally:
            tmp_path2.unlink(missing_ok=True)

        self.assertFalse(res2.balance_ok)
        self.assertTrue(any("Saldo iniziale" in w for w in res2.warnings))

    def test_revolut_totale_in_description_and_nonzero_fee_warning(self) -> None:
        pages = [
            "\n".join(
                [
                    "Estratto conto personalizzato",
                    "1 dic 2026 - 6 dic 2026",
                    "Revolut Bank UAB",
                    "Saldo di apertura 100,00€",
                    "Saldo di chiusura 80,00€",
                    "Riepilogo delle transazioni",
                    "1 dic 2026 Pagamento",
                    "Totale energia -10,00€ 90,00€ 0,00€ 0,00€ 1,50€",
                    "2 dic 2026 Caffe -10,00€ 80,00€ 0,00€ 0,00€ 0,00€",
                    "Totale -20,00€ 0,00€ 0,00€ 1,50€",
                ]
            )
        ]
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            with patch.object(statement_parser, "PdfReader", return_value=_make_mock_reader(pages)):
                res = parse_revolut_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        self.assertTrue(res.balance_ok)
        self.assertEqual(len(res.transactions), 2)
        self.assertIn("Totale energia", res.transactions[0].descrizione)
        self.assertTrue(any("imposte/costi" in w for w in res.warnings))

    def test_dedup_preserves_legit_same_day_duplicates_and_separates_accounts(self) -> None:
        bbva_res = StatementResult(
            source_file="bbva.pdf",
            provider="BBVA",
            period_start_iso="2026-05-01",
            initial_balance=100.00,
            transactions=[
                statement_parser.ParsedTransaction("2026-05-28", -2.00, 98.00, "IMPOSTA DI BOLLO", "bbva.pdf"),
                statement_parser.ParsedTransaction("2026-05-28", -2.00, 96.00, "IMPOSTA DI BOLLO", "bbva.pdf"),
            ],
            balance_ok=True,
            final_calc_balance=96.00,
        )
        bcc_res = StatementResult(
            source_file="bcc.pdf",
            provider="CartaBCC",
            period_start_iso="2026-05-01",
            initial_balance=None,
            transactions=[
                statement_parser.ParsedTransaction("2026-05-28", -2.00, 0.0, "IMPOSTA DI BOLLO", "bcc.pdf"),
            ],
            balance_ok=True,
            final_calc_balance=-2.00,
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            csv_path = Path(tmp_dir) / "spicci.csv"
            # Prima importazione: 2 duplicati legittimi su BBVA + 1 su CartaBCC = 3 righe
            count1 = write_spicci_csv(results=[bbva_res, bcc_res], output_csv=csv_path, skip_duplicates=True)
            self.assertEqual(count1, 3)

            # Seconda importazione sovrascrivendo lo stesso file (atomic write + dedup): ancora 3 righe
            count2 = write_spicci_csv(
                results=[bbva_res, bcc_res],
                output_csv=csv_path,
                existing_csv=csv_path,
                skip_duplicates=True,
            )
            self.assertEqual(count2, 3)

    def test_empty_or_scanned_pdf_raises_clear_error(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            with patch.object(statement_parser, "PdfReader", return_value=_make_mock_reader(["   ", ""])):
                with self.assertRaisesRegex(ValueError, "scansionato"):
                    parse_statement_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_pdfs_in_folder(self) -> None:
        env_dir = os.environ.get("PDF_TEST_DIR") or os.environ.get("BBVA_PDF_DIR")
        candidates = (
            [Path(env_dir)]
            if env_dir
            else [PROJECT_ROOT, PROJECT_ROOT / "pdfs", PROJECT_ROOT / "Sonia"]
        )
        pdf_files: list[Path] = []
        for folder in candidates:
            pdf_files.extend(find_pdf_files(folder))

        if not pdf_files:
            self.skipTest("Nessun file .pdf presente nella cartella di progetto (imposta PDF_TEST_DIR per testarli).")

        for pdf_path in pdf_files:
            with self.subTest(pdf=pdf_path.name):
                res = parse_statement_pdf(pdf_path)
                print(
                    f"[{res.provider}] [{pdf_path.name}] movimenti={len(res.transactions)} | "
                    f"balance_ok={res.balance_ok}"
                )
                self.assertGreater(len(res.transactions), 0, f"Nessun movimento estratto da {pdf_path.name}")
                self.assertTrue(
                    res.balance_ok,
                    f"Discrepanza saldo in {pdf_path.name}: calc={res.final_calc_balance}",
                )


if __name__ == "__main__":
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_dir():
        raise SystemExit(verify_pdf_folder(Path(sys.argv[1])))
    unittest.main()
