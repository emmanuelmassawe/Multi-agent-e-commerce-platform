# Build, push and apply the bounded CLOS 7-day AWS demo (ADR 0034).
# Prerequisites: Docker daemon running, AWS CLI logged in to account
# 151620905426, Terraform 1.17.2 on PATH. Run from the repository root.
$ErrorActionPreference = 'Stop'

$account = '151620905426'
$region = 'eu-north-1'
$aws = if (Get-Command aws -ErrorAction SilentlyContinue) { 'aws' } else { 'C:\Users\EMMA\AppData\Local\Programs\Amazon\AWSCLIV2\aws.exe' }
$repoRoot = Split-Path -Parent $PSScriptRoot

$identity = & $aws sts get-caller-identity --query Account --output text --no-cli-pager --region $region
if ($LASTEXITCODE -ne 0 -or $identity.Trim() -ne $account) {
    throw "AWS account '$identity' does not match the approved demo account $account."
}

& docker info --format '{{.ServerVersion}}' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Docker daemon is not running.' }

$tag = 'demo-' + [DateTime]::UtcNow.ToString('yyyyMMddHHmmss')
Write-Host "Image tag: $tag"

$registry = "$account.dkr.ecr.$region.amazonaws.com"
$login = & $aws ecr get-login-password --region $region --no-cli-pager
if ($LASTEXITCODE -ne 0) { throw 'ECR login password retrieval failed.' }
$login | & docker login --username AWS --password-stdin $registry
if ($LASTEXITCODE -ne 0) { throw 'ECR docker login failed.' }

Write-Host 'Building api image...'
& docker build --tag "clos-demo-api:$tag" $repoRoot
if ($LASTEXITCODE -ne 0) { throw 'api image build failed.' }
& docker tag "clos-demo-api:$tag" "$registry/clos-dev/api:$tag"
& docker push "$registry/clos-dev/api:$tag"
if ($LASTEXITCODE -ne 0) { throw 'api image push failed.' }

Write-Host 'Building web image...'
& docker build --tag "clos-demo-web:$tag" (Join-Path $repoRoot 'apps\web')
if ($LASTEXITCODE -ne 0) { throw 'web image build failed.' }
& docker tag "clos-demo-web:$tag" "$registry/clos-dev/web:$tag"
& docker push "$registry/clos-dev/web:$tag"
if ($LASTEXITCODE -ne 0) { throw 'web image push failed.' }

$envDir = Join-Path $repoRoot 'infra\terraform\envs\demo'
$backend = @(
    '-backend-config=bucket=clos-tfstate-151620905426-eu-north-1'
    '-backend-config=key=clos/demo/terraform.tfstate'
    "-backend-config=region=$region"
)
& terraform -chdir=$envDir init -input=false @backend
if ($LASTEXITCODE -ne 0) { throw 'terraform init failed.' }

$planPath = Join-Path $env:TEMP "clos-demo-$tag.tfplan"
& terraform -chdir=$envDir plan -input=false -lock=false -out=$planPath `
    -var="aws_region=$region" `
    -var='owner=emma' `
    -var='cost_center=portfolio' `
    -var="image_tag=$tag"
if ($LASTEXITCODE -ne 0) { throw 'terraform plan failed.' }

Write-Host 'Optional cost review: infracost scan <plan>.json (see docs/runbooks/aws-7day-demo.md).'
$apply = Read-Host "Apply the reviewed 7-day demo plan? (y/N)"
if ($apply -ne 'y' -and $apply -ne 'Y') { Write-Host 'Aborted; plan kept at ' + $planPath; exit 0 }

& terraform -chdir=$envDir apply -input=false $planPath
if ($LASTEXITCODE -ne 0) { throw 'terraform apply failed.' }

& terraform -chdir=$envDir output
Write-Host ''
Write-Host 'Demo is booting. Stack start takes ~3-6 minutes.'
Write-Host 'Fetch credentials after boot: aws ssm send-command --document-name AWS-RunShellScript --parameters commands=["sudo cat /var/lib/clos-demo/demo-credentials.txt"] --target <instance-id>'
Write-Host 'Remember: the instance auto-stops after 7 days; run scripts\destroy_7day_demo.ps1 to remove everything.'
