# Groq Whisper UI

A powerful and user-friendly web application for batch video/audio transcription using the Groq API and Whisper models. This project consists of a FastAPI backend and a Next.js frontend, offering high-performance transcription with a modern interface.

## Features

- **Batch Transcription**: Upload and process multiple audio or video files.
- **High Performance**: Leverages Groq's high-speed inference for Whisper models.
- **Customizable Options**: Adjust transcription speed, target language, and model type (`whisper-large-v3`, etc.).
- **Progress Tracking**: Real-time progress updates for each transcription task.
- **Markdown Export**: Transcripts are formatted and saved as Markdown files with metadata and timestamped segments.
- **Custom API Key Support**: Users can provide their own Groq API key for processing.

## Project Structure

```text
groq-whisper-ui/
├── backend/            # FastAPI Python backend
│   ├── main.py         # API endpoints and task management
│   ├── transcriber.py  # Groq Whisper integration logic
│   └── requirements.txt # Python dependencies
├── batch-video-transcription-ui-2/ # Next.js frontend
│   ├── app/            # Next.js App Router components
│   ├── components/     # UI components (Radix UI, Tailwind)
│   └── package.json    # Frontend dependencies and scripts
└── .env                # Root environment variables
```

## Getting Started

### Prerequisites

- Python 3.8+
- Node.js 18+
- A [Groq API Key](https://console.groq.com/)

### Backend Setup

1. Navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Create a virtual environment and activate it:
   ```bash
   python -m venv venv
   # On Windows:
   .\venv\Scripts\activate
   # On macOS/Linux:
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Configure environment variables. Create a `.env` file in the `backend/` directory:
   ```env
   GROQ_API_KEY=your_groq_api_key_here
   ```
5. Run the backend server:
   ```bash
   python main.py
   # Or using uvicorn directly:
   uvicorn main:app --host 0.0.0.0 --port 8000
   ```

### Frontend Setup

1. Navigate to the frontend directory:
   ```bash
   cd batch-video-transcription-ui-2
   ```
2. Install dependencies:
   ```bash
   npm install
   ```
3. Run the development server:
   ```bash
   npm run dev
   ```
4. Open [http://localhost:3000](http://localhost:3000) in your browser.

## Usage

1. **Upload**: Click the upload area or drag and drop your media files (MP3, MP4, WAV, etc.).
2. **Configure**: Select the desired language, transcription model, and speed. You can also provide a custom Groq API key if the server doesn't have one configured.
3. **Transcribe**: Click the "Transcribe" button to start the process.
4. **Monitor**: View the progress of each task in the task list.
5. **Download**: Once completed, click the download button to get the generated Markdown transcript.

## License

[MIT License](LICENSE)
