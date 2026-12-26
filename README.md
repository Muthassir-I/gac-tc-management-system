# Elevate Transfer Certificate Management System

An offline Windows desktop application for maintaining student records and
producing transfer certificates from the college's original Word template.

## Development setup

Use Python 3.14 or newer and install the pinned dependencies:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

Run the application from the project directory:

```powershell
.\venv\Scripts\python.exe -m app.main
```

The SQLite database and rotating application log are stored under
`%LOCALAPPDATA%\ElevateTCManagementSystem` by default. Set `TCMS_DATA_DIR` to
use another local data directory.

## Foundation

The initial foundation provides application settings, SQLite/SQLAlchemy
database initialization, Course and Student models, and file logging.
First launch prompts for an administrator username and password; later
launches require sign-in. Passwords are stored as Argon2 hashes, not plaintext.
The signed-in workspace uses the TC Desk dashboard layout, with live local
record counts, student and course management, and generated certificate
history. Select a student and choose **Generate TC** to complete the additional
certificate details, create a Word copy, and export a PDF for printing.
Generated certificates are indexed in the local database, and their student
records cannot be deleted. The application maps the template's `KrutiTamil180`
legacy font name to the installed `Tamil` font when producing the copy; the
original template is never modified.

The original college certificate template, sample PDF, and Web Fonts folder
are intentionally excluded from version control. Obtain and keep those assets
locally; do not publish them without permission. By default, the application
looks for `PG TC FORMAT 2026.docx` in the project root. Set `TCMS_TEMPLATE_PATH`
if it is stored elsewhere. Generated DOCX and PDF files are saved under
`%LOCALAPPDATA%\ElevateTCManagementSystem\certificates`.