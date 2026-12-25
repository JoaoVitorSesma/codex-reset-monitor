# Cópia local das anotações

**Decisão de 25/12/2026.** Permitir que a pessoa transfira registros manuais entre perfis sem enviar dados a um serviço externo. A cópia conserva os vínculos das ofertas. O caminho do HTML e as chaves do navegador permanecem estáveis.

## Formato v1

O arquivo é um JSON UTF-8 com formato `reset-monitor:manual`, versão numérica 1, instante de exportação em segundos Unix e a lista de registros. O [módulo de armazenamento](../../src/personal/storage.mjs) verifica identificadores, produtos, horários, janelas, percentuais, valores e moedas. Rejeita campos inesperados e IDs repetidos no arquivo inteiro. A preferência compartilhada e os dados coletados automaticamente ficam fora desta cópia para evitar combinar franquias ou somar atividade de origens diferentes sem confirmação.

## Restauração

A prévia conta as inclusões por produto. A comparação usa o identificador do registro, pois duas transações iguais podem ser legítimas. Um mesmo ID com conteúdo diferente é um conflito. O painel mantém a versão local e permite adicionar somente registros novos. Cópias produzidas de forma independente podem ter IDs diferentes para o mesmo lançamento. Confira a prévia antes de confirmar.

A aplicação grava a lista em uma única chamada após conferir a versão local. Falha ao ler, cancelamento e erro ao gravar preservam a versão anterior. Os [testes de importação](../../tests/import.test.mjs) cobrem reimportação, conflito e arquivos inválidos.

## Limites

A cópia é legível por quem tiver acesso a ela. O limite de 5 MiB restringe o tamanho lido antes da validação e não garante espaço no navegador. O Git ignora o nome padrão. O verificador também busca a marca do formato no conteúdo preparado. Essas verificações não substituem o armazenamento do arquivo fora do repositório.

A [transferência de métricas e preferências](2026-12-25-portabilidade-uso.md) usa um arquivo separado. Rever o formato antes de sincronizar registros. Uma versão desconhecida deve ser recusada sem modificar o painel.
