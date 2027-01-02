# São José dos Campos para Assetto Corsa

[English version](README.en.md)

Um mapa das ruas reais de São José dos Campos para dirigir no Assetto Corsa, com trânsito. O centro da cidade está sendo terminado primeiro, loja por loja,
antes de o resto da cidade receber o mesmo cuidado. O projeto está em andamento: já roda no jogo, mas ainda não há download.

São três versões:

- **Centro** (`centro`): as ruas em volta da Praça Afonso Pena em todos os detalhes e os bairros vizinhos: São Dimas, Vila Adyana, Jardim Esplanada, Vila Ema, e as avenidas São João, José Longo, Adhemar de Barros, Nove de Julho, Anchieta e Barão do Rio Branco. São 229 km de vias e cerca de 2.100 prédios desenhados a partir de fotos das ruas.
- **Estrada Velha** (`slice`): a estação de trem, a Av. Sebastião Gualberto, a Av. Juscelino Kubitschek passando pelo Morro do Regaço
  e pelo Hospital Municipal, e a volta até a Dutra, com as ruas ao redor.
- **Cidade inteira** (`routes`): todas as ruas do centro, as principais vias da Zona Sul, a Dutra de ponta a ponta na cidade, a Tamoios, a Carvalho Pinto, as duas pontas da Estrada Velha e a Jorge Zarur
  até o Urbanova, com as ruas vizinhas. Inclui a primeira área.

## Imagens

Feitas dentro do jogo, com Custom Shaders Patch e Pure.

| ![Edifício Mário Covas, na esquina da Rua Rubião Júnior](docs/pictures/mario_covas.jpg) | ![Mercado Municipal](docs/pictures/mercado.jpg) |
|---|---|
| Edifício Mário Covas, na esquina da Rua Rubião Júnior | Mercado Municipal |
| ![Igreja Matriz](docs/pictures/matriz.jpg) | ![Igreja São Benedito](docs/pictures/sao_benedito.jpg) |
| Igreja Matriz | Igreja São Benedito |
| ![A antiga biblioteca, Rua Quinze de Novembro](docs/pictures/biblioteca.jpg) | ![Unidade de Especialidades de Saúde](docs/pictures/ues.jpg) |
| A antiga biblioteca, Rua Quinze de Novembro | Unidade de Especialidades de Saúde |
| ![Terminal Central, com um dos ônibus da cidade](docs/pictures/terminal.jpg) | ![Igreja Presbiteriana](docs/pictures/presbiteriana.jpg) |
| Terminal Central, com um dos ônibus da cidade | Igreja Presbiteriana |
| ![A torre do mural, depois do Shopping Centro](docs/pictures/mural.jpg) | ![Hotel Dan Inn](docs/pictures/hotel_dan_inn.jpg) |
| A torre do mural, depois do Shopping Centro | Hotel Dan Inn |
| ![Lojas na Rua Quinze de Novembro](docs/pictures/quinze.jpg) | ![Rua Quinze de Novembro, o outro lado](docs/pictures/quinze_sorria.jpg) |
| Lojas na Rua Quinze de Novembro | Rua Quinze de Novembro, o outro lado |

## Como é feito

Os scripts em `pipeline/` transformam dados abertos de mapas em arquivos de pista do Assetto Corsa. Os downloads e o resultado da montagem ficam fora do repositório.

Na ordem em que rodam:

1. `fetch_osm.py` baixa ruas, prédios e uso do solo do OpenStreetMap, e do Overture Maps os prédios que faltam lá. Depois, `fetch_heights.py` mede a altura de cada prédio.
2. `network.py` transforma as ruas mapeadas em eixos de pista com faixas, larguras e limites de velocidade.
3. `heights.py` dá a cada rua uma altura suave, com vão livre onde uma passa sobre a outra.
4. `lanes.py` grava as faixas, os cruzamentos e os semáforos que o trânsito segue.
5. `mesh.py` constrói o terreno, as pontes, a sinalização, os prédios, as árvores e os postes de luz (com apoio de `surface.py` e `textures.py`). `skin.py` aplica as superfícies fotográficas e consegue trocá-las em modelos prontos em um minuto.
6. `export.py` monta a pista e, nas pistas de teste mais antigas, adapta uma cópia local do modo de trânsito delas.

