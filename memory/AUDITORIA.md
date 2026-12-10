# Auditoria do app Truco/Poker — dezembro 2026 (preview)

Somente leitura: nada foi mudado por causa desta auditoria. Teste de carga feito no preview (1 servidor).

## Resumo
| Área | Situação | Risco |
|---|---|---|
| Segurança de login | Sessões com validade de 7 dias e expiração automática no banco | Baixo |
| Painel admin | PIN com bcrypt, bloqueio após 5 erros, 2FA opcional, registro de ações | Médio (bloqueio só na memória) |
| Painel do promotor | Só move fichas dos próprios jogadores, com limite de crédito e registro | Baixo |
| Fichas e carteira | Débito atômico (não fica negativo), centavos sem erro de arredondamento, resgates sem duplicar | Baixo |
| CPF / dados | CPF único, mostrado mascarado; e-mail só para promotor e admin | Médio (CPF guardado sem criptografia) |
| Estabilidade | Tela de proteção contra erros, robô assume quem cai, mesas fantasma fecham sozinhas | Baixo |
| Capacidade | 400 pedidos ao mesmo tempo sem erro; resposta lenta acima de ~200 simultâneos | **Alto para crescer** |

## Teste de carga (preview)
- 50 pedidos simultâneos: 0,3 s no total, sem erros.
- 200 pedidos simultâneos: metade respondida em 0,9 s, os mais lentos em 1,7 s, sem erros.
- 400 pedidos simultâneos: metade em 1,9 s, os mais lentos em 3,3 s, sem erros.
- Cada jogador em mesa consulta o servidor a cada 1–2 s. Na prática, cerca de **150–250 jogadores ativos ao mesmo tempo** por servidor antes de a mesa ficar "travando".

## Riscos e correções recomendadas
1. **Um único processo do servidor (Alto).** Presença online, travas das mesas, limite de convites e bloqueio de PIN ficam na memória. Se o servidor reiniciar, perde-se tudo isso; com 2 ou mais servidores, as travas não funcionam entre eles.
   → Mover presença/travas/limites para o banco (ou Redis) antes de rodar mais de um servidor.
2. **O "varredor" que move as mesas passa por todas as mesas a cada 3 s, uma por uma (Alto com muitas mesas).** Com centenas de mesas ao mesmo tempo, ele atrasa os tempos de jogada.
   → Processar só mesas com prazo vencido (consulta pelo prazo) e em paralelo.
3. **Consulta repetida (polling) em vez de conexão ao vivo (Médio).** Gera muito tráfego.
   → Trocar por conexão ao vivo (WebSocket) nas mesas, ou aumentar o intervalo fora da vez do jogador.
4. **CPF salvo em texto puro (Médio, LGPD).** → Criptografar o CPF no banco e guardar só um código (hash) para checar se é repetido.
5. **CORS aberto para qualquer site (Médio).** → Limitar ao domínio do app.
6. **Falta excluir conta e política de privacidade (Alto para as lojas e LGPD).** → Botão "Excluir conta" e página de privacidade.
7. **Chat sem denunciar/bloquear jogador (Médio).** Já existe silenciar pelo admin e lista fixa de emojis. → Botões Denunciar/Bloquear.
8. **Sacar via promotor (Alto para as lojas).** Pode parecer dinheiro real. → Na versão de loja, manter só fichas grátis.
9. **Histórico de transações cresce sem limite (Baixo).** → Arquivar transações antigas (mais de 6 meses).
10. **Índices do banco:** 24 índices criados (CPF, sessões, números de jogador, transações). Conferir índice em `transactions.by_agent` para o novo registro do promotor (Baixo).

## Reconexão e mesas fantasma
- Quem fica offline numa mesa que ainda não começou sai em ~45 s e recebe as fichas de volta; mesa vazia some do salão; o criador passa para outro jogador.
- No jogo em andamento, o robô assume quem caiu e o jogador pode "REASSUMIR".
- Abandono no truco paga o pote só uma vez (corrigido antes).

## O que não foi testado
Carga com milhares de jogadores reais, servidor de produção, tempo de resposta pela internet móvel, e várias réplicas do servidor.
