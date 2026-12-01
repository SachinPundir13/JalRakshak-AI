# Creates a SEPARATE venv for the detection experiment. Does not touch the app/backend environment.
# Run from the repository root:  powershell -ExecutionPolicy Bypass -File scripts\setup_detection_env.ps1
$ErrorActionPreference = "Stop"
$venv = "backend\.venv-detection"

Write-Host "Installed Pythons:"; py -0p
py -3.12 --version
if ($LASTEXITCODE -ne 0) {
  Write-Host "Python 3.12 not found. Install it from python.org (keep your 3.14 as is), then re-run."; exit 1
}
if (Test-Path $venv) { Write-Host "$venv already exists - reusing."} else { py -3.12 -m venv $venv }
$py = "$venv\Scripts\python.exe"
& $py -m pip install --upgrade pip

nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
$ok = $false
foreach ($tag in "cu126", "cu128", "cu130") {
  Write-Host "Trying PyTorch CUDA build $tag ..."
  & $py -m pip install torch torchvision --index-url "https://download.pytorch.org/whl/$tag"
  if ($LASTEXITCODE -ne 0) { continue }
  & $py -c "import torch,sys; ok=torch.cuda.is_available() and (torch.ones(1,device='cuda')+1).item()==2; print(torch.__version__, torch.version.cuda, ok); sys.exit(0 if ok else 1)"
  if ($LASTEXITCODE -eq 0) { $ok = $true; break }
}
if (-not $ok) {
  Write-Host "No CUDA build worked (driver too old or no wheel). Update the NVIDIA driver or pick a build at https://pytorch.org/get-started/locally/ . Stopping before installing ultralytics."; exit 1
}
& $py -m pip install -r backend\requirements-detection.txt
& $py -c "import torch, ultralytics; print('torch', torch.__version__, '| ultralytics', ultralytics.__version__, '| GPU', torch.cuda.get_device_name(0))"
Write-Host "Detection environment ready: $venv"
