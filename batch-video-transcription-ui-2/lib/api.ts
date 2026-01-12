const API_BASE = "/api"

export interface Task {
  id: string
  filename: string
  status: "pending" | "processing" | "completed" | "error"
  progress: number
  message: string
  result_path?: string
  error?: string
}

export async function uploadFile(file: File): Promise<{ file_id: string; filename: string }> {
  const formData = new FormData()
  formData.append("file", file)

  const res = await fetch(`${API_BASE}/upload`, {
    method: "POST",
    body: formData,
  })

  if (!res.ok) {
    throw new Error("Upload failed")
  }

  return res.json()
}

export async function startTranscription(
  fileId: string,
  config: { speed: number; language: string; model: string; apiKey?: string },
) {
  const res = await fetch(`${API_BASE}/transcribe`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      file_id: fileId,
      api_key: config.apiKey,
      speed: config.speed,
      language: config.language,
      model: config.model,
    }),
  })

  if (!res.ok) {
    let errorMessage = "Transcription start failed";
    try {
      const err = await res.json()
      errorMessage = err.detail || errorMessage
    } catch (e) {
      // If parsing fails, use the status text
      errorMessage = res.statusText || errorMessage
    }
    throw new Error(errorMessage)
  }
  return res.json()
}

export async function getTasks(): Promise<Task[]> {
  const res = await fetch(`${API_BASE}/tasks`)
  if (!res.ok) {
    throw new Error("Failed to fetch tasks")
  }
  return res.json()
}

export async function deleteTask(fileId: string) {
  await fetch(`${API_BASE}/tasks/${fileId}`, {
    method: "DELETE",
  })
}

export function getDownloadUrl(filename: string) {
  return `${API_BASE}/download/${filename}`
}
