$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path $PSScriptRoot)
$python = ".\.venv\Scripts\python.exe"
if (Test-Path -LiteralPath '.pgdata') {
    $pg = "C:\Program Files\PostgreSQL\18\bin"
    & "$pg\pg_isready.exe" -h 127.0.0.1 -p 58439 -q
    if ($LASTEXITCODE -ne 0) {
        & "$pg\pg_ctl.exe" -D .pgdata -l .local/postgres.log -o "-p 58439 -h 127.0.0.1" start
        if ($LASTEXITCODE -ne 0) {
            Start-Process -FilePath "$pg\postgres.exe" -ArgumentList "-D .pgdata -p 58439 -h 127.0.0.1" -WindowStyle Hidden -RedirectStandardError ".local\postgres-start.log"
            Start-Sleep -Seconds 3
            & "$pg\pg_isready.exe" -h 127.0.0.1 -p 58439 -q
            if ($LASTEXITCODE -ne 0) { throw 'Could not start local PostgreSQL. See .local/postgres-start.log.' }
        }
    }
}
& $python manage.py runserver 127.0.0.1:8000
