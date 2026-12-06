# Bigownloader

Aplicativo portátil para Windows, desenvolvido por Adrian Big, para gerenciar downloads de mídias próprias ou cujo download esteja autorizado.

## Baixar o programa

**[Baixar Bigownloader para Windows](https://github.com/AdrianFBig/Bigownloader/releases/latest)**

Na página de Releases, baixe o arquivo **Bigownloader.exe** e abra-o com dois cliques. O executável de distribuição inclui o programa, yt-dlp, FFmpeg e FFprobe; não é necessário instalar Python separadamente.

> Atenção: o botão **Code > Download ZIP** baixa o código-fonte do projeto, não o programa executável. Para usar o aplicativo, baixe **Bigownloader.exe** em Releases.

## Versão 1.3.10

- Ícone B com seta de download na janela, no executável e no cabeçalho (azul no tema claro e branco no escuro).
- Teste automatizado de inicialização da interface no Windows antes da publicação da Release.
- Aba Atualizações com histórico de Releases do GitHub: a versão mais recente inicia expandida e as anteriores ficam recolhidas; clique no título para abrir as notas de alteração.
- A validação do build confere a consulta real do histórico de versões, encontra Bigownloader.exe e verifica a presença do SHA-256.
- Links de vídeo com parâmetro de playlist baixam somente o vídeo selecionado (`--no-playlist`), sem expandir o mix/playlist.
- MP3 seleciona somente a faixa de áudio (`ba/b`) e converte para MP3; não baixa as outras músicas da playlist.
- Capas, thumbnails, metadados e arquivos auxiliares ficam desativados.
- MP4 é remuxado para contêiner MP4; a fila só marca o item como concluído quando o arquivo final .mp4 ou .mp3 existe.
- Interface redesenhada no estilo Minimalista: cabeçalho superior, seletor Claro/Escuro, menu lateral e tela inicial organizada.
- Campo de URL com botão Colar, seletor de formato MP3/MP4 e pasta de destino.
- Navegação lateral entre Início, Downloads, Atualizações, Configurações e Sobre.
- Botão **Abrir local** em cada download concluído: abre o Explorador no arquivo baixado, sem apagá-lo.
- Seleção múltipla com **Ctrl + clique** nos cartões da fila.
- Ações em lote para pausar, continuar e apagar; apagar arquivos concluídos exige confirmação e remove o arquivo do disco.
- Temas Claro Clean e Escuro Clean, com preferência salva entre as inicializações.
- Aba **Sobre** com a história da criação do programa e a mensagem de disponibilização gratuita.
- Os arquivos de saída usam somente o título: Nome do vídeo.mp3 ou Nome do vídeo.mp4.

## Recursos

- Layout Minimalista com navegação lateral e páginas separadas.

- Interface desktop com temas Claro Clean e Escuro Clean, alternáveis pelo cabeçalho.
- Ícone personalizado na janela, no executável, no atalho e dentro da interface.
- Criação automática de atalho Bigownloader na Área de Trabalho do Windows.
- Campo multilinha: cole uma URL por linha.
- Importação de listas .txt (UTF-8 e Windows-1252).
- Ignora URLs repetidas durante a mesma sessão.
- Fila sequencial com status e progresso.
- Botão **Pausar/Continuar** por download.
- Botão **Cancelar** para itens aguardando ou em execução.
- MP3 (extração e conversão de áudio) e MP4 (vídeo com áudio).
- Expansão de playlists pelo yt-dlp.
- Arquivos salvos somente com o título do vídeo, sem acrescentar o ID.
- Escolha da pasta de destino.
- Aba **Atualizações**, conectada ao GitHub Releases.
- Aba **Sobre**, com a motivação do desenvolvimento do Bigownloader.

## Preparar ambiente de desenvolvimento

Requer Windows 10/11 de 64 bits e Python 3.11 ou superior.

    py -m pip install --upgrade pip
    py -m pip install -r requirements.txt

Para executar pelo código-fonte, coloque os binários de terceiros nesta estrutura:

    Bigownloader/
      bigownloader.py
      bin/
        yt-dlp.exe
        ffmpeg.exe
        ffprobe.exe

- yt-dlp: https://github.com/yt-dlp/yt-dlp/releases
- FFmpeg: https://www.gyan.dev/ffmpeg/builds/

Executar durante o desenvolvimento:

    py bigownloader.py

## Compilar o executável portátil manualmente

Requer Python 3.11+ instalado e acessível pelo PATH ou pelo launcher py. Dê dois cliques em Build_Bigownloader.bat. O script verifica o Python antes de começar, baixa yt-dlp e FFmpeg quando não os encontra na pasta bin, instala as dependências, prepara o ícone e compila o aplicativo. Um runtime portátil antigo quebrado não é reutilizado.

O executável será criado em dist/Bigownloader.exe. A compilação inclui os dados de tema do CustomTkinter e os componentes necessários para baixar e converter mídia.

## Publicar atualizações

A cada atualização publicada na branch main, o GitHub Actions compila o executável Windows, abre a interface em um teste automatizado (conferindo navegação, ícone, temas, histórico de Releases e expansão das notas de versão) e só então publica uma GitHub Release com o arquivo Bigownloader.exe e seu SHA-256.

A aba **Atualizações** consulta:

AdrianFBig/Bigownloader

O atualizador valida o SHA-256 do executável antes de substituir a versão instalada. Não coloque tokens pessoais do GitHub dentro do aplicativo.

Use apenas conteúdos próprios ou para os quais você tenha autorização de download.
