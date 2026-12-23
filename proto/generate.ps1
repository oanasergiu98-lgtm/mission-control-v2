$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$OutDir = Join-Path $Root "orchestrator\generated"
$ProtoFile = Join-Path $PSScriptRoot "mission_control.proto"

if (-not (Test-Path $Python)) {
    throw "Virtualenv Python not found at $Python. Run setup first."
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

& $Python -m grpc_tools.protoc `
    -I $PSScriptRoot `
    --python_out=$OutDir `
    --grpc_python_out=$OutDir `
    $ProtoFile

if ($LASTEXITCODE -ne 0) {
    throw "protoc failed with exit code $LASTEXITCODE"
}

$InitFile = Join-Path $OutDir "__init__.py"
Set-Content -Path $InitFile -Value '"""Generated gRPC/Protobuf stubs for Mission Control v2."""' -Encoding UTF8

$GrpcFile = Join-Path $OutDir "mission_control_pb2_grpc.py"
$Content = Get-Content -Path $GrpcFile -Raw -Encoding UTF8
$Patched = $Content -replace '(?m)^import mission_control_pb2 as mission__control__pb2$', 'from orchestrator.generated import mission_control_pb2 as mission__control__pb2'
Set-Content -Path $GrpcFile -Value $Patched -Encoding UTF8 -NoNewline

Write-Host "Generated Python gRPC stubs in $OutDir"
