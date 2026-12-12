export type Pergunta = {
  texto: string
  bloqueante: boolean
}

export type Requisito = {
  identificador: string
  descricao: string
}

export type Historia = {
  papel: string
  objetivo: string
  motivo: string
}

export type Modulo = {
  nome: string
  descricao: string
  estimativa_dias: number
}

export type Documento = {
  resumo: string
  premissas: string[]
  requisitos_funcionais: Requisito[]
  requisitos_nao_funcionais: Requisito[]
  historias_de_usuario: Historia[]
  modulos: Modulo[]
  riscos: string[]
  perguntas_em_aberto: string[]
}

export type RunStatus = "aguardando_respostas" | "concluido"

export type RunView = {
  run_id: string
  status: RunStatus
  briefing: string
  perguntas: Pergunta[]
  respostas: string[]
  documento: Documento | null
  ressalvas: string[]
  llm_calls: number
}
