# Destroy the CLOS 7-day AWS demo resources (ADR 0034).
# Safe to run after the auto-stop: a stopped instance still needs terraform destroy
# to remove the EBS volume, security group and IAM objects.
param(
    [string]$ImageTag = 'demo-0001'
)

$ErrorActionPreference = 'Stop'

$account = '151620905426'
$region = 'eu-north-1'
$aws = if (Get-Command aws -ErrorAction SilentlyContinue) { 'aws' } else { 'C:\Users\EMMA\AppData\Local\Programs\Amazon\AWSCLIV2\aws.exe' }
$repoRoot = Split-Path -Parent $PSScriptRoot

$identity = & $aws sts get-caller-identity --query Account --output text --no-cli-pager --region $region
if ($LASTEXITCODE -ne 0 -or $identity.Trim() -ne $account) {
    throw "AWS account '$identity' does not match the approved demo account $account."
}

$envDir = Join-Path $repoRoot 'infra\terraform\envs\demo'
$backend = @(
    '-backend-config=bucket=clos-tfstate-151620905426-eu-north-1'
    '-backend-config=key=clos/demo/terraform.tfstate'
    "-backend-config=region=$region"
)
& terraform -chdir=$envDir init -input=false @backend
if ($LASTEXITCODE -ne 0) { throw 'terraform init failed.' }

# Confirm state still holds demo resources before destroying anything.
& terraform -chdir=$envDir state list
$confirm = Read-Host 'Destroy ALL resources in the demo state? This cannot be undone (type: destroy-demo)'
if ($confirm -ne 'destroy-demo') { Write-Host 'Aborted.'; exit 1 }

& terraform -chdir=$envDir destroy -input=false `
    -var="aws_region=$region" `
    -var='owner=emma' `
    -var='cost_center=portfolio' `
    -var="image_tag=$ImageTag"
if ($LASTEXITCODE -ne 0) { throw 'terraform destroy failed.' }

Write-Host 'Demo resources destroyed. ECR images remain for reuse; delete the clos-dev repos only when retiring the whole dev foundation.'
