"use client"

import type React from "react"
import { useState, useEffect, useCallback } from "react"
import { Upload, Settings2, FileAudio, X, Loader2, CheckCircle2, AlertCircle, Wand2, Download } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Badge } from "@/components/ui/badge"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Slider } from "@/components/ui/slider"
import { useToast } from "@/hooks/use-toast"
import { uploadFile, startTranscription, getTasks, deleteTask, getDownloadUrl, type Task } from "@/lib/api"

interface TranscriptionConfig {
  speed: number
  language: string
  model: string
  maxUploadMB: number
  chunkSec: number
  overlapSec: number
}

const SUPPORTED_FORMATS = [".flac", ".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".ogg", ".wav", ".webm"]

export default function AudioTranscriptionPage() {
  const { toast } = useToast()
  const [tasks, setTasks] = useState<Task[]>([])
  const [isDragging, setIsDragging] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  // Config state mostly for display/sending to API. 
  // Note: maxUploadMB/chunkSec are backend configs but we keep them here for display or future use.
  const [config, setConfig] = useState<TranscriptionConfig>({
    speed: 1.0,
    language: "zh",
    model: "scribe_v2",
    maxUploadMB: 1024.0,
    chunkSec: 600,
    overlapSec: 10,
  })
  const [apiKey, setApiKey] = useState("")

  // Load API Key from localStorage
  useEffect(() => {
    const savedKey = localStorage.getItem("elevenlabs_api_key")
    if (savedKey) {
      setApiKey(savedKey)
    }
  }, [])

  // Save API Key to localStorage with feedback
  useEffect(() => {
    if (apiKey) {
      localStorage.setItem("elevenlabs_api_key", apiKey)
      // Visual feedback could be added here, but automatic saving is usually enough if stated.
      // We will add a manual "Save" action or just rely on this.
      // User wanted feedback, let's add a small toast on *change* after delay? No, too noisy.
      // Let's add an explicit "Save" or just a text saying "Auto-saved" in the UI.
    } else {
      localStorage.removeItem("elevenlabs_api_key")
    }
  }, [apiKey])

  const refreshTasks = useCallback(async () => {
    try {
      const data = await getTasks()
      setTasks(data)
    } catch (error) {
      console.error("Failed to fetch tasks", error)
    }
  }, [])

  // Initial load
  useEffect(() => {
    refreshTasks()
  }, [refreshTasks])

  // Polling
  useEffect(() => {
    const hasActiveTasks = tasks.some(t => t.status === "pending" || t.status === "processing")
    if (!hasActiveTasks) return

    const interval = setInterval(refreshTasks, 2000)
    return () => clearInterval(interval)
  }, [tasks, refreshTasks])

  const handleFileInput = async (inputFiles: FileList | null) => {
    if (!inputFiles) return

    const validFiles = Array.from(inputFiles).filter((file) => {
      const ext = "." + file.name.split(".").pop()?.toLowerCase()
      return SUPPORTED_FORMATS.includes(ext)
    })

    for (const file of validFiles) {
      try {
        await uploadFile(file)
        toast({
          title: "上传成功",
          description: `${file.name} 已添加到队列`,
        })
      } catch (e) {
        toast({
          title: "上传失败",
          description: `${file.name}: ${e}`,
          variant: "destructive"
        })
      }
    }
    refreshTasks()
  }

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(true)
  }

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)
  }

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)
    await handleFileInput(e.dataTransfer.files)
  }

  const removeTask = async (id: string) => {
    await deleteTask(id)
    refreshTasks()
  }

  const handleStartTranscription = async () => {
    const pendingTasks = tasks.filter(t => t.status === "pending")
      for (const task of pendingTasks) {
        try {
          await startTranscription(task.id, {
            speed: config.speed,
            language: config.language,
            model: config.model,
            apiKey: apiKey || "",
          })
          
          toast({
            title: "任务已开始",
            description: `正在处理 ${task.filename}`,
          })
        } catch (e: any) {
          console.error("Transcription start error:", e)
          toast({
            title: "无法开始任务",
            description: e.message || `${task.filename}: 未知错误`,
            variant: "destructive"
          })
        }
      }
    refreshTasks()
  }

  const formatFileSize = (bytes: number) => {
    // We don't have file size in Task object currently, 
    // but we could add it to backend if needed. For now omit or mock.
    return ""
  }

  const getStatusIcon = (status: Task["status"]) => {
    switch (status) {
      case "processing":
        return <Loader2 className="h-5 w-5 animate-spin text-primary" />
      case "completed":
        return <CheckCircle2 className="h-5 w-5 text-emerald-400" />
      case "error":
        return <AlertCircle className="h-5 w-5 text-destructive" />
      default:
        return <FileAudio className="h-5 w-5 text-muted-foreground" />
    }
  }

  const completedCount = tasks.filter((f) => f.status === "completed").length
  const processingCount = tasks.filter((f) => f.status === "processing").length
  const pendingCount = tasks.filter((f) => f.status === "pending").length
  const isProcessing = processingCount > 0

  return (
    <div className="min-h-screen bg-background">
      {/* Header */}
      <div className="border-b border-border bg-card/50 backdrop-blur-sm">
        <div className="mx-auto max-w-7xl px-4 py-6 md:px-8">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="rounded-lg bg-primary/10 p-2">
                <Wand2 className="h-6 w-6 text-primary" />
              </div>
              <div>
                <h1 className="text-2xl font-bold text-balance">AI 音频转录工具</h1>
                <p className="text-sm text-muted-foreground">基于 ElevenLabs Scribe v2 的批量音频转文字服务</p>
              </div>
            </div>
            <Button
              variant={showSettings ? "secondary" : "outline"}
              size="sm"
              onClick={() => setShowSettings(!showSettings)}
            >
              <Settings2 className="mr-2 h-4 w-4" />
              配置
            </Button>
          </div>
        </div>
      </div>

      <div className="mx-auto max-w-7xl px-4 py-8 md:px-8">
        <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
          {/* Main Content */}
          <div className="space-y-6">
            {/* Upload Area */}
            <Card className="overflow-hidden border-border bg-card/50 backdrop-blur-sm">
              <div
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onDrop={handleDrop}
                className={`relative border-2 border-dashed p-12 text-center transition-all ${isDragging
                  ? "border-primary bg-primary/10"
                  : "border-border hover:border-primary/50 hover:bg-accent/30"
                  }`}
              >
                <div className="mx-auto flex max-w-md flex-col items-center gap-4">
                  <div className="rounded-xl bg-primary/10 p-4 ring-1 ring-primary/20">
                    <Upload className="h-8 w-8 text-primary" />
                  </div>

                  <div className="space-y-2">
                    <p className="text-lg font-semibold">拖拽音频文件到此处</p>
                    <p className="text-sm text-muted-foreground">支持批量上传，自动处理</p>
                  </div>

                  <Button asChild size="lg" className="min-w-40">
                    <label className="cursor-pointer">
                      <Upload className="mr-2 h-4 w-4" />
                      选择文件
                      <input
                        type="file"
                        multiple
                        accept={SUPPORTED_FORMATS.join(",")}
                        className="hidden"
                        onChange={(e) => handleFileInput(e.target.files)}
                      />
                    </label>
                  </Button>

                  <div className="flex flex-wrap items-center justify-center gap-2">
                    {SUPPORTED_FORMATS.slice(0, 6).map((format) => (
                      <Badge key={format} variant="secondary" className="text-xs">
                        {format}
                      </Badge>
                    ))}
                    <Badge variant="secondary" className="text-xs">
                      +{SUPPORTED_FORMATS.length - 6} 更多
                    </Badge>
                  </div>
                </div>
              </div>
            </Card>

            {/* File List */}
            {tasks.length > 0 && (
              <Card className="border-border bg-card/50 p-6 backdrop-blur-sm">
                <div className="mb-6 flex items-center justify-between">
                  <div>
                    <h2 className="text-xl font-semibold">处理队列</h2>
                    <p className="text-sm text-muted-foreground">
                      {tasks.length} 个文件 · {completedCount} 已完成
                    </p>
                  </div>
                  <div className="flex gap-2">
                    {/* 
                    {completedCount > 0 && (
                      <Button variant="outline" size="sm">
                        <Download className="mr-2 h-4 w-4" />
                        下载全部
                      </Button>
                    )} 
                    */}
                    <Button onClick={handleStartTranscription} disabled={pendingCount === 0} size="sm">
                      {isProcessing ? (
                        <>
                          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                          处理中...
                        </>
                      ) : (
                        <>
                          <Wand2 className="mr-2 h-4 w-4" />
                          开始转录 ({pendingCount})
                        </>
                      )}
                    </Button>
                  </div>
                </div>

                <div className="space-y-3">
                  {tasks.map((task) => (
                    <div
                      key={task.id}
                      className="group rounded-lg border border-border bg-card p-4 transition-all hover:border-primary/50 hover:bg-accent/30"
                    >
                      <div className="flex items-start gap-4">
                        <div className="mt-0.5 flex-shrink-0">{getStatusIcon(task.status)}</div>

                        <div className="min-w-0 flex-1 space-y-3">
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0 flex-1">
                              <p className="truncate font-medium">{task.filename}</p>
                              <div className="mt-1 flex items-center gap-3 text-sm text-muted-foreground">
                                <span>{task.message}</span>
                              </div>
                            </div>

                            <Button
                              variant="ghost"
                              size="icon"
                              className="opacity-0 group-hover:opacity-100"
                              onClick={() => removeTask(task.id)}
                              disabled={task.status === "processing"}
                            >
                              <X className="h-4 w-4" />
                            </Button>
                          </div>

                          {task.status === "processing" && (
                            <div className="space-y-2">
                              <Progress value={task.progress} className="h-2" />
                              <p className="text-xs text-muted-foreground">{Math.round(task.progress)}% 已完成</p>
                            </div>
                          )}

                          {task.status === "completed" && task.result_path && (
                            <div className="flex items-center gap-2">
                              <Badge
                                variant="outline"
                                className="border-emerald-500/50 bg-emerald-500/10 text-emerald-400"
                              >
                                转录完成
                              </Badge>
                              <Button asChild variant="ghost" size="sm" className="h-7 text-xs">
                                <a href={getDownloadUrl(task.result_path)} target="_blank" rel="noopener noreferrer">
                                  <Download className="mr-1 h-3 w-3" />
                                  下载 MD
                                </a>
                              </Button>
                            </div>
                          )}

                          {task.status === "error" && (
                            <Badge
                              variant="outline"
                              className="border-destructive/50 bg-destructive/10 text-destructive"
                            >
                              转录失败: {task.error}
                            </Badge>
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
            )}

            {/* Empty State */}
            {tasks.length === 0 && (
              <Card className="border-dashed border-border bg-muted/30 p-16 text-center">
                <FileAudio className="mx-auto h-16 w-16 text-muted-foreground/40" />
                <p className="mt-4 text-sm text-muted-foreground">还没有上传文件</p>
                <p className="mt-1 text-xs text-muted-foreground/70">从上方选择音频文件开始转录</p>
              </Card>
            )}
          </div>

          {/* Sidebar */}
          <div className="space-y-6">
            {/* Config Panel */}
            {showSettings && (
              <Card className="border-border bg-card/50 p-6 backdrop-blur-sm">
                <h3 className="mb-4 flex items-center gap-2 font-semibold">
                  <Settings2 className="h-5 w-5" />
                  转录配置
                </h3>
                <div className="space-y-4">
                  <div>
                    <label className="mb-2 block text-sm font-medium">ElevenLabs API Key (可选)</label>
                    <div className="flex gap-2">
                      <input
                        type="password"
                        value={apiKey}
                        onChange={(e) => setApiKey(e.target.value)}
                        placeholder="sk_..."
                        className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
                      />
                    </div>
                    <div className="mt-1 flex items-center justify-between">
                      <p className="text-xs text-muted-foreground">如果留空，将使用服务器默认 API Key</p>
                      {apiKey && <span className="text-xs text-emerald-500">已保存至浏览器</span>}
                    </div>
                  </div>
                  <div>
                    <label className="mb-2 block text-sm font-medium">模型</label>
                    <div className="rounded-lg border border-border bg-background px-3 py-2 text-sm">
                      {config.model}
                    </div>
                  </div>
                  <div>
                    <label className="mb-2 block text-sm font-medium">语言</label>
                    <Select
                      value={config.language}
                      onValueChange={(value) => setConfig({ ...config, language: value })}
                    >
                      <SelectTrigger className="w-full">
                        <SelectValue placeholder="选择语言" />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="zh">简体中文 (Chinese)</SelectItem>
                        <SelectItem value="en">英语 (English)</SelectItem>
                        <SelectItem value="ja">日语 (Japanese)</SelectItem>
                        <SelectItem value="ko">韩语 (Korean)</SelectItem>
                        <SelectItem value="auto">自动检测 (Auto)</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div>
                    <div className="mb-2 flex items-center justify-between">
                      <label className="text-sm font-medium">加速倍率</label>
                      <span className="text-sm text-muted-foreground">{config.speed}x</span>
                    </div>
                    <Slider
                      value={[config.speed]}
                      min={1.0}
                      max={1.5}
                      step={0.1}
                      onValueChange={(vals) => setConfig({ ...config, speed: vals[0] })}
                      className="py-2"
                    />
                  </div>
                  <div className="pt-2">
                    <p className="text-xs text-muted-foreground">音频将以 {config.speed}x 速度处理，提高转录效率</p>
                  </div>
                </div>
              </Card>
            )}

            {/* Stats */}
            <Card className="border-border bg-card/50 p-6 backdrop-blur-sm">
              <h3 className="mb-4 font-semibold">处理统计</h3>
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm text-muted-foreground">待处理</span>
                  <span className="font-mono text-lg font-semibold">
                    {pendingCount}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm text-muted-foreground">处理中</span>
                  <span className="font-mono text-lg font-semibold text-primary">{processingCount}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm text-muted-foreground">已完成</span>
                  <span className="font-mono text-lg font-semibold text-emerald-400">{completedCount}</span>
                </div>
              </div>
            </Card>

            {/* Info */}
            <Card className="border-border bg-card/50 p-6 backdrop-blur-sm">
              <h3 className="mb-3 font-semibold">技术参数</h3>
              <div className="space-y-2 text-xs text-muted-foreground">
                <p>· 最大单文件: {config.maxUploadMB} MB</p>
                <p>· 分片时长: {config.chunkSec} 秒</p>
                <p>· 重叠时长: {config.overlapSec} 秒</p>
                <p>· 输出格式: Markdown + 时间戳</p>
              </div>
            </Card>
          </div>
        </div>
      </div>
    </div>
  )
}
