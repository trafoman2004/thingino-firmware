# Relatório técnico • MC510

## Base reproduzível

| Componente | Revisão |
|---|---|
| Thingino master no início | `ee2625acb4ad077729c948c95b0fbf252b5e8872` |
| Buildroot | `91ec4879876e7f3202ee9c13e315458b57709e7a` |
| Motors V2 | `c43ccb36408587ddad3fa726d11f5d62fdedd503` |
| TMI8152 | `4d5a666b77bc2af57cd00af20a088107c60d017e` |
| ONVIF | `096344010a47fb145ee9f50743990dc8915fb676` |
| Raptor | `a5c8d70825421fb3378b5311c370fd73a4307650` |
| Linux 3.10.14 | `d600a3c668cb26e094922c717ddfb6d6111003c7` |

A ponta v2 consultada coincidia com a revisão da receita. Após aa28843 vieram 7c33188 (backends por eixo), cfed186 (sensor de referência e validade da posição) e c43ccb3 (MS419xx). Não havia revisão posterior na consulta. A implementação mc510-ptz-ram serviu de referência para idade, barreira de parada, vigilância e simulação. A branch inclui três patches aplicados nas receitas. O perfil seleciona exclusivamente vendor, sem WebSocket PTZ, com Linux 3.10.14 e uClibc.

## Caminho do comando

O CGI registra CLOCK_MONOTONIC em microssegundos antes do processamento. A CLI encaminha o instante, o vetor e o prazo ao daemon V2. O backend usa /dev/motor e o cabeçalho do próprio driver. O controle é serializado, sem uma fila de deslocamentos relativos pendentes. Os limites são 16 clientes e 2 s para clientes ociosos. O daemon trata SIGPIPE, bloqueia o arquivo PID e só aceita movimentos após a referência inicial.

| IOCTL | Valor | Argumento |
|---|---|---|
| STOP | 0x01 | sem carga |
| RESET | 0x02 | motor_reset_data, 16 bytes |
| MOVE | 0x03 | dois inteiros, 8 bytes |
| GET_STATUS | 0x04 | motor_message, 28 bytes |
| SPEED | 0x05 | inteiro, 4 bytes |
| SPEED_AXIS | 0x08 | dois inteiros, 8 bytes |

As asserções de compilação verificam códigos, tamanhos e offsets. Em GET_STATUS os campos x, y, status, speed, máximos X e Y e inversão ocupam os offsets 0, 4, 8, 12, 16, 20 e 24. Respostas com curso, sentido, posição ou estado inválidos bloqueiam o controle. STOP consulta o estado, evita reaplicar contadores em repouso e confirma a parada. Uma falha de confirmação desarma o movimento e exige diagnóstico e reinício. A consulta de estado do driver não mede fisicamente a posição do rotor. Falhas SPI internas que não chegam à interface ioctl ainda podem passar despercebidas.

- Curso de 7850 × 4200, sem inversão. GPIO 38 mantido desde o U-Boot. S59motor aguarda o driver. O daemon calibra a 430 antes de abrir o socket e usa o preset de id 0 como Home, inicialmente 3925 × 2218. Home não recalibra. Um reinício do processo inicia nova referência.
- Zero para. Os demais valores normalizados são convertidos em módulo para 50 a 1000 por eixo, sem rampa. Um vetor idêntico em andamento só renova o prazo. Cada trecho contínuo é limitado também em distância a dois segundos nominais. Ao terminar um trecho, uma nova renovação pode iniciar outro.
- A idade máxima é 600 ms e o prazo contínuo é no máximo 750 ms desde o CGI. O tempo na rede antes do CGI não entra nessa conta. O controle rejeita instantes futuros, antigos e anteriores à barreira. Atrasos do escalonador e inércia podem afetar a parada física. O limite absoluto é 12 s e o do driver é 15 s. Um percurso longo a baixa velocidade pode ser interrompido antes do destino.
- O daemon para os dois eixos e relê a posição ao mudar de comando. Deslocamentos são truncados para múltiplos de 16 na direção do destino. Resíduos menores ficam sem movimento. Adotei margem experimental de 96 passos nos extremos. Repetir o mesmo destino absoluto em andamento conserva a primeira velocidade e o prazo original. Para mudar a velocidade do mesmo destino absoluto, interrompa e solicite novamente.
- O template ONVIF mantém os comandos proporcionais. A WebUI e os auxiliares ptz-ctrl e ptz_presets usam a CLI V2. O perfil mantém Home Assistant. A descoberta HA existente não expõe controle PTZ MQTT. O sketch ONVIF_PTZ_Joystick_V2 usa renovação de 250 ms, PT0.75S e horário da câmera para WS-Security. O repositório ESP32 permaneceu intacto.

