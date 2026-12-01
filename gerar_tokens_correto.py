"""
Autoriza o YouTube dos canais da rede Viela Vice.
Sem argumento autoriza todos, um depois do outro; com o nome de um canal autoriza só ele, por exemplo:
    python gerar_tokens_correto.py rp
Quem entra na conta Google e escolhe o canal é você, na tela do Google que abre no navegador.
"""
import os
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]

channels = {
    "canal_principal": "token.json",
    "canal_policia": "token_policia.json",
    "canal_memes": "token_memes.json",
    "canal_stories": "token_stories.json",
    "canal_underground": "token_underground.json",
    "canal_news": "token_news.json",
    "canal_best": "token_best.json"
}
# Nomes curtos aceitos na linha de comando
APELIDOS = {"principal": "canal_principal", "gta6": "canal_principal", "rp": "canal_policia", "policia": "canal_policia"}


def autorizar(client_file: str, key: str, token_file: str):
    print(f"\n-> Autorizando: {key} ({token_file})")
    print("   O navegador vai abrir a tela do Google: entre na sua conta e escolha o canal certo.")
    flow = InstalledAppFlow.from_client_secrets_file(client_file, SCOPES)
    creds = flow.run_local_server(port=0)
    with open(token_file, "w", encoding="utf-8") as token:
        token.write(creds.to_json())
    print(f"[SUCESSO] Autorização salva em {token_file}")


def main() -> int:
    # Procura qualquer variação do arquivo client_secret na pasta
    client_file = next((f for f in os.listdir(".") if f.startswith("client_secret") and f.endswith(".json")), None)
    print("=== AUTORIZAÇÃO DOS CANAIS DA REDE VIELA VICE ===")
    if not client_file:
        print("[ERRO] Arquivo de credenciais client_secret*.json não encontrado na pasta!")
        return 1
    escolhidos = [APELIDOS.get(nome.lower(), nome.lower()) for nome in sys.argv[1:]] or list(channels)
    desconhecidos = [nome for nome in escolhidos if nome not in channels]
    if desconhecidos:
        print(f"[ERRO] Canal desconhecido: {', '.join(desconhecidos)}. Use um destes: rp, principal, {', '.join(channels)}")
        return 1
    for key in escolhidos:
        if len(escolhidos) > 1:
            input(f"Pressione ENTER para abrir o navegador e selecione a conta/canal correta para '{key}'...")
        autorizar(client_file, key, channels[key])
    print("\nPronto! A autorização foi salva.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
