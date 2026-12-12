import { useEffect, useRef, useState, type FormEvent } from "react"
import { ArrowUpIcon } from "lucide-react"

import { ActivityFeed } from "@/components/activity-feed"
import { SpecCard } from "@/components/spec-card"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Bubble, BubbleContent } from "@/components/ui/bubble"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty"
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupTextarea,
} from "@/components/ui/input-group"
import {
  Message,
  MessageContent,
  MessageFooter,
} from "@/components/ui/message"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Spinner } from "@/components/ui/spinner"
import { latestRun, streamSquad } from "@/lib/api"
import type { Activity, RunView, StreamEvent } from "@/lib/run"

export function App() {
  const [view, setView] = useState<RunView | null>(null)
  const [drafting, setDrafting] = useState(false)
  const [cursor, setCursor] = useState(0)
  const [answers, setAnswers] = useState<string[]>([])
  const [text, setText] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [activities, setActivities] = useState<Activity[]>([])
  const [pendingBriefing, setPendingBriefing] = useState<string | null>(null)
  const draftingRef = useRef(false)
  const formRef = useRef<HTMLFormElement>(null)
  const endRef = useRef<HTMLDivElement>(null)

  const asking =
    view !== null && view.status === "aguardando_respostas" && !drafting
  const placeholder = asking ? "Sua resposta" : "Descreva o pedido"
  const current = asking ? view.perguntas[cursor] : undefined
  const canSend =
    !busy && (asking ? !current?.bloqueante || text.trim() !== "" : text.trim() !== "")

  useEffect(() => {
    void latestRun()
      .then((next) => {
        if (!draftingRef.current) {
          setView(next)
          setActivities(activitiesFrom(next))
        }
      })
      .catch(() => undefined)
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" })
  }, [view, cursor, answers, busy, error, activities])

  function openView(next: RunView) {
    draftingRef.current = false
    setDrafting(false)
    setView(next)
    setPendingBriefing(null)
    setActivities(activitiesFrom(next))
    setCursor(0)
    setAnswers([])
    setText("")
    setError(null)
    setBusy(false)
  }

  function onStreamEvent(event: StreamEvent) {
    if (event.kind === "start") {
      setActivities((current) => [
        ...current,
        {
          id: event.id,
          node: event.node,
          status: "running",
          detail: "",
          durationSeconds: null,
        },
      ])
      return
    }
    if (event.kind === "finish") {
      setActivities((current) =>
        current.map((item) =>
          item.id === event.id
            ? {
                ...item,
                status: "done",
                detail: event.detail,
                durationSeconds: event.duration_seconds,
              }
            : item,
        ),
      )
    }
  }

  function newChat() {
    draftingRef.current = true
    setDrafting(true)
    setView(null)
    setCursor(0)
    setAnswers([])
    setText("")
    setError(null)
    setActivities([])
    setPendingBriefing(null)
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!canSend) {
      setError(
        asking ? "Esta pergunta é bloqueante." : "Escreva o pedido."
      )
      return
    }
    setError(null)
    if (asking && view) {
      const reply = text.trim()
      const nextAnswers = [...answers, reply]
      setText("")
      if (cursor + 1 < view.perguntas.length) {
        setAnswers(nextAnswers)
        setCursor(cursor + 1)
        return
      }
      setAnswers(nextAnswers)
      setBusy(true)
      try {
        openView(
          await streamSquad(
            `/squads/spec/runs/${view.run_id}/answers/stream`,
            { respostas: nextAnswers },
            onStreamEvent,
          ),
        )
      } catch (caught) {
        setAnswers(answers)
        setText(reply)
        setBusy(false)
        setError(caught instanceof Error ? caught.message : "Falha ao responder.")
      }
      return
    }
    const briefing = text.trim()
    setView(null)
    setPendingBriefing(briefing)
    setActivities([])
    setBusy(true)
    try {
      openView(
        await streamSquad(
          "/squads/spec/runs/stream",
          { briefing },
          onStreamEvent,
        ),
      )
    } catch (caught) {
      setBusy(false)
      setError(caught instanceof Error ? caught.message : "Falha ao iniciar.")
    }
  }

  const shown = view
    ? asking
      ? Math.min(cursor + 1, view.perguntas.length)
      : view.perguntas.length
    : 0
  const hasDialogue = (view?.perguntas.length ?? 0) > 0
  const interviewAt = activities.findIndex((item) => item.node === "entrevistador")
  const beforeDialogue =
    hasDialogue && interviewAt >= 0
      ? activities.slice(0, interviewAt + 1)
      : hasDialogue
        ? []
        : activities
  const afterDialogue =
    hasDialogue && interviewAt >= 0
      ? activities.slice(interviewAt + 1)
      : hasDialogue
        ? activities
        : []

  return (
    <div className="mx-auto flex h-svh w-full max-w-3xl flex-col">
      <header className="flex items-center justify-between gap-3 border-b px-4 py-3">
        <div className="flex min-w-0 flex-col">
          <span className="text-sm font-medium">Agents Lab</span>
          <span className="text-xs text-muted-foreground">
            Briefing para especificação
          </span>
        </div>
        {view || drafting ? (
          <Button
            variant="outline"
            size="sm"
            type="button"
            disabled={busy}
            onClick={newChat}
          >
            Nova conversa
          </Button>
        ) : null}
      </header>
      <ScrollArea className="min-h-0 flex-1">
        <div className="flex flex-col gap-4 px-4 py-6">
          {!view && !pendingBriefing ? (
            <Empty>
              <EmptyHeader>
                <EmptyTitle>Comece pelo pedido do cliente</EmptyTitle>
                <EmptyDescription>
                  Se faltar informação, o squad pergunta antes de escrever a
                  especificação. Ao reabrir a página, a conversa continua.
                </EmptyDescription>
              </EmptyHeader>
            </Empty>
          ) : (
            <>
              <UserTurn text={view?.briefing ?? pendingBriefing ?? ""} />
              <ActivityFeed items={beforeDialogue} />
              {asking && view && view.perguntas.length > 0 ? (
                <SquadTurn text="Antes de escrever a especificação, preciso esclarecer alguns pontos." />
              ) : null}
              {(view?.perguntas ?? []).slice(0, shown).map((pergunta, index) => {
                const answer = asking ? answers[index] : view?.respostas[index]
                return (
                  <div key={`${pergunta.texto}-${index}`} className="flex flex-col gap-4">
                    <Message>
                      <MessageContent>
                        <p>{pergunta.texto}</p>
                        {asking && index === cursor ? (
                          <MessageFooter>
                            <Badge variant="outline">
                              {index + 1} de {view?.perguntas.length ?? 0}
                            </Badge>
                            {pergunta.bloqueante ? (
                              <Badge variant="secondary">bloqueante</Badge>
                            ) : null}
                          </MessageFooter>
                        ) : null}
                      </MessageContent>
                    </Message>
                    {typeof answer === "string" ? <UserTurn text={answer} /> : null}
                  </div>
                )
              })}
              <ActivityFeed items={afterDialogue} />
              {view?.status === "concluido" && view.documento ? (
                <Message>
                  <MessageContent>
                    <SpecCard
                      documento={view.documento}
                      ressalvas={view.ressalvas}
                      llmCalls={view.llm_calls}
                    />
                  </MessageContent>
                </Message>
              ) : null}
            </>
          )}
          {error ? (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}
          <div ref={endRef} />
        </div>
      </ScrollArea>
      <form
        ref={formRef}
        className="px-4 pt-2 pb-4"
        onSubmit={(event) => {
          void onSubmit(event)
        }}
      >
        <InputGroup>
          <InputGroupTextarea
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder={placeholder}
            className="p-3"
            disabled={busy}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault()
                if (!canSend) {
                  setError(
                    asking ? "Esta pergunta é bloqueante." : "Escreva o pedido."
                  )
                  return
                }
                formRef.current?.requestSubmit()
              }
            }}
          />
          <InputGroupAddon align="block-end">
            <InputGroupButton
              type="submit"
              size="icon-sm"
              variant="default"
              className="ml-auto rounded-full"
              disabled={!canSend}
              aria-label="Enviar"
            >
              {busy ? <Spinner /> : <ArrowUpIcon />}
            </InputGroupButton>
          </InputGroupAddon>
        </InputGroup>
      </form>
    </div>
  )
}

function activitiesFrom(next: RunView): Activity[] {
  return (next.events ?? []).map((event, index) => ({
    id: `${event.node}-${index}`,
    node: event.node,
    status: "done",
    detail: event.detail ?? "",
    durationSeconds: event.duration_seconds,
  }))
}

function UserTurn({ text }: { text: string }) {
  return (
    <Message align="end">
      <MessageContent>
        <Bubble align="end" variant="muted">
          <BubbleContent>{text}</BubbleContent>
        </Bubble>
      </MessageContent>
    </Message>
  )
}

function SquadTurn({ text }: { text: string }) {
  return (
    <Message>
      <MessageContent>
        <p>{text}</p>
      </MessageContent>
    </Message>
  )
}

export default App