## Verificação local

[Resultados nativos](evidencias/native.txt) · [QEMU MIPS](evidencias/mips.txt) · [SOAP](evidencias/soap.txt) · [ELF](evidencias/elf.txt) · [Testes originais](evidencias/upstream.txt) · [Aplicação de patches](evidencias/buildroot.txt)

Todos os movimentos desta tabela usam IOCTLs simulados. Os testes MIPS executaram os binários cruzados com bibliotecas da imagem de referência. O teste SOAP substituiu a consulta de credenciais ao Raptor por credenciais locais de teste.

| Ensaio | Nativo | QEMU MIPS |
|---|---|---|
| Motor original, engine e protocolo | Passou | Não executado |
| E2E original | 0 falhas | Não executado |
| Engine e protocolo com patch, inclusive limite de contador | Passou | Não executado |
| ABI de 28 bytes e recusa de 2730 no TILT | Passou | Passou |
| Segunda instância bloqueada | Passou | Passou |
| RESET único a 430 | Passou | Passou |
| PAN positivo e negativo | Passou | Passou |
| TILT positivo e negativo | Passou | Passou |
| Mínimo e escala 50, 100, 200, 400, 600, 800, 1000 | Passou | Passou |
| Diagonal independente | Passou | Passou |
| Renovação sem duplicação | Passou | Passou |
| Inversão direta | Passou | Passou |
| Stop confirmado e supressão em repouso | Passou | Passou |
| Perda de renovação | Passou | Passou |
| Idade de 450 ms | Aceita | Aceita |
| Idade acima de 600 ms | Rejeitada | Rejeitada |
| Anterior a Stop | Rejeitado | Rejeitado |
| Instante futuro | Rejeitado | Rejeitado |
| Diagonal seguida de PAN absoluto isolado | Passou | Passou |
| Quantização, margem e repetição absoluta | Passou | Passou |
| RelativeMove e leitura após parada | Passou | Passou |
| Home por id e reordenação | Passou | Passou |
| Presets, interrupção e retomada manual | Passou | Passou |
| Home personalizado após reinício do processo | Passou | Passou |
| Erro EIO em STOP, nova tentativa e desarme | Passou | Passou |
| Desconexão do observador | Passou | Passou |
| Falha SPEED_AXIS e GET_STATUS, parada sem confirmação | Passou | Passou |
| Prazo absoluto de 12 s | Passou | Passou |
| 5000 consultas, variação de RSS | 0 KiB | 0 KiB |
| 60 s a cada 250 ms, variação de RSS | 0 KiB | 0 KiB |

A regressão de 3925/2218 a 1308/2218, velocidades 100, 400 e 800, gerou um único MOVE de −2608/0. Depois de Stop não houve novo MOVE durante 5,1 s. O ensaio de um minuto não exclui vazamentos de longa duração.

No CGI MIPS passaram ContinuousMove, Stop, RelativeMove, AbsoluteMove, GetStatus, GetNodes, GetConfigurationOptions, GetPresets, SetPreset, RemovePreset, GotoPreset, GotoHomePosition e SetHomePosition. Senha errada retornou 401 e requisições inválidas produziram Fault. O teste não reproduz latência real de rede ou o relógio físico do ESP32.

## Vídeo e periféricos

O perfil preserva SC3332, WQ9001, Raptor, RTSP, WebRTC, gravação em cartão, detecção, áudio e pinos originais. Em ric_json.c o valor virtual 999 seleciona a via de dispositivo. ric_daynight.c tenta novamente o acesso a /dev/tmi8152_ir_cut ao acionar o filtro. Ainda é preciso observar a transição automática e a reaplicação de imagem com o dispositivo tardio. A saída branca ativa em nível baixo no GPIO 50 foi preservada. Não habilitei uma política nova de iluminação automática. A [validação física](VALIDACAO.md) cobre esses pontos.

## Flash e compatibilidade

O arquivo público mc510-profile-test consultado identificou-se como Ciao add644e, SHA-256 `755d2e1a1d9a4124a8f35eb41eac78da3af05545abce10d7489a217ae69243c9`. Ele tem boot de 192 KiB, env em 0x30000 e rootfs em 0x1e0000. O BUILD_ID informado aponta para 5b1c45c. Os fontes dessa revisão e da master usam boot de 320 KiB. Mantive o mapa dos fontes. A correspondência com a câmera continua pendente.

