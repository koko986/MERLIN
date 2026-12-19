$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$runtime = 'src-tauri/bin/runtime'
New-Item -ItemType Directory -Force build,$runtime | Out-Null
if (!(Test-Path build/python.zip)) {
    Invoke-WebRequest 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' -OutFile build/python.zip
}
if ((Get-FileHash build/python.zip).Hash -ne '4ACBED6DD1C744B0376E3B1CF57CE906F9DC9E95E68824584C8099A63025A3C3') {
    throw 'Unexpected Python archive checksum'
}
Expand-Archive build/python.zip -DestinationPath $runtime -Force
@('python312.zip','.','packages','packages/win32','packages/win32/lib','packages/pywin32_system32') |
    Set-Content "$runtime/python312._pth" -Encoding ascii
.venv\Scripts\python.exe -m pip install --no-compile --upgrade --only-binary=:all: --target "$runtime/packages" -r requirements.txt
if ($LASTEXITCODE) { throw 'Backend dependency installation failed' }
Copy-Item backend/actions.py,backend/chat.py,backend/engine.py $runtime
.venv\Scripts\python.exe backend/bundle.py
if ($LASTEXITCODE) { throw 'Backend staging failed' }
& "src-tauri/bin/app/python.exe" -B -c "import fastapi, uvicorn, actions, chat"
if ($LASTEXITCODE) { throw 'Backend import check failed' }
.venv\Scripts\python.exe -m pip install --no-compile --upgrade --target build/merlin-deps faster-whisper==1.2.1 playwright==1.66.0 soundfile==0.14.0 onnxruntime==1.32.0
if ($LASTEXITCODE) { throw 'Recognition and playback dependencies failed' }
.venv\Scripts\python.exe -m pip install --no-compile --upgrade --target build/voice-deps misaki==0.9.4 phonemizer-fork==3.3.2 espeakng-loader==0.2.4
if ($LASTEXITCODE) { throw 'Voice dependencies failed' }
.venv\Scripts\python.exe -m pip install --no-compile --upgrade --target build/listening --no-deps vosk==0.3.45 sounddevice==0.5.3
if ($LASTEXITCODE) { throw 'Microphone dependencies failed' }
.venv\Scripts\python.exe -m pip install --no-compile --upgrade --target build/listening srt requests
if ($LASTEXITCODE) { throw 'Wake phrase dependencies failed' }
if (!(Test-Path build/wake.zip)) {
    Invoke-WebRequest https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip -OutFile build/wake.zip
}
if ((Get-FileHash build/wake.zip).Hash -ne '30F26242C4EB449F948E42CB302DD7A686CB29A3423A8367F99FF41780942498') {
    throw 'Unexpected wake model checksum'
}
Expand-Archive build/wake.zip -DestinationPath build/listening -Force
if (!(Test-Path build/llama.zip)) {
    Invoke-WebRequest https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-win-cpu-x64.zip -OutFile build/llama.zip
}
if ((Get-FileHash build/llama.zip).Hash -ne '5d91f747a77f5418ba825ec7f6b7a51c31fdbada720a51ad6ba3c3982525fbef') {
    throw 'Unexpected llama.cpp archive checksum'
}
Expand-Archive build/llama.zip -DestinationPath build/llama -Force
Invoke-WebRequest https://raw.githubusercontent.com/ggml-org/llama.cpp/b13171/LICENSE -OutFile build/llama/LICENSE-llama.cpp
.venv\Scripts\python.exe backend/extensions.py
if ($LASTEXITCODE) { throw 'Voice and browser packaging failed' }
