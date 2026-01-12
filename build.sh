#!/bin/sh
set -e

# Build Frontend
echo "Building Frontend..."
cd batch-video-transcription-ui-2
# Use Taobao mirror for faster install
npm config set registry https://registry.npmmirror.com
npm install
npm run build
cd ..

# Prepare Dist
echo "Preparing Dist..."
rm -rf dist
mkdir -p dist/web
mkdir -p dist/backend

# Copy Frontend
cp -r batch-video-transcription-ui-2/out/* dist/web/

# Copy Backend
cp -r backend/* dist/backend/

echo "Build Complete."
