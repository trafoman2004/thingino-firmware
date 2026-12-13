# MC510 • troca do motors-daemon em RAM

Use **somente com o ensaio de RAM já ativo** em `/run/mc510-ptz`, iniciado com `session.sh install`, e com posição confiável. O ZIP `mc510-motors-daemon-600ms` contém apenas `motors-daemon` (18 212 bytes). O SHA-256 abaixo é do executável extraído. O cliente, o CGI, a configuração ONVIF e a montagem existente ficam como estão.

Isole os clientes PTZ, inclusive NVR e automações. Confirme visualmente que a câmera está parada, longe dos batentes. Mantenha uma segunda conexão SSH com `/run/mc510-ptz/motors -d s` pronto e acesso à alimentação. Se a parada falhar ou ocorrer movimento inesperado, corte a alimentação da bancada. O próximo boot normal pode fazer homing.

## 1. Preparar sem tocar no processo ativo

Extraia o ZIP no computador Linux. Na pasta do executável, ajuste `CAM`. Este bloco envia os bytes para um nome novo em tmpfs, sem gravar sobre o processo ativo.

```sh
CAM=root@192.0.2.10
SHA=2ae072b469f13f2da172027c285cf268505f14d11568ef6b2166a7169c39ec66
printf '%s  motors-daemon\n' "$SHA" | sha256sum -c - &&
ssh -T "$CAM" 'set -euC
umask 077
grep -q " /run tmpfs " /proc/mounts
cd /run/mc510-ptz
[ "$(pwd -P)" = /run/mc510-ptz ]
[ "$(stat -c %a:%u .)" = 700:0 ]
[ "$(stat -c %d .)" = "$(stat -c %d /run)" ]
[ -f session/ready ]
[ ! -e motors-daemon.next ]
[ ! -L motors-daemon.next ]
cat >motors-daemon.next' <motors-daemon
```

## 2. Trocar ou reverter com a sessão em repouso

Via SSH na câmera, copie o bloco **inteiro**, inclusive os parênteses. Use `modo=aplicar` na primeira vez. Para **voltar ao daemon anterior** com a sessão ativa, desconecte novamente os clientes e repita só este bloco com `modo=voltar`. O backup guarda os bytes do daemon que estava em uso, inclusive se ele já possuía instrumentação local.

