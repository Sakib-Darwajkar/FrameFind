# FrameFind — QR Event Photo Finder

A local-first Flask application:
1. Admin creates an event.
2. Admin uploads event photographs.
3. DeepFace/Facenet512 detects faces and stores embeddings.
4. The event receives a QR code and public upload page.
5. A guest scans the QR code, submits a selfie and sees likely matching event photos.

## Requirements
- Windows 10/11, Python 3.10 or 3.11 recommended (DeepFace/TensorFlow compatibility varies by Python version).
- VS Code.
- Internet connection for first-time Python package/model downloads.
- 8 GB RAM recommended for local face analysis.

## Setup in VS Code (Windows PowerShell)

1. Extract the ZIP file to a folder, for example `C:\Projects\FrameFind`.
2. Open VS Code → File → Open Folder → select `FrameFind`.
3. Open Terminal → New Terminal.
4. Create and activate a virtual environment:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, run this once in that terminal:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

5. Create the MySQL database. Start your MySQL server, open MySQL Workbench or the MySQL command line, and run:

```sql
CREATE DATABASE framefind CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

The Flask app creates its tables automatically when it starts. Make sure the MySQL user has permission to create and modify tables in `framefind`.

6. Install dependencies (DeepFace/TensorFlow can take time and disk space):

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

7. Set your MySQL connection details and local admin password in PowerShell. Use your actual MySQL password:

```powershell
$env:DB_USER="root"
$env:DB_PASSWORD="YOUR_MYSQL_PASSWORD"
$env:DB_HOST="127.0.0.1"
$env:DB_PORT="3306"
$env:DB_NAME="framefind"
$env:ADMIN_PASSWORD="Use-A-Strong-Local-Password"
$env:SECRET_KEY="replace-with-a-long-random-secret"
```

If your MySQL root account has no password, set `$env:DB_PASSWORD=""`.

8. Start the website:

```powershell
python app.py
```

9. Open `http://127.0.0.1:5000` in your browser.
10. Open Admin → sign in using the password you set → create an event → upload original event photos.
11. The event workspace displays a QR code. Preview the public page or share the URL/QR.

## Important: QR code on a real phone
`127.0.0.1` only works on the computer running Flask. To test with a phone on the same Wi-Fi:
- Find your computer's LAN IPv4 address using `ipconfig`.
- Run Flask with `app.run(host="0.0.0.0", port=5000, debug=False)` (edit the last line in `app.py` for local network testing).
- Open `http://YOUR-LAN-IP:5000` from the phone.
- Allow Python through Windows Firewall on a private network if prompted.

For use outside your Wi-Fi, deploy behind HTTPS on a proper hosting service and use cloud object storage. Do not expose the Flask development server directly to the public internet.

## Project structure

```text
FrameFind/
├── app.py
├── requirements.txt
├── README.md
├── storage/
│   ├── events/           # original event photos
│   └── queries/          # temporary selfies; deleted after search
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── login.html
│   ├── admin.html
│   ├── event_admin.html
│   ├── upload.html
│   └── results.html
└── static/
    └── style.css
```

## Notes and limitations
- This starter stores photos locally and uses SQLite. Google Drive is not wired in; for production, use private cloud object storage and signed access URLs.
- DeepFace downloads model weights on first use. First face processing may be slow.
- Face matching is probabilistic. Tune `MATCH_THRESHOLD` cautiously; lower values are stricter. Test with your own consented sample set before an event.
- This is a development starter, not a production-ready biometric service. Add HTTPS, proper admin sessions/CSRF protection, rate limiting, malware scanning, retention/deletion controls, backups, audit logs and a privacy notice before real deployment.
- Get informed consent from event participants and comply with applicable privacy/biometric laws. Do not use this to identify people without permission.
- The admin login in this starter uses a simple local password cookie for demonstration. Replace it with proper authentication before deployment.


## MySQL troubleshooting
- `Access denied for user`: verify `DB_USER` and `DB_PASSWORD`.
- `Can't connect to MySQL server`: start the MySQL service and verify host/port.
- `Unknown database 'framefind'`: run the `CREATE DATABASE framefind ...` SQL command above.
- If using XAMPP, start **MySQL** from the XAMPP Control Panel. If phpMyAdmin is installed, you can create the `framefind` database there instead.
