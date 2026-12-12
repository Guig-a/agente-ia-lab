import { useState } from "react"
import { ChevronRight } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import type { Activity } from "@/lib/run"

const LABELS: Record<string, string> = {
  supervisor: "Supervisor",
  entrevistador: "Entrevistador",
  analista: "Analista",
  revisor: "Revisor",
  estimador: "Estimador",
}

const RUNNING: Record<string, string> = {
  supervisor: "Supervisor escolhendo o próximo",
  entrevistador: "Entrevistador lendo o briefing",
  analista: "Analista escrevendo os requisitos",
  revisor: "Revisor conferindo a análise",
  estimador: "Estimador montando os módulos",
}

function label(node: string, status: Activity["status"]): string {
  if (status === "running") return RUNNING[node] ?? `Chamando ${node}`
  return LABELS[node] ?? node
}

export function ActivityFeed({ items }: { items: Activity[] }) {
  const [open, setOpen] = useState<Record<string, boolean>>({})

  if (items.length === 0) return null

  return (
    <div className="flex flex-col gap-0.5">
      {items.map((item) => {
        const expanded = open[item.id] ?? item.status === "running"
        const seconds =
          item.durationSeconds === null
            ? null
            : `${item.durationSeconds.toFixed(1)}s`
        return (
          <div key={item.id} className="flex flex-col">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="w-full justify-start px-2 font-mono text-xs font-normal text-muted-foreground"
              aria-expanded={expanded}
              onClick={() =>
                setOpen((current) => ({
                  ...current,
                  [item.id]: !expanded,
                }))
              }
            >
              {item.status === "running" ? (
                <Spinner data-icon="inline-start" />
              ) : (
                <ChevronRight
                  data-icon="inline-start"
                  className={expanded ? "rotate-90" : undefined}
                />
              )}
              {label(item.node, item.status)}
              {seconds ? <span className="ml-auto">{seconds}</span> : null}
            </Button>
            {expanded && item.detail ? (
              <div className="mx-2 mb-1 rounded-md border bg-muted/40 px-3 py-2 font-mono text-xs text-muted-foreground">
                {item.detail}
              </div>
            ) : null}
          </div>
        )
      })}
    </div>
  )
}
