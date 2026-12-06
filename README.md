# Bigownloader

Aplicativo desktop para Windows, desenvolvido por Adrian Big, para gerenciar downloads de mídias próprias ou cujo download esteja autorizado.

## Versão 1.3.2

- Os arquivos de saída agora usam somente o título: `Nome do vídeo.mp3` ou `Nome do vídeo.mp4`.

## Recursos

- Interface desktop com temas Claro Clean e Escuro Clean, alternáveis pelo cabeçalho e com preferência salva.
- Ícone personalizado no cabeçalho, janela e executável.
- Criação automática de atalho Bigownloader na Área de Trabalho do Windows.
- Campo multilinha: cole uma URL por linha.
- Importação de listas `.txt` (UTF-8 e Windows-1252).
- Ignora URLs repetidas durante a mesma sessão.
- Fila sequencial com status e progresso.
- Botão **Pausar/Continuar** por download (suspende yt-dlp e processos filhos, incluindo FFmpeg).
- Botão **Cancelar** para itens aguardando ou em execução.
- MP3 (extração e conversão de áudio) e MP4 (vídeo com áudio).
- Expansão de playlists pelo yt-dlp.
- Arquivos salvos somente com o título do vídeo, sem acrescentar o ID.
- Escolha da pasta de destino.
- Aba **Atualizações**, que consulta GitHub Releases, apresenta notas de versão e oferece atualização do executável quando há um ativo válido.
- Aba **Sobre**, com a história da criação do programa e a mensagem de disponibilização gratuita.

## Preparar ambiente de desenvolvimento

Requer Windows 10/11 de 64 bits e Python 3.11 ou superior.

```bat
py -m pip install --upgrade pip
py -m pip install customtkinter pillow psutil pyinstaller
```

Coloque os binários de terceiros nesta estrutura:

```
Bigownloader/
  bigownloader.py
  bin/
    yt-dlp.exe
    ffmpeg.exe
    ffprobe.exe
```

- yt-dlp: https://github.com/yt-dlp/yt-dlp/releases
- FFmpeg: https://ffmpeg.org/download.html

Executar durante o desenvolvimento:

```bat
py bigownloader.py
```

## Compilar o executável portátil

Com Python e os três binários na pasta `bin`, dê dois cliques em `Build_Bigownloader.bat`. O script instala/atualiza as dependências, reconstrói o ícone `.ico` e compila o executável automaticamente.

Para compilar manualmente, no CMD dentro da pasta do projeto:

```bat
pyinstaller --noconfirm --clean --onefile --noconsole --name Bigownloader --icon "assets\bigownloader.ico" --add-data "assets\bigownloader.ico.b64;assets" --add-binary "bin\yt-dlp.exe;bin" --add-binary "bin\ffmpeg.exe;bin" --add-binary "bin\ffprobe.exe;bin" bigownloader.py
```

O executável será criado em `dist\Bigownloader.exe`.

O arquivo `assets/bigownloader.ico.b64` contém o ícone. Antes da compilação, `Build_Bigownloader.bat` reconstrói o arquivo ICO utilizado pelo PyInstaller. O mesmo ícone aparece no cabeçalho e na barra de título. Na primeira inicialização no Windows, o programa cria ou atualiza automaticamente `Bigownloader.lnk` na Área de Trabalho.

## Publicar atualizações

A aba **Atualizações** consulta a API de GitHub Releases para:

`AdrianFBig/Bigownloader`

Para publicar uma atualização:

1. Atualize `APP_VERSION` em `bigownloader.py`.
2. Compile um novo `Bigownloader.exe` com o comando acima.
3. Crie uma GitHub Release com uma tag de versão, por exemplo `v1.3.2`.
4. Anexe à Release o executável com o nome exato `Bigownloader.exe`.
5. Publique a Release como estável (não rascunho nem pré-lançamento).

O atualizador exige o digest SHA-256 exposto pelo GitHub Releases para validar o arquivo antes de substituir o executável. A substituição é feita por um processo auxiliar depois que o aplicativo fecha.

**Importante sobre visibilidade:** o repositório está público, permitindo que o aplicativo consulte GitHub Releases sem autenticação. Não coloque token pessoal do GitHub dentro do aplicativo.

## Formato da lista

Cole endereços HTTP/HTTPS, um por linha:

```text
https://www.douhube.com/watch?v=ID_DO_VIDEO_1
https://www.douhube.com/watch?v=ID_DO_VIDEO_2
https://www.douhube.com/playlist?list=ID_DA_PLAYLIST
```

Use apenas conteúdos próprios ou para os quais você tenha autorização de download.
