# Mercusys MC510 • relatório do ensaio em RAM

**Atualização do daemon em RAM** — o operador confirmou movimento proporcional, diagonal e Stop via ONVIF na versão anterior. Informou um pedido aceito com cerca de 134 ms e outro recusado com cerca de 357 ms. A nova versão exige validação na câmera. A compilação e os testes abaixo não envolveram acesso ao dispositivo ou gravação em flash.

O alvo `make -C mc510-ptz daemon` verifica o ELF contra a release e executa `tests/age.py` com QEMU, relógio monotônico e IOCTLs simulados. O job registra os tempos e o SHA-256. O [procedimento de troca](TROCA-DAEMON.md) usa apenas o executável do novo artefato. As referências ao pacote completo e a `QEMU.txt` abaixo descrevem a entrega inicial.

O teste injeta carimbos de tempo no socket privado, verifica a aceitação aos 450 ms e exige que o watchdog pare perto dos 750 ms desde a criação. Também verifica prazo curto vencido, idade acima de 600 ms, carimbo futuro, carimbos anteriores e iguais à barreira de Stop e a sequência de 134 e 357 ms. Em separado, a regressão SOAP local com o CGI e o cliente anteriores passou, inclusive para os três AbsoluteMove seguidos de Stop e 5,1 s sem retomada.

## Proveniência

