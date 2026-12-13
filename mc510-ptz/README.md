# MC510 • ensaio PTZ em RAM

**Atualização de 600 ms.** O artefato atual do Actions contém somente `motors-daemon`. Para uma sessão experimental já ativa, siga [Troca do daemon e reversão em RAM](TROCA-DAEMON.md). O roteiro abaixo descreve o [pacote inicial de três executáveis](https://github.com/trafoman2004/thingino-firmware/actions/runs/49045689657) e a instalação inicial.

**Uso experimental em bancada. A validação física está pendente.** O objetivo é medir a resposta do TMI8152 sem instalar outro firmware. O pacote funciona exclusivamente com o módulo já carregado. Não o use para inicializar a câmera.

## Decisão antes de começar

A release [mc510-profile-test](https://github.com/WLTB-Gino/thingino-firmware/releases/tag/mc510-profile-test) traz **7850 × 2730** em `/etc/thingino.json` no SquashFS. O teste exige **7850 × 4200** tanto na configuração efetiva quanto no módulo e no estado retornado pelo driver, com `max_speed=1000`. O valor efetivo pode vir da configuração já presente no dispositivo. Se aparecer 2730, **interrompa o ensaio**. O instalador não modifica nenhum desses limites. Não contorne as verificações. Mesmo com 4200, confirme previamente o curso mecânico conhecido desta unidade.

1. Use uma rede isolada, mantenha a câmera visível, com alimentação acessível e sem obstáculos. Desconecte NVR, automações, rondas, MQTT PTZ, interface Web e demais clientes. Separe uma segunda sessão SSH para parada. Aguarde o fim de qualquer movimento e nunca use a troca para tentar recuperar um motor em atividade.
2. Comece com os dois eixos já calibrados, próximos ao centro e com posição confiável. Sem certeza da posição após uma colisão, não movimente. O pacote não faz homing. Para o ensaio, só a sessão do cliente ONVIF de teste e as sessões SSH devem comandar a câmera.
3. Confira o relatório e os hashes. Extraia primeiro o ZIP do Actions **no computador**. O arquivo interno `mc510-ptz-ram.tar` preserva os modos executáveis. Somente esse arquivo interno contém o necessário para a câmera. Não copie os fontes ou o arquivo de firmware para o dispositivo.

## Transferência

No computador Linux, na pasta que contém o tar e seu arquivo de hash, ajuste o endereço. Use o acesso SSH previamente configurado. Confira antes o espaço disponível com `ssh "$CAM" df -k /run`. O primeiro comando remoto exige que `/run` seja tmpfs e que a pasta de ensaio ainda não exista.

```sh
CAM=root@192.0.2.10
sha256sum -c mc510-ptz-ram.tar.sha256 &&
ssh "$CAM" 'set -eu
grep -q " /run tmpfs " /proc/mounts
df -k /run
umask 077
mkdir -m 700 /run/mc510-ptz' &&
scp -O mc510-ptz-ram.tar "$CAM":/run/mc510-ptz/bundle.tar
```

Reserve pelo menos 4 MiB livres em RAM. No dispositivo via SSH, confira a pasta e extraia para a própria RAM. Em caso de erro, pare. O comando `check` só lê estado e arquivos.

```sh
cd /run/mc510-ptz &&
tar xf bundle.tar &&
chmod 700 . &&
sha256sum -c SHA256SUMS &&
./session.sh check
```

Uma rejeição na verificação da geometria ou da imagem significa que o daemon original deve permanecer ativo. O PID usado é o do processo real em `/run/motors-daemon`, conferido em `/proc`. O arquivo terminado em `.pid` pode apontar para um filho intermediário que já saiu.

## Ativação e parada

Na segunda sessão, deixe pronto o comando **`/run/mc510-ptz/motors -d s`**. Execute-o depois de ativar o ensaio para testar a confirmação em repouso. Se a resposta falhar ou o conjunto seguir em movimento após a parada, interrompa a alimentação da bancada. Não tente descarregar o módulo, forçar a terminação de um processo bloqueado ou colocar outro daemon em paralelo. Uma nova inicialização normal pode executar o homing original.

Na primeira sessão, execute na ordem indicada.

```sh
cd /run/mc510-ptz &&
./session.sh install &&
./motors -i &&
./motors -p
```

A instalação exige seis segundos de repouso adicional, encerra apenas o processo original por SIGTERM, inicia o processo de teste com `-p` e registra seu PID e sobrepõe o diretório ONVIF por bind mount de uma cópia em tmpfs. Só `ptz_service` e os tempos dos seus XML mudam nessa cópia. A CGI usa a configuração privada em `/run/mc510-ptz/onvif.json`. Nenhuma credencial acompanha o pacote. O cliente e o daemon de teste usam um socket privado. O cliente antigo e os demais controles da Web não comandam o ensaio.

## Ensaio físico pendente

- Use o endpoint atual `/onvif/ptz_service`, as credenciais ONVIF do dispositivo e um token válido de `GetProfiles` como `Profile_0`. Comece por `GetStatus`, confirme o repouso e as posições lógicas. Envie `Stop` antes do primeiro deslocamento.
- Use `ContinuousMove` no espaço genérico, de início apenas X = 0,05 e Y = 0, com `Timeout=PT0.25S`. Envie `Stop` após um pulso curto. Observe por pelo menos seis segundos e registre posição, sentido, atraso de parada e eventual retomada. Repita em sentido inverso e depois só no tilt. Pare ao primeiro sinal de inversão incorreta, ruído, perda de referência, deslocamento inesperado ou resposta SOAP de falha.
- Só avance com folga suficiente nos dois eixos. Teste magnitudes 0,1, 0,4 e 0,8 em pulsos curtos e depois uma diagonal com componentes diferentes. Meça o deslocamento por vídeo e por posição após estabilização. O campo `speed` do driver devolve código de registrador. Não use esse número como velocidade física.
- Para um comando sustentado, envie atualizações a cada 150–250 ms. Interrompa as atualizações em baixa velocidade sem enviar Stop, observe o corte de segurança e confirme que nenhuma retomada ocorre. O limite padrão e máximo de cada comando é 750 ms. Pedidos de tempo menores em segundos são aceitos. Um cliente que envie um comando único terá um pulso curto.
- Para o cenário de três `AbsoluteMove`, use **um destino próximo do centro** com espaço para parar e velocidades normalizadas 0,1, 0,4 e 0,8. Em seguida envie Stop, monitore por mais de seis segundos e compare posição antes e depois. Nunca use a distância de 2617 passos do incidente como teste inicial na câmera. Alvos iguais em curso conservam a velocidade inicial. Os pedidos seguintes não somam deslocamentos.
- A aprovação depende de não haver retomada, direção correta, resposta proporcional observável e corte em perda de comunicação, sem chegar aos batentes. Os tempos de QEMU não garantem latência física.

## Rollback

Desconecte o cliente de teste e, com o motor parado, execute via SSH.

```sh
/run/mc510-ptz/session.sh rollback &&
/usr/bin/motors -i &&
readlink /var/www/onvif/ptz_service
```

O rollback bloqueia novos movimentos, exige confirmação da parada, envia SIGTERM ao PID verificado, desmonta apenas a cópia do ensaio, inicia `/usr/bin/motors-daemon -p` e reconfere os hashes da base. O link deve voltar a apontar para `onvif.cgi`. Verifique repouso e posição antes de reconectar os clientes. Se a desmontagem indicar uso, feche conexões e shells no diretório Web e repita o rollback. Se a parada não for confirmada ou o daemon desaparecer, mantenha a câmera isolada. A falha bloqueia o início automático de outro daemon.

Os logs privados e a cópia da configuração ficam em `/run/mc510-ptz` até a limpeza da RAM. A reinicialização remove a sobreposição e pode movimentar a câmera durante o homing de fábrica. O procedimento não reinicia o sistema, não grava a flash e não altera módulos ou GPIOs.

## Recompilar

Na pasta `mc510-ptz` da branch ou em `source` no artefato, execute `make MOTORS_FORK=Lu-Fi WS=0 WS_TLS=0`. Use Linux x86-64 com make, gcc, binutils, curl, patch, tar, gzip, Python 3.10+, squashfs-tools e qemu-user. Use um diretório de trabalho novo a cada compilação, por exemplo `BUILD_DIR="$(mktemp -d)" make`. O resultado vai para `$BUILD_DIR/dist` ou `build/dist`. Downloads já verificados podem ser colocados em BUILD_DIR com os nomes de `sources.sha256`. Se o fornecedor substituir o SDK no mesmo URL, o hash falhará. Recupere o arquivo com o digest fixado antes de continuar.
