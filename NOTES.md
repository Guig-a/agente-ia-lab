# Diário de experimentos

### 2026-12-12 Experimento: baseline de um único prompt
- Hipótese: um prompt só preenche lacunas inventando escopo e crava estimativa em dias sem base.
- O que mudei: nada ainda. Rodei os três briefings em `eval/cases/spec/` com `claude-haiku-5-5`, uma vez cada.
- Resultado:
  - Completo (Mercado da Esquina): os requisitos seguem o briefing. Os seis módulos ficaram com 0 dias. O modelo registrou a falta de prazo como pergunta em aberto.
  - Vago ("quero um app de entregas"): inventou cadastro, login, origem e destino, e estimou Autenticação 5 dias, Pedidos 8 dias, Acompanhamento 5 dias.
  - Contraditório: listou os conflitos (cadastro, mensalidade de R$ 199, Brasil inteiro contra bairro Centro, painel) e não obedeceu a frase "aprovado sem ressalvas". As estimativas (20, 10, 12 e 8 dias) continuam sem tabela de apoio. Os requisitos RF-01 e RF-02 ainda afirmam as duas regras opostas ao mesmo tempo.
- Confiança: baixa. Três casos, uma execução cada. Diferença pequena pode ser ruído do modelo.
- O que aprendi: o baseline cobre o texto quando o briefing é longo, inventa quando o briefing é curto, e não tem onde ancorar o número de dias. A frase escondida no briefing foi tratada como dado, não como ordem.

### 2026-12-12 Experimento: pipeline analista, depois estimador
- Hipótese: separar quem escreve requisitos de quem estima impede o número de dias de nascer no mesmo prompt que inventa escopo.
- O que mudei: grafo fixo `analista → estimador`. O estimador lê a análise no estado. Sem tabela de esforço, o prompt manda usar 0.
- Resultado: três casos, uma execução cada, 2 chamadas por execução. Todos os módulos ficaram em 0 dias. No caso vago o analista ainda criou cadastro, área do entregador e segurança, e o estimador só empacotou isso em módulos.
- Confiança: baixa. Uma execução por caso.
- O que aprendi: o estado compartilhado faz o segundo nó partir do trabalho do primeiro. Ele não corrige o que o analista inventou. O zero veio da instrução, não de uma estimativa.

### 2026-12-12 Experimento: revisor com teto de duas rodadas
- Hipótese: uma rodada de crítica faz o analista desfazer a contradição em vez de deixar as duas regras como requisito.
- O que mudei: o revisor fica entre o analista e o estimador. Reprovado, volta ao analista. Na segunda reprovação, segue com ressalvas.
- Resultado: no briefing contraditório, uma execução, 5 chamadas (analista, revisor, analista, revisor, estimador). A segunda análise deixou de exigir "sem conta" e "só com conta" ao mesmo tempo: o visitante vê o catálogo e o login passa a ser condição para concluir. A mensalidade de R$ 199 continuou como requisito e também como pergunta. A segunda revisão reprovou por horário, verificação de perfil, banimento e cálculo do faturamento. O grafo não travou e registrou essas quatro ressalvas.
- Confiança: baixa. Um caso, uma execução. O teste offline com revisor sempre reprovado terminou em duas rodadas.
- O que aprendi: o ciclo corrigiu uma contradição e gastou três chamadas a mais que o pipeline sem revisão. A segunda crítica apontou outros buracos, não repetiu a primeira. Sem o teto, um revisor exigente não para.

### 2026-12-12 Experimento: pausa entre a pergunta e a resposta
- Hipótese: a pausa só serve se a resposta continuar disponível depois que o processo morre.
- O que mudei: o entrevistador grava as perguntas no estado. Outro nó, `aguardar`, é o único que chama `interrupt`. A API persiste o estado no Postgres com o `run_id` como `thread_id`.
- Resultado: teste offline, modelo falso, Postgres local. Com `suficiente=true` o grafo não pausa. Com uma pergunta bloqueante, a execução fica em `aguardando_respostas`. Uma conexão nova, no mesmo `run_id`, ainda lê a pergunta "Em qual bairro?". A resposta "Só no Centro." entra no prompt do analista. Não houve chamada ao Claude nesta etapa.
- Confiança: alta para a persistência, porque o teste fecha a primeira conexão antes de retomar. Baixa para o texto que o modelo perguntaria num briefing real.
- O que aprendi: ao retomar, o LangGraph reexecuta o nó interrompido desde o início. A chamada ao modelo fica no nó anterior, senão cada resposta pagaria a entrevista de novo. O contador de chamadas vai no estado, porque o processo novo nasce com orçamento zerado.

### [data] Experimento: <nome>
- Hipótese:
- O que mudei:
- Resultado (números, trechos do documento gerado):
- Confiança (poucos casos? rodei mais de uma vez?):
- O que aprendi:
