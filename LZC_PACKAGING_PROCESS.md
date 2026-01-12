# LZC Packaging Process Documentation

## 1. Task Overview
**Goal**: Package the Groq Whisper UI application (FastAPI backend + Next.js frontend) into an LZC `.lpk` package for deployment on LazyCat Microservice architecture.

**Outcome**: Successfully generated `zen.xyz.lzc.stt-ui-v0.1.0.lpk` (approx. 221MB).

## 2. Process Summary

### Step 1: Frontend Preparation
Modified `batch-video-transcription-ui-2/next.config.mjs` to enable static export mode. This is crucial for LZC apps where the frontend is often served as static files.

```javascript
/** @type {import('next').NextConfig} */
const nextConfig = {
  typescript: {
    ignoreBuildErrors: true,
  },
  images: {
    unoptimized: true,
  },
  output: 'export', // Added this line
}

export default nextConfig
```

### Step 2: Backend Runtime Script
Created `backend/run.sh` to handle dependencies and startup inside the container. Optimized for network stability and system dependencies.

```bash
#!/bin/sh
set -e

cd /app

echo "Installing system dependencies..."
# Detect OS and install FFmpeg (required for audio processing)
if command -v apk > /dev/null; then
    echo "Detected Alpine Linux"
    sed -i 's/dl-cdn.alpinelinux.org/mirrors.aliyun.com/g' /etc/apk/repositories
    apk update
    apk add --no-cache ffmpeg
elif command -v apt-get > /dev/null; then
    echo "Detected Debian/Ubuntu"
    sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list
    sed -i 's/security.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list
    apt-get update
    apt-get install -y ffmpeg
fi

echo "Installing Python dependencies..."
# Use Aliyun mirror with trusted host configuration to prevent SSL errors
# Add --break-system-packages for compatibility with managed Python environments
pip install -r requirements.txt \
    -i https://mirrors.aliyun.com/pypi/simple/ \
    --trusted-host mirrors.aliyun.com \
    --no-cache-dir \
    --break-system-packages

echo "Starting Application..."
python main.py
```

### Step 3: Build Orchestration
Created a root-level `build.sh` to automate the build process:
1. Builds the Next.js frontend (with npm 镜像加速)。
2. Organizes output into a `dist/` directory structure expected by LZC (`dist/web` and `dist/backend`).

```bash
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
```

### Step 4: LZC Configuration
Configured `lzc-build.yml` and `manifest.yaml` to define the package metadata and routing logic.

**Key Configs in `manifest.yaml`**:
- **Routes**:
  - `/`: Served statically from `file:///lzcapp/pkg/content/web`
  - `/api/`: Proxied to the backend service `http://backend...:8000`
- **Services**:
  - Defined a `backend` service using a Python base image.
  - Mounted persistent storage at `/lzcapp/var/data`.

**补充配置（开发环境）**：
- `lzc-build.yml` 增加 `setupscript`，统一 npm 与 pip 镜像：
  - `npm_config_registry=https://registry.npmmirror.com`
  - `PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/`

### Step 5: Build Execution
Ran the standard LZC build command:
```bash
lzc-cli project build
```

## 3. Reusable Assets & Templates

### Universal Build Script (`build.sh`)
This script pattern is reusable for any LZC project with a `Frontend + Backend` structure.
- **Frontend**: Standard `npm install && npm run build` -> `dist/web`.
- **Backend**: Direct copy to `dist/backend`.

### Backend Entrypoint (`backend/run.sh`)
Standardizes the Python environment setup inside the container.
- Ensures `requirements.txt` is installed on boot (or you can pre-install in a custom image).
- Handles working directory switching.

### Static Export Config
The `output: 'export'` change in Next.js is a universal requirement for serving Next.js apps via file protocols or basic static servers in LZC without a Node.js runtime for the frontend.

## 4. Important Notes & Troubleshooting

- **FFmpeg Dependency**: The backend relies on `ffmpeg` and `ffprobe`.
  - 运行时通过 `backend/run.sh` 自动安装 `ffmpeg`（Alpine/Debian 自适应）。
  - `backend/transcriber.py` 优先使用系统 `ffmpeg`，避免 `/app/bin/ffmpeg.exe` 无执行权限导致的 `PermissionError`。
- **API 路由**: 前端 API 基址必须使用 `"/api"`，否则会请求用户本机 `localhost:8000`。
  - 修改文件：`batch-video-transcription-ui-2/lib/api.ts`。
- **前端 Toast 提示**: 若转录失败无提示，需要在 `app/layout.tsx` 中挂载 `Toaster`。
- **错误返回解析**: 当后端返回非 JSON 错误时，前端需回退到 `statusText`，避免静默失败。
- **数据持久化**: 输出目录调整为 `uploads/outputs`，确保落盘在 `/lzcapp/var/data` 挂载目录中。
- **API Key 处理**: 未配置 `ELEVENLABS_API_KEY` 且未填写 Key 时，后端会返回 400；前端应显示明确错误提示。
- **Icon Requirement**: LZC requires a 1:1 ratio PNG icon. We used `apple-icon.png` as a fallback.
- **Network Optimization**: `pip` 使用阿里云镜像并设置 `--trusted-host`，避免 SSL 错误；`npm` 使用 `npmmirror`。

## 5. Post-Deploy Debug Timeline (Summary)

1. **安装依赖失败（SSL）**：切换 pip 源为阿里云镜像并添加 `--trusted-host`。
2. **上传无响应**：前端 API 地址由 `localhost:8000` 修正为 `"/api"`。
3. **转录无反馈**：前端错误解析兜底 + 挂载 `Toaster`。
4. **转录权限错误**：系统 `ffmpeg` 优先，避免使用 `/app/bin/ffmpeg.exe`。
5. **结果不可持久化**：输出路径改为 `uploads/outputs` 以匹配 LZC 数据卷。
