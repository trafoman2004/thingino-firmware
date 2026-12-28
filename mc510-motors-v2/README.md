# Mercusys MC510 • Motors V2

Perfil `mercusys_mc510_t23n_sc3332_wq9001`, T23N, Linux 3.10.14, NOR de 8 MiB. Projeto experimental para bancada. **Não grave a imagem antes de conferir o mapa da câmera e guardar duas leituras idênticas da NOR.** A distribuição pública de referência tem outro mapa.

- [Relatório e resultados individuais](RELATORIO.md)
- [Instalação condicionada e recuperação](RECUPERACAO.md)
- [Protocolo de bancada](VALIDACAO.md)
- [Execuções da branch](https://github.com/trafoman2004/thingino-firmware/actions/workflows/mc510-v2.yml?query=branch%3Amc510-motors-v2)

## Reprodução

Na raiz da branch, com submódulos inicializados e as dependências da imagem oficial de compilação, execute em Bash os comandos abaixo. Use uma árvore limpa. O download das fontes requer internet. A operação do joystick na LAN dispensa internet.

```sh
git submodule update --init
export CAMERA=mercusys_mc510_t23n_sc3332_wq9001
export PRISTINE=1 WORKFLOW=1
sh mc510-motors-v2/scripts/native.sh
make fast
bash mc510-motors-v2/scripts/verify.sh
(cd dist && sha256sum -c SHA256SUMS)
```

O workflow em `.github/workflows/mc510-v2.yml` é disparado por alterações de código nesta branch. O pacote de logs fica separado para permitir diagnóstico se a construção falhar. O pacote MC510 exige que a imagem passe nas verificações. Confira o SHA de commit dentro do pacote. As versões das fontes principais estão fixadas, mas a imagem de compilação segue a etiqueta latest do projeto.

Os hooks das receitas aplicam os arquivos em `patches/` apenas com a opção MC510. Não aplique os patches duas vezes. O simulador em `tests/driver.c` é exclusivo dos testes. Nenhum componente de teste deve ser instalado na câmera.
