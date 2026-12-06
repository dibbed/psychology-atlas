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

function Get-PgConnectionConfig([string]$Path) {
  $cfg = Get-DotEnvMap $Path
  $pick = {
    param([string]$Key, [string]$Default = "")
    $envVal = [Environment]::GetEnvironmentVariable($Key)
    if (-not [string]::IsNullOrWhiteSpace($envVal)) { return $envVal.Trim() }
    if ($cfg.ContainsKey($Key) -and -not [string]::IsNullOrWhiteSpace($cfg[$Key])) { return $cfg[$Key].Trim() }
    return $Default
  }
  return @{
    Db       = & $pick "POSTGRES_DB"
    User     = & $pick "POSTGRES_USER"
    Password = & $pick "POSTGRES_PASSWORD"
    Host     = & $pick "POSTGRES_HOST" "127.0.0.1"
    Port     = & $pick "POSTGRES_PORT" "5432"
  }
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
    $conn = Get-PgConnectionConfig $EnvPath
    if (-not $conn.Db -or -not $conn.User -or -not $conn.Password) {
      throw "Missing PostgreSQL credentials in environment or backend/.env."
    }
    if (-not $BackupFile) {
      $ts = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
      $BackupDir = Join-Path $RepoRoot ".local-runtime\pg17\backups"
      New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
      $BackupFile = Join-Path $BackupDir "$($conn.Db)-$ts.dump"
    }
    $env:PGPASSWORD = $conn.Password
    try {
      & (Join-Path $PgBin "pg_dump.exe") -h $conn.Host -p $conn.Port -U $conn.User -Fc -f $BackupFile $conn.Db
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
    $conn = Get-PgConnectionConfig $EnvPath
    if (-not $conn.User -or -not $conn.Password) { throw "Missing PostgreSQL credentials in environment or backend/.env." }
    $env:PGPASSWORD = $conn.Password
    try {
      & (Join-Path $PgBin "createdb.exe") -h $conn.Host -p $conn.Port -U $conn.User -E UTF8 --lc-collate=C --lc-ctype=C -T template0 $TargetDb
      if ($LASTEXITCODE -ne 0) { throw "createdb $TargetDb failed ($LASTEXITCODE)" }
      & (Join-Path $PgBin "pg_restore.exe") -h $conn.Host -p $conn.Port -U $conn.User --dbname $TargetDb --exit-on-error --single-transaction --no-owner --no-acl $BackupFile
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
    $conn = Get-PgConnectionConfig $EnvPath
    if ($conn.Db -and $TargetDb -eq $conn.Db) {
      throw "Refusing to drop primary configured database '$TargetDb'."
    }
    if (-not $conn.User -or -not $conn.Password) { throw "Missing PostgreSQL credentials in environment or backend/.env." }
    $env:PGPASSWORD = $conn.Password
    try {
      & (Join-Path $PgBin "dropdb.exe") -h $conn.Host -p $conn.Port -U $conn.User --if-exists -f $TargetDb
      if ($LASTEXITCODE -ne 0) { throw "dropdb $TargetDb failed ($LASTEXITCODE)" }
      Write-Output "DROP_OK target_db=$TargetDb"
    } finally {
      Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    }
  }
}
