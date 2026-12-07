param(
  [string]$ExePath = "C:\Users\woe1\.gemini\antigravity\scratch\VeloxCore_v2.1.exe",
  [string]$SetupPath = "C:\Users\woe1\.gemini\antigravity\scratch\VeloxCore_v2.1_Setup.exe",
  [string]$Subject = "CN=VeloxCore PRO (Khalid-Alanzi)"
)
$cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Where-Object { $_.Subject -eq $Subject } | Select-Object -First 1
if (-not $cert) { throw "Signing certificate not found: $Subject" }
foreach ($f in @($ExePath, $SetupPath)) {
  if (Test-Path $f) {
    $s = Set-AuthenticodeSignature -FilePath $f -Certificate $cert -HashAlgorithm SHA256 -TimestampServer "http://timestamp.digicert.com"
    Write-Output "$f -> $($s.Status)"
  }
}