| Componente | Origem verificada |
|---|---|
| Firmware | [WLTB-Gino/thingino-firmware, mc510-profile-test](https://github.com/WLTB-Gino/thingino-firmware/releases/tag/mc510-profile-test) · `add644e019ea29e4e15d8bf0e12144244a8a7f52` |
| Imagem de 8 MiB | `thingino-mercusys_mc510_t23n_sc3332_wq9001.bin` · SHA-256 `755d2e1a1d9a4124a8f35eb41eac78da3af05545abce10d7489a217ae69243c9` |
| Cliente e daemon | [Lu-Fi/thingino-motors](https://github.com/Lu-Fi/thingino-motors/tree/c257c2d18cfc053f82d9b03948151490ab6d59d7) · `c257c2d18cfc053f82d9b03948151490ab6d59d7` com perfil MC510_RAM |
| CGI | [themactep/thingino-onvif](https://github.com/themactep/thingino-onvif/tree/2b65ea09b58779584f8d0f6fba3cea944d304907) · `2b65ea09b58779584f8d0f6fba3cea944d304907` com adaptações PTZ |
| Interface do módulo | [sstepansky/tmi8152-spi-dev](https://github.com/sstepansky/tmi8152-spi-dev/tree/4d5a666b77bc2af57cd00af20a088107c60d017e) · `4d5a666b77bc2af57cd00af20a088107c60d017e` · fontes consultados e cabeçalho usado no simulador |
| Módulo da release | SHA-256 `008b12e8d0333c3724b91d92aee5d8298ee81c5ac5886337133a46c59c98c5ec` · análise ELF e de instruções do motor.ko, sem recompilação |

A soma da imagem confere com o arquivo da release. Extraí o SquashFS no deslocamento 1966080 e verifiquei o identificador de compilação, T23N, SC3332, WQ9001 e XBurst1. Usei SDK externo Thingino GCC 16.2.0, Buildroot g91ec4879, uClibc 1.0.59, cabeçalhos JCT v1.2.1 e Mbed TLS 3.6.7, Mini-XML 4.0.4 estático. Os hashes de entrada estão em `source/sources.sha256`. A compilação usa a imagem publicada e os pacotes fixados. Não executa atualização do Buildroot ou sincronização da master.

## Diagnóstico e incompatibilidades

- A imagem traz PAN 7850, **TILT 2730**, `speed_pan=speed_tilt=430`, `invert_y=true`. O módulo também inicializa `vmaxstep=2730` e `max_speed=1000`. A descrição textual de max_speed ainda menciona 430. O JSON genérico ONVIF traz 4000 × 2000. A geometria real é decisiva. A instalação rejeita 2730, sem ajustar sysfs ou inicialização. O teste de software usou uma cópia isolada com 4200 e simulou também uma rejeição de 2730.
- A versão convencional selecionada pela receita sem WebSocket, [dcfdc274](https://github.com/thingino/thingino-motors/blob/dcfdc27473d23a528e7bb57407fbc242de9b7053/src/motor-daemon.c), abre uma thread por movimento. No caminho sem aceleração, `run_profiled_move` verifica a geração antes de `motor_steps_impl`, que espera até cinco segundos sem nova verificação antes de MOVE. O alvo absoluto já foi convertido em delta quando a thread espera. Isso explica como um delta antigo pode entrar depois de Stop. É uma hipótese baseada no código e no relato. A corrida original não foi reproduzida em hardware.
- O fork Lu-Fi reduz o problema com um único slot substituível, contador de geração e espera interrompível. Contudo a verificação e o envio não são atômicos, o worker pode sair por timeout e o Stop original é assíncrono. `motor_ctl_vector` não está no protocolo CLI convencional. O cliente original ainda acrescenta um booleano ao fim da estrutura lida pelo servidor. O ensaio usa estruturas comuns, pacote único e confirmação via AF_UNIX SOCK_SEQPACKET em diretório privado, sem misturar versões.
- A CGI 2b65ea0 lê e usa `move_x_speed`, `move_y_speed` e `move_both_speed` em `conf.c` e `ptz_service.c`. O fork usa coordenadas lógicas de entrada e saída. A adaptação retira a segunda inversão da CGI e mantém no daemon a transformação do fork, incluindo os flips lidos de prudynt. Verificar os sentidos fisicamente.
- No TMI8152, o monitor lê a fase a cada 100 ms e pode confirmar o destino após duas leituras estáveis. O contador retornado por STATUS não é uma posição instantânea durante o movimento. A velocidade é tabelada e aplicada no início de MOVE. STOP soma a fase atual ao contador, por isso a implementação evita STOP duplicado em repouso. O código do driver não propaga todas as falhas SPI. Resta uma possível corrida entre o monitor do kernel e STOP. Não há garantia de que o contador reflita a posição mecânica após escorregamento ou choque.

## IOCTLs na ABI efetiva

| Código | Dados | Resultado |
|---|---|---|
| 0x01 STOP | sem carga | Usado para ambos os eixos, com releitura de estado |
| 0x02 RESET | 16 bytes | Existe, excluído do ensaio |
| 0x03 MOVE | X e Y relativos, 8 bytes | Usado uma vez por movimento novo |
| 0x04 GET_STATUS | 28 bytes, inclusive máximos e inversão | Usado para validar e obter posição |
| 0x05 SPEED | inteiro, 4 bytes | Existe, sem fallback que perderia a proporção na diagonal |
| 0x06 GOBACK | sem carga | Existe, excluído do ensaio |
| 0x07 CRUISE | sem implementação no switch do TMI | Incompatível, não emitido |
| 0x08 SPEED_AXIS | dois inteiros, 8 bytes | Compatível, aplicado imediatamente antes de MOVE |

Os tamanhos foram comparados ao cabeçalho e ao módulo extraído. O daemon verifica os tamanhos em tempo de compilação. O TMI divide o módulo dos deslocamentos por 16. O daemon arredonda os deltas para dentro da faixa, em múltiplos de 16, e reserva 96 passos em cada borda. Posições absolutas nessa margem são recusadas. A margem é uma decisão experimental, sem calibração física.

## Implementação e limites

- A opção de Buildroot `BR2_PACKAGE_THINGINO_MOTORS_LUFI` separa a escolha da origem da ativação do listener. O pacote temporário é compilado pelo Makefile independente, com `WS=0 WS_TLS=0`. A compilação do perfil usa os fontes do fork com os patches em `source/patches` e as rotinas em `source/src`. O daemon reutiliza leitura de configuração, estruturas e espelhamento do fork. Um loop único substitui os workers no perfil temporário. A CLI reutiliza o formato de estado do fork. Os binários de teste formam um conjunto. Não substitua apenas um deles.
- Para cada eixo, zero significa repouso. Para valores não nulos de −1 a 1 usa-se `sinal(v) × max(50, arredondar(1000 × |v|))`. Assim 0,01 → 50, 0,1 → 100, 0,4 → 400, −0,8 → −800 e 1 → 1000. O sinal determina o deslocamento e o IOCTL recebe o módulo da velocidade. Um eixo estacionário recebe velocidade inócua de 50 e deslocamento zero. Não há zoom motorizado. Vetor nulo comanda Stop.
- O limite de 430 do JSON permanece inalterado. Para o ensaio, o caminho explícito de velocidade usa a faixa solicitada até 1000 após conferir o módulo. Em mudança de vetor, o daemon para, confirma, relê a posição e aplica a nova velocidade. Vetores idênticos em curso renovam apenas o prazo. Cada lance tem no máximo duas vezes o valor numérico da velocidade em passos e respeita a margem. Se terminar antes, o próximo comando deve iniciar outro lance. Pode haver pausa ou irregularidade. Não se presume taxa física de passos por segundo.
- O timeout monotônico de ContinuousMove é de 750 ms desde o início da CGI. Aceita `PT0.25S` e `PT00H00M05S`, limita tempos maiores e rejeita formatos não reconhecidos. Os XML de teste anunciam 0,1 a 0,75 s. Não há processo externo de sleep que possa parar o próximo movimento. O polling nominal é de 10 ms, com espera por cliente limitada a 15 ms. Essa política depende do daemon e de IOCTLs responsivos. Um processo travado ou morto pode deixar o lance finito terminar. O timeout interno padrão do módulo é de 15000 ms, configurável pela base, sem alteração aqui.
- Stop invalida comandos com carimbo anterior ou igual à conclusão local. O limite de idade passou de 350 para 600 ms. O daemon registra a primeira causa de ESTALE na ordem `barrier`, `future`, `too_old`, com idade em milissegundos. A verificação final antes do MOVE continua retornando ETIMEDOUT se o prazo vencer. A barreira cobre requisições já iniciadas pela CGI. Um pacote que só chegue ao servidor depois da parada é indistinguível de um comando novo. O perfil usa uma sessão de teste com um emissor. Stop confirma estado parado ou o backend indica erro. Falha de parada desarma novos movimentos.
- AbsoluteMove usa prazo máximo de 12 s, respeita a margem e consolida pedidos para o mesmo alvo durante o movimento, mesmo que mude a velocidade. O primeiro valor prevalece até a conclusão ou Stop. O limite pode interromper movimentos absolutos longos e lentos. O ensaio restringe as ações PTZ a consultas sem presets, AbsoluteMove, ContinuousMove e Stop. RelativeMove, homing, alterações de configuração, presets, rondas e comandos auxiliares ficam indisponíveis nesse endpoint temporário. Outros serviços ONVIF continuam nos binários originais. Não há compatibilidade do socket de ensaio com o controle Web antigo.

## Evidência e critérios restantes

`ELF.txt` compara os arquivos com os três equivalentes extraídos. Todos são ELF32 little-endian PIE, MIPS32r2, o32, hard-float double, com interpretador `/lib/ld-uClibc.so.0`. Cliente e daemon precisam de `libjct.so.1` e `libc.so.0`. A CGI também declara `libmbedcrypto.so.16` e `ld-uClibc.so.1`. As dependências transitivas e símbolos fortes foram resolvidos na imagem. Os SHA-256 estão em `SHA256SUMS` e `ram/SHA256SUMS`. O pacote interno usa tar simples. O BusyBox desta release rejeitou a opção z. O job testa a extração e as somas com o executável da própria imagem.

`QEMU.txt` registra o teste dos binários finais com QEMU mipsel, bibliotecas, BusyBox, jct.real e XML da release. As mensagens SOAP usam autenticação WS-Security de teste. Uma biblioteca de ensaio intercepta os IOCTLs do daemon e redireciona o socket. O simulador mantém o estado em movimento até STOP, sem modelar a mecânica ou o barramento SPI. Essa biblioteca não vai no pacote de RAM.

O teste partiu de X = 3925 e Y = 2100. Para o destino X = 1308, o delta −2617 resultou em um único MOVE de −2608 após quantização. Após Stop, a tentativa atrasada foi rejeitada e o registro ficou sem novos MOVE por 5,1 s. Foram exercitados os três ganchos de velocidade, os extremos, a inversão Y, as diagonais, a renovação, o vetor zero, Stop ocioso, entradas inválidas, falhas de velocidade e Stop e perda de comunicação. Os tempos medidos incluem a inicialização da CGI emulada. Confira os valores do job em `QEMU.txt`.

Não foram exercitados o servidor HTTP real, o bind mount na câmera, a troca de processos no dispositivo, o rollback físico, o módulo carregado nem a velocidade e a inércia reais. O roteiro em `README.md` inclui os critérios de interrupção. **O incidente não está encerrado.**
