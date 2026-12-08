# Create a dev Terraform plan for cost review without initializing the S3 backend.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$terraform = Join-Path $env:USERPROFILE 'Downloads\terraform_1.17.2_windows_amd64\terraform.exe'
if (-not (Test-Path -LiteralPath $terraform -PathType Leaf)) {
    throw "Terraform executable not found: $terraform"
}

$sourceRoot = Join-Path $repoRoot 'infra\terraform'
$workRoot = Join-Path $env:TEMP ("clos-cost-plan-" + [guid]::NewGuid().ToString('N'))
$stagedRoot = Join-Path $workRoot 'infra\terraform'
$stagedDev = Join-Path $stagedRoot 'envs\dev'
New-Item -ItemType Directory -Path $stagedDev -Force | Out-Null

Copy-Item -LiteralPath (Join-Path $sourceRoot 'modules') -Destination $stagedRoot -Recurse
$sourceDev = Join-Path $sourceRoot 'envs\dev'
Get-ChildItem -LiteralPath $sourceDev -Filter '*.tf' -File |
    Where-Object { $_.Name -ne 'backend.tf' } |
    ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $stagedDev }
Copy-Item -LiteralPath (Join-Path $sourceDev '.terraform.lock.hcl') -Destination $stagedDev

& $terraform "-chdir=$stagedDev" init -input=false -backend=false -lockfile=readonly -no-color
if ($LASTEXITCODE -ne 0) { throw "Terraform init failed with exit code $LASTEXITCODE" }

$planPath = Join-Path $workRoot 'clos-dev.tfplan'
& $terraform "-chdir=$stagedDev" plan -input=false -refresh=false -lock=false -no-color `
    '-var=aws_region=eu-north-1' '-var=owner=emma' '-var=cost_center=portfolio' `
    "-out=$planPath"
if ($LASTEXITCODE -ne 0) { throw "Terraform plan failed with exit code $LASTEXITCODE" }

$planJson = & $terraform "-chdir=$stagedDev" show -json $planPath
if ($LASTEXITCODE -ne 0) { throw "Terraform show failed with exit code $LASTEXITCODE" }
$jsonPath = Join-Path $workRoot 'clos-dev.tfplan.json'
$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($jsonPath, ($planJson -join "`n"), $utf8)
Write-Output "Plan JSON for Infracost: $jsonPath"
Write-Output 'Keep this plan and JSON private; they can contain sensitive values.'
