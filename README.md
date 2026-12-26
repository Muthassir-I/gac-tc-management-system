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
The signed-in workspace includes student search, course management, and
add/edit/delete forms. A course cannot be deleted while student records refer
to it. Certificate generation is not implemented yet. The original certificate
template and sample remain unchanged in the project root.

The original college certificate template, sample PDF, and Web Fonts folder
are intentionally excluded from version control. Obtain and keep those assets
locally; do not publish them without permission.