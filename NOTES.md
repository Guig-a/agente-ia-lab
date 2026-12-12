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

### [data] Experimento: <nome>
- Hipótese:
- O que mudei:
- Resultado (números, trechos do documento gerado):
- Confiança (poucos casos? rodei mais de uma vez?):
- O que aprendi:
