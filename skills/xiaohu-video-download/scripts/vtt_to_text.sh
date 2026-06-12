#!/bin/bash
# VTT/SRT 字幕清洗指令碼
# 去除時間戳、序號、空行，輸出純文本（每行一句）

INPUT="$1"

if [ -z "$INPUT" ]; then
  echo "用法: $0 <字幕檔案>"
  exit 1
fi

grep -v '^WEBVTT' "$INPUT" | grep -v 'NOTE' | grep -v '^[0-9]*$' | grep -v -e '-->' | grep -v '^STYLE' | grep -v '^Kind:' | grep -v '^Language:' | grep -v '^\s*$' | sed 's/^[[:space:]]*//' | sed '/^[[:space:]]*$/d'
