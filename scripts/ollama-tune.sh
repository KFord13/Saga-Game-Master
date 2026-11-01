#!/usr/bin/env bash
# Turns on Ollama's flash attention and a q8_0 KV cache. The KV cache is the memory the context
# uses; q8_0 needs about half of the default, which lets a 12k context fit on an 8 GB GPU.
# Undo with:  sudo rm /etc/systemd/system/ollama.service.d/sgm.conf && sudo systemctl daemon-reload && sudo systemctl restart ollama
set -e
DROPIN=/etc/systemd/system/ollama.service.d/sgm.conf
echo "This writes $DROPIN and restarts Ollama (it asks for your password)."
sudo mkdir -p "$(dirname "$DROPIN")"
printf '[Service]\nEnvironment="OLLAMA_FLASH_ATTENTION=1"\nEnvironment="OLLAMA_KV_CACHE_TYPE=q8_0"\n' | sudo tee "$DROPIN" >/dev/null
sudo systemctl daemon-reload
sudo systemctl restart ollama
echo "Done. Ollama now runs with:"
systemctl show ollama --property=Environment | tr ' ' '\n' | grep -E 'FLASH|KV_CACHE' || true
echo "Start sgm, play a turn, then check  ollama ps  (PROCESSOR should be mostly or fully GPU)."
