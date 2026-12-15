from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Literal, Optional, Set, Tuple

from pypdf import PdfReader

VERSION_FILE = Path(__file__).resolve().parent / "version.txt"


def load_version() -> str:
    try:
        text = VERSION_FILE.read_text(encoding="utf-8").strip()
        return text or "0.6.0"
    except OSError:
        return "0.6.0"


__version__: str = load_version()

Provider = Literal["BBVA", "Trade Republic", "Revolut", "CartaBCC"]

SPICCI_FIELDNAMES: List[str] = [
    "Data",
    "Importo",
    "Descrizione",
    "Categoria",
    "Sottocategoria",
    "Tag",
    "Conto",
    "Conto di arrivo",
]

# --- BBVA regex & constants ---
DATE_LINE_RE = re.compile(r"^(\d{2}/\d{2})\s+(\d{2}/\d{2})(?:\s+(.*))?$")
AMOUNT_BALANCE_RE = re.compile(r"([+-]?\d[\d.]*,\d{2})\s+(\d[\d.]*,\d{2})\s*$")
START_BAL_RE = re.compile(r"Saldo inizio trimestre:\s*(\d[\d.]*,\d{2})\s*\(?EUR\)?", re.IGNORECASE)
END_BAL_RE = re.compile(r"Saldo fine trimestre:\s*(\d[\d.]*,\d{2})\s*\(?EUR\)?", re.IGNORECASE)
PERIOD_RE = re.compile(
    r"Periodo di riferimento\s+(\d{2}/\d{2}/\d{4})\s*(?:-|fino a)\s*(\d{2}/\d{2}/\d{4})",
    re.IGNORECASE,
)
FOOTER_CODE_RE = r"(?:\d+\s*/\s*\d*\s*)?\d*[I1l]?0161_\d+"
FOOTER_PAGE_RE = r"\d+\s*/\s*\d*"
FOOTER_TAIL_RE = re.compile(
    rf"(?:\s+|(?<=,\d{{2}}))(?:{FOOTER_CODE_RE}.*|{FOOTER_PAGE_RE}(?:\s+(?:{FOOTER_PAGE_RE}|{FOOTER_CODE_RE}.*))?)\s*$"
)
FOOTER_LINE_RE = re.compile(
    rf"^(?:{FOOTER_CODE_RE}(?:\s+{FOOTER_PAGE_RE})?|{FOOTER_PAGE_RE}(?:\s+{FOOTER_CODE_RE})?)$"
)
INLINE_FOOTER_CODE_RE = re.compile(rf"\s+{FOOTER_CODE_RE}\s*$")
PAGE_SLASH_END_RE = re.compile(r"/\s*$")
PAGE_TOTAL_ONLY_RE = re.compile(r"\d+(?:\s*[I1l]?0161_\d+)?")

NOISE_PREFIXES = (
    "Data",
    "contabile",
    "valuta",
    "Causale Importo (EUR) Saldo (EUR)",
    "Causale Importo Saldo",
    "BANCO BILBAO VIZCAYA ARGENTARIA",
    "delle Imprese di Milano",
    "Brianza e Lodi al n.",
    "d'Italia al n.",
    "IBAN:",
    "BIC:",
    "Titolare/i:",
    "Periodo di riferimento",
    "Saldo inizio trimestre:",
    "Saldo fine trimestre:",
    "Estratto conto trimestrale",
    "Ti ringraziamo per la collaborazione",
    "verde: 800",
)

# --- Trade Republic regex & constants ---
ITALIAN_MONTHS: Dict[str, int] = {
    "gen": 1,
    "gennaio": 1,
    "feb": 2,
    "febbraio": 2,
    "mar": 3,
    "marzo": 3,
    "apr": 4,
    "aprile": 4,
    "mag": 5,
    "maggio": 5,
    "giu": 6,
    "giugno": 6,
    "lug": 7,
    "luglio": 7,
    "ago": 8,
    "agosto": 8,
    "set": 9,
    "settembre": 9,
    "ott": 10,
    "ottobre": 10,
    "nov": 11,
    "novembre": 11,
    "dic": 12,
    "dicembre": 12,
}

TR_SPLIT_DATE_HEAD_RE = re.compile(r"^(\d{1,2})\s+([A-Za-zÀ-ÿ]{3,9})\.?$")
TR_SPLIT_YEAR_LINE_RE = re.compile(r"^(\d{4})(?:\s+(.*))?$")
TR_DATE_LINE_RE = re.compile(r"^(\d{1,2})\s+([A-Za-zÀ-ÿ]{3,9})\.?\s+(\d{4})(?:\s+(.*))?$")
TR_EURO_AMOUNT_RE = re.compile(r"(?:€\s*)?([+-]?\d[\d.]*,\d{2})(?:\s*(?:€|EUR))?")
TR_AMOUNT_BALANCE_RE = re.compile(
    r"(?:€\s*)?([+-]?\d[\d.]*,\d{2})(?:\s*(?:€|EUR))?\s+(?:€\s*)?([+-]?\d[\d.]*,\d{2})(?:\s*(?:€|EUR))?\s*$"
)
TR_PERIOD_IT_RE = re.compile(
    r"(\d{1,2})\s+([A-Za-zÀ-ÿ]{3,9})\.?\s+(\d{4})\s*(?:-|–|fino a|al)\s*(\d{1,2})\s+([A-Za-zÀ-ÿ]{3,9})\.?\s+(\d{4})",
    re.IGNORECASE,
)
TR_NOISE_EXACT = {
    "DATA",
    "TIPO",
    "DESCRIZIONE",
    "IN ENTRATA",
    "IN USCITA",
    "SALDO",
    "DATA TIPO DESCRIZIONE IN ENTRATA IN USCITA SALDO",
    "DATA TIPO DESCRIZIONE ENTRATE USCITE SALDO",
    "TRANSAZIONI SUL CONTO",
}
TR_NOISE_PREFIXES = (
    "TRADE REPUBLIC",
    "Trade Republic",
    "Sede legale",
    "Brunnenstraße",
    "Brunnenstrasse",
    "Generato il",
    "DATA TIPO DESCRIZIONE",
    "Pagina ",
    "ESTRATTO CONTO",
    "IBAN",
    "BIC",
)
TR_PAGE_RE = re.compile(r"^(?:Pagina\s+)?\d+\s*(?:/|di)\s*\d+$", re.IGNORECASE)

