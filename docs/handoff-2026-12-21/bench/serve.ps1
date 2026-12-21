# Private Ollama server for testing only: all three cards, its own port, D: model store.
$env:OLLAMA_HOST='127.0.0.1:11499'; $env:OLLAMA_MODELS='D:\Jarvis Models\Ollama\store'
$env:OLLAMA_VULKAN='0'; Remove-Item Env:CUDA_VISIBLE_DEVICES -ErrorAction SilentlyContinue
$env:OLLAMA_CONTEXT_LENGTH='16384'; $env:OLLAMA_MAX_LOADED_MODELS='1'; $env:OLLAMA_NUM_PARALLEL='1'
$env:OLLAMA_KV_CACHE_TYPE='q8_0'; $env:OLLAMA_KEEP_ALIVE='-1'; $env:OLLAMA_NO_CLOUD='1'
$ErrorActionPreference='Continue'
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" serve *> "$PSScriptRoot\serve.log"
