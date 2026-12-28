# Validação física da MC510

**Pendente em hardware.** Registre revisão da placa, hash da imagem, mapa MTD, tensão sob carga, temperatura, logs e vídeo dos movimentos com relógio visível. Mantenha a alimentação ao alcance. Corte-a se houver impacto sustentado, ruído de travamento ou perda de controle. Não segure a cabeça com a mão.

1. **Partida a frio.** Só prossiga após o procedimento em [Recuperação](RECUPERACAO.md). Confirme PB6 alto desde U-Boot com instrumento adequado, presença dos dois dispositivos e um único processo. Observe uma calibração a 430 e chegada ao Home padrão (3925, 2218). Aguarde a conclusão antes de enviar PTZ. Verifique também uma partida em que Raptor inicie primeiro.
2. **Zona central.** Comece com pulsos breves a ±0,05 e valide o sinal dos dois eixos por vídeo. Repita a 0,10, 0,20, 0,40, 0,60, 0,80 e 1,00 em cada sentido, voltando ao centro. Registre distância por tempo. Compare a ordem e a proporcionalidade com 50 a 1000 solicitados. Meça o erro ao repetir o mesmo destino. Investigue deriva crescente ou erro acima de 15 passos. Valide a margem de 96 passos antes de se aproximar dos extremos.
3. **ESP32 sem WAN.** Mantenha câmera e joystick na mesma LAN. Confira GetSystemDateAndTime, UsernameToken e ausência de 401 com senha correta. Registre a chegada de ContinuousMove a cada 250 ms e PT0.75S. Teste PAN 0,20 com TILT −0,60, mudança de velocidade, inversão direta, centro e Stop. Verifique no vídeo se renovações produzem trancos.
4. **Proteções.** Interrompa o envio sem transmitir Stop, em baixa velocidade. Meça do início da última requisição no CGI à parada, separando o prazo de 750 ms da latência de agendamento, SPI e inércia. Compare com Stop explícito. Após diagonal, teste destino de um eixo e confira que o outro para. Use os testes locais para timestamps inválidos.
5. **Regressão do batente.** Com área livre e corte de energia pronto, parta do Home padrão. Solicite X=1308 e Y=2218 nas velocidades 100, 400 e 800 em sequência, com a primeira movimentação ainda em andamento. Envie Stop. Registre as duas posições e o vídeo por pelo menos cinco segundos. Reprove qualquer retomada. Não espere o fim do curso para interromper.
6. **Persistência.** Salve dois presets e um Home personalizado com SetHomePosition. Interrompa GotoPreset com Stop e depois com comando manual. Reordene presets. Verifique GotoHomePosition sem nova calibração e reinicie. Deve ocorrer uma única calibração seguida do Home salvo, sem retomar o movimento anterior. Restaure o Home desejado.
7. **Câmera.** Teste WQ9001, RTSP, WebRTC, áudio bidirecional, microSD com reprodução, detecção de movimento, WebUI, MQTT configurado, LED WLAN e leitura do botão sem provocar reset de fábrica. Em três ciclos claro/escuro confira o filtro físico, IR 49, branco 50 quando configurado, exposição e cor. Repita com o dispositivo IR-cut disponível tardiamente.
8. **Duração.** Execute sessões por pelo menos uma hora com inversões e desconexões, monitorando RSS, descritores, carga, temperatura e mensagens de erro. Faça três partidas a frio. Registre cada falha antes de reiniciar.

Consultas locais de leitura após a partida

```sh
uname -a
cat /proc/mtd /etc/fw_env.config
ls -l /dev/motor /dev/tmi8152_ir_cut /dev/md
ls /etc/init.d/S*motor*
pidof motors-daemon
cat /proc/$(pidof motors-daemon)/status
motors preset list
dmesg | grep -Ei 'motor|spi|tmi8152|error'
logread | grep -Ei 'motor|ptz|ircut'
```
