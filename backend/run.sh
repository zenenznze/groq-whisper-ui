#!/bin/sh
set -e

cd /app

echo "Installing system dependencies..."
# Try to install ffmpeg if possible (Alpine/Debian detection)
if command -v apk > /dev/null; then
    echo "Detected Alpine Linux"
    sed -i 's/dl-cdn.alpinelinux.org/mirrors.aliyun.com/g' /etc/apk/repositories
    apk update
    apk add --no-cache ffmpeg
elif command -v apt-get > /dev/null; then
    echo "Detected Debian/Ubuntu"
    # Backup sources
    cp /etc/apt/sources.list /etc/apt/sources.list.bak
    # Simple replace might be risky without knowing exact release, but usually safe for standard images
    sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list
    sed -i 's/security.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list
    apt-get update
    apt-get install -y ffmpeg
fi

echo "Installing Python dependencies..."
# Use Aliyun mirror which is generally more stable and trusted
# Add --break-system-packages for newer Python environments
pip install -r requirements.txt \
    -i https://mirrors.aliyun.com/pypi/simple/ \
    --trusted-host mirrors.aliyun.com \
    --no-cache-dir \
    --break-system-packages

echo "Starting Application..."
python main.py
