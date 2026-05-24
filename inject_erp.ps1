param(
    [Parameter(Mandatory=$true)]
    [string]$ErpPath,

    [Parameter(Mandatory=$true)]
    [string]$XmlPath,

    [Parameter(Mandatory=$true)]
    [string]$OutputPath
)

# Locate EgoEngineLibrary.dll (relative to script location)
$dllPath = Join-Path $PSScriptRoot "Tools\EgoERPArchiver\Ego Erp Archiver\EgoEngineLibrary.dll"
if (-not (Test-Path $dllPath)) {
    $dllPath = Join-Path $PSScriptRoot "EgoEngineLibrary.dll"
}
if (-not (Test-Path $dllPath)) {
    Write-Error "Cannot find EgoEngineLibrary.dll. Expected at: $dllPath"
    exit 1
}

# Load EgoEngineLibrary (ReflectionTypeLoadException for deps is benign)
$origErrorPref = $ErrorActionPreference
$ErrorActionPreference = "SilentlyContinue"
Add-Type -Path $dllPath
$ErrorActionPreference = $origErrorPref

# Quick verification that core types are available
if (-not ([System.AppDomain]::CurrentDomain.GetAssemblies() | Where-Object { $_.Location -eq $dllPath })) {
    Write-Error "EgoEngineLibrary assembly did not load"
    exit 1
}

$ErrorActionPreference = "Stop"

# 1. Read original ERP
$fs = [System.IO.File]::OpenRead($ErpPath)
$erp = New-Object EgoEngineLibrary.Archive.Erp.ErpFile
$erp.Read($fs)
$fs.Close()

# 2. Find VTF resource
$vtfRes = $null
foreach ($res in $erp.Resources) {
    if ($res.Identifier -like '*.vtf' -and $res.ResourceType -eq 'VTF') {
        $vtfRes = $res
        break
    }
}

if (-not $vtfRes) {
    Write-Error "No VTF resource found in ERP: $ErpPath"
    exit 1
}

# 3. Read original VTF binary data (decompressed)
$origData = $vtfRes.Fragments[0].GetDataArray($true)

# 4. Load original binary VTF as XmlFile (preserve full structure)
$ms = New-Object System.IO.MemoryStream
$ms.Write($origData, 0, $origData.Length)
$ms.Seek(0, [System.IO.SeekOrigin]::Begin)
$xmlFile = New-Object EgoEngineLibrary.Xml.XmlFile($ms)
$ms.Close()

# 5. Load modified XML text
$textXml = New-Object System.Xml.XmlDocument
$textXml.PreserveWhitespace = $true
$textXml.Load($XmlPath)

# 6. Import modified DOM nodes into original XmlFile structure
$root = $xmlFile.Document.DocumentElement
$root.RemoveAll()
foreach ($child in $textXml.DocumentElement.ChildNodes) {
    if ($child.NodeType -eq [System.Xml.XmlNodeType]::Element) {
        $imported = $xmlFile.Document.ImportNode($child, $true)
        $root.AppendChild($imported)
    }
}

# 7. Write back as binary VTF (BxmlLittle)
$outMs = New-Object System.IO.MemoryStream
$xmlFile.Write($outMs, [EgoEngineLibrary.Xml.XmlType]::BxmlLittle)
$modifiedData = $outMs.ToArray()
$outMs.Close()

# 8. Inject modified data directly via ErpFragment.SetData() (bypass ImportResource)
$vtfRes.Fragments[0].SetData($modifiedData)

# 9. Write output ERP
$outDir = Split-Path $OutputPath -Parent
if (-not (Test-Path $outDir)) {
    New-Item -ItemType Directory -Force -Path $outDir | Out-Null
}

$outFs = [System.IO.File]::Create($OutputPath)
$erp.Write($outFs)
$outFs.Close()

Write-Host ("[OK] " + (Split-Path $OutputPath -Leaf) + " injected")