# --- Revolut regex & constants ---
REVOLUT_START_BAL_RE = re.compile(
    r"Saldo di apertura\s+(?:€\s*)?([+-]?\d[\d.]*,\d{2})(?:\s*(?:€|EUR))?",
    re.IGNORECASE,
)
REVOLUT_END_BAL_RE = re.compile(
    r"Saldo di chiusura\s+(?:€\s*)?([+-]?\d[\d.]*,\d{2})(?:\s*(?:€|EUR))?",
    re.IGNORECASE,
)
REVOLUT_ROW_5_AMOUNTS_RE = re.compile(
    r"(?:€\s*)?([+-]?\d[\d.]*,\d{2})(?:\s*(?:€|EUR))?\s+"
    r"(?:€\s*)?([+-]?\d[\d.]*,\d{2})(?:\s*(?:€|EUR))?"
    r"(?:\s+(?:€\s*)?[+-]?\d[\d.]*,\d{2}(?:\s*(?:€|EUR))?){3}\s*$"
)
REVOLUT_NOISE_EXACT = {
    "ESTRATTO CONTO PERSONALIZZATO",
    "CONTI CORRENTI ESTRATTI CONTO DELLE OPERAZIONI",
    "RIEPILOGO DELLE TRANSAZIONI",
    "DATA DESCRIZIONE CATEGORIA",
    "DENARO IN",
    "ENTRATA",
    "/USCITA",
    "SALDO IMPOSTE RITENUTE ALTRE IMPOSTE COSTI",
}
REVOLUT_NOISE_PREFIXES = (
    "Estratto conto personalizzato",
    "Generato il ",
    "Conti correnti ",
    "Conto personale",
    "Riepilogo delle transazioni",
    "Data Descrizione Categoria",
    "Denaro in",
    "Saldo Imposte ritenute",
)

# --- CartaBCC (Numia / Banca delle Terre Venete) regex & constants ---
FLEX_AMOUNT_PATTERN = r"[+-]?(?:\d{1,3}(?:[.,]\d{3})+|\d+)[.,]\d{2}"
FLEX_AMOUNT_RE = re.compile(FLEX_AMOUNT_PATTERN)

CB_EC_DATE_LINE_RE = re.compile(r"^(\d{2}/\d{2}/\d{4})\s+(\d{2}/\d{2}/\d{4})(?:\s+(.*))?$")
CB_EC_ONLY_DATE_RE = re.compile(r"^(\d{2}/\d{2}/\d{4})$")
CB_EC_PREV_BAL_RE = re.compile(
    rf"SALDO PRECEDENTE A VS\.\s*(DEBITO|CREDITO)\s+({FLEX_AMOUNT_PATTERN})",
    re.IGNORECASE,
)
CB_EC_CURR_BAL_RE = re.compile(
    rf"SALDO ATTUALE A VS\.\s*(DEBITO|CREDITO)\s+({FLEX_AMOUNT_PATTERN})",
    re.IGNORECASE,
)
CB_EC_RIEPILOGO_INIT_RE = re.compile(
    rf"Saldo iniziale:\s*({FLEX_AMOUNT_PATTERN})",
    re.IGNORECASE,
)
CB_EC_RIEPILOGO_END_RE = re.compile(
    rf"Saldo finale:\s*({FLEX_AMOUNT_PATTERN})",
    re.IGNORECASE,
)
CB_EC_DEBIT_SUM_RE = re.compile(
    rf"Transazioni a debito[:\s.]*({FLEX_AMOUNT_PATTERN})(?:\s*\(numero:\s*(\d+)\))?",
    re.IGNORECASE,
)
CB_EC_CREDIT_SUM_RE = re.compile(
    rf"Transazioni a credito[:\s.]*({FLEX_AMOUNT_PATTERN})(?:\s*\(numero:\s*(\d+)\))?",
    re.IGNORECASE,
)
CB_EC_STMT_DATE_RE = re.compile(
    r"Data Estratto Conto:\s*(\d{2}/\d{2}/\d{4})",
    re.IGNORECASE,
)
CB_EC_FX_TAIL_RE = re.compile(
    rf"^(.*?)\s+({FLEX_AMOUNT_PATTERN})\s+([A-Z]{{3}})\s+({FLEX_AMOUNT_PATTERN})\s*$"
)
CB_EC_EUR_TAIL_RE = re.compile(rf"^(.*?)\s+({FLEX_AMOUNT_PATTERN})\s*$")
CB_EC_NOISE_PREFIXES = (
    "Estratto conto mensile in euro",
    "Situazione contabile in euro",
    "DATA ACQUISTO",
    "Carta N.",
    "Commissioni e spese",
    "Commissioni, spese",
    "SALDO PRECEDENTE",
    "SALDO ATTUALE",
    "Numia S.p.A.",
    "Iccrea Banca",
    "BCC Pay",
    "Società con socio unico",
    "Codice Fiscale, Partita IVA",
    "Imposta di bollo assolta",
    "Servizio Clienti",
    "Numeri utili",
    "Data Estratto Conto",
)

CB_LISTA_DATE_START_RE = re.compile(r"^(\d{2}/\d{2}/\d{4})(?:\b|(?=\D))(.*)$")
CB_LISTA_TIME_PREFIX_RE = re.compile(r"^\d{2}:\d{2}:\d{2}(?:\s+(.*))?$")
CB_LISTA_REG_TAIL_RE = re.compile(
    rf"^\d{{2}}/\d{{2}}/\d{{4}}\s*[A-Z]{{3}}\s*{FLEX_AMOUNT_PATTERN}\s+{FLEX_AMOUNT_PATTERN}\s*$"
)
CB_LISTA_COMPACT_SPLIT_RE = re.compile(
    rf"(?:(?<=\d)|(?<=[A-Z]{{3}}))\s+(?=\d{{2}}/\d{{2}}/\d{{4}}\s+(?:\d{{2}}:\d{{2}}:\d{{2}}|\d{{2}}/\d{{2}}/\d{{4}}))"
)
CB_LISTA_STREAM_ROW_RE = re.compile(
    rf"^(\d{{2}}/\d{{2}}/\d{{4}})\s+(?:(\d{{2}}:\d{{2}}:\d{{2}})\s+)?({FLEX_AMOUNT_PATTERN})(.*)\s*(\d{{2}}/\d{{2}}/\d{{4}})\s*([A-Z]{{3}})\s*({FLEX_AMOUNT_PATTERN})\s+({FLEX_AMOUNT_PATTERN})\s*$"
)
CB_LISTA_LAYOUT_HEAD_RE = re.compile(
    r"^(\d{2}/\d{2}/\d{4})(?:\s+(\d{2}:\d{2}:\d{2}))?\s+(\d{2}/\d{2}/\d{4})(?:\s+(.*))?$"
)
CB_LISTA_LAYOUT_TAIL_RE = re.compile(
    rf"^(.*?)\s+({FLEX_AMOUNT_PATTERN})\s+({FLEX_AMOUNT_PATTERN})\s+({FLEX_AMOUNT_PATTERN})\s+([A-Z]{{3}})\s*$"
)
CB_LISTA_PAGE_RE = re.compile(r"^Pag\.\s*\d+\s*(?:di|/)\s*\d+$", re.IGNORECASE)
CB_LISTA_CARD_MASK_RE = re.compile(r"^\d{6}\*+\d{4}$")
CB_LISTA_HEADER_TOKENS = (
    "descrizione delle operazioni",
    "descrizione operazioni",
    "data registrazione",
    "data acquisto",
    "importo originale",
    "importo euro",
    "lista movimenti",
    "commissioni",
    "registrazione",
    "importo",
    "valuta",
    "euro",
    "data",
)
CB_LISTA_NOISE_PREFIXES = (
    "Servizio Clienti",
    "06.80.80.800",
    "Intestatario",
    "Numero Carta",
    "Tipo Carta",
    "Plafond",
    "Disponibilità",
    "Per le eventuali operazioni",
    "e' precisata nel contratto",
    "Ove l'informazione",
    "NOTA: e' possibile",
)


