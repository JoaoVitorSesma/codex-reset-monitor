# Cópia local das anotações

**Decisão de 25/12/2026.** Permitir que a pessoa transfira registros manuais entre perfis sem enviar dados a um serviço externo. A cópia conserva os vínculos das ofertas. O caminho do HTML e as chaves do navegador permanecem estáveis.

## Formato v1

O arquivo é um JSON UTF-8 com formato `reset-monitor:manual`, versão numérica 1, instante de exportação em segundos Unix e a lista de registros. O [módulo de armazenamento](../../src/personal/storage.mjs) verifica identificadores, produtos, horários, janelas, percentuais, valores e moedas. Rejeita campos inesperados e IDs repetidos no arquivo inteiro. A preferência compartilhada e os dados coletados automaticamente ficam fora desta cópia para evitar combinar franquias ou somar atividade de origens diferentes sem confirmação.

## Restauração

A prévia conta as inclusões por produto. A comparação usa o identificador do registro, pois duas transações iguais podem ser legítimas. Cópias produzidas de forma independente podem ter IDs diferentes para o mesmo lançamento. Confira a prévia antes de confirmar.

## Escolha entre versões

Um mesmo ID com conteúdo diferente é um conflito. A ordem dos campos e a diferença entre renovação ausente e nula não alteram o significado de uma leitura. O horário de exportação informa quando a cópia foi gerada. Ele não identifica qual anotação foi editada por último. Manter as duas versões com IDs novos poderia duplicar gastos e resgates.

A [prévia](../../src/personal/notes.js) apresenta um par por vez e exige uma escolha por ID, sem opção inicial. A pessoa pode revisar as escolhas, baixar uma cópia das anotações atuais e cancelar antes de confirmar. A versão escolhida é usada por inteiro, inclusive o vínculo da oferta. Substituições mantêm a posição e o ID. Inclusões entram no fim. Registros locais ausentes do arquivo permanecem intactos.

O [armazenamento](../../src/personal/storage.mjs) confere se o conteúdo local ainda corresponde ao da prévia antes de gravar a lista em uma única chamada. Se nada mudar, mantém até a representação original das anotações antigas sem ID. Uma escolha ausente, um arquivo inválido, uma edição detectada em outra aba ou uma falha ao salvar interrompe a importação. A conferência não oferece bloqueio entre abas que gravem simultaneamente.

Os [testes de importação](../../tests/import.test.mjs) cobrem escolhas mistas, zero real, reimportação, resgates simultâneos e falhas. Para desfazer uma substituição, importe a cópia anterior e escolha a versão do arquivo. Registros novos podem ser excluídos individualmente. Rever a regra antes de sincronizar edições ou exclusões entre dispositivos.

## Limites

A cópia é legível por quem tiver acesso a ela. O limite de 5 MiB restringe o tamanho lido antes da validação e não garante espaço no navegador. O Git ignora o nome padrão. O verificador também busca a marca do formato no conteúdo preparado. Essas verificações não substituem o armazenamento do arquivo fora do repositório.

A [transferência de métricas e preferências](2026-12-25-portabilidade-uso.md) usa um arquivo separado. Rever o formato antes de sincronizar registros. Uma versão desconhecida deve ser recusada sem modificar o painel.
