"""CLI para extracao e analise de insights do Instagram.

Uso:
  python analisar_insights.py @caducosilva --posts 50
  python analisar_insights.py (interativo)
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from insights_engine import analyze_profile_insights
from insights_export import export_insights_to_csvs, export_insights_to_excel
from session import (
    COOKIES_FILE,
    capture_from_chrome,
    login_with_playwright,
    session_cookies_work,
    session_status,
)


def ensure_authenticated() -> None:
    """Verifica se ha sessao valida. Se nao houver, dispara login Playwright com janela visivel."""
    print("[*] Verificando autenticacao com o Instagram...")
    if session_cookies_work():
        print("[+] Sessao autenticada e valida.")
        return

    print("[!] Sessao inexistente ou expirada. Iniciando navegador para login...")
    try:
        login_with_playwright(timeout_sec=300)
        print("[+] Login capturado com sucesso!")
    except Exception as e:
        print(f"[-] Erro ao autenticar: {e}")
        sys.exit(1)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        description="Extracao de Insights, Seguidores Recentes, Mutuos e Top Engajadores do Instagram."
    )
    parser.add_argument(
        "username",
        nargs="?",
        default="",
        help="@usuario do perfil para analise (ex: @caducosilva).",
    )
    parser.add_argument(
        "--posts",
        type=int,
        default=50,
        help="Quantidade maxima de posts para mapear curtidas e comentarios (padrao: 50).",
    )
    parser.add_argument(
        "--max-followers",
        type=int,
        default=None,
        help="Limite maximo de seguidores para mapear (padrao: todos).",
    )
    parser.add_argument(
        "--max-following",
        type=int,
        default=None,
        help="Limite maximo de seguidos para mapear (padrao: todos).",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="Nao abrir a pasta dos relatorios apos a conclusao.",
    )

    args = parser.parse_args()
    user_input = (args.username or "").strip()

    ensure_authenticated()

    if not user_input:
        meta = session_status()
        logged_uid = meta.get("ds_user_id", "")
        default_hint = f" (ID logado: {logged_uid})" if logged_uid else ""
        print(f"\nInforme o @ do perfil que deseja analisar{default_hint}:")
        user_input = input(">> @").strip()

    if not user_input:
        print("[-] Nenhum perfil informado. Encerrando.")
        return

    clean_user = user_input.lstrip("@").strip()
    print(f"\n[+] Iniciando analise completa do perfil @{clean_user}...")
    print(f"[*] Posts para analise de engajamento: {args.posts}")

    def progress_callback(msg: str, current: int, total: int) -> None:
        pct_info = f" [{current}/{total}]" if total > 0 else ""
        print(f" -> {msg}{pct_info}")

    try:
        report = analyze_profile_insights(
            username=clean_user,
            posts_limit=args.posts,
            max_followers=args.max_followers,
            max_following=args.max_following,
            cookies_path=COOKIES_FILE,
            on_progress=progress_callback,
        )
    except Exception as e:
        print(f"\n[-] Erro durante a analise: {e}")
        return

    print("\n[+] Gerando relatorio em Excel com multiplas abas...")
    excel_path = export_insights_to_excel(report)
    print(f" -> Planilha Excel gerada: {excel_path}")

    print("[+] Gerando conjunto de arquivos CSV...")
    csv_paths = export_insights_to_csvs(report)
    print(f" -> {len(csv_paths)} arquivos CSV gerados na pasta: {excel_path.parent}")

    # Exibicao do resumo executivo no terminal
    k = report.summary_kpis
    print("\n" + "=" * 60)
    print(f" RESUMO EXECUTIVO: @{report.target_username} ({report.target_full_name})")
    print("=" * 60)
    print(f"  • Seguidores mapeados: {k.get('total_followers', 0)}")
    print(f"  • Seguidos mapeados: {k.get('total_following', 0)}")
    print(f"  • Seguidores mútuos (Recíprocos): {k.get('mutual_followers_count', 0)}")
    print(f"  • Não te seguem de volta: {k.get('unreciprocated_following_count', 0)}")
    print(f"  • Fãs (Te seguem, você não segue): {k.get('fans_unfollowed_count', 0)}")
    print(f"  • Taxa de reciprocidade: {k.get('reciprocity_rate_pct', 0.0)}%")
    print(f"  • Posts analisados: {k.get('posts_analyzed_count', 0)}")
    print(f"  • Total curtidas mapeadas: {k.get('total_likes_mapped', 0)} (Média: {k.get('avg_likes_per_post', 0.0)}/post)")
    print(f"  • Total comentários mapeados: {k.get('total_comments_mapped', 0)} (Média: {k.get('avg_comments_per_post', 0.0)}/post)")
    print(f"  • Usuários únicos engajados: {k.get('total_unique_engagers', 0)}")

    if report.top_likers:
        print("\n[*] TOP 5 CURTIDORES:")
        for idx, u in enumerate(report.top_likers[:5], 1):
            print(f"  {idx}. @{u.username} ({u.full_name}): {u.likes_count} curtidas ({u.pct_posts_liked}% dos posts) [{u.relationship}]")

    if report.top_commenters:
        print("\n[*] TOP 5 COMENTADORES:")
        for idx, u in enumerate(report.top_commenters[:5], 1):
            print(f"  {idx}. @{u.username} ({u.full_name}): {u.comments_count} comentários ({u.pct_posts_commented}% dos posts) [{u.relationship}]")

    if report.super_engagers:
        print("\n[*] TOP 5 SUPER ENGAJADORES (Score ponderado):")
        for idx, u in enumerate(report.super_engagers[:5], 1):
            print(f"  {idx}. @{u.username}: Score {u.engagement_score} ({u.likes_count} likes, {u.comments_count} coments) [{u.relationship}]")

    print("=" * 60)

    if not args.no_open and os.name == "nt":
        try:
            os.startfile(str(excel_path.parent))
        except Exception:
            pass


if __name__ == "__main__":
    main()
