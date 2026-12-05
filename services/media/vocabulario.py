"""Dicionários PT -> queries visuais EN usados na geração de queries do Pexels."""

from typing import Dict, List


# Dicionário PT -> lista de queries visuais em inglês (Fase 3): usado por
# `_gerar_queries_visuais()` (seção 0, PexelsMediaProvider) para converter
# palavras do roteiro em buscas que realmente retornam imagens relevantes
# no Pexels — em vez da palavra isolada em português (que, sozinha, é
# ambígua ou pouco pesquisada no banco: "aneis", "saturno" sozinhos
# retornam muito menos/pior que "saturn rings"). Cada entrada tem de 2 a 4
# variações para dar diversidade de material entre B-rolls do mesmo tema.
# Deliberadamente uma heurística por dicionário (sem IA/embeddings) — fora
# de escopo desta fase, e desnecessário para o resultado pedido.
TERMOS_VISUAIS_PT_EN: Dict[str, List[str]] = {
    # Espaço / astronomia
    "saturno": ["saturn planet", "saturn rings", "planet rings", "solar system"],
    "jupiter": ["jupiter planet", "gas giant planet", "solar system"],
    "marte": ["mars planet", "red planet", "mars surface"],
    "lua": ["moon surface", "full moon", "moon night sky"],
    "sol": ["sun solar flare", "sunrise sky", "sun close up"],
    "terra": ["planet earth space", "earth from space"],
    "estrela": ["stars night sky", "starry sky"],
    "estrelas": ["stars night sky", "starry sky", "galaxy stars"],
    "galaxia": ["galaxy space", "milky way night sky"],
    "universo": ["universe space", "deep space stars", "galaxy space"],
    "planeta": ["planet space", "solar system planet"],
    "asteroide": ["asteroid space", "asteroid field"],
    "cometa": ["comet space", "comet night sky"],
    "buraco": ["black hole space", "space vortex"],
    "foguete": ["rocket launch", "space rocket"],
    "astronauta": ["astronaut space", "astronaut spacewalk"],
    "satelite": ["satellite space", "satellite orbit earth"],
    "nasa": ["nasa space", "space exploration"],
    "gravidade": ["zero gravity space", "gravity space"],
    # Oceano / vida marinha
    "oceano": ["ocean underwater", "deep ocean", "ocean waves aerial"],
    "mar": ["sea waves", "ocean sea aerial"],
    "baleia": ["blue whale", "whale underwater", "ocean whale", "marine life"],
    "cachalote": ["sperm whale underwater", "sperm whale", "whale echolocation", "sperm whale ocean"],
    "orca": ["orca whale underwater", "killer whale ocean"],
    "tubarao": ["shark underwater", "shark ocean"],
    "golfinho": ["dolphin underwater", "dolphin ocean"],
    "polvo": ["octopus underwater", "octopus ocean"],
    "peixe": ["fish underwater", "fish swimming ocean"],
    "recife": ["coral reef underwater", "coral reef ocean"],
    # Natureza / geografia
    "floresta": ["forest aerial", "forest trees", "rainforest"],
    "deserto": ["desert dunes", "desert landscape"],
    "montanha": ["mountain landscape", "mountain range aerial"],
    "vulcao": ["volcano eruption", "volcano lava"],
    "gelo": ["ice glacier", "ice landscape"],
    "glaciar": ["glacier ice", "glacier landscape aerial"],
    "terremoto": ["earthquake damage", "seismic disaster"],
    "tempestade": ["storm clouds", "thunderstorm lightning"],
    "relampago": ["lightning storm", "lightning strike sky"],
    "furacao": ["hurricane satellite", "storm clouds aerial"],
    "cachoeira": ["waterfall nature", "waterfall aerial"],
    # Ciência / corpo humano
    "dna": ["dna strand", "dna helix science"],
    "celula": ["human cell microscope", "cell biology animation"],
    "cerebro": ["human brain", "brain science"],
    "coracao": ["human heart", "heartbeat medical"],
    "atomo": ["atom science", "atom particle animation"],
    "molecula": ["molecule science", "chemistry molecule"],
    "virus": ["virus microscope", "virus cell"],
    "bacteria": ["bacteria microscope", "bacteria cell"],
    # Animais terrestres / dinossauros
    "dinossauro": ["dinosaur fossil", "dinosaur animation"],
    "leao": ["lion wildlife", "lion savanna"],
    "elefante": ["elephant wildlife", "elephant savanna"],
    "tigre": ["tiger wildlife", "tiger jungle"],
    "urso": ["bear wildlife", "bear forest"],
    "aranha": ["spider macro", "spider web"],
    "formiga": ["ant macro", "ant colony"],
    "abelha": ["bee macro", "bee flower"],
    # Tecnologia
    "robo": ["robot technology", "robotics"],
    "inteligencia": ["artificial intelligence technology", "ai technology"],
    "computador": ["computer technology", "computer chip"],
    "internet": ["internet network technology", "data network"],
}

