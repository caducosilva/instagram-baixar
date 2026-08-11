# instagram-baixar

Aplicação Python com interface gráfica para download fácil de fotos, vídeos e Reels do Instagram.

---

## O problema

1. **O que é:** O **instagram-baixar** é uma aplicação desktop em Python para download de mídias da rede social Instagram.
2. **Qual necessidade ataca:** Permite salvar postagens, carrosséis e vídeos Reels no computador.
3. **Por que existe:** O Instagram não oferece botão nativo de download das mídias publicadas.
4. **Qual o objetivo:** Fornecer uma ferramenta simples em que basta colar a URL da publicação para salvar a mídia.

---

## Recursos

- ✅ **Download de Reels e Fotos:** Baixa postagens individuais e vídeos curtos em alta qualidade.
- ✅ **Interface Simples:** Executável direto com janela gráfica intuitiva.
- ✅ **Organização por Pasta:** Salva as mídias com nome e data da publicação.

---

## Instalação

### Pré-requisitos
- Python 3.10 ou superior

### Instalação
```bash
git clone https://github.com/caducosilva/instagram-baixar.git
cd instagram-baixar
pip install -r requirements.txt
```

---

## Como usar

Execute o arquivo principal ou dê duplo clique em `ABRIR.bat`:
```bash
python app.py
```

---

## Configuração

| Arquivo | Função |
|---|---|
| `downloader.py` | Módulo de extração de mídias |
| `instagram_api.py` | Cliente de comunicação com API |

---

## Detalhes técnicos relevantes

- **Tecnologia:** Python + Instaloader.

---

## Testes

Testar o módulo de download:
```bash
python downloader.py --test
```

---

## Problemas comuns

| Mensagem de erro | Causa provável | Solução |
|---|---|---|
| `LoginRequiredException` | A publicação exige login para ser visualizada | Insira suas credenciais no aplicativo ou use cookies de sessão |

---

## Apoie o projeto

Se este projeto te ajudou, considere fazer uma doação via PIX:

```
f74458dc-2a36-49bd-9250-1cef4365ebb8
```

---

## Licença

[MIT](LICENSE) — Carlos Eduardo
