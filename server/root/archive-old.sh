#!/bin/bash
set -u
APPLY=0
[ "${1:-}" = "--apply" ] && APPLY=1
DIRS="/root/llm-fallback /root/video-fallback /root/ai-fallback-app /docker/llmfallback /opt/elevate-proxy"
ARC=/root/archive
mkdir -p "$ARC"
chmod 700 "$ARC"
for d in $DIRS; do
  [ -d "$d" ] || { echo "skip (missing): $d"; continue; }
  busy=""
  for p in /proc/[0-9]*; do
    c=$(readlink "$p/cwd" 2>/dev/null)
    e=$(readlink "$p/exe" 2>/dev/null)
    case "$c" in "$d"|"$d"/*) busy="$busy ${p#/proc/}";; esac
    case "$e" in "$d"/*) busy="$busy ${p#/proc/}";; esac
  done
  if [ -n "$busy" ]; then
    echo "IN USE, leaving alone: $d (pids:$busy)"
    continue
  fi
  name=$(echo "$d" | tr '/' '_' | sed 's/^_//')
  out="$ARC/$name-$(date +%Y%m%d).tar.gz"
  if [ $APPLY -eq 0 ]; then
    echo "would archive: $d -> $out"
    continue
  fi
  tar -czf "$out" -C / "${d#/}" && tar -tzf "$out" > /dev/null && rm -rf "$d" && echo "archived: $d -> $out"
done
