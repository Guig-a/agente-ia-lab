import type { RunView } from "@/lib/run"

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

export function latestRun(): Promise<RunView> {
  return fetch("/squads/spec/runs/latest").then((response) =>
    readJson<RunView>(response)
  )
}
