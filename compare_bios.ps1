$jsonPath = "E:\projects\retrobatnew\source\emulatorlauncher\batocera-systems\Resources\batocera-systems.json"
$hfRepoFiles = @(
    "MSX.ROM",
    "MSX2.ROM",
    "MSX2EXT.ROM",
    "MSX2P.ROM",
    "MSX2PEXT.ROM",
    "MSXDOS2.ROM",
    "bios7.bin",
    "bios9.bin",
    "bios_CD_E.bin",
    "bios_CD_J.bin",
    "bios_CD_U.bin",
    "coleco.rom",
    "exec.bin",
    "firmware.bin",
    "gba_bios.bin",
    "grom.bin",
    "lynxboot.img",
    "neogeo.zip",
    "scph1001.bin",
    "scph101.bin",
    "scph5501.bin",
    "scph7001.bin"
)

# Read the JSON
$json = Get-Content -LiteralPath $jsonPath -Raw | ConvertFrom-Json

# Build results
$matched = @{}   # system key -> list of filenames
$missing = @{}   # system key -> list of { systemName, filename }

# Flatten to get all bios files per system with system name
$json.PSObject.Properties | ForEach-Object {
    $systemKey = $_.Name
    $systemObj = $_.Value
    $systemName = $systemObj.name

    if ($systemObj.biosFiles) {
        $systemObj.biosFiles | ForEach-Object {
            $fileVal = $_.file
            if ($fileVal -and $fileVal -like "bios/*") {
                # Strip "bios/" prefix
                if ($fileVal -match "^bios/(.+)$") {
                    $stripped = $matches[1]
                    # Only consider top-level bios files (no subdirectories in the stripped name)
                    if ($stripped -notmatch '[\\/]') {
                        if ($hfRepoFiles -contains $stripped) {
                            if (-not $matched.ContainsKey($systemKey)) {
                                $matched[$systemKey] = @{ systemName = $systemName; files = @() }
                            }
                            $matched[$systemKey].files += $stripped
                        } else {
                            if (-not $missing.ContainsKey($systemKey)) {
                                $missing[$systemKey] = @{ systemName = $systemName; files = @() }
                            }
                            $missing[$systemKey].files += $stripped
                        }
                    }
                }
            }
        }
    }
}

Write-Host "================================================================"
Write-Host "MATCHED FILES (present in HF repo)" -ForegroundColor Green
Write-Host "================================================================"
$matched.GetEnumerator() | Sort-Object Name | ForEach-Object {
    $entry = $_.Value
    Write-Host "`n[$($_.Name)] - $($entry.systemName)" -ForegroundColor Cyan
    $entry.files | Sort-Object | ForEach-Object { Write-Host "  $_" }
}

Write-Host "`n================================================================"
Write-Host "MISSING FILES (NOT in HF repo)" -ForegroundColor Red
Write-Host "================================================================"
$missing.GetEnumerator() | Sort-Object Name | ForEach-Object {
    $entry = $_.Value
    Write-Host "`n[$($_.Name)] - $($entry.systemName)" -ForegroundColor Yellow
    $entry.files | Sort-Object | ForEach-Object { Write-Host "  $_" }
}

# Also show a summary of all matched bios files (de-duplicated) vs missing
Write-Host "`n================================================================"
Write-Host "SUMMARY" -ForegroundColor Magenta
Write-Host "================================================================"
$allMatchedFiles = $matched.Values | ForEach-Object { $_.files } | Sort-Object -Unique
$allMissingFiles = $missing.Values | ForEach-Object { $_.files } | Sort-Object -Unique
Write-Host "`nTotal unique MATCHED files: $($allMatchedFiles.Count)" -ForegroundColor Green
$allMatchedFiles | ForEach-Object { Write-Host "  $_" }
Write-Host "`nTotal unique MISSING files: $($allMissingFiles.Count)" -ForegroundColor Red
$allMissingFiles | ForEach-Object { Write-Host "  $_" }
