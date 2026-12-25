# Privacidade do painel HTML local

**Decisão de 25/12/2026.** Manter o arquivo privado autônomo, com o mesmo caminho e sem serviços remotos. A abertura de `uso.html` deve funcionar sem rede. O comando `--personal --refresh` continua consultando fontes públicas em Python quando solicitado.

## Separação dos dados

O [visualizador](../../src/viewer/__init__.py) pode reaproveitar uma agenda mais recente. Antes da mudança, uma agenda em cache com campos adicionais podia substituir as leituras do painel. A validação agora confere a estrutura, produtos, tipos, identificadores e instantes antes de gerar o calendário. Um cache inválido é reconstruído a partir do estado público disponível, que pode ser mais antigo. O [gerador do painel](../../src/personal/__init__.py) lê as métricas apenas do coletor local.

## Comportamento do navegador

O gerador calcula o SHA-256 do módulo JavaScript incluído no HTML. A política de conteúdo permite esse módulo e estilos internos. Bloqueia conexões iniciadas pelo script, o envio de formulários e a redefinição da URL de base. O painel mantém links locais e downloads explícitos. [MDN sobre scripts](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/script-src) e [conexões](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/connect-src).

O HTML ainda contém métricas legíveis. Quem tiver acesso ao arquivo pode lê-las. A política também pode ser alterada por quem editar o próprio arquivo. Mantenha o painel fora do Git e de hospedagens públicas.

## Verificação

Use os [testes com dados simulados](../../tests/test_personal.py) e um perfil temporário do navegador. Confira a ausência de conexões externas durante o uso normal, a gravação de anotações, a navegação ao histórico e os downloads. Revise esta decisão antes de adicionar scripts, acesso a serviços remotos, armazenamento em outro domínio ou sincronização.
