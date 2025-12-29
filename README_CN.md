# Groq Whisper UI

一个功能强大且易于使用的 Web 应用程序，用于使用 Groq API 和 Whisper 模型进行批量视频/音频转录。本项目由 FastAPI 后端和 Next.js 前端组成，提供高性能转录和现代化的交互界面。

## 功能特性

- **批量转录**：上传并处理多个音频或视频文件。
- **高性能**：利用 Groq 的高速推理能力运行 Whisper 模型。
- **可自定义选项**：调整转录速度、目标语言和模型类型（如 `whisper-large-v3` 等）。
- **进度追踪**：每个转录任务的实时进度更新。
- **Markdown 导出**：转录结果以 Markdown 格式保存，包含元数据和带时间戳的分段内容。
- **支持自定义 API Key**：用户可以提供自己的 Groq API Key 进行处理。

## 项目结构

```text
groq-whisper-ui/
├── backend/            # FastAPI Python 后端
│   ├── main.py         # API 接口和任务管理
│   ├── transcriber.py  # Groq Whisper 集成逻辑
│   └── requirements.txt # Python 依赖
├── batch-video-transcription-ui-2/ # Next.js 前端
│   ├── app/            # Next.js App Router 组件
│   ├── components/     # UI 组件 (Radix UI, Tailwind)
│   └── package.json    # 前端依赖和脚本
└── .env                # 根目录环境变量
```

## 快速入门

### 前置条件

- Python 3.8+
- Node.js 18+
- [Groq API Key](https://console.groq.com/)

### 后端设置

1. 进入后端目录：
   ```bash
   cd backend
   ```
2. 创建并激活虚拟环境：
   ```bash
   python -m venv venv
   # Windows:
   .\venv\Scripts\activate
   # macOS/Linux:
   source venv/bin/activate
   ```
3. 安装依赖：
   ```bash
   pip install -r requirements.txt
   ```
4. 配置环境变量。在 `backend/` 目录下创建 `.env` 文件：
   ```env
   GROQ_API_KEY=你的_groq_api_key
   ```
5. 启动后端服务器：
   ```bash
   python main.py
   # 或者直接使用 uvicorn:
   uvicorn main:app --host 0.0.0.0 --port 8000
   ```

### 前端设置

1. 进入前端目录：
   ```bash
   cd batch-video-transcription-ui-2
   ```
2. 安装依赖：
   ```bash
   npm install
   ```
3. 启动开发服务器：
   ```bash
   npm run dev
   ```
4. 在浏览器中打开 [http://localhost:3000](http://localhost:3000)。

## 使用方法

1. **上传**：点击上传区域或直接拖放媒体文件（MP3, MP4, WAV 等）。
2. **配置**：选择所需的语言、转录模型和速度。如果服务器未配置 API Key，你也可以提供自定义的 Groq API Key。
3. **转录**：点击 "Transcribe" 按钮开始处理。
4. **监控**：在任务列表中查看每个任务的进度。
5. **下载**：完成后，点击下载按钮获取生成的 Markdown 转录文件。

## 开源协议

[MIT License](LICENSE)
