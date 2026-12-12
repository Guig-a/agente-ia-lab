import type { RunView, StreamEvent } from "@/lib/run"

export class ApiError extends Error {
  constructor(message: string) {
    super(message)
    this.name = "ApiError"
  }
}

async function readJson<T>(response: Response): Promise<T> {
  const data: unknown = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail =
      typeof data === "object" && data !== null && "detail" in data
        ? data.detail
        : null
    throw new ApiError(
      typeof detail === "string" ? detail : "A API recusou o pedido."
    )
  }
  return data as T
}

export function startRun(briefing: string): Promise<RunView> {
  return fetch("/squads/spec/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ briefing }),
  }).then((response) => readJson<RunView>(response))
}

export function answerRun(runId: string, respostas: string[]): Promise<RunView> {
  return fetch(`/squads/spec/runs/${runId}/answers`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ respostas }),
  }).then((response) => readJson<RunView>(response))
}

export async function streamSquad(
  path: string,
  body: unknown,
  onEvent: (event: StreamEvent) => void,
): Promise<RunView> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
  if (!response.ok || !response.body) {
    return readJson<RunView>(response)
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  let view: RunView | null = null
  while (true) {
    const step = await reader.read()
    if (step.done) break
    buffer += decoder.decode(step.value, { stream: true })
    const parts = buffer.split("\n\n")
    buffer = parts.pop() ?? ""
    for (const part of parts) {
      const line = part.split("\n").find((item) => item.startsWith("data: "))
      if (!line) continue
      const event = JSON.parse(line.slice(6)) as StreamEvent
      onEvent(event)
      if (event.kind === "done") view = event.view
      if (event.kind === "error") throw new ApiError(event.detail)
    }
  }
  if (!view) throw new ApiError("A execução terminou sem resposta.")
  return view
}

export function latestRun(): Promise<RunView> {
  return fetch("/squads/spec/runs/latest").then((response) =>
    readJson<RunView>(response)
  )
}