```sh
(
set -eu
umask 077
modo=aplicar
D=/run/mc510-ptz
SHA=2ae072b469f13f2da172027c285cf268505f14d11568ef6b2166a7169c39ec66
M=/sys/module/motor/parameters
[ "$(id -u)" = 0 ]
awk '$2=="/run" && $3=="tmpfs" && $4 !~ /noexec/ {ok=1} END {exit !ok}' /proc/mounts
cd "$D"
[ "$(pwd -P)" = "$D" ]
[ "$(stat -c %a:%u .)" = 700:0 ]
[ "$(stat -c %d .)" = "$(stat -c %d /run)" ]
[ -d session ] && [ ! -L session ] || exit 1
[ "$(stat -c %d session)" = "$(stat -c %d .)" ]
[ -f session/ready ]
[ ! -e session/parked ]
[ -S motor.sock ]
[ "$(cat "$M/hmaxstep")" = 7850 ]
[ "$(cat "$M/vmaxstep")" = 4200 ]
[ "$(cat "$M/max_speed")" = 1000 ]
[ "$(stat -c %d:%i /var/www/onvif)" = "$(stat -c %d:%i session/www)" ]
verificar_pid() {
    case "$1" in ''|*[!0-9]*|0|1) exit 1 ;; esac
    [ "$(pidof motors-daemon)" = "$1" ]
    [ "$(readlink "/proc/$1/exe")" = "$D/motors-daemon" ]
}
pid=$(cat session/pid)
verificar_pid "$pid"
awk '$2!="motors-daemon"' SHA256SUMS | sha256sum -c -
[ "$(./motors -b)" = 0 ]
./motors -i
prev=session/antes-600ms
case "$modo" in
    aplicar)
        [ -f motors-daemon.next ]
        [ ! -L motors-daemon.next ]
        printf '%s  motors-daemon.next\n' "$SHA" | sha256sum -c -
        mkdir "$prev"
        cp motors-daemon "$prev/motors-daemon"
        (cd "$prev" && sha256sum motors-daemon >sha256)
        sha256sum -c "$prev/sha256"
        ;;
    voltar)
        printf '%s  motors-daemon\n' "$SHA" | sha256sum -c -
        (cd "$prev" && sha256sum -c sha256)
        [ ! -e motors-daemon.next ]
        [ ! -L motors-daemon.next ]
        cp "$prev/motors-daemon" motors-daemon.next
        SHA=$(awk '{print $1}' "$prev/sha256")
        printf '%s  motors-daemon.next\n' "$SHA" | sha256sum -c -
        ;;
    *) exit 1 ;;
esac
chmod 755 motors-daemon.next
awk -v h="$SHA" '$2=="motors-daemon" {print h "  motors-daemon"; n++; next}
    {print} END {if (n!=1) exit 1}' SHA256SUMS >session/next.sums
./motors -d q
[ "$(./motors -b)" = 0 ]
verificar_pid "$pid"
kill -TERM "$pid"
n=0
while [ -d "/proc/$pid" ]; do
    n=$((n + 1))
    [ "$n" -le 50 ] || exit 1
    sleep 0.1
done
if pidof motors-daemon >/dev/null; then exit 1; fi
[ ! -e motor.sock ]
mv motors-daemon.next motors-daemon
"$D/motors-daemon" -p </dev/null >>session/test.log 2>&1 &
pid=$!
echo "$pid" >session/pid
n=0
until ./motors -i 2>/dev/null; do
    n=$((n + 1))
    [ "$n" -le 30 ] || exit 1
    sleep 0.1
done
verificar_pid "$pid"
./motors -d s
[ "$(./motors -b)" = 0 ]
sha256sum -c session/next.sums
mv session/next.sums SHA256SUMS
echo "OK $modo PID $pid"
)
```

`-d q` desarma o daemon ativo e exige confirmação da parada. `-p` inicia o substituto sem homing. Só prossiga se aparecer `OK` com PID e o motor permanecer parado. Se houver erro, mantenha a câmera isolada, confira `session/test.log`, PID, socket e estado da câmera. **Não force a saída, não apague o socket e não inicie um segundo processo**. Se não houver daemon responsivo, interrompa o ensaio. O bloco de reversão exige uma sessão ativa e uma parada confirmada. Não use o serviço de inicialização nem descarregue o módulo.

## 3. Verificar na câmera

Confira `/run/mc510-ptz/motors -p` e o estado ONVIF. Perto do centro, use apenas um cliente e comece com pulsos curtos em baixa velocidade. Repita os comandos consecutivos e Stop, observando por pelo menos seis segundos se ocorre retomada. Com folga mecânica, interrompa as atualizações de um comando lento para medir a parada de segurança. Registre o comportamento real antes de concluir o teste. Monitore o espaço em `/run` e as recusas com `grep "PTZ ESTALE" /run/mc510-ptz/session/test.log`.

| Campo no log | Interpretação |
|---|---|
| `reason=barrier` | Carimbo anterior ou igual à barreira monotônica, inclusive após Stop. |
| `reason=future` | Carimbo no futuro, com idade negativa. |
| `reason=too_old` | Idade superior a 600 ms. |
| `age_ms` | Idade em milissegundos com três casas decimais. Os campos `created_us`, `now_us` e `barrier_us` usam microssegundos. |

O limite de 750 ms continua contado desde o carimbo original do CGI. Um comando com 450 ms de idade tem no máximo cerca de 300 ms restantes. Um prazo menor já vencido gera `ETIMEDOUT`.

Para **encerrar todo o ensaio** com a sessão íntegra, clientes desconectados e câmera parada, use `/run/mc510-ptz/session.sh rollback` conforme o [roteiro inicial](README.md#rollback). Essa operação restaura o processo original e remove a sobreposição ONVIF. A opção `modo=voltar` acima troca somente o daemon experimental.
