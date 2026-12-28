# Instalação e recuperação em bancada

**Nenhum flash foi executado.** Use apenas uma imagem aprovada pela etapa Verify and collect. O ZIP de testes, o kernel isolado, os módulos isolados e os executáveis de simulação não são arquivos de atualização. Uma gravação completa substitui U-Boot, ambiente e dados. Pode apagar a identidade da câmera.

## Antes de escrever

1. Salve fora da câmera, em armazenamento privado, a saída dos comandos abaixo. O ambiente pode conter segredos.

   ```sh
   cat /etc/os-release /proc/mtd /proc/cmdline /etc/fw_env.config
   fw_printenv
   cat /sys/class/net/wlan0/address
   ```

2. Identifique em /proc/mtd a partição **all** de tamanho hexadecimal 00800000. No computador, substitua CAM e N pelo endereço e pelo número efetivamente observados. Faça as leituras sem terminal interativo. Se a partição não existir ou se a saída contiver texto adicional, use um programador externo com a placa desligada.

   ```sh
   ssh -T root@CAM 'cat /dev/mtdN' > mc510-a.bin
   ssh -T root@CAM 'cat /dev/mtdN' > mc510-b.bin
   wc -c mc510-*.bin
   cmp mc510-a.bin mc510-b.bin && sha256sum mc510-*.bin
   ```

3. Exija 8.388.608 bytes em cada leitura e igualdade integral. Se o overlay mudar, faça as duas leituras offline. Guarde duas cópias, credenciais, MAC, número de série, calibração e configurações. Identifique onde a unidade mantém cada dado antes de autorizar a gravação. Uma imagem genérica não incorpora esses valores. Não transplante ambiente bruto, bootcmd ou mtdparts entre versões.
4. Compare os offsets da unidade com o relatório e a saída de image.py. Confira o tamanho real do ambiente pelo CRC e pela configuração do U-Boot. **Pare se boot medir 192 KiB, se env começar em 0x30000, se houver qualquer divergência de mapa ou se não houver como repor os dados individuais.** A release pública add644e tem essa incompatibilidade. Não tente compensar cortando ou concatenando arquivos.
5. Confira a alimentação, o acesso ao console e o método de restauração antes de iniciar. Retire qualquer cartão com autoupdate. Extraia o artefato MC510, confira commit.txt e rode `sha256sum -c SHA256SUMS` no diretório extraído.

## Atualização condicionada

O sysupgrade desta árvore reconhece o arquivo completo local pela assinatura. O estágio 2 usa os tamanhos do /proc/mtd em execução. Não há uma segunda imagem OTA universal. Confirme que a versão **instalada** oferece esse mesmo modo e que todos os requisitos acima foram atendidos. Copie apenas o BIN completo para /tmp após verificar RAM livre, compare novamente seu SHA-256 e use o modo de arquivo local na bancada.

```sh
sysupgrade /tmp/thingino-mercusys_mc510_t23n_sc3332_wq9001.bin
```

A operação pode iniciar sem outra confirmação. Aguarde a reinicialização pelo console, sem cortar a alimentação durante a escrita. Não reutilize o overlay experimental. Restaure individualmente os valores específicos verificados, preserve PB6 e confira o perfil de motores antes de acionar o joystick. Evite restaurar scripts antigos, bind mounts, credenciais de terceiros ou a seção PTZ antiga.

## Falha de inicialização

- Se o sistema responde e só o PTZ falhou, interrompa os comandos, recolha logread e dmesg e verifique os dispositivos, o socket, PID e configurações. Só reinicie S59motor após inspecionar a mecânica e a alimentação. O reinício recalibra.
- Se o sistema não sobe, retire o cartão, capture o console UART com níveis compatíveis e não escreva offsets por tentativa. Um U-Boot funcional permite diagnóstico com printenv. Use recuperação por cartão somente se o bootloader instalado e o mapa estiverem confirmados.
- Sem boot recuperável, desligue a câmera e isole a MX25L6405D da alimentação da placa. Use programador SPI compatível com a tensão da NOR, confira orientação e ID, leia e arquive o estado atual. Restaure o dump integral desta mesma unidade, verifique por leitura completa e compare o hash antes de religar. Não alimente placa e programador simultaneamente. Se a leitura for instável, interrompa e isole fisicamente o chip com assistência técnica.
