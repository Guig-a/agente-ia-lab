import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import type { Documento } from "@/lib/run"

function Lines({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) {
    return null
  }
  return (
    <div className="flex flex-col gap-1">
      <h3 className="text-sm font-medium">{title}</h3>
      <ul className="flex list-disc flex-col gap-1 pl-4 text-sm text-muted-foreground">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  )
}

export function SpecCard({
  documento,
  ressalvas,
  llmCalls,
}: {
  documento: Documento
  ressalvas: string[]
  llmCalls: number
}) {
  return (
    <Card className="w-full">
      <CardHeader>
        <CardTitle>Especificação</CardTitle>
        <CardDescription>{llmCalls} chamadas ao modelo</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <h3 className="text-sm font-medium">Resumo</h3>
          <p className="text-sm text-muted-foreground">{documento.resumo}</p>
        </div>
        <Lines title="Premissas" items={documento.premissas} />
        <Lines
          title="Requisitos funcionais"
          items={documento.requisitos_funcionais.map(
            (item) => `${item.identificador}: ${item.descricao}`
          )}
        />
        <Lines
          title="Requisitos não funcionais"
          items={documento.requisitos_nao_funcionais.map(
            (item) => `${item.identificador}: ${item.descricao}`
          )}
        />
        <Lines
          title="Histórias de usuário"
          items={documento.historias_de_usuario.map(
            (item) =>
              `Como ${item.papel}, quero ${item.objetivo}, para ${item.motivo}.`
          )}
        />
        <Lines
          title="Módulos"
          items={documento.modulos.map(
            (item) =>
              `${item.nome} (${item.estimativa_dias} dias): ${item.descricao}`
          )}
        />
        <Lines title="Riscos" items={documento.riscos} />
        <Lines title="Perguntas em aberto" items={documento.perguntas_em_aberto} />
        <Lines title="Ressalvas" items={ressalvas} />
      </CardContent>
    </Card>
  )
}