`solids.py` transforma scripts do [Sculta](https://github.com/wrong-nebula/sculta) em peças para os marcos da cidade (o programa `sculta` precisa estar no PATH). `detail.py`, `fronts.py` e `survey.py` acrescentam o que se sabe rua por rua nas áreas modeladas em todos os detalhes, por enquanto o centro.

`tools/street_names.py`, `street_photos.py`, `street_items.py` e `street_draw.py` servem para desenhar as fachadas das lojas de uma rua a partir de fotos. A skill `survey-street` explica os passos.

Para montar o mapa, desenhar uma rua ou ajudar de outra forma, comece pelo [CONTRIBUTING.md](CONTRIBUTING.md) (em inglês).

`kn5.py` lê e grava o formato de modelos do jogo. Para conferir os resultados sem abrir o jogo: `simulate.py`, `sim_all.sh` e `scan.sh` simulam o
trânsito, `routes.py` prova que as rotas principais se conectam, `render.py` gera imagens dos modelos no Blender, `plot.py` desenha as faixas e `overlay.py` as desenha sobre uma foto aérea.

## Qual é a precisão

O centro é modelado com muito mais detalhe que o resto, como uma pista própria e menor (`centro`):

- A largura das ruas é medida entre os prédios dos dois lados, onde o mapa permite.
- Outros 5.700 prédios, na maioria casas, têm andares, cores e letreiros lidos em fotos das ruas, a maioria de 2021 em diante. Alguns letreiros podem ter sido lidos errado ou ser da loja ao lado. Prédios que não aparecem em nenhuma foto imitam o visual de um vizinho e ficam sem letreiro.
- Cerca de 2.260 prédios das ruas de comércio são desenhados parede por parede a partir de fotos, a maioria de 2021, com letreiros, marquises, portas de aço e janelas (`survey/centro/fronts.json`). Lojas que mudaram desde então aparecem como eram. Letreiros ilegíveis viram barras lisas em vez de um nome inventado. O que fica atrás do vidro é deduzido do letreiro: um balcão na lanchonete, roupas na loja de roupas. A origem dos logotipos está em `assets/logos/SOURCES.md`.
- Algumas ruas não têm fotos que sirvam, então suas lojas não foram desenhadas: parte do calçadão da Rua Sete de Setembro, a Rua Francisco Rafael, a Rua Castro Alves e algumas outras.
- Faixas de pedestres e semáforos ficam onde estão mapeados. Os postes ficam onde as fotos mostram ou, onde não há informação, a distâncias regulares.
- Cerca de quarenta marcos da cidade são modelados um a um, entre eles o Bar do Coronel, o Cemitério Padre Rodolfo Komórek, o Parque Santos Dumont, o Parque Vicentina Aranha e a Catedral de São Dimas. Os postos de gasolina têm as cores da sua bandeira.
- Os bairros fora do centro antigo são mais novos: foram conferidos em imagens renderizadas, mas ainda não no jogo. As ruas residenciais desses bairros só foram levantadas em parte.

No resto da cidade:

- O traçado, o sentido e o nome das ruas vêm do OpenStreetMap.
- A maior parte do número de faixas e dos limites de velocidade não está mapeada, então são valores típicos para cada tipo de via.
- As alturas do terreno vêm de um modelo de satélite de 30 m. Os morros estão no lugar certo, mas inclinações exatas e guias são estimativas.
- O Arco da Inovação tem a posição e a altura mapeadas. A espessura das pernas e o número de estais foram avaliados por fotos.
- Uma das alças do Arco foi deslocada 3 m em relação ao mapa, o que combina com a foto aérea e a mantém fora da Avenida Jorge Zarur.
- Cinco junções entre ruas e pontes ainda têm um degrau de 50 a 70 cm. `sweep.py` lista quais são.
- A altura da maioria dos prédios é medida por satélite. As fachadas são genéricas, exceto nos marcos modelados.
- As superfícies de chão, parede, telhado e folhas são fotos de materiais parecidos, não da própria cidade.

## Trânsito

O centro usa o nosso próprio trânsito (`traffic/`): carros, picapes, vans, caminhões e os ônibus da cidade seguem as faixas, mantêm distância, dão a preferência e param nos mesmos semáforos que você vê. Os carros são os que mais aparecem nas fotos das ruas da cidade, do Gol ao Renegade, modelados por nós e sem emblemas. De vez em quando passa um clássico: Fusca, Brasília, Gol quadrado ou Vectra. Ninguém para em cima da faixa de pedestres, e os veículos são sólidos: a batida é sentida no volante. Foi escrito do zero. Já rodou no jogo; os carros, a regra da faixa de pedestres e as colisões são mais novos e, por enquanto, só passaram nos testes fora dele.

![Gol quadrado, Vectra, Fusca e Brasília](docs/pictures/classic_cars.jpg)

Gol quadrado, Vectra, Fusca e Brasília: imagens dos modelos, feitas fora do jogo.

As pistas de teste mais antigas (Estrada Velha e as rodovias) ainda usam o modo de trânsito do [AC-Sao-Paulo](https://github.com/lleonardos/AC-Sao-Paulo), de Lorenzo Leonardos, adaptado a elas. Os arquivos dele não estão neste repositório, porque foram publicados sem licença.

## Dados

<a id="credits"></a>

Ruas e prédios: © colaboradores do OpenStreetMap, [ODbL](https://www.openstreetmap.org/copyright).

Outros prédios: [Overture Maps Foundation](https://overturemaps.org), a partir do Google Open Buildings (CC BY 4.0) e do Microsoft ML Buildings (ODbL). A lista de lugares deles ([CDLA Permissive 2.0](https://cdla.dev/permissive-2-0/), em parte da Foursquare, Apache 2.0) ajudou a ler os letreiros nas fotos.

Altura dos prédios: [Google Open Buildings 2.5D Temporal](https://sites.research.google/gr/open-buildings/temporal/) (CC BY 4.0), 2023, corrigida com o número de andares mapeado.

Os marcos e o mobiliário urbano foram modelados a olho a partir de fotos das ruas; nenhuma foto de rua faz parte do mapa. [Mapillary](https://www.mapillary.com) (CC BY-SA 4.0): and_eng, asturksever, marceloreis, marciosampaio, nathancruz77, pingflood, thierryajeaniphone, viniciuscsf, yaf1. Wikimedia Commons: Ajmcbarreto, basiliovideo, Camila Santana, Carlos de Paula, Cecilia Heinen, Elias muller, Jaqueline Arashida, Monimach, Parque Vicentina Aranha, Paulo José Silva Ferraz, Paulo Roberto de Souza, PauloMSimoes, Photograph by Mike Peel (www.mikepeel.net)., Rogermatarazzo, Samuel Yamin, Themium, Vrsooo, Wilson Neves de Miranda.

Superfícies: digitalizações fotográficas do [ambientCG](https://ambientcg.com) (CC0).

Árvores: modelos feitos a partir de digitalizações CC0 do [Poly Haven](https://polyhaven.com). Elas ficam onde o OpenStreetMap e o mapa de altura
das copas mostram: Meta and World Resources Institute (WRI), 2024, High Resolution Canopy Height Maps (CHM), source
imagery for CHM © 2016 Maxar, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), obtido no
[Registry of Open Data](https://registry.opendata.aws/dataforgood-fb-forests).

Ônibus: modelos próprios da frota da cidade, desenhados a partir de fotos de divulgação da prefeitura. Nenhuma foto faz parte deles.

Relevo: modelo de elevação Copernicus GLO-30, © DLR e.V. 2010-2014 e © Airbus Defence and Space GmbH 2014-2018, fornecido
pelo programa Copernicus, da União Europeia e da ESA.

## Licença

Use, modifique e compartilhe, mantendo os créditos acima. O código é [MIT](LICENSE); os dados sobre a cidade são ODbL, como o OpenStreetMap; imagens e modelos são CC BY 4.0. Os logotipos das lojas pertencem aos seus donos. Detalhes em [LICENSING.md](LICENSING.md) (em inglês).