@dataclass(frozen=True)
class ParsedTransaction:
    data_iso: str
    importo: float
    saldo_pdf: float
    descrizione: str
    source_file: str


@dataclass(frozen=True)
class StatementResult:
    source_file: str
    provider: Provider
    period_start_iso: Optional[str]
    initial_balance: Optional[float]
    transactions: List[ParsedTransaction]
    balance_ok: bool
    final_calc_balance: Optional[float]
    final_pdf_balance: Optional[float] = None


def parse_euro_amount(raw: str) -> float:
    cleaned = raw.strip().replace("€", "").replace("EUR", "").strip()
    cleaned = cleaned.replace(".", "").replace(",", ".")
    value = round(float(cleaned), 2)
    return 0.0 if value == 0.0 else value


def parse_flexible_amount(raw: str) -> float:
    """Parse monetary amounts in Italian (1.976,04 / -114,00) or Anglo-Saxon (1,976.04 / -27.99) format."""
    cleaned = raw.strip().replace("€", "").replace("EUR", "").strip()
    if not cleaned:
        raise ValueError("Importo vuoto.")
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        if re.search(r",\d{1,2}$", cleaned):
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "." in cleaned:
        if not re.search(r"\.\d{1,2}$", cleaned):
            cleaned = cleaned.replace(".", "")
    value = round(float(cleaned), 2)
    return 0.0 if value == 0.0 else value


def normalize_csv_amount(raw: str) -> str:
    s = raw.strip().replace("€", "").replace("EUR", "").strip()
    if not s:
        raise ValueError("Importo vuoto nel CSV.")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    value = round(float(s), 2)
    if value == 0.0:
        value = 0.0
    return f"{value:.2f}"


def clean_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def detect_provider(full_text: str) -> Provider:
    upper = full_text.upper()
    if "TRADE REPUBLIC" in upper and "TRANSAZIONI SUL CONTO" in upper:
        return "Trade Republic"
    if "REVOLUT" in upper and (
        "REVOLUT BANK" in upper
        or "ESTRATTO CONTO PERSONALIZZATO" in upper
        or "RIEPILOGO DELLE TRANSAZIONI" in upper
    ):
        return "Revolut"
    if (
        "CARTABCC" in upper
        or "NUMIA S.P.A." in upper
        or "BCC PAY" in upper
        or "SALDO PRECEDENTE A VS. DEBITO" in upper
        or "SALDO PRECEDENTE A VS. CREDITO" in upper
        or (
            "LISTA MOVIMENTI" in upper
            and (
                "TOTALE MOVIMENTI" in upper
                or "LISTA AUTORIZZAZIONI" in upper
                or "IMPORTO EURO" in upper
                or "06.80.80.800" in upper
            )
        )
        or (
            ("SITUAZIONE CONTABILE IN EURO" in upper or "ESTRATTO CONTO MENSILE IN EURO" in upper)
            and "DATA ACQUISTO" in upper
        )
    ):
        return "CartaBCC"
    if (
        "BANCO BILBAO VIZCAYA ARGENTARIA" in upper
        or "BBVA" in upper
        or "ESTRATTO CONTO TRIMESTRALE" in upper
        or "SALDO INIZIO TRIMESTRE" in upper
    ):
        return "BBVA"
    raise ValueError("Provider non riconosciuto nel PDF (atteso BBVA, Trade Republic, Revolut o CartaBCC).")


def _read_pdf_pages(pdf_path: Path) -> List[str]:
    if not pdf_path.exists():
        raise FileNotFoundError(f"File non trovato: {pdf_path}")

    try:
        reader = PdfReader(str(pdf_path))
    except Exception as exc:
        raise RuntimeError(f"Errore apertura PDF '{pdf_path.name}': {exc}") from exc

    return [(page.extract_text() or "") for page in reader.pages]


# --- BBVA parsing ---

