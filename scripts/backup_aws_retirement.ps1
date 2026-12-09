# Back up the owner-authorized CLOS AWS dev/bootstrap state before teardown.
# The resulting archive is encrypted with Windows DPAPI for this Windows user.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
Add-Type -AssemblyName System.IO.Compression.FileSystem

$account = '151620905426'
$region = 'eu-north-1'
$aws = 'C:\Users\EMMA\AppData\Local\Programs\Amazon\AWSCLIV2\aws.exe'
$stateBucket = "clos-tfstate-$account-$region"
$auditBucket = "clos-cloudtrail-$account-$region"
$identity = & $aws sts get-caller-identity --query Account --output text --no-cli-pager --region $region
if ($LASTEXITCODE -ne 0 -or $identity.Trim() -ne $account) {
    throw 'AWS account identity does not match the approved account.'
}

$suffix = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ') + '-' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
$documents = [Environment]::GetFolderPath('MyDocuments')
$backupRoot = Join-Path $documents "CLOS-AWS-retirement-$suffix"
$temporaryRoot = Join-Path $env:TEMP "clos-retirement-plaintext-$suffix"
New-Item -ItemType Directory -Path $backupRoot, $temporaryRoot -ErrorAction Stop | Out-Null

try {
    foreach ($entry in @(
        @{ Key = 'clos/bootstrap/terraform.tfstate'; File = 'bootstrap.tfstate' },
        @{ Key = 'clos/dev/terraform.tfstate'; File = 'dev.tfstate' }
    )) {
        $target = Join-Path $temporaryRoot $entry.File
        & $aws s3api get-object --bucket $stateBucket --key $entry.Key $target --no-cli-pager --region $region | Out-Null
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $target)) {
            throw "Failed to back up $($entry.Key)."
        }
    }

    $auditPath = Join-Path $temporaryRoot 'audit-logs'
    New-Item -ItemType Directory -Path $auditPath | Out-Null
    & $aws s3 sync "s3://$auditBucket" $auditPath --only-show-errors --region $region
    if ($LASTEXITCODE -ne 0) { throw 'CloudTrail audit log download failed.' }

    foreach ($entry in @(
        @{ Bucket = $stateBucket; File = 'state-object-versions.json' },
        @{ Bucket = $auditBucket; File = 'audit-object-versions.json' }
    )) {
        $json = & $aws s3api list-object-versions --bucket $entry.Bucket --output json --no-cli-pager --region $region
        if ($LASTEXITCODE -ne 0) { throw "Version inventory failed for $($entry.Bucket)." }
        [IO.File]::WriteAllText((Join-Path $temporaryRoot $entry.File), ($json -join "`n"), [Text.Encoding]::UTF8)
    }

    $auditCount = @(Get-ChildItem -LiteralPath $auditPath -Recurse -File).Count
    if ($auditCount -lt 1) { throw 'No CloudTrail audit log was downloaded.' }
    $zip = Join-Path $backupRoot 'bundle.zip'
    Compress-Archive -Path (Join-Path $temporaryRoot '*') -DestinationPath $zip -CompressionLevel Optimal
    $plain = [IO.File]::ReadAllBytes($zip)
    $sha256 = [Security.Cryptography.SHA256]::Create()
    $plainHash = [BitConverter]::ToString($sha256.ComputeHash($plain)).Replace('-', '').ToLowerInvariant()
    $encrypted = [System.Security.Cryptography.ProtectedData]::Protect(
        $plain, $null, [System.Security.Cryptography.DataProtectionScope]::CurrentUser
    )
    $encryptedPath = Join-Path $backupRoot 'bundle.zip.dpapi'
    [IO.File]::WriteAllBytes($encryptedPath, $encrypted)
    $roundTrip = [System.Security.Cryptography.ProtectedData]::Unprotect(
        [IO.File]::ReadAllBytes($encryptedPath), $null,
        [System.Security.Cryptography.DataProtectionScope]::CurrentUser
    )
    $roundTripHash = [BitConverter]::ToString($sha256.ComputeHash($roundTrip)).Replace('-', '').ToLowerInvariant()
    if ($roundTripHash -ne $plainHash) { throw 'DPAPI backup verification failed.' }
    Remove-Item -LiteralPath $zip -Force

    @"
CLOS AWS retirement backup, created $suffix
Account: $account
Region: $region
Contains: latest bootstrap/dev Terraform state, current CloudTrail audit logs, bucket version inventories.
Audit files: $auditCount
ZIP SHA-256 before encryption: $plainHash
Encrypted archive: bundle.zip.dpapi
Encryption: Windows DPAPI CurrentUser; restore requires this Windows user profile.
Keep this folder private. The Terraform state may contain sensitive configuration.
"@ | Set-Content -LiteralPath (Join-Path $backupRoot 'README.txt') -Encoding UTF8
    Write-Output "Backup verified: $backupRoot"
    Write-Output "Audit log files: $auditCount"
} finally {
    $unencryptedZip = Join-Path $backupRoot 'bundle.zip'
    if (Test-Path -LiteralPath $unencryptedZip) {
        Remove-Item -LiteralPath $unencryptedZip -Force
    }
    $resolvedTemp = [IO.Path]::GetFullPath($temporaryRoot).TrimEnd('\')
    $resolvedParent = [IO.Path]::GetFullPath($env:TEMP).TrimEnd('\') + '\'
    if (-not $resolvedTemp.StartsWith($resolvedParent, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Refusing to remove a temporary path outside TEMP.'
    }
    if (Test-Path -LiteralPath $resolvedTemp) {
        Remove-Item -LiteralPath $resolvedTemp -Recurse -Force
    }
}
