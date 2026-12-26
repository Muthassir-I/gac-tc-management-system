# TC Desk

TC Desk is an offline Windows desktop application for student records and
transfer certificate workflows at Government Arts College, Udhagamandalam.
The supplied dashboard HTML runs locally in PySide6 Qt WebEngine; its data and
authorization are handled by Python services and a normalized SQLite database.

## Development

Use Python 3.14 or newer and install the pinned dependencies:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

Launch the desktop app:

```powershell
.\venv\Scripts\python.exe -m app.main
```

On first launch, create the Administrator account in the setup screen. There is
no default password. User passwords are Argon2 hashes; failed-login lockout and
the 15-minute inactivity session timeout are managed locally.

By default, the SQLite database, photos, generated TCs, backups, and logs are
stored under `%LOCALAPPDATA%\ElevateTCManagementSystem`. Set `TCMS_DATA_DIR` to
use another local data directory. The dashboard CSS, JavaScript, and Inter fonts
are bundled locally and do not require internet access.

## Transfer certificates

The college's Unicode Word template is a locally supplied asset and is not
committed to this repository. Keep
`PG_TC_FORMAT_2026_Unicode_Template.docx` in the project root, set
`TCMS_TEMPLATE_PATH`, or select it from Administrator Settings. Install
LibreOffice on the workstation to export approved certificates as PDFs. The
original template is not modified.

Student records use the exact 17-column workbook format generated from the
Excel Import screen. TC Officers prepare certificates and manage student
photos; only the Principal / Approver can issue or cancel a pending TC, and a
cancellation reason is required.

## Windows packaging

With dependencies installed and the Unicode template available locally, run:

```powershell
.\build_windows.ps1
```

The PyInstaller build bundles the offline UI and app icon. If the ignored
Unicode Word template is present, it is bundled as well. LibreOffice remains
an external workstation requirement for PDF export.