| Região | Início | Reserva |
|---|---|---|
| boot | 0x000000 | 320 KiB |
| env | 0x050000 | 64 KiB, imagem com CRC de 32 KiB |
| backup | 0x060000 | 64 KiB |
| kernel | 0x070000 | 1600 KiB |
| rootfs + data | 0x200000 | 6144 KiB compartilhados |

Ajustei o fragmento U-Boot, mkenvimage e fw_env.config em conjunto para o ambiente de 32 KiB. A verificação da imagem exige CRC válido, áreas livres preenchidas com FF, conteúdo e limites de cada componente e tamanho total de 8.388.608 bytes.

A compilação local completa parou no proxy ao obter Python 3.14.10. Em compilação separada, o kernel T23 genérico com SPI produziu uImage de 1.239.469 bytes e os dois módulos com vermagic 3.10.14__isvp_pike_1.0__, sem importações ausentes em Module.symvers. Essa medição não representa o kernel final do perfil. Os três ELF locais, de 68.028, 70.728 e 351.228 bytes, passaram na verificação de MIPS32r2 little-endian, o32, hard float duplo e uClibc da referência.

## Compilação integrada no GitHub Actions

A [execução 52202426170](https://github.com/trafoman2004/thingino-firmware/actions/runs/52202426170) terminou com sucesso após 31 min 50 s. O commit compilado foi `f5cd775ae343dab3f14909cf131f42d4f97e71d6`. O primeiro teste de integração encontrou uma falha no caminho do cabeçalho do simulador. A expansão foi corrigida e os testes foram repetidos com os executáveis extraídos da imagem final. Passaram a verificação da NOR, ambiente, módulos, perfil, ELF, simulação MIPS e SOAP. As 5000 consultas e os 60 s de renovações não tiveram crescimento de RSS observado. No ensaio de 450 ms a parada veio 306 ms depois da aceitação. A suíte local de descoberta de GPIO do Raptor passou em 34 de 34 testes, incluindo a detecção tardia do dispositivo IR-cut. Em rvd_pipeline.c a chamada rvd_apply_image_defaults aplica os parâmetros de imagem após a inicialização da HAL.

- [Pacote com firmware, fontes e SHA256SUMS](https://github.com/trafoman2004/thingino-firmware/actions/runs/52202426170/artifacts/18013213635)
- [Logs com SHA256SUMS](https://github.com/trafoman2004/thingino-firmware/actions/runs/52202426170/artifacts/18014850423)

| Componente | Bytes medidos | Reserva em bytes |
|---|---:|---:|
| U-Boot | 284.283 | 327.680 |
| Ambiente | 32.768 | 65.536 |
| Kernel | 1.464.181 | 1.638.400 |
| SquashFS | 5.365.760 | 5.373.952 |
| JFFS2 | 917.504 | 917.504 |

O espaço de dados começa em 0x720000. Os 896 KiB de JFFS2 incluem estrutura e dados iniciais. Verifique a capacidade livre real após montar o sistema com `df -k`. A folga de uma partição não pode ser somada ao espaço gravável de outra. A correspondência do layout com a unidade e a preservação dos dados individuais exigem a conferência descrita no guia de recuperação.

## Entrega verificada

- [Pacote compacto com firmware, executáveis, configurações e testes](https://github.com/trafoman2004/thingino-firmware/actions/runs/52339026263/artifacts/18069200442)
- [Verificação sobre a imagem final](evidencias/actions.txt) e [testes locais do Raptor](evidencias/raptor.txt)

O pacote compacto omite o arquivo source.tar.gz do pacote completo. A segunda execução verificou o manifesto original antes de empacotar. A conferência local validou seus 33 arquivos e comparou os três executáveis com os extraídos do SquashFS. O BUILD_ID é `mc510-motors-v2+f5cd775`. A documentação incluída nos pacotes corresponde ao commit compilado. Este relatório da branch incorpora as medições finais.

| Arquivo | SHA-256 |
|---|---|
| Imagem BIN | `7011383f9935f66473c2daa3612f2c21e8ff5ae2868d987110e6816d7e84f3eb` |
| Pacote compacto | `278b222fded34044073069fb5240ab225ce5d27008d26a5e9adb2ada918dae94` |
| Pacote completo | `f79c68e912a02bd7df8cb9efba6ff3217b5df2ad86e1c3d1c9022f4ae427c9f4` |
| Logs | `333398b8723947483c1bb6e5eac64a148a74d35161f45809b38a8b9a6401a850` |
