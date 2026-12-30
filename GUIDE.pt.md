# AncestorScope · Primeiros passos

[Français](GUIDE.md) · [English](GUIDE.en.md) · [Deutsch](GUIDE.de.md) · [Español](GUIDE.es.md) · **Português**

[README em português](README.pt.md)

## Primeira visita

1. **Em linha** · Abra o [AncestorScope](https://ancestorscope.com/). Escolha **Experimentar com uma árvore fictícia** ou **Abrir o meu ficheiro GEDCOM**. O ficheiro fica no seu dispositivo. Não precisa de instalar nada nem de criar uma conta.
2. **Sem ligação à Internet em Mac ou Windows** · Descarregue [AncestorScope-local.html](https://github.com/christophepub/AncestorScope-Releases/releases/download/pilote-hors-ligne-6/AncestorScope-local.html) e faça duplo clique no ficheiro para o abrir no navegador.

Também está disponível o [Modo avançado com Python](#modo-avançado-com-python).

## Utilizar a roda

Clique num nome para abrir a ficha. A partir dela pode ir para o pai, a mãe ou um filho. Rode a roda do rato para ampliar e arraste para deslocar a vista. **Voltar a centrar a vista** recupera o enquadramento inicial. Em **Ajuda** encontra um resumo dos controlos.

Para mudar a pessoa no centro, utilize **Centrar a roda em…** e introduza um nome ou um número Sosa da roda apresentada. A pessoa no centro é S1, o pai é S2 e a mãe é S3. Numa posição n, os números dos pais são 2n e 2n+1. **Voltar à minha posição** repõe a pessoa inicial. O controlo na parte superior ajusta o número de gerações, até 15 conforme a árvore. Os totais distinguem pessoas e posições ocupadas.

Escolha o idioma na interface. Os nomes, os lugares e as suas notas mantêm o idioma original.

## Filtros e pesquisa

- Em **Filtros**, escolha uma zona de nascimento ou de óbito. Use Shift ou Ctrl/⌘ e clique para acrescentar outras zonas. O filtro geográfico utiliza a indicação GEDCOM `PLAC FORM` ou uma divisão administrativa reconhecida em França, na Bélgica, no Reino Unido ou na Irlanda quando o contexto é compatível. Os lugares incertos mantêm-se na ficha.
- Combine anos de nascimento, um ano em que a pessoa estava viva e acontecimentos históricos. Ao desmarcar a opção que exige todos os acontecimentos selecionados, basta um deles. Se faltarem datas, o programa pode estimar um intervalo de 40 anos. Os resultados são indicativos.
- Uma posição vazia e esbatida representa um progenitor ainda por identificar. **Desconhecido** indica que um assento declara expressamente esse progenitor como desconhecido. O ramo termina aí. Uma omissão, um óbito ou um nome como «Desconhecido» não comprovam essa situação. **Sem nome** designa uma pessoa com uma ficha sem nome.
- **Limpar os filtros** repõe todos os ramos e conserva o idioma e os países selecionados.

A pesquisa de antepassados na roda mantém a pessoa no centro. Procura nomes completos ou parciais sem distinguir maiúsculas nem acentos. A lista apresenta um resultado por posição Sosa. Clique ou use as setas e prima Enter para destacar essa posição e abrir a ficha. Se estiver além das gerações visíveis, pode mostrar mais gerações. Escape fecha a lista. Limpar a pesquisa conserva os restantes filtros. As pessoas vivas ocultadas ficam fora da pesquisa e da contagem.

## Países e territórios históricos

Em **História**, pode escolher os catálogos de França, Reino Unido e Irlanda, Bélgica e Internacional. A seleção de países é independente do idioma. Um acontecimento presente em vários catálogos aparece uma única vez.

**Com vida durante… (história)** verifica as datas. A opção de presença no território verifica também se o lugar de nascimento ou óbito pertencia ao território **naquela época**. O lugar de nascimento é um indício sobre a presença nesse território. Pode incluir lugares incertos. Os acontecimentos internacionais dispensam o critério territorial.

## Implexos

Há um implexo quando descende do mesmo antepassado por vários ramos. No menu **Vista**, o modo **Implexos** reúne as ocorrências da pessoa numa única célula. **Sosa clássico** apresenta cada posição numerada separadamente. A ficha indica os caminhos Sosa. A vista agrupada pode reorganizar os ramos.

Quando dois ou mais filhos da roda partilham ambos os progenitores, uma linha comum liga os pais e dela parte uma seta para cada filho. Outras ligações podem aparecer como faixas individuais. Os indicadores ★ e ! referem-se ao respetivo caminho. Em **Filtros**, selecione **Implexos** para destacar os caminhos desde os antepassados comuns até ao filho em que os ramos se voltam a unir. Ao desmarcar, o destaque violeta desaparece e a vista e as ligações mantêm-se. O agrupamento baseia-se nos registos do GEDCOM. Dois registos distintos mantêm células separadas, ainda que os nomes e as datas coincidam.

## Imprimir e exportar

Abra a função de impressão e exportação na parte superior da roda. Pode gerar um PDF ou um SVG. Antes de partilhar, confirme as opções de ocultação das pessoas vivas. Uma roda guardada em HTML pode conter dados privados. Consulte as [instruções de impressão e exportação em inglês](docs/EXPORT.en.md).

## Modo avançado com Python

Descarregue o ZIP do ramo `main` no menu **Code** do GitHub. Descomprima-o numa pasta de trabalho privada e instale [Python 3](https://www.python.org/downloads/). Execute **lancer.command** no macOS ou **lancer.bat** no Windows. Num terminal aberto nessa pasta também pode executar `python3 disque.py` no macOS ou `py -3 disque.py` no Windows.

A versão de terminal deste repositório está disponível em francês e inglês. Escolha 1 ou 2, procure **François Exemple**, confirme o número e responda «o» em francês ou «y» em inglês para utilizar o exemplo. Prima Enter para saltar a configuração do Obsidian. O navegador abre **disque.html**. Para mudar o idioma pode usar `--fr`, `--en` ou a opção `"langue"` em **reglages.json**.

### A sua árvore com Python

Descomprima outra cópia fora do repositório e coloque aí uma cópia do seu GEDCOM. Guarde um único GEDCOM pessoal nessa pasta e confirme o nome do ficheiro proposto. Escolha a pessoa no centro e responda às perguntas sobre pessoas vivas e Obsidian. A cada execução, **disque.html** é atualizado e as definições guardadas são reutilizadas. Para voltar a responder às perguntas, mude o nome de **reglages.json**.

### Notas de investigação e Obsidian

A integração com o Obsidian é opcional. Comece por um cofre de teste. Os números Sosa das notas referem-se à pessoa que está no centro da investigação. Com um cofre já configurado, **modifier.command**, **modifier.bat** ou `python3 compagnon.py` abrem a edição local. Reveja a pré-visualização antes de confirmar. O serviço funciona apenas no seu computador. Termine-o quando acabar de editar. Pode continuar a abrir **disque.html** no navegador.

Consulte o [guia de edição e restauro](GUIDE.en.md#editing-research-from-the-disk), o [caderno de investigação](docs/CARNET.en.md) e o [guia de edição da árvore e exportação GEDCOM](docs/ARBRE.en.md). Estes recursos estão em inglês.

## Comunicar um problema ou sugerir uma melhoria

Abra **Comunicar um problema / Sugerir uma melhoria**. Escolha o motivo, preencha e reveja o texto e, em seguida, copie-o ou guarde-o. Cabe-lhe decidir se o envia e a quem. Retire nomes privados, datas e caminhos de ficheiros pessoais. Se possível, reproduza o problema com a árvore fictícia. No modo Python, `python3 disque.py --report=problem` também mostra o modelo no terminal.
