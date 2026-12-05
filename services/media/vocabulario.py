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
    # Corpo humano (ampliação: causa do FALLBACK GENERICO em trechos comuns)
    "sangue": ["blood cells microscope", "human blood vein"],
    "osso": ["human skeleton bones", "bone xray"],
    "esqueleto": ["human skeleton anatomy", "skeleton bones"],
    "musculo": ["muscle anatomy", "athlete muscles training"],
    "pulmao": ["human lungs", "lungs breathing medical"],
    "estomago": ["human stomach anatomy", "digestive system"],
    "intestino": ["digestive system anatomy", "intestine medical"],
    "pele": ["human skin close up", "skin macro"],
    "olho": ["human eye close up", "eye macro"],
    "ouvido": ["human ear close up", "ear hearing"],
    "boca": ["human mouth close up", "talking mouth"],
    "dente": ["teeth dentist", "human teeth close up"],
    "cabelo": ["hair close up", "hair strands macro"],
    "mao": ["human hands close up", "hands working"],
    "sono": ["person sleeping", "sleeping bed night"],
    "sonho": ["dreaming sleep", "surreal dream clouds"],
    "estresse": ["stressed person", "stress anxiety office"],
    "ansiedade": ["anxious person", "anxiety stress"],
    "memoria": ["brain memory neurons", "memory brain science"],
    "neuronio": ["neurons brain", "neuron network animation"],
    "hormonio": ["hormones science", "medical laboratory"],
    "febre": ["thermometer fever", "sick person fever"],
    "doenca": ["sick person hospital", "medical hospital"],
    "remedio": ["medicine pills", "pharmacy medicine"],
    "vacina": ["vaccine syringe", "vaccine laboratory"],
    "medico": ["doctor hospital", "doctor medical"],
    "hospital": ["hospital corridor", "hospital medical"],
    "bebe": ["newborn baby", "baby sleeping"],
    "crianca": ["children playing", "child learning"],
    "idoso": ["elderly person", "elderly hands"],
    "dormir": ["person sleeping", "sleeping bed night"],
    "comer": ["person eating food", "eating meal"],
    "alimento": ["food ingredients", "healthy food table"],
    "comida": ["food table", "cooking food"],
    "agua": ["water drops macro", "water splash slow motion"],
    "exercicio": ["person exercising", "workout gym"],
    "procrastinar": ["procrastination person desk", "person stressed laptop"],
    "procrastinacao": ["procrastination person desk", "person stressed laptop"],
    "preguica": ["lazy person couch", "person procrastinating"],
    "humano": ["human people crowd", "people walking city"],
    "pessoa": ["people walking city", "person portrait"],
    "povo": ["people crowd", "crowd street"],
    "sorriso": ["smiling person", "smile close up"],
    "riso": ["people laughing", "laughing friends"],
    "medo": ["scared person", "fear dark"],
    "dor": ["person pain", "pain medical"],
    # Animais (ampliação)
    "cavalo": ["horse running", "horse field"],
    "cachorro": ["dog running", "dog portrait"],
    "gato": ["cat portrait", "cat close up"],
    "passaro": ["bird flying", "bird nature"],
    "ave": ["bird flying", "bird nature"],
    "aguia": ["eagle flying", "eagle close up"],
    "coruja": ["owl night", "owl close up"],
    "pinguim": ["penguin ice", "penguins antarctica"],
    "macaco": ["monkey jungle", "monkey close up"],
    "gorila": ["gorilla wildlife", "gorilla close up"],
    "lobo": ["wolf wildlife", "wolf forest"],
    "raposa": ["fox wildlife", "fox forest"],
    "girafa": ["giraffe savanna", "giraffe wildlife"],
    "zebra": ["zebra savanna", "zebra wildlife"],
    "camelo": ["camel desert", "camel walking"],
    "cobra": ["snake close up", "snake wildlife"],
    "jacare": ["crocodile water", "alligator wildlife"],
    "crocodilo": ["crocodile water", "crocodile close up"],
    "tartaruga": ["sea turtle underwater", "turtle ocean"],
    "sapo": ["frog macro", "frog nature"],
    "lagarto": ["lizard macro", "lizard nature"],
    "camaleao": ["chameleon macro", "chameleon colors"],
    "borboleta": ["butterfly macro", "butterfly flower"],
    "inseto": ["insect macro", "insect close up"],
    "mosquito": ["mosquito macro", "mosquito insect"],
    "lula": ["squid underwater", "deep sea squid"],
    "medusa": ["jellyfish underwater", "jellyfish ocean"],
    "caranguejo": ["crab beach", "crab macro"],
    "coral": ["coral reef underwater", "coral reef ocean"],
    "morcego": ["bat flying night", "bat cave"],
    "rato": ["mouse close up", "rat macro"],
    "vaca": ["cow field", "cow farm"],
    "porco": ["pig farm", "pig close up"],
    "galinha": ["chicken farm", "chicken close up"],
    "animal": ["wild animals", "wildlife nature"],
    "animais": ["wild animals", "wildlife nature"],
    "mamifero": ["wild animals", "wildlife nature"],
    # Espaço / ciência (ampliação)
    "venus": ["venus planet", "solar system planet"],
    "mercurio": ["mercury planet", "solar system planet"],
    "netuno": ["neptune planet", "solar system planet"],
    "urano": ["uranus planet", "solar system planet"],
    "orbita": ["earth orbit space", "satellite orbit earth"],
    "eclipse": ["solar eclipse", "eclipse sky"],
    "telescopio": ["telescope night sky", "telescope observatory"],
    "luz": ["light rays", "light beam dark"],
    "energia": ["energy lightning", "electric energy power"],
    "eletricidade": ["electricity sparks", "power lines electricity"],
    "magnetismo": ["magnet iron filings", "magnetic field"],
    "ima": ["magnet iron filings", "magnetic field"],
    "fisica": ["physics laboratory", "physics science"],
    "quimica": ["chemistry laboratory", "chemistry experiment"],
    "laboratorio": ["science laboratory", "scientist laboratory"],
    "cientista": ["scientist laboratory", "scientist microscope"],
    "experimento": ["science experiment", "laboratory experiment"],
    "microscopio": ["microscope laboratory", "microscope close up"],
    "fogo": ["fire flames", "fire close up"],
    "chama": ["fire flames", "candle flame"],
    "explosao": ["explosion slow motion", "explosion close up"],
    "raio": ["lightning strike sky", "lightning storm"],
    "nuvem": ["clouds sky timelapse", "clouds aerial"],
    "chuva": ["rain drops", "rain window"],
    "neve": ["snow falling", "snow landscape"],
    "vento": ["wind trees", "wind grass field"],
    "clima": ["climate weather clouds", "weather sky"],
    "ouro": ["gold bars", "gold nuggets"],
    "diamante": ["diamond close up", "diamond sparkle"],
    "metal": ["metal industry", "molten metal"],
    "petroleo": ["oil rig", "oil pumpjack"],
    "plastico": ["plastic waste", "plastic bottles"],
    "lixo": ["garbage waste", "trash pollution"],
    "rio": ["river aerial", "river forest"],
    "lago": ["lake aerial", "lake landscape"],
    "ilha": ["island aerial", "tropical island"],
    "praia": ["beach waves", "beach aerial"],
    "caverna": ["cave exploration", "cave interior"],
    "planta": ["plant growing", "plant leaf macro"],
    "arvore": ["tree forest", "tree nature"],
    "flor": ["flower macro", "flower garden"],
    "semente": ["seed germination", "seeds macro"],
    "fruta": ["fruit market", "fresh fruit"],
    # História (ampliação)
    "historia": ["old history museum", "historical ruins"],
    "guerra": ["war history", "military soldiers"],
    "soldado": ["soldiers marching", "soldier silhouette"],
    "exercito": ["army soldiers", "military troops"],
    "rei": ["castle king", "medieval castle"],
    "rainha": ["queen crown", "palace royal"],
    "imperio": ["ancient empire ruins", "ancient ruins"],
    "egito": ["egypt pyramids", "egypt ancient"],
    "piramide": ["egypt pyramids", "pyramid desert"],
    "romano": ["roman ruins", "roman colosseum"],
    "roma": ["roman colosseum", "rome ruins"],
    "grego": ["ancient greece ruins", "greek temple"],
    "castelo": ["medieval castle", "castle aerial"],
    "medieval": ["medieval castle", "medieval armor"],
    "viking": ["viking ship", "viking history"],
    "navio": ["ship ocean", "old sailing ship"],
    "pirata": ["pirate ship", "old sailing ship"],
    "mapa": ["old map", "world map"],
    "moeda": ["coins close up", "old coins"],
    "dinheiro": ["money cash", "money coins"],
    "livro": ["old books", "book pages"],
    "museu": ["museum interior", "museum artifacts"],
    "ruina": ["ancient ruins", "ruins aerial"],
    "arqueologia": ["archaeology excavation", "ancient artifact"],
    "fossil": ["dinosaur fossil", "fossil excavation"],
    "capacete": ["helmet close up", "construction helmet"],
    "mineiro": ["miners underground", "mine tunnel"],
    "mina": ["mine tunnel", "mining underground"],
    "minerio": ["mining ore", "mine excavation"],
    "carvao": ["coal mine", "coal close up"],
    "fabrica": ["factory machines", "factory production"],
    "invencao": ["inventor workshop", "invention machine"],
    "inventor": ["inventor workshop", "inventor tools"],
    "ferramenta": ["tools workshop", "hand tools"],
    "construcao": ["construction site", "building construction"],
    "ponte": ["bridge aerial", "bridge architecture"],
    "cidade": ["city aerial", "city night lights"],
    "casa": ["house exterior", "house interior"],
    "predio": ["skyscraper city", "building architecture"],
    "carro": ["car driving road", "car close up"],
    "trem": ["train railway", "train station"],
    "aviao": ["airplane flying", "airplane takeoff"],
    "bicicleta": ["bicycle riding", "bike city"],
    "relogio": ["clock ticking", "clock close up"],
    "tempo": ["clock time lapse", "time passing clock"],
    # Tecnologia (ampliação)
    "tecnologia": ["technology digital", "futuristic technology"],
    "celular": ["smartphone close up", "person using smartphone"],
    "telefone": ["smartphone close up", "person using smartphone"],
    "smartphone": ["smartphone close up", "person using smartphone"],
    "tela": ["screen glowing", "screen close up"],
    "codigo": ["programming code screen", "code typing"],
    "programador": ["programmer coding", "code typing"],
    "algoritmo": ["algorithm data visualization", "code screen"],
    "dados": ["data visualization", "data center servers"],
    "bateria": ["battery charging", "battery close up"],
    "bitcoin": ["bitcoin cryptocurrency", "cryptocurrency mining"],
    "drone": ["drone flying", "drone aerial"],
    "camera": ["camera lens close up", "camera filming"],
    "video": ["video camera filming", "film production"],
    "jogo": ["video game controller", "gaming"],
    "musica": ["music instrument", "music concert"],
    "radio": ["radio waves", "vintage radio"],
    "sinal": ["radio antenna signal", "signal waves"],
    "idioma": ["language learning", "world languages"],
    "escola": ["classroom students", "school hallway"],
    "estudo": ["student studying", "studying books"],
    "universidade": ["university campus", "university students"],
    "trabalho": ["office work", "people working office"],
    "empresa": ["office building", "business office"],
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
