param(
  [ValidateSet("start", "stop", "status", "backup", "restore", "drop-db")]
  [string]$Action = "status",
  [string]$BackupFile = "",
  [string]$TargetDb = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PgBin = if ($env:CMS_QA_POSTGRES_BIN) { $env:CMS_QA_POSTGRES_BIN } else { Join-Path $env:ProgramFiles "PostgreSQL\17\bin" }
$PgData = Join-Path $RepoRoot ".local-runtime\pg17\data"
$PgLog = Join-Path $RepoRoot ".local-runtime\pg17\postgres.log"
$EnvPath = Join-Path $RepoRoot "backend\.env"

function Get-DotEnvMap([string]$Path) {
  $map = @{}
  if (Test-Path $Path) {
    foreach ($line in Get-Content $Path) {
      $trimmed = $line.Trim()
      if ($trimmed -and -not $trimmed.StartsWith("#") -and $trimmed.Contains("=")) {
        $parts = $trimmed.Split("=", 2)
        $map[$parts[0].Trim()] = $parts[1].Trim()
      }
    }
  }
  return $map
}

switch ($Action) {
  "status" {
    & (Join-Path $PgBin "pg_ctl.exe") -D $PgData status
    exit $LASTEXITCODE
  }
  "start" {
    & (Join-Path $PgBin "pg_ctl.exe") -D $PgData status *> $null
    if ($LASTEXITCODE -ne 0) {
      & (Join-Path $PgBin "pg_ctl.exe") -D $PgData -l $PgLog -w start
      exit $LASTEXITCODE
    }
    Write-Output "PostgreSQL 17 cluster is already running."
    exit 0
  }
  "stop" {
    & (Join-Path $PgBin "pg_ctl.exe") -D $PgData -m fast -w stop
    exit $LASTEXITCODE
  }
  "backup" {
    $cfg = Get-DotEnvMap $EnvPath
    $db = if ($cfg["POSTGRES_DB"]) { $cfg["POSTGRES_DB"] } else { $env:POSTGRES_DB }
    $user = if ($cfg["POSTGRES_USER"]) { $cfg["POSTGRES_USER"] } else { $env:POSTGRES_USER }
    $pw = if ($cfg["POSTGRES_PASSWORD"]) { $cfg["POSTGRES_PASSWORD"] } else { $env:POSTGRES_PASSWORD }
    $pgHost = if ($cfg["POSTGRES_HOST"]) { $cfg["POSTGRES_HOST"] } else { "127.0.0.1" }
    $pgPort = if ($cfg["POSTGRES_PORT"]) { $cfg["POSTGRES_PORT"] } else { "55432" }
    if (-not $db -or -not $user -or -not $pw) { throw "Missing PostgreSQL credentials in backend/.env or environment." }
    if (-not $BackupFile) {
      $ts = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
      $BackupDir = Join-Path $RepoRoot ".local-runtime\pg17\backups"
      New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
      $BackupFile = Join-Path $BackupDir "$db-$ts.dump"
    }
    $env:PGPASSWORD = $pw
    try {
      & (Join-Path $PgBin "pg_dump.exe") -h $pgHost -p $pgPort -U $user -Fc -f $BackupFile $db
      if ($LASTEXITCODE -ne 0) { throw "pg_dump failed ($LASTEXITCODE)" }
      $sha = & (Join-Path $RepoRoot "backend\.venv\Scripts\python.exe") -c "import hashlib,pathlib,sys; print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())" $BackupFile
      Write-Output "BACKUP_OK file=$BackupFile sha256=$sha"
    } finally {
      Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    }
  }
  "restore" {
    if (-not $BackupFile -or -not (Test-Path $BackupFile)) { throw "Valid -BackupFile is required for restore." }
    if (-not $TargetDb) { throw "-TargetDb is required (never overwrite an active primary DB silently)." }
    $cfg = Get-DotEnvMap $EnvPath
    $user = if ($cfg["POSTGRES_USER"]) { $cfg["POSTGRES_USER"] } else { $env:POSTGRES_USER }
    $pw = if ($cfg["POSTGRES_PASSWORD"]) { $cfg["POSTGRES_PASSWORD"] } else { $env:POSTGRES_PASSWORD }
    $pgHost = if ($cfg["POSTGRES_HOST"]) { $cfg["POSTGRES_HOST"] } else { "127.0.0.1" }
    $pgPort = if ($cfg["POSTGRES_PORT"]) { $cfg["POSTGRES_PORT"] } else { "55432" }
    if (-not $user -or -not $pw) { throw "Missing PostgreSQL credentials in backend/.env or environment." }
    $env:PGPASSWORD = $pw
    try {
      & (Join-Path $PgBin "createdb.exe") -h $pgHost -p $pgPort -U $user -E UTF8 --lc-collate=C --lc-ctype=C -T template0 $TargetDb
      if ($LASTEXITCODE -ne 0) { throw "createdb $TargetDb failed ($LASTEXITCODE)" }
      & (Join-Path $PgBin "pg_restore.exe") -h $pgHost -p $pgPort -U $user --dbname $TargetDb --exit-on-error --single-transaction --no-owner --no-acl $BackupFile
      if ($LASTEXITCODE -ne 0) { throw "pg_restore failed ($LASTEXITCODE)" }
      Write-Output "RESTORE_OK target_db=$TargetDb source=$BackupFile"
    } finally {
      Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    }
  }
  "drop-db" {
    if (-not $TargetDb -or $TargetDb -in @("psychology_atlas", "postgres", "template0", "template1")) {
      throw "Refusing to drop protected or empty database '$TargetDb'."
    }
    $cfg = Get-DotEnvMap $EnvPath
    $primaryDb = if ($cfg["POSTGRES_DB"]) { $cfg["POSTGRES_DB"] } else { $env:POSTGRES_DB }
    if ($primaryDb -and $TargetDb -eq $primaryDb) {
      throw "Refusing to drop primary configured database '$TargetDb'."
    }
    $user = if ($cfg["POSTGRES_USER"]) { $cfg["POSTGRES_USER"] } else { $env:POSTGRES_USER }
    $pw = if ($cfg["POSTGRES_PASSWORD"]) { $cfg["POSTGRES_PASSWORD"] } else { $env:POSTGRES_PASSWORD }
    $pgHost = if ($cfg["POSTGRES_HOST"]) { $cfg["POSTGRES_HOST"] } else { "127.0.0.1" }
    $pgPort = if ($cfg["POSTGRES_PORT"]) { $cfg["POSTGRES_PORT"] } else { "55432" }
    if (-not $user -or -not $pw) { throw "Missing PostgreSQL credentials in backend/.env or environment." }
    $env:PGPASSWORD = $pw
    try {
      & (Join-Path $PgBin "dropdb.exe") -h $pgHost -p $pgPort -U $user --if-exists -f $TargetDb
      if ($LASTEXITCODE -ne 0) { throw "dropdb $TargetDb failed ($LASTEXITCODE)" }
      Write-Output "DROP_OK target_db=$TargetDb"
    } finally {
      Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    }
  }
}
