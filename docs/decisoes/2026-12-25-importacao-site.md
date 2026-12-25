# Importação local no site estático

**Decisão de 25/12/2026.** Gerar um pacote público independente e oferecer a importação explícita das [anotações](2026-12-25-copia-anotacoes.md) e das [métricas e preferências](2026-12-25-portabilidade-uso.md). Cada JSON v1 tem uma prévia e uma confirmação. Um arquivo com erro não altera o conjunto correspondente. Se a pessoa confirmar um arquivo e cancelar o segundo, o primeiro continua salvo.

## Fronteira entre público e privado

O [gerador](../../src/site_export.py) delimita a saída em `build/site/` a cinco arquivos. O painel `index.html` traz a agenda pública e listas pessoais vazias. O histórico `historico.html` usa a projeção pública dos eventos. A agenda é publicada em `agenda.json` e `agenda.ics`. O arquivo `_headers` declara os cabeçalhos esperados na hospedagem. Os dois documentos restringem scripts pelo hash do conteúdo e bloqueiam conexões iniciadas por scripts.

Gerar o site a partir do HTML privado poderia expor as métricas do computador mesmo sem uma importação. Por isso `--site` lê o estado público e os recursos do código. A geração dispensa sessões, cache de exportações anteriores, rede e webhook. Apenas `--personal` incorpora dados do aparelho. A atualização dos anúncios exige gerar e disponibilizar o pacote novamente.

O gerador prepara a saída em outra pasta e verifica a lista de arquivos antes da troca. Uma saída com links ou arquivos estranhos interrompe a geração. Não publique uma geração que terminou com erro. Se o sistema bloquear a troca e também impedir a restauração, a versão anterior estará em `build/.site-anterior/`. Preserve-a e confira o conteúdo antes de restaurar o diretório.

## Gravação no navegador

O [adaptador de armazenamento](../../src/personal/site-store.mjs) usa o banco `reset-monitor` do IndexedDB, versão 1. A transação de escrita consulta o valor atualizado, compara com a prévia e grava a seleção. Só a conclusão da transação libera a confirmação de sucesso. Uma alteração detectada em outra aba exige nova prévia. A [especificação do IndexedDB](https://www.w3.org/TR/IndexedDB-3/#transaction-lifetime) descreve a confirmação e o cancelamento de transações.

O painel offline conserva as chaves originais de `localStorage`. O site ignora essas chaves, inclusive quando o IndexedDB está indisponível. Um perfil novo pode consultar anúncios públicos ou começar vazio. A importação requer contexto seguro e uma janela de primeiro nível. Não há envio de cópias, autenticação, sincronização, serviço de análise de uso ou cache de aplicação.

## Antes de publicar

- Hospede exclusivamente o conteúdo de `build/site/` em uma origem HTTPS dedicada. Não misture outros aplicativos, scripts de terceiros ou conteúdo editável nessa origem. Quem controla o código servido pode alterar a página e acessar os dados importados posteriormente. Uma pasta diferente no mesmo domínio não cria uma conta isolada.
- Verifique os cabeçalhos efetivos de resposta. Se a hospedagem ignorar `_headers`, configure os mesmos cabeçalhos nela. Não habilite injeção de scripts ou transformação automática do HTML. Uma mudança nos scripts invalida os hashes da política de conteúdo.
- Abra dois perfis novos. Importe dados fictícios no primeiro, confirme os totais após recarregar e confira o segundo vazio. Observe a rede e o armazenamento do navegador. A seleção, a prévia, a gravação e a reimportação não devem enviar requisições. Confira o histórico e a agenda sem métricas pessoais.
- Teste uma cópia inválida, alterações concorrentes em duas abas e falha ao salvar. Exporte os dois arquivos antes de trocar de origem, apagar os dados do site ou voltar a uma versão anterior. As cópias continuam sem criptografia.

## Evidência e limites

Os [testes de geração](../../tests/test_site_export.py) cobrem perfil vazio, arquivos privados vizinhos, conteúdo externo, política de scripts e falhas de troca. Os [testes do adaptador](../../tests/site-store.test.mjs) cobrem o cancelamento após o pedido de escrita e a prévia vencida. Em Chrome com dados fictícios, duas abas recusaram importações desatualizadas e dois perfis conservaram dados separados. Um perfil compartilhado permite consultar as mesmas anotações.

Reavaliar a decisão antes de automatizar a publicação, incluir recursos offline, aceitar contas ou adicionar sincronização. O teste em servidor local não substitui a conferência dos cabeçalhos e da rede no domínio escolhido.
