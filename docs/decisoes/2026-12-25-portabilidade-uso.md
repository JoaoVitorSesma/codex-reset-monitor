# Transferência de métricas e preferências do painel local

**Decisão de 25/12/2026.** Oferecer uma transferência explícita entre navegadores, sem serviço externo. A [cópia de anotações](2026-12-25-copia-anotacoes.md) continua independente. Isso permite levar apenas as preferências, sem incluir atividade, cobranças ou registros manuais.

## Uma origem automática por vez

Os totais por dia já agregam respostas e podem abranger mais de uma conta. Dois computadores podem conter as mesmas sessões. Sem identificadores individuais é impossível eliminar a sobreposição com segurança. Por isso o painel alterna entre os números do HTML e uma única cópia importada. Trazer outra cópia substitui a anterior inteira após confirmação. A prévia permite baixar os dados que serão substituídos.

As anotações manuais do navegador continuam participando das comparações. Confira se a conta e a franquia correspondem às da cópia. O painel conserva os horários originais para avaliar leituras vencidas. Atualizar o HTML só atualiza a origem local. Excluir a cópia volta à origem local e preserva preferências e anotações.

## Formato e armazenamento

O JSON UTF-8 de até 5 MiB usa `reset-monitor:usage`, versão 1 e horário de exportação em segundos Unix. O [validador](../../src/personal/portability.mjs) exige ao menos um dos dois grupos. O grupo omitido recebe `null`.

- **Métricas** incluem hora da coleta, indicador de leitura parcial, totais diários de entrada nova, cache lido e saída, além de medições de franquia por produto e janela. O intervalo cobre até 30 dias em Brasília. O painel recusa campos inesperados e leituras repetidas do mesmo produto e janela no mesmo segundo.
- **Preferências** incluem o compartilhamento de franquia entre ChatGPT e Codex e o período de atividade de 1, 7 ou 30 dias.

O painel lê a chave anterior `reset-monitor:shared:v1` quando ainda não há perfil novo. Após uma alteração confirmada, as preferências, a cópia e a origem ativa ficam juntas em `reset-monitor:usage:v1`. A prévia não grava nada. Se o conteúdo salvo mudou desde a leitura, a gravação é interrompida. O espaço disponível pode ser menor que o limite do arquivo. Uma falha ao salvar mantém o perfil anterior.

Os arquivos não têm criptografia. O Git ignora o nome padrão e o verificador procura o identificador do formato no conteúdo preparado. Guarde as cópias fora do repositório. Para voltar a uma versão do painel anterior a esta mudança, exporte as preferências e as métricas antes de gerar o HTML antigo. Ele só conhece a preferência anterior.

## Verificação e revisão

Os [testes de portabilidade](../../tests/portability.test.mjs) cobrem a seleção de campos, o limite de datas, a preservação do zero, duplicações e falhas. A transferência entre perfis isolados do Chrome com dados fictícios conservou a origem local e permitiu recuperar a cópia anterior. O [site estático](2026-12-25-importacao-site.md) aceita essa cópia com a mesma validação e uma transação no navegador. Reavaliar o formato antes de combinar dispositivos ou habilitar sincronização.