def is_noise_line(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    if DATE_LINE_RE.match(s):
        return False
    if s.startswith(NOISE_PREFIXES):
        return True
    if FOOTER_LINE_RE.fullmatch(s):
        return True
    return False


def resolve_tx_year(dd_mm: str, stmt_end_year: int, period_start_month: int) -> int:
    month = int(dd_mm.split("/")[1])
    if period_start_month >= 10 and month >= period_start_month:
        return stmt_end_year - 1
    return stmt_end_year


def _parse_bbva_pages(pages_text: List[str], source_name: str) -> StatementResult:
    full_text = "\n".join(pages_text)

    init_match = START_BAL_RE.search(full_text)
    initial_balance = parse_euro_amount(init_match.group(1)) if init_match else None

    end_match = END_BAL_RE.search(full_text)
    final_pdf_balance = parse_euro_amount(end_match.group(1)) if end_match else None

    period_match = PERIOD_RE.search(full_text)
    if period_match:
        start_dt = datetime.strptime(period_match.group(1), "%d/%m/%Y")
        end_dt = datetime.strptime(period_match.group(2), "%d/%m/%Y")
        period_start_iso: Optional[str] = start_dt.strftime("%Y-%m-%d")
        start_month = start_dt.month
        end_year = end_dt.year
    else:
        period_start_iso = None
        start_month = 1
        end_year = datetime.now().year

    filtered_lines: List[str] = []
    for text in pages_text:
        expect_page_total = False
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if expect_page_total and PAGE_TOTAL_ONLY_RE.fullmatch(stripped):
                expect_page_total = False
                continue
            expect_page_total = False
            if is_noise_line(stripped):
                if FOOTER_LINE_RE.fullmatch(stripped) and PAGE_SLASH_END_RE.search(stripped):
                    expect_page_total = True
                continue
            cleaned_line = INLINE_FOOTER_CODE_RE.sub("", stripped).strip()
            if cleaned_line and not is_noise_line(cleaned_line):
                filtered_lines.append(cleaned_line)

    blocks: List[List[str]] = []
    current_block: Optional[List[str]] = None
    for line in filtered_lines:
        if DATE_LINE_RE.match(line):
            if current_block is not None:
                blocks.append(current_block)
            current_block = [line]
        elif current_block is not None:
            current_block.append(line)
    if current_block is not None:
        blocks.append(current_block)

    transactions: List[ParsedTransaction] = []
    for block in blocks:
        first_match = DATE_LINE_RE.match(block[0])
        if not first_match:
            continue

        dd_mm_cont = first_match.group(1)
        first_tail = (first_match.group(3) or "").strip()
        parts = ([first_tail] if first_tail else []) + block[1:]
        combined = " ".join(parts)
        combined_clean = FOOTER_TAIL_RE.sub("", combined).strip()

        amt_match = AMOUNT_BALANCE_RE.search(combined_clean)
        if not amt_match:
            raise ValueError(
                f"Impossibile estrarre importo/saldo in '{source_name}': {combined_clean!r}"
            )

        importo = parse_euro_amount(amt_match.group(1))
        saldo_pdf = parse_euro_amount(amt_match.group(2))
        descrizione = clean_whitespace(combined_clean[: amt_match.start()])

        day, month = map(int, dd_mm_cont.split("/"))
        year = resolve_tx_year(dd_mm_cont, end_year, start_month)
        data_iso = f"{year:04d}-{month:02d}-{day:02d}"

        transactions.append(
            ParsedTransaction(
                data_iso=data_iso,
                importo=importo,
                saldo_pdf=saldo_pdf,
                descrizione=descrizione,
                source_file=source_name,
            )
        )

    balance_ok = True
    running = initial_balance
    if running is not None:
        for tx in transactions:
            running = round(running + tx.importo, 2)
            if running != tx.saldo_pdf:
                balance_ok = False
        if final_pdf_balance is not None and running != final_pdf_balance:
            balance_ok = False

    return StatementResult(
        source_file=source_name,
        provider="BBVA",
        period_start_iso=period_start_iso,
        initial_balance=initial_balance,
        transactions=transactions,
        balance_ok=balance_ok,
        final_calc_balance=running,
        final_pdf_balance=final_pdf_balance,
    )


def parse_bbva_pdf(pdf_path: Path) -> StatementResult:
    pages_text = _read_pdf_pages(pdf_path)
    return _parse_bbva_pages(pages_text, pdf_path.name)


# --- Trade Republic parsing ---

def _parse_tr_date_parts(day_str: str, month_str: str, year_str: str) -> str:
    month_num = ITALIAN_MONTHS.get(month_str.strip(".").lower())
    if month_num is None:
        raise ValueError(f"Mese italiano non riconosciuto: {month_str!r}")
    day = int(day_str)
    year = int(year_str)
    datetime(year, month_num, day)  # valida la data
    return f"{year:04d}-{month_num:02d}-{day:02d}"


def _is_tr_date_line(line: str) -> bool:
    match = TR_DATE_LINE_RE.match(line.strip())
    if not match:
        return False
    return match.group(2).lower() in ITALIAN_MONTHS


def _is_tr_noise_line(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    if _is_tr_date_line(s):
        return False
    if s.upper() in TR_NOISE_EXACT:
        return True
    if s.startswith(TR_NOISE_PREFIXES):
        return True
    if TR_PAGE_RE.fullmatch(s):
        return True
    return False


def _extract_tr_summary_balances(lines: List[str]) -> Tuple[Optional[float], Optional[float]]:
    for idx, line in enumerate(lines):
        if "CONTO CORRENTE" in line.upper():
            collected_amounts: List[float] = []
            for probe in lines[idx : idx + 6]:
                upper_probe = probe.upper()
                if probe is not line and (
                    "TRANSAZIONI SUL CONTO" in upper_probe
                    or "PANORAMICA" in upper_probe
                    or "CONTO TITOLI" in upper_probe
                    or "TOTALE" in upper_probe
                ):
                    break
                for match in TR_EURO_AMOUNT_RE.finditer(probe):
                    collected_amounts.append(parse_euro_amount(match.group(1)))
                if len(collected_amounts) >= 4:
                    break
            if len(collected_amounts) >= 2:
                return collected_amounts[0], collected_amounts[-1]

    full_text = "\n".join(lines)
    init_match = re.search(
        r"Saldo iniziale[:\s]+(?:€\s*)?([+-]?\d[\d.]*,\d{2})(?:\s*(?:€|EUR))?",
        full_text,
        re.IGNORECASE,
    )
    end_match = re.search(
        r"Saldo finale[:\s]+(?:€\s*)?([+-]?\d[\d.]*,\d{2})(?:\s*(?:€|EUR))?",
        full_text,
        re.IGNORECASE,
    )
    init_bal = parse_euro_amount(init_match.group(1)) if init_match else None
    end_bal = parse_euro_amount(end_match.group(1)) if end_match else None
    return init_bal, end_bal


def _extract_tr_period_start(lines: List[str]) -> Optional[str]:
    header_text = "\n".join(lines)
    period_match = TR_PERIOD_IT_RE.search(header_text)
    if period_match:
        day, month_str, year = period_match.group(1), period_match.group(2), period_match.group(3)
        if month_str.lower() in ITALIAN_MONTHS:
            return _parse_tr_date_parts(day, month_str, year)

    numeric_match = re.search(r"(\d{2}/\d{2}/\d{4})\s*(?:-|–|fino a|al)\s*(\d{2}/\d{2}/\d{4})", header_text)
    if numeric_match:
        return datetime.strptime(numeric_match.group(1), "%d/%m/%Y").strftime("%Y-%m-%d")

    return None


def _parse_tr_pages(pages_text: List[str], source_name: str) -> StatementResult:
    all_lines: List[str] = []
    for text in pages_text:
        for line in text.splitlines():
            stripped = line.strip()
            if stripped:
                all_lines.append(stripped)

    summary_lines: List[str] = []
    tx_raw_lines: List[str] = []
    in_transactions = False

    for line in all_lines:
        upper = line.upper()
        if not in_transactions:
            if "TRANSAZIONI SUL CONTO" in upper:
                in_transactions = True
                continue
            summary_lines.append(line)
        else:
            if "PANORAMICA DEL SALDO" in upper:
                break
            tx_raw_lines.append(line)

    if not in_transactions:
        raise ValueError(f"Sezione 'TRANSAZIONI SUL CONTO' non trovata in '{source_name}'.")

    initial_balance, final_pdf_balance = _extract_tr_summary_balances(summary_lines or all_lines)
    period_start_iso = _extract_tr_period_start(summary_lines or all_lines)

    filtered_tx_lines = [line for line in tx_raw_lines if not _is_tr_noise_line(line)]

    # Ricompatta date italiane spezzate su due righe (es. "01 dic" + "2026 ...")
    compacted_lines: List[str] = []
    i = 0
    while i < len(filtered_tx_lines):
        cur = filtered_tx_lines[i]
        head_match = TR_SPLIT_DATE_HEAD_RE.match(cur)
        if head_match and head_match.group(2).lower() in ITALIAN_MONTHS and i + 1 < len(filtered_tx_lines):
            nxt = filtered_tx_lines[i + 1]
            if TR_SPLIT_YEAR_LINE_RE.match(nxt):
                compacted_lines.append(f"{cur} {nxt}")
                i += 2
                continue
        compacted_lines.append(cur)
        i += 1

    blocks: List[List[str]] = []
    current_block: Optional[List[str]] = None
    for line in compacted_lines:
        if _is_tr_date_line(line):
            if current_block is not None:
                blocks.append(current_block)
            current_block = [line]
        elif current_block is not None:
            current_block.append(line)
    if current_block is not None:
        blocks.append(current_block)

    transactions: List[ParsedTransaction] = []
    running: Optional[float] = initial_balance
    balance_ok = initial_balance is not None

    for block in blocks:
        first_match = TR_DATE_LINE_RE.match(block[0])
        if not first_match:
            continue

        data_iso = _parse_tr_date_parts(
            first_match.group(1),
            first_match.group(2),
            first_match.group(3),
        )
        first_tail = (first_match.group(4) or "").strip()
        parts = ([first_tail] if first_tail else []) + block[1:]
        combined = clean_whitespace(" ".join(parts))

        amt_match = TR_AMOUNT_BALANCE_RE.search(combined)
        if not amt_match:
            raise ValueError(
                f"Impossibile estrarre importo/saldo Trade Republic in '{source_name}': {combined!r}"
            )

        raw_amt = amt_match.group(1)
        abs_amt = abs(parse_euro_amount(raw_amt))
        saldo_pdf = parse_euro_amount(amt_match.group(2))
        descrizione = clean_whitespace(combined[: amt_match.start()])

        if running is not None:
            if round(running + abs_amt, 2) == saldo_pdf:
                importo = abs_amt
            elif round(running - abs_amt, 2) == saldo_pdf:
                importo = -abs_amt
            else:
                if raw_amt.lstrip().startswith("-"):
                    importo = -abs_amt
                elif raw_amt.lstrip().startswith("+"):
                    importo = abs_amt
                else:
                    importo = abs_amt if saldo_pdf >= running else -abs_amt
                balance_ok = False
            running = round(running + importo, 2)
            if running != saldo_pdf:
                balance_ok = False
        else:
            if raw_amt.lstrip().startswith("-"):
                importo = -abs_amt
            else:
                importo = abs_amt

        transactions.append(
            ParsedTransaction(
                data_iso=data_iso,
                importo=importo,
                saldo_pdf=saldo_pdf,
                descrizione=descrizione,
                source_file=source_name,
            )
        )

    if final_pdf_balance is not None:
        if running is None or running != final_pdf_balance:
            balance_ok = False

    if period_start_iso is None and transactions:
        period_start_iso = f"{transactions[0].data_iso[:7]}-01"

    return StatementResult(
        source_file=source_name,
        provider="Trade Republic",
        period_start_iso=period_start_iso,
        initial_balance=initial_balance,
        transactions=transactions,
        balance_ok=balance_ok,
        final_calc_balance=running,
        final_pdf_balance=final_pdf_balance,
    )


def parse_tr_pdf(pdf_path: Path) -> StatementResult:
    pages_text = _read_pdf_pages(pdf_path)
    return _parse_tr_pages(pages_text, pdf_path.name)


# --- Revolut parsing ---

def _is_revolut_noise_line(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    if TR_PERIOD_IT_RE.fullmatch(s):
        return True
    if _is_tr_date_line(s):
        return False
    if s.upper() in REVOLUT_NOISE_EXACT:
        return True
    if s.startswith(REVOLUT_NOISE_PREFIXES):
        return True
    if TR_PAGE_RE.fullmatch(s):
        return True
    return False


def _parse_revolut_pages(pages_text: List[str], source_name: str) -> StatementResult:
    all_lines: List[str] = []
    for text in pages_text:
        for line in text.splitlines():
            stripped = line.strip()
            if stripped:
                all_lines.append(stripped)

    full_text = "\n".join(all_lines)
    init_match = REVOLUT_START_BAL_RE.search(full_text)
    initial_balance = parse_euro_amount(init_match.group(1)) if init_match else None

    end_match = REVOLUT_END_BAL_RE.search(full_text)
    final_pdf_balance = parse_euro_amount(end_match.group(1)) if end_match else None

    summary_lines: List[str] = []
    tx_raw_lines: List[str] = []
    in_transactions = False

    for line in all_lines:
        upper = line.upper()
        if not in_transactions:
            if "RIEPILOGO DELLE TRANSAZIONI" in upper:
                in_transactions = True
                continue
            summary_lines.append(line)
        else:
            if upper.startswith("TOTALE ") or upper == "TOTALE" or "INFORMAZIONI SULL'ESTRATTO CONTO" in upper:
                break
            tx_raw_lines.append(line)

    if not in_transactions:
        raise ValueError(f"Sezione 'Riepilogo delle transazioni' non trovata in '{source_name}'.")

    period_start_iso = _extract_tr_period_start(summary_lines or all_lines)
    filtered_tx_lines = [line for line in tx_raw_lines if not _is_revolut_noise_line(line)]

    compacted_lines: List[str] = []
    i = 0
    while i < len(filtered_tx_lines):
        cur = filtered_tx_lines[i]
        head_match = TR_SPLIT_DATE_HEAD_RE.match(cur)
        if head_match and head_match.group(2).lower() in ITALIAN_MONTHS and i + 1 < len(filtered_tx_lines):
            nxt = filtered_tx_lines[i + 1]
            if TR_SPLIT_YEAR_LINE_RE.match(nxt):
                compacted_lines.append(f"{cur} {nxt}")
                i += 2
                continue
        compacted_lines.append(cur)
        i += 1

    blocks: List[List[str]] = []
    current_block: Optional[List[str]] = None
    for line in compacted_lines:
        if _is_tr_date_line(line):
            if current_block is not None:
                blocks.append(current_block)
            current_block = [line]
        elif current_block is not None:
            current_block.append(line)
    if current_block is not None:
        blocks.append(current_block)

    transactions: List[ParsedTransaction] = []
    running: Optional[float] = initial_balance
    balance_ok = initial_balance is not None

    for block in blocks:
        first_match = TR_DATE_LINE_RE.match(block[0])
        if not first_match:
            continue

        data_iso = _parse_tr_date_parts(
            first_match.group(1),
            first_match.group(2),
            first_match.group(3),
        )
        first_tail = (first_match.group(4) or "").strip()
        parts = ([first_tail] if first_tail else []) + block[1:]
        combined = clean_whitespace(" ".join(parts))

        amt_match = REVOLUT_ROW_5_AMOUNTS_RE.search(combined) or TR_AMOUNT_BALANCE_RE.search(combined)
        if not amt_match:
            raise ValueError(
                f"Impossibile estrarre importo/saldo Revolut in '{source_name}': {combined!r}"
            )

        importo = parse_euro_amount(amt_match.group(1))
        saldo_pdf = parse_euro_amount(amt_match.group(2))
        descrizione = clean_whitespace(combined[: amt_match.start()])

        if running is not None:
            running = round(running + importo, 2)
            if running != saldo_pdf:
                balance_ok = False

        transactions.append(
            ParsedTransaction(
                data_iso=data_iso,
                importo=importo,
                saldo_pdf=saldo_pdf,
                descrizione=descrizione,
                source_file=source_name,
            )
        )

    if final_pdf_balance is not None:
        if running is None or running != final_pdf_balance:
            balance_ok = False

    if period_start_iso is None and transactions:
        period_start_iso = f"{transactions[0].data_iso[:7]}-01"

    return StatementResult(
        source_file=source_name,
        provider="Revolut",
        period_start_iso=period_start_iso,
        initial_balance=initial_balance,
        transactions=transactions,
        balance_ok=balance_ok,
        final_calc_balance=running,
        final_pdf_balance=final_pdf_balance,
    )


def parse_revolut_pdf(pdf_path: Path) -> StatementResult:
    pages_text = _read_pdf_pages(pdf_path)
    return _parse_revolut_pages(pages_text, pdf_path.name)


# --- CartaBCC parsing ---

def _parse_it_date_ddmmyyyy(raw: str) -> str:
    dt = datetime.strptime(raw.strip(), "%d/%m/%Y")
    return dt.strftime("%Y-%m-%d")


def _is_cartabcc_ec_noise(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    if CB_EC_DATE_LINE_RE.match(s) or CB_EC_ONLY_DATE_RE.match(s):
        return False
    if s.startswith(CB_EC_NOISE_PREFIXES):
        return True
    if CB_LISTA_PAGE_RE.fullmatch(s):
        return True
    return False


def _is_cartabcc_lista_noise(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    if CB_LISTA_PAGE_RE.fullmatch(s) or CB_LISTA_CARD_MASK_RE.fullmatch(s):
        return True
    if s.startswith(CB_LISTA_NOISE_PREFIXES):
        return True
    low = s.lower()
    for token in CB_LISTA_HEADER_TOKENS:
        low = low.replace(token, " ")
    return re.sub(r"[\s.,:/-]+", "", low) == ""


def _parse_cartabcc_estratto_conto(pages_text: List[str], source_name: str) -> StatementResult:
    """Parse CartaBCC 'Estratto Conto' / 'Situazione contabile in euro' format.

    In the PDF, debits/expenses are positive and credits (e.g. ADDEBITO IN C/C,
    refunds) are negative. They are negated here to match Spicci convention
    (expenses negative, credits/repayments positive).
    """
    all_lines: List[str] = []
    for text in pages_text:
        for line in text.splitlines():
            stripped = line.strip()
            if stripped:
                all_lines.append(stripped)

    full_text = "\n".join(all_lines)

    prev_match = CB_EC_PREV_BAL_RE.search(full_text)
    if prev_match:
        prev_val = parse_flexible_amount(prev_match.group(2))
        initial_balance: Optional[float] = (
            -prev_val if prev_match.group(1).upper() == "DEBITO" else prev_val
        )
    else:
        riep_init = CB_EC_RIEPILOGO_INIT_RE.search(full_text)
        initial_balance = -parse_flexible_amount(riep_init.group(1)) if riep_init else None

    curr_match = CB_EC_CURR_BAL_RE.search(full_text)
    if curr_match:
        curr_val = parse_flexible_amount(curr_match.group(2))
        final_pdf_balance: Optional[float] = (
            -curr_val if curr_match.group(1).upper() == "DEBITO" else curr_val
        )
    else:
        riep_end = CB_EC_RIEPILOGO_END_RE.search(full_text)
        final_pdf_balance = -parse_flexible_amount(riep_end.group(1)) if riep_end else None

    stmt_date_match = CB_EC_STMT_DATE_RE.search(full_text)
    period_start_iso: Optional[str] = (
        f"{_parse_it_date_ddmmyyyy(stmt_date_match.group(1))[:7]}-01"
        if stmt_date_match
        else None
    )

    tx_raw_lines: List[str] = []
    in_section = False
    for line in all_lines:
        upper = line.upper()
        if not in_section:
            if "SALDO PRECEDENTE A VS." in upper or "DATA ACQUISTO" in upper:
                in_section = True
                if not upper.startswith(("SALDO PRECEDENTE", "DATA ACQUISTO")):
                    tx_raw_lines.append(line)
            continue
        if (
            "SALDO ATTUALE A VS." in upper
            or "RIEPILOGO OPERAZIONI" in upper
            or upper.startswith("COME DA VOSTRE ISTRUZIONI")
        ):
            break
        tx_raw_lines.append(line)

    if not in_section:
        raise ValueError(f"Sezione movimenti Estratto Conto CartaBCC non trovata in '{source_name}'.")

    filtered_lines = [line for line in tx_raw_lines if not _is_cartabcc_ec_noise(line)]

    # Ricompatta date spezzate su due righe (es. "01/01/2026\n05/01/2026 ...")
    compacted_lines: List[str] = []
    i = 0
    while i < len(filtered_lines):
        cur = filtered_lines[i]
        if CB_EC_ONLY_DATE_RE.match(cur) and i + 1 < len(filtered_lines) and CB_EC_ONLY_DATE_RE.match(filtered_lines[i + 1].split()[0]):
            compacted_lines.append(f"{cur} {filtered_lines[i + 1]}")
            i += 2
            continue
        compacted_lines.append(cur)
        i += 1

    blocks: List[List[str]] = []
    current_block: Optional[List[str]] = None
    for line in compacted_lines:
        if CB_EC_DATE_LINE_RE.match(line):
            if current_block is not None:
                blocks.append(current_block)
            current_block = [line]
        elif current_block is not None:
            current_block.append(line)
        else:
            raise ValueError(
                f"Riga non riconosciuta nella sezione Estratto Conto CartaBCC in '{source_name}': {line!r}"
            )
    if current_block is not None:
        blocks.append(current_block)

    transactions: List[ParsedTransaction] = []
    running = initial_balance
    for block in blocks:
        first_match = CB_EC_DATE_LINE_RE.match(block[0])
        if not first_match:
            continue
        data_iso = _parse_it_date_ddmmyyyy(first_match.group(1))
        first_tail = (first_match.group(3) or "").strip()
        combined = clean_whitespace(" ".join(([first_tail] if first_tail else []) + block[1:]))

        fx_match = CB_EC_FX_TAIL_RE.match(combined)
        if fx_match:
            desc_base = clean_whitespace(fx_match.group(1))
            orig_val = parse_flexible_amount(fx_match.group(2))
            cur_code = fx_match.group(3)
            eur_val_pdf = parse_flexible_amount(fx_match.group(4))
            descrizione = f"{desc_base} ({cur_code} {orig_val:.2f})"
        else:
            eur_match = CB_EC_EUR_TAIL_RE.match(combined)
            if not eur_match:
                raise ValueError(
                    f"Impossibile estrarre importo Estratto Conto CartaBCC in '{source_name}': {combined!r}"
                )
            descrizione = clean_whitespace(eur_match.group(1))
            eur_val_pdf = parse_flexible_amount(eur_match.group(2))

        importo = 0.0 if eur_val_pdf == 0.0 else round(-eur_val_pdf, 2)
        if running is not None:
            running = round(running + importo, 2)

        transactions.append(
            ParsedTransaction(
                data_iso=data_iso,
                importo=importo,
                saldo_pdf=running if running is not None else 0.0,
                descrizione=descrizione,
                source_file=source_name,
            )
        )

    balance_ok = initial_balance is not None
    if running is not None and final_pdf_balance is not None and running != final_pdf_balance:
        balance_ok = False

    debit_summary = CB_EC_DEBIT_SUM_RE.search(full_text)
    if debit_summary:
        expected_debit = parse_flexible_amount(debit_summary.group(1))
        actual_debit = round(sum(-tx.importo for tx in transactions if tx.importo < 0), 2)
        if actual_debit != expected_debit:
            balance_ok = False
        if debit_summary.group(2) is not None:
            actual_debit_count = sum(1 for tx in transactions if tx.importo < 0)
            if actual_debit_count != int(debit_summary.group(2)):
                balance_ok = False

    credit_summary = CB_EC_CREDIT_SUM_RE.search(full_text)
    if credit_summary:
        expected_credit = parse_flexible_amount(credit_summary.group(1))
        actual_credit = round(sum(tx.importo for tx in transactions if tx.importo > 0), 2)
        if actual_credit != expected_credit:
            balance_ok = False
        if credit_summary.group(2) is not None:
            actual_credit_count = sum(1 for tx in transactions if tx.importo > 0)
            if actual_credit_count != int(credit_summary.group(2)):
                balance_ok = False

    if period_start_iso is None and transactions:
        period_start_iso = f"{min(tx.data_iso for tx in transactions)[:7]}-01"

    return StatementResult(
        source_file=source_name,
        provider="CartaBCC",
        period_start_iso=period_start_iso,
        initial_balance=initial_balance,
        transactions=transactions,
        balance_ok=balance_ok,
        final_calc_balance=running,
        final_pdf_balance=final_pdf_balance,
    )


def _emit_cartabcc_lista_transactions(
    data_iso: str,
    descrizione: str,
    euro_val: float,
    comm_val: float,
    orig_val: float,
    valuta: str,
    source_name: str,
    out: List[ParsedTransaction],
) -> None:
    """Emit deterministic Spicci transactions for a Lista Movimenti row.

    Rules:
    - Foreign currency (valuta != 'EUR'): append '(<VALUTA> <orig_val:.2f>)' to
      description for traceability while keeping Importo in EUR.
    - Fee-only rows such as IMPOSTA DI BOLLO (Importo EURO == 0.00 and
      Commissioni != 0.00): emit 1 transaction with importo = Commissioni.
    - Standard rows with Commissioni != 0.00: emit the base operation
      (importo = Importo EURO) plus a separate fee transaction
      ('Commissioni <descrizione>', importo = Commissioni) so categories remain
      separable in Spicci and sum(importo) equals 'Totale Movimenti'.
    """
    desc_base = clean_whitespace(descrizione)
    if valuta != "EUR":
        desc_base = f"{desc_base} ({valuta} {orig_val:.2f})".strip()

    if euro_val == 0.0 and comm_val != 0.0:
        out.append(
            ParsedTransaction(
                data_iso=data_iso,
                importo=comm_val,
                saldo_pdf=0.0,
                descrizione=desc_base,
                source_file=source_name,
            )
        )
        return

    out.append(
        ParsedTransaction(
            data_iso=data_iso,
            importo=euro_val,
            saldo_pdf=0.0,
            descrizione=desc_base,
            source_file=source_name,
        )
    )
    if comm_val != 0.0:
        out.append(
            ParsedTransaction(
                data_iso=data_iso,
                importo=comm_val,
                saldo_pdf=0.0,
                descrizione=f"Commissioni {desc_base}",
                source_file=source_name,
            )
        )


def _parse_cartabcc_lista_block(block: List[str], source_name: str) -> Tuple[str, str, float, float, float, str]:
    """Parse one Lista Movimenti block in either pypdf stream order or visual column order."""
    # Se data acquisto e data registrazione sono spezzate su due righe in ordine visuale, uniscile
    normalized_block = list(block)
    if (
        len(normalized_block) >= 2
        and CB_EC_ONLY_DATE_RE.match(normalized_block[0])
        and CB_EC_ONLY_DATE_RE.match(normalized_block[1].split()[0])
    ):
        normalized_block = [f"{normalized_block[0]} {normalized_block[1]}"] + normalized_block[2:]

    layout_head = CB_LISTA_LAYOUT_HEAD_RE.match(normalized_block[0])
    if layout_head:
        data_iso = _parse_it_date_ddmmyyyy(layout_head.group(1))
        rest_first = (layout_head.group(4) or "").strip()
        rest_lines: List[str] = []
        for cont in normalized_block[1:]:
            time_match = CB_LISTA_TIME_PREFIX_RE.match(cont)
            cleaned_cont = (time_match.group(1) or "").strip() if time_match else cont.strip()
            if cleaned_cont:
                rest_lines.append(cleaned_cont)

        # Caso 1: i 4 valori finali sono già sulla prima riga e la descrizione continua sulle righe successive
        tail_first = CB_LISTA_LAYOUT_TAIL_RE.match(rest_first)
        if tail_first:
            desc_parts = [clean_whitespace(tail_first.group(1))] + rest_lines
            descrizione = clean_whitespace(" ".join(p for p in desc_parts if p))
            orig_val = parse_flexible_amount(tail_first.group(2))
            euro_val = parse_flexible_amount(tail_first.group(3))
            comm_val = parse_flexible_amount(tail_first.group(4))
            valuta = tail_first.group(5)
            return data_iso, descrizione, euro_val, comm_val, orig_val, valuta

        # Caso 2: i 4 valori finali si trovano al fondo del blocco unito
        joined_rest = clean_whitespace(" ".join(([rest_first] if rest_first else []) + rest_lines))
        tail_joined = CB_LISTA_LAYOUT_TAIL_RE.match(joined_rest)
        if tail_joined:
            descrizione = clean_whitespace(tail_joined.group(1))
            orig_val = parse_flexible_amount(tail_joined.group(2))
            euro_val = parse_flexible_amount(tail_joined.group(3))
            comm_val = parse_flexible_amount(tail_joined.group(4))
            valuta = tail_joined.group(5)
            return data_iso, descrizione, euro_val, comm_val, orig_val, valuta

    joined_stream = clean_whitespace(" ".join(block))
    stream_match = CB_LISTA_STREAM_ROW_RE.match(joined_stream)
    if stream_match:
        data_iso = _parse_it_date_ddmmyyyy(stream_match.group(1))
        euro_val = parse_flexible_amount(stream_match.group(3))
        descrizione = clean_whitespace(stream_match.group(4))
        _parse_it_date_ddmmyyyy(stream_match.group(5))  # valida data registrazione
        valuta = stream_match.group(6)
        orig_val = parse_flexible_amount(stream_match.group(7))
        comm_val = parse_flexible_amount(stream_match.group(8))
        return data_iso, descrizione, euro_val, comm_val, orig_val, valuta

    raise ValueError(
        f"Impossibile estrarre movimento Lista Movimenti CartaBCC in '{source_name}': {joined_stream!r}"
    )


def _parse_cartabcc_lista_movimenti(pages_text: List[str], source_name: str) -> StatementResult:
    """Parse CartaBCC 'Lista Movimenti' format, ignoring 'Lista Autorizzazioni'."""
    all_lines: List[str] = []
    for text in pages_text:
        for line in text.splitlines():
            stripped = line.strip()
            if stripped:
                all_lines.append(stripped)

    mov_lines: List[str] = []
    in_movimenti = False
    expect_totale_amount = False
    totale_movimenti_pdf: Optional[float] = None

    for line in all_lines:
        upper = line.upper()
        if expect_totale_amount:
            amt_match = FLEX_AMOUNT_RE.search(line)
            if amt_match:
                totale_movimenti_pdf = parse_flexible_amount(amt_match.group(0))
            expect_totale_amount = False
            break

        if not in_movimenti:
            if "LISTA MOVIMENTI" in upper:
                in_movimenti = True
            continue

        if "TOTALE MOVIMENTI" in upper:
            amt_match = FLEX_AMOUNT_RE.search(line)
            if amt_match:
                totale_movimenti_pdf = parse_flexible_amount(amt_match.group(0))
                break
            expect_totale_amount = True
            continue

        if "LISTA AUTORIZZAZIONI" in upper:
            break

        if _is_cartabcc_lista_noise(line):
            continue

        for subline in CB_LISTA_COMPACT_SPLIT_RE.split(line):
            s = subline.strip()
            if s and not _is_cartabcc_lista_noise(s):
                mov_lines.append(s)

    if not in_movimenti:
        raise ValueError(f"Sezione 'Lista Movimenti' CartaBCC non trovata in '{source_name}'.")

    blocks: List[List[str]] = []
    current_block: Optional[List[str]] = None
    for line in mov_lines:
        if CB_LISTA_DATE_START_RE.match(line) and not CB_LISTA_REG_TAIL_RE.match(line):
            if current_block is not None:
                blocks.append(current_block)
            current_block = [line]
        elif current_block is not None:
            current_block.append(line)
        else:
            raise ValueError(
                f"Riga non riconosciuta nella sezione Lista Movimenti CartaBCC in '{source_name}': {line!r}"
            )
    if current_block is not None:
        blocks.append(current_block)

    transactions: List[ParsedTransaction] = []
    for block in blocks:
        data_iso, descrizione, euro_val, comm_val, orig_val, valuta = _parse_cartabcc_lista_block(
            block, source_name
        )
        _emit_cartabcc_lista_transactions(
            data_iso=data_iso,
            descrizione=descrizione,
            euro_val=euro_val,
            comm_val=comm_val,
            orig_val=orig_val,
            valuta=valuta,
            source_name=source_name,
            out=transactions,
        )

    total_calc = round(sum(tx.importo for tx in transactions), 2)
    if total_calc == 0.0:
        total_calc = 0.0

    if totale_movimenti_pdf is not None:
        balance_ok = total_calc == totale_movimenti_pdf
    else:
        balance_ok = len(transactions) > 0

    period_start_iso: Optional[str] = (
        f"{min(tx.data_iso for tx in transactions)[:7]}-01" if transactions else None
    )

    return StatementResult(
        source_file=source_name,
        provider="CartaBCC",
        period_start_iso=period_start_iso,
        initial_balance=None,
        transactions=transactions,
        balance_ok=balance_ok,
        final_calc_balance=total_calc,
        final_pdf_balance=totale_movimenti_pdf,
    )


def _parse_cartabcc_pages(pages_text: List[str], source_name: str) -> StatementResult:
    upper = "\n".join(pages_text).upper()
    if "LISTA MOVIMENTI" in upper and "SALDO PRECEDENTE A VS." not in upper:
        return _parse_cartabcc_lista_movimenti(pages_text, source_name)
    return _parse_cartabcc_estratto_conto(pages_text, source_name)


def parse_cartabcc_pdf(pdf_path: Path) -> StatementResult:
    pages_text = _read_pdf_pages(pdf_path)
    return _parse_cartabcc_pages(pages_text, pdf_path.name)


def parse_statement_pdf(pdf_path: Path) -> StatementResult:
    pages_text = _read_pdf_pages(pdf_path)
    full_text = "\n".join(pages_text)
    provider = detect_provider(full_text)
    if provider == "Trade Republic":
        return _parse_tr_pages(pages_text, pdf_path.name)
    if provider == "Revolut":
        return _parse_revolut_pages(pages_text, pdf_path.name)
    if provider == "CartaBCC":
        return _parse_cartabcc_pages(pages_text, pdf_path.name)
    return _parse_bbva_pages(pages_text, pdf_path.name)


# --- CSV export & merge ---

def _dedup_key(row: Dict[str, str]) -> Tuple[str, str, str]:
    data = row.get("Data", "").strip()
    importo_norm = normalize_csv_amount(row.get("Importo", "0.00"))
    descrizione = clean_whitespace(row.get("Descrizione", ""))
    return (data, importo_norm, descrizione)


def _read_existing_spicci_csv(existing_csv: Path) -> List[Dict[str, str]]:
    if not existing_csv.exists():
        raise FileNotFoundError(f"CSV base non trovato: {existing_csv}")

    with existing_csv.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not {"Data", "Importo", "Descrizione"}.issubset(set(reader.fieldnames)):
            raise ValueError(
                f"Formato CSV base non valido '{existing_csv.name}': colonne richieste Data, Importo, Descrizione."
            )
        loaded_rows: List[Dict[str, str]] = []
        for raw_row in reader:
            row: Dict[str, str] = {
                field: (raw_row.get(field) or "").strip() for field in SPICCI_FIELDNAMES
            }
            if not row["Data"] and not row["Descrizione"]:
                continue
            row["Importo"] = normalize_csv_amount(row["Importo"])
            row["Descrizione"] = clean_whitespace(row["Descrizione"])
            loaded_rows.append(row)
        return loaded_rows


def write_spicci_csv(
    results: Iterable[StatementResult],
    output_csv: Path,
    account_name: Optional[str] = None,
    include_initial_balance: bool = False,
    existing_csv: Optional[Path] = None,
    skip_duplicates: bool = True,
) -> int:
    rows: List[Dict[str, str]] = []
    seen_keys: Set[Tuple[str, str, str]] = set()
    forced_account = (account_name or "").strip()

    if existing_csv is not None:
        for base_row in _read_existing_spicci_csv(existing_csv):
            key = _dedup_key(base_row)
            if skip_duplicates and key in seen_keys:
                continue
            seen_keys.add(key)
            rows.append(base_row)

    for res in results:
        conto = forced_account or res.provider
        for tx in res.transactions:
            new_row: Dict[str, str] = {
                "Data": tx.data_iso,
                "Importo": f"{(0.0 if tx.importo == 0.0 else tx.importo):.2f}",
                "Descrizione": clean_whitespace(tx.descrizione),
                "Categoria": "",
                "Sottocategoria": "",
                "Tag": "",
                "Conto": conto,
                "Conto di arrivo": "",
            }
            key = _dedup_key(new_row)
            if skip_duplicates and key in seen_keys:
                continue
            seen_keys.add(key)
            rows.append(new_row)

        if include_initial_balance and res.initial_balance is not None:
            init_row: Dict[str, str] = {
                "Data": res.period_start_iso or "2022-10-01",
                "Importo": f"{(0.0 if res.initial_balance == 0.0 else res.initial_balance):.2f}",
                "Descrizione": f"Saldo iniziale ({res.source_file})",
                "Categoria": "Altre entrate",
                "Sottocategoria": "",
                "Tag": "",
                "Conto": conto,
                "Conto di arrivo": "",
            }
            key = _dedup_key(init_row)
            if skip_duplicates and key in seen_keys:
                continue
            seen_keys.add(key)
            rows.append(init_row)

    rows.sort(key=lambda r: r["Data"], reverse=True)

    with output_csv.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=SPICCI_FIELDNAMES, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)

    return len(rows)
