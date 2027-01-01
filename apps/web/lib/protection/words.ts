/** `Nome do Cliente`, `nome_cliente` and `nomeCliente` give the same words. */
export function words(text: string): string[] {
  return split(
    text
      .replace(/(\p{Ll})(\p{Lu})/gu, "$1 $2")
      .replace(/(\p{Lu})(\p{Lu}\p{Ll})/gu, "$1 $2")
  )
}

const split = (text: string) =>
  plain(text)
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean)

/** Lower case, without accents. */
export function plain(text: string): string {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
}

/** How two spellings of one name are compared. */
export const nameKey = (text: string) => split(text).join(" ")

/**
 * Common first names in Brazil. They only settle doubts: a column called `nome` may hold
 * people or products. Names that are also everyday words (Rosa, Vitória, or Marco, which is
 * how `março` looks without the accent) are out.
 */
const FIRST_NAMES = new Set(
  `
  abel abraao adalberto adao adelaide adelia adelina adelino ademar ademir adilson adriana
  adriane adriano adrielle agatha agnaldo agnes ailton aislan alana alberto alessandra
  alessandro alex alexandra alexandre alexsandro alice aline alisson allan alvaro amanda
  amelia ana anderson andre andrea andreia andressa andreza angela angelo anita anna anthony
  antonia antonio aparecida aparecido arlete arlindo armando arnaldo arthur artur augusto
  aurea barbara beatriz benedita benedito benicio benjamin bernardo betania bianca breno
  bruna bruno caio camila camilla carina carla carlos carmem carmen carolina caroline cassia
  cassio catarina cauã caua cecilia celia celina celio celso cesar cezar cicera cicero cintia
  clarice clarissa claudete claudia claudinei claudio cleber cleide cleiton cleonice cleusa
  clovis cristiana cristiane cristiano cristina cynthia daiana daiane dalila dalva damiao
  daniel daniela daniele danielle danilo dario davi david debora deise denis denise denilson
  diana diego dilma dinora diogo dirce djalma domingas douglas dulce eder ederson edgar edilene
  edilson edimar edina edinaldo edison edivaldo edmar edmilson edmundo edna ednaldo edson
  eduarda eduardo elaine elaine eleonora eliana eliane elias eliete elis elisa elisabete
  elisangela eliseu elizabete elizabeth elizangela eloa eloisa elton elza emanuel emanuela
  emanuele emerson emilia emilly emily enzo erica erick erik erika ester esther eugenia
  eugenio eunice evandro evelyn everaldo everton fabiana fabiane fabiano fabio fabiola
  fabricio fatima felipe fernanda fernando filipe flavia flavio francieli francielle francine
  francisca francisco franciele fred frederico gabriel gabriela gabrielle gabrielly geisa
  genilson genivaldo george geovana geraldo gerson gilberto gilmar gilson giovana giovanna
  giovanni gisele giselle giulia gleice graziela guilherme gustavo heitor helena helio heloisa
  henrique henry herbert hilda hugo humberto iara igor ilda ines ingrid iolanda iracema irene
  iris isaac isabel isabela isabella isabelle isadora isaias ismael israel italo ivan ivana
  ivanilda ivete ivone ivonete izabel jacqueline jaime jair jairo janaina jandira jane janete
  jaqueline jeferson jefferson jessica joana joao joaquim joaquina joel jonas jonatas jonathan
  jorge jose joseane josefa josiane josue joyce juan jucilene juliana juliane juliano julia
  julio jurandir juraci jussara karen karina karine karla katia kauan kaua kelly kevin
  laercio laio lais lara larissa laura lauro lavinia leandro leila leonardo leonice leonor
  leticia lia liliana liliane livia lorena lorenzo lourdes luan luana lucas lucca lucia
  luciana luciane luciano lucieli luciene lucineia lucio luis luisa luiz luiza luzia magali
  magda maiara maicon manoel manuel manuela marcela marcelo marcia marcio marcos margarete
  margarida maria mariana mariane marilda marilene marilia marina marinalva mario marisa maristela
  mariza marlene marli marlon marta matheus mateus maura mauricio mauro maxwell mayara
  melissa michael michel michele michelle miguel milena milton mirela miriam moacir moises monica
  monique murilo nadia nair natalia natanael natasha nathalia neide nelson neusa neuza nicolas
  nicole nicoly nilson nilton nilza nivaldo noemi odair odete olga olivia orlando
  osmar osvaldo oswaldo otavio pablo paloma pamela patricia paula paulo pedro pietra pietro
  poliana priscila priscilla rafael rafaela raiane raimunda raimundo ramon raquel raul
  rayane rebeca regiane reginaldo reinaldo renan renata renato ricardo rita roberta roberto
  robson rodolfo rodrigo rogerio romario romulo ronaldo ronan rosana rosane rosangela
  roseli rosemary rosilda rosilene rosimeire ruan rubens rute ruth sabrina samanta samara
  samuel sandra sandro sara sarah sebastiana sebastiao selma sergio severina severino sheila
  sidnei sidney silmara silvana silvia silvio simone solange sonia sophia sofia stefany
  stella stephanie sueli suellen suely suzana tainara taina tais talita tamires tania
  tatiana tatiane telma teresa tereza terezinha thais thales thaynara theo thiago tiago tomas
  ubirajara valdeci valdemar valdir valentina valeria valmir vanda vanderlei vanessa vania
  vera veronica vicente victor vilma vinicius virginia vitor vivian viviane wagner waldir
  walter wanderley wanderson wanessa washington wellington welington wesley william willian
  wilson yago yara yasmin yuri zelia zilda
  `
    .trim()
    .split(/\s+/)
    .map(plain)
)

export const isFirstName = (word: string | undefined) =>
  word !== undefined && FIRST_NAMES.has(word)

/** The most common surnames in Brazil, for people whose first name is not in the list above. */
const SURNAMES = new Set(
  `
  silva santos oliveira souza sousa rodrigues ferreira alves pereira lima gomes costa ribeiro
  martins carvalho almeida lopes soares fernandes vieira barbosa rocha dias nascimento andrade
  moreira nunes marques machado mendes freitas cardoso ramos goncalves santana teixeira araujo
  pinto moura cavalcante cavalcanti correia correa castro melo mello azevedo batista campos
  monteiro reis borges medeiros farias pires miranda guimaraes barros duarte cunha siqueira
  nogueira tavares macedo xavier coelho bezerra figueiredo queiroz assis fonseca amaral neves
  pacheco aguiar leite menezes magalhaes brito peixoto viana rezende morais moraes braga
  `
    .trim()
    .split(/\s+/)
)

/** "Jucineide Silva": two words or more, and one of them is a common name or surname. */
export function looksLikeFullName(text: string): boolean {
  const [first, ...others] = words(text)
  return (
    others.length > 0 &&
    (isFirstName(first) || others.some((word) => SURNAMES.has(word)))
  )
}
