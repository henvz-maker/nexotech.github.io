# Política de coleta de fontes — NINE

## Regra principal
A NINE só ativa uma fonte quando o método de acesso está documentado e a permissão aplicável foi verificada. Estar disponível publicamente na internet não significa, por si só, que a coleta automatizada esteja autorizada.

## Métodos aceitos
- API oficial, respeitando documentação, autenticação, limites e atribuição exigida.
- RSS/feed cuja utilização automatizada seja permitida.
- Scraping apenas quando os termos e as regras técnicas do site permitirem expressamente.

## Proteções obrigatórias
- Não contornar CAPTCHA, login, paywall, bloqueios, controles de acesso ou limites de requisição.
- Identificar e respeitar respostas 429, cabeçalho Retry-After e instruções de acesso aplicáveis.
- Aplicar limites conservadores por domínio e interromper a coleta após erros repetidos.
- Guardar preferencialmente metadados (título, URL, data, fonte e jogo).
- Não copiar matérias completas; criar resumos originais e direcionar o leitor à publicação original.
- Só exibir imagens quando houver autorização/licença ou uma fonte de imagem explicitamente permitida.
- Manter registro da origem e do método de coleta de cada item.

## Situação inicial das fontes
O arquivo `data/source-registry.json` é a lista central. Todas as fontes começam desativadas e em revisão. Isso é intencional: nenhuma fonte será coletada até que seus termos, API/feed e condições de uso sejam verificados.

HLTV e VLR.gg ficam excluídos até autorização expressa ou confirmação de um canal de acesso permitido. Liquipedia deve ser integrada exclusivamente por API oficial, após validação das condições de uso aplicáveis; não usar scraping do HTML como alternativa.

## Ativação de uma fonte
Somente após a revisão, atualizar a entrada correspondente com:
- `status: "approved"`
- `permission_verified: true`
- `enabled: true`
- um `method` pertencente à lista `policy.allowed_methods`

O verificador `node scripts/check_source_registry.js` lista somente fontes aprovadas e explicitamente habilitadas. Ele não realiza requisições de rede nem coleta conteúdo.
