from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from statement_parser import (
    StatementResult,
    __version__,
    parse_statement_pdf,
    write_spicci_csv,
)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"PDF → Spicci CSV (v{__version__})")
        self.resize(760, 560)
        self.pdf_paths: List[Path] = []
        self._build_menu()
        self._build_ui()

    def _build_menu(self) -> None:
        menu_bar = self.menuBar()
        if menu_bar is None:
            return
        help_menu = menu_bar.addMenu("Aiuto")
        if help_menu is None:
            return

        guide_action = QAction("Guida", self)
        guide_action.triggered.connect(self._show_guide)
        help_menu.addAction(guide_action)

        about_action = QAction("Info / About", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # Selezione file PDF
        btn_row = QHBoxLayout()
        self.btn_add_files = QPushButton("Aggiungi PDF...")
        self.btn_add_files.clicked.connect(self._add_pdf_files)
        self.btn_add_folder = QPushButton("Aggiungi Cartella...")
        self.btn_add_folder.clicked.connect(self._add_pdf_folder)
        self.btn_clear = QPushButton("Svuota lista")
        self.btn_clear.clicked.connect(self._clear_list)

        btn_row.addWidget(self.btn_add_files)
        btn_row.addWidget(self.btn_add_folder)
        btn_row.addWidget(self.btn_clear)
        layout.addLayout(btn_row)

        self.list_pdfs = QListWidget()
        layout.addWidget(self.list_pdfs)

        # Selezione CSV Base opzionale
        base_row = QHBoxLayout()
        base_row.addWidget(QLabel("CSV Base (opzionale):"))
        self.input_existing_csv = QLineEdit()
        self.input_existing_csv.setPlaceholderText("Nessuno (crea un nuovo CSV)")
        base_row.addWidget(self.input_existing_csv)

        self.btn_browse_csv = QPushButton("Sfoglia...")
        self.btn_browse_csv.clicked.connect(self._select_existing_csv)
        base_row.addWidget(self.btn_browse_csv)

        self.btn_clear_csv = QPushButton("Rimuovi")
        self.btn_clear_csv.clicked.connect(self._clear_existing_csv)
        base_row.addWidget(self.btn_clear_csv)
        layout.addLayout(base_row)

        # Opzioni conto e deduplicazione
        opt_row = QHBoxLayout()
        opt_row.addWidget(QLabel("Forza Conto:"))
        self.input_conto = QLineEdit()
        self.input_conto.setPlaceholderText("Automatico (BBVA / Trade Republic / Revolut / CartaBCC)")
        self.input_conto.setMaximumWidth(260)
        opt_row.addWidget(self.input_conto)

        self.chk_initial_bal = QCheckBox("Includi riga Saldo Iniziale")
        self.chk_initial_bal.setChecked(False)
        self.chk_initial_bal.setToolTip("Sconsigliato per l'import su Spicci: può gonfiare le entrate")
        opt_row.addWidget(self.chk_initial_bal)

        self.chk_skip_duplicates = QCheckBox("Salta duplicati")
        self.chk_skip_duplicates.setChecked(True)
        opt_row.addWidget(self.chk_skip_duplicates)
        opt_row.addStretch()
        layout.addLayout(opt_row)

        # Log elaborazione
        layout.addWidget(QLabel("Log verifica saldi:"))
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(150)
        layout.addWidget(self.log_box)

        # Azioni inferiori
        bottom_row = QHBoxLayout()
        self.btn_export = QPushButton("Genera CSV Unico...")
        self.btn_export.clicked.connect(self._export_csv)
        self.btn_exit = QPushButton("Esci")
        self.btn_exit.clicked.connect(self.close)

        bottom_row.addStretch()
        bottom_row.addWidget(self.btn_export)
        bottom_row.addWidget(self.btn_exit)
        layout.addLayout(bottom_row)

    def _add_pdf_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Seleziona estratti conto PDF", "", "PDF Files (*.pdf)"
        )
        for f in files:
            p = Path(f)
            if p not in self.pdf_paths:
                self.pdf_paths.append(p)
                self.list_pdfs.addItem(str(p))

    def _add_pdf_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Seleziona cartella con PDF")
        if not folder:
            return
        try:
            pdf_files = sorted(Path(folder).glob("*.pdf"))
        except OSError as exc:
            QMessageBox.critical(self, "Errore cartella", f"Impossibile leggere la cartella:\n{exc}")
            return
        for p in pdf_files:
            if p not in self.pdf_paths:
                self.pdf_paths.append(p)
                self.list_pdfs.addItem(str(p))

    def _clear_list(self) -> None:
        self.pdf_paths.clear()
        self.list_pdfs.clear()
        self.log_box.clear()

    def _select_existing_csv(self) -> None:
        csv_file, _ = QFileDialog.getOpenFileName(
            self, "Seleziona CSV Base Spicci", "", "CSV Files (*.csv)"
        )
        if csv_file:
            self.input_existing_csv.setText(csv_file)

    def _clear_existing_csv(self) -> None:
        self.input_existing_csv.clear()

    def _export_csv(self) -> None:
        if not self.pdf_paths:
            QMessageBox.warning(self, "Attenzione", "Aggiungi almeno un file PDF prima di esportare.")
            return

        existing_raw = self.input_existing_csv.text().strip()
        existing_csv: Optional[Path] = Path(existing_raw) if existing_raw else None
        forced_account: Optional[str] = self.input_conto.text().strip() or None

        default_out = str(existing_csv) if existing_csv is not None else "spicci_unificato.csv"
        out_file, _ = QFileDialog.getSaveFileName(
            self, "Salva CSV per Spicci", default_out, "CSV Files (*.csv)"
        )
        if not out_file:
            return

        self.log_box.clear()
        results: List[StatementResult] = []
        discrepancies: List[str] = []
        for pdf_path in self.pdf_paths:
            try:
                res = parse_statement_pdf(pdf_path)
                results.append(res)
                if res.balance_ok:
                    status = "OK"
                    prefix = "[OK]"
                else:
                    detail = f"calc={res.final_calc_balance}"
                    if res.final_pdf_balance is not None:
                        detail += f", pdf={res.final_pdf_balance}"
                    status = f"DISCREPANZA ({detail})"
                    prefix = "[ATTENZIONE]"
                    discrepancies.append(f"{pdf_path.name}: {status}")
                self.log_box.append(
                    f"{prefix} [{res.provider}] {pdf_path.name}: {len(res.transactions)} movimenti | Saldo: {status}"
                )
            except (FileNotFoundError, ValueError, RuntimeError) as exc:
                self.log_box.append(f"[ERRORE] {pdf_path.name}: {exc}")
                QMessageBox.critical(self, "Errore di parsing", f"{pdf_path.name}:\n{exc}")
                return

        try:
            total_rows = write_spicci_csv(
                results=results,
                output_csv=Path(out_file),
                account_name=forced_account,
                include_initial_balance=self.chk_initial_bal.isChecked(),
                existing_csv=existing_csv,
                skip_duplicates=self.chk_skip_duplicates.isChecked(),
            )
            msg = f"Esportazione completata con successo.\nRighe totali scritte: {total_rows}"
            if discrepancies:
                msg += "\n\nAttenzione — rilevate discrepanze di saldo in:\n- " + "\n- ".join(discrepancies)
                QMessageBox.warning(self, "Completato con discrepanze", msg)
            else:
                QMessageBox.information(self, "Completato", msg)
        except (FileNotFoundError, ValueError, OSError) as exc:
            QMessageBox.critical(self, "Errore salvataggio", f"Impossibile elaborare o scrivere il CSV:\n{exc}")

    def _show_guide(self) -> None:
        QMessageBox.information(
            self,
            "Guida rapida",
            "1. Clicca 'Aggiungi PDF...' o 'Aggiungi Cartella...' per caricare gli estratti conto BBVA, Trade Republic, Revolut o CartaBCC.\n"
            "2. (Opzionale) Seleziona un 'CSV Base' esistente da unire e lascia attivo 'Salta duplicati'.\n"
            "3. Lascia vuoto 'Forza Conto' per usare automaticamente il provider rilevato (BBVA / Trade Republic / Revolut / CartaBCC).\n"
            "4. Lascia disattivato 'Includi riga Saldo Iniziale' per l'import su Spicci (il saldo iniziale del conto va impostato direttamente in Spicci).\n"
            "5. Clicca 'Genera CSV Unico...' e salva il file pronto per l'importazione in Spicci.\n\n"
            "Nota: il log mostra sempre il provider rilevato e verifica la quadratura matematica dei saldi/totali per ogni PDF.",
        )

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "Info / About",
            f"PDF → Spicci CSV\n"
            f"Versione: {__version__}\n"
            f"Autore: Enrico Martini\n"
            f"Licenza: MIT\n"
            f"GitHub: https://github.com/enkas79/PDF_to_Spicci\n\n"
            f"Utility desktop per convertire estratti conto PDF BBVA, Trade Republic, Revolut e CartaBCC "
            f"in un CSV unificato per Spicci, con verifica automatica dei saldi/totali e deduplicazione.",
        )


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())