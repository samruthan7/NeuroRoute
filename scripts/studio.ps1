param(
  [Parameter(Mandatory)][ValidateSet('preflight','backend','backend-production','frontend','health')]
  [string]$Action
)
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
  switch ($Action) {
    'preflight' {
      uv --version
      node --version
      npm.cmd --version
      git --version
      $provider = if ($env:OLLAMA_BASE_URL) { $env:OLLAMA_BASE_URL } else { 'http://127.0.0.1:11434' }
      $uri = [Uri]$provider
      if (-not $uri.IsLoopback -or $uri.Scheme -ne 'http' -or $uri.UserInfo -or $uri.Query -or $uri.Fragment -or $uri.AbsolutePath -ne '/') {
        throw 'Use a loopback HTTP Ollama origin.'
      }
      $models = (Invoke-RestMethod ($uri.GetLeftPart('Authority') + '/api/tags') -TimeoutSec 5).models
      $approved = (Get-Content artifacts/phase5a/results-v1/protocol.json -Raw | ConvertFrom-Json).model_digests
      foreach ($name in 'qwen2.5:1.5b','qwen2.5:7b','all-minilm:l6-v2') {
        $model = $models | Where-Object name -EQ $name | Select-Object -First 1
        if (-not $model.digest) { throw "Missing Ollama model $name" }
        if ($model.digest -ne $approved.$name) { throw "Unexpected digest for $name" }
        $model | Select-Object name,digest
      }
      uv run --locked --extra nli python scripts/release_integrity.py --nli
    }
    'backend' {
      if (Test-Path -LiteralPath .env.production) {
        throw 'Use backend-production with the installed local production profile.'
      }
      if (-not $env:NEUROROUTE_MODE) { $env:NEUROROUTE_MODE = 'demo' }
      uv run --locked --extra nli python -m backend.app.main
    }
    'backend-production' {
      if (-not (Test-Path -LiteralPath .env.production -PathType Leaf)) {
        throw 'Install the protected .env.production profile before starting.'
      }
      foreach ($name in 'DATABASE_URL','PGSSLROOTCERT','NEUROROUTE_MODE','MIGRATION_DATABASE_URL','PGHOSTADDR','PGSERVICE') {
        if (Test-Path "Env:$name") {
          throw "Start production in a fresh shell without an inherited $name."
        }
      }
      $env:NEUROROUTE_MODE = 'production'
      try {
        uv run --locked --extra nli --env-file .env.production python -m backend.app.main
      } finally {
        Remove-Item Env:NEUROROUTE_MODE -ErrorAction SilentlyContinue
      }
    }
    'frontend' {
      Set-Location frontend
      if (-not $env:STUDIO_SESSION_KEY) { throw 'Inject a private STUDIO_SESSION_KEY in this shell.' }
      $env:STUDIO_MODE = 'production'
      npm.cmd run start -- --hostname localhost
    }
    'health' {
      Invoke-RestMethod http://127.0.0.1:8000/healthz -TimeoutSec 6
      Invoke-RestMethod http://127.0.0.1:8000/readyz -TimeoutSec 6
      (Invoke-WebRequest http://localhost:3000/ -UseBasicParsing -TimeoutSec 6).StatusCode
    }
  }
  if ($LASTEXITCODE) { exit $LASTEXITCODE }
} finally {
  Pop-Location
}