# Conceitos CONTEXTUAIS (Fase 2.1): diferente de TERMOS_VISUAIS_PT_EN (uma
# entidade nomeada específica), aqui a chave é uma palavra-gatilho —
# substantivo genérico, adjetivo/qualificador ou verbo de ação — que por
# si só já indica um CONCEITO visual, mesmo sem nenhuma entidade nomeada
# por perto no trecho. É o que resolve o caso relatado na Fase 2.1: o
# trecho "uma criatura real, que navega pelas profundezas" não menciona
# nenhum animal específico (nada bate em TERMOS_VISUAIS_PT_EN), mas
# "criatura"/"navega"/"profundezas" já bastam para produzir queries
# compostas e visuais como "deep sea creature" — em vez de cair nas
# palavras soltas em português que sobrariam do roteiro ("estamos",
# "falando", "monstro"). Usada como 2ª camada em `_gerar_queries_visuais`,
# só depois das entidades diretas — ver comentário lá para a ordem de
# prioridade completa. Mesma lógica de "português -> conceito em inglês
# composto", só que no nível do CONCEITO em vez da ENTIDADE.
CONCEITOS_CONTEXTUAIS_PT_EN: Dict[str, List[str]] = {
    # Criatura/monstro sem nome específico (contexto: mar/profundezas)
    "criatura": ["deep sea creature", "ocean creature underwater", "sea creature swimming"],
    "monstro": ["deep sea creature", "sea monster silhouette underwater"],
    "predador": ["ocean predator", "marine predator underwater"],
    # Profundidade / ambiente
    "profundezas": ["deep ocean", "deep sea underwater"],
    "profundo": ["deep ocean", "deep underwater"],
    "profunda": ["deep ocean", "deep underwater"],
    "abismo": ["deep sea abyss", "ocean trench underwater"],
    # Perigo / letalidade
    "perigoso": ["dangerous marine animal", "dangerous ocean animal"],
    "perigosa": ["dangerous marine animal", "dangerous ocean animal"],
    "perigosos": ["dangerous marine animal", "dangerous ocean animal"],
    "mortal": ["deadly ocean creature", "dangerous marine animal"],
    "mortais": ["deadly ocean creature", "dangerous marine animal"],
    "veneno": ["venomous animal", "poisonous creature"],
    "venenoso": ["venomous animal underwater", "poisonous creature"],
    "venenosa": ["venomous animal underwater", "poisonous creature"],
    # Ações visuais (item 7 da Fase 2.1)
    "nada": ["marine animal swimming", "ocean creature swimming underwater"],
    "nadar": ["marine animal swimming", "ocean creature swimming underwater"],
    "nadando": ["marine animal swimming", "ocean creature swimming underwater"],
    "navega": ["ocean creature swimming", "underwater creature moving"],
    "navegando": ["ocean creature swimming", "underwater creature moving"],
    "atacando": ["predator attack ocean", "shark attack underwater"],
    "ataque": ["predator attack ocean", "shark attack underwater"],
    "atacar": ["predator attack ocean", "shark attack underwater"],
    "correndo": ["person running", "running motion"],
    "correr": ["person running", "running motion"],
    "voando": ["bird flying sky", "flying animal wings"],
    "voar": ["bird flying sky", "flying animal wings"],
    "decolando": ["rocket launch", "rocket liftoff"],
    "decolagem": ["rocket launch", "rocket liftoff"],
    "explodindo": ["explosion slow motion", "explosion close up"],
    "explosao": ["explosion slow motion", "explosion close up"],
    # Qualificadores gerais (item 4/13)
    "gigante": ["giant animal", "massive creature"],
    "gigantesco": ["giant animal", "massive creature"],
    "minusculo": ["microscopic close up", "tiny creature macro"],
    "misterioso": ["mysterious underwater scene", "mysterious dark ocean"],
    "misteriosa": ["mysterious underwater scene", "mysterious dark ocean"],
    "escuro": ["dark ocean underwater", "deep dark sea"],
    "escura": ["dark ocean underwater", "deep dark sea"],
    "antigo": ["ancient ruins", "ancient artifact"],
    "antiga": ["ancient ruins", "ancient artifact"],
    "esconde": ["hidden underwater mystery", "deep ocean mystery"],
    "escondido": ["hidden underwater mystery", "deep ocean mystery"],
    "arma": ["dangerous marine animal", "ocean predator"],
    "armas": ["dangerous marine animal", "ocean predator"],
}

# Fallback genérico (Fase 2.1): usado APENAS quando nenhuma palavra do
# trecho bate em `TERMOS_VISUAIS_PT_EN` nem em
# `CONCEITOS_CONTEXTUAIS_PT_EN` — ou seja, quando não há absolutamente
# nada de visual reconhecível no texto (ex.: trecho só com conectivos).
# Sempre queries compostas e em inglês — NUNCA mais uma palavra solta em
# português como acontecia antes desta fase (a causa raiz do bug
# relatado: "estamos", "corpo", "morte" chegando ao Pexels como query).
PEXELS_QUERIES_FALLBACK_GENERICAS: List[str] = [
    "nature landscape",
    "abstract background loop",
    "cinematic slow motion",
    "city time lapse",
]




# ===========================================================================
# 0. BIBLIOTECA DE MÍDIA (MediaProvider + MediaManager)
# ===========================================================================
# Arquitetura (Fase 6):
#
#   MediaManager
#         │  (nunca toca disco nem API diretamente)
#         ▼
#   MediaProvider  (interface)
#         │
#         ├──── LocalMediaProvider   (Fase 5 — migrado sem mudança de comportamento)
#         └──── PexelsMediaProvider  (Fase 6 — novo)
#
# O MediaManager decide COMO escolher (histórico, evitar repetição,
# fallback entre providers). Cada MediaProvider decide APENAS de onde a
# mídia vem e como validá-la/descartá-la. Nenhum dos dois sabe nada sobre
